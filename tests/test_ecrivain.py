"""
Tests de mogen/ecrivain.py — réécriture fidèle du fichier source.

Garanties vérifiées :
- ouvrir puis enregistrer sans modification donne un fichier identique
  octet pour octet (exemples, fins de ligne Windows, BOM) ;
- une modification ne change que les lignes concernées ;
- ce que le lecteur n'a pas compris (clé inconnue, date illisible…) est
  conservé ;
- un document neuf s'écrit puis se relit à l'identique.

Nécessite ruamel.yaml, sinon ignorés. Lancement : tests.bat test_ecrivain
"""

import datetime
import difflib
import tempfile
import textwrap
import unittest
from pathlib import Path

from mogen.modele import Bloc, Reference, Segment, Style

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

if RUAMEL:
    from mogen import edition
    from mogen.ecrivain import ecrire_fichier, nouvelle_source, texte_yaml
    from mogen.lecteur import lire_fichier, lire_texte
    from mogen.structure import STRUCTURE_PAR_DEFAUT

#: ``document.yaml`` des exemples ``.mogen``, extraits dans un dossier
#: temporaire (l'écrivain travaille sur un dossier, D42).
from tests.exemples_mogen import EXEMPLE_CORRECT, EXEMPLE_FAUTIF  # noqa: E402

EXEMPLES = [EXEMPLE_CORRECT, EXEMPLE_FAUTIF]

G = Style.GRAS


def lignes_changees(avant: str, apres: str) -> list[str]:
    """Lignes retirées (« - ») et ajoutées (« + ») entre deux textes."""
    return [l.rstrip("\n") for l in difflib.unified_diff(
        avant.splitlines(True), apres.splitlines(True), n=0)
            if l[:1] in "+-" and not l.startswith(("+++", "---"))]


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class TestFidelite(unittest.TestCase):

    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.dossier = Path(self._dossier.name)

    def tearDown(self):
        self._dossier.cleanup()

    def test_exemples_identiques(self):
        for exemple in EXEMPLES:
            # Les deux fichiers s'appellent « document.yaml » : le sous-test
            # est nommé d'après le dossier d'extraction (nom de l'archive).
            with self.subTest(exemple=exemple.parent.name):
                resultat = lire_fichier(exemple)
                copie = self.dossier / f"{exemple.parent.name}.yaml"
                ecrire_fichier(resultat.document, copie, resultat.source)
                self.assertEqual(copie.read_bytes(), exemple.read_bytes())

    def test_fins_de_ligne_windows_et_bom(self):
        original = b"\xef\xbb\xbf" + EXEMPLES[0].read_bytes().replace(b"\n", b"\r\n")
        chemin = self.dossier / "a.mogen.yaml"
        chemin.write_bytes(original)
        resultat = lire_fichier(chemin)
        ecrire_fichier(resultat.document, chemin, resultat.source)
        self.assertEqual(chemin.read_bytes(), original)

    def test_modification_locale(self):
        resultat = lire_fichier(EXEMPLES[0])
        avant = EXEMPLES[0].read_text(encoding="utf-8")
        resultat.document.etapes[0].titre = "Consigner et vérifier"
        apres = texte_yaml(resultat.document, resultat.source)
        self.assertEqual(lignes_changees(avant, apres),
                         ["-    titre: Consigner la machine",
                          "+    titre: Consigner et vérifier"])

    def test_texte_de_bloc_reecrit_seulement_si_modifie(self):
        resultat = lire_fichier(EXEMPLES[0])
        avant = EXEMPLES[0].read_text(encoding="utf-8")
        bloc = resultat.document.etapes[1].blocs[0]
        edition.definir_contenu(bloc, [Segment("Desserrer "), Segment("4 vis", frozenset({G})),
                                       Segment(", voir "), Reference("consignation"),
                                       Segment(".")])
        apres = texte_yaml(resultat.document, resultat.source)
        self.assertEqual(
            lignes_changees(avant, apres),
            ["-        texte: Desserrer les **4 vis M8** (couple 25 N·m), voir [[etape:consignation]].",
             "+        texte: Desserrer **4 vis**, voir [[etape:consignation]]."])

    def test_texte_multiligne_en_bloc_litteral(self):
        resultat = lire_texte("etapes:\n  - id: a\n    blocs:\n      - type: x\n        texte: un\n")
        edition.definir_contenu(resultat.document.etapes[0].blocs[0],
                                [Segment("ligne 1\nligne 2")])
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("texte: |-\n          ligne 1\n          ligne 2\n", texte)
        relu = lire_texte(texte).document
        self.assertEqual(relu.etapes[0].blocs[0].contenu, [Segment("ligne 1\nligne 2")])

    def test_deplacement_garde_les_commentaires(self):
        resultat = lire_fichier(EXEMPLES[0])
        document = resultat.document
        edition.deplacer(document.operatoire, 1, 0)
        texte = texte_yaml(document, resultat.source)
        # Le commentaire du bloc littéral suit son étape.
        self.assertLess(texte.index("id: demontage-carter"), texte.index("# Bloc sur plusieurs"))
        self.assertLess(texte.index("# Bloc sur plusieurs"), texte.index("id: consignation"))
        self.assertEqual(lire_texte(texte).document.etapes, document.etapes)

    def test_bloc_deplace_entre_etapes(self):
        resultat = lire_fichier(EXEMPLES[0])
        document = resultat.document
        document.etapes[0].blocs.append(document.etapes[1].blocs.pop(1))
        relu = lire_texte(texte_yaml(document, resultat.source)).document
        self.assertEqual(relu, document)

    def test_inconnu_conserve(self):
        resultat = lire_fichier(EXEMPLES[1])
        resultat.document.etapes[1].titre = "Autre titre"
        texte = texte_yaml(resultat.document, resultat.source)
        for conserve in ("titr: Serrer les vis", "date: 27/10/2026",
                         "figure: images/vis.jpg", "revision: 02"):
            self.assertIn(conserve, texte)

    def test_duplication_sans_ancre(self):
        resultat = lire_fichier(EXEMPLES[0])
        document = resultat.document
        # Copie qui garderait par erreur le numéro de son original.
        copie = edition.copie_neuve(document.etapes[0])
        copie.source = document.etapes[0].source
        copie.identifiant = "copie"
        document.operatoire.append(copie)
        texte = texte_yaml(document, resultat.source)
        self.assertNotIn("&id", texte)
        self.assertEqual(len(lire_texte(texte).document.etapes), 3)

    def test_suppressions(self):
        resultat = lire_fichier(EXEMPLES[0])
        document = resultat.document
        document.etapes[1].figures.clear()
        edition.definir_metadonnee(document, "verificateur", "")
        document.sections.pop(0)
        relu = lire_texte(texte_yaml(document, resultat.source)).document
        self.assertEqual(relu.etapes[1].figures, [])
        self.assertNotIn("verificateur", relu.metadonnees.valeurs)
        self.assertEqual([s.identifiant for s in relu.sections], ["epi"])

    def test_nouveau_document(self):
        document = edition.creer_document("PRO-100", "Essai", "L. Exemple",
                                          STRUCTURE_PAR_DEFAUT, datetime.date(2026, 10, 27))
        chemin = self.dossier / "PRO-100_essai" / "PRO-100.mogen.yaml"
        ecrire_fichier(document, chemin, nouvelle_source())
        relu = lire_fichier(chemin)
        self.assertFalse(relu.diagnostics)
        self.assertEqual(relu.document, document)
        texte = chemin.read_text(encoding="utf-8")
        # Ordre habituel des sections du fichier.
        self.assertLess(texte.index("metadonnees:"), texte.index("historique:"))
        self.assertLess(texte.index("historique:"), texte.index("etapes:"))
        self.assertIn("  - id: premiere-etape\n    titre: Première étape\n", texte)

    def test_ecriture_atomique_sans_temporaire(self):
        resultat = lire_fichier(EXEMPLES[0])
        chemin = self.dossier / "a.mogen.yaml"
        ecrire_fichier(resultat.document, chemin, resultat.source)
        self.assertEqual([p.name for p in self.dossier.iterdir()], ["a.mogen.yaml"])


if __name__ == "__main__":
    unittest.main()
