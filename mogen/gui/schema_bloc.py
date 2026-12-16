"""
schema_bloc.py — Éditeur graphique des schémas blocs (D68).

Rôle du module
--------------
    image_schema_qt   image d'un schéma dessinée par Qt (miniature de la
                      carte du bloc ; même dessin que le Word)
    ZoneSchema        zone de dessin : poser, déplacer, redimensionner des
                      éléments, les relier par des flèches, modifier leur
                      texte, sélectionner, supprimer ; annuler / rétablir
                      propres à la fenêtre
    DialogueSchema    fenêtre « Schéma bloc » : outils, couleurs (palette du
                      pack + couleur libre), zoom, OK / Annuler

Le dessin vient de ``mogen.schema.primitives`` (géométrie commune avec le
Word, dessiné par Pillow dans ``mogen.images``) et passe par
``retouche.dessiner_primitives`` : **l'image de l'éditeur est celle du Word
et du PDF** (même exigence que les annotations, D60). Le texte est mesuré
par Pillow avec la police du pack (``retouche.mesureur_police``), des deux
côtés : les coupures de lignes sont les mêmes.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. La fenêtre travaille sur une **copie** du schéma
et ne modifie pas le document : la carte du bloc (``panneaux.CarteSchema``)
applique ``DialogueSchema.resultat`` par ``editeur.modifier`` (un seul pas
de l'annulation globale, D28). Annuler la fenêtre ne change rien.

Conventions
-----------
- Coordonnées du schéma en **millimètres** (taille imprimée) ; x = 0 est le
  bord gauche de la zone de texte de la page.
- **La zone a la largeur de la page** (ajustement 1.4.1, demande de l'auteur) :
  la bande blanche va de 0 à la largeur de la zone de texte du modèle Word
  (``largeur_page``), avec l'axe central en pointillé ; l'échelle (pixels
  par mm) est calculée pour que la page tienne dans la largeur de la
  fenêtre : on ne fait défiler que de haut en bas. La place d'un élément
  dans la zone est sa place sur la page du Word (``schema.cadre_page``).
- Le point (0, 0) de l'écran est le point ``origine`` (mm) du schéma : en
  x, une petite marge grise à gauche de la page ; en y, fixé à l'ouverture.
- Positions et tailles **arrondies au millimètre** (``MAGNETISME_MM``) à la
  pose, au déplacement et au redimensionnement : alignements faciles, fichier
  lisible. (Une vraie grille magnétique réglable viendra en partie 2.)
- À la souris, les éléments restent **dans la page** (x de 0 à la largeur
  de la page) et sous le haut de la zone (y ≥ 0).
- Les boîtes de saisie du texte passent par ``demander_texte`` (remplacée
  dans les tests : une boîte modale bloquerait la série).
"""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from .. import schema as geometrie
from ..modele import COULEUR_SCHEMA, FOND_SCHEMA, ElementSchema, LiaisonSchema, Schema
from .icones import poser
from .retouche import dessiner_primitives, famille_police, icone_couleur, mesureur_police

#: Outils de la fenêtre : nom → libellé du bouton.
OUTILS_SCHEMA = {
    "selection": QT_TRANSLATE_NOOP("schema_bloc", "Sélection"),
    "rectangle": QT_TRANSLATE_NOOP("schema_bloc", "Rectangle"),
    "arrondi": QT_TRANSLATE_NOOP("schema_bloc", "Arrondi"),
    "losange": QT_TRANSLATE_NOOP("schema_bloc", "Losange"),
    "cercle": QT_TRANSLATE_NOOP("schema_bloc", "Cercle"),
    "texte": QT_TRANSLATE_NOOP("schema_bloc", "Texte"),
    "liaison": QT_TRANSLATE_NOOP("schema_bloc", "Flèche"),
}
# Chaque outil a son icône « outil_<nom> » (icones.FICHIERS, D70), qui
# remplace les symboles (▭ ◇ ○…) placés avant D70 devant les libellés.
#: Infobulles des outils. Libellés et infobulles traduits à l'affichage (D72).
AIDES_OUTILS = {
    "selection": QT_TRANSLATE_NOOP(
        "schema_bloc",
        "Choisir, déplacer ou redimensionner un élément ; double-clic : modifier le texte"),
    "rectangle": QT_TRANSLATE_NOOP(
        "schema_bloc", "Bloc (opération) : cliquer pour le poser, ou glisser pour le dessiner"),
    "arrondi": QT_TRANSLATE_NOOP("schema_bloc", "Début / fin : rectangle à bouts arrondis"),
    "losange": QT_TRANSLATE_NOOP("schema_bloc", "Décision"),
    "cercle": QT_TRANSLATE_NOOP("schema_bloc", "Cercle ou ellipse"),
    "texte": QT_TRANSLATE_NOOP("schema_bloc",
                               "Texte libre, sans contour (libellé posé sur une flèche…)"),
    "liaison": QT_TRANSLATE_NOOP(
        "schema_bloc", "Flèche : glisser d'un élément vers un autre (elle suit les éléments)"),
}

#: Échelle de départ (pixels par mm), avant le premier ajustement à la
#: largeur de la fenêtre.
ECHELLE_BASE = 4.0
#: Échelle minimale (fenêtre très étroite).
ECHELLE_MIN = 1.5
#: Largeur de page prise si le modèle Word n'a pas pu être lu (A4, marges
#: de 2 cm).
LARGEUR_PAGE_DEFAUT = 170.0
#: Marge grise à gauche et à droite de la page dans la zone (pixels).
MARGE_ECRAN = 24
#: Arrondi des positions et tailles (mm).
MAGNETISME_MM = 1.0
#: Pas des points de la grille affichée (mm) ; affichage seulement.
PAS_GRILLE_MM = 5.0
#: Hauteur laissée libre sous le schéma dans la zone (mm), pour continuer.
MARGE_ZONE_MM = 40.0
#: Couleurs de la zone : hors page, axe central (jamais dans le Word).
COULEUR_HORS_PAGE = QColor("#e4e7eb")
COULEUR_AXE = QColor("#f2a65a")
#: Rayon d'une poignée de redimensionnement (pixels) et tolérance d'un clic
#: sur une flèche (pixels).
RAYON_POIGNEE = 6
TOLERANCE_CLIC = 6
#: Déplacement (pixels) en dessous duquel un glissé de pose vaut un clic.
SEUIL_GLISSE = 6
#: Nombre maximal de pas d'annulation dans la fenêtre.
PAS_ANNULATION_MAX = 200
#: Couleur des repères de l'éditeur (sélection, aperçus) : jamais dans le Word.
COULEUR_REPERE = QColor("#1e88e5")


def _arrondir(valeur: float) -> float:
    """Arrondi au pas du magnétisme (``MAGNETISME_MM``)."""
    return round(valeur / MAGNETISME_MM) * MAGNETISME_MM


def image_schema_qt(schema: Schema, echelle: float, police: Path | str | None,
                    largeur_page: float | None = None) -> QImage:
    """Image (fond blanc) d'un schéma dessinée par Qt à ``echelle`` pixels par
    mm, cadrée comme celle du Word (``schema.cadre_page`` : toute la largeur
    de la page si ``largeur_page`` est donnée)."""
    mesurer = mesureur_police(police)
    x0, y0, x1, y1 = geometrie.cadre_page(schema, largeur_page, mesurer)
    largeur = max(1, round((x1 - x0) * echelle))
    hauteur = max(1, round((y1 - y0) * echelle))
    image = QImage(largeur, hauteur, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    peintre = QPainter(image)
    dessiner_primitives(peintre, geometrie.primitives(schema, echelle, mesurer, (x0, y0)),
                        QPointF(0, 0), famille_police(police))
    peintre.end()
    return image


# ``icone_couleur`` : commune avec la retouche, définie dans ``retouche`` (importée plus haut).


# ---------------------------------------------------------------------------
# Zone de dessin
# ---------------------------------------------------------------------------

class ZoneSchema(QWidget):
    """Zone où l'on construit le schéma à la souris.

    Sélection : ``("element", identifiant)``, ``("liaison", rang)`` ou
    ``None``. Chaque modification passe par ``memoriser`` (annuler /
    rétablir de la fenêtre) puis émet ``schemaModifie``.
    """

    #: Émis après chaque modification du schéma.
    schemaModifie = Signal()
    #: Émis quand la sélection change.
    selectionChangee = Signal()
    #: Émis quand l'outil revient à « Sélection » après une pose.
    outilChange = Signal(str)

    def __init__(self, schema: Schema, police: Path | str | None = None,
                 largeur_page: float | None = None) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.schema = copy.deepcopy(schema)
        self.police = police
        self.famille = famille_police(police)
        self.mesurer = mesureur_police(police)
        self.largeur_page = largeur_page or LARGEUR_PAGE_DEFAUT
        self.echelle = ECHELLE_BASE
        _, y0, _, _ = geometrie.cadre(self.schema, self.mesurer)
        # En y, origine fixée à l'ouverture : la vue ne saute pas quand on
        # déplace. En x, recalculée avec l'échelle (``_ajuster_echelle``).
        self._origine_y = min(0.0, y0) - 5.0
        self.origine = (-MARGE_ECRAN / self.echelle, self._origine_y)
        self.outil = "selection"
        self.selection: tuple[str, object] | None = None
        self.couleur_trait = COULEUR_SCHEMA
        self.couleur_fond = FOND_SCHEMA
        self._annuler: list[Schema] = []
        self._retablir: list[Schema] = []
        # Geste en cours : ("pose", début mm) / ("liaison", id départ) /
        # ("deplacement", id, décalage, mémorisé ?) / ("taille", id, coin,
        # cadre d'origine, mémorisé ?).
        self._geste: tuple | None = None
        self._souris = (0.0, 0.0)
        self.ajuster_taille()

    # --- repères ----------------------------------------------------------------

    def vers_mm(self, point: QPointF) -> tuple[float, float]:
        """Point de l'écran (pixels de la zone) → point du schéma (mm)."""
        return (point.x() / self.echelle + self.origine[0],
                point.y() / self.echelle + self.origine[1])

    def vers_ecran(self, point: tuple[float, float]) -> QPointF:
        """Point du schéma (mm) → point de l'écran."""
        return QPointF((point[0] - self.origine[0]) * self.echelle,
                       (point[1] - self.origine[1]) * self.echelle)

    def _ajuster_echelle(self) -> None:
        """Échelle telle que la page tienne dans la largeur de la zone (marges
        grises comprises) ; origine x = marge grise à gauche de la page."""
        utile = max(self.width() - 2 * MARGE_ECRAN, 1)
        self.echelle = max(ECHELLE_MIN, utile / self.largeur_page)
        self.origine = (-MARGE_ECRAN / self.echelle, self._origine_y)

    def resizeEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        super().resizeEvent(evenement)
        self._ajuster_echelle()
        self.ajuster_taille()

    def ajuster_taille(self) -> None:
        """Hauteur minimale de la zone : tout le schéma et une marge dessous.
        La largeur suit celle de la fenêtre (pas de défilement horizontal)."""
        _, _, _, y1 = geometrie.cadre(self.schema, self.mesurer)
        hauteur_mm = max(y1, 80.0) + MARGE_ZONE_MM - self._origine_y
        self.setMinimumSize(QSize(320, int(hauteur_mm * self.echelle)))

    def borner_x(self, x: float, largeur: float) -> float:
        """x d'un élément gardé dans la page (de 0 à largeur de page − largeur)."""
        return min(max(0.0, x), max(0.0, self.largeur_page - largeur))

    # --- annuler / rétablir ---------------------------------------------------------

    def memoriser(self) -> None:
        """Garde l'état actuel avant une modification (annuler)."""
        self._annuler.append(copy.deepcopy(self.schema))
        del self._annuler[:-PAS_ANNULATION_MAX]
        self._retablir.clear()

    def _apres_modification(self) -> None:
        self.ajuster_taille()
        self.update()
        self.schemaModifie.emit()

    def annuler(self) -> None:
        """Revient à l'état précédent (Ctrl+Z dans la fenêtre)."""
        if self._annuler:
            self._retablir.append(self.schema)
            self.schema = self._annuler.pop()
            self._verifier_selection()
            self._apres_modification()

    def retablir(self) -> None:
        """Refait ce qui a été annulé (Ctrl+Y)."""
        if self._retablir:
            self._annuler.append(self.schema)
            self.schema = self._retablir.pop()
            self._verifier_selection()
            self._apres_modification()

    def _verifier_selection(self) -> None:
        """Retire une sélection qui ne désigne plus rien (après annuler)."""
        if self.selection is None:
            return
        nature, valeur = self.selection
        if (nature == "element" and self.schema.element(valeur) is None) or (
                nature == "liaison" and not 0 <= valeur < len(self.schema.liaisons)):
            self.choisir(None)

    # --- sélection et recherche -------------------------------------------------

    def choisir(self, selection: tuple[str, object] | None) -> None:
        """Change la sélection."""
        if selection != self.selection:
            self.selection = selection
            self.update()
            self.selectionChangee.emit()

    def element_choisi(self) -> ElementSchema | None:
        """L'élément sélectionné, ou ``None``."""
        if self.selection and self.selection[0] == "element":
            return self.schema.element(self.selection[1])
        return None

    def element_sous(self, point: tuple[float, float]) -> ElementSchema | None:
        """Élément sous un point (mm) : celui dessiné par-dessus (textes libres
        d'abord, puis les formes de la dernière à la première)."""
        textes = [e for e in self.schema.elements if e.forme == "texte"]
        formes = [e for e in self.schema.elements if e.forme != "texte"]
        for element in [*reversed(textes), *reversed(formes)]:
            if (element.x <= point[0] <= element.x + element.largeur
                    and element.y <= point[1] <= element.y + element.hauteur):
                return element
        return None

    def liaison_sous(self, point: tuple[float, float]) -> int | None:
        """Rang de la flèche la plus proche d'un point (à ``TOLERANCE_CLIC``
        pixels près), ou ``None``."""
        tolerance = TOLERANCE_CLIC / self.echelle
        meilleure, rang_meilleur = tolerance, None
        for rang, liaison in enumerate(self.schema.liaisons):
            forme = geometrie.geometrie_liaison(self.schema, liaison)
            if forme is None:
                continue
            distance = geometrie.distance_segment(point, forme.debut, forme.triangle[0])
            if distance <= meilleure:
                meilleure, rang_meilleur = distance, rang
        return rang_meilleur

    @staticmethod
    def coins(element: ElementSchema) -> list[tuple[float, float]]:
        """Coins du cadre (mm) : haut gauche, haut droite, bas droite, bas gauche."""
        x, y, l, h = element.x, element.y, element.largeur, element.hauteur
        return [(x, y), (x + l, y), (x + l, y + h), (x, y + h)]

    def coin_sous(self, element: ElementSchema, point: tuple[float, float]) -> int | None:
        """Rang de la poignée de coin sous un point, ou ``None``."""
        tolerance = (RAYON_POIGNEE + 2) / self.echelle
        for rang, (x, y) in enumerate(self.coins(element)):
            if abs(point[0] - x) <= tolerance and abs(point[1] - y) <= tolerance:
                return rang
        return None

    # --- opérations ---------------------------------------------------------------

    def demander_texte(self, titre: str, texte: str) -> str | None:
        """Boîte de saisie du texte d'un élément ; ``None`` si annulée.
        (Remplacée dans les tests.)"""
        valeur, ok = QInputDialog.getMultiLineText(
            self, titre, self.tr("Texte (Entrée : nouvelle ligne ; les lignes trop longues sont "
                                 "coupées automatiquement) :"), texte)
        return valeur if ok else None

    def poser(self, forme: str, cadre: tuple[float, float, float, float] | None,
              centre: tuple[float, float]) -> ElementSchema | None:
        """Pose un nouvel élément : dans ``cadre`` (x, y, largeur, hauteur) s'il a
        été dessiné, sinon à la taille par défaut centré sur ``centre``.

        Le texte est demandé tout de suite ; un texte libre sans texte n'est
        pas créé. Retour : l'élément créé, ou ``None``.
        """
        if cadre is None:
            largeur, hauteur = geometrie.TAILLES_PAR_DEFAUT[forme]
            cadre = (centre[0] - largeur / 2, centre[1] - hauteur / 2, largeur, hauteur)
        x, y, largeur, hauteur = cadre
        largeur = min(largeur, self.largeur_page)  # jamais plus large que la page
        texte = self.demander_texte(self.tr("Texte de l'élément"), "")
        if forme == "texte" and not (texte or "").strip():
            return None
        largeur = max(geometrie.TAILLE_MINIMALE_MM, _arrondir(largeur))
        element = ElementSchema(
            identifiant=self.schema.nouvel_identifiant(), forme=forme,
            x=self.borner_x(_arrondir(x), largeur), y=max(0.0, _arrondir(y)),
            largeur=largeur,
            hauteur=max(geometrie.TAILLE_MINIMALE_MM, _arrondir(hauteur)),
            texte=(texte or "").rstrip(), couleur=self.couleur_trait, fond=self.couleur_fond)
        self.memoriser()
        self.schema.elements.append(element)
        self.choisir(("element", element.identifiant))
        self._apres_modification()
        return element

    def relier(self, de: str, vers: str) -> bool:
        """Ajoute une flèche ``de`` → ``vers`` ; refusée vers soi-même ou en double."""
        if de == vers or any(l.de == de and l.vers == vers for l in self.schema.liaisons):
            return False
        self.memoriser()
        self.schema.liaisons.append(LiaisonSchema(de, vers, self.couleur_trait))
        self.choisir(("liaison", len(self.schema.liaisons) - 1))
        self._apres_modification()
        return True

    def modifier_texte(self, element: ElementSchema) -> None:
        """Boîte de saisie du texte d'un élément existant."""
        texte = self.demander_texte(self.tr("Texte de l'élément"), element.texte)
        if texte is None or texte.rstrip() == element.texte:
            return
        if element.forme == "texte" and not texte.strip():
            return  # un texte libre vide serait invisible : on garde l'ancien
        self.memoriser()
        element.texte = texte.rstrip()
        self._apres_modification()

    def supprimer_selection(self) -> None:
        """Supprime l'élément choisi (avec ses flèches) ou la flèche choisie."""
        if self.selection is None:
            return
        nature, valeur = self.selection
        self.memoriser()
        if nature == "element":
            self.schema.elements = [e for e in self.schema.elements if e.identifiant != valeur]
            self.schema.liaisons = [l for l in self.schema.liaisons
                                    if valeur not in (l.de, l.vers)]
        elif 0 <= valeur < len(self.schema.liaisons):
            del self.schema.liaisons[valeur]
        self.choisir(None)
        self._apres_modification()

    def centrer_element(self) -> None:
        """Centre l'élément choisi sur l'axe de la page (x seulement)."""
        element = self.element_choisi()
        if element is None:
            return
        x = self.borner_x(_arrondir((self.largeur_page - element.largeur) / 2),
                          element.largeur)
        if x != element.x:
            self.memoriser()
            element.x = x
            self._apres_modification()

    def centrer_schema(self) -> None:
        """Décale tout le schéma pour que l'ensemble de ses éléments soit centré
        sur l'axe de la page (leurs positions relatives sont gardées)."""
        if not self.schema.elements:
            return
        gauche = min(e.x for e in self.schema.elements)
        droite = max(e.x + e.largeur for e in self.schema.elements)
        decalage = _arrondir((self.largeur_page - (droite - gauche)) / 2 - gauche)
        # Un schéma plus large que la page reste collé au bord gauche.
        decalage = max(decalage, -gauche)
        if decalage == 0:
            return
        self.memoriser()
        for element in self.schema.elements:
            element.x += decalage
        self._apres_modification()

    def appliquer_couleur(self, couleur: str, fond: bool = False) -> None:
        """Couleur du trait (ou du fond) de la sélection, et des éléments à venir.

        Paramètres :
            couleur : « #RRGGBB », ou « » pour « sans fond ».
            fond    : vrai pour le fond (éléments seulement).
        """
        if fond:
            self.couleur_fond = couleur
        else:
            self.couleur_trait = couleur
        cible = None
        if self.selection is not None:
            nature, valeur = self.selection
            if nature == "element":
                cible = self.schema.element(valeur)
            elif not fond and 0 <= valeur < len(self.schema.liaisons):
                cible = self.schema.liaisons[valeur]
        attribut = "fond" if fond else "couleur"
        if cible is not None and getattr(cible, attribut) != couleur:
            self.memoriser()
            setattr(cible, attribut, couleur)
            self._apres_modification()

    # --- souris et clavier ------------------------------------------------------------

    def mousePressEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        if evenement.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        point = self.vers_mm(evenement.position())
        self._souris = point
        if self.outil in geometrie.TAILLES_PAR_DEFAUT:
            self._geste = ("pose", point)
            return
        if self.outil == "liaison":
            depart = self.element_sous(point)
            self._geste = ("liaison", depart.identifiant) if depart is not None else None
            return
        choisi = self.element_choisi()
        if choisi is not None:
            coin = self.coin_sous(choisi, point)
            if coin is not None:
                self._geste = ("taille", choisi.identifiant, coin,
                               (choisi.x, choisi.y, choisi.largeur, choisi.hauteur), False)
                return
        element = self.element_sous(point)
        if element is not None:
            self.choisir(("element", element.identifiant))
            self._geste = ("deplacement", element.identifiant,
                           (point[0] - element.x, point[1] - element.y), False)
            return
        rang = self.liaison_sous(point)
        self.choisir(("liaison", rang) if rang is not None else None)
        self._geste = None

    def mouseMoveEvent(self, evenement) -> None:  # noqa: N802
        point = self.vers_mm(evenement.position())
        self._souris = point
        geste = self._geste
        if geste is None:
            return
        if geste[0] == "deplacement":
            _, identifiant, (dx, dy), memorise = geste
            element = self.schema.element(identifiant)
            if element is None:
                return
            x = self.borner_x(_arrondir(point[0] - dx), element.largeur)
            y = max(0.0, _arrondir(point[1] - dy))
            if (x, y) != (element.x, element.y):
                if not memorise:
                    self.memoriser()
                    self._geste = (*geste[:3], True)
                element.x, element.y = x, y
                self._apres_modification()
            return
        if geste[0] == "taille":
            self._redimensionner(point)
            return
        self.update()  # aperçu d'une pose ou d'une flèche

    def _redimensionner(self, point: tuple[float, float]) -> None:
        """Tire un coin de l'élément choisi ; le coin opposé reste en place."""
        _, identifiant, coin, (x, y, largeur, hauteur), memorise = self._geste
        element = self.schema.element(identifiant)
        if element is None:
            return
        fixe_x = x + largeur if coin in (0, 3) else x
        fixe_y = y + hauteur if coin in (0, 1) else y
        px = min(max(0.0, _arrondir(point[0])), self.largeur_page)
        py = max(0.0, _arrondir(point[1]))
        minimum = geometrie.TAILLE_MINIMALE_MM
        nouveau_x = min(px, fixe_x - minimum) if coin in (0, 3) else fixe_x
        nouveau_y = min(py, fixe_y - minimum) if coin in (0, 1) else fixe_y
        nouvelle_largeur = (fixe_x - nouveau_x) if coin in (0, 3) else max(minimum, px - fixe_x)
        nouvelle_hauteur = (fixe_y - nouveau_y) if coin in (0, 1) else max(minimum, py - fixe_y)
        valeurs = (nouveau_x, nouveau_y, nouvelle_largeur, nouvelle_hauteur)
        if valeurs == (element.x, element.y, element.largeur, element.hauteur):
            return
        if not memorise:
            self.memoriser()
            self._geste = (*self._geste[:4], True)
        element.x, element.y, element.largeur, element.hauteur = valeurs
        self._apres_modification()

    def mouseReleaseEvent(self, evenement) -> None:  # noqa: N802
        if evenement.button() != Qt.MouseButton.LeftButton or self._geste is None:
            return
        geste, self._geste = self._geste, None
        point = self.vers_mm(evenement.position())
        if geste[0] == "pose":
            debut = geste[1]
            glisse = (abs(point[0] - debut[0]) + abs(point[1] - debut[1])) * self.echelle
            cadre = None
            if glisse >= SEUIL_GLISSE:
                cadre = (min(debut[0], point[0]), min(debut[1], point[1]),
                         abs(point[0] - debut[0]), abs(point[1] - debut[1]))
            forme = self.outil
            self.outil = "selection"
            self.outilChange.emit(self.outil)
            self.poser(forme, cadre, point)
        elif geste[0] == "liaison":
            arrivee = self.element_sous(point)
            if arrivee is not None:
                self.relier(geste[1], arrivee.identifiant)
        self.update()

    def mouseDoubleClickEvent(self, evenement) -> None:  # noqa: N802
        if self.outil != "selection":
            return
        element = self.element_sous(self.vers_mm(evenement.position()))
        if element is not None:
            self._geste = None
            self.choisir(("element", element.identifiant))
            self.modifier_texte(element)

    def keyPressEvent(self, evenement) -> None:  # noqa: N802
        if evenement.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.supprimer_selection()
            return
        if evenement.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            element = self.element_choisi()
            if element is not None:
                self.modifier_texte(element)
            return
        if evenement.key() == Qt.Key.Key_Escape and self.selection is not None:
            self.choisir(None)
            return
        super().keyPressEvent(evenement)

    # --- dessin ------------------------------------------------------------------------

    def paintEvent(self, _evenement) -> None:  # noqa: N802
        peintre = QPainter(self)
        peintre.fillRect(self.rect(), COULEUR_HORS_PAGE)
        self._dessiner_page(peintre)
        self._dessiner_grille(peintre)
        dessiner_primitives(peintre, geometrie.primitives(self.schema, self.echelle,
                                                          self.mesurer, self.origine),
                            QPointF(0, 0), self.famille)
        self._dessiner_reperes(peintre)
        peintre.end()

    def _dessiner_grille(self, peintre: QPainter) -> None:
        """Points gris tous les ``PAS_GRILLE_MM`` dans la page (repère visuel
        seulement)."""
        peintre.setPen(QPen(QColor("#d0d4da"), 1.5))
        pas = PAS_GRILLE_MM * self.echelle
        if pas < 8:
            return
        depart_x = self.vers_ecran((0, 0)).x()
        fin_x = self.vers_ecran((self.largeur_page, 0)).x() + 0.5
        depart_y = (-self.origine[1] % PAS_GRILLE_MM) * self.echelle
        y = depart_y
        while y < self.height():
            x = depart_x
            while x <= fin_x:
                peintre.drawPoint(QPointF(x, y))
                x += pas
            y += pas

    def _dessiner_page(self, peintre: QPainter) -> None:
        """Bande blanche de la page (largeur de la zone de texte du Word), bords
        gris et axe central en pointillé : ce qui est dans la bande est sur la
        page, à la même place."""
        gauche = self.vers_ecran((0, 0)).x()
        droite = self.vers_ecran((self.largeur_page, 0)).x()
        peintre.fillRect(QRectF(gauche, 0, droite - gauche, self.height()), QColor("white"))
        peintre.setPen(QPen(QColor("#b0b6bf"), 1))
        peintre.drawLine(QPointF(gauche, 0), QPointF(gauche, self.height()))
        peintre.drawLine(QPointF(droite, 0), QPointF(droite, self.height()))
        milieu = (gauche + droite) / 2
        peintre.setPen(QPen(COULEUR_AXE, 1, Qt.PenStyle.DashLine))
        peintre.drawLine(QPointF(milieu, 0), QPointF(milieu, self.height()))

    def _dessiner_reperes(self, peintre: QPainter) -> None:
        """Sélection, poignées, aperçus de pose et de flèche (jamais dans le Word)."""
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        tirets = QPen(COULEUR_REPERE, 1, Qt.PenStyle.DashLine)
        # Éléments sans texte ni fond ni contour visibles : cadre pointillé gris.
        for element in self.schema.elements:
            if element.forme == "texte" and not element.fond:
                peintre.setPen(QPen(QColor("#b0b6bf"), 1, Qt.PenStyle.DotLine))
                peintre.setBrush(Qt.BrushStyle.NoBrush)
                peintre.drawRect(self._rect_ecran(element))
        choisi = self.element_choisi()
        if choisi is not None:
            peintre.setPen(tirets)
            peintre.setBrush(Qt.BrushStyle.NoBrush)
            peintre.drawRect(self._rect_ecran(choisi).adjusted(-3, -3, 3, 3))
            peintre.setPen(QPen(COULEUR_REPERE, 1))
            peintre.setBrush(QColor("white"))
            for coin in self.coins(choisi):
                centre = self.vers_ecran(coin)
                peintre.drawRect(QRectF(centre.x() - RAYON_POIGNEE / 2,
                                        centre.y() - RAYON_POIGNEE / 2,
                                        RAYON_POIGNEE, RAYON_POIGNEE))
        if self.selection and self.selection[0] == "liaison":
            rang = self.selection[1]
            if 0 <= rang < len(self.schema.liaisons):
                forme = geometrie.geometrie_liaison(self.schema, self.schema.liaisons[rang])
                if forme is not None:
                    couleur = QColor(COULEUR_REPERE)
                    couleur.setAlpha(110)
                    peintre.setPen(QPen(couleur, 7, Qt.PenStyle.SolidLine,
                                        Qt.PenCapStyle.RoundCap))
                    peintre.drawLine(self.vers_ecran(forme.debut),
                                     self.vers_ecran(forme.triangle[0]))
        geste = self._geste
        if geste is not None and geste[0] == "pose":
            debut = geste[1]
            peintre.setPen(tirets)
            peintre.setBrush(Qt.BrushStyle.NoBrush)
            peintre.drawRect(QRectF(self.vers_ecran(debut), self.vers_ecran(self._souris)))
        elif geste is not None and geste[0] == "liaison":
            depart = self.schema.element(geste[1])
            if depart is not None:
                peintre.setPen(tirets)
                peintre.drawLine(self.vers_ecran(depart.centre), self.vers_ecran(self._souris))

    def _rect_ecran(self, element: ElementSchema) -> QRectF:
        return QRectF(self.vers_ecran((element.x, element.y)),
                      self.vers_ecran((element.x + element.largeur,
                                       element.y + element.hauteur)))


# ---------------------------------------------------------------------------
# Fenêtre
# ---------------------------------------------------------------------------

class DialogueSchema(QDialog):
    """Fenêtre « Schéma bloc » (D68).

    Après « OK » : ``resultat`` = nouveau ``Schema`` (copie ; le document
    n'est modifié que par l'appelant).
    """

    def __init__(self, parent: QWidget | None, schema: Schema,
                 palette: tuple[str, ...] = (), police: Path | str | None = None,
                 largeur_page: float | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Schéma bloc"))
        self.resize(1040, 760)
        self.palette = tuple(palette) or (COULEUR_SCHEMA, FOND_SCHEMA)
        self.resultat = copy.deepcopy(schema)
        self.zone = ZoneSchema(schema, police, largeur_page)

        disposition = QVBoxLayout(self)
        # --- rangée 1 : outils ------------------------------------------------------
        outils = QHBoxLayout()
        self.groupe_outils = QButtonGroup(self)
        self.boutons_outils: dict[str, QToolButton] = {}
        for nom, libelle in OUTILS_SCHEMA.items():
            bouton = QToolButton()
            bouton.setText(QCoreApplication.translate("schema_bloc", libelle))
            poser(bouton, f"outil_{nom}")
            bouton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            bouton.setToolTip(QCoreApplication.translate("schema_bloc", AIDES_OUTILS[nom]))
            bouton.setCheckable(True)
            bouton.clicked.connect(lambda _c=False, n=nom: self.choisir_outil(n))
            self.groupe_outils.addButton(bouton)
            self.boutons_outils[nom] = bouton
            outils.addWidget(bouton)
        self.boutons_outils["selection"].setChecked(True)
        outils.addStretch()
        disposition.addLayout(outils)
        # --- rangée 2 : couleurs, texte, suppression, centrage (une fenêtre
        # étroite garde ainsi la page lisible) ------------------------------
        reglages = QHBoxLayout()
        self.bouton_trait = self._bouton_couleur(self.tr("Trait"), fond=False)
        self.bouton_fond = self._bouton_couleur(self.tr("Fond"), fond=True)
        reglages.addWidget(self.bouton_trait)
        reglages.addWidget(self.bouton_fond)
        reglages.addSpacing(16)
        self.bouton_supprimer = QPushButton(self.tr("Supprimer"))
        self.bouton_supprimer.setToolTip(self.tr("Supprimer l'élément choisi (avec ses flèches) "
                                                 "ou la flèche choisie (Suppr)"))
        self.bouton_supprimer.clicked.connect(self.zone.supprimer_selection)
        poser(self.bouton_supprimer, "supprimer")
        reglages.addWidget(self.bouton_supprimer)
        self.bouton_texte = QPushButton(self.tr("Texte…"))
        self.bouton_texte.setToolTip(self.tr("Modifier le texte de l'élément choisi "
                                             "(double-clic, Entrée ou F2)"))
        self.bouton_texte.clicked.connect(self._modifier_texte)
        poser(self.bouton_texte, "outil_texte")
        reglages.addWidget(self.bouton_texte)
        reglages.addSpacing(16)
        self.bouton_centrer = QPushButton(self.tr("Centrer"))
        self.bouton_centrer.setToolTip(self.tr("Centrer l'élément choisi sur l'axe de la page"))
        self.bouton_centrer.clicked.connect(self.zone.centrer_element)
        reglages.addWidget(self.bouton_centrer)
        self.bouton_centrer_tout = QPushButton(self.tr("Centrer le schéma"))
        self.bouton_centrer_tout.setToolTip(self.tr("Centrer l'ensemble du schéma sur la page "
                                                    "(positions relatives gardées)"))
        self.bouton_centrer_tout.clicked.connect(self.zone.centrer_schema)
        reglages.addWidget(self.bouton_centrer_tout)
        reglages.addStretch()
        reglages.addWidget(QLabel(self.tr("Largeur de la page : {largeur_page:.0f} mm").format(
                                      largeur_page=self.zone.largeur_page)))
        disposition.addLayout(reglages)

        # --- zone de dessin -----------------------------------------------------------
        defilement = QScrollArea()
        defilement.setWidget(self.zone)
        defilement.setWidgetResizable(True)
        # Largeur de la page = largeur de la fenêtre : défilement vertical seul.
        defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        defilement.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        disposition.addWidget(defilement, stretch=1)

        # --- bas : aide, avertissement, OK / Annuler -----------------------------------
        aide = QLabel(self.tr("La bande blanche est la largeur de la page : les éléments y sont "
                              "placés comme dans le document (pointillé orange : axe central). "
                              "Cliquez pour poser un élément, ou glissez pour le dessiner ; "
                              "double-clic : texte ; tirez un coin pour redimensionner ; Suppr : "
                              "supprimer ; Ctrl+Z / Ctrl+Y : annuler / rétablir."))
        aide.setStyleSheet("color: #6b7280;")
        aide.setWordWrap(True)
        disposition.addWidget(aide)
        if self.zone.famille is None:
            alerte = QLabel(self.tr("Le pack n'indique pas de police (rendu.figure.police) : le "
                                    "texte est montré avec une police approchée, et le Word ne "
                                    "pourra pas être généré tant qu'un élément contient du texte."))
            alerte.setStyleSheet("color: #842029;")
            alerte.setWordWrap(True)
            disposition.addWidget(alerte)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        disposition.addWidget(boutons)

        QShortcut(QKeySequence.StandardKey.Undo, self, self.zone.annuler)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.zone.retablir)
        QShortcut(QKeySequence("Ctrl+Y"), self, self.zone.retablir)
        self.zone.selectionChangee.connect(self._actualiser_boutons)
        self.zone.outilChange.connect(self._outil_change)
        self._actualiser_boutons()
        self._actualiser_temoins()
        self.zone.setFocus()

    # --- outils et couleurs -----------------------------------------------------------

    def choisir_outil(self, nom: str) -> None:
        """Change l'outil courant (bouton coché, curseur)."""
        self.zone.outil = nom
        self.boutons_outils[nom].setChecked(True)
        self.zone.setCursor(Qt.CursorShape.ArrowCursor if nom == "selection"
                            else Qt.CursorShape.CrossCursor)

    def _outil_change(self, nom: str) -> None:
        self.choisir_outil(nom)

    def _modifier_texte(self) -> None:
        element = self.zone.element_choisi()
        if element is not None:
            self.zone.modifier_texte(element)

    def _actualiser_boutons(self) -> None:
        selection = self.zone.selection
        self.bouton_supprimer.setEnabled(selection is not None)
        self.bouton_texte.setEnabled(self.zone.element_choisi() is not None)
        self.bouton_centrer.setEnabled(self.zone.element_choisi() is not None)
        element = self.zone.element_choisi()
        if element is not None:
            # Les couleurs de l'élément choisi deviennent celles des suivants.
            self.zone.couleur_trait, self.zone.couleur_fond = element.couleur, element.fond
        elif selection is not None and selection[0] == "liaison":
            self.zone.couleur_trait = self.zone.schema.liaisons[selection[1]].couleur
        self._actualiser_temoins()

    def _actualiser_temoins(self) -> None:
        """Les boutons « Trait » et « Fond » montrent les couleurs courantes."""
        self.bouton_trait.setIcon(icone_couleur(self.zone.couleur_trait))
        self.bouton_fond.setIcon(icone_couleur(self.zone.couleur_fond))

    def _bouton_couleur(self, libelle: str, fond: bool) -> QToolButton:
        """Bouton à menu : palette du pack, « Autre couleur… » (et « Sans fond »)."""
        bouton = QToolButton()
        bouton.setText(libelle)
        bouton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bouton.setToolTip((self.tr("Couleur de fond") if fond else self.tr("Couleur du trait et du texte"))
                          + self.tr(" de l'élément choisi et des éléments à venir"))
        bouton.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(bouton)
        grille = QWidget()
        disposition = QGridLayout(grille)
        disposition.setContentsMargins(6, 6, 6, 6)
        disposition.setSpacing(3)
        for rang, couleur in enumerate(self.palette):
            case = QToolButton()
            case.setFixedSize(QSize(20, 20))
            case.setStyleSheet(f"background: {couleur}; border: 1px solid #888;")
            case.setToolTip(couleur)
            case.clicked.connect(lambda _c=False, c=couleur: (menu.close(),
                                                              self.appliquer_couleur(c, fond)))
            disposition.addWidget(case, rang // 8, rang % 8)
        action = QWidgetAction(menu)
        action.setDefaultWidget(grille)
        menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.tr("Autre couleur…"), lambda: self._couleur_libre(fond))
        if fond:
            menu.addAction(self.tr("Sans fond"), lambda: self.appliquer_couleur("", True))
        bouton.setMenu(menu)
        return bouton

    def _couleur_libre(self, fond: bool) -> None:
        depart = QColor(self.zone.couleur_fond if fond and self.zone.couleur_fond
                        else self.zone.couleur_trait)
        couleur = QColorDialog.getColor(depart, self, self.tr("Couleur"))
        if couleur.isValid():
            self.appliquer_couleur(couleur.name().upper(), fond)

    def appliquer_couleur(self, couleur: str, fond: bool) -> None:
        """Couleur du trait ou du fond (sélection et éléments à venir)."""
        self.zone.appliquer_couleur(couleur, fond)
        self._actualiser_temoins()

    # --- fin -----------------------------------------------------------------------------

    def accept(self) -> None:  # noqa: D401 (nom imposé par Qt)
        self.resultat = copy.deepcopy(self.zone.schema)
        super().accept()
