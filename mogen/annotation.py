"""
annotation.py — Géométrie des annotations de figure, commune à l'éditeur et au Word.

Rôle du module
--------------
Les annotations (D60 : cercle, rectangle, trait, flèche, texte) sont
décrites dans le document en fractions de l'image **d'origine**. Ce module :

1. convertit un point entre l'image d'origine et l'image **retouchée**
   (après rotation et recadrage, D59) : ``vers_retouchee`` et
   ``depuis_retouchee`` ;
2. traduit les annotations d'une figure en **primitives de dessin** en
   pixels pour une image retouchée de taille donnée (``primitives``) :
   ellipse, rectangle, ligne, polygone (pointe de flèche), texte.

Ces primitives sont dessinées par **Pillow** pour le Word (``images.py``) et
par **Qt** pour l'éditeur (``gui.retouche``) : la géométrie (positions,
épaisseurs, pointe des flèches, taille du texte) est calculée une seule
fois, ici, ce qui garantit que l'image vue dans l'éditeur est celle du Word
et du PDF (exigence de l'auteur).

Place dans l'architecture
-------------------------
    modele.Annotation ──► annotation.primitives ──┬─► images.py (Pillow, Word)
                                                  └─► gui/retouche.py (Qt, éditeur)

Aucune dépendance (ni Pillow, ni Qt) : testable seul.

Conventions
-----------
- Repère : x vers la droite, y vers le bas, fractions de 0 à 1.
- Rotation : quarts de tour, sens horaire (comme ``Figure.rotation``).
- Épaisseur et taille du texte : fractions de la **diagonale de l'image
  retouchée** (choix de l'auteur : relatives à l'image). Une figure affichée
  petite ou grande garde donc le même aspect, et recadrer plus serré épaissit
  les traits dans la même proportion que l'image est agrandie.
- Traits **centrés** sur le contour (comme Qt) : le dessin Pillow, qui trace
  ellipses et rectangles vers l'intérieur, élargit le cadre de la moitié du
  trait pour obtenir le même résultat (voir ``images.py``).
- Une annotation hors du recadrage n'est pas retirée : ses primitives
  tombent hors de l'image et ne sont simplement pas visibles.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

Point = tuple[float, float]
Recadrage = tuple[float, float, float, float]

#: Pointe de flèche : longueur = ``POINTE_EPAISSEURS`` × épaisseur du trait
#: + ``POINTE_DIAGONALE`` × diagonale (une flèche fine reste visible), et
#: demi-largeur = ``POINTE_LARGEUR`` × longueur.
POINTE_EPAISSEURS = 4.0
POINTE_DIAGONALE = 0.015
POINTE_LARGEUR = 0.5

#: Marge du fond d'un texte (D62), en fraction de la taille du texte.
MARGE_FOND = 0.2


@dataclass(frozen=True)
class Primitive:
    """Élément de dessin en pixels de l'image retouchée.

    Attributs :
        nature    : « ellipse », « rectangle » (contours, cadre ``points[0]``
                    – ``points[1]``), « ligne » (``points[0]`` → ``points[1]``),
                    « polygone » (rempli), « fond » (rectangle **plein**
                    derrière un texte, D62), « texte » (coin haut gauche
                    ``points[0]``). Schémas blocs (D68) : « ellipse_pleine »,
                    « arrondi » (contour à coins de rayon ``rayon``),
                    « arrondi_plein », « contour » (polygone fermé, trait
                    seul, angles arrondis).
        points    : points en pixels.
        couleur   : (rouge, vert, bleu), 0 à 255.
        epaisseur : épaisseur du trait en pixels (contours et lignes).
        texte     : texte (nature « texte »).
        taille    : taille de la police en pixels (nature « texte »).
    """

    nature: str
    points: tuple[Point, ...]
    couleur: tuple[int, int, int]
    epaisseur: float = 0.0
    texte: str = ""
    taille: float = 0.0
    #: Rayon des coins en pixels (natures « arrondi » et « arrondi_plein »
    #: des schémas blocs, D68 ; voir ``schema.py``).
    rayon: float = 0.0


def couleur_rvb(couleur: str) -> tuple[int, int, int]:
    """« #0E7C86 » → (14, 124, 134)."""
    valeur = couleur.lstrip("#")
    return int(valeur[0:2], 16), int(valeur[2:4], 16), int(valeur[4:6], 16)


def tourner_point(point: Point, rotation: int) -> Point:
    """Point de l'image d'origine → point de l'image tournée (sens horaire)."""
    x, y = point
    if rotation == 90:
        return 1 - y, x
    if rotation == 180:
        return 1 - x, 1 - y
    if rotation == 270:
        return y, 1 - x
    return x, y


def detourner_point(point: Point, rotation: int) -> Point:
    """Inverse de ``tourner_point`` : image tournée → image d'origine."""
    return tourner_point(point, (360 - rotation) % 360)


def vers_retouchee(point: Point, rotation: int, recadrage: Recadrage | None) -> Point:
    """Point de l'image d'origine → point de l'image retouchée (tournée, recadrée)."""
    x, y = tourner_point(point, rotation)
    if recadrage is None:
        return x, y
    gauche, haut, droite, bas = recadrage
    return (x - gauche) / (droite - gauche), (y - haut) / (bas - haut)


def depuis_retouchee(point: Point, rotation: int, recadrage: Recadrage | None) -> Point:
    """Point de l'image retouchée → point de l'image d'origine (saisie à la souris)."""
    x, y = point
    if recadrage is not None:
        gauche, haut, droite, bas = recadrage
        x, y = gauche + x * (droite - gauche), haut + y * (bas - haut)
    return detourner_point((x, y), rotation)


def pointe_fleche(debut: Point, fin: Point, epaisseur: float,
                  diagonale: float) -> tuple[Point, tuple[Point, Point, Point]]:
    """Base du trait et triangle de la pointe d'une flèche (pixels).

    Retour :
        (point où s'arrête le trait, (pointe, coin gauche, coin droit)).
        Le trait s'arrête à la base de la pointe : son bout carré ne
        dépasse pas du triangle.
    """
    dx, dy = fin[0] - debut[0], fin[1] - debut[1]
    longueur_trait = math.hypot(dx, dy)
    longueur = POINTE_EPAISSEURS * epaisseur + POINTE_DIAGONALE * diagonale
    if longueur_trait < 1e-9:
        return fin, (fin, fin, fin)
    longueur = min(longueur, longueur_trait)  # flèche très courte : pointe seule
    ux, uy = dx / longueur_trait, dy / longueur_trait
    base = (fin[0] - ux * longueur, fin[1] - uy * longueur)
    demi = POINTE_LARGEUR * longueur
    gauche = (base[0] + uy * demi, base[1] - ux * demi)
    droite = (base[0] - uy * demi, base[1] + ux * demi)
    return base, (fin, gauche, droite)


def primitives(annotations, rotation: int, recadrage: Recadrage | None,
               largeur: float, hauteur: float, mesurer=None) -> list[Primitive]:
    """Primitives de dessin des annotations d'une figure, en pixels.

    Paramètres :
        annotations : ``modele.Annotation`` (ordre de dessin).
        rotation    : rotation de la figure (D59).
        recadrage   : recadrage de la figure, ou ``None``.
        largeur, hauteur : taille en pixels de l'image retouchée **telle
                    qu'elle est dessinée** (fichier du Word, ou aperçu à
                    l'écran) : épaisseurs et tailles en découlent.
        mesurer   : fonction (texte, taille en pixels) → (avance,
                    ascendante, descendante) en pixels, qui mesure un texte
                    avec la police du pack (``images.mesureur``) ; sert au
                    cadre du fond des textes (D62). ``None`` : pas de fond.
                    L'éditeur et le Word passent **la même** fonction
                    (police lue par Pillow) : le fond a la même taille.

    Retour :
        Les primitives, dans l'ordre (une flèche donne une ligne puis un
        polygone).
    """
    diagonale = math.hypot(largeur, hauteur)
    resultat: list[Primitive] = []

    def pixels(point: Point) -> Point:
        x, y = vers_retouchee(point, rotation, recadrage)
        return x * largeur, y * hauteur

    for annotation in annotations:
        couleur = couleur_rvb(annotation.couleur)
        epaisseur = max(annotation.epaisseur * diagonale, 1.0)
        points = [pixels(p) for p in annotation.points]
        if annotation.forme in ("cercle", "rectangle"):
            (x0, y0), (x1, y1) = points
            cadre = ((min(x0, x1), min(y0, y1)), (max(x0, x1), max(y0, y1)))
            nature = "ellipse" if annotation.forme == "cercle" else "rectangle"
            resultat.append(Primitive(nature, cadre, couleur, epaisseur))
        elif annotation.forme == "trait":
            resultat.append(Primitive("ligne", tuple(points), couleur, epaisseur))
        elif annotation.forme == "fleche":
            debut, fin = points
            base, triangle = pointe_fleche(debut, fin, epaisseur, diagonale)
            if math.hypot(base[0] - debut[0], base[1] - debut[1]) > 0.5:
                resultat.append(Primitive("ligne", (debut, base), couleur, epaisseur))
            resultat.append(Primitive("polygone", triangle, couleur))
        elif annotation.forme == "texte":
            taille = max(annotation.taille * diagonale, 1.0)
            fond = getattr(annotation, "fond", "")
            if fond and mesurer is not None:
                avance, ascendante, descendante = mesurer(annotation.texte, taille)
                marge = MARGE_FOND * taille
                x, y = points[0]
                resultat.append(Primitive(
                    "fond", ((x - marge, y - marge),
                             (x + avance + marge, y + ascendante + descendante + marge)),
                    couleur_rvb(fond)))
            resultat.append(Primitive("texte", (points[0],), couleur, texte=annotation.texte,
                                      taille=taille))
    return resultat
