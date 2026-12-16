"""
Tests de mogen/lecteur.py — fichier YAML → modèle, positions et diagnostics.

Nécessite ruamel.yaml (installer_dependances.bat). S'il manque, ces tests
sont ignorés avec un message, au lieu d'échouer.

Lancement : tests.bat test_lecteur   (ou tests.bat pour tout lancer)
"""

import datetime
import tempfile
import textwrap
import unittest
from pathlib import Path

from mogen.erreurs import ErreurSaisie, Position
from mogen.modele import Reference, Segment, Style

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

if RUAMEL:
    from mogen.lecteur import lire_fichier, lire_texte

#: ``document.yaml`` des exemples ``.mogen``, extraits dans un dossier
#: temporaire (le lecteur travaille sur un dossier, D42).
from tests.exemples_mogen import EXEMPLE_CORRECT, EXEMPLE_FAUTIF  # noqa: E402

RAISON_SAUT = "ruamel.yaml absent : lancez installer_dependances.bat"


def lire(yaml_texte):
    """Lit un YAML écrit en retrait dans le test (retrait commun retiré)."""
    return lire_texte(textwrap.dedent(yaml_texte), "t.yaml")


def messages(resultat):
    """Liste « ligne : message » pour des assertions lisibles."""
    return [f"{d.position.ligne} : {d.message}" for d in resultat.diagnostics]


@unittest.skipUnless(RUAMEL, RAISON_SAUT)
class TestExemples(unittest.TestCase):
    """Les deux fichiers d'exemple livrés avec MOGen."""

    def test_exemple_correct(self):
        resultat = lire_fichier(EXEMPLE_CORRECT)
        self.assertFalse(resultat.diagnostics, str(resultat.diagnostics))
        document = resultat.document

        self.assertEqual(document.metadonnees.reference, "PRO-012")
        self.assertEqual(document.metadonnees.revision, "B")
        self.assertEqual(document.metadonnees.obtenir("date"), datetime.date(2026, 10, 27))

        self.assertEqual([r.indice for r in document.historique], ["A", "B"])
        self.assertEqual(document.historique[0].date, datetime.date(2026, 3, 2))

        self.assertEqual([s.identifiant for s in document.sections], ["materiel", "epi"])
        self.assertEqual(document.sections[1].titre, "")  # titre par défaut du pack

        self.assertEqual([e.identifiant for e in document.etapes],
                         ["consignation", "demontage-carter"])
        etape = document.etapes[1]
        self.assertEqual(etape.references, [Reference("consignation")])
        self.assertEqual([f.titre for f in etape.figures], ["Carter vu de face"])
        # Les images se retrouvent depuis le dossier du document.
        self.assertEqual(document.chemin_figure(etape.figures[0]),
                         EXEMPLE_CORRECT.parent / "images" / "carter.jpg")

    def test_bloc_litteral(self):
        bloc = lire_fichier(EXEMPLE_CORRECT).document.etapes[1].blocs[1]
        # Le retour à la ligne final du « | » est retiré, l'interne conservé.
        self.assertFalse(bloc.texte_source.endswith("\n"))
        self.assertIn("\n", bloc.texte_source)
        self.assertIn(Segment("2", frozenset({Style.EXPOSANT})), bloc.contenu)

    def test_exemple_fautif(self):
        resultat = lire_fichier(EXEMPLE_FAUTIF)
        self.assertEqual(len(resultat.diagnostics.erreurs), 5)
        self.assertEqual(len(resultat.diagnostics.avertissements), 1)
        # Positions précises sur une ligne de texte simple.
        positions = [str(d.position) for d in resultat.diagnostics]
        self.assertIn("document.yaml:19:32", positions)  # [[etap:…]]
        self.assertIn("document.yaml:26:47", positions)  # ^ non fermé


@unittest.skipUnless(RUAMEL, RAISON_SAUT)
class TestForme(unittest.TestCase):
    """Contrôles de forme faits par le lecteur."""

    def test_document_minimal_sans_diagnostic(self):
        # Champs absents : laissés vides, c'est au validateur de juger.
        resultat = lire("""
            etapes:
              - id: a
        """)
        self.assertFalse(resultat.diagnostics)
        etape = resultat.document.etapes[0]
        self.assertEqual((etape.titre, etape.blocs, etape.figures), ("", [], []))

    def test_cles_inconnues(self):
        resultat = lire("""
            metadonnees:
              champ_libre: accepte
            etapes:
              - id: a
                titr: faute
                blocs:
                  - type: explication
                    text: faute
                figure:
                  fichier: a.jpg
                  legende: faute
            annexe: inconnue
        """)
        self.assertEqual(
            sorted(m.split(" ;")[0] for m in messages(resultat)),
            sorted([
                "6 : clé inconnue « titr » dans l'étape 1",
                "9 : clé inconnue « text » dans le bloc 1 de l'étape 1",
                "12 : clé inconnue « legende » dans la figure de l'étape 1",
                "13 : clé inconnue « annexe » dans le document",
            ]),
        )
        # Une métadonnée libre n'est pas une clé inconnue.
        self.assertEqual(resultat.document.metadonnees.obtenir("champ_libre"), "accepte")

    def test_mauvais_types(self):
        resultat = lire("""
            metadonnees:
              auteurs: [A, B]
            etapes:
              - juste une phrase
              - id: b
                titre: [x, y]
                blocs: un texte
            sections: non
        """)
        diags = resultat.diagnostics.erreurs
        self.assertEqual(len(diags), 5)
        self.assertEqual(len(resultat.document.etapes), 1)  # l'élément fautif est ignoré
        self.assertEqual(resultat.document.etapes[0].identifiant, "b")

    def test_racine_non_dictionnaire(self):
        resultat = lire("- a\n- b\n")
        self.assertTrue(resultat.diagnostics.contient_erreurs)

    def test_figure_forme_courte_refusee(self):
        resultat = lire("""
            etapes:
              - id: a
                figure: images/a.jpg
        """)
        self.assertIn("fichier:", resultat.diagnostics.erreurs[0].message)
        self.assertEqual(resultat.document.etapes[0].figures, [])

    def test_valeurs_converties_en_types_python(self):
        resultat = lire("""
            metadonnees:
              titre: "Avec guillemets"
              nombre: 3
            etapes:
              - id: a
                titre: 2024
        """)
        meta = resultat.document.metadonnees.valeurs
        self.assertIs(type(meta["titre"]), str)   # pas une chaîne ruamel
        self.assertIs(type(meta["nombre"]), int)
        self.assertEqual(resultat.document.etapes[0].titre, "2024")


@unittest.skipUnless(RUAMEL, RAISON_SAUT)
class TestRevisionsEtDates(unittest.TestCase):

    def test_revision_numerique_avertie(self):
        resultat = lire("""
            metadonnees:
              revision: 02
            historique:
              - revision: 3
              - revision: "04"
        """)
        avertissements = resultat.diagnostics.avertissements
        self.assertEqual([d.position.ligne for d in avertissements], [3, 5])
        self.assertFalse(resultat.diagnostics.contient_erreurs)
        self.assertEqual(resultat.document.historique[1].indice, "04")

    def test_dates(self):
        resultat = lire("""
            historique:
              - revision: A
                date: 2026-03-02
              - revision: B
                date: 02/03/2026
              - revision: C
        """)
        historique = resultat.document.historique
        self.assertEqual(historique[0].date, datetime.date(2026, 3, 2))
        self.assertIsNone(historique[1].date)
        self.assertIsNone(historique[2].date)  # absente : pas d'erreur ici
        self.assertEqual(messages(resultat)[0][:24], "6 : date illisible « 02/")

    def test_date_inexistante(self):
        """Forme AAAA-MM-JJ mais date impossible : diagnostic avec sa ligne, pas
        d'exception brute de ruamel.yaml (défaut de la 1.4.1 : ValueError
        « month must be in 1..12 », trouvé en écrivant l'exemple EXP099)."""
        resultat = lire("""
            metadonnees:
              date: 2026-02-30
            historique:
              - revision: A
                date: 2026-13-45
        """)
        self.assertIsNone(resultat.document.historique[0].date)
        self.assertEqual(messages(resultat), [
            "6 : date illisible « 2026-13-45 » dans la ligne 1 de l'historique : "
            "utilisez le format AAAA-MM-JJ (ex. 2026-10-27)."])
        # Date du document : lue comme texte, signalée par le validateur.
        self.assertEqual(str(resultat.document.metadonnees.valeurs["date"]), "2026-02-30")

    def test_date_inexistante_reecrite_telle_quelle(self):
        """Réécriture fidèle (D26) : la date impossible reste sans guillemets."""
        from mogen.ecrivain import texte_yaml
        texte = textwrap.dedent("""\
            metadonnees:
              titre: Essai
              date: 2026-02-30
        """)
        resultat = lire_texte(texte, "t.yaml")
        self.assertEqual(texte_yaml(resultat.document, resultat.source), texte)
        resultat.document.metadonnees.valeurs["titre"] = "Autre"
        self.assertIn("  date: 2026-02-30\n", texte_yaml(resultat.document, resultat.source))


@unittest.skipUnless(RUAMEL, RAISON_SAUT)
class TestPositionsDesTextes(unittest.TestCase):
    """Les erreurs de balisage pointent la bonne ligne et colonne."""

    def _position(self, yaml_texte):
        (diag,) = list(lire(yaml_texte).diagnostics)
        return diag.position

    def test_texte_simple(self):
        position = self._position("""
            etapes:
              - id: a
                blocs:
                  - type: x
                    texte: abc **d
        """)
        # « **» est la 5e lettre d'un texte commençant colonne 16.
        self.assertEqual(position, Position("t.yaml", 6, 20))

    def test_texte_entre_guillemets(self):
        position = self._position("""
            etapes:
              - id: a
                blocs:
                  - type: x
                    texte: "abc **d"
        """)
        self.assertEqual(position, Position("t.yaml", 6, 21))  # +1 : le guillemet

    def test_bloc_litteral(self):
        position = self._position("""
            etapes:
              - id: a
                blocs:
                  - type: x
                    texte: |
                      ligne un
                      ligne **deux
        """)
        # Ligne exacte ; colonne inconnue au-delà de la première ligne.
        self.assertEqual(position, Position("t.yaml", 8, None))


@unittest.skipUnless(RUAMEL, RAISON_SAUT)
class TestErreursBloquantes(unittest.TestCase):
    """Problèmes qui empêchent toute lecture : exception ErreurSaisie."""

    def _ligne_erreur(self, yaml_texte):
        with self.assertRaises(ErreurSaisie) as contexte:
            lire_texte(yaml_texte, "t.yaml")
        (diag,) = list(contexte.exception.diagnostics)
        return diag.position.ligne, diag.message

    def test_tabulation(self):
        ligne, message = self._ligne_erreur("etapes:\n\t- id: a\n")
        self.assertEqual(ligne, 2)
        self.assertIn("tabulation", message)

    def test_cle_en_double(self):
        ligne, message = self._ligne_erreur("metadonnees:\n  titre: a\n  titre: b\n")
        self.assertEqual(ligne, 3)
        self.assertIn("double", message)

    def test_fichier_vide(self):
        _ligne, message = self._ligne_erreur("# seulement un commentaire\n")
        self.assertIn("vide", message)


@unittest.skipUnless(RUAMEL, RAISON_SAUT)
class TestFichiers(unittest.TestCase):
    """Lecture depuis le disque : encodage, fichier absent."""

    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.dossier = Path(self._dossier.name)

    def tearDown(self):
        self._dossier.cleanup()

    def test_introuvable(self):
        with self.assertRaises(ErreurSaisie):
            lire_fichier(self.dossier / "absent.mogen.yaml")

    def test_bom_accepte(self):
        chemin = self.dossier / "a.mogen.yaml"
        chemin.write_bytes("﻿metadonnees:\n  titre: Évite\n".encode("utf-8"))
        resultat = lire_fichier(chemin)
        self.assertEqual(resultat.document.metadonnees.titre, "Évite")

    def test_pas_utf8(self):
        chemin = self.dossier / "a.mogen.yaml"
        chemin.write_bytes("metadonnees:\n  titre: Évite\n".encode("cp1252"))
        with self.assertRaises(ErreurSaisie) as contexte:
            lire_fichier(chemin)
        (diag,) = list(contexte.exception.diagnostics)
        self.assertIn("UTF-8", diag.message)
        self.assertEqual(diag.position.ligne, 2)


if __name__ == "__main__":
    unittest.main()
