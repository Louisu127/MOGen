"""
test_schemas.py — Tests des schémas blocs (D68).

Couvre : géométrie commune (bords des formes, flèches accrochées, coupure
du texte, cadre, ordre de dessin) ; lecture et réécriture fidèle de la clé
« schema: » ; règles du validateur ; type réservé dans les packs ; image du
Word (taille naturelle, réduction à la page, légende, disposition « côté »,
fond transparent, police exigée) ; **aperçu de l'éditeur identique au
Word** ; fenêtre de dessin (poser, glisser, relier, déplacer, redimensionner,
supprimer, couleurs, annuler / rétablir) ; carte du bloc et bouton
« + Schéma » dans l'éditeur.
"""

from __future__ import annotations

import copy
import math
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from mogen import edition
from mogen import schema as geometrie
from mogen.modele import (COULEUR_SCHEMA, ElementSchema, LiaisonSchema, Schema,
                          TYPE_BLOC_SCHEMA)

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


def schema_exemple() -> Schema:
    """Petit logigramme : début → décision → action, avec un libellé."""
    return Schema(
        elements=[
            ElementSchema("b1", "arrondi", 0, 0, 30, 12, "Début"),
            ElementSchema("b2", "losange", 0, 22, 34, 18, "Pression OK ?"),
            ElementSchema("b3", "rectangle", 60, 25, 36, 12, "Ouvrir la vanne V2",
                          fond="#0E7C86"),
            ElementSchema("b4", "cercle", 0, 50, 22, 14, "Fin", couleur="#E53935"),
            ElementSchema("b5", "texte", 40, 28, 12, 6, "non"),
        ],
        liaisons=[LiaisonSchema("b1", "b2"), LiaisonSchema("b2", "b3", "#E53935"),
                  LiaisonSchema("b2", "b4")],
        titre="Logique de mise en pression")


# ---------------------------------------------------------------------------
# Géométrie (sans dépendance)
# ---------------------------------------------------------------------------

class TestGeometrie(unittest.TestCase):

    def test_point_de_bord_des_formes(self):
        rectangle = ElementSchema("a", "rectangle", 0, 0, 20, 10)
        x, y = geometrie.point_de_bord(rectangle, (50, 5))
        self.assertAlmostEqual(x, 20, places=4)
        self.assertAlmostEqual(y, 5, places=4)
        losange = ElementSchema("b", "losange", 0, 0, 20, 10)
        x, y = geometrie.point_de_bord(losange, (10, 50))
        self.assertAlmostEqual((x, y)[1], 10, places=4)  # sommet bas
        cercle = ElementSchema("c", "cercle", 0, 0, 20, 20)
        x, y = geometrie.point_de_bord(cercle, (30, 30))
        self.assertAlmostEqual(math.hypot(x - 10, y - 10), 10, places=4)
        # Bouts arrondis : vers la droite et un peu le bas, le bord est sur le demi-cercle.
        arrondi = ElementSchema("d", "arrondi", 0, 0, 30, 10)  # rayon 5
        x, y = geometrie.point_de_bord(arrondi, (100, 15))
        self.assertLessEqual(math.hypot(x - 25, y - 5), 5 + 1e-4)
        self.assertGreater(x, 25)

    def test_contient(self):
        arrondi = ElementSchema("d", "arrondi", 0, 0, 30, 10)
        self.assertTrue(geometrie.contient(arrondi, (15, 5)))
        self.assertFalse(geometrie.contient(arrondi, (0.2, 0.2)))  # coin arrondi
        self.assertTrue(geometrie.contient(ElementSchema("r", "rectangle", 0, 0, 30, 10),
                                           (0.2, 0.2)))

    def test_coupure_des_lignes(self):
        # Mesure approchée : 0,55 × taille par caractère.
        largeur_caractere = 0.55 * geometrie.TAILLE_TEXTE_MM
        lignes = geometrie.couper_lignes("un deux trois quatre", largeur_caractere * 9)
        self.assertEqual(lignes, ["un deux", "trois", "quatre"])
        self.assertEqual(geometrie.couper_lignes("a\nb", 100), ["a", "b"])
        self.assertEqual(geometrie.couper_lignes("motbeaucouptroplong", 5),
                         ["motbeaucouptroplong"])  # jamais coupé au milieu

    def test_texte_centre(self):
        element = ElementSchema("a", "rectangle", 10, 10, 40, 20, "Pompe")
        (ligne,) = geometrie.mise_en_page(element)
        self.assertAlmostEqual(ligne.x + ligne.largeur / 2, 30, places=4)
        self.assertAlmostEqual(ligne.y + ligne.hauteur / 2, 20, places=4)

    def test_fleche_accrochee_aux_bords(self):
        schema = Schema([ElementSchema("a", "rectangle", 0, 0, 20, 10),
                         ElementSchema("b", "rectangle", 50, 0, 20, 10)],
                        [LiaisonSchema("a", "b")])
        fleche = geometrie.geometrie_liaison(schema, schema.liaisons[0])
        demi = geometrie.EPAISSEUR_MM / 2
        self.assertAlmostEqual(fleche.debut[0], 20 + demi, places=4)
        self.assertAlmostEqual(fleche.triangle[0][0], 50 - demi, places=4)  # pointe
        self.assertAlmostEqual(fleche.base[0], 50 - demi - geometrie.POINTE_LONGUEUR_MM,
                               places=4)
        # La flèche suit l'élément déplacé.
        schema.elements[1].y = 40
        suivie = geometrie.geometrie_liaison(schema, schema.liaisons[0])
        self.assertGreater(suivie.triangle[0][1], 20)

    def test_fleche_impossible(self):
        schema = Schema([ElementSchema("a", "rectangle", 0, 0, 20, 10),
                         ElementSchema("b", "rectangle", 5, 2, 20, 10)],
                        [LiaisonSchema("a", "b"), LiaisonSchema("a", "x")])
        self.assertIsNone(geometrie.geometrie_liaison(schema, schema.liaisons[0]))
        self.assertIsNone(geometrie.geometrie_liaison(schema, schema.liaisons[1]))

    def test_cadre_sur_la_page(self):
        schema = Schema([ElementSchema("a", "rectangle", 70, 20, 30, 12)])
        x0, y0, x1, y1 = geometrie.cadre_page(schema, 170)
        self.assertEqual((x0, x1), (0.0, 170))           # toute la largeur de la page
        self.assertAlmostEqual(y0, geometrie.cadre(schema)[1])  # hauteur du contenu
        self.assertAlmostEqual(geometrie.taille_naturelle(schema, None, 170)[0], 170)
        # Un élément collé au bord ne fait pas déborder ; un élément hors de la
        # page élargit le cadre (rien n'est coupé).
        self.assertEqual(geometrie.cadre_page(
            Schema([ElementSchema("a", "rectangle", 0, 0, 170, 12)]), 170)[::2], (0.0, 170))
        x0, _, x1, _ = geometrie.cadre_page(
            Schema([ElementSchema("a", "rectangle", -20, 0, 30, 12),
                    ElementSchema("b", "rectangle", 160, 0, 30, 12)]), 170)
        self.assertLess(x0, -20)
        self.assertGreater(x1, 190)
        self.assertEqual(geometrie.cadre_page(schema, None), geometrie.cadre(schema))

    def test_cadre_et_taille(self):
        schema = Schema([ElementSchema("a", "rectangle", 10, 20, 30, 12)])
        x0, y0, x1, y1 = geometrie.cadre(schema)
        marge = geometrie.MARGE_CADRE_MM + geometrie.EPAISSEUR_MM / 2
        self.assertAlmostEqual(x0, 10 - marge)
        self.assertAlmostEqual(y1, 32 + marge)
        self.assertAlmostEqual(geometrie.taille_naturelle(schema)[0], 30 + 2 * marge)
        self.assertEqual(geometrie.cadre(Schema()), (0.0, 0.0, 10.0, 10.0))

    def test_ordre_des_primitives(self):
        natures = [p.nature for p in geometrie.primitives(schema_exemple(), 4.0)]
        # Formes fermées d'abord, flèches ensuite, texte libre « non » en dernier.
        self.assertEqual(natures[:2], ["arrondi_plein", "arrondi"])
        self.assertIn("contour", natures)        # losange
        self.assertIn("ellipse", natures)        # cercle
        dernier_polygone = max(i for i, n in enumerate(natures) if n == "polygone")
        self.assertEqual(natures[dernier_polygone + 1:], ["fond", "texte"])

    def test_couleurs_et_echelle(self):
        primitives = geometrie.primitives(schema_exemple(), 10.0)
        fond_orange = [p for p in primitives if p.nature == "fond" and p.couleur == (14, 124, 134)]
        self.assertEqual(len(fond_orange), 1)
        (x0, y0), (x1, y1) = fond_orange[0].points
        self.assertAlmostEqual(x1 - x0, 360.0)  # 36 mm × 10 px/mm
        traits = [p for p in primitives if p.nature == "ligne"]
        self.assertAlmostEqual(traits[0].epaisseur, geometrie.EPAISSEUR_MM * 10)

    def test_nouvel_identifiant(self):
        schema = Schema([ElementSchema("b1"), ElementSchema("b3")])
        self.assertEqual(schema.nouvel_identifiant(), "b2")

    def test_copie_neuve_detache_le_schema(self):
        bloc = edition.nouveau_bloc_schema(Schema([ElementSchema("b1", source=4)],
                                                  [LiaisonSchema("b1", "b1", source=5)]))
        bloc.source = 3
        copie = edition.copie_neuve(bloc)
        self.assertEqual(copie.type_bloc, TYPE_BLOC_SCHEMA)
        self.assertIsNone(copie.schema.elements[0].source)
        self.assertIsNone(copie.schema.liaisons[0].source)
        self.assertEqual(bloc.schema.elements[0].source, 4)  # original intact


# ---------------------------------------------------------------------------
# Fichier
# ---------------------------------------------------------------------------

SOURCE = """\
etapes:
  - id: a
    titre: A
    blocs:
      - type: schema
        schema:
          titre: Circuit   # commentaire gardé
          elements:
            - id: b1
              forme: rectangle
              position: [10, 5]
              taille: [30, 12]
              texte: Pompe
            - id: b2
              forme: losange
              position: [10, 30]
              taille: [34, 18]
              texte: |-
                Pression
                OK ?
              couleur: '#E53935'
              fond: '#FFFFFF'
          liaisons:
            - de: b1
              vers: b2
"""


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestLectureEcriture(unittest.TestCase):

    def lire(self, texte):
        from mogen.lecteur import lire_texte
        return lire_texte(texte, "document.yaml")

    def test_lecture(self):
        resultat = self.lire(SOURCE)
        self.assertFalse(list(resultat.diagnostics))
        bloc = resultat.document.etapes[0].blocs[0]
        self.assertEqual(bloc.type_bloc, TYPE_BLOC_SCHEMA)
        schema = bloc.schema
        self.assertEqual(schema.titre, "Circuit")
        b1, b2 = schema.elements
        self.assertEqual((b1.forme, b1.x, b1.y, b1.largeur, b1.hauteur), ("rectangle", 10, 5,
                                                                          30, 12))
        self.assertEqual((b1.couleur, b1.fond), (COULEUR_SCHEMA, ""))  # absents
        self.assertEqual((b2.texte, b2.couleur, b2.fond), ("Pression\nOK ?", "#E53935",
                                                          "#FFFFFF"))
        self.assertEqual((schema.liaisons[0].de, schema.liaisons[0].vers), ("b1", "b2"))

    def test_fichier_inchange(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE)
        self.assertEqual(texte_yaml(resultat.document, resultat.source), SOURCE)

    def test_erreurs_de_forme(self):
        texte = SOURCE.replace("forme: rectangle", "forme: ovale").replace(
            "taille: [34, 18]", "taille: [34, -1]").replace(
            "couleur: '#E53935'", "couleur: rouge").replace(
            "      - type: schema\n", "      - type: explication\n        texte: x\n")
        messages = [str(d) for d in self.lire(texte).diagnostics]
        self.assertTrue(any("forme « ovale » inconnue" in m for m in messages))
        self.assertTrue(any("« taille »" in m for m in messages))
        self.assertTrue(any("type doit être « schema »" in m for m in messages))
        self.assertTrue(any("« texte » n'a pas de sens" in m for m in messages))
        schema = self.lire(texte).document.etapes[0].blocs[0].schema
        self.assertEqual(schema.elements, [])  # les deux éléments mal formés : non lus

    def test_element_non_lu_conserve(self):
        from mogen.ecrivain import texte_yaml
        texte = SOURCE.replace("forme: losange", "forme: hexagone")
        resultat = self.lire(texte)
        schema = resultat.document.etapes[0].blocs[0].schema
        schema.elements[0].x = 20
        ecrit = texte_yaml(resultat.document, resultat.source)
        self.assertIn("forme: hexagone", ecrit)        # pas détruit
        self.assertIn("position: [20, 5]", ecrit)

    def test_ecriture_d_un_nouveau_schema(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = self.lire("etapes:\n  - id: a\n    titre: A\n")
        etape = resultat.document.etapes[0]
        schema = Schema([ElementSchema("b1", "rectangle", 2.25, 3, 30, 12, "Pompe\nP1"),
                         ElementSchema("b2", "texte", 40, 3, 10, 6, "oui", fond="")],
                        [LiaisonSchema("b1", "b2", "#0E7C86")])
        etape.blocs.append(edition.nouveau_bloc_schema(schema))
        ecrit = texte_yaml(resultat.document, resultat.source)
        self.assertIn("type: schema", ecrit)
        self.assertIn("position: [2.2, 3]", ecrit)     # au dixième de mm
        self.assertIn("texte: |-", ecrit)               # deux lignes
        self.assertNotIn("couleur: '#263238'", ecrit)   # couleur par défaut non écrite
        self.assertIn("couleur: '#0E7C86'", ecrit)
        relu = lire_texte(ecrit, "document.yaml").document.etapes[0].blocs[0].schema
        self.assertEqual(relu.elements[1].fond, "")
        self.assertEqual(relu.liaisons[0].couleur, "#0E7C86")
        self.assertEqual(relu.elements[0].texte, "Pompe\nP1")

    def test_schema_retire_des_elements(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire(SOURCE)
        schema = resultat.document.etapes[0].blocs[0].schema
        schema.liaisons.clear()
        schema.titre = ""
        ecrit = texte_yaml(resultat.document, resultat.source)
        self.assertNotIn("liaisons", ecrit)
        self.assertNotIn("titre: Circuit", ecrit)


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestValidateur(unittest.TestCase):

    def messages(self, schema: Schema) -> list[str]:
        from mogen.modele import Document, Etape
        from mogen.validateur import valider
        document = Document(operatoire=[Etape("a", "A", [edition.nouveau_bloc_schema(schema)])])
        return [str(d) for d in valider(document)]

    def test_schema_correct(self):
        messages = self.messages(schema_exemple())
        self.assertFalse([m for m in messages if "schéma" in m], messages)
        self.assertFalse([m for m in messages if "type de bloc" in m], messages)

    def test_regles(self):
        self.assertTrue(any("schéma vide" in m for m in self.messages(Schema())))
        schema = Schema([ElementSchema("b1"), ElementSchema("b1"),
                         ElementSchema("b2", "texte", texte=" ")],
                        [LiaisonSchema("b1", "b9"), LiaisonSchema("b1", "b1"),
                         LiaisonSchema("b1", "b2"), LiaisonSchema("b1", "b2")])
        messages = self.messages(schema)
        for attendu in ("« b1 » en double", "absent du schéma", "à lui-même",
                        "texte libre vide", "avertissement : schéma : liaison"):
            self.assertTrue(any(attendu in m for m in messages), (attendu, messages))

    def test_type_reserve_dans_le_pack(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import charger_pack
        with tempfile.TemporaryDirectory() as temporaire:
            pack = Path(temporaire) / "pack"
            shutil.copytree(PACK_EXEMPLE, pack)
            structure = pack / "structure.yaml"
            texte = structure.read_text(encoding="utf-8")
            texte = texte.replace("types_blocs:\n", "types_blocs:\n  schema:\n    style: Normal\n",
                                  1)
            structure.write_text(texte, encoding="utf-8")
            with self.assertRaises(ErreurConfiguration) as contexte:
                charger_pack(pack)
        self.assertIn("réservé aux schémas blocs", str(contexte.exception))


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------

TEXTE_WORD = """\
metadonnees:
  reference: PRO-700
  titre: Schémas
  type: mode-operatoire
  revision: A
  auteur: L. Exemple
  date: 2026-11-04
historique:
  - revision: A
    date: 2026-11-04
    auteur: L. Exemple
    objet: Création
introduction:
  - type: schema
    schema:
      elements:
        - id: b1
          forme: rectangle
          position: [0, 0]
          taille: [40, 12]
          texte: Introduction
etapes:
  - id: a
    titre: A
    blocs:
      - type: explication
        texte: Texte.
      - type: schema
        schema:
          titre: Grand schéma
          elements:
            - id: b1
              forme: rectangle
              position: [0, 0]
              taille: [150, 12]
              texte: Gauche
            - id: b2
              forme: cercle
              position: [250, 0]
              taille: [30, 12]
              texte: Droite
              fond: '#0E7C86'
          liaisons:
            - de: b1
              vers: b2
  - id: b
    titre: B
    disposition_figures: cote
    blocs:
      - type: schema
        schema:
          elements:
            - id: b1
              forme: losange
              position: [0, 0]
              taille: [120, 20]
              texte: Dans la colonne
    figures:
      - fichier: images/a.png
        titre: Photo
"""


@unittest.skipUnless(WORD, "python-docx / docxtpl / Pillow non installés")
class TestRenduWord(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        dossier = self.racine / "doc"
        (dossier / "images").mkdir(parents=True)
        Image.new("RGB", (400, 300), (128, 128, 128)).save(dossier / "images" / "a.png")
        self.source = dossier / "document.yaml"
        self.source.write_text(TEXTE_WORD, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def generer(self, pack=PACK_EXEMPLE):
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        sortie = self.racine / "a.docx"
        generer_fichier(self.source, charger_pack(pack), sortie)
        return sortie

    def test_images_tailles_et_legendes(self):
        import docx as python_docx
        from mogen.rendu_docx import EMU_PAR_MM
        sortie = self.generer()
        document = python_docx.Document(str(sortie))
        formes = document.inline_shapes
        self.assertEqual(len(formes), 4)  # intro, grand schéma, schéma en colonne, photo
        largeur_texte = 170 * EMU_PAR_MM
        # Introduction : toute la largeur de la page (ajustement 1.4.1), la
        # hauteur du contenu seul, à la taille imprimée.
        self.assertAlmostEqual(formes[0].width / EMU_PAR_MM, 170, delta=0.5)
        hauteur = geometrie.taille_naturelle(
            Schema([ElementSchema("b1", "rectangle", 0, 0, 40, 12, "Introduction")]))[1]
        self.assertAlmostEqual(formes[0].height / EMU_PAR_MM, hauteur, delta=0.5)
        # Grand schéma (≈ 282 mm, déborde de la page) : réduit à la largeur du texte.
        self.assertLessEqual(formes[1].width, largeur_texte + EMU_PAR_MM)
        self.assertGreater(formes[1].width, largeur_texte - 2 * EMU_PAR_MM)
        # Disposition « côté » : le schéma tient dans la colonne des blocs.
        self.assertLess(formes[2].width, largeur_texte * 0.6)
        texte = "\n".join(p.text for p in document.paragraphs)
        self.assertIn("Figure 1 – Grand schéma", texte)  # même suite que les figures
        with zipfile.ZipFile(sortie) as archive:
            medias = sorted(n for n in archive.namelist() if n.startswith("word/media/"))
            with archive.open(medias[0]) as flux, Image.open(flux) as image:
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.getpixel((0, 0))[3], 0)  # fond transparent
                dpi = image.info.get("dpi", (0, 0))[0]
        self.assertAlmostEqual(dpi, geometrie.RESOLUTION_DPI, delta=1)

    def test_texte_refuse_sans_police(self):
        from mogen.erreurs import ErreurSaisie
        pack = self.racine / "pack"
        shutil.copytree(PACK_EXEMPLE, pack)
        structure = pack / "structure.yaml"
        structure.write_text(structure.read_text(encoding="utf-8").replace(
            "    police: polices/DejaVuSans-Bold.ttf\n", ""), encoding="utf-8")
        with self.assertRaises(ErreurSaisie) as contexte:
            self.generer(pack)
        self.assertIn("schéma bloc", str(contexte.exception))

    def test_largeur_de_la_page(self):
        from mogen.pack import charger_pack
        from mogen.rendu_docx import largeur_texte_mm
        self.assertAlmostEqual(largeur_texte_mm(charger_pack(PACK_EXEMPLE)), 170, delta=0.5)


@unittest.skipUnless(QT and WORD, "PySide6 / Pillow non installés")
class TestApercuIdentiqueAuWord(unittest.TestCase):
    """Exigence de l'auteur : l'image de l'éditeur est celle du Word et du PDF."""

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_meme_image(self):
        from mogen import images
        from mogen.gui.schema_bloc import image_schema_qt
        echelle = 8.0
        word = images.image_schema(schema_exemple(), echelle, POLICE, 170.0)
        fond = Image.new("RGBA", word.size, (255, 255, 255, 255))
        fond.alpha_composite(word)
        word = fond.convert("RGB")
        with tempfile.TemporaryDirectory() as temporaire:
            chemin = Path(temporaire) / "qt.png"
            image_schema_qt(schema_exemple(), echelle, POLICE, 170.0).save(str(chemin))
            with Image.open(chemin) as qt:
                qt = qt.convert("RGB")
        self.assertEqual(qt.size, word.size)
        ecart = ImageChops.difference(word, qt)
        moyenne = max(ImageStat.Stat(ecart).mean)
        tres_differents = sum(1 for p in ecart.getdata() if max(p) > 80)
        self.assertLess(moyenne, 4.0)
        self.assertLess(tres_differents / (word.width * word.height), 0.01)


# ---------------------------------------------------------------------------
# Fenêtre de dessin
# ---------------------------------------------------------------------------

@unittest.skipUnless(QT, "PySide6 / Pillow non installés")
class TestFenetre(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def dialogue(self, schema: Schema | None = None, police=POLICE):
        from mogen.gui.schema_bloc import DialogueSchema
        dialogue = DialogueSchema(None, schema or Schema(), ("#0E7C86", "#263238", "#FFFFFF"),
                                  police, 170.0)
        dialogue.resize(900, 700)
        dialogue.show()
        self.application.processEvents()
        self.addCleanup(dialogue.close)
        dialogue.zone.demander_texte = lambda titre, texte: "Pompe"
        return dialogue

    @staticmethod
    def souris(zone, action: str, point_mm):
        """Appuyer / glisser / relâcher au point (mm) du schéma."""
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QMouseEvent
        types = {"appuyer": QEvent.Type.MouseButtonPress, "glisser": QEvent.Type.MouseMove,
                 "relacher": QEvent.Type.MouseButtonRelease,
                 "double": QEvent.Type.MouseButtonDblClick}
        position = zone.vers_ecran(point_mm)
        boutons = (Qt.MouseButton.NoButton if action == "relacher"
                   else Qt.MouseButton.LeftButton)
        evenement = QMouseEvent(types[action], position, position, Qt.MouseButton.LeftButton,
                                boutons, Qt.KeyboardModifier.NoModifier)
        {"appuyer": zone.mousePressEvent, "glisser": zone.mouseMoveEvent,
         "relacher": zone.mouseReleaseEvent, "double": zone.mouseDoubleClickEvent}[action](
            evenement)

    def poser(self, dialogue, forme, point):
        dialogue.choisir_outil(forme)
        self.souris(dialogue.zone, "appuyer", point)
        self.souris(dialogue.zone, "relacher", point)

    def test_poser_au_clic(self):
        dialogue = self.dialogue()
        self.poser(dialogue, "rectangle", (40, 30))
        (element,) = dialogue.zone.schema.elements
        largeur, hauteur = geometrie.TAILLES_PAR_DEFAUT["rectangle"]
        self.assertEqual((element.forme, element.texte), ("rectangle", "Pompe"))
        self.assertEqual((element.x, element.y), (40 - largeur / 2, 30 - hauteur / 2))
        self.assertEqual(dialogue.zone.outil, "selection")  # retour à la sélection
        self.assertEqual(dialogue.zone.selection, ("element", "b1"))

    def test_poser_en_glissant(self):
        dialogue = self.dialogue()
        dialogue.choisir_outil("losange")
        self.souris(dialogue.zone, "appuyer", (10.2, 10))
        self.souris(dialogue.zone, "glisser", (40, 30))
        self.souris(dialogue.zone, "relacher", (50.4, 30))
        element = dialogue.zone.schema.elements[0]
        self.assertEqual((element.x, element.y, element.largeur, element.hauteur),
                         (10, 10, 40, 20))  # arrondi au millimètre

    def test_texte_libre_vide_non_cree(self):
        dialogue = self.dialogue()
        dialogue.zone.demander_texte = lambda titre, texte: None
        self.poser(dialogue, "texte", (20, 20))
        self.assertEqual(dialogue.zone.schema.elements, [])

    def test_relier_deplacer_redimensionner_supprimer(self):
        dialogue = self.dialogue()
        zone = dialogue.zone
        self.poser(dialogue, "rectangle", (20, 20))
        self.poser(dialogue, "rectangle", (80, 20))
        dialogue.choisir_outil("liaison")
        self.souris(zone, "appuyer", (20, 20))
        self.souris(zone, "glisser", (60, 20))
        self.souris(zone, "relacher", (80, 20))
        self.assertEqual([(l.de, l.vers) for l in zone.schema.liaisons], [("b1", "b2")])
        # Une flèche en double est refusée.
        self.assertFalse(zone.relier("b1", "b2"))
        # Déplacer b2 (la flèche suit : elle est calculée à chaque dessin).
        dialogue.choisir_outil("selection")
        self.souris(zone, "appuyer", (80, 20))
        self.souris(zone, "glisser", (80, 50))
        self.souris(zone, "relacher", (80, 50))
        b2 = zone.schema.element("b2")
        self.assertEqual(b2.y, 44)
        fleche = geometrie.geometrie_liaison(zone.schema, zone.schema.liaisons[0])
        self.assertGreater(fleche.triangle[0][1], 30)
        # Redimensionner par le coin bas droit.
        coin = (b2.x + b2.largeur, b2.y + b2.hauteur)
        self.souris(zone, "appuyer", coin)
        self.souris(zone, "glisser", (coin[0] + 10, coin[1] + 6))
        self.souris(zone, "relacher", (coin[0] + 10, coin[1] + 6))
        self.assertEqual((b2.largeur, b2.hauteur), (40, 18))
        # Choisir la flèche au clic, puis la supprimer.
        milieu = ((fleche.debut[0] + fleche.base[0]) / 2, (fleche.debut[1] + fleche.base[1]) / 2)
        self.souris(zone, "appuyer", milieu)
        self.souris(zone, "relacher", milieu)
        self.assertEqual(zone.selection, ("liaison", 0))
        dialogue.bouton_supprimer.click()
        self.assertEqual(zone.schema.liaisons, [])
        # Supprimer un élément retire ses flèches.
        zone.relier("b1", "b2")
        zone.choisir(("element", "b1"))
        zone.supprimer_selection()
        self.assertEqual([e.identifiant for e in zone.schema.elements], ["b2"])
        self.assertEqual(zone.schema.liaisons, [])

    def test_texte_au_double_clic(self):
        dialogue = self.dialogue(copy.deepcopy(schema_exemple()))
        dialogue.zone.demander_texte = lambda titre, texte: texte + "\nmodifié"
        self.souris(dialogue.zone, "double", (75, 30))
        self.assertEqual(dialogue.zone.schema.element("b3").texte,
                         "Ouvrir la vanne V2\nmodifié")

    def test_couleurs(self):
        dialogue = self.dialogue(copy.deepcopy(schema_exemple()))
        zone = dialogue.zone
        zone.choisir(("element", "b1"))
        dialogue.appliquer_couleur("#0E7C86", fond=False)
        dialogue.appliquer_couleur("", fond=True)
        b1 = zone.schema.element("b1")
        self.assertEqual((b1.couleur, b1.fond), ("#0E7C86", ""))
        zone.choisir(("liaison", 0))
        dialogue.appliquer_couleur("#263238", fond=True)  # sans effet sur une flèche
        dialogue.appliquer_couleur("#FFFFFF", fond=False)
        self.assertEqual(zone.schema.liaisons[0].couleur, "#FFFFFF")
        # Les éléments suivants prennent les couleurs choisies.
        zone.choisir(None)
        dialogue.appliquer_couleur("#E53935", fond=False)
        self.poser(dialogue, "cercle", (120, 80))
        self.assertEqual(zone.schema.elements[-1].couleur, "#E53935")

    def test_annuler_retablir_et_resultat(self):
        depart = schema_exemple()
        dialogue = self.dialogue(depart)
        zone = dialogue.zone
        zone.choisir(("element", "b3"))
        zone.supprimer_selection()
        self.assertIsNone(zone.schema.element("b3"))
        zone.annuler()
        self.assertIsNotNone(zone.schema.element("b3"))
        zone.retablir()
        self.assertIsNone(zone.schema.element("b3"))
        self.assertIsNotNone(depart.element("b3"))  # le schéma d'origine n'est pas touché
        dialogue.reject()
        self.assertEqual(dialogue.resultat, depart)  # Annuler : rien ne change
        dialogue.accept()
        self.assertIsNone(dialogue.resultat.element("b3"))

    def test_largeur_de_la_page(self):
        dialogue = self.dialogue()
        zone = dialogue.zone
        # La page tient dans la largeur de la zone : pas de défilement horizontal.
        gauche, droite = zone.vers_ecran((0, 0)).x(), zone.vers_ecran((170, 0)).x()
        self.assertGreaterEqual(gauche, 0)
        self.assertLessEqual(droite, zone.width())
        self.assertAlmostEqual(droite - gauche, zone.width() - 2 * 24, delta=1)
        # Une fenêtre plus large agrandit l'échelle (la page suit la fenêtre).
        dialogue.resize(700, 700)
        self.application.processEvents()
        echelle = zone.echelle
        dialogue.resize(1200, 700)
        self.application.processEvents()
        self.assertGreater(zone.echelle, echelle)

    def test_elements_gardes_dans_la_page(self):
        dialogue = self.dialogue()
        zone = dialogue.zone
        self.poser(dialogue, "rectangle", (168, 20))       # posé contre le bord droit
        element = zone.schema.elements[0]
        self.assertEqual(element.x + element.largeur, 170)
        self.souris(zone, "appuyer", (160, 20))
        self.souris(zone, "glisser", (2, 20))
        self.souris(zone, "relacher", (2, 20))
        self.assertEqual(element.x, 0)                     # arrêté au bord gauche
        coin = (element.x + element.largeur, element.y + element.hauteur)
        self.souris(zone, "appuyer", coin)
        self.souris(zone, "glisser", (400, coin[1]))
        self.souris(zone, "relacher", (400, coin[1]))
        self.assertEqual(element.x + element.largeur, 170)  # redimensionné jusqu'au bord

    def test_centrer(self):
        dialogue = self.dialogue(Schema([ElementSchema("b1", "rectangle", 10, 0, 30, 12),
                                         ElementSchema("b2", "rectangle", 50, 30, 20, 12)]))
        zone = dialogue.zone
        zone.choisir(("element", "b1"))
        dialogue.bouton_centrer.click()
        self.assertEqual(zone.schema.element("b1").x, 70)   # (170 − 30) / 2
        zone.annuler()
        dialogue.bouton_centrer_tout.click()
        # Ensemble 10 → 70 (60 mm de large) centré : décalage de 45 mm.
        self.assertEqual([e.x for e in zone.schema.elements], [55, 95])

    def test_sans_police(self):
        dialogue = self.dialogue(police=None)
        self.poser(dialogue, "rectangle", (20, 20))  # utilisable, mesure approchée
        self.assertEqual(len(dialogue.zone.schema.elements), 1)
        self.assertIsNone(dialogue.zone.famille)


# ---------------------------------------------------------------------------
# Éditeur : carte du bloc et « + Schéma »
# ---------------------------------------------------------------------------

DOCUMENT_EDITEUR = """\
metadonnees:
  reference: PRO-701
  titre: Schémas dans l'éditeur
  type: mode-operatoire
  revision: A
  auteur: L. Exemple
  date: 2026-11-04
historique:
  - revision: A
    date: 2026-11-04
    auteur: L. Exemple
    objet: Création
sections:
  - id: materiel
    blocs:
      - type: explication
        texte: Clé de 13.
etapes:
  - id: a
    titre: A
    blocs:
      - type: explication
        texte: Texte.
"""


@unittest.skipUnless(QT and WORD, "PySide6 / Pillow non installés")
class TestEditeur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        from mogen.pack import CataloguePacks
        from tests.exemples_mogen import ContexteFenetre, creer_archive_depuis_texte
        self.contexte = ContexteFenetre(self)
        self.archive = creer_archive_depuis_texte(self.contexte.dossier / "PRO-701.mogen",
                                                  DOCUMENT_EDITEUR)
        self.fenetre = self.contexte.fenetre(
            catalogue=CataloguePacks(DOSSIER_PACKS_TEST, "exemple"))
        self.onglet = self.fenetre.ouvrir(self.archive)

    def ajouter_schema(self, cle=("etape", 0)):
        from mogen.gui.schema_bloc import DialogueSchema
        self.onglet.selectionner(cle)
        panneau = self.onglet._panneau_element

        def dessiner(dialogue):
            self.assertAlmostEqual(dialogue.zone.largeur_page, 170, delta=0.5)
            self.assertIsNotNone(dialogue.zone.famille)  # police du pack transmise
            dialogue.zone.schema = copy.deepcopy(schema_exemple())
            dialogue.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(DialogueSchema, "exec", dessiner):
            panneau.bouton_schema.click()
        return panneau

    def test_ajout_d_un_schema(self):
        from mogen.gui.panneaux import CarteSchema
        self.ajouter_schema()
        blocs = self.onglet.document.etapes[0].blocs
        self.assertEqual(len(blocs), 2)
        self.assertEqual(blocs[1].type_bloc, TYPE_BLOC_SCHEMA)
        self.assertEqual(len(blocs[1].schema.elements), 5)
        cartes = self.onglet._panneau_element.cartes
        self.assertIsInstance(cartes[1], CarteSchema)
        self.assertIsNotNone(cartes[1].apercu.pixmap())
        self.assertFalse([d for d in self.onglet.diagnostics if "schéma" in str(d)])
        self.onglet.annuler()  # un seul pas d'annulation
        self.assertEqual(len(self.onglet.document.etapes[0].blocs), 1)

    def test_annuler_la_fenetre_n_ajoute_rien(self):
        from mogen.gui.schema_bloc import DialogueSchema
        self.onglet.selectionner(("etape", 0))
        with mock.patch.object(DialogueSchema, "exec",
                               lambda dialogue: QDialog.DialogCode.Rejected):
            self.onglet._panneau_element.bouton_schema.click()
        self.assertEqual(len(self.onglet.document.etapes[0].blocs), 1)

    def test_bouton_selon_l_endroit(self):
        self.onglet.selectionner(("introduction",))
        self.assertIsNotNone(self.onglet._panneau_element.bouton_schema)
        self.onglet.selectionner(("section", 0))
        self.assertIsNone(self.onglet._panneau_element.bouton_schema)

    def test_schema_en_introduction(self):
        self.ajouter_schema(("introduction",))
        self.assertTrue(self.onglet.document.introduction[0].est_schema)

    def test_carte_modifier_legende_dupliquer_et_enregistrer(self):
        from mogen.gui.schema_bloc import DialogueSchema
        from tests.exemples_mogen import texte_archive
        self.ajouter_schema()
        carte = self.onglet._panneau_element.cartes[1]

        def retirer_un_element(dialogue):
            self.assertEqual(len(dialogue.zone.schema.elements), 5)
            dialogue.zone.choisir(("element", "b4"))
            dialogue.zone.supprimer_selection()
            dialogue.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(DialogueSchema, "exec", retirer_un_element):
            carte.modifier_schema()
        schema = self.onglet.document.etapes[0].blocs[1].schema
        self.assertIsNone(schema.element("b4"))
        self.assertEqual(schema.titre, "Logique de mise en pression")  # légende gardée
        carte = self.onglet._panneau_element.cartes[1]
        carte.champ_titre.setText("Nouvelle légende")
        carte.champ_titre.textEdited.emit("Nouvelle légende")
        self.assertEqual(self.onglet.document.etapes[0].blocs[1].schema.titre,
                         "Nouvelle légende")
        carte._dupliquer()
        self.assertEqual(len(self.onglet.document.etapes[0].blocs), 3)
        self.assertTrue(self.onglet.enregistrer())
        texte = texte_archive(self.archive)
        self.assertEqual(texte.count("type: schema"), 2)
        self.assertIn("titre: Nouvelle légende", texte)
        self.assertNotIn("id: b4", texte)


if __name__ == "__main__":
    unittest.main()
