"""
Tests du choix du pack par document (D35) : clé « pack: » (lecteur,
écrivain), catalogue des packs (pack.CataloguePacks), vérification avec le
pack du document (pack.verifier_fichier_avec_pack) et ligne de commande.

Nécessite ruamel.yaml, sinon ignorés. Lancement : tests.bat test_catalogue
"""

import io
import os
import shutil
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
#: Exemple PRO-012 : ``document.yaml`` extrait (cœur, D42) et archive (ligne
#: de commande, D46).
from tests.exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE,
    EXEMPLE_CORRECT,
    creer_archive_depuis_texte,
)

if RUAMEL:
    from mogen.ecrivain import texte_yaml
    from mogen.erreurs import ErreurConfiguration
    from mogen.lecteur import lire_texte
    from mogen.modele import nom_pack_valide
    from mogen.pack import CataloguePacks, verifier_fichier_avec_pack


def creer_packs(racine: Path) -> Path:
    """Dossier de packs de test : « exemple » et « procedure » (révisions en nombres)."""
    packs = racine / "packs"
    shutil.copytree(PACK_EXEMPLE, packs / "exemple")
    shutil.copytree(PACK_EXEMPLE, packs / "procedure")
    structure = packs / "procedure" / "structure.yaml"
    texte = structure.read_text(encoding="utf-8")
    structure.write_text(texte.replace("nom: mode-operatoire", "nom: procedure")
                         .replace("revision: lettres", "revision: nombres"), encoding="utf-8")
    (packs / "pas-un-pack").mkdir()  # dossier sans structure.yaml : ignoré
    return packs


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestClePack(unittest.TestCase):
    """Lecture et réécriture fidèle de la clé « pack: »."""

    def test_lecture(self):
        resultat = lire_texte("pack: entreprise\nmetadonnees:\n  reference: A\n", "a.yaml")
        self.assertEqual(resultat.document.pack, "entreprise")
        self.assertEqual(resultat.document.position_pack.ligne, 1)
        self.assertEqual(list(resultat.diagnostics), [])

    def test_absente(self):
        self.assertIsNone(lire_texte("metadonnees:\n  reference: A\n").document.pack)

    def test_invalide_signalee_et_conservee(self):
        texte = "pack: mon pack/2\nmetadonnees:\n  reference: A\n"
        resultat = lire_texte(texte)
        self.assertIsNone(resultat.document.pack)
        self.assertIn("nom de pack invalide", next(iter(resultat.diagnostics)).message)
        self.assertEqual(texte_yaml(resultat.document, resultat.source), texte)

    def test_ajout_en_tete_modification_retrait(self):
        texte = "# Commentaire d'en-tête\nmetadonnees:\n  reference: A\n"
        resultat = lire_texte(texte)
        resultat.document.pack = "entreprise"
        avec = texte_yaml(resultat.document, resultat.source)
        self.assertEqual(avec, "# Commentaire d'en-tête\npack: entreprise\n"
                               "metadonnees:\n  reference: A\n")
        relu = lire_texte(avec)
        relu.document.pack = "usine"
        self.assertIn("pack: usine\n", texte_yaml(relu.document, relu.source))
        relu.document.pack = None
        self.assertEqual(texte_yaml(relu.document, relu.source), texte)

    def test_noms_valides(self):
        for nom in ("exemple", "Pack_Usine-2", "v1.2"):
            self.assertTrue(nom_pack_valide(nom), nom)
        for nom in ("", "../x", "a b", "é", "-a", "a/b"):
            self.assertFalse(nom_pack_valide(nom), nom)


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestCatalogue(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        self.packs = creer_packs(self.racine)
        self.catalogue = CataloguePacks(self.packs, "exemple")

    def tearDown(self):
        self._tmp.cleanup()

    def document(self, entete: str = ""):
        """Copie de PRO-012 extrait (avec ses images), précédée de ``entete``.

        Le cœur travaille sur un dossier (D42) : copie du dossier d'extraction
        de l'exemple, avec son ``document.yaml``.
        """
        dossier = self.racine / "doc"
        if not dossier.exists():
            shutil.copytree(EXEMPLE_CORRECT.parent, dossier)
        texte = entete + EXEMPLE_CORRECT.read_text(encoding="utf-8")
        chemin = dossier / EXEMPLE_CORRECT.name
        chemin.write_text(texte, encoding="utf-8")
        return chemin

    def test_noms(self):
        self.assertEqual(self.catalogue.noms(), ["exemple", "procedure"])
        self.assertEqual(CataloguePacks(self.racine / "absent", "x").noms(), [])

    def test_pack_du_document(self):
        resultat = lire_texte("metadonnees:\n  reference: A\n")
        self.assertEqual(self.catalogue.pack_pour(resultat.document).nom, "exemple")
        resultat.document.pack = "procedure"
        self.assertEqual(self.catalogue.pack_pour(resultat.document).nom, "procedure")

    def test_pack_introuvable(self):
        resultat = lire_texte("metadonnees:\n  reference: A\npack: usine\n", "a.yaml")
        with self.assertRaises(ErreurConfiguration) as contexte:
            self.catalogue.pack_pour(resultat.document)
        diagnostic = next(iter(contexte.exception.diagnostics))
        self.assertIn("packs installés : exemple, procedure", diagnostic.message)
        self.assertEqual(diagnostic.position.ligne, 3)

    def test_cache_relu_si_le_pack_change(self):
        premier = self.catalogue.charger("procedure")
        self.assertIs(self.catalogue.charger("procedure"), premier)
        structure = self.packs / "procedure" / "structure.yaml"
        structure.write_text(structure.read_text(encoding="utf-8").replace(
            "nom: procedure", "nom: procedure-v2"), encoding="utf-8")
        # Date de modification forcée : certains systèmes de fichiers ont une
        # précision d'une seconde.
        futur = time.time() + 5
        os.utime(structure, (futur, futur))
        self.assertEqual(self.catalogue.charger("procedure").structure.nom, "procedure-v2")

    def test_verification_avec_le_pack_du_document(self):
        # PRO-012 a des révisions A et B : correct pour « exemple », pas pour
        # « procedure » (nombres).
        resultat, pack = verifier_fichier_avec_pack(self.document(), self.catalogue)
        self.assertEqual((pack.nom, list(resultat.diagnostics)), ("exemple", []))
        resultat, pack = verifier_fichier_avec_pack(self.document("pack: procedure\n"),
                                                    self.catalogue)
        self.assertEqual(pack.nom, "procedure")
        self.assertTrue(resultat.diagnostics.contient_erreurs)

    def test_verification_pack_introuvable(self):
        resultat, pack = verifier_fichier_avec_pack(self.document("pack: usine\n"),
                                                    self.catalogue)
        self.assertIsNone(pack)
        erreurs = resultat.diagnostics.erreurs
        self.assertEqual(len(erreurs), 1)  # validé avec le pack par défaut : rien d'autre
        self.assertEqual(str(erreurs[0].position), "document.yaml:1")

    def test_pack_force(self):
        forcé = self.catalogue.charger("exemple")
        resultat, pack = verifier_fichier_avec_pack(self.document("pack: usine\n"),
                                                    self.catalogue, forcé)
        self.assertEqual((pack.nom, list(resultat.diagnostics)), ("exemple", []))


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestLigneDeCommande(unittest.TestCase):

    def setUp(self):
        from unittest import mock
        from mogen.config import Configuration
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        packs = creer_packs(self.racine)
        self._remplacement = mock.patch("mogen.cli.charger_configuration",
                                        return_value=Configuration(packs, "exemple"))
        self._remplacement.start()

    def tearDown(self):
        self._remplacement.stop()
        self._tmp.cleanup()

    def executer(self, *arguments):
        from mogen.cli import main
        sortie = io.StringIO()
        with redirect_stdout(sortie):
            code = main([str(a) for a in arguments])
        return code, sortie.getvalue()

    def test_pack_introuvable_erreur_du_document(self):
        # Document .mogen dont la clé « pack: » vise un pack absent ; le
        # message nomme l'archive (D46).
        chemin = creer_archive_depuis_texte(
            self.racine / "a.mogen",
            "pack: usine\n" + EXEMPLE_CORRECT.read_text(encoding="utf-8"))
        code, texte = self.executer("verifier", chemin)
        self.assertEqual(code, 1)
        self.assertIn("a.mogen:1 : pack « usine » introuvable", texte)

    def test_detail_affiche_le_pack(self):
        code, texte = self.executer("verifier", ARCHIVE_CORRECTE, "--detail")
        self.assertEqual(code, 0)
        self.assertIn("=== Pack : (par défaut) ===", texte)


if __name__ == "__main__":
    unittest.main()
