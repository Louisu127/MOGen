"""
Tests de mogen/erreurs.py — format d'affichage des positions et diagnostics.

Lancement (depuis le dossier MOGen) :
    python -m unittest discover -s tests -v
"""

import unittest

from mogen.erreurs import (
    Diagnostic,
    Diagnostics,
    ErreurMogen,
    ErreurSaisie,
    Gravite,
    Position,
)


class TestPosition(unittest.TestCase):
    """Affichage d'une position selon ce qui est connu."""

    def test_complete(self):
        self.assertEqual(str(Position("a.yaml", 34, 12)), "a.yaml:34:12")

    def test_sans_colonne(self):
        self.assertEqual(str(Position("a.yaml", 34)), "a.yaml:34")

    def test_fichier_seul(self):
        self.assertEqual(str(Position("a.yaml")), "a.yaml")

    def test_colonne_ignoree_sans_ligne(self):
        # Une colonne sans ligne n'a pas de sens : elle n'est pas affichée.
        self.assertEqual(str(Position("a.yaml", None, 5)), "a.yaml")

    def test_sans_fichier(self):
        self.assertEqual(str(Position(None, 3, 7)), "ligne 3, colonne 7")
        self.assertEqual(str(Position(None, 3)), "ligne 3")

    def test_inconnue(self):
        self.assertEqual(str(Position()), "")


class TestDiagnostic(unittest.TestCase):
    """Format « fichier:ligne : message » (ARCHITECTURE.md §7)."""

    def test_erreur_sans_prefixe(self):
        d = Diagnostic(Gravite.ERREUR, "figure sans titre.", Position("PRO-012.mogen.yaml", 34))
        self.assertEqual(str(d), "PRO-012.mogen.yaml:34 : figure sans titre.")
        self.assertTrue(d.est_erreur)

    def test_avertissement_prefixe(self):
        d = Diagnostic(Gravite.AVERTISSEMENT, "image très lourde.", Position("a.yaml", 2))
        self.assertEqual(str(d), "a.yaml:2 : avertissement : image très lourde.")
        self.assertFalse(d.est_erreur)

    def test_sans_position(self):
        d = Diagnostic(Gravite.ERREUR, "pack introuvable.")
        self.assertEqual(str(d), "pack introuvable.")


class TestDiagnostics(unittest.TestCase):
    """Accumulation et tri des diagnostics."""

    def test_vide(self):
        diags = Diagnostics()
        self.assertFalse(diags)
        self.assertFalse(diags.contient_erreurs)
        self.assertEqual(len(diags), 0)

    def test_accumulation(self):
        diags = Diagnostics()
        diags.avertissement("a", Position("f", 1))
        diags.erreur("b", Position("f", 2))
        self.assertTrue(diags.contient_erreurs)
        self.assertEqual([d.message for d in diags.erreurs], ["b"])
        self.assertEqual([d.message for d in diags.avertissements], ["a"])
        self.assertEqual(str(diags), "f:1 : avertissement : a\nf:2 : b")

    def test_etendre(self):
        a = Diagnostics()
        a.erreur("x")
        b = Diagnostics()
        b.etendre(a)
        self.assertEqual(len(b), 1)


class TestExceptions(unittest.TestCase):
    """Les exceptions transportent des diagnostics affichables."""

    def test_depuis_message(self):
        exc = ErreurSaisie("YAML invalide.", Position("a.yaml", 5))
        self.assertIsInstance(exc, ErreurMogen)
        self.assertEqual(str(exc), "a.yaml:5 : YAML invalide.")
        self.assertTrue(exc.diagnostics.contient_erreurs)

    def test_depuis_collection(self):
        diags = Diagnostics()
        diags.erreur("un")
        diags.erreur("deux")
        exc = ErreurMogen(diags)
        self.assertEqual(len(exc.diagnostics), 2)


if __name__ == "__main__":
    unittest.main()
