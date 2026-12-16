"""
Tests de mogen/structure.py — format de révision et structure par défaut.

Lancement : tests.bat test_structure
"""

import unittest

from mogen.structure import STRUCTURE_PAR_DEFAUT, FormatRevision


class TestFormatRevision(unittest.TestCase):

    def test_lettres(self):
        f = FormatRevision.LETTRES
        for indice in ("A", "B", "Z", "AA"):
            self.assertTrue(f.est_valide(indice), indice)
        for indice in ("", "a", "1", "A1", "A "):
            self.assertFalse(f.est_valide(indice), indice)
        # Après Z vient AA, pas une valeur inférieure.
        self.assertEqual([f.rang(i) for i in ("A", "B", "Z", "AA", "AB")], [1, 2, 26, 27, 28])

    def test_nombres(self):
        f = FormatRevision.NOMBRES
        self.assertTrue(f.est_valide("01"))
        self.assertFalse(f.est_valide("A"))
        self.assertLess(f.rang("09"), f.rang("10"))
        self.assertEqual(f.rang("002"), 2)

    def test_rang_invalide(self):
        with self.assertRaises(ValueError):
            FormatRevision.LETTRES.rang("1")


class TestStructureParDefaut(unittest.TestCase):
    """Valeurs retenues le 2026-10-27 (D22 à D24)."""

    def test_valeurs(self):
        s = STRUCTURE_PAR_DEFAUT
        self.assertEqual(s.metadonnees_obligatoires,
                         ("reference", "titre", "type", "revision", "auteur", "date"))
        self.assertEqual(s.metadonnees_facultatives, ("verificateur", "approbateur"))
        self.assertEqual([d.identifiant for d in s.sections],
                         ["materiel", "outillage", "epi", "prerequis", "documents-reference"])
        self.assertFalse(any(d.obligatoire for d in s.sections))
        self.assertIs(s.format_revision, FormatRevision.LETTRES)
        self.assertEqual(s.section("epi").titre_defaut, "Équipements de protection individuelle")
        self.assertIsNone(s.section("inconnue"))


if __name__ == "__main__":
    unittest.main()
