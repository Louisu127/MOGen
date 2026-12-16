"""
test_preferences.py — Préférences (D55), moteur Document Builder (D54),
apparence de l'éditeur (D56).

Vérifie :
- ``config`` : clé ``[conversion_pdf] docbuilder``, moteur « docbuilder »,
  section ``[interface]`` (valeurs par défaut, erreurs) ;
- écriture de ``mogen.toml`` (``remplacer_reglage``, ``modifier_configuration``) :
  ligne active remplacée, modèle en commentaire activé, section créée,
  réglage retiré mis en commentaire, commentaires et fins de ligne
  conservés, réglage refusé = fichier inchangé, chemin relatif dans le
  dossier de MOGen ; le ``mogen.toml`` livré se lit et se modifie ;
- ``conversion_pdf`` : Document Builder **simulé** (``subprocess.run``
  remplacé : le vrai programme n'existe que sur le poste de l'auteur) — script,
  commande, dossier de lancement, PDF absent, programme introuvable, délai ;
  recherche de ``docbuilder.exe`` (« Détecter ») ;
- boîte des préférences : valeurs affichées, seuls les réglages modifiés
  écrits, réglage refusé (boîte reste ouverte), Annuler (rien écrit,
  apparence rétablie), lignes selon le moteur, détection automatique,
  « Tester la conversion » (Word d'essai réel, convertisseur de test) ;
- apparence : thème sombre (style Fusion, palette sombre), retour au clair,
  taille du texte ;
- fenêtre : action Fichier › Préférences (Ctrl+,) et application d'une
  nouvelle configuration (moteur, dossier de diffusion des onglets).

Lancement : tests.bat test_preferences
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from mogen import config, conversion_pdf  # noqa: E402
from mogen.config import (  # noqa: E402
    Configuration,
    charger_configuration,
    chemin_pour_configuration,
    modifier_configuration,
    remplacer_reglage,
)
from mogen.erreurs import ErreurConfiguration, ErreurMogen  # noqa: E402

APPLICATION = QApplication.instance() or QApplication([])


def setUpModule() -> None:  # noqa: N802 (nom imposé par unittest)
    """Libère les fenêtres des modules précédents (voir
    ``exemples_mogen.liberer_fenetres_restantes``) : les tests d'apparence
    repolissent tous les widgets existants."""
    from tests.exemples_mogen import liberer_fenetres_restantes
    liberer_fenetres_restantes()


def retirer_feuille_de_style() -> None:
    """Retire la feuille de style de l'application après un test d'apparence (D70).

    Les autres tests créent beaucoup de fenêtres qui restent en mémoire
    jusqu'à la fin de la série ; avec la feuille de style, chaque création
    et chaque ``setStyleSheet`` local coûtent plus cher, et la série entière
    durait environ trois fois plus longtemps. L'éditeur réel n'a qu'une
    fenêtre : la différence y est de l'ordre de 20 ms par changement
    d'élément (mesurée). Les autres tests restent ainsi dans l'état où ils
    ont été écrits (sans feuille de style).
    """
    APPLICATION.setStyleSheet("")

#: mogen.toml livré avec MOGen (dossier principal).
TOML_LIVRE = config.DOSSIER_PRINCIPAL / "mogen.toml"


class FauxConvertisseur:
    """Convertisseur de test : écrit un petit PDF."""

    nom = "Faux"

    def __init__(self) -> None:
        self.appels: list[tuple[Path, Path]] = []

    def convertir(self, docx: Path, pdf: Path) -> None:
        self.appels.append((docx, pdf))
        pdf.write_bytes(b"%PDF-1.4 faux\n")


class BaseTemporaire(unittest.TestCase):

    def setUp(self) -> None:
        temporaire = tempfile.TemporaryDirectory(prefix="mogen-pref-test-",
                                                 ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.dossier = Path(temporaire.name)
        self.toml = self.dossier / "mogen.toml"

    def lire(self, texte: str) -> Configuration:
        self.toml.write_text(texte, encoding="utf-8")
        return charger_configuration(self.toml)


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------

class TestLectureConfiguration(BaseTemporaire):

    def test_valeurs_par_defaut(self) -> None:
        configuration = self.lire("[packs]\ndossier = 'packs'\n")
        self.assertIsNone(configuration.chemin_docbuilder)
        self.assertEqual(configuration.theme, "systeme")
        self.assertEqual(configuration.taille_texte, 0)

    def test_docbuilder_et_interface(self) -> None:
        configuration = self.lire(
            "[conversion_pdf]\nmoteur = 'DocBuilder'\n"
            "docbuilder = 'outils/Doc builder/docbuilder.exe'\n"
            "[interface]\ntheme = 'Sombre'\ntaille_texte = 11\n")
        self.assertEqual(configuration.moteur_pdf, "docbuilder")
        self.assertEqual(configuration.chemin_docbuilder,
                         self.dossier / "outils/Doc builder/docbuilder.exe")
        self.assertEqual(configuration.theme, "sombre")
        self.assertEqual(configuration.taille_texte, 11)
        convertisseur = conversion_pdf.convertisseur_depuis_configuration(configuration)
        self.assertIsInstance(convertisseur, conversion_pdf.ConvertisseurDocBuilder)

    def test_docbuilder_sans_chemin(self) -> None:
        configuration = self.lire("[conversion_pdf]\nmoteur = 'docbuilder'\n")
        with self.assertRaises(ErreurConfiguration) as contexte:
            conversion_pdf.convertisseur_depuis_configuration(configuration)
        self.assertIn("docbuilder.exe", str(contexte.exception.diagnostics))

    def test_erreurs(self) -> None:
        for texte, attendu in (("[interface]\ntheme = 'bleu'\n", "bleu"),
                               ("[interface]\ntaille_texte = 3\n", "taille_texte"),
                               ("[interface]\ntaille_texte = '12'\n", "taille_texte"),
                               ("[interface]\npolice = 'Arial'\n", "police")):
            with self.subTest(texte=texte), self.assertRaises(ErreurConfiguration) as contexte:
                self.lire(texte)
            self.assertIn(attendu, str(contexte.exception.diagnostics))

    def test_mogen_toml_livre(self) -> None:
        configuration = charger_configuration(TOML_LIVRE)
        self.assertEqual(configuration.moteur_pdf, "word")
        self.assertEqual(configuration.theme, "systeme")


# ---------------------------------------------------------------------------
# Écriture
# ---------------------------------------------------------------------------

class TestEcriture(BaseTemporaire):

    MODELE = ("# en-tête\n[conversion_pdf]\n# Moteur :\n# moteur = \"word\"\n"
              "delai = 60   # secondes\n\n[diffusion]\n# dossier = 'D:\\Diffusion'\n")

    def test_ligne_en_commentaire_activee(self) -> None:
        texte = remplacer_reglage(self.MODELE, "conversion_pdf", "moteur", "docbuilder")
        self.assertIn("# Moteur :\nmoteur = 'docbuilder'\ndelai", texte)

    def test_ligne_active_remplacee(self) -> None:
        texte = remplacer_reglage(self.MODELE, "conversion_pdf", "delai", 120)
        self.assertIn("delai = 120\n", texte)
        self.assertNotIn("delai = 60", texte)

    def test_cle_ajoutee_a_la_fin_de_sa_section(self) -> None:
        texte = remplacer_reglage(self.MODELE, "conversion_pdf", "docbuilder", r"a\b.exe")
        self.assertIn("delai = 60   # secondes\ndocbuilder = 'a\\b.exe'\n\n[diffusion]", texte)

    def test_section_creee(self) -> None:
        texte = remplacer_reglage(self.MODELE, "interface", "theme", "sombre")
        self.assertTrue(texte.endswith("[interface]\ntheme = 'sombre'\n"))

    def test_reglage_retire(self) -> None:
        texte = remplacer_reglage(self.MODELE, "conversion_pdf", "delai", None)
        self.assertIn("# delai = 60", texte)
        # Rien à retirer : texte inchangé (section absente comprise).
        self.assertEqual(remplacer_reglage(self.MODELE, "diffusion", "dossier", None),
                         self.MODELE)
        self.assertEqual(remplacer_reglage(self.MODELE, "interface", "theme", None),
                         self.MODELE)

    def test_apostrophe_dans_un_chemin(self) -> None:
        texte = remplacer_reglage("", "diffusion", "dossier", r"D:\Docs d'atelier")
        self.assertEqual(tomllib_lire(texte)["diffusion"]["dossier"], r"D:\Docs d'atelier")

    def test_modifier_conserve_commentaires_et_fins_de_ligne(self) -> None:
        self.toml.write_bytes(self.MODELE.replace("\n", "\r\n").encode("utf-8"))
        configuration = modifier_configuration(
            {("conversion_pdf", "moteur"): "libreoffice",
             ("conversion_pdf", "libreoffice"): "LO/soffice.exe",
             ("interface", "theme"): "sombre"}, self.toml)
        self.assertEqual(configuration.moteur_pdf, "libreoffice")
        self.assertEqual(configuration.chemin_libreoffice, self.dossier / "LO/soffice.exe")
        self.assertEqual(configuration.theme, "sombre")
        brut = self.toml.read_bytes()
        self.assertNotIn(b"\n", brut.replace(b"\r\n", b""))   # que des \r\n
        texte = brut.decode("utf-8")
        self.assertIn("# en-tête", texte)
        self.assertIn("delai = 60   # secondes", texte)
        self.assertEqual(charger_configuration(self.toml), configuration)
        self.assertEqual([p.name for p in self.dossier.iterdir()], ["mogen.toml"])

    def test_reglage_refuse_fichier_inchange(self) -> None:
        self.toml.write_text("[bibliotheque]\ndossier = 'Docs'\n", encoding="utf-8")
        avant = self.toml.read_bytes()
        with self.assertRaises(ErreurConfiguration) as contexte:
            modifier_configuration({("diffusion", "dossier"): "Docs/Diffusion"}, self.toml)
        self.assertIn("doublons", str(contexte.exception.diagnostics))
        self.assertEqual(self.toml.read_bytes(), avant)
        self.assertEqual([p.name for p in self.dossier.iterdir()], ["mogen.toml"])

    def test_cle_inconnue_refusee(self) -> None:
        with self.assertRaises(ErreurConfiguration):
            modifier_configuration({("interface", "police"): "Arial"}, self.toml)
        self.assertFalse(self.toml.exists())

    def test_fichier_absent_cree(self) -> None:
        configuration = modifier_configuration({("interface", "taille_texte"): 12}, self.toml)
        self.assertEqual(configuration.taille_texte, 12)
        self.assertTrue(self.toml.is_file())

    def test_mogen_toml_livre_modifiable(self) -> None:
        copie = self.dossier / "mogen.toml"
        copie.write_bytes(TOML_LIVRE.read_bytes())
        configuration = modifier_configuration(
            {("conversion_pdf", "moteur"): "docbuilder",
             ("conversion_pdf", "docbuilder"): r"outils\Doc builder\docbuilder.exe",
             ("bibliotheque", "dossier"): r"D:\ModesOperatoires",
             ("interface", "theme"): "sombre"}, copie)
        self.assertEqual(configuration.moteur_pdf, "docbuilder")
        texte = copie.read_text(encoding="utf-8")
        # Les modèles en commentaire sont devenus les lignes actives, à leur place.
        self.assertIn("# Chemin de docbuilder.exe (moteur docbuilder) :\n"
                      "docbuilder = 'outils\\Doc builder\\docbuilder.exe'\n", texte)
        self.assertIn("indiquer le dossier :\ndossier = 'D:\\ModesOperatoires'\n", texte)
        self.assertEqual(texte.count("theme ="), 1)

    def test_chemin_pour_configuration(self) -> None:
        base = self.dossier
        self.assertEqual(chemin_pour_configuration(base / "outils" / "db.exe", base),
                         os.path.join("outils", "db.exe"))
        ailleurs = Path(tempfile.gettempdir()).parent / "ailleurs" / "soffice.exe"
        self.assertEqual(chemin_pour_configuration(ailleurs, base), str(ailleurs))
        self.assertEqual(chemin_pour_configuration("rel/x.exe", base), str(Path("rel/x.exe")))


def tomllib_lire(texte: str) -> dict:
    import tomllib
    return tomllib.loads(texte)


# ---------------------------------------------------------------------------
# Document Builder (simulé)
# ---------------------------------------------------------------------------

class TestDocBuilder(BaseTemporaire):

    def setUp(self) -> None:
        super().setUp()
        self.programme = self.dossier / "Doc builder" / "docbuilder.exe"
        self.programme.parent.mkdir()
        self.programme.write_bytes(b"")
        self.docx = self.dossier / "a.docx"
        self.docx.write_bytes(b"PK")
        self.pdf = self.dossier / "a.pdf"

    def lancer(self, effet, delai: int = 30):
        convertisseur = conversion_pdf.ConvertisseurDocBuilder(self.programme, delai)
        with mock.patch.object(conversion_pdf.subprocess, "run", side_effect=effet) as run:
            convertisseur.convertir(self.docx, self.pdf)
        return run

    @staticmethod
    def sortie_du_script(script: Path) -> Path:
        """Chemin du PDF demandé dans le script (« SaveFile("pdf", "…") »)."""
        import json
        import re
        ligne = re.search(r'SaveFile\("pdf", (".*")\);', script.read_text(encoding="utf-8"))
        return Path(json.loads(ligne.group(1)))

    def test_commande_script_et_pdf(self) -> None:
        vus = {}

        def reussir(commande, env, **options):
            script = Path(commande[1])
            vus["script"] = script.read_text(encoding="utf-8")
            vus["options"] = options
            self.sortie_du_script(script).write_bytes(b"%PDF")
            return subprocess.CompletedProcess(commande, 0, "", "")

        run = self.lancer(reussir)
        self.assertTrue(self.pdf.read_bytes().startswith(b"%PDF"))
        commande = run.call_args.args[0]
        self.assertEqual(commande[0], str(self.programme))
        self.assertTrue(commande[1].endswith("conversion.docbuilder"))
        self.assertIn(f'builderJS.OpenFile("{self.docx.resolve().as_posix()}");', vus["script"])
        self.assertIn("UpdateAllTOC(false)", vus["script"])
        self.assertIn("UpdateAllTOC(true)", vus["script"])
        self.assertIn("builderJS.CloseFile();", vus["script"])
        self.assertEqual(vus["options"]["cwd"], str(self.programme.parent))
        self.assertEqual(vus["options"]["timeout"], 30)

    def test_chemins_echappes(self) -> None:
        source = Path('/tmp/dossier "x"/l\'été.docx')
        script = conversion_pdf.script_docbuilder(source, Path("/tmp/s.pdf"), Path("/tmp/t"))
        # Chemin absolu selon le système (« D:/tmp/… » sous Windows), guillemets
        # échappés, apostrophe et accent laissés tels quels.
        attendu = source.resolve().as_posix().replace('"', '\\"')
        self.assertIn(f'OpenFile("{attendu}")', script)
        self.assertIn('dossier \\"x\\"/l\'été.docx', script)

    def test_pas_de_pdf(self) -> None:
        def echouer(commande, env, **options):
            return subprocess.CompletedProcess(commande, 0, "ligne 1\nErreur : fichier\n", "")

        with self.assertRaises(ErreurMogen) as contexte:
            self.lancer(echouer)
        self.assertIn("Erreur : fichier", str(contexte.exception.diagnostics))
        self.assertFalse(self.pdf.exists())

    def test_programme_introuvable(self) -> None:
        self.programme.unlink()
        with self.assertRaises(ErreurConfiguration) as contexte:
            self.lancer(AssertionError("ne doit pas être lancé"))
        self.assertIn("[conversion_pdf] docbuilder", str(contexte.exception.diagnostics))

    def test_delai_depasse(self) -> None:
        with self.assertRaises(ErreurMogen) as contexte:
            self.lancer(subprocess.TimeoutExpired("docbuilder.exe", 30))
        self.assertIn("30 s", str(contexte.exception.diagnostics))

    def test_trouver_docbuilder(self) -> None:
        outils = self.dossier / "outils"
        profond = outils / "Doc builder" / "DocumentBuilder-x64" / "docbuilder.exe"
        profond.parent.mkdir(parents=True)
        profond.write_bytes(b"")
        self.assertEqual(conversion_pdf.trouver_docbuilder(outils), profond)
        moins_profond = outils / "Doc builder" / "DocBuilder.exe"   # casse ignorée
        moins_profond.write_bytes(b"")
        self.assertEqual(conversion_pdf.trouver_docbuilder(outils), moins_profond)
        self.assertIsNone(conversion_pdf.trouver_docbuilder(self.dossier / "absent"))
        self.assertIsNone(conversion_pdf.trouver_docbuilder(outils, profondeur=0))


# ---------------------------------------------------------------------------
# Boîte des préférences
# ---------------------------------------------------------------------------

class TestDialoguePreferences(BaseTemporaire):

    def setUp(self) -> None:
        super().setUp()
        from mogen.gui import apparence
        self.apparence = apparence
        self.addCleanup(retirer_feuille_de_style)
        self.addCleanup(apparence.appliquer_apparence, APPLICATION, "systeme", 0)
        self.toml.write_text("[packs]\ndossier = 'packs'\ndefaut = 'exemple'\n"
                             "[conversion_pdf]\n# moteur = \"word\"\ndelai = 120\n",
                             encoding="utf-8")
        self.configuration = charger_configuration(self.toml)
        self.messages: list[str] = []
        for nom in ("warning", "information", "critical"):
            patch = mock.patch.object(
                QMessageBox, nom,
                side_effect=lambda _p, _t, texte, *a, **k: self.messages.append(texte))
            patch.start()
            self.addCleanup(patch.stop)

    def dialogue(self, packs=("exemple", "entreprise")):
        from mogen.gui.dialogue_preferences import DialoguePreferences
        boite = DialoguePreferences(None, self.configuration, list(packs), self.toml)
        self.addCleanup(boite.deleteLater)
        return boite

    def test_valeurs_affichees_et_aucun_changement(self) -> None:
        boite = self.dialogue()
        self.assertEqual(boite.moteur.currentData(), "word")
        self.assertEqual(boite.delai.value(), 120)
        self.assertEqual(boite.pack_defaut.currentText(), "exemple")
        self.assertEqual(boite.theme.currentData(), "systeme")
        self.assertEqual(boite.taille_choisie(), 0)
        self.assertEqual(boite.changements(), {})
        avant = self.toml.read_bytes()
        boite.accept()
        self.assertEqual(self.toml.read_bytes(), avant)    # rien à écrire
        self.assertIs(boite.nouvelle_configuration, self.configuration)

    def test_seuls_les_changements_sont_ecrits(self) -> None:
        boite = self.dialogue()
        boite.moteur.setCurrentIndex(boite.moteur.findData("libreoffice"))
        boite.libreoffice.champ.setText(str(self.dossier / "LO" / "soffice.exe"))
        boite.theme.setCurrentIndex(boite.theme.findData("sombre"))
        boite.taille_texte.setValue(12)
        self.assertEqual(set(boite.changements()), {
            ("conversion_pdf", "moteur"), ("conversion_pdf", "libreoffice"),
            ("interface", "theme"), ("interface", "taille_texte")})
        boite.accept()
        self.assertEqual(self.messages, [])
        nouvelle = boite.nouvelle_configuration
        self.assertEqual(nouvelle.moteur_pdf, "libreoffice")
        self.assertEqual(nouvelle.chemin_libreoffice, self.dossier / "LO" / "soffice.exe")
        self.assertEqual((nouvelle.theme, nouvelle.taille_texte), ("sombre", 12))
        self.assertFalse(boite.redemarrage_necessaire)
        texte = self.toml.read_text(encoding="utf-8")
        self.assertIn("moteur = 'libreoffice'", texte)
        self.assertNotIn("powershell", texte)                # réglage non modifié : absent
        self.assertIn(f"libreoffice = '{os.path.join('LO', 'soffice.exe')}'", texte)  # relatif

    def test_reglage_refuse(self) -> None:
        boite = self.dialogue()
        boite.bibliotheque.champ.setText("Docs")
        boite.diffusion.champ.setText(os.path.join("Docs", "Diffusion"))
        avant = self.toml.read_bytes()
        boite.accept()
        self.assertIn("doublons", self.messages[-1])
        self.assertIsNone(boite.nouvelle_configuration)
        self.assertEqual(self.toml.read_bytes(), avant)

    def test_bibliotheque_demande_un_redemarrage(self) -> None:
        boite = self.dialogue()
        boite.bibliotheque.champ.setText("Docs")
        boite.accept()
        self.assertTrue(boite.redemarrage_necessaire)
        self.assertEqual(boite.nouvelle_configuration.dossier_bibliotheque,
                         self.dossier / "Docs")
        # Champ vidé ensuite : réglage retiré (ligne en commentaire).
        self.configuration = boite.nouvelle_configuration
        boite = self.dialogue()
        self.assertEqual(boite.bibliotheque.texte(), "Docs")
        boite.bibliotheque.champ.clear()
        boite.accept()
        self.assertIsNone(boite.nouvelle_configuration.dossier_bibliotheque)
        self.assertIn("# dossier = 'Docs'", self.toml.read_text(encoding="utf-8"))

    def test_annuler_retablit_l_apparence(self) -> None:
        boite = self.dialogue()
        boite.theme.setCurrentIndex(boite.theme.findData("sombre"))   # aperçu immédiat
        from mogen.gui.apparence import style_de_base
        self.assertEqual(style_de_base(APPLICATION).lower(), "fusion")
        avant = self.toml.read_bytes()
        boite.reject()
        self.assertEqual(self.toml.read_bytes(), avant)
        couleur = APPLICATION.palette().color(QPalette.ColorRole.Window)
        self.assertGreater(couleur.lightness(), 128)                  # de nouveau clair

    def test_lignes_selon_le_moteur_et_detection(self) -> None:
        programme = self.dossier / "outils" / "Doc builder" / "docbuilder.exe"
        programme.parent.mkdir(parents=True)
        programme.write_bytes(b"")
        boite = self.dialogue()
        formulaire = boite.formulaire_pdf
        self.assertTrue(formulaire.isRowVisible(boite.powershell))
        self.assertFalse(formulaire.isRowVisible(boite.docbuilder))
        boite.moteur.setCurrentIndex(boite.moteur.findData("docbuilder"))
        self.assertFalse(formulaire.isRowVisible(boite.powershell))
        self.assertTrue(formulaire.isRowVisible(boite.docbuilder))
        self.assertIn("filigrane", boite.explication_moteur.text())
        # Champ vide : docbuilder.exe trouvé dans outils/, écrit en relatif.
        self.assertEqual(boite.docbuilder.texte(),
                         os.path.join("outils", "Doc builder", "docbuilder.exe"))
        boite.accept()
        self.assertEqual(boite.nouvelle_configuration.chemin_docbuilder, programme)

    def test_detection_sans_resultat(self) -> None:
        boite = self.dialogue()
        with mock.patch.object(conversion_pdf, "trouver_docbuilder", return_value=None):
            self.assertIsNone(boite.detecter_docbuilder())
        self.assertIn("pas été trouvé", self.messages[-1])

    def test_tester_la_conversion(self) -> None:
        boite = self.dialogue()
        faux = FauxConvertisseur()
        with mock.patch.object(conversion_pdf, "convertisseur_depuis_configuration",
                               return_value=faux) as fabrique, \
                mock.patch.object(QMessageBox, "exec", return_value=0):
            pdf = boite.tester_conversion()
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        # Réglages affichés (non enregistrés) utilisés pour le test.
        self.assertEqual(fabrique.call_args.args[0].delai_pdf, 120)
        # Word d'essai (le convertisseur en reçoit une copie, déjà supprimée).
        docx = boite._dossiers_essai[0] / "essai_conversion.docx"
        self.assertEqual(faux.appels[0][0].name, docx.name)
        with zipfile.ZipFile(docx) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("TOC", xml)
        self.assertIn("Sommaire non mis à jour par le moteur.", xml)
        boite.reject()
        self.assertFalse(pdf.exists())                 # fichiers d'essai supprimés

    def test_tester_sans_reglage(self) -> None:
        boite = self.dialogue()
        boite.moteur.setCurrentIndex(boite.moteur.findData("libreoffice"))
        self.assertIsNone(boite.tester_conversion())
        self.assertIn("soffice.exe", self.messages[-1])


# ---------------------------------------------------------------------------
# Apparence
# ---------------------------------------------------------------------------

class TestApparence(unittest.TestCase):

    def setUp(self) -> None:
        from mogen.gui import apparence
        self.apparence = apparence
        self.addCleanup(retirer_feuille_de_style)
        self.addCleanup(apparence.appliquer_apparence, APPLICATION, "systeme", 0)

    def test_sombre_puis_clair(self) -> None:
        # Depuis D70, Fusion dans les deux thèmes (avant : natif en clair).
        police = APPLICATION.font().pointSize()
        self.assertEqual(self.apparence.appliquer_apparence(APPLICATION, "sombre", 14), "sombre")
        self.assertEqual(self.apparence.style_de_base(APPLICATION).lower(), "fusion")
        fond = APPLICATION.palette().color(QPalette.ColorRole.Window)
        texte = APPLICATION.palette().color(QPalette.ColorRole.WindowText)
        self.assertLess(fond.lightness(), 80)
        self.assertGreater(texte.lightness(), 180)
        self.assertEqual(APPLICATION.font().pointSize(), 14)
        self.assertEqual(self.apparence.appliquer_apparence(APPLICATION, "clair", 0), "clair")
        self.assertEqual(self.apparence.style_de_base(APPLICATION).lower(), "fusion")
        fond = APPLICATION.palette().color(QPalette.ColorRole.Window)
        self.assertGreater(fond.lightness(), 200)
        self.assertEqual(APPLICATION.font().pointSize(), police)

    def test_theme_inconnu_comme_le_systeme(self) -> None:
        self.assertIn(self.apparence.appliquer_apparence(APPLICATION, "bleu"),
                      ("clair", "sombre"))


# ---------------------------------------------------------------------------
# Fenêtre (nécessite tout MOGen : ignoré si un module manque)
# ---------------------------------------------------------------------------

try:
    from tests.exemples_mogen import ARCHIVE_CORRECTE, ContexteFenetre  # noqa: E402
    FENETRE_DISPONIBLE = True
except ImportError:  # copie partielle de MOGen
    FENETRE_DISPONIBLE = False


@unittest.skipUnless(FENETRE_DISPONIBLE, "modules de l'éditeur absents")
class TestFenetrePreferences(BaseTemporaire):

    def test_action_et_application(self) -> None:
        import shutil
        from mogen.gui import dialogue_preferences
        contexte = ContexteFenetre(self)
        configuration = self.lire("[packs]\ndossier = 'packs'\n")
        fenetre = contexte.fenetre(configuration=configuration)
        self.assertEqual(fenetre.action_preferences.shortcut().toString(), "Ctrl+,")
        archive = Path(shutil.copy2(ARCHIVE_CORRECTE, contexte.dossier / "PRO-012.mogen"))
        onglet = fenetre.ouvrir(archive)
        self.assertIsNotNone(onglet, contexte.messages)

        def executer(boite) -> int:
            boite.diffusion.champ.setText("Diffusion")
            boite.moteur.setCurrentIndex(boite.moteur.findData("libreoffice"))
            boite.libreoffice.champ.setText("soffice.exe")
            boite.accept()
            return boite.result()

        with mock.patch.object(dialogue_preferences.DialoguePreferences, "exec", executer):
            nouvelle = fenetre.ouvrir_preferences()
        self.assertIsNotNone(nouvelle, contexte.messages)
        self.assertEqual(fenetre.configuration.moteur_pdf, "libreoffice")
        self.assertEqual(fenetre.dossier_diffusion, self.dossier / "Diffusion")
        self.assertEqual(onglet.dossier_diffusion, self.dossier / "Diffusion")
        self.assertIsInstance(fenetre._convertisseur(), conversion_pdf.ConvertisseurLibreOffice)


if __name__ == "__main__":
    unittest.main()
