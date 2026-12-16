"""
Tests de mogen/gui/localisation.py — diagnostic (ligne) → élément du document.

Module sans Qt : ces tests ne demandent pas PySide6, mais lisent l'exemple
fautif et ont donc besoin de ruamel.yaml (ignorés sinon).

Lancement : tests.bat test_localisation
"""

import unittest

from mogen.erreurs import Position
from mogen.gui.localisation import Localisation, localiser
from mogen.modele import Bloc, Document, Etape, Metadonnees

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

#: ``document.yaml`` de l'exemple fautif, extrait dans un dossier temporaire.
from tests.exemples_mogen import EXEMPLE_FAUTIF  # noqa: E402


class TestLocaliser(unittest.TestCase):

    def setUp(self):
        self.document = Document(
            metadonnees=Metadonnees(position=Position("f", 1)),
            operatoire=[
                Etape("a", position=Position("f", 10),
                      blocs=[Bloc("x", position=Position("f", 13)),
                             Bloc("x", position=Position("f", 16))]),
                Etape("b", position=Position("f", 20)),
            ],
        )

    def test_correspondances(self):
        cas = {
            1: Localisation(("metadonnees",)),
            5: Localisation(("metadonnees",)),
            10: Localisation(("etape", 0)),
            14: Localisation(("etape", 0), 0),
            16: Localisation(("etape", 0), 1),   # le bloc l'emporte sur l'étape
            25: Localisation(("etape", 1)),
        }
        for ligne, attendu in cas.items():
            with self.subTest(ligne=ligne):
                self.assertEqual(localiser(self.document, ligne), attendu)

    def test_ligne_inconnue(self):
        self.assertIsNone(localiser(self.document, None))
        self.assertIsNone(localiser(Document(), 3))


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestExempleFautif(unittest.TestCase):
    """Chaque diagnostic de l'exemple fautif pointe le bon élément."""

    def test_diagnostics(self):
        from mogen.lecteur import lire_fichier
        resultat = lire_fichier(EXEMPLE_FAUTIF)
        obtenu = {d.position.ligne: localiser(resultat.document, d.position.ligne)
                  for d in resultat.diagnostics}
        self.assertEqual(obtenu[7], Localisation(("metadonnees",)))
        self.assertEqual(obtenu[11], Localisation(("historique",)))
        self.assertEqual(obtenu[19], Localisation(("section", 0), 0))
        self.assertEqual(obtenu[23], Localisation(("etape", 0)))
        self.assertEqual(obtenu[26], Localisation(("etape", 0), 0))


if __name__ == "__main__":
    unittest.main()
