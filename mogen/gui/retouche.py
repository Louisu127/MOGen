"""
retouche.py — Retouche et annotation d'une figure dans l'éditeur (D59, D60).

Rôle du module
--------------
    charger_image        lit une image **sans** appliquer l'orientation EXIF
    image_retouchee      image tournée, recadrée et annotée (aperçu, miniatures)
    dessiner_primitives  dessin Qt des annotations (``annotation.primitives``)
                         et des schémas blocs (``schema.primitives``, D68)
    ZoneRecadrage        image affichée + rectangle de recadrage à la souris
    ZoneFigure           ZoneRecadrage + outils d'annotation (sélection,
                         cercle, rectangle, trait, flèche, texte)
    DialogueRetouche     fenêtre « Retoucher et annoter la figure » : ↺ ↻,
                         outils, proportions, image entière, couleur (palette
                         du pack + couleur libre), épaisseur, taille du texte,
                         suppression, OK / Annuler

Annotations (D60) : la géométrie vient de ``mogen.annotation`` (calculs
communs avec le Word, dessiné par Pillow dans ``mogen.images``) : l'image de
l'éditeur est celle du Word et du PDF. Épaisseurs et tailles sont relatives
à l'image retouchée ; les points sont gardés dans le repère de l'image
d'origine, si bien que les annotations suivent rotation et recadrage.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. La fenêtre ne modifie pas le document : elle rend
une rotation et un recadrage (``DialogueRetouche.resultat``), que la carte
de la figure (``panneaux.CarteFigure``) applique par ``editeur.modifier``
(annulation globale, D28).

Conventions (mêmes règles que ``mogen.images``, qui fait le rendu Word)
-----------------------------------------------------------------------
- Rotation : quarts de tour, sens horaire (0, 90, 180, 270).
- Recadrage : (gauche, haut, droite, bas) en **fractions de l'image
  tournée** ; ``None`` = image entière. Tourner l'image fait suivre le
  recadrage (``edition.tourner_recadrage``) : la même zone reste gardée.
- Orientation EXIF **ignorée** (choix de l'auteur) : pixels tels
  qu'enregistrés, partout. Qt ne l'applique pas par défaut ; c'est rendu
  explicite ici (``QImageReader.setAutoTransform(False)``).
- **Proportions** (libre, 4:3, 3:4, 16:9, 1:1) : une aide au tracé, pas une
  donnée du fichier ; seul le rectangle obtenu est enregistré.
- Un rectangle qui couvre (presque) toute l'image vaut « image entière »
  (``None``) : pas de clé « recadrage » inutile dans le fichier.
"""

from __future__ import annotations

from pathlib import Path

import copy
import math

from PySide6.QtCore import (
    QT_TRANSLATE_NOOP,
    QCoreApplication,
    QPointF,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QIcon,
    QImage,
    QImageReader,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QRawFont,
    QTransform,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from .. import annotation as geometrie
from .. import edition, images
from ..modele import (
    COULEUR_ANNOTATION,
    EPAISSEUR_ANNOTATION,
    FOND_TEXTE_ANNOTATION,
    TAILLE_TEXTE_ANNOTATION,
    Annotation,
)
from .icones import poser

Recadrage = tuple[float, float, float, float]


def icone_couleur(couleur: str) -> QIcon:
    """Petit carré de la couleur (témoin des boutons de couleur) ;
    « » (sans fond) : carré blanc barré de rouge.

    Commun à la retouche et à l'éditeur de schéma (``schema_bloc`` l'importe
    d'ici : ``schema_bloc`` dépend déjà de ce module, l'inverse ferait une
    boucle d'imports).
    """
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor(couleur) if couleur else QColor("white"))
    peintre = QPainter(pixmap)
    peintre.setPen(QPen(QColor("#888888"), 1))
    peintre.drawRect(0, 0, 15, 15)
    if not couleur:
        peintre.setPen(QPen(QColor("#e53935"), 2))
        peintre.drawLine(2, 14, 14, 2)
    peintre.end()
    return QIcon(pixmap)


def menu_palette(parent: QWidget, palette, choisir, couleur_libre) -> QMenu:
    """Menu d'un bouton de couleur : grille de la palette (8 par rangée), puis
    « Autre couleur… ».

    Paramètres :
        parent        : bouton qui porte le menu.
        palette       : couleurs #RRGGBB (palette du pack).
        choisir       : fonction(couleur) appelée au clic sur une case.
        couleur_libre : fonction sans argument (boîte de couleur).
    """
    menu = QMenu(parent)
    grille = QWidget()
    disposition = QGridLayout(grille)
    disposition.setContentsMargins(6, 6, 6, 6)
    disposition.setSpacing(3)
    for rang, couleur in enumerate(palette):
        case = QToolButton()
        case.setFixedSize(QSize(20, 20))
        case.setStyleSheet(f"background: {couleur}; border: 1px solid #888;")
        case.setToolTip(couleur)
        case.clicked.connect(lambda _c=False, c=couleur: (menu.close(), choisir(c)))
        disposition.addWidget(case, rang // 8, rang % 8)
    action = QWidgetAction(menu)
    action.setDefaultWidget(grille)
    menu.addAction(action)
    menu.addSeparator()
    menu.addAction(QCoreApplication.translate("retouche", "Autre couleur…"), couleur_libre)
    return menu

#: Proportions proposées : libellé → largeur / hauteur (``None`` = libre).
#: (libellé marqué pour la traduction, rapport largeur / hauteur ; None = libre).
#: Libellés traduits à l'affichage (D72) ; la liste garde le rapport en
#: donnée de chaque ligne, pour ne jamais dépendre du texte affiché.
PROPORTIONS = (
    (QT_TRANSLATE_NOOP("retouche", "Libre"), None),
    ("4:3", 4 / 3),
    ("3:4", 3 / 4),
    ("16:9", 16 / 9),
    (QT_TRANSLATE_NOOP("retouche", "Carré (1:1)"), 1.0),
)

#: Taille minimale d'un recadrage, en fraction de chaque côté (2 %) : évite
#: un rectangle réduit à un trait par un clic maladroit.
COTE_MINIMAL = 0.02

#: En dessous de cet écart à l'image entière, le recadrage est ignoré.
TOLERANCE_ENTIERE = 0.002

#: Distance (pixels d'écran) à laquelle une poignée du rectangle est saisie.
RAYON_POIGNEE = 8


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------

def charger_image(chemin: Path | str | None) -> QImage:
    """Image d'un fichier, orientation EXIF **non** appliquée ; vide si illisible."""
    if chemin is None or not Path(chemin).is_file():
        return QImage()
    lecteur = QImageReader(str(chemin))
    lecteur.setAutoTransform(False)
    return lecteur.read()


def image_tournee(image: QImage, rotation: int) -> QImage:
    """Image tournée d'un quart de tour (sens horaire), ou telle quelle."""
    if not rotation or image.isNull():
        return image
    return image.transformed(QTransform().rotate(rotation))


def boite_pixels(largeur: int, hauteur: int, recadrage: Recadrage) -> tuple[int, int, int, int]:
    """Rectangle (x, y, largeur, hauteur) en pixels, arrondi comme ``images._boite``."""
    gauche, haut, droite, bas = recadrage
    x0, y0 = round(gauche * largeur), round(haut * hauteur)
    x1 = min(largeur, max(x0 + 1, round(droite * largeur)))
    y1 = min(hauteur, max(y0 + 1, round(bas * hauteur)))
    return x0, y0, x1 - x0, y1 - y0


def image_retouchee(image: QImage, rotation: int, recadrage: Recadrage | None,
                    annotations=(), police: Path | None = None) -> QImage:
    """Image tournée, recadrée puis annotée : ce que montrera le Word (aperçu).

    Paramètres :
        annotations : ``modele.Annotation`` de la figure (D60).
        police      : fichier de police du pack (texte des annotations).
    """
    resultat = image_tournee(image, rotation)
    if resultat.isNull():
        return resultat
    if recadrage is not None:
        resultat = resultat.copy(*boite_pixels(resultat.width(), resultat.height(), recadrage))
    if annotations:
        resultat = resultat.convertToFormat(QImage.Format.Format_ARGB32)
        peintre = QPainter(resultat)
        dessiner_primitives(peintre, geometrie.primitives(
            annotations, rotation, recadrage, resultat.width(), resultat.height(),
            mesureur_police(police)), QPointF(0, 0), famille_police(police))
        peintre.end()
    return resultat


# ---------------------------------------------------------------------------
# Dessin des annotations (Qt)
# ---------------------------------------------------------------------------

#: Fonctions de mesure des textes, par police (D62) : chemin → fonction.
_MESUREURS: dict[str, object] = {}


def mesureur_police(police: Path | str | None):
    """Mesure des textes avec la police du pack, **par Pillow** comme dans le
    Word (``images.mesureur``) : le fond d'un texte (D62) a la même taille
    dans l'éditeur et dans le document. ``None`` sans police (pas de fond)."""
    if police is None or not images.PILLOW_DISPONIBLE:
        return None
    cle = str(police)
    if cle not in _MESUREURS:
        _MESUREURS[cle] = images.mesureur(Path(cle))
    return _MESUREURS[cle]


#: Polices déjà chargées : chemin → (famille, graisse, style) ou None.
_POLICES: dict[str, tuple | None] = {}


def famille_police(police: Path | str | None) -> tuple | None:
    """Charge une fois la police du pack dans Qt.

    Retour :
        (famille, graisse, style) **du fichier** — pas seulement la famille :
        un fichier « DejaVuSans-Bold.ttf » est de la famille « DejaVu Sans » ;
        demander la famille seule donnerait la version normale (installée sur
        le poste ou fabriquée par Qt) et l'aperçu différerait du Word, que
        Pillow dessine avec ce fichier précis. ``None`` si pas de police.
    """
    if police is None:
        return None
    cle = str(police)
    if cle not in _POLICES:
        resultat = None
        if Path(cle).is_file():
            identifiant = QFontDatabase.addApplicationFont(cle)
            familles = QFontDatabase.applicationFontFamilies(identifiant) \
                if identifiant >= 0 else []
            if familles:
                brute = QRawFont(cle, 12)
                resultat = (familles[0], brute.weight(), brute.style())
        _POLICES[cle] = resultat
    return _POLICES[cle]


def police_qt(famille: tuple | None, taille: float) -> QFont:
    """Police Qt à une taille en pixels : celle du pack (famille, graisse et
    style de son fichier), sinon celle de l'interface."""
    if famille:
        nom, graisse, style = famille
        police = QFont(nom)
        police.setWeight(QFont.Weight(graisse))
        police.setStyle(style)
    else:
        police = QFont()
    police.setPixelSize(max(1, round(taille)))
    return police


def dessiner_primitives(peintre: QPainter, primitives, origine: QPointF,
                        famille: tuple | None) -> None:
    """Dessine des primitives (``annotation.Primitive``) avec Qt.

    Mêmes conventions que le dessin Pillow (``images.dessiner_annotations``) :
    traits centrés sur le contour, bouts plats, angles vifs, pointe de flèche
    pleine, texte placé par son coin haut gauche (ligne de base = haut +
    ascendante de la police).

    Paramètres :
        origine : position, à l'écran ou dans l'image, du coin haut gauche de
                  l'image retouchée (les primitives sont relatives à ce coin).
    """
    peintre.save()
    peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
    peintre.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    ox, oy = origine.x(), origine.y()
    for primitive in primitives:
        couleur = QColor(*primitive.couleur)
        points = [QPointF(ox + x, oy + y) for x, y in primitive.points]
        if primitive.nature in ("ellipse", "rectangle", "ligne", "arrondi", "contour"):
            stylo = QPen(couleur, primitive.epaisseur)
            stylo.setCapStyle(Qt.PenCapStyle.FlatCap)
            # « contour » (losange des schémas, D68) : angles arrondis, comme
            # Pillow (``joint="curve"``) ; les autres : angles vifs.
            stylo.setJoinStyle(Qt.PenJoinStyle.RoundJoin if primitive.nature == "contour"
                               else Qt.PenJoinStyle.MiterJoin)
            peintre.setPen(stylo)
            peintre.setBrush(Qt.BrushStyle.NoBrush)
            if primitive.nature == "ligne":
                peintre.drawLine(points[0], points[1])
            elif primitive.nature == "ellipse":
                peintre.drawEllipse(QRectF(points[0], points[1]))
            elif primitive.nature == "arrondi":  # D68
                peintre.drawRoundedRect(QRectF(points[0], points[1]), primitive.rayon,
                                        primitive.rayon)
            elif primitive.nature == "contour":  # D68
                peintre.drawPolygon(QPolygonF(points))
            else:
                peintre.drawRect(QRectF(points[0], points[1]))
        elif primitive.nature in ("ellipse_pleine", "arrondi_plein"):  # D68 : fonds
            peintre.setPen(Qt.PenStyle.NoPen)
            peintre.setBrush(QBrush(couleur))
            if primitive.nature == "ellipse_pleine":
                peintre.drawEllipse(QRectF(points[0], points[1]))
            else:
                peintre.drawRoundedRect(QRectF(points[0], points[1]), primitive.rayon,
                                        primitive.rayon)
        elif primitive.nature == "polygone":
            peintre.setPen(Qt.PenStyle.NoPen)
            peintre.setBrush(QBrush(couleur))
            peintre.drawPolygon(QPolygonF(points))
        elif primitive.nature == "fond":  # D62 : rectangle plein derrière un texte
            peintre.fillRect(QRectF(points[0], points[1]), couleur)
        elif primitive.nature == "texte":
            fonte = police_qt(famille, primitive.taille)
            peintre.setFont(fonte)
            peintre.setPen(couleur)
            ascendante = QFontMetricsF(fonte).ascent()
            peintre.drawText(QPointF(points[0].x(), points[0].y() + ascendante), primitive.texte)
    peintre.restore()


def est_image_entiere(recadrage: Recadrage | None) -> bool:
    """Vrai si le recadrage garde (presque) toute l'image."""
    if recadrage is None:
        return True
    gauche, haut, droite, bas = recadrage
    return (gauche <= TOLERANCE_ENTIERE and haut <= TOLERANCE_ENTIERE
            and droite >= 1 - TOLERANCE_ENTIERE and bas >= 1 - TOLERANCE_ENTIERE)


# ---------------------------------------------------------------------------
# Zone de recadrage
# ---------------------------------------------------------------------------

class ZoneRecadrage(QWidget):
    """Image (déjà tournée) et rectangle de recadrage, réglable à la souris.

    - tracer : cliquer-glisser hors du rectangle en trace un nouveau ;
    - déplacer : cliquer-glisser à l'intérieur ;
    - redimensionner : tirer un coin ou le milieu d'un côté (poignées).
    Le rectangle est gardé en fractions de l'image (``rectangle``) ; avec
    des proportions imposées (``proportion``), il les respecte.
    """

    #: Émis à chaque changement du rectangle.
    rectangleChange = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(QSize(480, 360))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.image = QImage()
        self._pixmap = QPixmap()
        #: Rectangle (gauche, haut, droite, bas) en fractions ; toute l'image au départ.
        self.rectangle: Recadrage = (0.0, 0.0, 1.0, 1.0)
        #: Proportion largeur / hauteur imposée, en pixels de l'image ; None = libre.
        self.proportion: float | None = None
        self._mode: str | None = None       # « nouveau », « deplacer », « poignee »
        self._cotes: set[str] = set()       # côtés tirés : g, h, d, b
        self._depart = QPointF()            # point de départ (fractions)
        self._rectangle_depart = self.rectangle

    # --- données ---------------------------------------------------------------------

    def definir_image(self, image: QImage, rectangle: Recadrage | None) -> None:
        """Image à afficher (déjà tournée) et rectangle de départ."""
        self.image = image
        self._pixmap = QPixmap.fromImage(image) if not image.isNull() else QPixmap()
        self.rectangle = rectangle or (0.0, 0.0, 1.0, 1.0)
        self.update()
        self.rectangleChange.emit()

    def imposer_proportion(self, proportion: float | None) -> None:
        """Impose une proportion : le rectangle actuel est ramené au plus grand
        rectangle de cette proportion qu'il contient, centré."""
        self.proportion = proportion
        if proportion is not None and not self.image.isNull():
            gauche, haut, droite, bas = self.rectangle
            self.rectangle = self._ajuster_centre(
                (gauche + droite) / 2, (haut + bas) / 2, droite - gauche, bas - haut)
            self.update()
            self.rectangleChange.emit()

    def _rapport_fractions(self) -> float | None:
        """Proportion imposée exprimée en fractions : largeur_f / hauteur_f."""
        if self.proportion is None or self.image.isNull():
            return None
        return self.proportion * self.image.height() / self.image.width()

    def _ajuster_centre(self, cx: float, cy: float, largeur: float,
                        hauteur: float) -> Recadrage:
        """Plus grand rectangle de la proportion imposée tenant dans largeur ×
        hauteur, centré en (cx, cy), gardé dans l'image."""
        rapport = self._rapport_fractions()
        if rapport is not None:
            if largeur / hauteur > rapport:
                largeur = hauteur * rapport
            else:
                hauteur = largeur / rapport
        # Ne pas dépasser l'image (en gardant la proportion).
        echelle = min(1.0, 1.0 / largeur, 1.0 / hauteur)
        largeur, hauteur = largeur * echelle, hauteur * echelle
        gauche = min(max(cx - largeur / 2, 0.0), 1.0 - largeur)
        haut = min(max(cy - hauteur / 2, 0.0), 1.0 - hauteur)
        return gauche, haut, gauche + largeur, haut + hauteur

    # --- géométrie écran ↔ fractions ---------------------------------------------

    def _zone_image(self) -> QRectF:
        """Rectangle de l'écran où l'image est dessinée (centrée, proportions gardées)."""
        if self._pixmap.isNull():
            return QRectF()
        marge = 10
        disponible = QSize(self.width() - 2 * marge, self.height() - 2 * marge)
        taille = self._pixmap.size().scaled(disponible, Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - taille.width()) / 2, (self.height() - taille.height()) / 2,
                      taille.width(), taille.height())

    def _vers_fractions(self, point: QPointF) -> QPointF:
        zone = self._zone_image()
        if zone.isEmpty():
            return QPointF()
        x = (point.x() - zone.left()) / zone.width()
        y = (point.y() - zone.top()) / zone.height()
        return QPointF(min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))

    def _rectangle_ecran(self) -> QRectF:
        zone = self._zone_image()
        gauche, haut, droite, bas = self.rectangle
        return QRectF(zone.left() + gauche * zone.width(), zone.top() + haut * zone.height(),
                      (droite - gauche) * zone.width(), (bas - haut) * zone.height())

    def _poignees(self) -> dict[frozenset, QPointF]:
        """Poignées du rectangle à l'écran : côtés tirés → position."""
        r = self._rectangle_ecran()
        cx, cy = r.center().x(), r.center().y()
        return {
            frozenset("gh"): r.topLeft(), frozenset("dh"): r.topRight(),
            frozenset("gb"): r.bottomLeft(), frozenset("db"): r.bottomRight(),
            frozenset("h"): QPointF(cx, r.top()), frozenset("b"): QPointF(cx, r.bottom()),
            frozenset("g"): QPointF(r.left(), cy), frozenset("d"): QPointF(r.right(), cy),
        }

    def _poignee_sous(self, point: QPointF) -> frozenset | None:
        for cotes, position in self._poignees().items():
            if abs(position.x() - point.x()) <= RAYON_POIGNEE \
                    and abs(position.y() - point.y()) <= RAYON_POIGNEE:
                return cotes
        return None

    # --- dessin (nom imposé par Qt) -----------------------------------------------

    def paintEvent(self, _evenement) -> None:  # noqa: N802
        peintre = QPainter(self)
        peintre.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        zone = self._zone_image()
        if zone.isEmpty():
            peintre.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.tr("Image introuvable"))
            return
        peintre.drawPixmap(zone, self._pixmap, QRectF(self._pixmap.rect()))
        rect = self._rectangle_ecran()
        # Partie écartée assombrie (quatre bandes autour du rectangle).
        voile = QColor(0, 0, 0, 120)
        peintre.fillRect(QRectF(zone.left(), zone.top(), zone.width(),
                                rect.top() - zone.top()), voile)
        peintre.fillRect(QRectF(zone.left(), rect.bottom(), zone.width(),
                                zone.bottom() - rect.bottom()), voile)
        peintre.fillRect(QRectF(zone.left(), rect.top(), rect.left() - zone.left(),
                                rect.height()), voile)
        peintre.fillRect(QRectF(rect.right(), rect.top(), zone.right() - rect.right(),
                                rect.height()), voile)
        peintre.setPen(QPen(QColor("#0E7C86"), 2))
        peintre.drawRect(rect)
        peintre.setBrush(QColor("white"))
        peintre.setPen(QPen(QColor("#0E7C86"), 1))
        for position in self._poignees().values():
            peintre.drawRect(QRectF(position.x() - 4, position.y() - 4, 8, 8))

    # --- souris (noms imposés par Qt) ----------------------------------------------

    def mousePressEvent(self, evenement) -> None:  # noqa: N802
        if evenement.button() != Qt.MouseButton.LeftButton or self.image.isNull():
            return
        point = evenement.position()
        poignee = self._poignee_sous(point)
        self._depart = self._vers_fractions(point)
        self._rectangle_depart = self.rectangle
        if poignee is not None:
            self._mode, self._cotes = "poignee", set(poignee)
        elif self._rectangle_ecran().contains(point):
            self._mode = "deplacer"
        else:
            self._mode = "nouveau"

    def mouseMoveEvent(self, evenement) -> None:  # noqa: N802
        point = evenement.position()
        if self._mode is None:
            # Curseur indicatif : poignée, intérieur (déplacer) ou tracé.
            poignee = self._poignee_sous(point)
            if poignee in (frozenset("gh"), frozenset("db")):
                forme = Qt.CursorShape.SizeFDiagCursor
            elif poignee in (frozenset("dh"), frozenset("gb")):
                forme = Qt.CursorShape.SizeBDiagCursor
            elif poignee in (frozenset("g"), frozenset("d")):
                forme = Qt.CursorShape.SizeHorCursor
            elif poignee in (frozenset("h"), frozenset("b")):
                forme = Qt.CursorShape.SizeVerCursor
            elif self._rectangle_ecran().contains(point):
                forme = Qt.CursorShape.SizeAllCursor
            else:
                forme = Qt.CursorShape.CrossCursor
            self.setCursor(forme)
            return
        self.glisser_vers(self._vers_fractions(point))

    def mouseReleaseEvent(self, _evenement) -> None:  # noqa: N802
        self._mode = None

    def glisser_vers(self, point: QPointF) -> None:
        """Met à jour le rectangle pendant un glissé (séparé pour les tests).

        ``point`` : position de la souris en fractions de l'image.
        """
        gauche, haut, droite, bas = self._rectangle_depart
        if self._mode == "deplacer":
            dx, dy = point.x() - self._depart.x(), point.y() - self._depart.y()
            largeur, hauteur = droite - gauche, bas - haut
            gauche = min(max(gauche + dx, 0.0), 1.0 - largeur)
            haut = min(max(haut + dy, 0.0), 1.0 - hauteur)
            self._changer((gauche, haut, gauche + largeur, haut + hauteur))
            return
        if self._mode == "nouveau":
            # Ancre = point de départ ; coin opposé = souris.
            ancre_x, ancre_y = self._depart.x(), self._depart.y()
            x, y = point.x(), point.y()
        else:  # poignée : les côtés non tirés restent fixes
            ancre_x = droite if "g" in self._cotes else gauche
            ancre_y = bas if "h" in self._cotes else haut
            x = point.x() if self._cotes & {"g", "d"} else None
            y = point.y() if self._cotes & {"h", "b"} else None
        self._changer(self._depuis_ancre(ancre_x, ancre_y, x, y))

    def _depuis_ancre(self, ancre_x: float, ancre_y: float,
                      x: float | None, y: float | None) -> Recadrage:
        """Rectangle entre une ancre et la souris, proportion respectée.

        ``x`` ou ``y`` à ``None`` : poignée du milieu d'un côté ; l'autre
        dimension suit la proportion (centrée sur le rectangle de départ) ou
        reste celle du départ (libre).
        """
        g0, h0, d0, b0 = self._rectangle_depart
        rapport = self._rapport_fractions()
        if x is None:  # côté haut ou bas tiré
            hauteur = max(abs(y - ancre_y), COTE_MINIMAL)
            haut = max(ancre_y - hauteur, 0.0) if y < ancre_y else ancre_y
            if rapport is None:
                return g0, haut, d0, min(haut + hauteur, 1.0)
            return self._ajuster_centre((g0 + d0) / 2, haut + hauteur / 2,
                                        hauteur * rapport, hauteur)
        if y is None:  # côté gauche ou droit tiré
            largeur = max(abs(x - ancre_x), COTE_MINIMAL)
            gauche = max(ancre_x - largeur, 0.0) if x < ancre_x else ancre_x
            if rapport is None:
                return gauche, h0, min(gauche + largeur, 1.0), b0
            return self._ajuster_centre(gauche + largeur / 2, (h0 + b0) / 2,
                                        largeur, largeur / rapport)
        largeur = max(abs(x - ancre_x), COTE_MINIMAL)
        hauteur = max(abs(y - ancre_y), COTE_MINIMAL)
        if rapport is not None:
            # La dimension la plus tirée commande l'autre.
            if largeur / hauteur > rapport:
                hauteur = largeur / rapport
            else:
                largeur = hauteur * rapport
        sens_x = 1 if x >= ancre_x else -1
        sens_y = 1 if y >= ancre_y else -1
        # Limite à l'image, côté où s'étend le rectangle (proportion gardée).
        place_x = (1.0 - ancre_x) if sens_x > 0 else ancre_x
        place_y = (1.0 - ancre_y) if sens_y > 0 else ancre_y
        echelle = min(1.0, place_x / largeur if largeur else 1.0,
                      place_y / hauteur if hauteur else 1.0)
        largeur, hauteur = largeur * echelle, hauteur * echelle
        x1, y1 = ancre_x + sens_x * largeur, ancre_y + sens_y * hauteur
        return min(ancre_x, x1), min(ancre_y, y1), max(ancre_x, x1), max(ancre_y, y1)

    def _changer(self, rectangle: Recadrage) -> None:
        gauche, haut, droite, bas = rectangle
        if droite - gauche < COTE_MINIMAL or bas - haut < COTE_MINIMAL:
            return  # rectangle trop petit (clic sans glisser) : ignoré
        self.rectangle = (max(gauche, 0.0), max(haut, 0.0), min(droite, 1.0), min(bas, 1.0))
        self.update()
        self.rectangleChange.emit()


# ---------------------------------------------------------------------------
# Zone avec annotations (D60)
# ---------------------------------------------------------------------------

#: Outils de la fenêtre : nom interne → libellé du bouton.
OUTILS = {
    "recadrer": QT_TRANSLATE_NOOP("retouche", "Recadrer"),
    "selection": QT_TRANSLATE_NOOP("retouche", "Sélection"),
    "cercle": QT_TRANSLATE_NOOP("retouche", "Cercle"),
    "rectangle": QT_TRANSLATE_NOOP("retouche", "Rectangle"),
    "trait": QT_TRANSLATE_NOOP("retouche", "Trait"),
    "fleche": QT_TRANSLATE_NOOP("retouche", "Flèche"),
    "texte": QT_TRANSLATE_NOOP("retouche", "Texte"),
}
# Chaque outil a son icône « outil_<nom> » (icones.FICHIERS, D70), qui
# remplace les symboles (○ ▭ ╱ ➚…) placés avant D70 devant les libellés.

#: Pas des réglages de l'éditeur : épaisseur 1 à 20 → 0,002 à 0,04 de la
#: diagonale ; taille du texte 1 à 20 → 0,005 à 0,1 de la diagonale.
PAS_EPAISSEUR = 0.002
PAS_TAILLE = 0.005

#: Distance (pixels d'écran) en deçà de laquelle un clic touche une annotation.
TOLERANCE_CLIC = 6


class ZoneFigure(ZoneRecadrage):
    """Zone de la fenêtre de retouche : recadrage et annotations.

    Outil « recadrer » : comportement de ``ZoneRecadrage`` (image tournée
    entière, rectangle de recadrage), annotations montrées par-dessus.
    Autres outils : l'image **retouchée** (recadrée) est affichée, telle
    qu'elle sera dans le Word, et l'on y dessine :
    - forme, trait, flèche : cliquer-glisser du début à la fin ;
    - texte : clic à l'emplacement du coin haut gauche, puis saisie ;
    - sélection : clic sur une annotation (ou ses points de contrôle) pour la
      choisir, glisser pour la déplacer (ou déplacer le point), double-clic
      sur un texte pour le modifier, touche Suppr pour l'effacer.
    """

    #: Émis quand les annotations ou la sélection changent.
    annotationsChange = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.outil = "recadrer"
        self.rotation = 0
        self.annotations: list[Annotation] = []
        self.selection: int | None = None
        self.famille: tuple | None = None
        #: Fichier de police du pack (mesure du fond des textes, D62).
        self.police: Path | None = None
        self.couleur = COULEUR_ANNOTATION
        #: Fond des prochains textes (D62) ; « » = sans fond.
        self.fond = FOND_TEXTE_ANNOTATION
        self.epaisseur = EPAISSEUR_ANNOTATION
        self.taille = TAILLE_TEXTE_ANNOTATION
        self._apercu_retouchee = QPixmap()
        self._action: str | None = None      # « dessin », « deplacer », « point »
        self._point_saisi = 0
        self._depart_original: tuple[float, float] = (0.0, 0.0)
        self._points_depart: list[tuple[float, float]] = []
        #: Fonction qui demande un texte (remplaçable dans les tests).
        self.demander_texte = self._demander_texte

    # --- état ------------------------------------------------------------------------

    @property
    def recadrage(self) -> Recadrage | None:
        """Recadrage courant (``None`` = image entière)."""
        return None if est_image_entiere(self.rectangle) else self.rectangle

    def changer_outil(self, outil: str) -> None:
        """Change d'outil ; l'affichage passe de l'image entière à l'image recadrée."""
        self.outil = outil
        self._action = None
        self._mettre_a_jour_apercu()
        self.setCursor(Qt.CursorShape.ArrowCursor if outil in ("recadrer", "selection")
                       else Qt.CursorShape.CrossCursor)
        self.update()

    def _mettre_a_jour_apercu(self) -> None:
        if self.image.isNull():
            self._apercu_retouchee = QPixmap()
            return
        recadrage = self.recadrage
        image = self.image if recadrage is None else self.image.copy(
            *boite_pixels(self.image.width(), self.image.height(), recadrage))
        self._apercu_retouchee = QPixmap.fromImage(image)

    def definir_image(self, image: QImage, rectangle: Recadrage | None) -> None:
        super().definir_image(image, rectangle)
        self._mettre_a_jour_apercu()

    # --- repères ----------------------------------------------------------------------

    def _cadre_retouchee(self) -> QRectF:
        """Où se trouve, à l'écran, l'image retouchée (repère des primitives)."""
        if self.outil == "recadrer":
            return self._rectangle_ecran()  # partie gardée de l'image entière
        if self._apercu_retouchee.isNull():
            return QRectF()
        marge = 10
        disponible = QSize(self.width() - 2 * marge, self.height() - 2 * marge)
        taille = self._apercu_retouchee.size().scaled(disponible,
                                                      Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - taille.width()) / 2,
                      (self.height() - taille.height()) / 2, taille.width(), taille.height())

    def _primitives(self, annotations) -> list:
        cadre = self._cadre_retouchee()
        return geometrie.primitives(annotations, self.rotation, self.recadrage,
                                    cadre.width(), cadre.height(), mesureur_police(self.police))

    def vers_original(self, point: QPointF) -> tuple[float, float]:
        """Point de l'écran → fractions de l'image d'origine (non bornées)."""
        cadre = self._cadre_retouchee()
        if cadre.isEmpty():
            return 0.0, 0.0
        x = (point.x() - cadre.left()) / cadre.width()
        y = (point.y() - cadre.top()) / cadre.height()
        return geometrie.depuis_retouchee((x, y), self.rotation, self.recadrage)

    def vers_ecran(self, point: tuple[float, float]) -> QPointF:
        """Fractions de l'image d'origine → point de l'écran."""
        cadre = self._cadre_retouchee()
        x, y = geometrie.vers_retouchee(point, self.rotation, self.recadrage)
        return QPointF(cadre.left() + x * cadre.width(), cadre.top() + y * cadre.height())

    # --- dessin (nom imposé par Qt) -----------------------------------------------

    def paintEvent(self, evenement) -> None:  # noqa: N802
        if self.outil == "recadrer":
            super().paintEvent(evenement)
        else:
            peintre = QPainter(self)
            peintre.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            cadre = self._cadre_retouchee()
            if cadre.isEmpty():
                peintre.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.tr("Image introuvable"))
                return
            peintre.drawPixmap(cadre, self._apercu_retouchee,
                               QRectF(self._apercu_retouchee.rect()))
            peintre.end()
        peintre = QPainter(self)
        cadre = self._cadre_retouchee()
        if self.outil == "recadrer":
            peintre.setClipRect(self._zone_image())  # pas de dessin hors de l'image
        else:
            peintre.setClipRect(cadre)  # comme dans le Word : hors cadre = invisible
        dessiner_primitives(peintre, self._primitives(self.annotations), cadre.topLeft(),
                            self.famille)
        # Annotation choisie : ses points de contrôle.
        if self.selection is not None and self.selection < len(self.annotations) \
                and self.outil != "recadrer":
            peintre.setClipping(False)
            peintre.setPen(QPen(QColor("#1e73be"), 1))
            peintre.setBrush(QColor("white"))
            for point in self.annotations[self.selection].points:
                ecran = self.vers_ecran(point)
                peintre.drawRect(QRectF(ecran.x() - 4, ecran.y() - 4, 8, 8))
        peintre.end()

    # --- choix d'une annotation sous la souris ---------------------------------------

    def annotation_sous(self, point: QPointF) -> int | None:
        """Indice de l'annotation touchée par un clic (la plus haute), ou ``None``."""
        for indice in range(len(self.annotations) - 1, -1, -1):
            for primitive in self._primitives([self.annotations[indice]]):
                if self._touche(primitive, point):
                    return indice
        return None

    def _touche(self, primitive, point: QPointF) -> bool:
        cadre = self._cadre_retouchee()
        px, py = point.x() - cadre.left(), point.y() - cadre.top()
        tolerance = max(TOLERANCE_CLIC, primitive.epaisseur / 2 + 2)
        if primitive.nature == "ligne":
            return _distance_segment((px, py), *primitive.points) <= tolerance
        if primitive.nature == "polygone":
            return QPolygonF([QPointF(x, y) for x, y in primitive.points]).containsPoint(
                QPointF(px, py), Qt.FillRule.OddEvenFill) or min(
                math.hypot(px - x, py - y) for x, y in primitive.points) <= tolerance
        if primitive.nature == "fond":
            (x0, y0), (x1, y1) = primitive.points
            return x0 <= px <= x1 and y0 <= py <= y1
        if primitive.nature == "rectangle":
            (x0, y0), (x1, y1) = primitive.points
            dedans = x0 - tolerance <= px <= x1 + tolerance and y0 - tolerance <= py <= y1 + tolerance
            loin_bords = (x0 + tolerance < px < x1 - tolerance
                          and y0 + tolerance < py < y1 - tolerance)
            return dedans and not loin_bords
        if primitive.nature == "ellipse":
            (x0, y0), (x1, y1) = primitive.points
            rx, ry = max((x1 - x0) / 2, 1), max((y1 - y0) / 2, 1)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            rayon = math.hypot((px - cx) / rx, (py - cy) / ry)
            return abs(rayon - 1) * min(rx, ry) <= tolerance
        if primitive.nature == "texte":
            fonte = police_qt(self.famille, primitive.taille)
            mesure = QFontMetricsF(fonte)
            x, y = primitive.points[0]
            return QRectF(x, y, mesure.horizontalAdvance(primitive.texte),
                          mesure.height()).adjusted(-4, -4, 4, 4).contains(QPointF(px, py))
        return False

    def _point_de_controle_sous(self, point: QPointF) -> int | None:
        if self.selection is None or self.selection >= len(self.annotations):
            return None
        for rang, controle in enumerate(self.annotations[self.selection].points):
            ecran = self.vers_ecran(controle)
            if abs(ecran.x() - point.x()) <= RAYON_POIGNEE \
                    and abs(ecran.y() - point.y()) <= RAYON_POIGNEE:
                return rang
        return None

    # --- souris et clavier (noms imposés par Qt) -------------------------------------

    def mousePressEvent(self, evenement) -> None:  # noqa: N802
        if self.outil == "recadrer":
            super().mousePressEvent(evenement)
            return
        if evenement.button() != Qt.MouseButton.LeftButton or self.image.isNull():
            return
        self.appuyer(evenement.position())

    def mouseMoveEvent(self, evenement) -> None:  # noqa: N802
        if self.outil == "recadrer":
            super().mouseMoveEvent(evenement)
            return
        if self._action is not None:
            self.glisser(evenement.position())

    def mouseReleaseEvent(self, evenement) -> None:  # noqa: N802
        if self.outil == "recadrer":
            super().mouseReleaseEvent(evenement)
            return
        self.relacher(evenement.position())

    def mouseDoubleClickEvent(self, evenement) -> None:  # noqa: N802
        if self.outil != "selection":
            return
        indice = self.annotation_sous(evenement.position())
        if indice is not None and self.annotations[indice].forme == "texte":
            texte = self.demander_texte(self.annotations[indice].texte)
            if texte:
                self.annotations[indice].texte = texte
                self._signaler()

    def keyPressEvent(self, evenement) -> None:  # noqa: N802
        if evenement.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.supprimer_selection()
            return
        super().keyPressEvent(evenement)

    # --- actions (séparées des événements pour les tests) ---------------------------

    def appuyer(self, point: QPointF) -> None:
        """Début d'une action à la souris (outil courant)."""
        original = self.vers_original(point)
        if self.outil == "selection":
            controle = self._point_de_controle_sous(point)
            if controle is not None:
                self._action, self._point_saisi = "point", controle
                return
            self.selection = self.annotation_sous(point)
            if self.selection is not None:
                self._action = "deplacer"
                self._depart_original = original
                self._points_depart = list(self.annotations[self.selection].points)
            self._signaler()
            return
        if self.outil == "texte":
            texte = self.demander_texte("")
            if texte:
                self.annotations.append(Annotation(
                    "texte", [original], self.couleur, self.epaisseur, texte, self.taille,
                    fond=self.fond))
                self.selection = len(self.annotations) - 1
                self._signaler()
            return
        # Formes, traits, flèches : l'annotation grandit avec le glissé.
        self.annotations.append(Annotation(self.outil, [original, original], self.couleur,
                                           self.epaisseur))
        self.selection = len(self.annotations) - 1
        self._action = "dessin"
        self.update()

    def glisser(self, point: QPointF) -> None:
        """Suite de l'action en cours (souris déplacée bouton enfoncé)."""
        if self.selection is None:
            return
        annotation = self.annotations[self.selection]
        original = self.vers_original(point)
        if self._action == "dessin":
            annotation.points[1] = original
        elif self._action == "point":
            annotation.points[self._point_saisi] = original
        elif self._action == "deplacer":
            dx = original[0] - self._depart_original[0]
            dy = original[1] - self._depart_original[1]
            annotation.points = [(x + dx, y + dy) for x, y in self._points_depart]
        self.update()

    def relacher(self, point: QPointF) -> None:
        """Fin de l'action ; une forme trop petite (simple clic) est abandonnée."""
        action = self._action
        if action is None:
            return
        self.glisser(point)  # dernière position de la souris (avant de finir l'action)
        self._action = None
        if action == "dessin" and self.selection is not None:
            debut, fin = (self.vers_ecran(p) for p in self.annotations[self.selection].points)
            if math.hypot(debut.x() - fin.x(), debut.y() - fin.y()) < 3:
                del self.annotations[self.selection]
                self.selection = None
        self._signaler()

    def supprimer_selection(self) -> None:
        """Efface l'annotation choisie."""
        if self.selection is not None and self.selection < len(self.annotations):
            del self.annotations[self.selection]
            self.selection = None
            self._signaler()

    def appliquer_reglages(self, couleur: str | None = None, epaisseur: float | None = None,
                           taille: float | None = None, fond: str | None = None) -> None:
        """Change couleur, épaisseur, taille ou fond (D62 ; « » = sans fond) pour
        les prochaines annotations et pour l'annotation choisie."""
        if fond is not None:
            self.fond = fond
        if couleur is not None:
            self.couleur = couleur
        if epaisseur is not None:
            self.epaisseur = epaisseur
        if taille is not None:
            self.taille = taille
        if self.selection is not None and self.selection < len(self.annotations):
            annotation = self.annotations[self.selection]
            if couleur is not None:
                annotation.couleur = couleur
            if epaisseur is not None:
                annotation.epaisseur = epaisseur
            if taille is not None:
                annotation.taille = taille
            if fond is not None and annotation.forme == "texte":
                annotation.fond = fond
            self._signaler()

    def _signaler(self) -> None:
        self.update()
        self.annotationsChange.emit()

    def _demander_texte(self, actuel: str) -> str:
        texte, ok = QInputDialog.getText(self, self.tr("Texte de l'annotation"), self.tr("Texte :"),
                                         text=actuel)
        return texte.strip() if ok else ""


def _distance_segment(point, debut, fin) -> float:
    """Distance d'un point à un segment (pixels)."""
    (px, py), (x0, y0), (x1, y1) = point, debut, fin
    dx, dy = x1 - x0, y1 - y0
    longueur2 = dx * dx + dy * dy
    if longueur2 == 0:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / longueur2))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


# ---------------------------------------------------------------------------
# Fenêtre
# ---------------------------------------------------------------------------

class DialogueRetouche(QDialog):
    """Fenêtre « Retoucher et annoter la figure » (D59, D60).

    Après « OK » : ``resultat`` = (rotation, recadrage, annotations) ;
    recadrage ``None`` pour l'image entière ; annotations = nouvelle liste
    (copies : le document n'est modifié que par l'appelant).
    """

    def __init__(self, parent: QWidget | None, chemin: Path, rotation: int,
                 recadrage: Recadrage | None, titre: str = "", annotations=(),
                 palette: tuple[str, ...] = (), police: Path | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Retoucher et annoter la figure — {titre}").format(titre=titre) if titre
                            else self.tr("Retoucher et annoter la figure"))
        self.resize(980, 760)
        self.originale = charger_image(chemin)
        self.rotation = rotation
        self.police = police
        self.palette = tuple(palette) or (COULEUR_ANNOTATION,)
        self.resultat = (rotation, recadrage, copy.deepcopy(list(annotations)))

        disposition = QVBoxLayout(self)
        # --- rangée 1 : rotation, outils, proportions -------------------------------
        outils = QHBoxLayout()
        self.bouton_gauche = QPushButton("90°")
        poser(self.bouton_gauche, "tourner_gauche")
        self.bouton_gauche.setToolTip(self.tr("Tourner d'un quart de tour vers la gauche"))
        self.bouton_gauche.clicked.connect(lambda: self.tourner(-1))
        self.bouton_droite = QPushButton("90°")
        poser(self.bouton_droite, "tourner_droite")
        self.bouton_droite.setToolTip(self.tr("Tourner d'un quart de tour vers la droite"))
        self.bouton_droite.clicked.connect(lambda: self.tourner(1))
        outils.addWidget(self.bouton_gauche)
        outils.addWidget(self.bouton_droite)
        outils.addSpacing(12)
        self.groupe_outils = QButtonGroup(self)
        self.boutons_outils: dict[str, QToolButton] = {}
        for nom, libelle in OUTILS.items():
            bouton = QToolButton()
            bouton.setText(QCoreApplication.translate("retouche", libelle))
            poser(bouton, f"outil_{nom}")
            bouton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            bouton.setCheckable(True)
            bouton.clicked.connect(lambda _c=False, n=nom: self.choisir_outil(n))
            self.groupe_outils.addButton(bouton)
            self.boutons_outils[nom] = bouton
            outils.addWidget(bouton)
        famille = famille_police(police)
        if famille is None:
            self.boutons_outils["texte"].setEnabled(False)
            self.boutons_outils["texte"].setToolTip(
                self.tr("Pas de texte possible : le pack n'indique pas de police "
                        "(rendu.figure.police)."))
        outils.addStretch()
        disposition.addLayout(outils)

        # --- rangée 2 : réglages ------------------------------------------------------
        reglages = QHBoxLayout()
        self.etiquette_proportion = QLabel(self.tr("Proportions :"))
        reglages.addWidget(self.etiquette_proportion)
        self.choix_proportion = QComboBox()
        for libelle, rapport in PROPORTIONS:
            self.choix_proportion.addItem(QCoreApplication.translate("retouche", libelle), rapport)
        self.choix_proportion.currentIndexChanged.connect(
            lambda _i: self.zone.imposer_proportion(self.choix_proportion.currentData()))
        reglages.addWidget(self.choix_proportion)
        self.bouton_entiere = QPushButton(self.tr("Image entière"))
        self.bouton_entiere.setToolTip(self.tr("Retire le recadrage (rotation et annotations "
                                               "gardées)"))
        self.bouton_entiere.clicked.connect(self.image_entiere)
        poser(self.bouton_entiere, "image_entiere")
        reglages.addWidget(self.bouton_entiere)
        reglages.addSpacing(16)
        # Couleur des annotations : un seul bouton à menu (palette du pack,
        # « Autre couleur… »), comme « Trait » / « Fond » de l'éditeur de
        # schéma ; son icône est le témoin de la couleur en cours. Avant :
        # toute la palette étalée dans la rangée (demande de l'auteur : la
        # replier, la rangée était trop chargée).
        self.bouton_couleur = QToolButton()
        self.bouton_couleur.setText(self.tr("Couleur"))
        self.bouton_couleur.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.bouton_couleur.setToolTip(self.tr("Couleur de l'annotation choisie et des "
                                               "annotations à venir : palette du pack ou couleur "
                                               "libre"))
        self.bouton_couleur.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.bouton_couleur.setMenu(menu_palette(
            self.bouton_couleur, self.palette, self.choisir_couleur, self._couleur_libre))
        reglages.addWidget(self.bouton_couleur)
        reglages.addSpacing(12)
        reglages.addWidget(QLabel(self.tr("Épaisseur :")))
        self.choix_epaisseur = QSpinBox()
        self.choix_epaisseur.setRange(1, 20)
        self.choix_epaisseur.setValue(round(EPAISSEUR_ANNOTATION / PAS_EPAISSEUR))
        self.choix_epaisseur.setToolTip(self.tr("Épaisseur des traits, relative à la taille de "
                                                "l'image"))
        self.choix_epaisseur.valueChanged.connect(
            lambda v: self.zone.appliquer_reglages(epaisseur=v * PAS_EPAISSEUR))
        reglages.addWidget(self.choix_epaisseur)
        reglages.addWidget(QLabel(self.tr("Texte :")))
        self.choix_taille = QSpinBox()
        self.choix_taille.setRange(1, 20)
        self.choix_taille.setValue(round(TAILLE_TEXTE_ANNOTATION / PAS_TAILLE))
        self.choix_taille.setToolTip(self.tr("Taille du texte, relative à la taille de l'image"))
        self.choix_taille.valueChanged.connect(
            lambda v: self.zone.appliquer_reglages(taille=v * PAS_TAILLE))
        reglages.addWidget(self.choix_taille)
        # Fond des textes (D62) : case à cocher et couleur (blanc par défaut).
        self.case_fond = QCheckBox(self.tr("Fond"))
        self.case_fond.setChecked(True)
        self.case_fond.setToolTip(self.tr("Rectangle plein derrière le texte, pour qu'il reste "
                                          "lisible sur la photo"))
        self.case_fond.toggled.connect(lambda _c: self._fond_change())
        reglages.addWidget(self.case_fond)
        self.bouton_fond = QToolButton()
        self.bouton_fond.setFixedSize(QSize(22, 22))
        self.bouton_fond.setToolTip(self.tr("Couleur du fond (un clic : palette du pack, puis "
                                            "couleur libre)"))
        self.bouton_fond.clicked.connect(self._choisir_fond)
        self.couleur_fond = FOND_TEXTE_ANNOTATION
        self._peindre_bouton_fond()
        reglages.addWidget(self.bouton_fond)
        self.bouton_supprimer = QPushButton(self.tr("Supprimer l'annotation"))
        self.bouton_supprimer.clicked.connect(lambda: self.zone.supprimer_selection())
        reglages.addWidget(self.bouton_supprimer)
        reglages.addStretch()
        disposition.addLayout(reglages)

        self.zone = ZoneFigure()
        self.zone.famille = famille
        self.zone.police = police
        self.zone.rotation = rotation
        self.zone.annotations = copy.deepcopy(list(annotations))
        disposition.addWidget(self.zone, stretch=1)
        self.etat = QLabel()
        self.etat.setStyleSheet("color: #6b7280;")
        disposition.addWidget(self.etat)
        self.aide = QLabel()
        self.aide.setWordWrap(True)
        self.aide.setStyleSheet("color: #6b7280;")
        disposition.addWidget(self.aide)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        disposition.addWidget(boutons)

        self.zone.rectangleChange.connect(self._afficher_etat)
        self.zone.annotationsChange.connect(self._selection_changee)
        self.zone.definir_image(image_tournee(self.originale, rotation), recadrage)
        self.choisir_couleur(self.palette[0])
        self.choisir_outil("recadrer")

    # --- outils et réglages -------------------------------------------------------------

    AIDES = {
        "recadrer": QT_TRANSLATE_NOOP(
                        "DialogueRetouche", "Tracez un rectangle pour recadrer ; déplacez-le ou "
                                            "tirez ses poignées."),
        "selection": QT_TRANSLATE_NOOP(
                         "DialogueRetouche", "Cliquez sur une annotation pour la choisir ; "
                                             "glissez-la ou tirez ses points ; double-clic sur "
                                             "un texte pour le modifier ; Suppr pour l'effacer."),
        "texte": QT_TRANSLATE_NOOP("DialogueRetouche", "Cliquez à l'endroit du texte (coin haut "
                                                       "gauche), puis saisissez-le."),
    }
    #: Aide des outils de forme (cercle, rectangle, trait, flèche).
    AIDE_FORME = QT_TRANSLATE_NOOP("DialogueRetouche",
                                   "Cliquez-glissez sur l'image, du début à la fin de la forme.")

    def choisir_outil(self, outil: str) -> None:
        """Active un outil (recadrer, sélection, cercle…)."""
        self.boutons_outils[outil].setChecked(True)
        self.zone.changer_outil(outil)
        recadrer = outil == "recadrer"
        for widget in (self.etiquette_proportion, self.choix_proportion, self.bouton_entiere):
            widget.setEnabled(recadrer)
        aide = self.AIDES.get(outil, self.AIDE_FORME)
        self.aide.setText(QCoreApplication.translate("DialogueRetouche", aide)
                          + self.tr(" L'image d'origine n'est pas modifiée : la retouche est "
                                    "appliquée au Word, tel que vous la voyez ici."))
        self._selection_changee()

    def choisir_couleur(self, couleur: str) -> None:
        """Couleur des prochaines annotations (et de l'annotation choisie)."""
        self._montrer_couleur(couleur)
        self.zone.appliquer_reglages(couleur=couleur.upper())

    def _montrer_couleur(self, couleur: str) -> None:
        """Témoin de la couleur en cours : icône et infobulle du bouton « Couleur »."""
        self.bouton_couleur.setIcon(icone_couleur(couleur))
        self.bouton_couleur.setToolTip(self.tr("Couleur : {couleur} — palette du pack ou couleur "
                                               "libre").format(couleur=couleur.upper()))

    def _peindre_bouton_fond(self) -> None:
        self.bouton_fond.setStyleSheet(
            f"background: {self.couleur_fond}; border: 1px solid #888;")

    def _fond_change(self) -> None:
        """Case « Fond » ou couleur changée : appliqué au texte choisi et aux suivants."""
        self.bouton_fond.setEnabled(self.case_fond.isChecked())
        self.zone.appliquer_reglages(fond=self.couleur_fond if self.case_fond.isChecked()
                                     else "")

    def _choisir_fond(self) -> None:
        """Couleur du fond : boîte de couleur, palette du pack en couleurs proposées."""
        boite = QColorDialog(QColor(self.couleur_fond), self)
        boite.setWindowTitle(self.tr("Couleur du fond du texte"))
        for rang, couleur in enumerate(self.palette[:16]):
            QColorDialog.setCustomColor(rang, QColor(couleur))
        if boite.exec() == QDialog.DialogCode.Accepted:
            self.choisir_fond(boite.currentColor().name().upper())

    def choisir_fond(self, couleur: str) -> None:
        """Fond des textes (« » = sans fond) ; met à jour case et bouton."""
        if couleur:
            self.couleur_fond = couleur.upper()
            self._peindre_bouton_fond()
        self.case_fond.blockSignals(True)
        self.case_fond.setChecked(bool(couleur))
        self.case_fond.blockSignals(False)
        self._fond_change()

    def _couleur_libre(self) -> None:
        couleur = QColorDialog.getColor(QColor(self.zone.couleur), self, self.tr("Couleur libre"))
        if couleur.isValid():
            self.choisir_couleur(couleur.name().upper())

    def _selection_changee(self) -> None:
        """Réglages affichés = ceux de l'annotation choisie ; bouton Supprimer."""
        zone = self.zone
        choisie = zone.annotations[zone.selection] if zone.selection is not None \
            and zone.selection < len(zone.annotations) else None
        self.bouton_supprimer.setEnabled(choisie is not None and zone.outil != "recadrer")
        if choisie is not None:
            for widget, valeur in ((self.choix_epaisseur, choisie.epaisseur / PAS_EPAISSEUR),
                                   (self.choix_taille, choisie.taille / PAS_TAILLE)):
                widget.blockSignals(True)
                widget.setValue(max(1, min(20, round(valeur))))
                widget.blockSignals(False)
            self._montrer_couleur(choisie.couleur)
            if choisie.forme == "texte":  # D62 : fond du texte choisi
                self.case_fond.blockSignals(True)
                self.case_fond.setChecked(bool(choisie.fond))
                self.case_fond.blockSignals(False)
                if choisie.fond:
                    self.couleur_fond = choisie.fond.upper()
                    self._peindre_bouton_fond()
                self.bouton_fond.setEnabled(bool(choisie.fond))
        self._afficher_etat()

    # --- rotation et recadrage -----------------------------------------------------------

    def tourner(self, sens: int) -> None:
        """Quart de tour (+1 horaire, -1 antihoraire) ; recadrage et annotations suivent."""
        rectangle = self.zone.recadrage
        self.rotation = (self.rotation + 90 * sens) % 360
        self.zone.rotation = self.rotation
        rectangle = edition.tourner_recadrage(rectangle, sens)
        self.zone.definir_image(image_tournee(self.originale, self.rotation), rectangle)
        # Une proportion imposée vaut pour l'image affichée : réappliquée.
        self.zone.imposer_proportion(self.choix_proportion.currentData())

    def image_entiere(self) -> None:
        """Retire le recadrage (et revient aux proportions libres)."""
        self.choix_proportion.setCurrentIndex(0)   # « Libre »
        self.zone.definir_image(self.zone.image, None)

    def _afficher_etat(self) -> None:
        image = self.zone.image
        if image.isNull():
            self.etat.setText(self.tr("Image introuvable."))
            return
        _x, _y, largeur, hauteur = boite_pixels(image.width(), image.height(),
                                                self.zone.rectangle)
        recadre = "" if est_image_entiere(self.zone.rectangle) else self.tr(" — recadrée")
        nombre = len(self.zone.annotations)
        annotations = self.tr(" — {nombre} annotation(s)").format(nombre=nombre) if nombre else ""
        self.etat.setText(self.tr("Rotation {rotation}° — partie gardée : {largeur} × {hauteur} "
                                  "pixels{recadre}{annotations}").format(
                              rotation=self.rotation, largeur=largeur, hauteur=hauteur, recadre=recadre, annotations=annotations))

    def accept(self) -> None:  # noqa: D401 (nom imposé par Qt)
        rectangle = self.zone.rectangle
        recadrage = None if est_image_entiere(rectangle) else tuple(
            round(v, 4) for v in rectangle)
        self.resultat = (self.rotation, recadrage, copy.deepcopy(self.zone.annotations))
        super().accept()
