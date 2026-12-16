"""
test_existants.py — Documents existants hors MOGen et fiches « épouvantails » (D65, étape 21).

Vérifie :
- la lecture du nom des fichiers d'origine (« Titre - REF.pdf »,
  « Titre -REF.docx », dernier tiret, références hors format refusées) ;
- l'import (``existants.importer``) : création d'un épouvantail par
  référence (Word et PDF ensemble, PRO12 = PRO012), chemins relatifs dans la
  bibliothèque et absolus ailleurs, fichiers temporaires de Word ignorés,
  noms non reconnus listés ;
- les règles validées par l'auteur : rien pour une référence déjà dans MOGen,
  indice et titre corrigé gardés au réimport, titre qui suit le nom tant
  qu'il n'est pas corrigé, origine disparue = fiche gardée avec
  avertissement, dossier inaccessible sans effet ;
- l'épouvantail dans la bibliothèque : doublon de référence (message qui le
  dit), numérotation automatique, documents cités ``[[doc:…]]`` ;
- la modification d'une fiche (commentaires gardés) ;
- le réglage ``[bibliotheque] dossiers_existants`` de ``mogen.toml``
  (lecture, erreurs, écriture par les préférences, liste sur plusieurs
  lignes) ;
- la ligne de commande ``mogen bibliotheque importer``.

Conventions (voir ``exemples_mogen``) : tout se passe dans des dossiers
temporaires. Les « Word » et « PDF » d'origine sont de petits fichiers
quelconques : l'import ne lit jamais leur contenu.
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mogen import cli, config, existants  # noqa: E402
from mogen.bibliotheque import Bibliotheque  # noqa: E402
from mogen.config import Configuration, charger_configuration  # noqa: E402
from mogen.erreurs import ErreurConfiguration  # noqa: E402
from mogen.existants import (  # noqa: E402
    AVERTISSEMENT_ORIGINE_ABSENTE,
    SOUS_DOSSIER_EXISTANTS,
    analyser_nom,
    importer,
    lire_existant,
    modifier_existant,
)

from .exemples_mogen import lancer_cli  # noqa: E402
from .test_references import creer_document, document_de  # noqa: E402


def creer_origine(chemin: Path, contenu: bytes = b"document d'origine") -> Path:
    """Faux document d'origine (le contenu n'est jamais lu par l'import)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(contenu)
    return chemin


class TestNomDeFichier(unittest.TestCase):

    def test_formes_reconnues(self):
        self.assertEqual(analyser_nom("Démontage du carter - PRO12.pdf"),
                         ("Démontage du carter", "PRO12"))
        self.assertEqual(analyser_nom("Réglage broche -DOC012.docx"),
                         ("Réglage broche", "DOC012"))
        # Dernier tiret : le titre peut contenir des tirets.
        self.assertEqual(analyser_nom("Montage - réglage du frein - MO07.doc"),
                         ("Montage - réglage du frein", "MO07"))

    def test_formes_refusees(self):
        for nom in ("Sans référence.pdf", "Titre - PRO-012.pdf", "Titre - pro12.pdf",
                    "Titre - P12.pdf", "Titre - PRO1234.pdf", " - PRO12.pdf", "PRO12.pdf"):
            with self.subTest(nom=nom):
                self.assertIsNone(analyser_nom(nom))


class BaseImport(unittest.TestCase):
    """Bibliothèque temporaire avec un document MOGen PRO012, et un « serveur »
    (dossier hors de la bibliothèque) de documents existants."""

    def setUp(self):
        temporaire = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)
        self.dossier = self.racine / "bibliotheque"
        self.carter = creer_document(self.dossier / "Presses" / "PRO012_carter.mogen", "PRO012")
        self.serveur = self.racine / "serveur"
        self.serveur.mkdir()
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.actualiser()

    def importer(self, *dossiers: Path):
        return importer(self.bibliotheque, list(dossiers) or [self.serveur])

    def epouvantail(self, reference: str) -> Path:
        return self.dossier / SOUS_DOSSIER_EXISTANTS / f"{reference}.mogenref"


class TestImport(BaseImport):

    def test_creation_et_fiche_d_index(self):
        origine = creer_origine(self.serveur / "Atelier" / "Réglage de la broche - PRO20.pdf")
        rapport = self.importer()
        self.assertEqual(rapport.crees, ["PRO20"])
        self.assertEqual(rapport.fichiers_lus, 1)
        # Nom de l'épouvantail sur 3 chiffres ; référence telle qu'écrite.
        existant = lire_existant(self.epouvantail("PRO020"))
        self.assertEqual(existant.reference, "PRO20")
        self.assertEqual(existant.titre, "Réglage de la broche")
        self.assertEqual(existant.indice, "")
        # Hors de la bibliothèque : chemin absolu.
        self.assertEqual(existant.fichiers, [str(origine)])
        fiche = self.bibliotheque.document_portant("PRO020")
        self.assertTrue(fiche.est_existant)
        self.assertEqual(fiche.chemin, f"{SOUS_DOSSIER_EXISTANTS}/PRO020.mogenref")
        self.assertEqual(fiche.titre, "Réglage de la broche")
        self.assertEqual(fiche.avertissement, "")
        # Le fichier d'origine n'est pas touché.
        self.assertEqual(origine.read_bytes(), b"document d'origine")

    def test_word_et_pdf_une_seule_fiche(self):
        creer_origine(self.serveur / "Graissage - MO07.docx")
        creer_origine(self.serveur / "Graissage - MO007.pdf")  # même document (D64)
        rapport = self.importer()
        self.assertEqual(len(rapport.crees), 1)
        existant = lire_existant(self.epouvantail("MO007"))
        self.assertEqual(len(existant.fichiers), 2)
        presents = existants.fichiers_presents(self.dossier, existant)
        self.assertEqual(presents[0].suffix, ".docx")  # le Word d'abord (double-clic)

    def test_chemin_relatif_dans_la_bibliotheque(self):
        creer_origine(self.dossier / "Anciens" / "Graissage - MO07.pdf")
        self.importer(self.dossier / "Anciens")
        self.assertEqual(lire_existant(self.epouvantail("MO007")).fichiers,
                         ["Anciens/Graissage - MO07.pdf"])

    def test_temporaires_et_noms_non_reconnus(self):
        creer_origine(self.serveur / "~$Graissage - MO07.docx")
        creer_origine(self.serveur / ".cache - MO08.pdf")
        creer_origine(self.serveur / "notes.txt")
        creer_origine(self.serveur / "Sans référence.pdf")
        rapport = self.importer()
        self.assertEqual(rapport.crees, [])
        self.assertEqual(rapport.fichiers_lus, 1)
        self.assertEqual(rapport.hors_regle, [str(self.serveur / "Sans référence.pdf")])
        self.assertIn("Nom non reconnu", "\n".join(rapport.details()))

    def test_reference_deja_dans_mogen(self):
        creer_origine(self.serveur / "Démontage du carter - PRO12.pdf")
        rapport = self.importer()
        self.assertEqual(rapport.crees, [])
        self.assertEqual(rapport.deja_repris, ["PRO012"])
        self.assertFalse((self.dossier / SOUS_DOSSIER_EXISTANTS).exists())
        self.assertIn("1 déjà dans MOGen", rapport.resume())

    def test_reimport_garde_indice_et_titre_corrige(self):
        creer_origine(self.serveur / "Graissage - MO07.pdf")
        creer_origine(self.serveur / "Vidange - MO08.pdf")
        self.importer()
        modifier_existant(self.epouvantail("MO007"), titre="Graissage des paliers",
                          indice="B")
        modifier_existant(self.epouvantail("MO008"), indice="C")
        # Les fichiers sont renommés sur le serveur.
        (self.serveur / "Graissage - MO07.pdf").rename(self.serveur / "Graissage v2 - MO07.pdf")
        (self.serveur / "Vidange - MO08.pdf").rename(self.serveur / "Vidange moteur - MO08.pdf")
        rapport = self.importer()
        self.assertEqual(sorted(rapport.mis_a_jour), ["MO07", "MO08"])
        graissage = lire_existant(self.epouvantail("MO007"))
        self.assertEqual(graissage.titre, "Graissage des paliers")  # correction gardée
        self.assertEqual(graissage.titre_lu, "Graissage v2")
        self.assertEqual(graissage.indice, "B")
        self.assertEqual(graissage.fichiers, [str(self.serveur / "Graissage v2 - MO07.pdf")])
        vidange = lire_existant(self.epouvantail("MO008"))
        self.assertEqual(vidange.titre, "Vidange moteur")  # pas corrigé : suit le nom
        self.assertEqual(vidange.indice, "C")
        self.assertEqual(self.bibliotheque.document_portant("MO08").revision, "C")
        # Troisième import sans changement : rien d'écrit.
        rapport = self.importer()
        self.assertEqual((rapport.mis_a_jour, rapport.inchanges), ([], 2))

    def test_origine_disparue_fiche_gardee(self):
        origine = creer_origine(self.serveur / "Graissage - MO07.pdf")
        self.importer()
        origine.unlink()
        rapport = self.importer()
        self.assertEqual(rapport.origines_absentes, ["MO07"])
        self.assertTrue(self.epouvantail("MO007").is_file())
        self.assertEqual(lire_existant(self.epouvantail("MO007")).fichiers, [str(origine)])
        fiche = self.bibliotheque.document_portant("MO07")
        self.assertEqual(fiche.avertissement, AVERTISSEMENT_ORIGINE_ABSENTE)

    def test_dossier_inaccessible_sans_effet(self):
        autre = self.racine / "autre_serveur"
        creer_origine(autre / "Graissage - MO07.pdf")
        self.importer(self.serveur, autre)
        contenu = self.epouvantail("MO007").read_bytes()
        # Le second serveur est « éteint » : rien ne change pour ses fiches.
        (autre / "Graissage - MO07.pdf").unlink()
        autre.rmdir()
        rapport = self.importer(self.serveur, autre)
        self.assertEqual(rapport.inaccessibles, [str(autre)])
        self.assertEqual(rapport.origines_absentes, [])  # raison déjà donnée
        self.assertEqual(self.epouvantail("MO007").read_bytes(), contenu)  # fiche intacte
        self.assertIn("Dossier inaccessible", rapport.details()[0])

    def test_titres_differents_signales(self):
        ancien = creer_origine(self.serveur / "Graissage - MO07.pdf")
        os.utime(ancien, (time.time() - 3600, time.time() - 3600))
        creer_origine(self.serveur / "Graissage des paliers - MO07.docx")
        rapport = self.importer()
        self.assertEqual(rapport.titres_differents, ["MO07"])
        # Titre du fichier le plus récent.
        self.assertEqual(lire_existant(self.epouvantail("MO007")).titre,
                         "Graissage des paliers")

    def test_epouvantail_deplace_retrouve(self):
        creer_origine(self.serveur / "Graissage - MO07.pdf")
        self.importer()
        rangement = self.dossier / "Graissage" / "MO007.mogenref"
        rangement.parent.mkdir()
        self.epouvantail("MO007").rename(rangement)
        rapport = self.importer()
        self.assertEqual(rapport.crees, [])
        self.assertFalse(self.epouvantail("MO007").exists())

    def test_sans_dossier_regle(self):
        with self.assertRaises(ErreurConfiguration) as contexte:
            importer(self.bibliotheque, [])
        self.assertIn("dossiers_existants", str(contexte.exception.diagnostics))

    def test_doublon_mogen_et_epouvantail_signale(self):
        creer_origine(self.serveur / "Graissage - MO07.pdf")
        self.importer()
        creer_document(self.dossier / "MO007_graissage.mogen", "MO007")
        rapport = self.importer()
        self.assertEqual(rapport.doublons_mogen, ["MO07"])
        self.assertEqual(rapport.deja_repris, ["MO007"])


class TestEpouvantailDansLaBibliotheque(BaseImport):

    def setUp(self):
        super().setUp()
        creer_origine(self.serveur / "Réglage de la broche - PRO20.pdf")
        self.importer()

    def test_doublon_refuse_et_explique(self):
        nouveau = creer_document(self.dossier / "PRO020_broche.mogen", "PRO020")
        erreurs = [d for d in self.bibliotheque.controler_reference(document_de(nouveau),
                                                                    nouveau) if d.est_erreur]
        self.assertEqual(len(erreurs), 1)
        self.assertIn("document existant « Réglage de la broche »", erreurs[0].message)
        self.assertIn("hors MOGen", erreurs[0].message)
        self.assertIsNotNone(self.bibliotheque.reference_en_double(document_de(nouveau), nouveau))

    def test_numerotation_compte_les_existants(self):
        self.bibliotheque.activer_numerotation(True)
        self.assertEqual(self.bibliotheque.prochaine_reference("PRO"), "PRO021")

    def test_document_cite_trouve(self):
        from mogen.lecteur import lire_texte
        from .exemples_mogen import texte_archive
        def avertissements(reference: str) -> list[str]:
            texte = texte_archive(self.carter).replace(
                "texte: Couper", f"texte: Voir [[doc:{reference}]]. Couper", 1)
            document = lire_texte(texte, "x.mogen").document
            return [d.message for d in
                    self.bibliotheque.controler_references_documents(document, None)]

        self.assertEqual(avertissements("PRO20"), [])
        self.assertEqual(avertissements("PRO020"), [])  # même document (D64)
        self.assertEqual(len(avertissements("PRO21")), 1)  # témoin : inconnu

    def test_actualiser_garde_les_epouvantails(self):
        rapport = Bibliotheque(self.dossier).actualiser()
        self.assertEqual(rapport.nombre, 2)
        self.assertTrue(self.bibliotheque.rechercher("broche")[0].est_existant)

    def test_modifier_garde_les_commentaires(self):
        chemin = self.epouvantail("PRO020")
        chemin.write_text(chemin.read_text(encoding="utf-8")
                          + "# remarque ajoutée à la main\n", encoding="utf-8")
        modifier_existant(chemin, indice="D")
        texte = chemin.read_text(encoding="utf-8")
        self.assertIn("# remarque ajoutée à la main", texte)
        self.assertIn("Document existant hors MOGen", texte)  # en-tête gardé
        self.assertEqual(lire_existant(chemin).indice, "D")
        # Titre vidé : retour au titre lu dans le nom du fichier.
        modifier_existant(chemin, titre="Autre titre")
        self.assertEqual(modifier_existant(chemin, titre="").titre, "Réglage de la broche")

    def test_epouvantail_illisible(self):
        chemin = self.epouvantail("PRO020")
        chemin.write_text("reference: [abîmé", encoding="utf-8")
        self.bibliotheque.actualiser()
        fiche = self.bibliotheque.fiche_de(chemin)
        self.assertTrue(fiche.est_existant)
        self.assertIn("YAML invalide", fiche.probleme)


class TestConfiguration(unittest.TestCase):

    def setUp(self):
        temporaire = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.dossier = Path(temporaire.name)
        self.fichier = self.dossier / "mogen.toml"

    def test_lecture(self):
        # Chemin absolu propre au système (lecteur sous Windows), hors du
        # dossier de mogen.toml : gardé tel quel.
        ailleurs = Path(tempfile.gettempdir()).resolve() / "serveur-mo"
        self.fichier.write_text("[bibliotheque]\ndossier = 'biblio'\n"
                                f"dossiers_existants = ['anciens', '{ailleurs}']\n",
                                encoding="utf-8")
        reglages = charger_configuration(self.fichier)
        self.assertEqual(reglages.dossiers_existants, (self.dossier / "anciens", ailleurs))

    def test_absent_ou_invalide(self):
        self.fichier.write_text("[bibliotheque]\ndossier = 'biblio'\n", encoding="utf-8")
        self.assertEqual(charger_configuration(self.fichier).dossiers_existants, ())
        for valeur in ("'anciens'", "['']", "[1]"):
            with self.subTest(valeur=valeur):
                self.fichier.write_text(f"[bibliotheque]\ndossiers_existants = {valeur}\n",
                                        encoding="utf-8")
                with self.assertRaises(ErreurConfiguration) as contexte:
                    charger_configuration(self.fichier)
                self.assertIn("liste de chemins", str(contexte.exception.diagnostics))

    def test_ecriture_et_retrait(self):
        self.fichier.write_text("[bibliotheque]\n# dossier = 'x'\n"
                                "dossiers_existants = [\n  'a',\n  'b',\n]\n\n[diffusion]\n",
                                encoding="utf-8")
        reglages = config.modifier_configuration(
            {("bibliotheque", "dossiers_existants"): ["\\\\serveur\\MO", "D:\\Anciens"]},
            self.fichier)
        texte = self.fichier.read_text(encoding="utf-8")
        self.assertIn("dossiers_existants = ['\\\\serveur\\MO', 'D:\\Anciens']", texte)
        self.assertNotIn("'a'", texte)  # ancienne liste sur plusieurs lignes remplacée
        self.assertEqual(len(reglages.dossiers_existants), 2)
        config.modifier_configuration({("bibliotheque", "dossiers_existants"): None},
                                      self.fichier)
        self.assertEqual(charger_configuration(self.fichier).dossiers_existants, ())
        self.assertIn("# dossiers_existants = ", self.fichier.read_text(encoding="utf-8"))

    def test_fichier_livre_valide(self):
        # Le mogen.toml du poste décrit le réglage : en commentaire (fichier
        # livré) ou déjà activé par l'utilisateur (1.6.1 : le test exigeait le
        # commentaire et échouait dès que le réglage était rempli ; aucun test
        # ne doit dépendre des réglages du poste).
        texte = (config.DOSSIER_PRINCIPAL / "mogen.toml").read_text(encoding="utf-8")
        self.assertRegex(texte, r"(?m)^(# )?dossiers_existants = ")


class TestLigneDeCommande(BaseImport):

    def configuration(self) -> Configuration:
        return Configuration(dossier_packs=DOSSIER_PACKS_TEST,
                             pack_defaut="exemple", dossier_bibliotheque=self.dossier,
                             dossiers_existants=(self.serveur,))

    def test_importer_puis_lister(self):
        creer_origine(self.serveur / "Graissage - MO07.pdf")
        creer_origine(self.serveur / "Sans référence.pdf")
        with mock.patch.object(cli, "charger_configuration", return_value=self.configuration()):
            code, sortie = lancer_cli("bibliotheque", "importer")
            self.assertEqual(code, 0)
            self.assertIn("1 fiche créée", sortie)
            self.assertIn("Nom non reconnu", sortie)
            code, sortie = lancer_cli("bibliotheque", "lister")
        self.assertIn("[existant]", sortie)
        self.assertIn("Graissage", sortie)


if __name__ == "__main__":
    unittest.main()
