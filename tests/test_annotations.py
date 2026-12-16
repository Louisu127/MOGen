"""
Tests des annotations de figure (D60) : cercle, rectangle, trait, flèche, texte.

Couvre : géométrie commune (``mogen.annotation``), lecteur et écrivain
(liste « annotations: »), pack (palette, police), dessin Pillow
(``images.py``), rendu Word, **identité de l'aperçu de l'éditeur et de
l'image du Word** (exigence de l'auteur), fenêtre « Retoucher et annoter ».

Parties ignorées si ruamel.yaml, Pillow, python-docx/docxtpl ou PySide6
manquent. Lancement : tests.bat test_annotations
"""

import math
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from mogen import annotation as geometrie
from mogen import edition
from mogen.modele import Annotation, Etape, Figure

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False
try:
    from PIL import Image, ImageChops, ImageStat
    PILLOW = True
except ImportError:
    PILLOW = False
try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    WORD = RUAMEL and PILLOW
except ImportError:
    WORD = False
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QApplication, QDialog
    QT = RUAMEL and PILLOW
except ImportError:
    QT = False

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
POLICE = PACK_EXEMPLE / "polices" / "DejaVuSans-Bold.ttf"


def annotations_exemple() -> list[Annotation]:
    """Une annotation de chaque forme."""
    return [Annotation("cercle", [(0.30, 0.30), (0.45, 0.50)], "#0E7C86", 0.008),
            Annotation("rectangle", [(0.55, 0.25), (0.80, 0.45)], "#1E73BE", 0.006),
            Annotation("fleche", [(0.10, 0.85), (0.30, 0.55)], "#D32F2F", 0.008),
            Annotation("trait", [(0.60, 0.80), (0.90, 0.70)], "#263238", 0.004),
            Annotation("texte", [(0.52, 0.60)], "#D32F2F", texte="Vis M6", taille=0.05,
                       fond="#FFFFFF")]


def image_grise(chemin: Path, largeur=400, hauteur=300) -> Path:
    """Image unie gris clair (Pillow)."""
    Image.new("RGB", (largeur, hauteur), (230, 230, 230)).save(chemin)
    return chemin


class TestGeometrie(unittest.TestCase):
    """``mogen.annotation`` : repères et primitives (sans bibliothèque externe)."""

    def test_rotation_et_inverse(self):
        for rotation in (0, 90, 180, 270):
            for point in ((0.1, 0.2), (0.9, 0.3), (0.5, 0.5)):
                aller = geometrie.tourner_point(point, rotation)
                retour = geometrie.detourner_point(aller, rotation)
                self.assertAlmostEqual(retour[0], point[0])
                self.assertAlmostEqual(retour[1], point[1])
        # Quart de tour horaire : le coin haut gauche passe en haut à droite.
        self.assertEqual(geometrie.tourner_point((0.0, 0.0), 90), (1.0, 0.0))

    def test_recadrage_et_inverse(self):
        recadrage = (0.2, 0.1, 0.8, 0.6)
        for rotation in (0, 90, 270):
            point = (0.4, 0.35)
            retouche = geometrie.vers_retouchee(point, rotation, recadrage)
            retour = geometrie.depuis_retouchee(retouche, rotation, recadrage)
            self.assertAlmostEqual(retour[0], point[0])
            self.assertAlmostEqual(retour[1], point[1])
        # Le coin haut gauche du recadrage devient (0, 0).
        self.assertEqual(geometrie.vers_retouchee((0.2, 0.1), 0, recadrage), (0.0, 0.0))

    def test_primitives(self):
        prims = geometrie.primitives(annotations_exemple(), 0, None, 300, 400)
        # Sans fonction de mesure : pas de fond (le cadre du fond ne peut pas
        # être calculé sans la police).
        self.assertEqual([p.nature for p in prims],
                         ["ellipse", "rectangle", "ligne", "polygone", "ligne", "texte"])
        diagonale = 500.0
        self.assertAlmostEqual(prims[0].epaisseur, 0.008 * diagonale)
        self.assertEqual(prims[0].points, ((90.0, 120.0), (135.0, 200.0)))
        self.assertEqual(prims[0].couleur, (14, 124, 134))
        self.assertAlmostEqual(prims[5].taille, 0.05 * diagonale)
        # Pointe de la flèche au point d'arrivée ; le trait s'arrête à sa base.
        ligne, pointe = prims[2], prims[3]
        self.assertAlmostEqual(pointe.points[0][0], 90.0)
        self.assertAlmostEqual(pointe.points[0][1], 220.0)
        self.assertLess(math.dist(ligne.points[1], pointe.points[0]),
                        math.dist(ligne.points[0], pointe.points[0]))

    def test_fond_du_texte(self):
        """D62 : rectangle plein derrière le texte, marge de 0,2 × la taille."""
        texte = annotations_exemple()[4]
        prims = geometrie.primitives([texte], 0, None, 300, 400,
                                     mesurer=lambda chaine, taille: (100.0, 20.0, 5.0))
        self.assertEqual([p.nature for p in prims], ["fond", "texte"])
        fond, ecrit = prims
        marge = 0.2 * ecrit.taille
        x, y = ecrit.points[0]
        self.assertAlmostEqual(fond.points[0][0], x - marge)
        self.assertAlmostEqual(fond.points[1][0], x + 100 + marge)
        self.assertAlmostEqual(fond.points[1][1], y + 25 + marge)
        self.assertEqual(fond.couleur, (255, 255, 255))
        # Sans fond : rien derrière.
        texte.fond = ""
        self.assertEqual([p.nature for p in geometrie.primitives(
            [texte], 0, None, 300, 400, mesurer=lambda c, t: (1, 1, 1))], ["texte"])

    def test_epaisseur_relative_a_l_image(self):
        """Même aspect à toute taille : l'épaisseur suit la diagonale de l'image."""
        petite = geometrie.primitives(annotations_exemple()[:1], 0, None, 300, 400)[0]
        grande = geometrie.primitives(annotations_exemple()[:1], 0, None, 900, 1200)[0]
        self.assertAlmostEqual(grande.epaisseur / petite.epaisseur, 3.0)

    def test_annotation_suit_la_rotation(self):
        """Les points restent dans le repère de la photo : tourner la figure
        déplace l'annotation avec elle, sans changer les données."""
        cercle = annotations_exemple()[0]
        droite = geometrie.primitives([cercle], 90, None, 400, 300)[0]
        # Cadre d'origine x 0,30–0,45 / y 0,30–0,50 → après 90° : x = 1 - y, y = x.
        (x0, y0), (x1, y1) = droite.points
        self.assertAlmostEqual(x0, 0.50 * 400)
        self.assertAlmostEqual(x1, 0.70 * 400)
        self.assertAlmostEqual(y0, 0.30 * 300)

    def test_copie_neuve_et_changement_d_image(self):
        etape = Etape("a", figures=[Figure("images/a.png", "A",
                                           annotations=[Annotation("trait", [(0, 0), (1, 1)],
                                                                   source=3)])])
        copie = edition.copie_neuve(etape)
        self.assertIsNone(copie.figures[0].annotations[0].source)
        edition.changer_image_figure(etape, 0, "images/b.png")
        self.assertEqual(etape.figures[0].annotations, [])


SOURCE = """\
etapes:
  - id: a
    titre: A
    figures:
      - fichier: images/a.png
        titre: Annotée
        annotations:
          - forme: cercle
            points: [[0.3, 0.3], [0.45, 0.5]]
            couleur: "#0E7C86"
            epaisseur: 0.008
          - forme: texte
            points: [[0.52, 0.6]]
            couleur: "#d32f2f"
            texte: Vis M6
            taille: 0.05
            fond: "#FFFFFF"
"""


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestLectureEcriture(unittest.TestCase):

    def lire(self, texte):
        from mogen.lecteur import lire_texte
        return lire_texte(texte, "document.yaml")

    def test_lecture(self):
        resultat = self.lire(SOURCE)
        self.assertFalse(resultat.diagnostics)
        cercle, texte = resultat.document.etapes[0].figures[0].annotations
        self.assertEqual((cercle.forme, cercle.points, cercle.epaisseur),
                         ("cercle", [(0.3, 0.3), (0.45, 0.5)], 0.008))
        self.assertEqual((texte.texte, texte.taille, texte.couleur, texte.fond),
                         ("Vis M6", 0.05, "#d32f2f", "#FFFFFF"))

    def test_fichier_inchange(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE)
        self.assertEqual(texte_yaml(resultat.document, resultat.source), SOURCE)

    def test_erreurs(self):
        cas = {
            "forme: cercle": "forme: etoile",
            "points: [[0.3, 0.3], [0.45, 0.5]]": "points: [[0.3, 0.3]]",
            '"#0E7C86"': '"orange"',
            "epaisseur: 0.008": "epaisseur: 2",
            "texte: Vis M6": 'texte: ""',
            'fond: "#FFFFFF"': 'fond: "blanc"',
        }
        for ancien, nouveau in cas.items():
            with self.subTest(nouveau=nouveau):
                resultat = self.lire(SOURCE.replace(ancien, nouveau))
                self.assertEqual(len(resultat.diagnostics.erreurs), 1,
                                 resultat.diagnostics)
                self.assertEqual(len(resultat.document.etapes[0].figures[0].annotations), 1)

    def test_annotation_non_lue_conservee(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE.replace("forme: cercle", "forme: etoile"))
        figure = resultat.document.etapes[0].figures[0]
        figure.annotations.append(Annotation("trait", [(0.0, 0.0), (1.0, 1.0)]))
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("forme: etoile", texte)
        self.assertIn("forme: trait", texte)

    def test_ecriture(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE)
        figure = resultat.document.etapes[0].figures[0]
        figure.annotations = [Annotation("fleche", [(0.123456, 0.2), (0.3, 0.4)], "#1E73BE",
                                         0.0061234)]
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("""        annotations:
          - forme: fleche
            points: [[0.1235, 0.2], [0.3, 0.4]]
            couleur: '#1E73BE'
            epaisseur: 0.00612
""", texte)
        relu = self.lire(texte)
        self.assertFalse(relu.diagnostics)
        self.assertEqual(relu.document.etapes[0].figures[0].annotations[0].points,
                         [(0.1235, 0.2), (0.3, 0.4)])
        figure.annotations = [Annotation("texte", [(0.1, 0.1)], texte="A", fond="#FFFFFF"),
                              Annotation("texte", [(0.2, 0.2)], texte="B")]
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertEqual(texte.count("fond:"), 1)  # texte sans fond : pas de clé
        figure.annotations = []
        self.assertNotIn("annotations", texte_yaml(resultat.document, resultat.source))


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestPack(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name) / "pack"
        shutil.copytree(PACK_EXEMPLE, self.dossier)

    def tearDown(self):
        self._tmp.cleanup()

    def remplacer(self, ancien: str, nouveau: str):
        chemin = self.dossier / "structure.yaml"
        texte = chemin.read_text(encoding="utf-8")
        self.assertIn(ancien, texte)
        chemin.write_text(texte.replace(ancien, nouveau), encoding="utf-8")

    def test_pack_exemple(self):
        from mogen.pack import charger_pack
        pack = charger_pack(self.dossier)
        self.assertEqual(pack.rendu.figure.palette[0], "#0E7C86")
        self.assertEqual(pack.chemin_police(), self.dossier / "polices" / "DejaVuSans-Bold.ttf")

    def test_sans_police_ni_palette(self):
        from mogen.pack import PALETTE_PAR_DEFAUT, charger_pack
        self.remplacer("    police: polices/DejaVuSans-Bold.ttf\n", "")
        # Palette commune (D66) : bloc « palette: » au niveau de « rendu: », retiré.
        chemin = self.dossier / "structure.yaml"
        lignes = chemin.read_text(encoding="utf-8").splitlines(True)
        debut = next(i for i, l in enumerate(lignes) if l.startswith("  palette:"))
        fin = debut + 1
        while lignes[fin].startswith("    - "):
            fin += 1
        chemin.write_text("".join(lignes[:debut] + lignes[fin:]), encoding="utf-8")
        pack = charger_pack(self.dossier)
        self.assertIsNone(pack.chemin_police())
        self.assertEqual(pack.rendu.figure.palette, PALETTE_PAR_DEFAUT)

    def test_erreurs(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import charger_pack
        for ancien, nouveau, mot in (
                ("polices/DejaVuSans-Bold.ttf", "polices/absente.ttf", "introuvable"),
                ("polices/DejaVuSans-Bold.ttf", "../ailleurs.ttf", "police"),
                ("polices/DejaVuSans-Bold.ttf", "polices/LICENCE-DejaVu.txt", "police"),
                ('"#0E7C86"   # sarcelle', '"orange"', "palette")):
            with self.subTest(nouveau=nouveau):
                shutil.rmtree(self.dossier)
                shutil.copytree(PACK_EXEMPLE, self.dossier)
                self.remplacer(ancien, nouveau)
                with self.assertRaises(ErreurConfiguration) as contexte:
                    charger_pack(self.dossier)
                self.assertIn(mot, str(contexte.exception))


@unittest.skipUnless(PILLOW, "Pillow non installé")
class TestDessinPillow(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.image = image_grise(self.dossier / "a.png")

    def tearDown(self):
        self._tmp.cleanup()

    def preparer(self, annotations, police=POLICE, largeur_emu=914_400 * 2, resolution=200):
        from mogen.images import preparer_pour_word
        return preparer_pour_word(self.image, 0, None, largeur_emu, resolution,
                                  self.dossier / "sortie", annotations, police)

    def test_image_annotee(self):
        resultat = self.preparer(annotations_exemple())
        self.assertNotEqual(resultat, self.image)
        with Image.open(resultat) as image:
            # 2 pouces à 200 dpi : 400 px, taille de l'image (pas d'agrandissement).
            self.assertEqual(image.size, (400, 300))
            # Bord gauche du cercle (x = 0,30 × 400, y = milieu du cadre) : sarcelle.
            rouge, vert, bleu = image.getpixel((120, 120))[:3]
            self.assertLess(rouge, 80)
            self.assertGreater(bleu, 100)
            # Hors des annotations : fond intact.
            self.assertEqual(image.getpixel((20, 20))[:3], (230, 230, 230))
        with Image.open(self.image) as originale:
            self.assertEqual(originale.getpixel((120, 120)), (230, 230, 230))

    def test_fond_dessine(self):
        """D62 : fond blanc derrière un texte noir, sur une image grise."""
        texte = Annotation("texte", [(0.1, 0.1)], "#263238", texte="MMMM", taille=0.08,
                           fond="#FFFFFF")
        resultat = self.preparer([texte])
        with Image.open(resultat) as image:
            # Bande horizontale à mi-hauteur des capitales (texte en haut à 30 px,
            # taille 40 px) : fond blanc entre les lettres, lettres sombres.
            couleurs = {image.getpixel((x, y))[:3] for x in range(40, 200) for y in (50, 55, 60)}
        self.assertIn((255, 255, 255), couleurs)          # fond
        self.assertTrue(any(max(c) < 60 for c in couleurs))  # lettres

    def test_petite_image_agrandie(self):
        """Annotée et plus petite que sa taille utile : agrandie pour des traits nets."""
        resultat = self.preparer(annotations_exemple()[:1], largeur_emu=914_400 * 4)
        with Image.open(resultat) as image:
            self.assertEqual(image.size, (800, 600))

    def test_texte_sans_police(self):
        from mogen.images import PoliceManquante
        with self.assertRaises(PoliceManquante):
            self.preparer(annotations_exemple(), police=None)
        # Sans texte, pas besoin de police.
        self.preparer(annotations_exemple()[:4], police=None)


@unittest.skipUnless(WORD, "python-docx / docxtpl / Pillow non installés")
class TestRenduWord(unittest.TestCase):

    TEXTE = """\
metadonnees:
  reference: PRO-600
  titre: Annotations
  type: mode-operatoire
  revision: A
  auteur: L. Exemple
  date: 2026-11-03
historique:
  - revision: A
    date: 2026-11-03
    auteur: L. Exemple
    objet: Création
etapes:
  - id: a
    titre: A
    blocs:
      - type: explication
        texte: Texte.
    figures:
      - fichier: images/a.png
        titre: Annotée
        annotations:
          - forme: texte
            points: [[0.1, 0.1]]
            texte: Repère 1
"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        dossier = self.racine / "doc"
        (dossier / "images").mkdir(parents=True)
        image_grise(dossier / "images" / "a.png")
        self.source = dossier / "document.yaml"
        self.source.write_text(self.TEXTE, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_word_avec_annotation(self):
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        sortie = self.racine / "a.docx"
        generer_fichier(self.source, charger_pack(PACK_EXEMPLE), sortie)
        with zipfile.ZipFile(sortie) as archive:
            media = [n for n in archive.namelist() if n.startswith("word/media/")]
            with archive.open(media[0]) as flux, Image.open(flux) as image:
                couleurs = {p[:3] for p in image.convert("RGB").getdata()}
        self.assertTrue(any(r < 60 and v > 100 and b > 110 for r, v, b in couleurs))  # sarcelle

    def test_texte_refuse_sans_police_dans_le_pack(self):
        from mogen.erreurs import ErreurSaisie
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        pack = self.racine / "pack"
        shutil.copytree(PACK_EXEMPLE, pack)
        structure = pack / "structure.yaml"
        structure.write_text(structure.read_text(encoding="utf-8").replace(
            "    police: polices/DejaVuSans-Bold.ttf\n", ""), encoding="utf-8")
        with self.assertRaises(ErreurSaisie) as contexte:
            generer_fichier(self.source, charger_pack(pack), self.racine / "b.docx")
        self.assertIn("police", str(contexte.exception))


@unittest.skipUnless(QT, "PySide6 / Pillow non installés")
class TestApercuIdentiqueAuWord(unittest.TestCase):
    """Exigence de l'auteur : l'image de l'éditeur est celle du Word et du PDF."""

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_meme_image(self):
        from mogen import images
        from mogen.gui.retouche import charger_image, image_retouchee
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            source = image_grise(dossier / "a.png", 600, 400)
            rotation, recadrage = 90, (0.05, 0.05, 0.95, 0.95)
            largeur, _hauteur = images.dimensions(source, rotation, recadrage)
            sortie = images.preparer_pour_word(
                source, rotation, recadrage, int(largeur / 200 * 914_400), 200, dossier,
                annotations_exemple(), POLICE)
            apercu = image_retouchee(charger_image(source), rotation, recadrage,
                                     annotations_exemple(), POLICE)
            apercu.save(str(dossier / "apercu.png"))
            with Image.open(sortie) as word, Image.open(dossier / "apercu.png") as qt:
                word, qt = word.convert("RGB"), qt.convert("RGB").resize(word.size)
                ecart = ImageChops.difference(word, qt)
                moyenne = max(ImageStat.Stat(ecart).mean)
                tres_differents = sum(1 for p in ecart.getdata() if max(p) > 80)
        self.assertLess(moyenne, 4.0)
        self.assertLess(tres_differents / (word.width * word.height), 0.005)


@unittest.skipUnless(QT, "PySide6 / Pillow non installés")
class TestFenetre(unittest.TestCase):
    """Outils d'annotation de la fenêtre « Retoucher et annoter »."""

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.image = image_grise(Path(self._tmp.name) / "a.png", 400, 200)

    def tearDown(self):
        self._tmp.cleanup()

    def dialogue(self, rotation=0, recadrage=None, annotations=(), police=POLICE):
        from mogen.gui.retouche import DialogueRetouche
        dialogue = DialogueRetouche(None, self.image, rotation, recadrage, "Essai",
                                    annotations, ("#0E7C86", "#263238"), police)
        dialogue.resize(800, 600)
        dialogue.show()
        self.application.processEvents()
        self.addCleanup(dialogue.close)
        return dialogue

    def ecran(self, zone, x, y):
        """Point de l'écran correspondant à (x, y) en fractions de l'image affichée."""
        cadre = zone._cadre_retouchee()
        return QPointF(cadre.left() + x * cadre.width(), cadre.top() + y * cadre.height())

    def test_dessiner_un_cercle(self):
        dialogue = self.dialogue()
        dialogue.choisir_outil("cercle")
        zone = dialogue.zone
        zone.appuyer(self.ecran(zone, 0.2, 0.2))
        zone.glisser(self.ecran(zone, 0.5, 0.6))
        zone.relacher(self.ecran(zone, 0.5, 0.6))
        dialogue.accept()
        _rotation, _recadrage, annotations = dialogue.resultat
        self.assertEqual(len(annotations), 1)
        cercle = annotations[0]
        self.assertEqual((cercle.forme, cercle.couleur), ("cercle", "#0E7C86"))
        for (x, y), (ax, ay) in zip(cercle.points, [(0.2, 0.2), (0.5, 0.6)]):
            self.assertAlmostEqual(x, ax, places=2)
            self.assertAlmostEqual(y, ay, places=2)

    def test_points_dans_le_repere_d_origine(self):
        """Dessin sur une image tournée et recadrée : points enregistrés dans la photo."""
        dialogue = self.dialogue(90, (0.0, 0.0, 1.0, 0.5))
        dialogue.choisir_outil("trait")
        zone = dialogue.zone
        zone.appuyer(self.ecran(zone, 0.0, 0.0))
        zone.relacher(self.ecran(zone, 1.0, 1.0))
        debut, fin = zone.annotations[0].points
        attendu_debut = geometrie.depuis_retouchee((0.0, 0.0), 90, (0.0, 0.0, 1.0, 0.5))
        self.assertAlmostEqual(debut[0], attendu_debut[0], places=2)
        self.assertAlmostEqual(debut[1], attendu_debut[1], places=2)

    def test_clic_simple_ignore(self):
        dialogue = self.dialogue()
        dialogue.choisir_outil("rectangle")
        point = self.ecran(dialogue.zone, 0.5, 0.5)
        dialogue.zone.appuyer(point)
        dialogue.zone.relacher(point)
        self.assertEqual(dialogue.zone.annotations, [])

    def test_palette_repliee_dans_un_bouton(self):
        """Couleur : un seul bouton à menu (palette du pack + « Autre couleur… »),
        comme l'éditeur de schéma ; l'icône du bouton montre la couleur en cours."""
        from PySide6.QtWidgets import QToolButton, QWidgetAction
        dialogue = self.dialogue()
        menu = dialogue.bouton_couleur.menu()
        self.assertIsNotNone(menu)
        grille = next(a for a in menu.actions() if isinstance(a, QWidgetAction)).defaultWidget()
        cases = grille.findChildren(QToolButton)
        self.assertEqual([c.toolTip() for c in cases], list(dialogue.palette))
        self.assertIn("Autre couleur…", [a.text() for a in menu.actions()])
        # Aucune case de couleur dans la rangée des réglages elle-même.
        self.assertFalse(hasattr(dialogue, "boutons_couleurs"))
        cases[1].click()
        self.assertEqual(dialogue.zone.couleur, dialogue.palette[1].upper())
        image = dialogue.bouton_couleur.icon().pixmap(16, 16).toImage()
        self.assertEqual(image.pixelColor(8, 8).name().upper(), dialogue.palette[1].upper())

    def test_texte_selection_deplacement_suppression(self):
        dialogue = self.dialogue()
        zone = dialogue.zone
        zone.demander_texte = lambda actuel: "Repère"
        dialogue.choisir_outil("texte")
        zone.appuyer(self.ecran(zone, 0.1, 0.1))
        self.assertEqual(zone.annotations[0].texte, "Repère")
        # Réglages appliqués à l'annotation choisie.
        dialogue.choisir_couleur("#263238")
        dialogue.choix_taille.setValue(12)
        self.assertEqual(zone.annotations[0].couleur, "#263238")
        self.assertAlmostEqual(zone.annotations[0].taille, 0.06)
        # Sélection et déplacement.
        dialogue.choisir_outil("selection")
        zone.selection = None
        prise = self.ecran(zone, 0.12, 0.13)
        zone.appuyer(prise)
        self.assertEqual(zone.selection, 0)
        zone.relacher(QPointF(prise.x() + 40, prise.y()))
        self.assertGreater(zone.annotations[0].points[0][0], 0.1)
        # Suppression.
        dialogue.bouton_supprimer.click()
        self.assertEqual(zone.annotations, [])

    def test_fond_du_texte_choisi(self):
        dialogue = self.dialogue()
        zone = dialogue.zone
        zone.demander_texte = lambda actuel: "Repère"
        dialogue.choisir_outil("texte")
        zone.appuyer(self.ecran(zone, 0.1, 0.1))
        self.assertEqual(zone.annotations[0].fond, "#FFFFFF")  # fond blanc par défaut
        dialogue.case_fond.setChecked(False)
        self.assertEqual(zone.annotations[0].fond, "")
        dialogue.choisir_fond("#FFD600")
        self.assertEqual(zone.annotations[0].fond, "#FFD600")
        self.assertTrue(dialogue.case_fond.isChecked())

    def test_texte_impossible_sans_police(self):
        dialogue = self.dialogue(police=None)
        self.assertFalse(dialogue.boutons_outils["texte"].isEnabled())

    def test_annuler_ne_change_rien(self):
        depart = [Annotation("trait", [(0.1, 0.1), (0.9, 0.9)])]
        dialogue = self.dialogue(annotations=depart)
        dialogue.zone.selection = 0
        dialogue.zone.supprimer_selection()
        dialogue.reject()
        self.assertEqual(len(depart), 1)
        self.assertEqual(len(dialogue.resultat[2]), 1)

    def test_carte_de_figure(self):
        from mogen.gui.retouche import DialogueRetouche
        from mogen.pack import CataloguePacks
        from tests.exemples_mogen import ContexteFenetre, creer_archive_depuis_texte
        contexte = ContexteFenetre(self)
        archive = creer_archive_depuis_texte(contexte.dossier / "PRO-601.mogen", SOURCE,
                                             {"images/a.png": self.image.read_bytes()})
        fenetre = contexte.fenetre(catalogue=CataloguePacks(DOSSIER_PACKS_TEST,
                                                            "exemple"))
        onglet = fenetre.ouvrir(archive)
        onglet.selectionner(("etape", 0))
        carte = onglet._panneau_element.panneau_figures.cartes[0]

        def ajouter_fleche(dialogue):
            self.assertEqual(len(dialogue.zone.annotations), 2)
            self.assertIsNotNone(dialogue.zone.famille)  # police du pack transmise
            dialogue.zone.annotations.append(Annotation("fleche", [(0.1, 0.9), (0.4, 0.5)]))
            dialogue.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(DialogueRetouche, "exec", ajouter_fleche):
            carte._retoucher()
        self.assertEqual([a.forme for a in onglet.document.etapes[0].figures[0].annotations],
                         ["cercle", "texte", "fleche"])
        onglet.annuler()
        self.assertEqual(len(onglet.document.etapes[0].figures[0].annotations), 2)


if __name__ == "__main__":
    unittest.main()
