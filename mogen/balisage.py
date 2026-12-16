r"""
balisage.py — Balisage léger des textes de blocs (analyse et réécriture).

Rôle du module
--------------
Convertir le texte d'un bloc, tel qu'écrit dans le fichier source, en une
liste d'éléments du modèle (``Segment`` = texte + styles, ``Reference`` =
renvoi vers une étape), et faire l'opération inverse pour que la GUI puisse
réécrire le fichier.

    "Desserrer les **4 vis M8**, voir [[etape:consignation]]."
        │ analyser()                                    ▲ serialiser()
        ▼                                               │
    [Segment("Desserrer les "), Segment("4 vis M8", {GRAS}),
     Segment(", voir "), Reference("consignation"), Segment(".")]

Place dans l'architecture
-------------------------
Utilisé par ``lecteur.py`` (fichier → modèle) et, plus tard, par la GUI
(modèle → fichier). Dépend uniquement de ``modele`` et ``erreurs``.

Syntaxe reconnue (ARCHITECTURE.md §5.2, décision D6)
----------------------------------------------------
    **texte**   gras          ^texte^   exposant
    *texte*     italique      ~texte~   indice
    __texte__   souligné
    [[etape:identifiant]]            référence à une étape du document
    [[doc:REFERENCE]]                référence à un autre document (D50)
                                     (ancienne forme [[doc:REFERENCE#id]]
                                     encore lue, voir ``modele.Reference``)
    {#RRGGBB}texte{/}                texte en couleur (D66)
    \X          caractère X pris littéralement, pour X parmi \ * _ ^ ~ [ ] {

Ce n'est **pas** du Markdown : ``__texte__`` signifie souligné (et non gras),
et il n'y a ni titres, ni listes, ni liens.

Règles de lecture (choix non évidents)
--------------------------------------
1. **Bascule** : chaque délimiteur active son style s'il est inactif, et le
   désactive s'il est actif. Les styles sont un simple ensemble ; des
   chevauchements comme ``**a *b** c*`` sont donc acceptés sans ambiguïté.

2. **Règle des espaces** (reprise de Markdown), pour qu'un symbole isolé
   reste du texte normal sans avoir à l'échapper :
     - un délimiteur ne peut **ouvrir** que s'il est suivi d'un caractère
       qui n'est pas un espace ;
     - il ne peut **fermer** que s'il est précédé d'un caractère qui n'est
       pas un espace.
   Ainsi « ~ 5 mm », « 2 * 3 » ou « a ^ b » restent tels quels. En revanche
   « ~5 mm » ouvre un indice : s'il n'est jamais fermé, une erreur le signale
   et propose d'écrire « \~ ».

3. **Délimiteurs doubles prioritaires** : ``**`` est lu avant ``*``, et
   ``__`` avant tout. Un « _ » isolé est du texte normal (« nom_fichier »).

4. **Barre oblique inverse** : elle n'échappe que les caractères spéciaux
   ``\ * _ ^ ~ [ ]``. Devant tout autre caractère, elle reste telle quelle,
   pour que les chemins Windows (« D:\Dossier ») s'écrivent naturellement.

5. Une référence ``[[...]]`` prend la mise en forme active à cet endroit.
   Son contenu n'est pas analysé (pas de gras à l'intérieur).

6. **Exposant et indice** ne peuvent pas se combiner (Word ne le permet
   pas) : c'est une erreur.

7. L'analyse ne s'arrête jamais : chaque problème devient un diagnostic, et
   le texte fautif est conservé tel quel dans le résultat, pour ne rien
   perdre.

8. **Couleur** (D66) : ``{#RRGGBB}`` donne cette couleur au texte qui suit,
   ``{/}`` revient à la couleur du style. Seules ces deux formes exactes
   sont du balisage (« {x} », « {#12} » restent du texte). Pas
   d'imbrication : une nouvelle couleur remplace la précédente. La couleur
   est indépendante des styles (« {#E53935}**a**{/} » = « **{#E53935}a{/}** »)
   et n'obéit pas à la règle des espaces. Une **référence** ne prend pas la
   couleur (sa mise en forme Word est celle des renvois). Couleur jamais
   fermée : erreur, la couleur s'applique jusqu'à la fin.

Limite connue de la réécriture
------------------------------
``serialiser`` place les espaces situés au bord d'un passage mis en forme
**à l'extérieur** du balisage (« **a ** » devient « **a** ») : sinon la
règle 2 empêcherait de relire le texte. Conséquence : un espace en début ou
fin de passage souligné perd son soulignement, et un espace seul ne peut pas
porter un style que n'ont pas les mots qui l'entourent. L'effet visuel est
négligeable, et c'est le comportement de la plupart des éditeurs.
À l'inverse, un espace *sans* style entre deux passages soulignés
(« __a__ __b__ ») est bien conservé sans soulignement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .erreurs import Diagnostics, Position
from .traduction import N_, _
from .modele import (
    AUCUN_STYLE,
    ElementEnLigne,
    Reference,
    Segment,
    Style,
)


# ---------------------------------------------------------------------------
# Constantes de syntaxe
# ---------------------------------------------------------------------------

#: Caractères qu'une barre oblique inverse rend littéraux (règle 4) ; « { »
#: depuis D66 (balisage des couleurs).
CARACTERES_ECHAPPABLES = frozenset("\\*_^~[]{")

#: Balises de couleur (D66, règle 8) : ouverture « {#RRGGBB} », fermeture « {/} ».
_MOTIF_COULEUR_OUVRANTE = re.compile(r"\{(#[0-9A-Fa-f]{6})\}")
FERMETURE_COULEUR = "{/}"

#: Délimiteurs de style, **du plus long au plus court** (règle 3) : la
#: lecture essaie les délimiteurs dans cet ordre.
DELIMITEURS: tuple[tuple[str, Style], ...] = (
    ("**", Style.GRAS),
    ("__", Style.SOULIGNE),
    ("*", Style.ITALIQUE),
    ("^", Style.EXPOSANT),
    ("~", Style.INDICE),
)

#: Délimiteur associé à chaque style (pour la réécriture et les messages).
DELIMITEUR_DU_STYLE: dict[Style, str] = {style: jeton for jeton, style in DELIMITEURS}

#: Ordre d'écriture des délimiteurs ouvrants lors de la réécriture. Les
#: fermants sont écrits dans l'ordre inverse, ce qui donne un balisage bien
#: imbriqué et agréable à relire (« **__a__** »). Grâce à la règle de
#: bascule, l'ordre n'a pas d'effet sur le sens.
ORDRE_ECRITURE_STYLES: tuple[Style, ...] = (
    Style.GRAS,
    Style.ITALIQUE,
    Style.SOULIGNE,
    Style.EXPOSANT,
    Style.INDICE,
)

OUVERTURE_REFERENCE = "[["
FERMETURE_REFERENCE = "]]"

# Contenu d'une référence. Les identifiants sont acceptés ici sous une forme
# large (pas d'espace, de « # », ni de crochet) : la vérification fine de leur
# forme (``modele.identifiant_etape_valide``) et de leur existence revient au
# validateur, qui connaît le document entier.
_MOTIF_REF_ETAPE = re.compile(r"etape:([^\s#\[\]]+)")
# Référence à un autre document (D50) : « doc:DOC012 ». La partie « #id »
# facultative est l'ancienne forme réservée par D8 (étape d'un autre
# document) : lue pour ne rien perdre, ignorée au rendu.
_MOTIF_REF_DOCUMENT = re.compile(r"doc:([^\s#\[\]]+)(?:#([^\s#\[\]]+))?")

# Paire exposant / indice, interdite (règle 6).
_STYLES_VERTICAUX = frozenset({Style.EXPOSANT, Style.INDICE})

# Nom lisible de chaque style, pour les messages (« le passage en gras »).
# Marqués ``N_`` et traduits à l'emploi (D72).
_NOM_PASSAGE: dict[Style, str] = {
    Style.GRAS: N_("en gras"),
    Style.ITALIQUE: N_("en italique"),
    Style.SOULIGNE: N_("souligné"),
    Style.EXPOSANT: N_("en exposant"),
    Style.INDICE: N_("en indice"),
}


# ---------------------------------------------------------------------------
# Résultat d'analyse
# ---------------------------------------------------------------------------

@dataclass
class ResultatBalisage:
    """Résultat de ``analyser``.

    Attributs :
        contenu     : éléments en ligne (segments fusionnés, sans segment vide).
        diagnostics : problèmes rencontrés (balisage non fermé, référence mal
                      formée…). Vide si le texte est correct.
    """

    contenu: list[ElementEnLigne] = field(default_factory=list)
    diagnostics: Diagnostics = field(default_factory=Diagnostics)


# ---------------------------------------------------------------------------
# Analyse : texte balisé → éléments
# ---------------------------------------------------------------------------

def analyser(texte: str, origine: Position | None = None) -> ResultatBalisage:
    """Analyse le texte balisé d'un bloc.

    Paramètres :
        texte   : texte du bloc tel qu'écrit dans le source.
        origine : position du **premier caractère** du texte dans le fichier
                  source. Sert à donner la bonne ligne (et, sur la première
                  ligne, la bonne colonne) dans les diagnostics. Si ``None``,
                  les positions sont relatives au texte lui-même (ligne 1,
                  colonne 1 = premier caractère), ce qui convient aux tests et
                  à la GUI.

    Retour :
        ``ResultatBalisage`` : contenu analysé et diagnostics.

    Exceptions :
        Aucune pour une erreur de saisie : tout problème devient un
        diagnostic (voir la règle 7 en tête de module).
    """
    resultat = ResultatBalisage()
    diagnostics = resultat.diagnostics
    elements: list[ElementEnLigne] = []

    # Styles actifs → indice du délimiteur qui les a ouverts (pour signaler
    # précisément un passage jamais fermé). Un dict conserve l'ordre
    # d'ouverture, ce qui rend les messages déterministes.
    styles_actifs: dict[Style, int] = {}

    # Caractères du segment en cours, tous avec les mêmes styles.
    tampon: list[str] = []
    # Couleur active (règle 8) et position de sa balise d'ouverture.
    couleur: list = [None, 0]

    def terminer_segment() -> None:
        """Range le texte accumulé dans un segment aux styles actuels."""
        if tampon:
            elements.append(Segment("".join(tampon), frozenset(styles_actifs), couleur[0]))
            tampon.clear()

    def position_de(indice: int) -> Position:
        """Position dans le fichier du caractère d'indice donné du texte."""
        return _position_dans_texte(texte, indice, origine)

    longueur = len(texte)
    i = 0
    while i < longueur:
        caractere = texte[i]

        # --- Règle 4 : caractère échappé ------------------------------------
        if caractere == "\\" and i + 1 < longueur and texte[i + 1] in CARACTERES_ECHAPPABLES:
            tampon.append(texte[i + 1])
            i += 2
            continue

        # --- Couleur {#RRGGBB} … {/} (règle 8) -----------------------------
        if caractere == "{":
            ouverture = _MOTIF_COULEUR_OUVRANTE.match(texte, i)
            if ouverture is not None:
                terminer_segment()
                couleur[0], couleur[1] = ouverture.group(1).upper(), i
                i = ouverture.end()
                continue
            if texte.startswith(FERMETURE_COULEUR, i):
                terminer_segment()
                couleur[0] = None
                i += len(FERMETURE_COULEUR)
                continue

        # --- Référence [[...]] ----------------------------------------------
        if texte.startswith(OUVERTURE_REFERENCE, i):
            fin = texte.find(FERMETURE_REFERENCE, i + len(OUVERTURE_REFERENCE))
            if fin == -1:
                diagnostics.erreur(
                    _("référence non fermée : « [[ » sans « ]] » correspondant. Fermez la "
                      "référence, ou écrivez « \\[\\[ » pour obtenir des crochets."),
                    position_de(i),
                )
                # On garde « [[ » comme du texte et on poursuit l'analyse
                # normalement après lui.
                tampon.append(OUVERTURE_REFERENCE)
                i += len(OUVERTURE_REFERENCE)
                continue

            interieur = texte[i + len(OUVERTURE_REFERENCE):fin]
            fin_reference = fin + len(FERMETURE_REFERENCE)
            reference = _lire_reference(interieur, frozenset(styles_actifs), position_de(i))
            if reference is None:
                diagnostics.erreur(
                    _("référence mal formée « {texte} » : la forme attendue est "
                      "[[etape:identifiant]] ou [[doc:REFERENCE]].").format(
                        texte=texte[i:fin_reference]),
                    position_de(i),
                )
                tampon.append(texte[i:fin_reference])
            else:
                terminer_segment()
                elements.append(reference)
            i = fin_reference
            continue

        # --- Délimiteur de style --------------------------------------------
        delimiteur = _delimiteur_en(texte, i)
        if delimiteur is not None:
            jeton, style = delimiteur
            precedent = texte[i - 1] if i > 0 else None
            suivant = texte[i + len(jeton)] if i + len(jeton) < longueur else None
            # Règle 2 (espaces).
            peut_ouvrir = suivant is not None and not suivant.isspace()
            peut_fermer = precedent is not None and not precedent.isspace()

            if style in styles_actifs and peut_fermer:
                terminer_segment()
                del styles_actifs[style]
                i += len(jeton)
                continue

            if style not in styles_actifs and peut_ouvrir:
                terminer_segment()
                # Règle 6 : exposant et indice simultanés.
                if style in _STYLES_VERTICAUX and _STYLES_VERTICAUX & styles_actifs.keys():
                    diagnostics.erreur(
                        _("exposant et indice ne peuvent pas être combinés sur le même texte."),
                        position_de(i),
                    )
                styles_actifs[style] = i
                i += len(jeton)
                continue

            # Ni ouverture ni fermeture possible : symbole littéral.
            tampon.append(jeton)
            i += len(jeton)
            continue

        # --- Caractère ordinaire --------------------------------------------
        tampon.append(caractere)
        i += 1

    terminer_segment()

    if couleur[0] is not None:
        diagnostics.erreur(
            _("le passage en couleur ouvert par « {{{couleur}}} » n'est jamais fermé : ajoutez « "
              "{{/}} » à la fin du passage.").format(couleur=couleur[0]), position_de(couleur[1]))

    # Passages jamais fermés : une erreur par style, à l'endroit de l'ouverture.
    for style, indice_ouverture in styles_actifs.items():
        jeton = DELIMITEUR_DU_STYLE[style]
        jeton_echappe = "".join("\\" + c for c in jeton)
        diagnostics.erreur(
            _("le passage {style} ouvert par « {jeton} » n'est jamais fermé : ajoutez « "
              "{jeton} » à la fin du passage, ou écrivez « {jeton_echappe} » pour obtenir le "
              "symbole lui-même.").format(
                style=_(_NOM_PASSAGE[style]), jeton=jeton, jeton_echappe=jeton_echappe),
            position_de(indice_ouverture),
        )

    resultat.contenu = fusionner_segments(elements)
    return resultat


def _delimiteur_en(texte: str, indice: int) -> tuple[str, Style] | None:
    """Retourne le délimiteur de style qui commence à cet indice, ou ``None``.

    Les délimiteurs sont essayés du plus long au plus court (règle 3).
    """
    for jeton, style in DELIMITEURS:
        if texte.startswith(jeton, indice):
            return jeton, style
    return None


def _lire_reference(interieur: str, styles: frozenset[Style],
                    position: Position) -> Reference | None:
    """Interprète le contenu d'une référence ``[[...]]``.

    Paramètres :
        interieur : texte entre « [[ » et « ]] ». Les espaces au bord sont
                    tolérés (« [[ etape:x ]] »).
        styles    : styles actifs à l'endroit de la référence.
        position  : position de « [[ » dans le source.

    Retour :
        La ``Reference``, ou ``None`` si la forme n'est pas reconnue.
    """
    interieur = interieur.strip()

    correspondance = _MOTIF_REF_ETAPE.fullmatch(interieur)
    if correspondance:
        return Reference(etape=correspondance.group(1), styles=styles, position=position)

    correspondance = _MOTIF_REF_DOCUMENT.fullmatch(interieur)
    if correspondance:
        return Reference(
            etape=correspondance.group(2) or "",
            document=correspondance.group(1),
            styles=styles,
            position=position,
        )
    return None


def _position_dans_texte(texte: str, indice: int, origine: Position | None) -> Position:
    """Convertit un indice dans le texte en position dans le fichier source.

    Paramètres :
        texte   : texte du bloc.
        indice  : indice (à partir de 0) du caractère visé dans ``texte``.
        origine : position du premier caractère du texte, ou ``None``.

    Retour :
        Position dans le fichier. La colonne n'est donnée que lorsqu'elle est
        sûre : sur la première ligne du texte (origine + décalage), ou quand
        il n'y a pas d'origine (colonne relative au texte). Sur les lignes
        suivantes d'un texte YAML multiligne, l'indentation du fichier n'est
        pas connue ici, donc la colonne est omise plutôt que fausse.
    """
    ligne_relative = texte.count("\n", 0, indice)
    debut_de_ligne = texte.rfind("\n", 0, indice) + 1
    colonne_relative = indice - debut_de_ligne  # à partir de 0

    if origine is None or origine.ligne is None:
        fichier = origine.fichier if origine is not None else None
        return Position(fichier, ligne_relative + 1, colonne_relative + 1)

    ligne = origine.ligne + ligne_relative
    if ligne_relative == 0 and origine.colonne is not None:
        colonne = origine.colonne + colonne_relative
    else:
        colonne = None
    return Position(origine.fichier, ligne, colonne)


def fusionner_segments(elements: list[ElementEnLigne]) -> list[ElementEnLigne]:
    """Normalise une liste d'éléments en ligne.

    - supprime les segments vides ;
    - fusionne les segments consécutifs qui ont exactement les mêmes styles
      et la même couleur.

    Deux contenus qui s'affichent de la même façon ont ainsi la même forme,
    ce qui permet de les comparer (tests, détection de modification par la
    GUI).

    Paramètres :
        elements : éléments à normaliser (non modifiés).

    Retour :
        Nouvelle liste normalisée.
    """
    resultat: list[ElementEnLigne] = []
    for element in elements:
        if isinstance(element, Segment):
            if not element.texte:
                continue
            dernier = resultat[-1] if resultat else None
            if (isinstance(dernier, Segment) and dernier.styles == element.styles
                    and dernier.couleur == element.couleur):
                resultat[-1] = Segment(dernier.texte + element.texte, element.styles,
                                       element.couleur)
                continue
        resultat.append(element)
    return resultat


# ---------------------------------------------------------------------------
# Réécriture : éléments → texte balisé
# ---------------------------------------------------------------------------

def serialiser(contenu: list[ElementEnLigne]) -> str:
    """Réécrit des éléments en ligne sous forme de texte balisé.

    Garantie : pour un contenu sans espace au bord des passages mis en
    forme, ``analyser(serialiser(contenu)).contenu == fusionner_segments(contenu)``
    et l'analyse ne produit aucun diagnostic (hors combinaison exposant +
    indice, toujours signalée). Voir « Limite connue » en tête de module
    pour les espaces au bord.

    Le texte produit est le plus lisible possible : un caractère spécial
    n'est échappé que s'il serait sinon pris pour du balisage.

    Paramètres :
        contenu : segments et références, dans l'ordre.

    Retour :
        Texte balisé.
    """
    morceaux: list[str] = []
    styles_ouverts: frozenset[Style] = AUCUN_STYLE
    # Espaces de fin du morceau précédent, écrits seulement après les
    # délimiteurs fermants (sinon un fermant précédé d'un espace ne fermerait
    # rien, règle 2).
    espaces_en_attente = ""
    # Styles que les espaces en attente peuvent garder. Un segment fait
    # uniquement d'espaces (ex. l'espace non souligné entre « __a__ __b__ »)
    # restreint cet ensemble : un style absent de ce segment sera fermé avant
    # les espaces puis rouvert après, au lieu de « déborder » sur eux.
    masque_espaces: frozenset[Style] = frozenset(Style)
    # Couleur (règle 8) : couleur ouverte, et vrai si tous les segments
    # d'espaces en attente ont cette même couleur (sinon elle est fermée avant
    # eux, comme un style, pour que la relecture redonne le même contenu).
    couleur_ouverte: str | None = None
    espaces_meme_couleur = True

    for element in contenu:
        if isinstance(element, Segment):
            texte = element.texte
            coeur = texte.strip()
            if not coeur:
                espaces_en_attente += texte
                masque_espaces &= element.styles
                espaces_meme_couleur &= element.couleur == couleur_ouverte
                continue
            debut = texte[: len(texte) - len(texte.lstrip())]
            fin = texte[len(texte.rstrip()):]
            styles_voulus = element.styles
            couleur_voulue = element.couleur
            ecriture = _echapper(coeur, styles_voulus)
        else:
            debut = fin = ""
            styles_voulus = element.styles
            couleur_voulue = None  # une référence ne prend pas la couleur
            ecriture = _ecrire_reference(element)

        # Styles qui continuent sans interruption à travers les espaces.
        styles_maintenus = styles_ouverts & styles_voulus & masque_espaces
        couleur_maintenue = (couleur_ouverte is not None and couleur_ouverte == couleur_voulue
                             and espaces_meme_couleur)

        # 1. Fermer les styles qui s'arrêtent, collés au texte précédent.
        morceaux.append(_fermants(styles_ouverts - styles_maintenus))
        # 1 bis. Fermer la couleur si elle change (ou ne couvre pas les espaces).
        if couleur_ouverte is not None and not couleur_maintenue:
            morceaux.append(FERMETURE_COULEUR)
        # 2. Espaces entre les deux morceaux.
        morceaux.append(espaces_en_attente + debut)
        # 2 bis. Ouvrir la nouvelle couleur.
        if couleur_voulue is not None and not couleur_maintenue:
            morceaux.append(f"{{{couleur_voulue}}}")
        # 3. Ouvrir les nouveaux styles, collés au texte suivant.
        morceaux.append(_ouvrants(styles_voulus - styles_maintenus))
        # 4. Le texte lui-même.
        morceaux.append(ecriture)

        styles_ouverts = styles_voulus
        couleur_ouverte = couleur_voulue
        espaces_en_attente = fin
        masque_espaces = frozenset(Style)
        espaces_meme_couleur = True

    morceaux.append(_fermants(styles_ouverts))
    if couleur_ouverte is not None:
        morceaux.append(FERMETURE_COULEUR)
    morceaux.append(espaces_en_attente)
    return "".join(morceaux)


def _ouvrants(styles: frozenset[Style]) -> str:
    """Délimiteurs ouvrants des styles donnés, dans l'ordre d'écriture."""
    return "".join(DELIMITEUR_DU_STYLE[s] for s in ORDRE_ECRITURE_STYLES if s in styles)


def _fermants(styles: frozenset[Style]) -> str:
    """Délimiteurs fermants des styles donnés, dans l'ordre inverse."""
    return "".join(
        DELIMITEUR_DU_STYLE[s] for s in reversed(ORDRE_ECRITURE_STYLES) if s in styles
    )


def _ecrire_reference(reference: Reference) -> str:
    """Forme texte d'une référence (« [[etape:x]] » ou « [[doc:R]] »).

    Une ancienne référence « [[doc:R#x]] » est réécrite telle quelle (D26 :
    l'enregistrement n'efface rien de ce que l'utilisateur a écrit).
    """
    if reference.document is None:
        return f"[[etape:{reference.etape}]]"
    if reference.etape:
        return f"[[doc:{reference.document}#{reference.etape}]]"
    return f"[[doc:{reference.document}]]"


#: Style que basculerait chacun des délimiteurs d'un seul caractère.
_STYLE_DU_SYMBOLE: dict[str, Style] = {"*": Style.ITALIQUE, "^": Style.EXPOSANT, "~": Style.INDICE}


def _echapper(texte: str, styles: frozenset[Style] = AUCUN_STYLE) -> str:
    r"""Échappe les caractères qui seraient sinon lus comme du balisage.

    Paramètres :
        texte  : texte d'un segment, sans espace au début ni à la fin (voir
                 ``serialiser``). Il sera entouré de délimiteurs ou d'autres
                 morceaux : ses premier et dernier caractères sont donc
                 traités prudemment, car on ne sait pas ce qui les touchera.
        styles : styles actifs pendant ce texte. Un symbole dont le style est
                 inactif ne peut pas « fermer », ce qui évite d'échapper le
                 « ~ » de « ~ 5 mm ».

    Retour :
        Texte échappé.

    Règles (le minimum pour rester lisible, d'après les règles de lecture) :
      - ``* ^ ~`` : laissés tels quels s'ils ne peuvent ni ouvrir ni fermer,
        c'est-à-dire s'ils sont suivis d'un espace ET (leur style est
        inactif, ou ils sont précédés d'un espace). « * » est en plus
        toujours échappé en tout début de texte : il pourrait former « ** »
        avec un délimiteur « * » écrit juste avant ;
      - ``_`` : seul « __ » est un délimiteur ; un « _ » est échappé s'il
        touche un autre « _ » ou s'il est au bord du texte ;
      - ``[`` : échappé s'il est suivi d'un « [ » ou au bord droit (il
        pourrait former « [[ » avec ce qui suit) ;
      - ``]`` : jamais ambigu hors d'une référence, jamais échappé ;
      - ``\`` : échappé (doublé) s'il précède un caractère échappable ou s'il
        est au bord droit ; laissé tel quel sinon (chemins Windows) ;
      - ``{`` (D66) : échappé s'il commence une balise de couleur
        (« {#RRGGBB} », « {/} ») ou s'il est au bord droit (il pourrait en
        former une avec ce qui suit) ; laissé tel quel sinon (« {x} »).
    """
    resultat: list[str] = []
    for i, caractere in enumerate(texte):
        precedent = texte[i - 1] if i > 0 else None
        suivant = texte[i + 1] if i + 1 < len(texte) else None

        if caractere in _STYLE_DU_SYMBOLE:
            # Ne peut pas ouvrir : suivi d'un espace connu (pas un bord).
            ne_peut_ouvrir = suivant is not None and suivant.isspace()
            # Ne peut pas fermer : style inactif, ou précédé d'un espace.
            ne_peut_fermer = (
                _STYLE_DU_SYMBOLE[caractere] not in styles
                or (precedent is not None and precedent.isspace())
            )
            # « * » en début de texte : risque de former « ** » avec un « * »
            # fermant écrit juste avant (lecture gloutonne, règle 3).
            risque_double = caractere == "*" and precedent is None
            echapper = not (ne_peut_ouvrir and ne_peut_fermer) or risque_double
        elif caractere == "_":
            echapper = precedent in (None, "_") or suivant in (None, "_")
        elif caractere == "[":
            echapper = suivant in (None, "[")
        elif caractere == "\\":
            echapper = suivant is None or suivant in CARACTERES_ECHAPPABLES
        elif caractere == "{":
            echapper = (suivant is None or texte.startswith(FERMETURE_COULEUR, i)
                        or _MOTIF_COULEUR_OUVRANTE.match(texte, i) is not None)
        else:
            echapper = False

        resultat.append("\\" + caractere if echapper else caractere)
    return "".join(resultat)
