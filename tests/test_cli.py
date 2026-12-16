"""
Tests de mogen/cli.py — commande « verifier » et codes de sortie.

Nécessite ruamel.yaml (installer_dependances.bat), sinon ignorés.

Lancement : tests.bat test_cli   (ou tests.bat pour tout lancer)
"""

import unittest
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

from mogen.cli import CODE_ERREUR_UTILISATION, CODE_ERREURS_DOCUMENT, CODE_OK

#: Archives d'exemple (.mogen, D41). La ligne de commande ne les modifie
#: jamais (D46) : les originaux servent directement.
from tests.exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE as EXEMPLE_CORRECT,
    ARCHIVE_FAUTIVE as EXEMPLE_FAUTIF,
)


def executer(*arguments):
    """Lance la ligne de commande et retourne (code, texte affiché).

    Pack « exemple » par défaut, quel que soit le ``mogen.toml`` du poste
    (``exemples_mogen.lancer_cli``).
    """
    from tests.exemples_mogen import lancer_cli
    return lancer_cli(*arguments)


class TestSansArgument(unittest.TestCase):

    def test_aide(self):
        code, texte = executer()
        self.assertEqual(code, CODE_ERREUR_UTILISATION)
        self.assertIn("verifier", texte)


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestVerifier(unittest.TestCase):

    def test_correct(self):
        code, texte = executer("verifier", EXEMPLE_CORRECT)
        self.assertEqual(code, CODE_OK)
        self.assertIn("aucun problème détecté", texte)

    def test_detail(self):
        code, texte = executer("verifier", EXEMPLE_CORRECT, "--detail")
        self.assertEqual(code, CODE_OK)
        self.assertIn("2. [demontage-carter] Démonter le carter", texte)
        self.assertIn("→étape:consignation", texte)
        self.assertIn("«4 vis M8»[gras]", texte)

    def test_fautif(self):
        code, texte = executer("verifier", EXEMPLE_FAUTIF)
        self.assertEqual(code, CODE_ERREURS_DOCUMENT)
        self.assertIn("18 erreurs, 1 avertissement", texte)
        self.assertIn("PRO-099_avec-erreurs.mogen:23 : clé inconnue « titr »", texte)

    def test_fichier_absent_sans_traceback(self):
        code, texte = executer("verifier", "absent.mogen")
        self.assertEqual(code, CODE_ERREURS_DOCUMENT)
        self.assertIn("fichier introuvable", texte)
        self.assertNotIn("Traceback", texte)


try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    WORD = RUAMEL
except ImportError:
    WORD = False

PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestOptionPack(unittest.TestCase):

    def test_pack_introuvable(self):
        code, texte = executer("verifier", EXEMPLE_CORRECT, "--pack", "pas_de_pack")
        self.assertEqual(code, CODE_ERREUR_UTILISATION)
        self.assertIn("pack introuvable", texte)


@unittest.skipUnless(WORD, "python-docx ou docxtpl absent : lancez installer_dependances.bat")
class TestGenerer(unittest.TestCase):

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_generer(self):
        sortie = self.dossier / "sortie.docx"
        code, texte = executer("generer", EXEMPLE_CORRECT, "--sortie", sortie)
        self.assertEqual(code, CODE_OK)
        self.assertTrue(sortie.is_file())
        self.assertIn("Document Word écrit", texte)
        self.assertIn("pack « exemple »", texte)

    def test_generation_refusee(self):
        sortie = self.dossier / "sortie.docx"
        code, texte = executer("generer", EXEMPLE_FAUTIF, "--sortie", sortie)
        self.assertEqual(code, CODE_ERREURS_DOCUMENT)
        self.assertIn("Génération refusée : PRO-099_avec-erreurs.mogen : 18 erreurs", texte)
        self.assertFalse(sortie.exists())

    def test_pack_verifier_exporter_importer(self):
        code, texte = executer("pack", "verifier")
        self.assertEqual((code, texte.strip()), (CODE_OK, "pack « exemple » : aucun problème détecté."))
        archive = self.dossier / "exemple.zip"
        code, texte = executer("pack", "exporter", PACK_EXEMPLE, archive)
        self.assertEqual(code, CODE_OK)
        self.assertIn("4 fichiers", texte)  # modèle, structure, police et sa licence
        # Import vers un dossier de packs temporaire (pour ne pas toucher packs/).
        from unittest import mock
        from mogen.config import Configuration
        with mock.patch("mogen.cli.charger_configuration",
                        return_value=Configuration(self.dossier / "packs", "exemple")):
            code, texte = executer("pack", "importer", archive, "--nom", "copie")
        self.assertEqual(code, CODE_OK)
        self.assertTrue((self.dossier / "packs" / "copie" / "modele.docx").is_file())


if __name__ == "__main__":
    unittest.main()
