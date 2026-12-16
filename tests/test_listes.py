"""
Tests des blocs en liste (D36) : modèle, lecteur, écrivain, validateur,
rendu Word et éditeur.

Les parties qui demandent ruamel.yaml, python-docx/docxtpl ou PySide6 sont
ignorées si la bibliothèque manque. Lancement : tests.bat test_listes
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from mogen.modele import Bloc, Reference, Segment, Style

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
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent, QTextCursor, QTextDocument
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
#: Archive d'exemple ; les tests de l'éditeur en ouvrent une copie (D41).
from tests.exemples_mogen import ARCHIVE_CORRECTE, ContexteFenetre  # noqa: E402
G = Style.GRAS

#: Document de test : sections et étapes avec blocs en liste.
SOURCE = """\
metadonnees:
  reference: PRO-300
  titre: Listes
  type: mode-operatoire
  revision: A
  auteur: L. Exemple
  date: 2026-10-27
historique:
  - revision: A
    date: 2026-10-27
    auteur: L. Exemple
    objet: Création
sections:
  - id: materiel
    blocs:
      - type: explication
        liste: puces
        texte: |-
          Clé **dynamométrique**
          Douille de 13
etapes:
  - id: consignation
    titre: Consigner
    blocs:
      - type: danger
        liste: numeros
        texte: |-
          Couper l'alimentation

          Vérifier l'absence de tension, voir [[etape:depose]]
  - id: depose
    titre: Déposer
    blocs:
      - type: explication
        liste: numeros
        texte: |-
          Desserrer les vis
          Déposer le carter
"""


class TestModele(unittest.TestCase):

    def test_lignes(self):
        bloc = Bloc("explication", [Segment("a "), Segment("b\nc", frozenset({G})),
                                    Reference("x"), Segment("\n\nd")], liste="puces")
        self.assertEqual(bloc.lignes(), [
            [Segment("a "), Segment("b", frozenset({G}))],
            [Segment("c", frozenset({G})), Reference("x")],
            [],
            [Segment("d")],
        ])

    def test_liste_compte_dans_l_egalite(self):
        self.assertNotEqual(Bloc("explication", liste="puces"), Bloc("explication"))


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent")
class TestFichier(unittest.TestCase):

    def test_lecture_validation_et_reecriture(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        from mogen.validateur import valider
        resultat = lire_texte(SOURCE, "a.yaml")
        self.assertEqual(list(resultat.diagnostics), [])
        document = resultat.document
        self.assertEqual([b.liste for e in (*document.sections, *document.etapes)
                          for b in e.blocs], ["puces", "numeros", "numeros"])
        avertissements = [d.message for d in valider(document)]
        self.assertEqual(len(avertissements), 1)  # la ligne vide de l'étape 1
        self.assertIn("1 ligne vide dans une liste", avertissements[0])
        self.assertEqual(texte_yaml(document, resultat.source), SOURCE)

    def test_ajout_et_retrait_de_la_cle(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte(SOURCE)
        bloc = resultat.document.etapes[1].blocs[0]
        bloc.liste = None
        self.assertNotIn("liste: numeros\n        texte: |-\n          Desserrer",
                         texte_yaml(resultat.document, resultat.source))
        bloc.liste = "puces"
        self.assertIn("      - type: explication\n        liste: puces\n        texte: |-\n"
                      "          Desserrer", texte_yaml(resultat.document, resultat.source))

    def test_valeur_invalide(self):
        from mogen.lecteur import lire_texte
        resultat = lire_texte(SOURCE.replace("liste: puces", "liste: tirets"))
        self.assertIn("« liste » doit valoir puces ou numeros",
                      next(iter(resultat.diagnostics)).message)
        self.assertIsNone(resultat.document.sections[0].blocs[0].liste)


@unittest.skipUnless(WORD, "python-docx, docxtpl ou ruamel.yaml absent")
class TestRenduWord(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from docx import Document as ouvrir_docx
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        cls._tmp = tempfile.TemporaryDirectory()
        racine = Path(cls._tmp.name)
        source = racine / "PRO-300.mogen.yaml"
        source.write_text(SOURCE, encoding="utf-8")
        cls.sortie = racine / "PRO-300.docx"
        generer_fichier(source, charger_pack(PACK_EXEMPLE), cls.sortie)
        cls.docx = ouvrir_docx(str(cls.sortie))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def elements(self):
        """(texte, numId, style, retrait gauche, retrait suspendu) des paragraphes en liste."""
        from docx.oxml.ns import qn
        resultat = []
        for p in self.docx.paragraphs:
            ppr = p._p.pPr
            numero = ppr.numPr.numId.val if ppr is not None and ppr.numPr is not None else None
            ind = ppr.find(qn("w:ind")) if ppr is not None else None
            retraits = (ind.get(qn("w:left")), ind.get(qn("w:hanging"))) if ind is not None else None
            if numero is not None or p.text == "DANGER :":
                resultat.append((p.text, numero, p.style.name, retraits))
        return resultat

    def test_elements_et_numerotation(self):
        elements = self.elements()
        textes = [e[0] for e in elements]
        self.assertEqual(textes, ["Clé dynamométrique", "Douille de 13", "DANGER :",
                                  "Couper l'alimentation",
                                  "Vérifier l'absence de tension, voir étape 2",
                                  "Desserrer les vis", "Déposer le carter"])
        puces, numeros_1, numeros_2 = elements[0][1], elements[3][1], elements[5][1]
        self.assertEqual(elements[1][1], puces)
        self.assertEqual(elements[4][1], numeros_1)
        self.assertEqual(elements[6][1], numeros_2)
        # Chaque liste numérotée a sa propre numérotation, qui repart à 1.
        self.assertNotEqual(numeros_1, numeros_2)
        numerotation = self.docx.part.numbering_part.element
        for numero in (numeros_1, numeros_2):
            depart = numerotation.xpath(f'w:num[@w:numId="{numero}"]'
                                        '/w:lvlOverride/w:startOverride/@w:val')
            self.assertEqual(depart, ["1"])

    def test_encadre_unique(self):
        """Préfixe et éléments d'un bloc DANGER : même style, mêmes retraits (un seul cadre)."""
        danger = [e for e in self.elements() if e[2] == "MOGen Danger"]
        self.assertEqual(len(danger), 3)
        self.assertEqual(len({e[3] for e in danger}), 1)
        self.assertIsNone(danger[0][1])  # le préfixe n'est pas numéroté

    def test_style_de_liste_absent(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.lecteur import lire_texte
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx, verifier_modele
        with tempfile.TemporaryDirectory() as dossier:
            pack_dossier = Path(dossier) / "pack"
            shutil.copytree(PACK_EXEMPLE, pack_dossier)
            structure = pack_dossier / "structure.yaml"
            texte = structure.read_text(encoding="utf-8")
            self.assertIn("style_liste_numeros: Liste numérotée", texte)
            structure.write_text(texte.replace("style_liste_numeros: Liste numérotée",
                                               "style_liste_numeros: Inexistant"),
                                 encoding="utf-8")
            pack = charger_pack(pack_dossier)
            avertissements = [d.message for d in verifier_modele(pack).avertissements]
            self.assertTrue(any("« Inexistant » absent" in m for m in avertissements))
            document = lire_texte(SOURCE).document
            with self.assertRaises(ErreurConfiguration):
                generer_docx(document, pack, Path(dossier) / "x.docx")


@unittest.skipUnless(QT, "PySide6 ou ruamel.yaml absent")
class TestEditeur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_conversion_qt(self):
        from mogen.balisage import fusionner_segments
        from mogen.gui.conversion_texte import lire_document, remplir_document
        contenu = [Segment("Clé "), Segment("dyna", frozenset({G})), Segment("\nDouille\n"),
                   Reference("a")]
        document_qt = QTextDocument()
        remplir_document(document_qt, contenu, lambda r: ("étape 1", True), "numeros")
        self.assertEqual(document_qt.blockCount(), 3)
        self.assertIsNotNone(document_qt.begin().textList())
        self.assertEqual(lire_document(document_qt), fusionner_segments(contenu))

    def test_entree_et_retour_arriere(self):
        from mogen.gui.panneaux import EditeurBloc
        editeur = EditeurBloc(lambda r: ("x", True))
        editeur.remplir([Segment("un\ndeux")], "puces")
        curseur = editeur.textCursor()
        curseur.movePosition(QTextCursor.MoveOperation.End)
        editeur.setTextCursor(curseur)
        editeur.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                        Qt.KeyboardModifier.NoModifier))
        editeur.insertPlainText("trois")
        self.assertEqual(editeur.contenu(), [Segment("un\ndeux\ntrois")])
        self.assertIsNotNone(editeur.document().lastBlock().textList())  # reste dans la liste
        # Retour arrière en début d'élément : fusion avec le précédent.
        curseur = editeur.textCursor()
        curseur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        editeur.setTextCursor(curseur)
        editeur.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backspace,
                                        Qt.KeyboardModifier.NoModifier))
        self.assertEqual(editeur.contenu(), [Segment("un\ndeuxtrois")])

    def test_boutons_de_la_carte(self):
        # Fenêtre de test : copie de l'archive, dossiers de travail
        # temporaires, onglets fermés et boîtes interceptées à la fin.
        contexte = ContexteFenetre(self)
        fenetre = contexte.fenetre()
        onglet = fenetre.ouvrir(contexte.copie(ARCHIVE_CORRECTE))
        onglet.selectionner(("etape", 1))
        carte = onglet._panneau_element.cartes[0]
        carte.boutons_listes["puces"].click()
        self.assertEqual(onglet.document.etapes[1].blocs[0].liste, "puces")
        carte = onglet._panneau_element.cartes[0]  # panneau reconstruit
        self.assertTrue(carte.boutons_listes["puces"].isChecked())
        carte.boutons_listes["numeros"].click()
        self.assertEqual(onglet.document.etapes[1].blocs[0].liste, "numeros")
        onglet._panneau_element.cartes[0].boutons_listes["numeros"].click()
        self.assertIsNone(onglet.document.etapes[1].blocs[0].liste)
        fenetre.action_annuler.trigger()
        self.assertEqual(onglet.document.etapes[1].blocs[0].liste, "numeros")

    def test_boutons_de_style(self):
        """Les boutons G, I… (à bascule) appliquent bien leur style au clic."""
        # Fenêtre de test : copie de l'archive, dossiers de travail
        # temporaires, onglets fermés et boîtes interceptées à la fin.
        contexte = ContexteFenetre(self)
        fenetre = contexte.fenetre()
        onglet = fenetre.ouvrir(contexte.copie(ARCHIVE_CORRECTE))
        onglet.selectionner(("etape", 0))
        carte = onglet._panneau_element.cartes[0]
        curseur = carte.editeur_texte.textCursor()
        curseur.movePosition(QTextCursor.MoveOperation.End)
        carte.editeur_texte.setTextCursor(curseur)
        carte.boutons_styles[Style.ITALIQUE].click()
        carte.editeur_texte.insertPlainText("fin")
        contenu = onglet.document.etapes[0].blocs[0].contenu
        self.assertEqual(contenu[-1], Segment("fin", frozenset({Style.ITALIQUE})))


if __name__ == "__main__":
    unittest.main()
