"""
images.py — Images des figures pour le document Word : retouches et réduction.

Rôle du module
--------------
Calculer, au moment du rendu, l'image réellement insérée dans le Word pour
une figure (décision D59) :

1. **rotation** d'un quart de tour (``Figure.rotation``, sens horaire) ;
2. **recadrage** (``Figure.recadrage``, fractions de l'image tournée) ;
3. **réduction** des photos plus fines que nécessaire : l'image est ramenée
   à ``resolution`` points par pouce (dpi) à sa **taille imprimée** dans le
   Word (réglage du pack ``rendu.figure.resolution``, défaut 200 ; 0 = jamais
   réduite). Une photo de téléphone de 4000 px imprimée sur 8 cm n'a besoin
   que d'environ 630 px : le Word et le PDF sont bien plus légers, sans
   perte visible à l'impression ;
4. **annotations** (D60) dessinées sur l'image finale, à partir des
   primitives de ``annotation.primitives`` (mêmes calculs que l'aperçu de
   l'éditeur). Une image annotée plus petite que sa taille utile est d'abord
   **agrandie** à cette taille, pour des traits et un texte nets à
   l'impression ; le dessin est **suréchantillonné** (calque dessiné en plus
   grand puis réduit) pour avoir des bords lissés, comme dans Qt.

5. **schémas blocs** (D68) : image PNG à ``schema.RESOLUTION_DPI`` (fond
   transparent), dessinée à partir de ``schema.primitives`` avec la même
   fonction de dessin que les annotations (``dessiner_primitives``) :
   ``image_schema``, ``preparer_schema_pour_word``.

Retouches **non destructives** : le fichier image du document n'est jamais
modifié ; l'image calculée est écrite dans un dossier temporaire fourni par
le rendu, puis copiée dans le Word par python-docx.

Place dans l'architecture
-------------------------
    rendu_docx ──► images.dimensions / images.preparer_pour_word ──► Pillow

Seul module du cœur à dépendre de **Pillow** (bibliothèque d'images,
installée par pip, sans droits administrateur). Pas de dépendance à Qt :
l'aperçu de l'éditeur fait les mêmes opérations avec Qt (``gui.panneaux``).

Conventions et règles non évidentes
-----------------------------------
- **Orientation EXIF ignorée** (choix de l'auteur) : beaucoup de photos de
  téléphone sont enregistrées couchées avec une simple indication
  « à afficher tournée » (EXIF). MOGen prend les pixels **tels
  qu'enregistrés**, dans l'éditeur comme dans le Word ; la rotation se règle
  à la main. Pour que Word ou LibreOffice n'appliquent pas eux-mêmes cette
  indication (le résultat différerait de l'aperçu), une image qui en porte
  une est toujours réécrite, sans elle.
- Image **inchangée** (pas de rotation, pas de recadrage, pas d'indication
  EXIF, pas trop fine) : le fichier d'origine est inséré tel quel (aucune
  recompression inutile).
- Réduction seulement au-delà de ``MARGE_REDUCTION`` fois la taille utile :
  une image à peine trop grande n'est pas recompressée pour rien.
- Format écrit : JPEG (qualité ``QUALITE_JPEG``) pour une photo JPEG, PNG
  sinon (captures d'écran, schémas : sans perte, transparence gardée).
- Les dimensions sont en pixels ; le rendu ne s'en sert que pour les
  **proportions** (la taille dans le Word est fixée par le cadre maximal).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

try:
    from PIL import Image, UnidentifiedImageError
    PILLOW_DISPONIBLE = True
except ImportError:  # pragma: no cover - dépend de l'installation
    PILLOW_DISPONIBLE = False

from . import annotation as geometrie
from . import schema as geometrie_schema
from .erreurs import ErreurConfiguration
from .traduction import _

#: EMU (unité de Word) par pouce.
EMU_PAR_POUCE = 914_400

#: Qualité des JPEG réécrits (sur 100) : pas de différence visible à
#: l'impression, fichier environ deux fois plus léger qu'à 98.
QUALITE_JPEG = 90

#: Une image n'est réduite que si elle dépasse de plus de 15 % la taille
#: utile (évite de recompresser une image déjà presque à la bonne taille).
MARGE_REDUCTION = 1.15

#: Étiquette EXIF « orientation » (274).
EXIF_ORIENTATION = 0x0112

#: Suréchantillonnage du calque des annotations (bords lissés) : 3 fois la
#: taille de l'image, sans dépasser ``LARGEUR_MAX_CALQUE`` pixels de large
#: (mémoire : un calque de 4000 × 3000 RGBA occupe environ 48 Mo).
SURECHANTILLONNAGE = 3
LARGEUR_MAX_CALQUE = 4000


class PoliceManquante(Exception):
    """Une annotation de texte est à dessiner, mais le pack n'a pas de police
    (``rendu.figure.police``) ou elle est illisible. Message en français."""


class ImageIllisible(Exception):
    """L'image ne peut pas être lue (fichier abîmé, format non reconnu).

    Le message est en français ; le rendu le transforme en erreur de saisie
    rattachée à la figure (fichier et ligne).
    """


def _verifier_pillow() -> None:
    """Message clair si Pillow manque (au lieu d'un ImportError brut)."""
    if not PILLOW_DISPONIBLE:
        raise ErreurConfiguration(
            _("la bibliothèque Pillow (images) n'est pas installée : lancez "
              "installer_dependances.bat dans le dossier de MOGen."))


def _ouvrir(chemin: Path):
    """Ouvre une image avec Pillow (en-tête seulement, pixels lus à la demande)."""
    _verifier_pillow()
    try:
        image = Image.open(chemin)
        image.size  # noqa: B018 - force la lecture de l'en-tête
        return image
    except (OSError, UnidentifiedImageError, ValueError) as erreur:
        raise ImageIllisible(str(erreur) or type(erreur).__name__) from erreur


def _taille_tournee(largeur: int, hauteur: int, rotation: int) -> tuple[int, int]:
    """Taille après un quart de tour (largeur et hauteur échangées à 90° et 270°)."""
    return (hauteur, largeur) if rotation in (90, 270) else (largeur, hauteur)


def _boite(taille: tuple[int, int],
           recadrage: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    """Rectangle de recadrage en pixels, d'au moins 1 pixel de côté."""
    largeur, hauteur = taille
    gauche, haut, droite, bas = recadrage
    x0, y0 = round(gauche * largeur), round(haut * hauteur)
    x1 = max(x0 + 1, round(droite * largeur))
    y1 = max(y0 + 1, round(bas * hauteur))
    return x0, y0, min(x1, largeur), min(y1, hauteur)


def dimensions(chemin: Path, rotation: int = 0,
               recadrage: tuple[float, float, float, float] | None = None) -> tuple[int, int]:
    """Taille en pixels de l'image après rotation et recadrage.

    Paramètres :
        chemin    : fichier image.
        rotation  : 0, 90, 180 ou 270 (sens horaire).
        recadrage : (gauche, haut, droite, bas) en fractions, ou ``None``.

    Retour :
        (largeur, hauteur) en pixels.

    Exceptions :
        ImageIllisible ; ErreurConfiguration si Pillow manque.
    """
    with _ouvrir(chemin) as image:
        taille = _taille_tournee(*image.size, rotation)
    if recadrage is None:
        return taille
    x0, y0, x1, y1 = _boite(taille, recadrage)
    return x1 - x0, y1 - y0


def preparer_pour_word(chemin: Path, rotation: int,
                       recadrage: tuple[float, float, float, float] | None,
                       largeur_emu: int, resolution: int, dossier_sortie: Path,
                       annotations=(), police: Path | None = None) -> Path:
    """Fichier image à insérer dans le Word pour une figure.

    Paramètres :
        chemin         : image d'origine (jamais modifiée).
        rotation       : 0, 90, 180 ou 270 (sens horaire).
        recadrage      : (gauche, haut, droite, bas) en fractions de l'image
                         tournée, ou ``None``.
        largeur_emu    : largeur de l'image dans le Word (EMU), qui fixe la
                         taille utile en pixels.
        resolution     : points par pouce visés à cette largeur ; 0 = pas
                         de réduction.
        dossier_sortie : dossier temporaire où écrire l'image calculée.
        annotations    : ``modele.Annotation`` de la figure (D60).
        police         : fichier de police du pack, pour les annotations de
                         texte ; ``None`` = pas de police.

    Retour :
        ``chemin`` lui-même si aucune retouche n'est nécessaire, sinon le
        fichier écrit dans ``dossier_sortie``.

    Exceptions :
        ImageIllisible ; PoliceManquante (texte sans police) ;
        ErreurConfiguration si Pillow manque ; OSError si l'écriture échoue.
    """
    annotations = list(annotations)
    with _ouvrir(chemin) as image:
        format_origine = image.format
        try:
            orientation = image.getexif().get(EXIF_ORIENTATION, 1)
        except (OSError, ValueError, SyntaxError):  # EXIF abîmé : on l'ignore
            orientation = 1
        taille = _taille_tournee(*image.size, rotation)
        if recadrage is not None:
            x0, y0, x1, y1 = _boite(taille, recadrage)
            largeur_finale = x1 - x0
        else:
            largeur_finale = taille[0]
        largeur_utile = largeur_emu / EMU_PAR_POUCE * resolution if resolution else 0
        trop_fine = bool(largeur_utile) and largeur_finale > largeur_utile * MARGE_REDUCTION
        # Image annotée trop petite : agrandie à la taille utile (traits nets).
        trop_petite = bool(annotations) and bool(largeur_utile) \
            and largeur_finale < largeur_utile
        if not (rotation or recadrage is not None or orientation != 1 or trop_fine
                or annotations):
            return chemin

        try:
            image.load()
            resultat = image
            # Image.Transpose.ROTATE_* tourne dans le sens antihoraire :
            # 90° horaire = ROTATE_270.
            if rotation == 90:
                resultat = resultat.transpose(Image.Transpose.ROTATE_270)
            elif rotation == 180:
                resultat = resultat.transpose(Image.Transpose.ROTATE_180)
            elif rotation == 270:
                resultat = resultat.transpose(Image.Transpose.ROTATE_90)
            if recadrage is not None:
                resultat = resultat.crop(_boite(resultat.size, recadrage))
            if trop_fine or trop_petite:
                hauteur = max(1, round(resultat.height * largeur_utile / resultat.width))
                resultat = resultat.resize((max(1, round(largeur_utile)), hauteur),
                                           Image.Resampling.LANCZOS)
        except (OSError, ValueError) as erreur:  # fichier tronqué, pixels illisibles
            raise ImageIllisible(str(erreur) or type(erreur).__name__) from erreur
        if annotations:
            resultat = dessiner_annotations(resultat, annotations, rotation, recadrage, police)

        dossier_sortie.mkdir(parents=True, exist_ok=True)
        if format_origine == "JPEG":
            if resultat.mode not in ("RGB", "L", "CMYK"):
                resultat = resultat.convert("RGB")
            descripteur, nom = tempfile.mkstemp(prefix=f"{chemin.stem}-", suffix=".jpg",
                                                dir=dossier_sortie)
            with open(descripteur, "wb") as fichier:
                # Pas d'« exif= » : l'orientation EXIF n'est pas reportée (voir
                # l'en-tête) ; dpi indiqué pour une taille native cohérente.
                resultat.save(fichier, "JPEG", quality=QUALITE_JPEG,
                              dpi=(resolution or 96, resolution or 96))
        else:
            if resultat.mode not in ("RGB", "RGBA", "L", "LA", "P", "1"):
                resultat = resultat.convert("RGBA")
            descripteur, nom = tempfile.mkstemp(prefix=f"{chemin.stem}-", suffix=".png",
                                                dir=dossier_sortie)
            with open(descripteur, "wb") as fichier:
                resultat.save(fichier, "PNG", optimize=True)
        return Path(nom)


def dessiner_primitives(dessin, primitives, echelle: float, police: Path | None) -> None:
    """Trace des primitives (``annotation.Primitive``) avec Pillow, sur un calque
    agrandi ``echelle`` fois (suréchantillonnage).

    Commun aux annotations des figures (D60) et aux schémas blocs (D68).
    Mêmes conventions que le dessin Qt de l'éditeur
    (``gui.retouche.dessiner_primitives``) : traits **centrés** sur le
    contour (Pillow trace vers l'intérieur : le cadre est élargi d'une
    demi-épaisseur), pointes pleines, texte placé par son coin haut gauche.

    Exceptions :
        PoliceManquante : primitive de texte sans police utilisable.
    """
    for primitive in primitives:
        couleur = (*primitive.couleur, 255)
        points = [(x * echelle, y * echelle) for x, y in primitive.points]
        epaisseur = primitive.epaisseur * echelle
        if primitive.nature in ("ellipse", "rectangle"):
            # Pillow trace le contour vers l'intérieur du cadre ; le cadre est
            # élargi d'une demi-épaisseur pour un trait centré, comme Qt.
            (x0, y0), (x1, y1) = points
            demi = epaisseur / 2
            cadre = [x0 - demi, y0 - demi, x1 + demi, y1 + demi]
            largeur_trait = max(1, round(epaisseur))
            if primitive.nature == "ellipse":
                dessin.ellipse(cadre, outline=couleur, width=largeur_trait)
            else:
                dessin.rectangle(cadre, outline=couleur, width=largeur_trait)
        elif primitive.nature == "arrondi":  # D68 : contour à coins arrondis
            (x0, y0), (x1, y1) = points
            demi = epaisseur / 2
            dessin.rounded_rectangle([x0 - demi, y0 - demi, x1 + demi, y1 + demi],
                                     radius=primitive.rayon * echelle + demi,
                                     outline=couleur, width=max(1, round(epaisseur)))
        elif primitive.nature == "arrondi_plein":  # D68
            (x0, y0), (x1, y1) = points
            dessin.rounded_rectangle([x0, y0, x1, y1], radius=primitive.rayon * echelle,
                                     fill=couleur)
        elif primitive.nature == "ellipse_pleine":  # D68
            (x0, y0), (x1, y1) = points
            dessin.ellipse([x0, y0, x1, y1], fill=couleur)
        elif primitive.nature == "contour":  # D68 : polygone fermé, trait centré
            dessin.line([*points, points[0], points[1]], fill=couleur,
                        width=max(1, round(epaisseur)), joint="curve")
        elif primitive.nature == "ligne":
            dessin.line(points, fill=couleur, width=max(1, round(epaisseur)))
        elif primitive.nature == "polygone":
            dessin.polygon(points, fill=couleur)
        elif primitive.nature == "fond":  # D62 : rectangle plein derrière un texte
            (x0, y0), (x1, y1) = points
            dessin.rectangle([x0, y0, x1, y1], fill=couleur)
        elif primitive.nature == "texte":
            fonte = charger_police(police, primitive.taille * echelle)
            # Ancre « la » : point = gauche, haut des capitales et jambages
            # hauts (ascendante), comme l'aperçu Qt (ligne de base + ascendante).
            dessin.text(points[0], primitive.texte, font=fonte, fill=couleur, anchor="la")


# ---------------------------------------------------------------------------
# Schémas blocs (D68)
# ---------------------------------------------------------------------------

#: Largeur maximale du calque suréchantillonné d'un schéma (pixels).
LARGEUR_MAX_CALQUE_SCHEMA = 8000


def image_schema(schema_bloc, echelle: float, police: Path | None,
                 largeur_page: float | None = None):
    """Image Pillow (RGBA, **fond transparent**) d'un schéma dessiné à
    ``echelle`` pixels par mm, cadrée sur ``schema.cadre_page`` : toute la
    largeur de la page (``largeur_page``, mm) et la hauteur du contenu.

    Fond transparent : seuls les éléments qui ont un fond le peignent ; le
    reste laisse voir la page (et le filigrane « BROUILLON », D63).
    Dessin suréchantillonné ×2 puis réduit (bords lissés, comme Qt).

    Exceptions :
        PoliceManquante : texte dans le schéma sans police utilisable.
    """
    from PIL import ImageDraw
    _verifier_pillow()
    mesurer = mesureur(police) if police is not None else None
    x0, y0, x1, y1 = geometrie_schema.cadre_page(schema_bloc, largeur_page, mesurer)
    largeur = max(1, round((x1 - x0) * echelle))
    hauteur = max(1, round((y1 - y0) * echelle))
    if police is None and any(e.texte.strip() for e in schema_bloc.elements):
        charger_police(None, 10)  # lève PoliceManquante, message commun
    sur = 2 if largeur * 2 <= LARGEUR_MAX_CALQUE_SCHEMA else 1
    calque = Image.new("RGBA", (largeur * sur, hauteur * sur), (255, 255, 255, 0))
    dessiner_primitives(ImageDraw.Draw(calque),
                        geometrie_schema.primitives(schema_bloc, echelle, mesurer, (x0, y0)),
                        sur, police)
    if sur > 1:
        calque = calque.resize((largeur, hauteur), Image.Resampling.LANCZOS)
    return calque


def preparer_schema_pour_word(schema_bloc, largeur_mm: float, police: Path | None,
                              dossier_sortie: Path, largeur_page: float | None = None) -> Path:
    """Fichier PNG d'un schéma pour le Word, à ``RESOLUTION_DPI`` pour une
    largeur imprimée de ``largeur_mm`` (taille naturelle, ou réduite pour
    tenir dans la page).

    Exceptions :
        PoliceManquante : voir ``image_schema``.
    """
    mesurer = mesureur(police) if police is not None else None
    largeur_naturelle, _hauteur_naturelle = geometrie_schema.taille_naturelle(schema_bloc, mesurer, largeur_page)
    reduction = min(1.0, largeur_mm / largeur_naturelle) if largeur_naturelle > 0 else 1.0
    echelle = geometrie_schema.RESOLUTION_DPI / 25.4 * reduction
    image = image_schema(schema_bloc, echelle, police, largeur_page)
    descripteur, nom = tempfile.mkstemp(prefix="schema-", suffix=".png", dir=dossier_sortie)
    with open(descripteur, "wb") as fichier:
        image.save(fichier, "PNG", optimize=True, dpi=(geometrie_schema.RESOLUTION_DPI,) * 2)
    return Path(nom)


def mesureur(police: Path):
    """Fonction de mesure d'un texte avec la police du pack (D62).

    Retour :
        f(texte, taille en pixels) → (avance, ascendante, descendante), en
        pixels, mesurés par Pillow avec ce fichier de police. Utilisée **à la
        fois** par le rendu Word et par l'aperçu de l'éditeur, pour que le
        fond d'un texte ait exactement la même taille des deux côtés.
        Police illisible : mesure approchée (0,6 × taille par caractère),
        le dessin du texte signalera ensuite l'erreur.
    """
    polices: dict[int, object] = {}

    def mesurer(texte: str, taille: float) -> tuple[float, float, float]:
        cle = max(1, round(taille))
        if cle not in polices:
            try:
                polices[cle] = charger_police(police, cle)
            except (PoliceManquante, ErreurConfiguration):
                polices[cle] = None
        fonte = polices[cle]
        if fonte is None:
            return 0.6 * taille * len(texte), 0.8 * taille, 0.2 * taille
        ascendante, descendante = fonte.getmetrics()
        return fonte.getlength(texte), float(ascendante), float(descendante)

    return mesurer


def charger_police(police: Path | None, taille: float):
    """Police Pillow à une taille en pixels.

    Exceptions :
        PoliceManquante si aucune police n'est donnée ou si elle est illisible.
    """
    from PIL import ImageFont
    if police is None:
        raise PoliceManquante(
            _("le pack n'indique pas de police pour le texte des annotations (clé « police » de "
              "rendu.figure dans structure.yaml)."))
    try:
        return ImageFont.truetype(str(police), max(1, round(taille)))
    except OSError as erreur:
        raise PoliceManquante(_("police des annotations illisible « {police} » : {erreur}").format(
                                  police=police.name, erreur=erreur)) from erreur


def dessiner_annotations(image, annotations, rotation: int,
                         recadrage: tuple[float, float, float, float] | None,
                         police: Path | None):
    """Dessine les annotations (D60) sur une image retouchée ; retourne l'image annotée.

    Les primitives viennent de ``annotation.primitives`` (géométrie commune
    avec l'éditeur). Elles sont tracées sur un **calque transparent**
    suréchantillonné, réduit ensuite à la taille de l'image et posé dessus :
    Pillow ne lisse pas les traits, ce procédé donne des bords lissés
    comparables à ceux de Qt.

    Paramètres :
        image       : image Pillow déjà tournée, recadrée et mise à sa taille.
        annotations : ``modele.Annotation``.
        rotation, recadrage : retouches de la figure (repère des annotations).
        police      : fichier de police (textes) ou ``None``.

    Exceptions :
        PoliceManquante : annotation de texte sans police utilisable.
    """
    from PIL import ImageDraw
    largeur, hauteur = image.size
    echelle = max(1, min(SURECHANTILLONNAGE, LARGEUR_MAX_CALQUE // max(largeur, 1)))
    calque = Image.new("RGBA", (largeur * echelle, hauteur * echelle), (0, 0, 0, 0))
    dessin = ImageDraw.Draw(calque)
    mesurer = mesureur(police) if police is not None else None
    dessiner_primitives(dessin, geometrie.primitives(annotations, rotation, recadrage, largeur,
                                                     hauteur, mesurer), echelle, police)
    if echelle > 1:
        calque = calque.resize((largeur, hauteur), Image.Resampling.LANCZOS)
    mode = image.mode
    fond = image.convert("RGBA")
    fond.alpha_composite(calque)
    # Retour au mode d'origine (JPEG : RGB ; image en niveaux de gris : RGB
    # pour garder la couleur des annotations).
    if mode in ("RGB", "L", "CMYK", "P", "1"):
        return fond.convert("RGB")
    return fond
