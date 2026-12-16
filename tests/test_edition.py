"""
Tests de mogen/edition.py et mogen/annulation.py — opérations d'édition.

Sans dépendance (ni ruamel.yaml ni Qt). Lancement : tests.bat test_edition
"""

import datetime
import tempfile
import unittest
from pathlib import Path

from mogen import edition
from mogen.annulation import DELAI_REGROUPEMENT, HistoriqueAnnulation
from mogen.modele import Bloc, Document, Etape, Reference, Section, Segment, identifiant_etape_valide
from mogen.structure import STRUCTURE_PAR_DEFAUT, FormatRevision
from mogen.validateur import valider


def document_simple():
    return Document(
        sections=[Section("epi", blocs=[Bloc("explication", [Reference("b")])])],
        operatoire=[Etape("a", "A", [Bloc("explication", [Segment("x"), Reference("b")])]),
                Etape("b", "B", [Bloc("danger", [Segment("y")])])],
    )


class TestIdentifiants(unittest.TestCase):

    def test_depuis_titre(self):
        cas = {
            "Démonter le carter": "demonter-le-carter",
            # 29 caractères > 28 : coupé au dernier tiret (marge du suffixe).
            "Démonter le carter (côté droit)": "demonter-le-carter-cote",
            "Œil de bœuf": "oeil-de-boeuf",
            "2e passage": "etape-2e-passage",
            "": "etape",
            "!!!": "etape",
        }
        for titre, attendu in cas.items():
            with self.subTest(titre=titre):
                self.assertEqual(edition.identifiant_depuis_titre(titre, []), attendu)

    def test_unicite_et_longueur(self):
        self.assertEqual(edition.identifiant_depuis_titre("A", {"a", "a-2"}), "a-3")
        long = edition.identifiant_depuis_titre("mot " * 30, [])
        self.assertTrue(identifiant_etape_valide(long))
        self.assertTrue(identifiant_etape_valide(edition.identifiant_depuis_titre("x" * 80, [])))

    def test_renommer_met_a_jour_les_references(self):
        document = document_simple()
        self.assertEqual(edition.references_vers(document, "b"), 2)
        self.assertEqual(edition.renommer_etape(document, 1, "bis"), 2)
        self.assertEqual(document.etapes[1].identifiant, "bis")
        self.assertEqual(edition.references_vers(document, "bis"), 2)
        self.assertEqual(document.etapes[0].blocs[0].texte_source, "x[[etape:bis]]")


class TestStructure(unittest.TestCase):

    def test_nouvelle_et_dupliquee(self):
        document = document_simple()
        indice = edition.nouvelle_etape(document, 1, "Nouvelle étape")
        self.assertEqual(indice, 1)
        self.assertEqual(document.etapes[1].identifiant, "nouvelle-etape")
        self.assertEqual(len(document.etapes[1].blocs), 1)
        copie = edition.dupliquer_etape(document, 0)
        self.assertEqual(document.etapes[copie].identifiant, "a-2")
        self.assertIsNone(document.etapes[copie].source)
        # La copie est indépendante de l'original.
        document.etapes[copie].blocs.clear()
        self.assertEqual(len(document.etapes[0].blocs), 1)

    def test_section_a_sa_place(self):
        document = document_simple()  # contient « epi »
        self.assertEqual(edition.sections_disponibles(document, STRUCTURE_PAR_DEFAUT),
                         ["materiel", "outillage", "prerequis", "documents-reference"])
        self.assertEqual(edition.nouvelle_section(document, "materiel", STRUCTURE_PAR_DEFAUT), 0)
        self.assertEqual(edition.nouvelle_section(document, "prerequis", STRUCTURE_PAR_DEFAUT), 2)
        self.assertEqual([s.identifiant for s in document.sections],
                         ["materiel", "epi", "prerequis"])

    def test_deplacer(self):
        liste = list("abcd")
        edition.deplacer(liste, 0, 2)
        self.assertEqual(liste, list("bcad"))
        edition.deplacer(liste, 3, 0)
        self.assertEqual(liste, list("dbca"))


class TestRevisions(unittest.TestCase):

    def test_indice_suivant(self):
        L, N = FormatRevision.LETTRES, FormatRevision.NOMBRES
        self.assertEqual(edition.indice_suivant(None, L), "A")
        self.assertEqual(edition.indice_suivant("B", L), "C")
        self.assertEqual(edition.indice_suivant("Z", L), "AA")
        self.assertEqual(edition.indice_suivant("AZ", L), "BA")
        self.assertEqual(edition.indice_suivant(None, N), "01")
        self.assertEqual(edition.indice_suivant("09", N), "10")
        self.assertEqual(edition.indice_suivant("x", N), "01")

    def test_nouvelle_revision_coherente(self):
        document = edition.creer_document("PRO-1", "T", "Moi", STRUCTURE_PAR_DEFAUT,
                                          datetime.date(2026, 1, 5))
        edition.definir_contenu(document.etapes[0].blocs[0], [Segment("Texte.")])
        self.assertEqual(list(valider(document)), [])
        edition.nouvelle_revision(document, STRUCTURE_PAR_DEFAUT, "Moi",
                                  datetime.date(2026, 2, 1), "Mise à jour")
        self.assertEqual(document.metadonnees.revision, "B")
        self.assertEqual(document.metadonnees.obtenir("date"), datetime.date(2026, 2, 1))
        self.assertEqual(list(valider(document)), [])

    def test_metadonnee_videe_retiree(self):
        document = Document()
        edition.definir_metadonnee(document, "auteur", "X")
        edition.definir_metadonnee(document, "auteur", "  ")
        self.assertNotIn("auteur", document.metadonnees.valeurs)


class TestNouveauDocument(unittest.TestCase):

    def test_nom_de_dossier(self):
        self.assertEqual(edition.nom_dossier_document("PRO-012", "Démontage du carter"),
                         "PRO-012_demontage-du-carter")
        self.assertEqual(edition.nom_dossier_document("A/B:C", ""), "A-B-C")

    def test_seule_erreur_le_bloc_vide(self):
        document = edition.creer_document("PRO-1", "T", "Moi", STRUCTURE_PAR_DEFAUT)
        messages = [d.message for d in valider(document)]
        self.assertEqual(len(messages), 1)
        self.assertIn("bloc vide", messages[0])


class TestImporterImage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        racine = Path(self._tmp.name)
        self.dossier = racine / "PRO-1"
        (self.dossier / "images").mkdir(parents=True)
        (self.dossier / "images" / "deja.png").write_bytes(b"1")
        self.ailleurs = racine / "photos"
        self.ailleurs.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_deja_dans_le_dossier(self):
        self.assertEqual(edition.importer_image(self.dossier, self.dossier / "images" / "deja.png"),
                         "images/deja.png")

    def test_copie_et_homonyme(self):
        (self.ailleurs / "deja.png").write_bytes(b"2")
        self.assertEqual(edition.importer_image(self.dossier, self.ailleurs / "deja.png"),
                         "images/deja-2.png")
        # Même image importée deux fois : pas de deuxième copie.
        self.assertEqual(edition.importer_image(self.dossier, self.ailleurs / "deja.png"),
                         "images/deja-2.png")
        self.assertEqual(sorted(p.name for p in (self.dossier / "images").iterdir()),
                         ["deja-2.png", "deja.png"])


class TestAnnulation(unittest.TestCase):

    def setUp(self):
        self.temps = 0.0
        self.historique = HistoriqueAnnulation(horloge=lambda: self.temps)

    def test_annuler_retablir(self):
        document = document_simple()
        self.historique.memoriser(document, "Titre")
        document.etapes[0].titre = "Nouveau"
        precedent = self.historique.annuler(document)
        self.assertEqual(precedent.etapes[0].titre, "A")
        self.assertEqual(self.historique.libelle_retablir, "Titre")
        suivant = self.historique.retablir(precedent)
        self.assertEqual(suivant.etapes[0].titre, "Nouveau")
        self.assertIsNone(self.historique.retablir(suivant))

    def test_regroupement_de_la_frappe(self):
        document = document_simple()
        for lettre in "abc":
            self.historique.memoriser(document, "Saisie", regroupement=("texte", 0))
            document.etapes[0].titre += lettre
            self.temps += 0.2
        self.temps += DELAI_REGROUPEMENT + 1  # pause : nouveau pas
        self.historique.memoriser(document, "Saisie", regroupement=("texte", 0))
        document.etapes[0].titre += "d"
        etat = self.historique.annuler(document)
        self.assertEqual(etat.etapes[0].titre, "Aabc")
        etat = self.historique.annuler(etat)
        self.assertEqual(etat.etapes[0].titre, "A")
        self.assertIsNone(self.historique.annuler(etat))

    def test_nouvelle_action_vide_retablir(self):
        document = document_simple()
        self.historique.memoriser(document, "Un")
        etat = self.historique.annuler(document)
        self.historique.memoriser(etat, "Deux")
        self.assertIsNone(self.historique.libelle_retablir)


if __name__ == "__main__":
    unittest.main()
