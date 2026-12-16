"""
test_pdf_diffusion.py — PDF (D52), diffusion (D49), page d'accueil avec la
bibliothèque (D53).

Vérifie :
- ``config`` : sections [conversion_pdf] et [diffusion], valeurs par défaut,
  moteur inconnu, délai invalide, commande PowerShell nue gardée telle quelle ;
- ``conversion_pdf`` : moteur Word (PowerShell **simulé** : la conversion par
  Word ne peut être testée que sous Windows avec Word), refus hors Windows,
  PowerShell introuvable, échec et délai dépassé ; copie sans
  ``updateFields`` ; moteur LibreOffice réel s'il est installé (sinon
  ignoré) ; écriture atomique du PDF ;
- ``diffusion`` : motifs de refus (dossier, visas, erreurs, révision déjà
  diffusée, restes d'une diffusion interrompue), fichiers écrits en lecture
  seule, rien ne reste si la conversion échoue ;
- ligne de commande : ``generer --pdf`` et ``diffuser`` ;
- éditeur : page d'accueil avec la bibliothèque (liste, ouverture, filtre
  par préfixe, « Nouveau document… » rangé dans la bibliothèque et index
  actualisé), Générer le PDF, Diffuser la révision, question « révision
  diffusée » à la première modification (Oui / Annuler), bouton
  « Nouvelle révision » sans question.

Sauf le test LibreOffice, les conversions utilisent ``FauxConvertisseur`` :
rapide, indépendant de Word et de LibreOffice.
"""
from __future__ import annotations

import base64
import contextlib
import io
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from mogen import cli, conversion_pdf, diffusion, edition  # noqa: E402
from mogen.bibliotheque import Bibliotheque  # noqa: E402
from mogen.config import Configuration, charger_configuration  # noqa: E402
from mogen.erreurs import ErreurConfiguration, ErreurMogen, ErreurSaisie  # noqa: E402
from mogen.lecteur import lire_fichier  # noqa: E402
from mogen.pack import CataloguePacks, charger_pack  # noqa: E402

from .exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE,
    ARCHIVE_FAUTIVE,
    DOSSIER_PRINCIPAL,
    EXEMPLE_CORRECT,
    ContexteFenetre,
    creer_archive_depuis_texte,
    texte_archive,
)

APPLICATION = QApplication.instance() or QApplication([])
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
SOFFICE = shutil.which("soffice")


class FauxConvertisseur:
    """Convertisseur de test : écrit un petit PDF, ou échoue sur demande."""

    nom = "Faux"

    def __init__(self, echec: bool = False) -> None:
        self.echec = echec
        self.appels: list[tuple[Path, Path]] = []

    def convertir(self, docx: Path, pdf: Path) -> None:
        self.appels.append((docx, pdf))
        if self.echec:
            raise ErreurMogen("conversion simulée en échec")
        pdf.write_bytes(b"%PDF-1.4 faux\n")


def document_exemple():
    """Document PRO-012 révision B (visas renseignés), lu depuis l'exemple."""
    return lire_fichier(EXEMPLE_CORRECT).document


def rendre_inscriptible(dossier: Path) -> None:
    """Retire la lecture seule des fichiers diffusés (nettoyage sous Windows)."""
    for chemin in dossier.rglob("*"):
        if chemin.is_file():
            os.chmod(chemin, stat.S_IWRITE | stat.S_IREAD)


class BaseTemporaire(unittest.TestCase):

    def setUp(self) -> None:
        temporaire = tempfile.TemporaryDirectory(prefix="mogen-pdf-test-",
                                                 ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.dossier = Path(temporaire.name)
        self.addCleanup(rendre_inscriptible, self.dossier)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class TestConfiguration(BaseTemporaire):

    def lire(self, texte: str) -> Configuration:
        chemin = self.dossier / "mogen.toml"
        chemin.write_text(texte, encoding="utf-8")
        return charger_configuration(chemin)

    def test_valeurs_par_defaut(self) -> None:
        configuration = self.lire("[packs]\ndossier = 'packs'\n")
        self.assertEqual(configuration.moteur_pdf, "word")
        self.assertEqual(configuration.commande_powershell, "powershell.exe")
        self.assertIsNone(configuration.chemin_libreoffice)
        self.assertEqual(configuration.delai_pdf, 300)
        self.assertIsNone(configuration.dossier_diffusion)

    def test_reglages(self) -> None:
        configuration = self.lire(
            "[conversion_pdf]\nmoteur = 'LibreOffice'\n"
            "libreoffice = 'LO/program/soffice.exe'\ndelai = 60\n"
            "[diffusion]\ndossier = 'Diffusion'\n")
        self.assertEqual(configuration.moteur_pdf, "libreoffice")
        self.assertEqual(configuration.chemin_libreoffice,
                         self.dossier / "LO/program/soffice.exe")  # relatif à mogen.toml
        self.assertEqual(configuration.delai_pdf, 60)
        self.assertEqual(configuration.dossier_diffusion, self.dossier / "Diffusion")
        convertisseur = conversion_pdf.convertisseur_depuis_configuration(configuration)
        self.assertIsInstance(convertisseur, conversion_pdf.ConvertisseurLibreOffice)
        self.assertEqual(convertisseur.delai, 60)

    def test_powershell_nu_ou_chemin(self) -> None:
        self.assertEqual(self.lire("[conversion_pdf]\npowershell = 'pwsh.exe'\n")
                         .commande_powershell, "pwsh.exe")  # cherché dans le PATH
        chemin = self.lire("[conversion_pdf]\npowershell = 'outils/pwsh.exe'\n")
        self.assertEqual(Path(chemin.commande_powershell), self.dossier / "outils/pwsh.exe")

    def test_erreurs(self) -> None:
        for texte, attendu in (("[conversion_pdf]\nmoteur = 'acrobat'\n", "acrobat"),
                               ("[conversion_pdf]\ndelai = 0\n", "delai"),
                               ("[conversion_pdf]\ndelai = '300'\n", "delai"),
                               ("[conversion_pdf]\nqualite = 1\n", "qualite"),
                               ("[diffusion]\nchemin = 'x'\n", "chemin")):
            with self.subTest(texte=texte), self.assertRaises(ErreurConfiguration) as contexte:
                self.lire(texte)
            self.assertIn(attendu, str(contexte.exception.diagnostics))

    def test_diffusion_dans_la_bibliotheque_refusee(self) -> None:
        with self.assertRaises(ErreurConfiguration) as contexte:
            self.lire("[bibliotheque]\ndossier = 'Docs'\n[diffusion]\ndossier = 'docs/Diffusion'\n"
                      if os.name == "nt" else
                      "[bibliotheque]\ndossier = 'Docs'\n[diffusion]\ndossier = 'Docs/Diffusion'\n")
        self.assertIn("doublons", str(contexte.exception.diagnostics))
        configuration = self.lire("[bibliotheque]\ndossier = 'Docs'\n"
                                  "[diffusion]\ndossier = 'Docs-diffusion'\n")  # à côté : accepté
        self.assertEqual(configuration.dossier_diffusion, self.dossier / "Docs-diffusion")

    def test_libreoffice_sans_chemin(self) -> None:
        configuration = self.lire("[conversion_pdf]\nmoteur = 'libreoffice'\n")
        with self.assertRaises(ErreurConfiguration) as contexte:
            conversion_pdf.convertisseur_depuis_configuration(configuration)
        self.assertIn("soffice", str(contexte.exception.diagnostics))


# ---------------------------------------------------------------------------
# Conversion
# ---------------------------------------------------------------------------

class TestConvertisseurWord(BaseTemporaire):
    """PowerShell et Word simulés (``subprocess.run`` remplacé)."""

    def lancer(self, effet):
        convertisseur = conversion_pdf.ConvertisseurWord("powershell.exe", delai=12)
        docx = self.dossier / "a.docx"
        pdf = self.dossier / "a.pdf"
        with mock.patch.object(conversion_pdf.sys, "platform", "win32"), \
                mock.patch.object(conversion_pdf.subprocess, "CREATE_NO_WINDOW", 0x08000000,
                                  create=True), \
                mock.patch.object(conversion_pdf.subprocess, "run", side_effect=effet) as run:
            convertisseur.convertir(docx, pdf)
        return run, pdf

    def test_commande_et_script(self) -> None:
        def reussir(commande, env, **options):
            Path(env["MOGEN_PDF"]).write_bytes(b"%PDF")
            return subprocess.CompletedProcess(commande, 0, "", "")

        run, pdf = self.lancer(reussir)
        self.assertTrue(pdf.is_file())
        commande = run.call_args.args[0]
        self.assertEqual(commande[:4], ["powershell.exe", "-NoProfile", "-NonInteractive",
                                        "-EncodedCommand"])
        script = base64.b64decode(commande[4]).decode("utf-16-le")
        self.assertIn("ExportAsFixedFormat", script)
        self.assertIn("$env:MOGEN_DOCX", script)
        options = run.call_args.kwargs
        self.assertEqual(options["env"]["MOGEN_DOCX"], str(self.dossier / "a.docx"))
        self.assertEqual(options["timeout"], 12)
        self.assertEqual(options["creationflags"], 0x08000000)  # pas de console

    def test_echec_de_word(self) -> None:
        def echouer(commande, env, **options):
            return subprocess.CompletedProcess(commande, 1, "",
                                               "détail\nLe fichier est endommagé.\n")

        with self.assertRaises(ErreurMogen) as contexte:
            self.lancer(echouer)
        message = str(contexte.exception.diagnostics)
        self.assertIn("Le fichier est endommagé", message)
        self.assertIn("libreoffice", message)  # solution de repli indiquée

    def test_powershell_introuvable(self) -> None:
        with self.assertRaises(ErreurConfiguration) as contexte:
            self.lancer(FileNotFoundError("powershell.exe"))
        self.assertIn("[conversion_pdf] powershell", str(contexte.exception.diagnostics))

    def test_delai_depasse(self) -> None:
        with self.assertRaises(ErreurMogen) as contexte:
            self.lancer(subprocess.TimeoutExpired("powershell.exe", 12))
        self.assertIn("12 s", str(contexte.exception.diagnostics))

    def test_hors_windows(self) -> None:
        with mock.patch.object(conversion_pdf.sys, "platform", "linux"), \
                self.assertRaises(ErreurConfiguration) as contexte:
            conversion_pdf.ConvertisseurWord().convertir(self.dossier / "a.docx",
                                                         self.dossier / "a.pdf")
        self.assertIn("Windows", str(contexte.exception.diagnostics))


class TestConversion(BaseTemporaire):

    def word(self) -> Path:
        from mogen import rendu_docx
        docx = self.dossier / "PRO-012_B.docx"
        rendu_docx.generer_docx(document_exemple(), charger_pack(PACK_EXEMPLE), docx)
        return docx

    def test_copie_sans_question(self) -> None:
        docx = self.word()
        with zipfile.ZipFile(docx) as archive:
            self.assertIn(b"w:updateFields", archive.read("word/settings.xml"))
        copie = self.dossier / "copie.docx"
        conversion_pdf._copie_sans_question(docx, copie)
        with zipfile.ZipFile(copie) as archive:
            self.assertNotIn(b"w:updateFields", archive.read("word/settings.xml"))
        with zipfile.ZipFile(docx) as archive:  # original intact
            self.assertIn(b"w:updateFields", archive.read("word/settings.xml"))

    def test_pdf_a_cote_et_atomique(self) -> None:
        docx = self.word()
        pdf = conversion_pdf.convertir_en_pdf(docx, None, FauxConvertisseur())
        self.assertEqual(pdf, docx.with_suffix(".pdf").resolve())
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        # Échec : l'ancien PDF reste, aucun fichier provisoire ne traîne.
        with self.assertRaises(ErreurMogen):
            conversion_pdf.convertir_en_pdf(docx, None, FauxConvertisseur(echec=True))
        self.assertTrue(pdf.is_file())
        self.assertEqual(sorted(p.name for p in self.dossier.iterdir()),
                         ["PRO-012_B.docx", "PRO-012_B.pdf"])

    def test_word_introuvable(self) -> None:
        with self.assertRaises(ErreurMogen):
            conversion_pdf.convertir_en_pdf(self.dossier / "absent.docx", None,
                                            FauxConvertisseur())

    @unittest.skipUnless(SOFFICE, "LibreOffice non installé")
    def test_libreoffice_reel(self) -> None:
        docx = self.word()
        convertisseur = conversion_pdf.ConvertisseurLibreOffice(Path(SOFFICE), delai=180)
        pdf = conversion_pdf.convertir_en_pdf(docx, self.dossier / "sortie" / "x.pdf",
                                              convertisseur)
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))

    def test_libreoffice_introuvable(self) -> None:
        convertisseur = conversion_pdf.ConvertisseurLibreOffice(self.dossier / "soffice.exe")
        with self.assertRaises(ErreurConfiguration) as contexte:
            conversion_pdf.convertir_en_pdf(self.word(), None, convertisseur)
        self.assertIn("[conversion_pdf] libreoffice", str(contexte.exception.diagnostics))


# ---------------------------------------------------------------------------
# Diffusion
# ---------------------------------------------------------------------------

class TestDiffusion(BaseTemporaire):

    def setUp(self) -> None:
        super().setUp()
        self.diffusion = self.dossier / "Diffusion"
        self.archive = Path(shutil.copy2(ARCHIVE_CORRECTE, self.dossier / "PRO-012.mogen"))
        self.document = document_exemple()
        self.pack = charger_pack(PACK_EXEMPLE)

    def diffuser(self, convertisseur=None, document=None):
        return diffusion.diffuser(document or self.document, self.archive, self.pack,
                                  self.diffusion, convertisseur or FauxConvertisseur())

    def test_diffusion_complete(self) -> None:
        self.assertIsNone(diffusion.revision_diffusee(self.diffusion, self.document))
        fichiers = self.diffuser()
        self.assertEqual(fichiers.dossier, self.diffusion / "PRO-012")
        self.assertEqual(sorted(p.name for p in fichiers.dossier.iterdir()),
                         ["PRO-012_B.docx", "PRO-012_B.mogen", "PRO-012_B.pdf"])
        for chemin in (fichiers.docx, fichiers.pdf, fichiers.mogen):
            self.assertFalse(chemin.stat().st_mode & stat.S_IWUSR, chemin)  # lecture seule
        self.assertEqual(fichiers.mogen.read_bytes(), self.archive.read_bytes())
        self.assertIsNotNone(diffusion.revision_diffusee(self.diffusion, self.document))
        self.assertIsNotNone(fichiers.date)
        # Deuxième diffusion de la même révision : refusée.
        with self.assertRaises(ErreurSaisie) as contexte:
            self.diffuser()
        self.assertIn("déjà été diffusée", str(contexte.exception.diagnostics))

    def test_motifs_de_refus(self) -> None:
        self.document.metadonnees.valeurs["verificateur"] = ""
        self.document.metadonnees.valeurs.pop("approbateur")
        problemes = diffusion.problemes_diffusion(self.document, None)
        self.assertEqual(len(problemes), 3)
        self.assertIn("mogen.toml", problemes[0])
        self.assertIn("vérificateur", problemes[1])
        self.assertIn("approbateur", problemes[2])
        with self.assertRaises(ErreurSaisie):
            self.diffuser()
        self.assertFalse(self.diffusion.exists())

    def test_document_avec_erreurs(self) -> None:
        from mogen.erreurs import Diagnostics
        diagnostics = Diagnostics()
        diagnostics.erreur("étape vide")
        with self.assertRaises(ErreurSaisie) as contexte:
            diffusion.diffuser(self.document, self.archive, self.pack, self.diffusion,
                               FauxConvertisseur(), diagnostics)
        self.assertIn("1 erreur", str(contexte.exception.diagnostics))

    def test_echec_de_conversion_ne_laisse_rien(self) -> None:
        with self.assertRaises(ErreurMogen):
            self.diffuser(FauxConvertisseur(echec=True))
        self.assertEqual(list((self.diffusion / "PRO-012").iterdir()), [])
        self.assertIsNone(diffusion.revision_diffusee(self.diffusion, self.document))

    def test_restes_d_une_diffusion_interrompue(self) -> None:
        dossier = self.diffusion / "PRO-012"
        dossier.mkdir(parents=True)
        (dossier / "PRO-012_B.pdf").write_bytes(b"ancien")
        with self.assertRaises(ErreurSaisie) as contexte:
            self.diffuser()
        self.assertIn("interrompue", str(contexte.exception.diagnostics))
        self.assertEqual((dossier / "PRO-012_B.pdf").read_bytes(), b"ancien")

    def test_revision_suivante_diffusable(self) -> None:
        self.diffuser()
        from mogen.structure import STRUCTURE_PAR_DEFAUT
        edition.nouvelle_revision(self.document, STRUCTURE_PAR_DEFAUT, auteur="L. Exemple",
                                  objet="Couples de serrage")
        self.assertEqual(diffusion.problemes_diffusion(self.document, self.diffusion), [])
        self.diffuser()
        self.assertTrue((self.diffusion / "PRO-012" / "PRO-012_C.pdf").is_file())


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------

class TestLigneDeCommande(BaseTemporaire):

    def setUp(self) -> None:
        super().setUp()
        self.archive = Path(shutil.copy2(ARCHIVE_CORRECTE, self.dossier / "PRO-012.mogen"))
        self.convertisseur = FauxConvertisseur()

    def lancer(self, *arguments, diffusion_reglee: bool = True) -> tuple[int, str]:
        configuration = Configuration(
            dossier_packs=DOSSIER_PACKS_TEST, pack_defaut="exemple",
            dossier_diffusion=self.dossier / "Diffusion" if diffusion_reglee else None)
        sortie = io.StringIO()
        with mock.patch.object(cli, "charger_configuration", return_value=configuration), \
                mock.patch.object(cli, "_convertisseur", return_value=self.convertisseur), \
                contextlib.redirect_stdout(sortie):
            code = cli.main([str(a) for a in arguments])
        return code, sortie.getvalue()

    def test_generer_pdf(self) -> None:
        code, texte = self.lancer("generer", self.archive, "--pdf")
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertTrue((self.dossier / "PRO-012_B.docx").is_file())
        self.assertTrue((self.dossier / "PRO-012_B.pdf").is_file())
        self.assertIn("PDF écrit", texte)

    def test_generer_sans_pdf(self) -> None:
        code, _texte = self.lancer("generer", self.archive)
        self.assertEqual(code, cli.CODE_OK)
        self.assertEqual(self.convertisseur.appels, [])

    def test_diffuser(self) -> None:
        code, texte = self.lancer("diffuser", self.archive)
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertIn("PRO-012_B.pdf", texte)
        code, texte = self.lancer("diffuser", self.archive)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("déjà été diffusée", texte)

    def test_diffuser_sans_dossier(self) -> None:
        code, texte = self.lancer("diffuser", self.archive, diffusion_reglee=False)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("[diffusion]", texte)

    def test_diffuser_document_fautif(self) -> None:
        fautif = Path(shutil.copy2(ARCHIVE_FAUTIVE, self.dossier / "PRO-099.mogen"))
        code, texte = self.lancer("diffuser", fautif)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("Diffusion refusée", texte)
        self.assertFalse((self.dossier / "Diffusion").exists())

    def test_diffuser_ancien_document(self) -> None:
        code, texte = self.lancer("diffuser", EXEMPLE_CORRECT)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("seul un document .mogen", texte)


# ---------------------------------------------------------------------------
# Éditeur
# ---------------------------------------------------------------------------

class BaseEditeur(unittest.TestCase):

    def setUp(self) -> None:
        self.contexte = ContexteFenetre(self)
        self.addCleanup(rendre_inscriptible, self.contexte.dossier)
        self.dossier = self.contexte.dossier / "bibliotheque"
        (self.dossier / "Presses").mkdir(parents=True)
        self.carter = Path(shutil.copy2(ARCHIVE_CORRECTE,
                                        self.dossier / "Presses" / "PRO-012_carter.mogen"))
        # FR003 : référence au format (D48) ; PRO-012 (exemple) : hors format.
        texte = texte_archive(ARCHIVE_CORRECTE).replace("PRO-012", "FR003")
        self.fiche = creer_archive_depuis_texte(self.dossier / "FR003.mogen", texte)
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.actualiser()
        self.diffusion = self.contexte.dossier / "Diffusion"
        self.convertisseur = FauxConvertisseur()

    def fenetre(self, **options):
        options.setdefault("bibliotheque", self.bibliotheque)
        options.setdefault("catalogue", CataloguePacks(DOSSIER_PACKS_TEST, "exemple"))
        options.setdefault("configuration", Configuration(
            dossier_packs=DOSSIER_PACKS_TEST, pack_defaut="exemple",
            dossier_diffusion=self.diffusion))
        fenetre = self.contexte.fenetre(**options)
        # Moteur PDF de test (Word n'existe pas ici).
        fenetre._convertisseur = lambda: self.convertisseur
        return fenetre

    @staticmethod
    def lignes(panneau) -> list[str]:
        return [panneau.tableau.item(i, 0).text() for i in range(panneau.tableau.rowCount())
                if not panneau.tableau.isRowHidden(i)]


class TestPageAccueil(BaseEditeur):

    def test_bibliotheque_sur_l_accueil(self) -> None:
        fenetre = self.fenetre()
        panneau = fenetre.accueil.panneau_bibliotheque
        self.assertEqual(fenetre.pages.currentIndex(), 0)
        self.assertEqual(self.lignes(panneau), ["FR003", "PRO-012"])
        self.assertTrue(panneau.bouton_nouveau.isEnabled())
        # Double-clic : le document s'ouvre dans un onglet.
        ligne = self.lignes(panneau).index("PRO-012")
        panneau.tableau.itemActivated.emit(panneau.tableau.item(ligne, 0))
        self.assertEqual(fenetre.onglet_courant.chemin, self.carter.absolute())

    def ajouter(self, reference: str) -> None:
        texte = texte_archive(ARCHIVE_CORRECTE).replace("PRO-012", reference)
        creer_archive_depuis_texte(self.dossier / f"{reference.replace(' ', '_')}.mogen", texte)

    def test_filtre_par_prefixe(self) -> None:
        self.ajouter("PRO013")
        self.ajouter("Essai libre")
        self.bibliotheque.actualiser()
        panneau = self.fenetre().accueil.panneau_bibliotheque
        choix = [panneau.filtre_prefixe.itemText(i)
                 for i in range(panneau.filtre_prefixe.count())]
        # PRO-012 (séparateur) est hors format (D48) : pas dans « PRO ».
        self.assertEqual(choix, ["Tous les préfixes (4)", "FR (1)", "PRO (1)",
                                 "Hors format (2)"])
        panneau.choisir_prefixe("PRO")
        self.assertEqual(self.lignes(panneau), ["PRO013"])
        panneau.choisir_prefixe("")  # hors format
        self.assertEqual(sorted(self.lignes(panneau)), ["Essai libre", "PRO-012"])
        panneau.choisir_prefixe(None)
        self.assertEqual(len(self.lignes(panneau)), 4)
        # Recherche et préfixe se combinent.
        panneau.choisir_prefixe("FR")
        panneau.recherche.setText("démontage")
        self.assertEqual(self.lignes(panneau), ["FR003"])
        # Choix gardé quand la liste est relue.
        panneau.afficher()
        self.assertEqual(panneau.filtre_prefixe.currentText(), "FR (1)")

    def test_tri_par_reference(self) -> None:
        self.ajouter("PRO99")
        self.ajouter("PRO100")
        self.bibliotheque.actualiser()
        panneau = self.fenetre().accueil.panneau_bibliotheque
        panneau.choisir_prefixe("PRO")
        panneau.tableau.sortItems(0)
        # PRO99 avant PRO100 : tri sur le numéro, pas sur le texte (D64 :
        # numéros de 2 ou 3 chiffres).
        self.assertEqual(self.lignes(panneau), ["PRO99", "PRO100"])

    def remplir_nouveau(self, fenetre, reference: str, sous_dossier: Path | None = None):
        from mogen.gui import fenetre_principale
        appels = []

        def executer(dialogue) -> int:
            appels.append(dialogue)
            if len(appels) > 1:
                return QDialog.DialogCode.Rejected
            if sous_dossier is not None:
                dialogue.dossier.setText(str(sous_dossier))
            dialogue.reference.setText(reference)
            dialogue.titre.setText("Graissage")
            return QDialog.DialogCode.Accepted

        with mock.patch.object(fenetre_principale.DialogueNouveauDocument, "exec", executer):
            fenetre.accueil.panneau_bibliotheque.bouton_nouveau.click()
        return appels

    def test_nouveau_depuis_la_bibliotheque(self) -> None:
        fenetre = self.fenetre()
        fenetre.show()  # volet relu quand il devient visible
        fenetre.afficher_bibliotheque()
        # Document copié dans l'Explorateur : vu grâce à l'actualisation.
        shutil.copy2(ARCHIVE_FAUTIVE, self.dossier / "PRO-099.mogen")
        appels = self.remplir_nouveau(fenetre, "PRO200")
        self.assertEqual(Path(appels[0].dossier.text()), self.dossier)
        self.assertEqual(fenetre.onglet_courant.chemin.parent, self.dossier.absolute())
        references = {f.reference for f in Bibliotheque(self.dossier).fiches()}
        self.assertEqual(references, {"FR003", "PRO-012", "PRO-099", "PRO200"})
        # Le volet affiché est actualisé lui aussi.
        self.assertIn("PRO200", self.lignes(fenetre.panneau_bibliotheque))

    def test_nouveau_hors_bibliotheque_refuse(self) -> None:
        fenetre = self.fenetre()
        ailleurs = self.contexte.dossier / "ailleurs"
        ailleurs.mkdir()
        appels = self.remplir_nouveau(fenetre, "PRO-201", sous_dossier=ailleurs)
        self.assertEqual(len(appels), 2)  # refusé, boîte reproposée
        self.assertIn("depuis la bibliothèque", self.contexte.messages[-1])
        self.assertEqual(list(ailleurs.iterdir()), [])

    def test_sans_bibliotheque(self) -> None:
        fenetre = self.fenetre(bibliotheque=None)
        panneau = fenetre.accueil.panneau_bibliotheque
        self.assertFalse(panneau.bouton_nouveau.isEnabled())
        self.assertIn("mogen.toml", panneau.etat.text())
        fenetre.nouveau_document(dans_bibliotheque=True)  # sans effet, sans erreur


class TestPdfEtDiffusion(BaseEditeur):

    def ouvrir(self, fenetre, chemin=None):
        onglet = fenetre.ouvrir(chemin or self.carter)
        self.assertIsNotNone(onglet, self.contexte.messages)
        return onglet

    def test_generer_pdf(self) -> None:
        fenetre = self.fenetre()
        self.ouvrir(fenetre)
        with mock.patch.object(QMessageBox, "exec", return_value=0):  # boîte « écrits »
            pdf = fenetre.generer_pdf()
        self.assertEqual(pdf, (self.carter.parent / "PRO-012_B.pdf").resolve())
        self.assertTrue((self.carter.parent / "PRO-012_B.docx").is_file())
        self.assertTrue(fenetre.action_generer_pdf.isEnabled())
        self.assertEqual(fenetre.action_generer_pdf.shortcut().toString(), "Ctrl+Shift+G")

    def test_echec_pdf_signale(self) -> None:
        fenetre = self.fenetre()
        self.ouvrir(fenetre)
        self.convertisseur.echec = True
        self.assertIsNone(fenetre.generer_pdf())
        self.assertIn("conversion simulée en échec", self.contexte.messages[-1])

    def diffuser(self, fenetre):
        self.contexte.repondre(QMessageBox.StandardButton.Yes)
        with mock.patch.object(QMessageBox, "exec", return_value=0):
            return fenetre.diffuser_revision()

    def test_diffuser_puis_revision_suivante(self) -> None:
        fenetre = self.fenetre()
        onglet = self.ouvrir(fenetre)
        resultat = self.diffuser(fenetre)
        self.assertIsNotNone(resultat, self.contexte.messages)
        self.assertTrue(resultat.pdf.is_file())
        self.assertIn("Diffuser la révision B de PRO-012", self.contexte.questions[-1])
        # État de la révision : pastille de la barre d'état depuis D71 (avant :
        # « révision diffusée » dans le texte de la barre d'état).
        self.assertEqual(onglet.etat_revision(), "diffusee")
        fenetre._mettre_a_jour()
        self.assertIn("Diffusée", fenetre.etat_revision.text())
        self.assertIsNotNone(onglet.diffusion_courante)

        # Première modification : question ; Annuler = rien ne change.
        self.contexte.repondre(QMessageBox.StandardButton.Cancel)
        onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", "Autre"))
        QApplication.processEvents()
        self.assertIn("Ouvrir la révision C", self.contexte.questions[-1])
        self.assertEqual(onglet.document.metadonnees.revision, "B")
        self.assertEqual(onglet.document.metadonnees.titre,
                         "Démontage du carter de transmission")
        self.assertFalse(onglet.est_modifie)

        # Oui : révision C ouverte, modification appliquée, un seul Annuler.
        self.contexte.repondre(QMessageBox.StandardButton.Yes)
        nombre = len(self.contexte.questions)
        onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", "Autre"))
        self.assertEqual(len(self.contexte.questions), nombre + 1)
        self.assertEqual(onglet.document.metadonnees.revision, "C")
        self.assertEqual(onglet.document.metadonnees.titre, "Autre")
        self.assertEqual(onglet.document.historique[-1].indice, "C")
        self.assertIsNone(onglet.diffusion_courante)
        # Modification suivante : plus de question (révision C non diffusée).
        onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", "Encore"))
        self.assertEqual(len(self.contexte.questions), nombre + 1)
        # Annuler deux fois : retour à la révision B telle que diffusée.
        onglet.annuler()
        onglet.annuler()
        self.assertEqual(onglet.document.metadonnees.revision, "B")

    def test_nouvelle_revision_sans_question(self) -> None:
        fenetre = self.fenetre()
        onglet = self.ouvrir(fenetre)
        self.diffuser(fenetre)
        nombre = len(self.contexte.questions)
        onglet.modifier("Nouvelle révision",
                        lambda d: edition.nouvelle_revision(d, onglet.structure))
        self.assertEqual(len(self.contexte.questions), nombre)
        self.assertEqual(onglet.document.metadonnees.revision, "C")

    def test_diffusion_refusee_sans_visa(self) -> None:
        fenetre = self.fenetre()
        onglet = self.ouvrir(fenetre)
        onglet.modifier("Vérificateur",
                        lambda d: edition.definir_metadonnee(d, "verificateur", ""))
        self.assertIsNone(fenetre.diffuser_revision())
        self.assertIn("vérificateur", self.contexte.messages[-1])
        self.assertFalse(self.diffusion.exists())
        self.assertTrue(onglet.est_modifie)  # rien enregistré pour une diffusion refusée

    def test_diffusion_sans_dossier(self) -> None:
        fenetre = self.fenetre(configuration=Configuration(
            dossier_packs=DOSSIER_PACKS_TEST, pack_defaut="exemple"))
        self.ouvrir(fenetre)
        self.assertIsNone(fenetre.diffuser_revision())
        self.assertIn("[diffusion]", self.contexte.messages[-1])

    def test_confirmation_refusee(self) -> None:
        fenetre = self.fenetre()
        self.ouvrir(fenetre)
        self.contexte.repondre(QMessageBox.StandardButton.Cancel)
        self.assertIsNone(fenetre.diffuser_revision())
        self.assertFalse(self.diffusion.exists())
        self.assertEqual(self.convertisseur.appels, [])


if __name__ == "__main__":
    unittest.main()
