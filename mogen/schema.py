"""
schema.py — Géométrie des schémas blocs, commune à l'éditeur et au Word (D68).

Rôle du module
--------------
Un schéma bloc (``modele.Schema``) est décrit en **millimètres à la taille
imprimée** : des éléments (rectangle, rectangle arrondi, losange, cercle,
texte libre) et des liaisons (flèches accrochées aux éléments). Ce module :

1. met en page le texte de chaque élément (coupure des lignes trop longues,
   centrage) : ``mise_en_page`` ;
2. calcule les flèches : du bord de l'élément de départ au bord de
   l'élément d'arrivée, sur la droite qui joint leurs centres
   (``geometrie_liaison``) ;
3. donne le cadre du dessin : ``cadre`` couvre tous les éléments, leurs
   textes et leurs flèches, plus une petite marge ; ``cadre_page`` prend en
   largeur toute la page (de 0 à la largeur de la zone de texte) et en
   hauteur le contenu seul — c'est le cadre de l'éditeur et du Word ;
4. traduit le tout en **primitives de dessin** en pixels
   (``annotation.Primitive``) pour une échelle donnée : ``primitives``.

Comme pour les annotations (D60), ces primitives sont dessinées par
**Pillow** pour le Word (``images.dessiner_primitives``) et par **Qt** pour
l'éditeur (``gui.retouche.dessiner_primitives``) : l'image vue dans
l'éditeur est celle du Word et du PDF.

Place dans l'architecture
-------------------------
    modele.Schema ──► schema.primitives ──┬─► images.image_schema (Pillow, Word)
                                          └─► gui/schema_bloc.py (Qt, éditeur)

Aucune dépendance (ni Pillow, ni Qt) : testable seul.

Conventions et règles non évidentes
-----------------------------------
- Repère : x vers la droite, y vers le bas, millimètres.
- La charte du schéma (taille du texte, épaisseur du trait, pointe des
  flèches) est fixée ici, en millimètres imprimés : un schéma réduit pour
  tenir dans la page voit tout réduit dans la même proportion.
- **Mise en page du texte faite à une échelle de référence fixe**
  (``ECHELLE_REFERENCE`` pixels par mm), quelle que soit l'échelle du
  dessin : les coupures de lignes sont donc les mêmes à l'écran (zoom
  quelconque) et dans le Word. La mesure des textes est faite par Pillow
  avec la police du pack (``images.mesureur``), des deux côtés.
- Sans police (pack sans ``rendu.figure.police``) : mesure approchée, pour
  que l'éditeur reste utilisable ; le Word, lui, refuse de dessiner le
  texte (``images.PoliceManquante``).
- Bord d'une forme trouvé par **dichotomie** sur le rayon centre → cible,
  avec un test « point dans la forme » : exact pour toutes les formes, y
  compris les bouts arrondis, sans formule propre à chacune.
- Les flèches sont dessinées **par-dessus** les éléments, la pointe arrêtée
  au bord **extérieur** du trait de l'élément d'arrivée (rien n'est caché).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .annotation import Primitive, couleur_rvb

Point = tuple[float, float]

# --- Charte du schéma (millimètres imprimés) ------------------------------------

#: Taille du texte des éléments, en points typographiques (1 pt = 1/72 pouce).
TAILLE_TEXTE_PT = 10.0
#: Même taille en millimètres.
TAILLE_TEXTE_MM = TAILLE_TEXTE_PT * 25.4 / 72
#: Épaisseur du trait des formes et des flèches.
EPAISSEUR_MM = 0.35
#: Marge intérieure entre le contour et le texte.
MARGE_TEXTE_MM = 1.5
#: Pointe de flèche : longueur et demi-largeur.
POINTE_LONGUEUR_MM = 2.6
POINTE_DEMI_LARGEUR_MM = 1.1
#: Marge autour du dessin (le trait du bord n'est jamais coupé).
MARGE_CADRE_MM = 1.0
#: Rayon des coins d'un rectangle ordinaire : 0 = coins vifs (le rectangle
#: arrondi est une forme à part, « arrondi »).
RAYON_RECTANGLE_MM = 0.0

#: Échelle (pixels par mm) à laquelle le texte est mis en page : assez fine
#: pour que les arrondis de mesure soient négligeables (texte de ~70 px).
ECHELLE_REFERENCE = 20.0

#: Résolution de l'image insérée dans le Word (points par pouce) : « PNG
#: haute résolution » (choix de l'auteur), net à l'impression.
RESOLUTION_DPI = 300

#: Taille d'un nouvel élément, par forme (largeur, hauteur en mm).
TAILLES_PAR_DEFAUT = {
    "rectangle": (30.0, 12.0),
    "arrondi": (30.0, 12.0),
    "losange": (34.0, 18.0),
    "cercle": (22.0, 14.0),
    "texte": (30.0, 8.0),
}
#: Taille minimale d'un élément dans l'éditeur (mm).
TAILLE_MINIMALE_MM = 4.0

#: Les fonctions qui acceptent ``mesurer`` attendent une fonction (texte,
#: taille en pixels) → (avance, ascendante, descendante) en pixels, celle de
#: ``images.mesureur`` ; ``None`` = ``mesure_approchee``.


def mesure_approchee(texte: str, taille: float) -> tuple[float, float, float]:
    """Mesure de secours sans police : 0,55 × taille par caractère."""
    return 0.55 * taille * len(texte), 0.8 * taille, 0.2 * taille


# ---------------------------------------------------------------------------
# Formes : zone du texte, point intérieur
# ---------------------------------------------------------------------------

def rayon_arrondi(element) -> float:
    """Rayon des coins (mm) : bouts en demi-cercle pour « arrondi »."""
    if element.forme == "arrondi":
        return min(element.largeur, element.hauteur) / 2
    return RAYON_RECTANGLE_MM


def zone_texte(element) -> tuple[float, float, float, float]:
    """Rectangle (x, y, largeur, hauteur) où le texte d'un élément est mis en page.

    Losange et cercle : rectangle inscrit (moitié du cadre pour le losange,
    1/√2 pour l'ellipse), marge comprise ; arrondi : sans les bouts.
    """
    cx, cy = element.centre
    largeur, hauteur = element.largeur, element.hauteur
    if element.forme == "losange":
        largeur, hauteur = largeur / 2, hauteur / 2
    elif element.forme == "cercle":
        largeur, hauteur = largeur / math.sqrt(2), hauteur / math.sqrt(2)
    elif element.forme == "arrondi":
        largeur -= 2 * rayon_arrondi(element) * (1 - 1 / math.sqrt(2))
    marge = 0.3 if element.forme == "texte" else MARGE_TEXTE_MM
    largeur = max(largeur - 2 * marge, 1.0)
    hauteur = max(hauteur - 2 * marge, 1.0)
    return cx - largeur / 2, cy - hauteur / 2, largeur, hauteur


def contient(element, point: Point) -> bool:
    """Vrai si le point (mm) est dans la forme de l'élément (bord compris).

    Un texte libre est traité comme son cadre rectangulaire.
    """
    x, y = point
    cx, cy = element.centre
    demi_l, demi_h = element.largeur / 2, element.hauteur / 2
    dx, dy = abs(x - cx), abs(y - cy)
    if element.forme == "losange":
        return dx / demi_l + dy / demi_h <= 1 + 1e-9
    if element.forme == "cercle":
        return (dx / demi_l) ** 2 + (dy / demi_h) ** 2 <= 1 + 1e-9
    if dx > demi_l + 1e-9 or dy > demi_h + 1e-9:
        return False
    rayon = rayon_arrondi(element)
    if rayon <= 0:
        return True
    # Coins arrondis : hors des coins, la distance au rectangle intérieur
    # (cadre réduit du rayon) doit être au plus le rayon.
    ex, ey = max(dx - (demi_l - rayon), 0.0), max(dy - (demi_h - rayon), 0.0)
    return ex * ex + ey * ey <= rayon * rayon + 1e-9


def point_de_bord(element, cible: Point) -> Point:
    """Point du bord de l'élément sur la demi-droite centre → ``cible`` (mm).

    Dichotomie entre le centre (dedans) et un point assez loin (dehors) :
    40 itérations donnent une précision bien inférieure au micromètre.
    ``cible`` confondue avec le centre : le centre.
    """
    cx, cy = element.centre
    dx, dy = cible[0] - cx, cible[1] - cy
    distance = math.hypot(dx, dy)
    if distance < 1e-9:
        return cx, cy
    ux, uy = dx / distance, dy / distance
    dedans, dehors = 0.0, element.largeur + element.hauteur  # toujours hors de la forme
    for _ in range(40):
        milieu = (dedans + dehors) / 2
        if contient(element, (cx + ux * milieu, cy + uy * milieu)):
            dedans = milieu
        else:
            dehors = milieu
    return cx + ux * dedans, cy + uy * dedans


# ---------------------------------------------------------------------------
# Texte
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LigneTexte:
    """Ligne de texte mise en page (mm) : coin haut gauche, largeur et hauteur."""

    texte: str
    x: float
    y: float
    largeur: float
    hauteur: float


def _mesurer_mm(mesurer, texte: str) -> tuple[float, float, float]:
    """Mesure (avance, ascendante, descendante) d'un texte, en mm, à la taille
    du texte du schéma, faite à l'échelle de référence."""
    taille = TAILLE_TEXTE_MM * ECHELLE_REFERENCE
    avance, ascendante, descendante = (mesurer or mesure_approchee)(texte, taille)
    return (avance / ECHELLE_REFERENCE, ascendante / ECHELLE_REFERENCE,
            descendante / ECHELLE_REFERENCE)


def couper_lignes(texte: str, largeur: float, mesurer=None) -> list[str]:
    """Découpe un texte en lignes de largeur au plus ``largeur`` (mm).

    Les retours à la ligne du texte sont gardés ; une ligne trop longue est
    coupée aux espaces ; un mot plus long que la largeur reste seul sur sa
    ligne (il déborde : mieux qu'un mot coupé au milieu).
    """
    lignes: list[str] = []
    for paragraphe in texte.split("\n"):
        mots = paragraphe.split()
        if not mots:
            lignes.append("")
            continue
        courante = mots[0]
        for mot in mots[1:]:
            essai = f"{courante} {mot}"
            if _mesurer_mm(mesurer, essai)[0] <= largeur:
                courante = essai
            else:
                lignes.append(courante)
                courante = mot
        lignes.append(courante)
    return lignes


def mise_en_page(element, mesurer=None) -> list[LigneTexte]:
    """Lignes du texte d'un élément, centrées dans sa zone de texte (mm)."""
    if not element.texte.strip():
        return []
    x, y, largeur, hauteur = zone_texte(element)
    lignes = couper_lignes(element.texte, largeur, mesurer)
    _, ascendante, descendante = _mesurer_mm(mesurer, "Hg")
    pas = ascendante + descendante
    haut = y + (hauteur - pas * len(lignes)) / 2
    resultat = []
    for rang, ligne in enumerate(lignes):
        avance = _mesurer_mm(mesurer, ligne)[0] if ligne else 0.0
        resultat.append(LigneTexte(ligne, x + (largeur - avance) / 2, haut + rang * pas,
                                   avance, pas))
    return resultat


# ---------------------------------------------------------------------------
# Liaisons
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GeometrieLiaison:
    """Flèche calculée (mm) : trait ``debut`` → ``base``, pointe ``triangle``."""

    debut: Point
    base: Point
    triangle: tuple[Point, Point, Point]


def geometrie_liaison(schema, liaison) -> GeometrieLiaison | None:
    """Flèche d'une liaison, du bord du départ au bord de l'arrivée.

    Le trait suit la droite des centres ; il part du bord **extérieur** du
    trait de l'élément de départ et sa pointe touche le bord extérieur de
    celui d'arrivée (demi-épaisseur ajoutée). ``None`` : élément absent, ou
    éléments qui se chevauchent au point de ne laisser aucune place à la
    flèche.
    """
    depart, arrivee = schema.element(liaison.de), schema.element(liaison.vers)
    if depart is None or arrivee is None or depart is arrivee:
        return None
    centre_depart, centre_arrivee = depart.centre, arrivee.centre
    a = point_de_bord(depart, centre_arrivee)
    b = point_de_bord(arrivee, centre_depart)
    dx, dy = b[0] - a[0], b[1] - a[1]
    longueur = math.hypot(dx, dy)
    # Sens a → b opposé à celui des centres : les éléments se chevauchent.
    sens_centres = ((centre_arrivee[0] - centre_depart[0]) * dx
                    + (centre_arrivee[1] - centre_depart[1]) * dy)
    if longueur < 1e-6 or sens_centres <= 0:
        return None
    ux, uy = dx / longueur, dy / longueur
    demi = EPAISSEUR_MM / 2
    debut = (a[0] + ux * demi, a[1] + uy * demi)
    fin = (b[0] - ux * demi, b[1] - uy * demi)
    reste = math.hypot(fin[0] - debut[0], fin[1] - debut[1])
    if reste < 1e-6 or (fin[0] - debut[0]) * ux + (fin[1] - debut[1]) * uy <= 0:
        return None
    longueur_pointe = min(POINTE_LONGUEUR_MM, reste)
    base = (fin[0] - ux * longueur_pointe, fin[1] - uy * longueur_pointe)
    demi_largeur = POINTE_DEMI_LARGEUR_MM * longueur_pointe / POINTE_LONGUEUR_MM
    gauche = (base[0] + uy * demi_largeur, base[1] - ux * demi_largeur)
    droite = (base[0] - uy * demi_largeur, base[1] + ux * demi_largeur)
    return GeometrieLiaison(debut, base, (fin, gauche, droite))


def distance_segment(point: Point, a: Point, b: Point) -> float:
    """Distance (mm) d'un point au segment [a, b] (choix d'une liaison au clic)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    longueur2 = dx * dx + dy * dy
    if longueur2 < 1e-12:
        return math.hypot(point[0] - a[0], point[1] - a[1])
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / longueur2))
    return math.hypot(point[0] - (a[0] + t * dx), point[1] - (a[1] + t * dy))


# ---------------------------------------------------------------------------
# Cadre et primitives
# ---------------------------------------------------------------------------

def cadre(schema, mesurer=None) -> tuple[float, float, float, float]:
    """Cadre du dessin (x0, y0, x1, y1) en mm : éléments, textes (même
    débordants) et flèches, plus ``MARGE_CADRE_MM`` et une demi-épaisseur.

    Schéma sans élément : petit cadre à l'origine (jamais vide).
    """
    xs: list[float] = []
    ys: list[float] = []
    for element in schema.elements:
        xs += [element.x, element.x + element.largeur]
        ys += [element.y, element.y + element.hauteur]
        for ligne in mise_en_page(element, mesurer):
            xs += [ligne.x, ligne.x + ligne.largeur]
            ys += [ligne.y, ligne.y + ligne.hauteur]
    for liaison in schema.liaisons:
        geometrie = geometrie_liaison(schema, liaison)
        if geometrie is not None:
            for x, y in (geometrie.debut, *geometrie.triangle):
                xs.append(x)
                ys.append(y)
    if not xs:
        return 0.0, 0.0, 10.0, 10.0
    marge = MARGE_CADRE_MM + EPAISSEUR_MM / 2
    return min(xs) - marge, min(ys) - marge, max(xs) + marge, max(ys) + marge


def cadre_page(schema, largeur_page: float | None, mesurer=None
               ) -> tuple[float, float, float, float]:
    """Cadre du dessin **sur la largeur de la page** (D68, ajustement 1.4.1).

    En largeur : de 0 (bord gauche de la zone de texte) à ``largeur_page`` —
    la place d'un élément dans l'éditeur est sa place sur la page (centrage,
    alignement à gauche ou à droite voulus par le rédacteur). En hauteur :
    le contenu seul (``cadre``), sans blanc au-dessus ni au-dessous.

    Un contenu qui déborde de la page (schéma ancien, élément posé à la main
    hors des bords) élargit le cadre : rien n'est coupé, et le Word réduit
    alors l'image pour la faire tenir. ``largeur_page`` ``None`` : cadre du
    contenu seul (``cadre``).
    """
    x0, y0, x1, y1 = cadre(schema, mesurer)
    if not largeur_page:
        return x0, y0, x1, y1
    marge = MARGE_CADRE_MM + EPAISSEUR_MM / 2
    # Débordement toléré jusqu'à la marge du cadre : un élément collé au bord
    # de la page ne doit pas, à lui seul, faire réduire tout le schéma.
    gauche = 0.0 if x0 >= -marge else x0
    droite = largeur_page if x1 <= largeur_page + marge else x1
    return gauche, y0, droite, y1


def taille_naturelle(schema, mesurer=None,
                     largeur_page: float | None = None) -> tuple[float, float]:
    """Largeur et hauteur du dessin à la taille imprimée (mm) ; sur la largeur
    de la page si ``largeur_page`` est donnée (``cadre_page``)."""
    x0, y0, x1, y1 = cadre_page(schema, largeur_page, mesurer)
    return x1 - x0, y1 - y0


def _losange(element) -> tuple[Point, ...]:
    cx, cy = element.centre
    return ((cx, element.y), (element.x + element.largeur, cy),
            (cx, element.y + element.hauteur), (element.x, cy))


def primitives(schema, echelle: float, mesurer=None,
               origine: Point | None = None) -> list[Primitive]:
    """Primitives de dessin d'un schéma, en pixels.

    Paramètres :
        schema  : ``modele.Schema``.
        echelle : pixels par millimètre du dessin.
        mesurer : mesure des textes (``images.mesureur``) ; ``None`` = mesure
                  approchée (pas de police).
        origine : point (mm) placé au pixel (0, 0) ; ``None`` = coin haut
                  gauche de ``cadre`` (image du Word). L'éditeur donne le
                  sien (zone de travail plus grande que le dessin).

    Retour :
        Pour chaque forme fermée, dans l'ordre : fond, contour, lignes de
        texte ; puis chaque flèche (trait puis pointe), par-dessus les
        formes ; enfin les textes libres (libellés posés sur une flèche).
    """
    if origine is None:
        x0, y0, _, _ = cadre(schema, mesurer)
        origine = (x0, y0)
    ox, oy = origine

    def px(point: Point) -> Point:
        return (point[0] - ox) * echelle, (point[1] - oy) * echelle

    epaisseur = max(EPAISSEUR_MM * echelle, 1.0)
    taille = TAILLE_TEXTE_MM * echelle
    resultat: list[Primitive] = []
    formes = [e for e in schema.elements if e.forme != "texte"]
    textes_libres = [e for e in schema.elements if e.forme == "texte"]
    for element in formes:
        resultat.extend(_primitives_element(element, px, epaisseur, taille, mesurer, echelle))
    for liaison in schema.liaisons:
        geometrie = geometrie_liaison(schema, liaison)
        if geometrie is None:
            continue
        couleur = couleur_rvb(liaison.couleur)
        if math.hypot(geometrie.base[0] - geometrie.debut[0],
                      geometrie.base[1] - geometrie.debut[1]) * echelle > 0.5:
            resultat.append(Primitive("ligne", (px(geometrie.debut), px(geometrie.base)),
                                      couleur, epaisseur))
        resultat.append(Primitive("polygone", tuple(px(p) for p in geometrie.triangle),
                                  couleur))
    # Textes libres en dernier : posés sur une flèche (libellé), leur fond
    # masque le trait derrière eux.
    for element in textes_libres:
        resultat.extend(_primitives_element(element, px, epaisseur, taille, mesurer, echelle))
    return resultat


def _primitives_element(element, px, epaisseur: float, taille: float, mesurer,
                        echelle: float) -> list[Primitive]:
    """Fond, contour puis lignes de texte d'un élément (pixels ; ``px`` convertit
    un point en mm, ``echelle`` sert au rayon des coins)."""
    resultat: list[Primitive] = []
    couleur = couleur_rvb(element.couleur)
    cadre_px = (px((element.x, element.y)),
                px((element.x + element.largeur, element.y + element.hauteur)))
    if element.forme in ("rectangle", "arrondi"):
        rayon = rayon_arrondi(element) * echelle
        if element.fond:
            resultat.append(Primitive("arrondi_plein" if rayon else "fond", cadre_px,
                                      couleur_rvb(element.fond), rayon=rayon))
        resultat.append(Primitive("arrondi" if rayon else "rectangle", cadre_px, couleur,
                                  epaisseur, rayon=rayon))
    elif element.forme == "cercle":
        if element.fond:
            resultat.append(Primitive("ellipse_pleine", cadre_px, couleur_rvb(element.fond)))
        resultat.append(Primitive("ellipse", cadre_px, couleur, epaisseur))
    elif element.forme == "losange":
        sommets = tuple(px(p) for p in _losange(element))
        if element.fond:
            resultat.append(Primitive("polygone", sommets, couleur_rvb(element.fond)))
        resultat.append(Primitive("contour", sommets, couleur, epaisseur))
    elif element.forme == "texte" and element.fond:
        resultat.append(Primitive("fond", cadre_px, couleur_rvb(element.fond)))
    for ligne in mise_en_page(element, mesurer):
        if ligne.texte:
            resultat.append(Primitive("texte", (px((ligne.x, ligne.y)),), couleur,
                                      texte=ligne.texte, taille=taille))
    return resultat


def taille_pixels(largeur_mm: float, hauteur_mm: float,
                  resolution: int = RESOLUTION_DPI) -> tuple[int, int]:
    """Taille en pixels d'un dessin de ``largeur_mm`` × ``hauteur_mm`` imprimé à
    ``resolution`` points par pouce."""
    return (max(1, round(largeur_mm / 25.4 * resolution)),
            max(1, round(hauteur_mm / 25.4 * resolution)))
