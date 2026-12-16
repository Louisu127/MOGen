"""
Tests de la couleur du texte des blocs (D66) et de la palette commune du pack.

Couvre : balisage « {#RRGGBB}texte{/} » (lecture, réécriture, aller-retour
aléatoire avec couleurs), lecteur / écrivain, palette « rendu.palette »
(commune au texte et aux annotations), rendu Word, éditeur (bouton « A »).

Parties ignorées si ruamel.yaml, python-docx/docxtpl ou PySide6 manquent.
Lancement : tests.bat test_couleurs
"""

import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from mogen.balisage import analyser, fusionner_segments, serialiser
from mogen.modele import Reference, Segment, Style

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
    from PySide6.QtGui import QTextCursor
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
G = Style.GRAS
ROUGE, BLEU = "#E53935", "#1E88E5"


class TestBalisage(unittest.TestCase):

    def test_lecture(self):
        resultat = analyser("a {#e53935}rouge **gras**{/} fin")
        self.assertFalse(resultat.diagnostics)
        self.assertEqual(resultat.contenu, [
            Segment("a "), Segment("rouge ", couleur=ROUGE),
            Segment("gras", frozenset({G}), ROUGE), Segment(" fin")])

    def test_nouvelle_couleur_remplace(self):
        self.assertEqual(analyser("{#E53935}a{#1E88E5}b{/}c").contenu,
                         [Segment("a", couleur=ROUGE), Segment("b", couleur=BLEU), Segment("c")])

    def test_formes_non_reconnues_restent_du_texte(self):
        for texte in ("{x}", "{#12}", "{#GGGGGG}", "{ /}", "accolade { seule"):
            with self.subTest(texte=texte):
                resultat = analyser(texte)
                self.assertFalse(resultat.diagnostics)
                self.assertEqual(resultat.contenu, [Segment(texte)])

    def test_echappement(self):
        contenu = [Segment("écrire {#E53935} et {/} tels quels {")]
        texte = serialiser(contenu)
        self.assertEqual(texte, r"écrire \{#E53935} et \{/} tels quels \{")
        self.assertEqual(analyser(texte).contenu, contenu)

    def test_couleur_non_fermee(self):
        resultat = analyser("{#E53935}rouge")
        self.assertEqual(len(resultat.diagnostics.erreurs), 1)
        self.assertIn("jamais fermé", resultat.diagnostics.erreurs[0].message)
        self.assertEqual(resultat.contenu, [Segment("rouge", couleur=ROUGE)])

    def test_reference_sans_couleur(self):
        """Une référence ne prend pas la couleur : la couleur est fermée autour."""
        contenu = [Segment("voir ", couleur=ROUGE), Reference("a"), Segment(" ici", couleur=ROUGE)]
        texte = serialiser(contenu)
        self.assertEqual(texte, "{#E53935}voir{/} [[etape:a]] {#E53935}ici{/}")
        relu = analyser(texte).contenu
        # Espaces au bord d'un passage : hors couleur (même limite que les styles).
        self.assertEqual([getattr(e, "couleur", None) for e in relu],
                         [ROUGE, None, None, None, ROUGE])

    def test_espace_sans_couleur_entre_deux_passages(self):
        contenu = [Segment("a", couleur=ROUGE), Segment(" "), Segment("b", couleur=ROUGE)]
        self.assertEqual(analyser(serialiser(contenu)).contenu, contenu)

    def test_aller_retour_aleatoire(self):
        """analyser(serialiser(x)) == x avec couleurs, styles et références."""
        alphabet = list("ab é") + list("*_^~[]\\{}/#") + [" ", "\n"]
        couleurs = [None, ROUGE, BLEU]
        aleatoire = random.Random(20261104)
        for essai in range(5000):
            elements = []
            for _ in range(aleatoire.randint(0, 6)):
                styles = frozenset(s for s in (Style.GRAS, Style.ITALIQUE, Style.SOULIGNE)
                                   if aleatoire.random() < 0.3)
                if aleatoire.random() < 0.15:
                    elements.append(Reference("etape-a", styles=styles))
                    continue
                couleur = aleatoire.choice(couleurs)
                texte = "".join(aleatoire.choice(alphabet) for _ in range(aleatoire.randint(1, 8)))
                if styles or couleur:  # limite documentée : pas d'espace au bord
                    texte = texte.strip()
                if texte:
                    elements.append(Segment(texte, styles, couleur))
            texte = serialiser(elements)
            resultat = analyser(texte)
            with self.subTest(essai=essai, texte=texte):
                self.assertFalse(resultat.diagnostics, str(resultat.diagnostics))
                self.assertEqual(resultat.contenu, fusionner_segments(elements))


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestFichierEtPack(unittest.TestCase):

    SOURCE = """\
etapes:
  - id: a
    titre: A
    blocs:
      - type: explication
        texte: Pièce {#E53935}rouge{/} et pièce {#1E88E5}bleue{/}.
"""

    def test_lecture_et_fichier_inchange(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte(self.SOURCE, "document.yaml")
        self.assertFalse(resultat.diagnostics)
        couleurs = [s.couleur for s in resultat.document.etapes[0].blocs[0].contenu]
        self.assertEqual(couleurs, [None, ROUGE, None, BLEU, None])
        self.assertEqual(texte_yaml(resultat.document, resultat.source), self.SOURCE)

    def test_palette_commune(self):
        from mogen.pack import PALETTE_PAR_DEFAUT, charger_pack
        pack = charger_pack(PACK_EXEMPLE)
        self.assertEqual(len(pack.rendu.palette), 22)
        self.assertEqual(pack.rendu.palette[:2], ("#0E7C86", "#263238"))  # sarcelle et anthracite d'abord
        self.assertEqual(pack.rendu.figure.palette, pack.rendu.palette)   # même palette
        self.assertGreaterEqual(len(PALETTE_PAR_DEFAUT), 20)

    def test_ancienne_place_et_doublon(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import charger_pack
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire) / "pack"
            shutil.copytree(PACK_EXEMPLE, dossier)
            chemin = dossier / "structure.yaml"
            texte = chemin.read_text(encoding="utf-8")
            # Ancienne place (D60) : sous « figure: », toujours lue.
            lignes = texte.splitlines(True)
            debut = next(i for i, l in enumerate(lignes) if l.startswith("  palette:"))
            fin = debut + 1
            while lignes[fin].startswith("    - "):
                fin += 1
            sans = "".join(lignes[:debut] + lignes[fin:])
            ancienne = sans.replace("  figure:\n", '  figure:\n    palette: ["#123456"]\n', 1)
            chemin.write_text(ancienne, encoding="utf-8")
            self.assertEqual(charger_pack(dossier).rendu.palette, ("#123456",))
            # Les deux places : erreur.
            chemin.write_text(texte.replace("  figure:\n", '  figure:\n    palette: ["#123456"]\n',
                                            1), encoding="utf-8")
            with self.assertRaises(ErreurConfiguration) as contexte:
                charger_pack(dossier)
            self.assertIn("deux fois", str(contexte.exception))


@unittest.skipUnless(WORD, "python-docx / docxtpl non installés")
class TestRenduWord(unittest.TestCase):

    def test_couleur_dans_le_word(self):
        from docx import Document as ouvrir_docx
        from docx.shared import RGBColor

        from mogen.lecteur import lire_fichier
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx
        from tests.exemples_mogen import EXEMPLE_CORRECT
        document = lire_fichier(EXEMPLE_CORRECT).document
        bloc = document.etapes[0].blocs[0]
        bloc.contenu = analyser("Couper {#E53935}**l'alimentation**{/} générale.").contenu
        with tempfile.TemporaryDirectory() as temporaire:
            sortie = Path(temporaire) / "c.docx"
            generer_docx(document, charger_pack(PACK_EXEMPLE), sortie)
            resultat = ouvrir_docx(str(sortie))
        runs = [r for p in resultat.paragraphs for r in p.runs if "alimentation" in r.text]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].font.color.rgb, RGBColor(0xE5, 0x39, 0x35))
        self.assertTrue(runs[0].bold)
        autres = [r for p in resultat.paragraphs for r in p.runs if r.text == "Couper "]
        self.assertIsNone(autres[0].font.color.rgb)  # couleur du style

    def test_couleur_dans_une_liste(self):
        """Bloc en liste (D36) : chaque élément garde sa couleur (défaut de la
        1.4.1 : ``Bloc.lignes`` perdait la couleur, trouvé par l'exemple EXP002)."""
        from docx import Document as ouvrir_docx
        from docx.shared import RGBColor

        from mogen.lecteur import lire_fichier
        from mogen.modele import Segment
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx
        from tests.exemples_mogen import EXEMPLE_CORRECT
        document = lire_fichier(EXEMPLE_CORRECT).document
        bloc = document.etapes[0].blocs[0]
        bloc.contenu = analyser("{#8E24AA}**Chargé**{/} : consigne\nIntervenant").contenu
        bloc.liste = "puces"
        self.assertEqual([[(s.texte, s.couleur) for s in ligne if isinstance(s, Segment)]
                          for ligne in bloc.lignes()],
                         [[("Chargé", "#8E24AA"), (" : consigne", None)],
                          [("Intervenant", None)]])
        with tempfile.TemporaryDirectory() as temporaire:
            sortie = Path(temporaire) / "c.docx"
            generer_docx(document, charger_pack(PACK_EXEMPLE), sortie)
            resultat = ouvrir_docx(str(sortie))
        runs = [r for p in resultat.paragraphs for r in p.runs if r.text == "Chargé"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].font.color.rgb, RGBColor(0x8E, 0x24, 0xAA))
        self.assertTrue(runs[0].bold)


@unittest.skipUnless(QT, "PySide6 non installé")
class TestEditeur(unittest.TestCase):

    def setUp(self):
        self.application = QApplication.instance() or QApplication([])

    def test_appliquer_et_retirer(self):
        from mogen.gui.conversion_texte import lire_document
        from mogen.gui.panneaux import EditeurBloc
        editeur = EditeurBloc(lambda ref: ("étape 1", True))
        editeur.remplir([Segment("un deux trois")]) if hasattr(editeur, "remplir") else \
            editeur.setPlainText("un deux trois")
        curseur = editeur.textCursor()
        curseur.setPosition(3)
        curseur.setPosition(7, QTextCursor.MoveMode.KeepAnchor)
        editeur.setTextCursor(curseur)
        editeur.appliquer_couleur(ROUGE)
        self.assertEqual(lire_document(editeur.document()),
                         [Segment("un "), Segment("deux", couleur=ROUGE), Segment(" trois")])
        editeur.appliquer_couleur(None)
        self.assertEqual(lire_document(editeur.document()), [Segment("un deux trois")])

    def test_bouton_de_la_carte(self):
        from mogen.pack import CataloguePacks
        from tests.exemples_mogen import ARCHIVE_CORRECTE, ContexteFenetre
        contexte = ContexteFenetre(self)
        fenetre = contexte.fenetre(catalogue=CataloguePacks(DOSSIER_PACKS_TEST,
                                                            "exemple"))
        onglet = fenetre.ouvrir(contexte.copie(ARCHIVE_CORRECTE))
        onglet.selectionner(("etape", 0))
        carte = onglet._panneau_element.cartes[0]
        self.assertEqual(len(carte.boutons_palette), 22)  # palette du pack
        editeur = carte.editeur_texte
        curseur = editeur.textCursor()
        curseur.setPosition(0)
        curseur.setPosition(6, QTextCursor.MoveMode.KeepAnchor)  # « Couper »
        editeur.setTextCursor(curseur)
        carte.boutons_palette[4].click()                     # rouge
        self.application.processEvents()
        contenu = onglet.document.etapes[0].blocs[0].contenu
        self.assertEqual(contenu[0], Segment("Couper", couleur="#E53935"))
        onglet.annuler()
        self.assertIsNone(onglet.document.etapes[0].blocs[0].contenu[0].couleur)


if __name__ == "__main__":
    unittest.main()
