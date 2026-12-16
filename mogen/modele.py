"""
modele.py — Modèle de document de MOGen (pivot interne).

Rôle du module
--------------
Décrire, sous forme de classes Python simples, ce qu'est un mode opératoire
pour MOGen : métadonnées, historique des révisions, étapes, blocs de texte
typés, figures, et contenu « en ligne » des blocs (texte mis en forme et
références).

Place dans l'architecture (ARCHITECTURE.md, décision D9)
--------------------------------------------------------
C'est le **pivot** du logiciel :

    fichier YAML ──[lecteur]──►  MODÈLE  ──[rendu_docx]──► Word
    GUI (plus tard) ◄──────────►  MODÈLE  ◄──[validateur] contrôles

Ce module ne dépend **ni de YAML, ni de Word, ni de Qt**. C'est ce qui permet
d'ajouter la GUI, un autre rendu ou la gestion documentaire sans toucher au
reste. Il ne doit importer que ``erreurs`` et la bibliothèque standard.

Conventions
-----------
- Classes ``dataclass`` mutables (la GUI devra pouvoir modifier un document
  en mémoire), sauf le contenu en ligne (``Segment``, ``Reference``), immuable
  car il est recalculé en bloc à chaque modification d'un texte.
- Chaque élément issu d'un fichier porte une ``position`` (fichier, ligne),
  utilisée uniquement pour les messages d'erreur. Elle est **exclue des
  comparaisons d'égalité** (``compare=False``) : deux documents au contenu
  identique sont égaux même si leurs lignes diffèrent. C'est indispensable
  pour tester l'aller-retour fichier → modèle → fichier.
- **Lien avec le fichier source** : les blocs, sections, étapes et lignes
  d'historique lus dans un fichier portent un champ ``source`` (un simple
  numéro). Il désigne le nœud YAML d'origine, conservé par le lecteur
  (``lecteur.SourceYaml``), et permet à l'écrivain de réécrire le fichier en
  ne touchant qu'aux parties modifiées, même après déplacement d'un élément.
  Un numéro plutôt qu'une référence directe : le modèle reste indépendant de
  YAML, et la copie d'un document (annulation) ne copie pas l'arbre YAML.
  Exclu des comparaisons, comme la position.
- **Partie opératoire** (D37) : ``Document.operatoire`` est une **séquence**
  d'étapes et d'en-têtes de groupe (``Groupe`` : chapitre, partie… selon le
  pack), comme les titres d'un document Word. Un groupe contient tout ce qui
  le suit jusqu'au prochain groupe de niveau égal ou supérieur. Avantages :
  déplacer une étape au-dessus d'un en-tête la fait changer de chapitre, et
  un groupe vide garde sa place. L'arbre (``Document.arbre_operatoire``) et
  les numéros (``Document.numeros``) en sont **déduits**, jamais stockés.
  ``Document.etapes`` est une vue en lecture seule (tuple) des seules
  étapes : la modifier passe par ``operatoire`` (``edition``).
- Ce module ne fait **aucun contrôle métier** (titre manquant, référence
  cassée…) : c'est le rôle de ``validateur.py``. Il fournit seulement les
  constantes et petites fonctions utiles à ces contrôles.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Union

from .erreurs import Position


# ---------------------------------------------------------------------------
# Règles sur les identifiants d'étape
# ---------------------------------------------------------------------------

#: Longueur maximale d'un identifiant d'étape.
#: Règle métier issue de Word : chaque étape devient un **signet** (cible des
#: renvois, décision D7). Word limite un nom de signet à 40 caractères. Le
#: rendu ajoutera un préfixe d'au plus 8 caractères (ex. « etape_ ») ; 32
#: caractères pour l'identifiant laissent cette marge.
LONGUEUR_MAX_IDENTIFIANT = 32

#: Forme autorisée d'un identifiant d'étape : minuscules sans accent, chiffres
#: et tirets simples, commençant par une lettre. Exemples valides :
#: « consignation », « demontage-carter », « etape-2b ».
#: Raisons : un nom de signet Word n'accepte que lettres, chiffres et « _ »
#: (le rendu convertira « - » en « _ ») ; et un identifiant simple se tape et
#: se relit facilement dans le fichier source.
MOTIF_IDENTIFIANT_ETAPE = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")

#: Forme autorisée d'une référence de document (réservée aux références
#: inter-documents, décision D8). Exemples : « PRO-012 », « MO_45.2 ».
#: Volontairement souple tant que la gestion documentaire n'existe pas.
MOTIF_REFERENCE_DOCUMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


#: Nom d'un pack (= nom de son dossier dans le dossier des packs, D35) :
#: lettres sans accent, chiffres, « - », « _ », « . », commençant par une
#: lettre ou un chiffre. Pas d'espace ni de séparateur de chemin : le nom
#: désigne un dossier et ne doit jamais sortir du dossier des packs.
MOTIF_NOM_PACK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def nom_pack_valide(nom: str) -> bool:
    """Indique si un texte peut être un nom de pack (``MOTIF_NOM_PACK``)."""
    return isinstance(nom, str) and MOTIF_NOM_PACK.fullmatch(nom) is not None


def identifiant_etape_valide(identifiant: str) -> bool:
    """Indique si un identifiant d'étape respecte la forme autorisée.

    Paramètres :
        identifiant : texte à tester.

    Retour :
        Vrai si l'identifiant correspond à ``MOTIF_IDENTIFIANT_ETAPE`` et ne
        dépasse pas ``LONGUEUR_MAX_IDENTIFIANT`` caractères.
    """
    return (
        len(identifiant) <= LONGUEUR_MAX_IDENTIFIANT
        and MOTIF_IDENTIFIANT_ETAPE.fullmatch(identifiant) is not None
    )


# ---------------------------------------------------------------------------
# Contenu en ligne d'un bloc : segments de texte et références
# ---------------------------------------------------------------------------

class Style(Enum):
    """Mise en forme de caractère autorisée dans un bloc (décision D6).

    Ce sont des styles **sémantiques** : le rendu les traduit en propriétés
    Word (gras, italique…), jamais en police, taille ou couleur.
    La valeur texte sert aux messages et au débogage.
    """

    GRAS = "gras"
    ITALIQUE = "italique"
    SOULIGNE = "souligné"
    EXPOSANT = "exposant"
    INDICE = "indice"


#: Ensemble de styles vide, partagé (évite de recréer un frozenset vide).
AUCUN_STYLE: frozenset[Style] = frozenset()


@dataclass(frozen=True)
class Segment:
    """Morceau de texte d'un bloc, avec une mise en forme uniforme.

    Un texte comme « Desserrer les **4 vis M8** » donne deux segments :
    « Desserrer les » sans style, puis « 4 vis M8 » en gras.

    Attributs :
        texte  : texte brut, sans balisage (les caractères échappés comme
                 ``\\*`` y sont déjà remplacés par ``*``).
        styles : ensemble des styles appliqués (vide = texte normal).
    """

    texte: str
    styles: frozenset[Style] = AUCUN_STYLE


@dataclass(frozen=True)
class Reference:
    """Renvoi vers une étape du document, ou vers un autre document.

    Syntaxe dans le source (décisions D7, D8, D50) :
        ``[[etape:demontage-carter]]`` → étape du même document ;
        ``[[doc:DOC012]]``             → **autre document**, entier (D50 : la
                                         référence vise le document, jamais
                                         une de ses étapes ni sa révision).

    Une référence interne vise un **identifiant** d'étape, jamais un numéro :
    le numéro affiché est calculé au rendu (renvoi Word, champ REF). Une
    référence externe est rendue par la seule référence du document cité.

    Forme ancienne ``[[doc:PRO-012#serrage]]`` (réservée par D8 avant D50) :
    encore lue, ``etape`` garde alors « serrage » pour que la réécriture
    fidèle (D26) n'efface rien ; le validateur avertit que cette partie est
    ignorée.

    Attributs :
        etape    : identifiant de l'étape visée ; "" pour une référence à un
                   autre document (ou partie « #… » de l'ancienne forme).
        document : référence du document visé ; ``None`` = document courant.
        styles   : mise en forme appliquée au texte du renvoi
                   (ex. renvoi écrit à l'intérieur d'un passage en gras).
        position : emplacement de la référence dans le source (messages).
    """

    etape: str
    document: str | None = None
    styles: frozenset[Style] = AUCUN_STYLE
    position: Position = field(default=Position(), compare=False)

    @property
    def est_externe(self) -> bool:
        """Vrai si la référence vise un autre document."""
        return self.document is not None


#: Élément du contenu en ligne d'un bloc.
ElementEnLigne = Union[Segment, Reference]


# ---------------------------------------------------------------------------
# Blocs, figures, étapes
# ---------------------------------------------------------------------------

#: Formes de liste d'un bloc (clé « liste: », D36) : chaque ligne du bloc
#: devient un élément de liste à puces ou numérotée (un seul niveau).
TYPES_LISTE = ("puces", "numeros")


@dataclass
class Bloc:
    """Bloc de texte typé à l'intérieur d'une étape.

    Le type (explication, remarque, attention, danger…) détermine le style
    Word utilisé. La liste des types autorisés est donnée par la structure du
    pack, pas par ce module : le validateur vérifie le type.

    Attributs :
        type_bloc    : nom du type, tel qu'écrit dans le source.
        contenu      : texte analysé (segments et références), produit par
                       ``balisage.analyser``.
        texte_source : texte tel qu'écrit dans le fichier, balisage compris.
                       Conservé pour les messages et pour réécrire le fichier
                       à l'identique tant que le bloc n'a pas été modifié.
        position     : emplacement du bloc dans le source.
        liste        : ``None`` (texte normal), ``"puces"`` ou ``"numeros"``
                       (``TYPES_LISTE``) : chaque ligne du texte est alors un
                       élément de liste (D36). Le texte, lui, ne change pas :
                       une ligne par élément, sans tiret ni numéro écrit.
    """

    type_bloc: str
    contenu: list[ElementEnLigne] = field(default_factory=list)
    texte_source: str = ""
    position: Position = field(default=Position(), compare=False)
    #: Numéro du nœud YAML d'origine (voir « Lien avec le fichier source »
    #: en tête du module) ; ``None`` pour un élément créé dans l'éditeur.
    source: int | None = field(default=None, compare=False, repr=False)
    # Ajouté en dernier : les positions des champs précédents (utilisées
    # par appel positionnel, ex. Bloc(type, contenu, texte, position)) ne
    # changent pas.
    liste: str | None = None

    def lignes(self) -> list[list[ElementEnLigne]]:
        """Contenu découpé aux retours à la ligne (un élément de liste par ligne).

        Les styles et références sont conservés ; une ligne vide donne une
        liste vide. Exemple : [« a\nb » gras] → [[« a » gras], [« b » gras]].
        """
        lignes: list[list[ElementEnLigne]] = [[]]
        for element in self.contenu:
            if isinstance(element, Reference):
                lignes[-1].append(element)
                continue
            morceaux = element.texte.split("\n")
            for i, morceau in enumerate(morceaux):
                if i > 0:
                    lignes.append([])
                if morceau:
                    lignes[-1].append(Segment(morceau, element.styles))
        return lignes

    @property
    def references(self) -> list[Reference]:
        """Liste des références contenues dans le bloc, dans l'ordre."""
        return [element for element in self.contenu if isinstance(element, Reference)]

    @property
    def est_vide(self) -> bool:
        """Vrai si le bloc ne contient ni texte visible ni référence.

        Un bloc qui ne contient que des espaces ou des retours à la ligne est
        considéré comme vide.
        """
        for element in self.contenu:
            if isinstance(element, Reference):
                return False
            if element.texte.strip():
                return False
        return True


@dataclass
class Figure:
    """Figure liée à une étape.

    Attributs :
        fichier  : chemin de l'image **relatif au dossier du document**
                   (ex. « images/carter.jpg »), tel qu'écrit dans le source.
                   La résolution en chemin absolu se fait avec
                   ``Document.chemin_figure``.
        titre    : légende de la figure (obligatoire ; contrôlé par le
                   validateur).
        position : emplacement de la figure dans le source.
    """

    fichier: str
    titre: str = ""
    position: Position = field(default=Position(), compare=False)


@dataclass
class Etape:
    """Étape numérotée du mode opératoire.

    Le **numéro** de l'étape n'est pas stocké : il découle de sa place dans
    ``Document.operatoire`` (et du mode de numérotation du pack) et est
    calculé à l'affichage et au rendu. On évite ainsi toute renumérotation
    manuelle quand une étape est insérée ou déplacée.

    Attributs :
        identifiant : identifiant stable, cible des références (voir
                      ``identifiant_etape_valide``).
        titre       : titre de l'étape.
        blocs       : blocs de texte, dans l'ordre d'affichage.
        figure      : figure liée, facultative.
        position    : emplacement de l'étape dans le source.
    """

    identifiant: str
    titre: str = ""
    blocs: list[Bloc] = field(default_factory=list)
    figure: Figure | None = None
    position: Position = field(default=Position(), compare=False)
    #: Numéro du nœud YAML d'origine (voir « Lien avec le fichier source »
    #: en tête du module) ; ``None`` pour un élément créé dans l'éditeur.
    source: int | None = field(default=None, compare=False, repr=False)

    @property
    def references(self) -> list[Reference]:
        """Toutes les références des blocs de l'étape, dans l'ordre."""
        return [reference for bloc in self.blocs for reference in bloc.references]


@dataclass
class Section:
    """Section hors étapes : matériel, outillage, EPI, prérequis…

    Forme **générique** (décision D17) : une section n'est qu'un identifiant,
    un titre facultatif et des blocs, comme une étape sans numéro ni figure.
    La liste des sections attendues, leur ordre dans le document et leur
    titre par défaut seront fixés par la **structure du pack** ; ce module
    n'en connaît aucune.

    Attributs :
        identifiant : nature de la section (ex. « materiel », « epi »), qui la
                      relie à la structure du pack. Même forme qu'un
                      identifiant d'étape (``identifiant_etape_valide``).
        titre       : titre affiché ; vide = titre par défaut du pack.
        blocs       : contenu, dans l'ordre d'affichage.
        position    : emplacement de la section dans le source.
    """

    identifiant: str
    titre: str = ""
    blocs: list[Bloc] = field(default_factory=list)
    position: Position = field(default=Position(), compare=False)
    #: Numéro du nœud YAML d'origine (voir « Lien avec le fichier source »
    #: en tête du module) ; ``None`` pour un élément créé dans l'éditeur.
    source: int | None = field(default=None, compare=False, repr=False)

    @property
    def references(self) -> list[Reference]:
        """Toutes les références des blocs de la section, dans l'ordre."""
        return [reference for bloc in self.blocs for reference in bloc.references]


#: Nombre maximal de niveaux de groupes au-dessus des étapes (D37) :
#: ex. Partie › Chapitre › Étape. Au-delà, l'arbre de l'éditeur et la
#: numérotation deviendraient difficiles à lire ; aucun besoin connu.
NIVEAUX_MAX = 2

#: Modes de numérotation des étapes (choisis par le pack, D37) :
#:   continue   : 1, 2, 3… sur tout le document ;
#:   par_niveau : numéro du groupe + rang dans le groupe : 1.1, 1.2, 2.1…
NUMEROTATIONS = ("continue", "par_niveau")


@dataclass
class Groupe:
    """En-tête de groupe de la partie opératoire : chapitre, partie… (D37).

    Le nom affiché (« Chapitre ») vient du pack, pas du document : le
    fichier n'écrit que « groupe: <titre> ». Le groupe contient les éléments
    qui le suivent dans ``Document.operatoire`` jusqu'au prochain groupe de
    niveau égal ou supérieur (voir l'en-tête du module).

    Attributs :
        niveau   : 1 (le plus haut, ex. chapitre) ou 2 (ex. sous-chapitre).
        titre    : titre du groupe.
        blocs    : texte d'introduction (explication, ATTENTION…), affiché
                   avant les étapes du groupe ; facultatif.
        position : emplacement du groupe dans le source.
    """

    niveau: int = 1
    titre: str = ""
    blocs: list[Bloc] = field(default_factory=list)
    position: Position = field(default=Position(), compare=False)
    source: int | None = field(default=None, compare=False, repr=False)

    @property
    def references(self) -> list[Reference]:
        """Toutes les références des blocs du groupe, dans l'ordre."""
        return [reference for bloc in self.blocs for reference in bloc.references]


#: Élément de la partie opératoire.
ElementOperatoire = Union[Etape, Groupe]


@dataclass
class Noeud:
    """Nœud de l'arbre de la partie opératoire (vue déduite, D37).

    Attributs :
        element : ``Etape`` ou ``Groupe``.
        enfants : contenu d'un groupe (vide pour une étape).
    """

    element: Any
    enfants: list["Noeud"] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Métadonnées et historique
# ---------------------------------------------------------------------------

@dataclass
class Metadonnees:
    """Métadonnées du document (référence, titre, révision, auteur…).

    Choix de conception : les métadonnées sont stockées dans un **dictionnaire
    libre** plutôt qu'en attributs fixes. La liste exacte des champs et ceux
    qui sont obligatoires sont fixés par la **structure du pack** (une
    entreprise peut exiger un « site » ou un « service »), et cette liste est
    encore une décision ouverte (ARCHITECTURE.md §11). Le validateur
    confrontera ce dictionnaire à la structure.

    Quelques champs sont utilisés par le logiciel lui-même ; ils ont des
    propriétés dédiées (``reference``, ``titre``, ``type_document``,
    ``revision``).

    Attributs :
        valeurs   : nom du champ → valeur (texte, date, nombre…).
        positions : nom du champ → emplacement dans le source.
        position  : emplacement de la section « metadonnees ».
    """

    valeurs: dict[str, Any] = field(default_factory=dict)
    positions: dict[str, Position] = field(default_factory=dict, compare=False)
    position: Position = field(default=Position(), compare=False)

    def obtenir(self, nom: str, defaut: Any = None) -> Any:
        """Retourne la valeur d'un champ, ou ``defaut`` s'il est absent."""
        return self.valeurs.get(nom, defaut)

    def position_de(self, nom: str) -> Position:
        """Retourne l'emplacement d'un champ ; à défaut, celui de la section.

        Pratique pour signaler un champ absent : on pointe alors la section
        « metadonnees » entière.
        """
        return self.positions.get(nom, self.position)

    # Champs utilisés directement par le logiciel -----------------------------

    @property
    def reference(self) -> str | None:
        """Référence du document (ex. « PRO-012 »), clé de la gestion documentaire."""
        valeur = self.valeurs.get("reference")
        return None if valeur is None else str(valeur)

    @property
    def titre(self) -> str | None:
        """Titre du document."""
        valeur = self.valeurs.get("titre")
        return None if valeur is None else str(valeur)

    @property
    def type_document(self) -> str | None:
        """Type de document (ex. « mode-operatoire ») ; désigne la structure du pack."""
        valeur = self.valeurs.get("type")
        return None if valeur is None else str(valeur)

    @property
    def revision(self) -> str | None:
        """Indice de révision courant (ex. « B »).

        Converti en texte : YAML lirait « 02 » comme le nombre 2 si l'auteur
        oublie les guillemets ; la règle exacte sur le format de révision est
        encore ouverte (ARCHITECTURE.md §11).
        """
        valeur = self.valeurs.get("revision")
        return None if valeur is None else str(valeur)


@dataclass
class Revision:
    """Ligne de l'historique des révisions.

    Attributs :
        indice   : indice de révision (ex. « A », « B »), en texte.
        date     : date de la révision, ou ``None`` si absente / illisible.
        auteur   : auteur de la révision.
        objet    : objet de la modification (ex. « Création »).
        position : emplacement de la ligne d'historique dans le source.
    """

    indice: str
    date: datetime.date | None = None
    auteur: str = ""
    objet: str = ""
    position: Position = field(default=Position(), compare=False)
    #: Numéro du nœud YAML d'origine (voir « Lien avec le fichier source »
    #: en tête du module) ; ``None`` pour un élément créé dans l'éditeur.
    source: int | None = field(default=None, compare=False, repr=False)


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------

@dataclass
class Document:
    """Mode opératoire complet, tel que compris par MOGen.

    Attributs :
        metadonnees  : métadonnées du document.
        historique   : révisions, dans l'ordre du fichier source.
        sections     : sections hors étapes (matériel, EPI…), dans l'ordre du
                       fichier. L'ordre d'affichage final sera celui de la
                       structure du pack.
        operatoire   : partie opératoire : séquence d'étapes et d'en-têtes de
                       groupe (D37), dans l'ordre d'affichage.
        introduction : blocs placés au tout début de la partie opératoire,
                       avant le premier groupe ou la première étape (D38) ;
                       clé « introduction: » du fichier.
        chemin_source: chemin du fichier ``*.mogen.yaml`` lu ; ``None`` pour un
                       document créé en mémoire (GUI, tests). Sert à retrouver
                       les images, rangées dans le même dossier (ARCHITECTURE §5).
        pack         : nom du pack du document (clé « pack: » en tête du
                       fichier, D35) ; ``None`` = pack par défaut de mogen.toml.
                       Fait partie du contenu : le changer est une modification.
        position_pack: position de la clé « pack: » (messages « pack introuvable »).
        titres_etapes_facultatifs : option du document (clé « options: »,
                       D39) : une étape peut n'avoir aucun titre ; elle est
                       alors titrée « Étape {numero} » (format du pack).
    """

    pack: str | None = None
    titres_etapes_facultatifs: bool = False
    metadonnees: Metadonnees = field(default_factory=Metadonnees)
    historique: list[Revision] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    operatoire: list[ElementOperatoire] = field(default_factory=list)
    introduction: list[Bloc] = field(default_factory=list)
    chemin_source: Path | None = field(default=None, compare=False)
    position_pack: Position = field(default=Position(), compare=False)

    # --- partie opératoire (D37) ------------------------------------------------

    @property
    def etapes(self) -> tuple[Etape, ...]:
        """Les étapes seules, dans l'ordre (vue en lecture seule).

        Un tuple, volontairement : une modification (``append``, ``pop``…)
        échoue au lieu d'être silencieusement perdue ; on modifie
        ``operatoire``.
        """
        return tuple(e for e in self.operatoire if isinstance(e, Etape))

    @property
    def groupes(self) -> tuple[Groupe, ...]:
        """Les en-têtes de groupe seuls, dans l'ordre (vue en lecture seule)."""
        return tuple(e for e in self.operatoire if isinstance(e, Groupe))

    def indice_operatoire(self, element: ElementOperatoire) -> int:
        """Place d'un élément dans ``operatoire`` (par identité, pas par égalité :
        deux étapes identiques restent distinctes).

        Exceptions :
            ValueError si l'élément n'est pas dans le document.
        """
        for indice, candidat in enumerate(self.operatoire):
            if candidat is element:
                return indice
        raise ValueError("élément absent de la partie opératoire")

    def etendue_groupe(self, groupe: Groupe) -> tuple[int, int]:
        """Tranche ``[debut, fin)`` de ``operatoire`` couverte par un groupe.

        ``debut`` est l'en-tête lui-même ; ``fin`` le premier élément suivant
        qui n'en fait plus partie (groupe de niveau égal ou supérieur, ou fin).
        """
        debut = self.indice_operatoire(groupe)
        fin = debut + 1
        while fin < len(self.operatoire):
            suivant = self.operatoire[fin]
            if isinstance(suivant, Groupe) and suivant.niveau <= groupe.niveau:
                break
            fin += 1
        return debut, fin

    def groupes_parents(self, element: ElementOperatoire) -> list[Groupe]:
        """Groupes contenant un élément, du plus haut au plus bas niveau."""
        indice = self.indice_operatoire(element)
        plafond = element.niveau if isinstance(element, Groupe) else NIVEAUX_MAX + 1
        parents: list[Groupe] = []
        for precedent in reversed(self.operatoire[:indice]):
            if isinstance(precedent, Groupe) and precedent.niveau < plafond:
                parents.insert(0, precedent)
                plafond = precedent.niveau
        return parents

    def arbre_operatoire(self) -> list[Noeud]:
        """Arbre déduit de la séquence : groupes avec leurs enfants.

        Un groupe de niveau 2 qui ne suit aucun groupe de niveau 1 est
        rattaché à la racine (erreur signalée par le validateur).
        """
        racine: list[Noeud] = []
        pile: list[tuple[int, Noeud]] = []  # (niveau, nœud de groupe ouvert)
        for element in self.operatoire:
            noeud = Noeud(element)
            if isinstance(element, Groupe):
                while pile and pile[-1][0] >= element.niveau:
                    pile.pop()
                (pile[-1][1].enfants if pile else racine).append(noeud)
                pile.append((element.niveau, noeud))
            else:
                (pile[-1][1].enfants if pile else racine).append(noeud)
        return racine

    def numeros(self, numerotation: str = "continue") -> dict[int, str]:
        """Numéro affiché de chaque étape et groupe : ``{id(élément): "2.3"}``.

        Groupes : niveau 1 numérotés 1, 2, 3… ; niveau 2 « 1.1 », « 1.2 »…
        (repart dans chaque groupe de niveau 1). Étapes :
        - ``continue``   : 1, 2, 3… sur tout le document ;
        - ``par_niveau`` : numéro du groupe qui la contient directement +
          rang dans ce groupe (« 2.3 », « 1.2.1 ») ; une étape hors groupe
          garde un simple rang (1, 2…).

        La clé est ``id(élément)`` : les éléments sont des objets mutables
        (non hachables) et deux étapes égales doivent rester distinctes.
        """
        numeros: dict[int, str] = {}
        compteurs_groupes = [0] * (NIVEAUX_MAX + 1)
        numero_groupe = {0: ""}         # niveau → numéro du groupe ouvert
        niveau_ouvert = 0               # niveau du groupe ouvert le plus bas
        rang_etape = 0                  # rang dans le groupe ouvert (par_niveau)
        total_etapes = 0
        for element in self.operatoire:
            if isinstance(element, Groupe):
                niveau = min(max(element.niveau, 1), NIVEAUX_MAX)
                compteurs_groupes[niveau] += 1
                for inferieur in range(niveau + 1, NIVEAUX_MAX + 1):
                    compteurs_groupes[inferieur] = 0
                parent = numero_groupe.get(niveau - 1, "")
                numero = f"{parent}.{compteurs_groupes[niveau]}" if parent else \
                    str(compteurs_groupes[niveau])
                numero_groupe[niveau] = numero
                for inferieur in range(niveau + 1, NIVEAUX_MAX + 1):
                    numero_groupe.pop(inferieur, None)
                niveau_ouvert = niveau
                rang_etape = 0
                numeros[id(element)] = numero
            else:
                total_etapes += 1
                rang_etape += 1
                if numerotation == "par_niveau" and niveau_ouvert:
                    numeros[id(element)] = f"{numero_groupe[niveau_ouvert]}.{rang_etape}"
                else:
                    numeros[id(element)] = str(total_etapes if numerotation != "par_niveau"
                                               else rang_etape)
        return numeros

    def numero_affiche(self, element: ElementOperatoire, numerotation: str = "continue") -> str:
        """Numéro affiché d'une étape ou d'un groupe (voir ``numeros``)."""
        return self.numeros(numerotation).get(id(element), "?")

    # --- chemins -----------------------------------------------------------------

    @property
    def dossier(self) -> Path | None:
        """Dossier du document (celui du fichier source), ou ``None``."""
        return None if self.chemin_source is None else self.chemin_source.parent

    def chemin_figure(self, figure: Figure) -> Path:
        """Résout le chemin d'une figure par rapport au dossier du document.

        Paramètres :
            figure : figure dont on veut le fichier.

        Retour :
            Chemin de l'image. Si le document n'a pas de dossier connu, le
            chemin est retourné tel qu'écrit (relatif au dossier courant).
            Aucune vérification d'existence n'est faite ici (rôle du validateur).
        """
        chemin = Path(figure.fichier)
        if chemin.is_absolute() or self.dossier is None:
            return chemin
        return self.dossier / chemin

    def etape_par_identifiant(self, identifiant: str) -> Etape | None:
        """Retourne la première étape portant cet identifiant, ou ``None``.

        Si l'identifiant est en double (erreur signalée par le validateur),
        la première occurrence est retournée.
        """
        for etape in self.etapes:
            if etape.identifiant == identifiant:
                return etape
        return None

    def numero_etape(self, identifiant: str) -> int | None:
        """Numéro d'affichage d'une étape (à partir de 1), ou ``None``.

        Ce numéro sert aux messages et aux aperçus. Dans le Word, le numéro
        affiché par un renvoi est recalculé par Word lui-même (champ REF).
        """
        for numero, etape in enumerate(self.etapes, start=1):
            if etape.identifiant == identifiant:
                return numero
        return None
