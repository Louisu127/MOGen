"""
Tests de mogen/modele.py — identifiants, égalité sans position, aides du Document.

Lancement (depuis le dossier MOGen) :
    python -m unittest discover -s tests -v
"""

import unittest
from pathlib import Path

from mogen.erreurs import Position
from mogen.modele import (
    LONGUEUR_MAX_IDENTIFIANT,
    Bloc,
    Document,
    Etape,
    Figure,
    Metadonnees,
    Reference,
    Section,
    Segment,
    Style,
    identifiant_etape_valide,
)


class TestSection(unittest.TestCase):
    """Section générique hors étapes (D17)."""

    def test_references_et_titre_par_defaut(self):
        section = Section("prerequis", blocs=[Bloc("explication", [Reference("a")])])
        self.assertEqual(section.titre, "")
        self.assertEqual(section.references, [Reference("a")])
        self.assertEqual(Document(sections=[section]).sections[0].identifiant, "prerequis")


class TestIdentifiant(unittest.TestCase):
    """Forme des identifiants d'étape (futurs noms de signets Word)."""

    def test_valides(self):
        for identifiant in ("consignation", "demontage-carter", "etape-2b", "a"):
            with self.subTest(identifiant=identifiant):
                self.assertTrue(identifiant_etape_valide(identifiant))

    def test_invalides(self):
        for identifiant in (
            "", "Consignation", "démontage", "2-etape", "a--b", "a-", "-a",
            "a_b", "a b", "a.b",
        ):
            with self.subTest(identifiant=identifiant):
                self.assertFalse(identifiant_etape_valide(identifiant))

    def test_longueur(self):
        self.assertTrue(identifiant_etape_valide("a" * LONGUEUR_MAX_IDENTIFIANT))
        self.assertFalse(identifiant_etape_valide("a" * (LONGUEUR_MAX_IDENTIFIANT + 1)))


class TestEgalite(unittest.TestCase):
    """Les positions n'interviennent pas dans les comparaisons."""

    def test_etape_egale_malgre_positions(self):
        a = Etape("x", "Titre", [Bloc("explication", [Segment("t")], "t", Position("f", 1))],
                  position=Position("f", 1))
        b = Etape("x", "Titre", [Bloc("explication", [Segment("t")], "t", Position("g", 99))],
                  position=Position("g", 99))
        self.assertEqual(a, b)

    def test_reference_egale_malgre_position(self):
        self.assertEqual(Reference("x", position=Position("f", 1)),
                         Reference("x", position=Position("f", 2)))


class TestBloc(unittest.TestCase):
    """Propriétés utilitaires d'un bloc."""

    def test_vide(self):
        self.assertTrue(Bloc("remarque").est_vide)
        self.assertTrue(Bloc("remarque", [Segment("  \n ")]).est_vide)
        self.assertFalse(Bloc("remarque", [Segment("x")]).est_vide)
        self.assertFalse(Bloc("remarque", [Reference("a")]).est_vide)

    def test_references(self):
        bloc = Bloc("explication", [Segment("voir "), Reference("a"),
                                    Segment(" et "), Reference("b", "PRO-1")])
        self.assertEqual([r.etape for r in bloc.references], ["a", "b"])
        self.assertTrue(bloc.references[1].est_externe)


class TestDocument(unittest.TestCase):
    """Aides du Document : recherche d'étape, numéros, chemins d'images."""

    def setUp(self):
        self.document = Document(
            metadonnees=Metadonnees({"reference": "PRO-012", "revision": 2}),
            operatoire=[Etape("consignation"), Etape("demontage"), Etape("remontage")],
            chemin_source=Path("docs/PRO-012/PRO-012.mogen.yaml"),
        )

    def test_numero_et_recherche(self):
        self.assertEqual(self.document.numero_etape("demontage"), 2)
        self.assertIsNone(self.document.numero_etape("absente"))
        self.assertIs(self.document.etape_par_identifiant("remontage"),
                      self.document.etapes[2])

    def test_chemin_figure(self):
        chemin = self.document.chemin_figure(Figure("images/carter.jpg"))
        self.assertEqual(chemin, Path("docs/PRO-012/images/carter.jpg"))

    def test_metadonnees(self):
        meta = self.document.metadonnees
        self.assertEqual(meta.reference, "PRO-012")
        self.assertEqual(meta.revision, "2")  # converti en texte
        self.assertIsNone(meta.titre)
        # Position d'un champ absent : celle de la section.
        meta.position = Position("f", 1)
        self.assertEqual(meta.position_de("auteur"), Position("f", 1))

    def test_styles_segment(self):
        segment = Segment("x", frozenset({Style.GRAS}))
        self.assertIn(Style.GRAS, segment.styles)


if __name__ == "__main__":
    unittest.main()
