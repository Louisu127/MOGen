"""
Tests des retouches de figure (D59) : rotation par quarts de tour, recadrage,
réduction des photos au rendu, orientation EXIF ignorée.

Couvre : édition (quarts de tour, recadrage qui suit), lecteur et écrivain
(clés « rotation » et « recadrage »), pack (``resolution``), module
``images`` (Pillow), rendu Word et éditeur (fenêtre « Retoucher la figure »).

Parties ignorées si ruamel.yaml, Pillow, python-docx/docxtpl ou PySide6
manquent. Lancement : tests.bat test_retouche
"""

import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from mogen import edition
from mogen.modele import Etape, Figure

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False
try:
    from PIL import Image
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

#: Couleurs des quatre quarts de l'image de test (haut-gauche, haut-droite,
#: bas-gauche, bas-droite) : permettent de vérifier rotation et recadrage.
ROUGE, VERT, BLEU, JAUNE = (220, 0, 0), (0, 200, 0), (0, 0, 220), (230, 230, 0)


def image_quarts(chemin: Path, largeur: int = 200, hauteur: int = 100,
                 format_image: str | None = None, exif_orientation: int | None = None) -> Path:
    """Image de test en quatre quarts de couleur (Pillow)."""
    image = Image.new("RGB", (largeur, hauteur))
    for x0, y0, couleur in ((0, 0, ROUGE), (largeur // 2, 0, VERT),
                            (0, hauteur // 2, BLEU), (largeur // 2, hauteur // 2, JAUNE)):
        image.paste(couleur, (x0, y0, x0 + largeur // 2, y0 + hauteur // 2))
    options = {}
    if exif_orientation is not None:
        exif = image.getexif()
        exif[0x0112] = exif_orientation
        options["exif"] = exif
    image.save(chemin, format_image, **options)
    return chemin


def proche(couleur, attendue, tolerance=40) -> bool:
    """Couleur proche d'une autre (compression JPEG)."""
    return all(abs(a - b) <= tolerance for a, b in zip(couleur[:3], attendue))


class TestEdition(unittest.TestCase):
    """Quarts de tour et recadrage qui suit (sans bibliothèque externe)."""

    def test_tourner_recadrage(self):
        moitie_gauche = (0.0, 0.0, 0.5, 1.0)
        self.assertEqual(edition.tourner_recadrage(moitie_gauche, 1), (0.0, 0.0, 1.0, 0.5))
        self.assertEqual(edition.tourner_recadrage(moitie_gauche, -1), (0.0, 0.5, 1.0, 1.0))
        self.assertIsNone(edition.tourner_recadrage(None, 1))
        # Quatre quarts de tour : retour au départ ; aller-retour aussi.
        quelconque = (0.1, 0.2, 0.7, 0.9)
        resultat = quelconque
        for _ in range(4):
            resultat = edition.tourner_recadrage(resultat, 1)
        self.assertEqual([round(v, 9) for v in resultat], list(quelconque))
        retour = edition.tourner_recadrage(edition.tourner_recadrage(quelconque, 1), -1)
        self.assertEqual([round(v, 9) for v in retour], list(quelconque))

    def test_tourner_figure(self):
        figure = Figure("images/a.png", rotation=270, recadrage=(0.0, 0.0, 0.5, 1.0))
        edition.tourner_figure(figure, 1)
        self.assertEqual((figure.rotation, figure.recadrage), (0, (0.0, 0.0, 1.0, 0.5)))
        edition.tourner_figure(figure, -1)
        self.assertEqual(figure.rotation, 270)

    def test_changer_d_image_remet_a_zero(self):
        etape = Etape("a", figures=[Figure("images/a.png", "Titre", rotation=90,
                                           recadrage=(0.1, 0.1, 0.9, 0.9))])
        edition.changer_image_figure(etape, 0, "images/b.png")
        figure = etape.figures[0]
        self.assertEqual((figure.fichier, figure.titre, figure.rotation, figure.recadrage),
                         ("images/b.png", "Titre", 0, None))


SOURCE = """\
etapes:
  - id: a
    titre: A
    figures:
      - fichier: images/a.png
        titre: Tournée
        rotation: 90
        recadrage: [0.1, 0.05, 0.9, 0.95]
      - fichier: images/b.png
        titre: Simple
"""


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestLectureEcriture(unittest.TestCase):

    def lire(self, texte):
        from mogen.lecteur import lire_texte
        return lire_texte(texte, "document.yaml")

    def test_lecture(self):
        resultat = self.lire(SOURCE)
        self.assertFalse(resultat.diagnostics)
        tournee, simple = resultat.document.etapes[0].figures
        self.assertEqual((tournee.rotation, tournee.recadrage), (90, (0.1, 0.05, 0.9, 0.95)))
        self.assertEqual((simple.rotation, simple.recadrage), (0, None))

    def test_valeurs_refusees(self):
        for remplacement, cle in (("rotation: 90", "rotation: 45"),
                                  ("rotation: 90", "rotation: oui"),
                                  ("[0.1, 0.05, 0.9, 0.95]", "[0.9, 0.05, 0.1, 0.95]"),
                                  ("[0.1, 0.05, 0.9, 0.95]", "[0.1, 0.05, 1.2, 0.95]"),
                                  ("[0.1, 0.05, 0.9, 0.95]", "[0.1, 0.05, 0.9]")):
            with self.subTest(cle=cle):
                resultat = self.lire(SOURCE.replace(remplacement, cle))
                self.assertEqual(len(resultat.diagnostics.erreurs), 1)
                figure = resultat.document.etapes[0].figures[0]
                if cle.startswith("rotation"):
                    self.assertEqual(figure.rotation, 0)
                else:
                    self.assertIsNone(figure.recadrage)

    def test_fichier_inchange(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE)
        self.assertEqual(texte_yaml(resultat.document, resultat.source), SOURCE)

    def test_ecriture_et_retrait(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE)
        tournee, simple = resultat.document.etapes[0].figures
        tournee.rotation, tournee.recadrage = 0, None
        simple.rotation, simple.recadrage = 270, (0.123456789, 0.0, 1.0, 0.5)
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("""      - fichier: images/a.png
        titre: Tournée
      - fichier: images/b.png
        titre: Simple
        rotation: 270
        recadrage: [0.1235, 0.0, 1.0, 0.5]
""", texte)
        relu = self.lire(texte)
        self.assertFalse(relu.diagnostics)
        self.assertEqual(relu.document.etapes[0].figures[1].recadrage, (0.1235, 0.0, 1.0, 0.5))

    def test_valeur_refusee_conservee(self):
        from mogen.ecrivain import texte_yaml
        texte = SOURCE.replace("rotation: 90", "rotation: 45").replace(
            "[0.1, 0.05, 0.9, 0.95]", "[0.9, 0.05, 0.1, 0.95]")
        resultat = self.lire(texte)
        resultat.document.etapes[0].figures[0].titre = "Autre"
        reecrit = texte_yaml(resultat.document, resultat.source)
        self.assertIn("rotation: 45", reecrit)
        self.assertIn("recadrage: [0.9, 0.05, 0.1, 0.95]", reecrit)


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestPack(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name) / "pack"
        shutil.copytree(PACK_EXEMPLE, self.dossier)

    def tearDown(self):
        self._tmp.cleanup()

    def regler(self, valeur: str):
        from mogen.pack import charger_pack
        chemin = self.dossier / "structure.yaml"
        texte = chemin.read_text(encoding="utf-8")
        self.assertIn("    resolution: 200\n", texte)
        chemin.write_text(texte.replace("    resolution: 200\n", f"    resolution: {valeur}\n"),
                          encoding="utf-8")
        return charger_pack(self.dossier)

    def test_valeurs(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import ParametresFigure
        self.assertEqual(ParametresFigure().resolution, 200)
        self.assertEqual(self.regler("0").rendu.figure.resolution, 0)
        shutil.rmtree(self.dossier)
        shutil.copytree(PACK_EXEMPLE, self.dossier)
        self.assertEqual(self.regler("300").rendu.figure.resolution, 300)
        for valeur in ("50", "1000", "oui"):
            shutil.rmtree(self.dossier)
            shutil.copytree(PACK_EXEMPLE, self.dossier)
            with self.subTest(valeur=valeur), self.assertRaises(ErreurConfiguration):
                self.regler(valeur)


@unittest.skipUnless(PILLOW, "Pillow non installé")
class TestImages(unittest.TestCase):
    """Module ``images`` : dimensions et image préparée pour le Word."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.sortie = self.dossier / "sortie"
        self.png = image_quarts(self.dossier / "quarts.png")
        self.jpg = image_quarts(self.dossier / "quarts.jpg")

    def tearDown(self):
        self._tmp.cleanup()

    def preparer(self, chemin, rotation=0, recadrage=None, largeur_emu=914_400 * 4,
                 resolution=200):
        from mogen.images import preparer_pour_word
        return preparer_pour_word(chemin, rotation, recadrage, largeur_emu, resolution,
                                  self.sortie)

    def test_dimensions(self):
        from mogen.images import dimensions
        self.assertEqual(dimensions(self.png), (200, 100))
        self.assertEqual(dimensions(self.png, 90), (100, 200))
        self.assertEqual(dimensions(self.png, 0, (0.0, 0.0, 0.5, 0.5)), (100, 50))
        self.assertEqual(dimensions(self.png, 270, (0.0, 0.0, 1.0, 0.25)), (100, 50))

    def test_image_inchangee(self):
        # 200 px sur 4 pouces à 200 dpi (800 px utiles) : rien à faire.
        self.assertEqual(self.preparer(self.png), self.png)
        self.assertEqual(self.preparer(self.jpg), self.jpg)
        self.assertFalse(self.sortie.exists() and any(self.sortie.iterdir()))

    def test_rotation(self):
        resultat = self.preparer(self.png, rotation=90)
        self.assertNotEqual(resultat, self.png)
        with Image.open(resultat) as image:
            self.assertEqual((image.format, image.size), ("PNG", (100, 200)))
            # Quart de tour horaire : le bleu (bas-gauche) passe en haut à gauche.
            self.assertEqual(image.getpixel((10, 10))[:3], BLEU)
            self.assertEqual(image.getpixel((90, 10))[:3], ROUGE)
        with Image.open(self.png) as originale:  # original intact
            self.assertEqual(originale.size, (200, 100))

    def test_recadrage_jpeg(self):
        resultat = self.preparer(self.jpg, recadrage=(0.5, 0.5, 1.0, 1.0))
        with Image.open(resultat) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (100, 50)))
            self.assertTrue(proche(image.getpixel((50, 25)), JAUNE))

    def test_reduction(self):
        grande = image_quarts(self.dossier / "grande.jpg", 2000, 1000)
        # 2 pouces à 200 dpi = 400 px utiles.
        resultat = self.preparer(grande, largeur_emu=914_400 * 2, resolution=200)
        with Image.open(resultat) as image:
            self.assertEqual(image.size, (400, 200))
        # Résolution 0 : jamais réduite.
        self.assertEqual(self.preparer(grande, largeur_emu=914_400 * 2, resolution=0), grande)
        # À peine trop grande (moins de 15 %) : laissée telle quelle.
        self.assertEqual(self.preparer(grande, largeur_emu=int(914_400 * 9), resolution=200),
                         grande)

    def test_orientation_exif_ignoree(self):
        """Une photo marquée « à tourner » (EXIF) est réécrite sans cette marque,
        pixels inchangés : le Word montre ce que montre l'éditeur."""
        photo = image_quarts(self.dossier / "exif.jpg", exif_orientation=6)
        resultat = self.preparer(photo)
        self.assertNotEqual(resultat, photo)
        with Image.open(resultat) as image:
            self.assertEqual(image.size, (200, 100))
            self.assertEqual(image.getexif().get(0x0112, 1), 1)
            self.assertTrue(proche(image.getpixel((10, 10)), ROUGE))

    def test_image_illisible(self):
        from mogen.images import ImageIllisible, dimensions
        abimee = self.dossier / "abimee.png"
        abimee.write_bytes(b"pas une image")
        with self.assertRaises(ImageIllisible):
            dimensions(abimee)
        with self.assertRaises(ImageIllisible):
            self.preparer(abimee)


@unittest.skipUnless(WORD, "python-docx / docxtpl / Pillow non installés")
class TestRenduWord(unittest.TestCase):

    def test_image_retouchee_dans_le_word(self):
        from docx import Document as ouvrir_docx
        from docx.oxml.ns import qn

        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire) / "doc"
            (dossier / "images").mkdir(parents=True)
            image_quarts(dossier / "images" / "a.png", 400, 200)
            texte = """\
metadonnees:
  reference: PRO-500
  titre: Retouche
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
        titre: Tournée et recadrée
        rotation: 90
        recadrage: [0.0, 0.0, 1.0, 0.5]
"""
            source = dossier / "document.yaml"
            source.write_text(texte, encoding="utf-8")
            sortie = Path(temporaire) / "retouche.docx"
            generer_fichier(source, charger_pack(PACK_EXEMPLE), sortie)
            # Image tournée (200 × 400) puis moitié haute gardée : 200 × 200.
            resultat = ouvrir_docx(str(sortie))
            etendue = next(resultat.element.body.iter(qn("wp:extent")))
            self.assertEqual(int(etendue.get("cx")), int(etendue.get("cy")))
            with zipfile.ZipFile(sortie) as archive:
                medias = [n for n in archive.namelist() if n.startswith("word/media/")]
                self.assertEqual(len(medias), 1)
                with archive.open(medias[0]) as flux, Image.open(flux) as image:
                    self.assertEqual(image.size, (200, 200))
                    # Moitié haute de l'image tournée : bleu à gauche, rouge à droite.
                    self.assertEqual(image.getpixel((10, 10))[:3], BLEU)
                    self.assertEqual(image.getpixel((190, 10))[:3], ROUGE)
            # L'image d'origine n'a pas changé.
            with Image.open(dossier / "images" / "a.png") as originale:
                self.assertEqual(originale.size, (400, 200))


@unittest.skipUnless(QT, "PySide6 / Pillow non installés")
class TestEditeur(unittest.TestCase):
    """Fenêtre « Retoucher la figure » et bouton de la carte."""

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.image = image_quarts(Path(self._tmp.name) / "a.png", 200, 100)

    def tearDown(self):
        self._tmp.cleanup()

    def dialogue(self, rotation=0, recadrage=None):
        from mogen.gui.retouche import DialogueRetouche
        dialogue = DialogueRetouche(None, self.image, rotation, recadrage, "Essai")
        self.addCleanup(dialogue.deleteLater)
        return dialogue

    def test_image_retouchee(self):
        from mogen.gui.retouche import charger_image, image_retouchee
        image = image_retouchee(charger_image(self.image), 90, (0.0, 0.0, 1.0, 0.5))
        self.assertEqual((image.width(), image.height()), (100, 100))
        couleur = image.pixelColor(10, 10)
        self.assertEqual((couleur.red(), couleur.green(), couleur.blue()), BLEU)

    def test_tracer_puis_accepter(self):
        dialogue = self.dialogue()
        zone = dialogue.zone
        zone._mode, zone._depart, zone._rectangle_depart = "nouveau", QPointF(0.5, 0.0), \
            zone.rectangle
        zone.glisser_vers(QPointF(1.0, 1.0))
        dialogue.accept()
        self.assertEqual(dialogue.resultat, (0, (0.5, 0.0, 1.0, 1.0), []))

    def test_rotation_le_rectangle_suit(self):
        dialogue = self.dialogue(0, (0.0, 0.0, 0.5, 1.0))
        dialogue.tourner(1)
        self.assertEqual(dialogue.zone.image.width(), 100)  # image affichée tournée
        dialogue.accept()
        self.assertEqual(dialogue.resultat, (90, (0.0, 0.0, 1.0, 0.5), []))

    def test_proportion_carree(self):
        dialogue = self.dialogue()
        dialogue.choix_proportion.setCurrentText("Carré (1:1)")
        gauche, haut, droite, bas = dialogue.zone.rectangle
        # Image 200 × 100 : le plus grand carré fait 100 × 100 px, centré.
        self.assertAlmostEqual((droite - gauche) * 200, (bas - haut) * 100)
        self.assertAlmostEqual(gauche, 0.25)
        # Un tracé garde la proportion.
        zone = dialogue.zone
        zone._mode, zone._depart, zone._rectangle_depart = "nouveau", QPointF(0.0, 0.0), \
            zone.rectangle
        zone.glisser_vers(QPointF(0.3, 0.9))
        gauche, haut, droite, bas = zone.rectangle
        self.assertAlmostEqual((droite - gauche) * 200, (bas - haut) * 100)

    def test_image_entiere(self):
        dialogue = self.dialogue(180, (0.1, 0.1, 0.6, 0.6))
        dialogue.image_entiere()
        dialogue.accept()
        self.assertEqual(dialogue.resultat, (180, None, []))

    def test_bouton_de_la_carte(self):
        from mogen.gui.retouche import DialogueRetouche
        from mogen.pack import CataloguePacks
        from tests.exemples_mogen import ContexteFenetre, creer_archive_depuis_texte
        contexte = ContexteFenetre(self)
        archive = creer_archive_depuis_texte(
            contexte.dossier / "PRO-501.mogen", SOURCE, {
                "images/a.png": self.image.read_bytes(), "images/b.png": self.image.read_bytes()})
        fenetre = contexte.fenetre(catalogue=CataloguePacks(DOSSIER_PACKS_TEST,
                                                            "exemple"))
        onglet = fenetre.ouvrir(archive)
        onglet.selectionner(("etape", 0))
        carte = onglet._panneau_element.panneau_figures.cartes[1]
        self.assertTrue(carte.bouton_retoucher.isEnabled())

        def accepter(dialogue):
            dialogue.tourner(1)
            dialogue.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(DialogueRetouche, "exec", accepter):
            carte._retoucher()
        figure = onglet.document.etapes[0].figures[1]
        self.assertEqual((figure.rotation, figure.recadrage), (90, None))
        # La miniature montre l'image tournée (plus haute que large).
        carte = onglet._panneau_element.panneau_figures.cartes[1]
        pixmap = carte.miniature.pixmap()
        self.assertGreater(pixmap.height(), pixmap.width())
        onglet.annuler()
        self.assertEqual(onglet.document.etapes[0].figures[1].rotation, 0)


if __name__ == "__main__":
    unittest.main()
