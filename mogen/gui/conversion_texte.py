"""
conversion_texte.py — Contenu d'un bloc ⇄ texte mis en forme Qt (WYSIWYG).

Rôle du module
--------------
Faire le lien entre le contenu d'un bloc dans le modèle (liste de
``Segment`` et de ``Reference``) et un ``QTextDocument`` Qt, c'est-à-dire le
texte mis en forme affiché dans l'interface :

    [Segment("Desserrer les "), Segment("4 vis", {GRAS}), Reference("consignation")]
        │ remplir_document()                       ▲ lire_document()
        ▼                                          │
    QTextDocument : « Desserrer les **4 vis** ⟦étape 1 · Consigner la machine⟧ »

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. ``remplir_document`` affiche un bloc ;
``lire_document`` relit le texte saisi dans l'éditeur. C'est ce dernier qui
garantit que l'interface WYSIWYG ne peut produire **que** les mises en
forme autorisées (décision D6, couleur ajoutée en D66) : tout ce que Qt sait
faire d'autre (police, taille, surlignage…) est ignoré à la lecture. ``inserer_reference``,
``format_saisie`` et ``etendue_pastille`` servent à l'édition.

Choix non évidents
------------------
- **Un bloc = un seul paragraphe Qt.** Les retours à la ligne d'un texte
  sont représentés par le séparateur de ligne Unicode U+2028 (le « retour à
  la ligne » de Maj+Entrée dans Qt), pas par des paragraphes Qt. Ainsi un
  passage en gras qui s'étend sur deux lignes reste un seul segment.
- **Références = « pastilles ».** Une référence est affichée comme un petit
  texte sur fond coloré (« étape 2 · Démonter le carter »). Ce texte n'est
  qu'un affichage : la cible est stockée dans des **propriétés du format**
  de caractère (``PROPRIETE_ETAPE``, ``PROPRIETE_DOCUMENT``). À la lecture,
  seule la cible compte, jamais le texte affiché.
- Chaque pastille reçoit un **numéro de série** unique (``PROPRIETE_SERIE``) :
  sans lui, deux références identiques côte à côte auraient le même format
  et Qt les fusionnerait en un seul fragment.
"""

from __future__ import annotations

import itertools
from typing import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import (
    QColor,
    QFont,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
    QTextListFormat,
)

from ..balisage import fusionner_segments
from ..modele import ElementEnLigne, Reference, Segment, Style

#: Propriété de format : identifiant de l'étape visée par une pastille.
PROPRIETE_ETAPE = QTextFormat.Property.UserProperty + 1
#: Propriété de format : référence du document visé ("" = document courant).
PROPRIETE_DOCUMENT = QTextFormat.Property.UserProperty + 2
#: Propriété de format : numéro de série unique de la pastille (voir en-tête).
PROPRIETE_SERIE = QTextFormat.Property.UserProperty + 3

#: Séparateur de ligne Unicode utilisé pour les retours à la ligne internes.
SEPARATEUR_LIGNE = " "

#: Couleurs des pastilles (affichage dans l'interface seulement, jamais dans
#: le Word : la charte décide du rendu final).
FOND_PASTILLE = QColor("#dbe9f7")
TEXTE_PASTILLE = QColor("#174a7c")
FOND_PASTILLE_CASSEE = QColor("#f8d7da")
TEXTE_PASTILLE_CASSEE = QColor("#842029")

#: Fonction fournie par l'appelant : référence → (texte affiché, cible trouvée ?).
LibelleReference = Callable[[Reference], tuple[str, bool]]

#: Compteur des numéros de série de pastilles (uniques dans toute la session).
_SERIES = itertools.count(1)

#: Espace fine insécable placée de part et d'autre du libellé d'une pastille.
ESPACE_FINE = " "


# ---------------------------------------------------------------------------
# Modèle → Qt
# ---------------------------------------------------------------------------

def format_pour_styles(styles: frozenset[Style], couleur: str | None = None) -> QTextCharFormat:
    """Format de caractère Qt correspondant à un ensemble de styles MOGen.

    Paramètres :
        styles  : styles sémantiques du segment.
        couleur : couleur du texte « #RRGGBB » (D66), ou ``None``.

    Retour :
        Format Qt ne fixant que gras, italique, souligné, position verticale
        et couleur choisie ; police et taille restent celles du widget.
    """
    fmt = QTextCharFormat()
    if couleur:
        fmt.setForeground(QColor(couleur))
    if Style.GRAS in styles:
        fmt.setFontWeight(QFont.Weight.Bold)
    if Style.ITALIQUE in styles:
        fmt.setFontItalic(True)
    if Style.SOULIGNE in styles:
        fmt.setFontUnderline(True)
    if Style.EXPOSANT in styles:
        fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignSuperScript)
    elif Style.INDICE in styles:
        fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignSubScript)
    return fmt


def remplir_document(document_qt: QTextDocument, contenu: list[ElementEnLigne],
                     libelle_reference: LibelleReference, liste: str | None = None) -> None:
    """Remplace le contenu d'un ``QTextDocument`` par le contenu d'un bloc.

    Paramètres :
        document_qt       : document Qt à remplir (son contenu est effacé).
        contenu           : segments et références du bloc.
        libelle_reference : fonction qui donne le texte d'une pastille et
                            indique si la cible existe (pastille rouge sinon).
                            Elle est fournie par l'appelant, qui connaît le
                            document entier (numéros et titres d'étapes).
        liste             : ``None`` (texte normal : un seul paragraphe Qt,
                            retours à la ligne en U+2028), ``"puces"`` ou
                            ``"numeros"`` (D36) : une ligne = un paragraphe Qt,
                            tous dans une liste Qt (puces ou 1. 2. 3.).
                            ``lire_document`` relit les deux formes de la même
                            façon (paragraphes → retours à la ligne).
    """
    document_qt.clear()
    curseur = QTextCursor(document_qt)
    for element in contenu:
        if isinstance(element, Segment):
            fmt = format_pour_styles(element.styles, element.couleur)
            if liste is None:
                curseur.insertText(element.texte.replace("\n", SEPARATEUR_LIGNE), fmt)
                continue
            for i, morceau in enumerate(element.texte.split("\n")):
                if i > 0:
                    curseur.insertBlock()
                if morceau:
                    curseur.insertText(morceau, fmt)
            continue

        inserer_reference(curseur, element, *libelle_reference(element))

    if liste is not None:
        mettre_en_liste(document_qt, liste)


def mettre_en_liste(document_qt: QTextDocument, liste: str) -> None:
    """Place tous les paragraphes d'un document Qt dans une liste (affichage seul).

    Paramètres :
        liste : ``"puces"`` (•) ou ``"numeros"`` (1. 2. 3.).
    """
    format_liste = QTextListFormat()
    format_liste.setStyle(QTextListFormat.Style.ListDecimal if liste == "numeros"
                          else QTextListFormat.Style.ListDisc)
    format_liste.setIndent(1)
    bloc_qt = document_qt.begin()
    liste_qt = QTextCursor(bloc_qt).createList(format_liste)
    bloc_qt = bloc_qt.next()
    while bloc_qt.isValid():
        liste_qt.add(bloc_qt)
        bloc_qt = bloc_qt.next()


def inserer_reference(curseur: QTextCursor, reference: Reference, libelle: str,
                      trouvee: bool) -> None:
    """Insère une pastille de référence à la position du curseur.

    Paramètres :
        curseur   : curseur d'un document Qt (la sélection éventuelle est
                    remplacée).
        reference : référence représentée (sa cible est stockée dans le format).
        libelle   : texte affiché (« étape 2 · Démonter le carter »).
        trouvee   : faux → pastille rouge (étape introuvable).
    """
    fmt = format_pour_styles(reference.styles)
    fmt.setBackground(FOND_PASTILLE if trouvee else FOND_PASTILLE_CASSEE)
    fmt.setForeground(TEXTE_PASTILLE if trouvee else TEXTE_PASTILLE_CASSEE)
    fmt.setProperty(PROPRIETE_ETAPE, reference.etape)
    fmt.setProperty(PROPRIETE_DOCUMENT, reference.document or "")
    fmt.setProperty(PROPRIETE_SERIE, next(_SERIES))
    fmt.setToolTip(_infobulle(reference, trouvee))
    # Espaces fines insécables autour du libellé : la pastille « respire »
    # sans modifier le texte voisin (elles font partie de la pastille).
    curseur.insertText(f"{ESPACE_FINE}{libelle}{ESPACE_FINE}", fmt)
    # La saisie qui suit ne doit pas prolonger la pastille.
    curseur.setCharFormat(format_saisie(fmt))


def est_pastille(fmt: QTextCharFormat) -> bool:
    """Vrai si un format de caractère est celui d'une pastille de référence."""
    return fmt.hasProperty(PROPRIETE_ETAPE)


def format_saisie(fmt: QTextCharFormat) -> QTextCharFormat:
    """Format « propre » pour la saisie : mêmes styles, sans pastille ni couleur.

    Qt donne au texte tapé le format du caractère qui précède le curseur.
    Juste après une pastille, la frappe hériterait de sa cible et de sa
    couleur, et serait absorbée par la référence : l'éditeur remplace donc
    le format courant par celui-ci.
    """
    # Couleur choisie gardée (D66), sauf celle d'une pastille (affichage seul).
    return format_pour_styles(styles_du_format(fmt),
                              None if est_pastille(fmt) else couleur_du_format(fmt))


def etendue_pastille(document_qt: QTextDocument, position: int) -> tuple[int, int] | None:
    """Début et fin (exclue) de la pastille qui contient le caractère ``position``.

    Paramètres :
        document_qt : document Qt.
        position    : position d'un caractère (celui situé juste à droite de
                      la position de curseur de même numéro).

    Retour :
        (début, fin) de la pastille, ou ``None`` si ce caractère n'en fait pas
        partie. Sert à traiter une pastille comme un seul caractère
        (effacement, sélection).
    """
    bloc_qt = document_qt.findBlock(position)
    if not bloc_qt.isValid():
        return None
    iterateur = bloc_qt.begin()
    while not iterateur.atEnd():
        fragment = iterateur.fragment()
        debut = fragment.position()
        if fragment.isValid() and debut <= position < debut + fragment.length():
            if est_pastille(fragment.charFormat()):
                return debut, debut + fragment.length()
            return None
        iterateur += 1
    return None


def _infobulle(reference: Reference, trouvee: bool) -> str:
    """Texte affiché au survol d'une pastille."""
    if reference.est_externe:  # D50 : un document entier
        if trouvee:
            return QCoreApplication.translate(
                        "conversion_texte", "Référence au document {document} (seule sa "
                                            "référence est écrite dans le Word).").format(
                        document=reference.document)
        return QCoreApplication.translate(
                    "conversion_texte", "Document {document} introuvable dans la bibliothèque "
                                        "(la référence reste écrite telle quelle).").format(
                    document=reference.document)
    if trouvee:
        return QCoreApplication.translate(
                   "conversion_texte", "Référence à l'étape « {etape} ».").format(
                   etape=reference.etape)
    return QCoreApplication.translate(
               "conversion_texte", "Étape « {etape} » introuvable dans ce document.").format(
               etape=reference.etape)


# ---------------------------------------------------------------------------
# Qt → modèle
# ---------------------------------------------------------------------------

def styles_du_format(fmt: QTextCharFormat) -> frozenset[Style]:
    """Styles MOGen lus dans un format Qt ; tout le reste est ignoré.

    Paramètres :
        fmt : format de caractère d'un fragment de texte Qt.

    Retour :
        Ensemble des styles autorisés (D6) présents dans le format.
    """
    styles = set()
    if fmt.fontWeight() >= QFont.Weight.Bold.value:
        styles.add(Style.GRAS)
    if fmt.fontItalic():
        styles.add(Style.ITALIQUE)
    if fmt.fontUnderline():
        styles.add(Style.SOULIGNE)
    alignement = fmt.verticalAlignment()
    if alignement == QTextCharFormat.VerticalAlignment.AlignSuperScript:
        styles.add(Style.EXPOSANT)
    elif alignement == QTextCharFormat.VerticalAlignment.AlignSubScript:
        styles.add(Style.INDICE)
    return frozenset(styles)


def couleur_du_format(fmt: QTextCharFormat) -> str | None:
    """Couleur choisie d'un format Qt (« #RRGGBB » en majuscules), ou ``None``.

    Seule une couleur **posée sur le texte** compte (propriété de premier
    plan du format) ; la couleur par défaut du widget (thème clair ou sombre)
    n'en est pas une.
    """
    if not fmt.hasProperty(QTextFormat.Property.ForegroundBrush):
        return None
    couleur = fmt.foreground().color()
    return couleur.name().upper() if couleur.isValid() else None


def lire_document(document_qt: QTextDocument) -> list[ElementEnLigne]:
    """Reconstruit le contenu d'un bloc à partir d'un ``QTextDocument``.

    Paramètres :
        document_qt : document Qt (rempli par ``remplir_document`` puis
                      éventuellement modifié par l'utilisateur).

    Retour :
        Contenu normalisé (``balisage.fusionner_segments``). Les paragraphes
        Qt éventuels (texte collé) deviennent des retours à la ligne.
    """
    elements: list[ElementEnLigne] = []
    bloc_qt = document_qt.begin()
    premier_paragraphe = True
    while bloc_qt.isValid():
        if not premier_paragraphe:
            elements.append(Segment("\n"))
        premier_paragraphe = False

        iterateur = bloc_qt.begin()
        while not iterateur.atEnd():
            fragment = iterateur.fragment()
            if fragment.isValid():
                fmt = fragment.charFormat()
                styles = styles_du_format(fmt)
                if fmt.hasProperty(PROPRIETE_ETAPE):
                    document = fmt.stringProperty(PROPRIETE_DOCUMENT) or None
                    elements.append(Reference(
                        etape=fmt.stringProperty(PROPRIETE_ETAPE),
                        document=document,
                        styles=styles,
                    ))
                else:
                    texte = fragment.text().replace(SEPARATEUR_LIGNE, "\n")
                    elements.append(Segment(texte, styles, couleur_du_format(fmt)))
            iterateur += 1
        bloc_qt = bloc_qt.next()
    return fusionner_segments(elements)
