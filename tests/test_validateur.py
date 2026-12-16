"""
Tests de mogen/validateur.py — règles métier.

Méthode : chaque test part d'un document **correct** (DOCUMENT_CORRECT,
complet et sans erreur) et y introduit un seul défaut, puis vérifie que le
validateur le signale, et lui seul. On voit ainsi précisément ce que chaque
règle détecte.

Nécessite ruamel.yaml (les documents de test sont écrits en YAML pour rester
lisibles), sinon ignorés.

Lancement : tests.bat test_validateur
"""

import dataclasses
import tempfile
import textwrap
import unittest
from pathlib import Path

from mogen.erreurs import Gravite
from mogen.structure import STRUCTURE_PAR_DEFAUT, DefinitionSection, FormatRevision

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

if RUAMEL:
    from mogen.lecteur import lire_texte
    from mogen.validateur import valider, verifier_fichier

RAISON = "ruamel.yaml absent : lancez installer_dependances.bat"

#: ``document.yaml`` des exemples ``.mogen``, extraits dans un dossier
#: temporaire (le validateur travaille sur un dossier, D42).
from tests.exemples_mogen import EXEMPLE_CORRECT, EXEMPLE_FAUTIF  # noqa: E402

#: Document de départ, correct (sans figure : pas de dossier en mémoire).
DOCUMENT_CORRECT = """\
metadonnees:
  reference: PRO-001
  titre: Essai
  type: mode-operatoire
  revision: B
  auteur: L. Exemple
  date: 2026-10-27
historique:
  - revision: A
    date: 2026-03-02
    auteur: L. Exemple
    objet: Création
  - revision: B
    date: 2026-10-27
    auteur: L. Exemple
    objet: Mise à jour
sections:
  - id: materiel
    blocs:
      - type: explication
        texte: Clé de 13.
etapes:
  - id: premiere
    titre: Première
    blocs:
      - type: explication
        texte: Voir [[etape:seconde]].
  - id: seconde
    titre: Seconde
    blocs:
      - type: danger
        texte: Attention.
"""


def diagnostics(yaml_texte, structure=STRUCTURE_PAR_DEFAUT):
    """Lit puis valide ; retourne la liste (gravité, ligne, message) du validateur."""
    resultat = lire_texte(textwrap.dedent(yaml_texte), "t.yaml")
    assert not resultat.diagnostics, f"le YAML de test est mal formé :\n{resultat.diagnostics}"
    return [(d.gravite, d.position.ligne, d.message)
            for d in valider(resultat.document, structure)]


def modifier(remplacements):
    """DOCUMENT_CORRECT avec des remplacements de texte (ancien → nouveau)."""
    texte = DOCUMENT_CORRECT
    for ancien, nouveau in remplacements:
        assert ancien in texte, ancien
        texte = texte.replace(ancien, nouveau, 1)
    return texte


@unittest.skipUnless(RUAMEL, RAISON)
class TestBase(unittest.TestCase):

    def assertUnSeul(self, yaml_texte, morceau_message, gravite=Gravite.ERREUR,
                     ligne=None, structure=STRUCTURE_PAR_DEFAUT):
        """Vérifie qu'il y a exactement un diagnostic, contenant ce morceau."""
        trouves = diagnostics(yaml_texte, structure)
        self.assertEqual(len(trouves), 1, "\n".join(map(str, trouves)))
        g, l, message = trouves[0]
        self.assertIn(morceau_message, message)
        self.assertIs(g, gravite)
        if ligne is not None:
            self.assertEqual(l, ligne)


class TestDocumentCorrect(TestBase):

    def test_aucun_diagnostic(self):
        self.assertEqual(diagnostics(DOCUMENT_CORRECT), [])

    def test_exemple_correct(self):
        resultat = verifier_fichier(EXEMPLE_CORRECT)
        self.assertFalse(resultat.diagnostics, str(resultat.diagnostics))


class TestMetadonnees(TestBase):

    def test_obligatoire_absente(self):
        self.assertUnSeul(modifier([("  auteur: L. Exemple\n  date", "  date")]),
                          "« auteur »", ligne=1)

    def test_obligatoire_vide(self):
        self.assertUnSeul(modifier([("  titre: Essai", "  titre:")]), "« titre » est vide", ligne=3)

    def test_facultative_absente_acceptee(self):
        self.assertEqual(diagnostics(DOCUMENT_CORRECT), [])  # pas de vérificateur : OK

    def test_non_prevue(self):
        self.assertUnSeul(modifier([("  type:", "  auter: X\n  type:")]),
                          "« auter » non prévue", Gravite.AVERTISSEMENT)

    def test_type_autre(self):
        self.assertUnSeul(modifier([("type: mode-operatoire", "type: procedure")]),
                          "« procedure »", Gravite.AVERTISSEMENT)

    def test_date_illisible(self):
        trouves = diagnostics(modifier([("  date: 2026-10-27\nhistorique",
                                         "  date: 27/10/2026\nhistorique")]))
        self.assertEqual([m for _, _, m in trouves if "illisible" in m][0][:30],
                         "date du document illisible « 2")


class TestRevisions(TestBase):

    def test_format(self):
        trouves = diagnostics(modifier([("  - revision: A", "  - revision: a")]))
        self.assertTrue(any("« a » : format attendu lettres" in m for _, _, m in trouves))

    def test_format_nombres_du_pack(self):
        structure = dataclasses.replace(STRUCTURE_PAR_DEFAUT,
                                        format_revision=FormatRevision.NOMBRES)
        texte = modifier([("revision: B\n  auteur", 'revision: "02"\n  auteur'),
                          ("  - revision: A", '  - revision: "01"'),
                          ("  - revision: B", '  - revision: "02"')])
        self.assertEqual(diagnostics(texte, structure), [])

    def test_doublon(self):
        trouves = diagnostics(modifier([("  - revision: B", "  - revision: A")]))
        self.assertTrue(any("en double" in m for _, _, m in trouves))

    def test_hors_ordre(self):
        texte = modifier([("  - revision: A", "  - revision: C")])
        trouves = diagnostics(texte)
        self.assertTrue(any("« B » hors ordre" in m for _, _, m in trouves))

    def test_dates_decroissantes(self):
        self.assertUnSeul(modifier([("    date: 2026-03-02", "    date: 2026-12-01")]),
                          "avant la révision précédente", ligne=13)

    def test_champs_manquants(self):
        trouves = diagnostics(modifier([("    objet: Création\n", "")]))
        self.assertEqual([m for _, _, m in trouves], ["révision « A » sans objet."])

    def test_courante_pas_derniere(self):
        self.assertUnSeul(modifier([("revision: B\n  auteur", "revision: A\n  auteur")]),
                          "n'est pas la dernière", ligne=5)

    def test_courante_absente(self):
        self.assertUnSeul(modifier([("revision: B\n  auteur", "revision: C\n  auteur")]),
                          "ne figure pas dans l'historique", ligne=5)

    def test_historique_vide(self):
        texte = DOCUMENT_CORRECT.split("historique:")[0] + "sections:" + \
            DOCUMENT_CORRECT.split("sections:")[1]
        self.assertUnSeul(texte, "historique vide")

    def test_date_document_differente(self):
        self.assertUnSeul(modifier([("  date: 2026-10-27\nhistorique",
                                     "  date: 2026-11-02\nhistorique")]),
                          "différente", Gravite.AVERTISSEMENT, ligne=7)


class TestSectionsEtEtapes(TestBase):

    def test_section_inconnue(self):
        self.assertUnSeul(modifier([("  - id: materiel", "  - id: annexe")]),
                          "« annexe » inconnue")

    def test_section_obligatoire(self):
        structure = dataclasses.replace(STRUCTURE_PAR_DEFAUT, sections=(
            DefinitionSection("materiel", "Matériel"),
            DefinitionSection("epi", "EPI", obligatoire=True)))
        self.assertUnSeul(DOCUMENT_CORRECT, "section obligatoire absente : « epi »",
                          structure=structure)

    def test_section_en_double(self):
        texte = modifier([("etapes:", "  - id: materiel\n    blocs:\n      - type: remarque\n"
                                      "        texte: Bis.\netapes:")])
        self.assertUnSeul(texte, "section « materiel » en double")

    def test_identifiant_absent(self):
        texte = modifier([("  - id: seconde\n    titre", "  - titre")])
        trouves = [m for _, _, m in diagnostics(texte)]
        self.assertIn("étape sans identifiant", trouves[0])
        self.assertIn("« seconde », qui n'existe pas", trouves[1])  # la référence casse

    def test_identifiant_mal_forme(self):
        texte = modifier([("  - id: premiere", "  - id: Première")])
        self.assertUnSeul(texte, "« Première » mal formé")

    def test_identifiant_en_double(self):
        self.assertUnSeul(modifier([("  - id: premiere", "  - id: seconde")]),
                          "« seconde » en double", ligne=28)

    def test_etape_sans_titre(self):
        self.assertUnSeul(modifier([("    titre: Seconde\n", "")]),
                          "l'étape 2 n'a pas de titre")

    def test_etape_sans_bloc(self):
        texte = modifier([("    titre: Seconde\n    blocs:\n      - type: danger\n"
                           "        texte: Attention.\n", "    titre: Seconde\n")])
        self.assertUnSeul(texte, "l'étape 2 ne contient aucun bloc")

    def test_aucune_etape(self):
        texte = DOCUMENT_CORRECT.split("etapes:")[0]
        self.assertUnSeul(texte, "aucune étape")


class TestBlocsEtReferences(TestBase):

    def test_type_inconnu(self):
        self.assertUnSeul(modifier([("type: danger", "type: avertissement")]),
                          "« avertissement » inconnu", ligne=31)

    def test_type_absent(self):
        self.assertUnSeul(modifier([("      - type: danger\n        texte",
                                     "      - texte")]), "bloc sans type")

    def test_bloc_vide(self):
        self.assertUnSeul(modifier([("texte: Attention.", "texte:")]), "bloc vide")

    def test_reference_cassee(self):
        self.assertUnSeul(modifier([("[[etape:seconde]]", "[[etape:troisieme]]")]),
                          "« troisieme », qui n'existe pas", ligne=27)

    def test_reference_dans_une_section(self):
        self.assertUnSeul(modifier([("Clé de 13.", "Voir [[etape:absente]].")]),
                          "« absente »")

    def test_reference_externe(self):
        # D50 : une référence à un document entier ne donne rien ici (son
        # existence se contrôle avec la bibliothèque).
        self.assertEqual(diagnostics(modifier([("[[etape:seconde]]", "[[doc:PRO002]]")])), [])

    def test_reference_externe_ancienne_forme(self):
        self.assertUnSeul(modifier([("[[etape:seconde]]", "[[doc:PRO-002#seconde]]")]),
                          "« #seconde » est ignorée", Gravite.AVERTISSEMENT)


@unittest.skipUnless(RUAMEL, RAISON)
class TestFigures(unittest.TestCase):
    """Les contrôles d'image demandent un vrai dossier de document."""

    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.dossier = Path(self._dossier.name) / "PRO-001"
        (self.dossier / "images").mkdir(parents=True)
        (self.dossier / "images" / "ok.png").write_bytes(b"factice")

    def tearDown(self):
        self._dossier.cleanup()

    def verifier_figure(self, lignes_figure):
        texte = DOCUMENT_CORRECT.replace(
            "        texte: Attention.\n",
            "        texte: Attention.\n    figure:\n" + lignes_figure)
        chemin = self.dossier / "PRO-001.mogen.yaml"
        chemin.write_text(texte, encoding="utf-8")
        return [(d.gravite, d.message) for d in verifier_fichier(chemin).diagnostics]

    def test_correcte(self):
        self.assertEqual(self.verifier_figure("      fichier: images/ok.png\n"
                                              "      titre: Vue\n"), [])

    def test_sans_titre(self):
        (diag,) = self.verifier_figure("      fichier: images/ok.png\n")
        self.assertIn("pas de titre", diag[1])

    def test_introuvable(self):
        (diag,) = self.verifier_figure("      fichier: images/absente.png\n"
                                       "      titre: Vue\n")
        self.assertIn("image introuvable", diag[1])

    def test_format(self):
        (self.dossier / "images" / "plan.pdf").write_bytes(b"factice")
        (diag,) = self.verifier_figure("      fichier: images/plan.pdf\n      titre: Vue\n")
        self.assertIn("format d'image non accepté « .pdf »", diag[1])

    def test_extension_majuscule_acceptee(self):
        (self.dossier / "images" / "photo.JPG").write_bytes(b"factice")
        self.assertEqual(self.verifier_figure("      fichier: images/photo.JPG\n"
                                              "      titre: Vue\n"), [])

    def test_hors_dossier(self):
        (self.dossier.parent / "ailleurs.png").write_bytes(b"factice")
        (diag,) = self.verifier_figure("      fichier: ../ailleurs.png\n      titre: Vue\n")
        self.assertIs(diag[0], Gravite.AVERTISSEMENT)
        self.assertIn("hors du dossier", diag[1])

    def test_chemin_absolu(self):
        diags = self.verifier_figure("      fichier: 'C:\\Images\\a.png'\n      titre: Vue\n")
        self.assertTrue(any(g is Gravite.AVERTISSEMENT and "absolu" in m for g, m in diags))


@unittest.skipUnless(RUAMEL, RAISON)
class TestExempleFautif(unittest.TestCase):

    def test_tri_par_ligne_et_total(self):
        resultat = verifier_fichier(EXEMPLE_FAUTIF)
        lignes = [d.position.ligne or 0 for d in resultat.diagnostics]
        self.assertEqual(lignes, sorted(lignes))
        self.assertEqual(len(resultat.diagnostics.erreurs), 18)
        self.assertEqual(len(resultat.diagnostics.avertissements), 1)


if __name__ == "__main__":
    unittest.main()
