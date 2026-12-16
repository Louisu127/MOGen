"""
Tests de l'option « titres d'étape facultatifs » (D39) : clé « options: »
(lecteur, écrivain), validateur, format du pack, rendu Word et éditeur.

Les parties qui demandent ruamel.yaml, python-docx/docxtpl ou PySide6 sont
ignorées si la bibliothèque manque. Lancement : tests.bat test_titres_facultatifs
"""

import os
import tempfile
import unittest
from pathlib import Path

from mogen.modele import Bloc, Document, Etape, Segment
from mogen.validateur import valider

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False
try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    WORD = RUAMEL
except ImportError:
    WORD = False
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QT = RUAMEL
except ImportError:
    QT = False

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
#: Exemple : ``document.yaml`` extrait (rendu, D42) et archive (éditeur, D41).
from tests.exemples_mogen import ARCHIVE_CORRECTE, EXEMPLE_CORRECT as EXEMPLE  # noqa: E402
from tests.exemples_mogen import ContexteFenetre  # noqa: E402


def messages_titre(document):
    return [d.message for d in valider(document) if "pas de titre" in d.message]


class TestValidateur(unittest.TestCase):

    def test_titre_obligatoire_sauf_option(self):
        document = Document(operatoire=[Etape("a", "", [Bloc("explication", [Segment("x")])])])
        self.assertEqual(len(messages_titre(document)), 1)
        self.assertIn("Titres d'étape facultatifs", messages_titre(document)[0])
        document.titres_etapes_facultatifs = True
        self.assertEqual(messages_titre(document), [])


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent")
class TestFichier(unittest.TestCase):

    def test_option_lue_ecrite_retiree(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        texte = "pack: exemple\nmetadonnees:\n  reference: A\n"
        resultat = lire_texte(texte)
        self.assertFalse(resultat.document.titres_etapes_facultatifs)
        resultat.document.titres_etapes_facultatifs = True
        avec = texte_yaml(resultat.document, resultat.source)
        self.assertEqual(avec, "pack: exemple\noptions:\n  titres_etapes_facultatifs: true\n"
                               "metadonnees:\n  reference: A\n")
        relu = lire_texte(avec)
        self.assertTrue(relu.document.titres_etapes_facultatifs)
        self.assertEqual(texte_yaml(relu.document, relu.source), avec)
        relu.document.titres_etapes_facultatifs = False
        self.assertEqual(texte_yaml(relu.document, relu.source), texte)

    def test_option_invalide(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        texte = "options:\n  titres_etapes_facultatifs: oui\n  autre: 1\n"
        resultat = lire_texte(texte)
        messages = [d.message for d in resultat.diagnostics]
        self.assertTrue(any("doit valoir true ou false" in m for m in messages), messages)
        self.assertTrue(any("autre" in m for m in messages), messages)
        self.assertEqual(texte_yaml(resultat.document, resultat.source), texte)

    def test_format_du_pack(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import lire_structure
        base = (PACK_EXEMPLE / "structure.yaml").read_text(encoding="utf-8")
        _structure, rendu = lire_structure(base)
        self.assertEqual(rendu.format_titre_etape_sans_titre, "Étape {numero}")
        ligne = 'format_titre_etape_sans_titre: "Étape {numero}"'
        self.assertIn(ligne, base)  # le pack d'exemple définit la clé : on la remplace
        _structure, rendu = lire_structure(base.replace(
            ligne, 'format_titre_etape_sans_titre: "Opération {numero}"'))
        self.assertEqual(rendu.format_titre_etape_sans_titre, "Opération {numero}")
        with self.assertRaises(ErreurConfiguration):
            lire_structure(base.replace(ligne, 'format_titre_etape_sans_titre: "{titre}"'))


@unittest.skipUnless(WORD, "python-docx, docxtpl ou ruamel.yaml absent")
class TestRenduWord(unittest.TestCase):

    def test_etape_sans_titre(self):
        from docx import Document as ouvrir_docx
        from mogen.lecteur import lire_fichier
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx
        document = lire_fichier(EXEMPLE).document
        document.titres_etapes_facultatifs = True
        document.etapes[1].titre = ""
        with tempfile.TemporaryDirectory() as dossier:
            sortie = Path(dossier) / "x.docx"
            generer_docx(document, charger_pack(PACK_EXEMPLE), sortie)
            textes = [p.text for p in ouvrir_docx(str(sortie)).paragraphs]
        self.assertIn("Étape 1 – Consigner la machine", textes)
        self.assertIn("Étape 2", textes)


@unittest.skipUnless(QT, "PySide6 ou ruamel.yaml absent")
class TestEditeur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_case_a_cocher_et_nouvelle_etape(self):
        # Fenêtre de test : copie de l'archive, dossiers de travail
        # temporaires, onglets fermés et boîtes interceptées à la fin.
        contexte = ContexteFenetre(self)
        fenetre = contexte.fenetre()
        onglet = fenetre.ouvrir(contexte.copie(ARCHIVE_CORRECTE))
        onglet.selectionner(("metadonnees",))
        onglet.zone_panneau.widget().titres_facultatifs.setChecked(True)
        self.assertTrue(onglet.document.titres_etapes_facultatifs)
        # Nouvelle étape : sans titre, « Étape 3 » dans l'arbre, aucune erreur de titre.
        onglet.selectionner(("etape", 1))
        fenetre.action_ajouter_etape.trigger()
        self.assertEqual(onglet.document.etapes[2].titre, "")
        self.assertEqual(onglet.arbre.currentItem().text(0), "Étape 3")
        onglet._valider()
        self.assertFalse(any("pas de titre" in d.message for d in onglet.diagnostics))
        # Ctrl+Z (deux fois) : l'option est retirée.
        fenetre.action_annuler.trigger()
        fenetre.action_annuler.trigger()
        self.assertFalse(onglet.document.titres_etapes_facultatifs)


if __name__ == "__main__":
    unittest.main()
