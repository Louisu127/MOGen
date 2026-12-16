"""
structure.py — Règles d'un type de document (« structure » d'un pack).

Rôle du module
--------------
Décrire, sous forme de données, ce qu'un type de document exige :
métadonnées obligatoires et facultatives, types de blocs autorisés, sections
hors étapes connues (avec leur ordre, leur titre par défaut et leur
caractère obligatoire), format de l'indice de révision.

Place dans l'architecture
-------------------------
    structure.yaml (pack) ──[pack.py]──► Structure ──► validateur, éditeur
                                                    └──► rendu_docx (titres
                                                         par défaut des sections)

``pack.py`` lit le ``structure.yaml`` d'un pack et produit cet objet.
``STRUCTURE_PAR_DEFAUT`` sert quand aucun pack n'est chargé (tests, pack
invalide au démarrage de l'éditeur) ; le pack « exemple » livré reprend
exactement les mêmes règles (vérifié par les tests). Ce module ne dépend
que de la bibliothèque standard.

Valeurs par défaut (décisions D22 à D24, ARCHITECTURE.md)
---------------------------------------------------------
- Métadonnées obligatoires : reference, titre, type, revision, auteur, date ;
  facultatives : verificateur, approbateur.
- Types de blocs : explication, remarque, attention, danger.
- Sections : materiel, outillage, epi, prerequis — toutes facultatives.
- Format de révision : lettres (A, B, C…), au choix du pack.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


# ---------------------------------------------------------------------------
# Format de l'indice de révision
# ---------------------------------------------------------------------------

class FormatRevision(Enum):
    """Format de l'indice de révision, choisi par le pack (décision D23).

    Valeurs :
        LETTRES : A, B, …, Z, puis AA, AB… (majuscules uniquement).
        NOMBRES : 01, 02, … (chiffres uniquement ; le nombre de zéros en
                  tête est libre, seul l'ordre numérique compte).
    """

    LETTRES = "lettres"
    NOMBRES = "nombres"

    @property
    def description(self) -> str:
        """Description pour les messages (« lettres majuscules : A, B, C… »)."""
        if self is FormatRevision.LETTRES:
            return "lettres majuscules (A, B, C…)"
        return "chiffres (01, 02, 03…)"

    def est_valide(self, indice: str) -> bool:
        """Indique si un indice respecte ce format."""
        motif = r"[A-Z]+" if self is FormatRevision.LETTRES else r"[0-9]+"
        return re.fullmatch(motif, indice) is not None

    def rang(self, indice: str) -> int:
        """Rang d'un indice valide, pour comparer l'ordre des révisions.

        Lettres : numérotation « à la manière des colonnes d'un tableur »
        (A = 1, Z = 26, AA = 27…), pour qu'après Z vienne AA et non une
        valeur inférieure.

        Exceptions :
            ValueError si l'indice n'est pas valide pour ce format.
        """
        if not self.est_valide(indice):
            raise ValueError(f"indice de révision invalide : {indice!r}")
        if self is FormatRevision.NOMBRES:
            return int(indice)
        rang = 0
        for lettre in indice:
            rang = rang * 26 + (ord(lettre) - ord("A") + 1)
        return rang


# ---------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DefinitionSection:
    """Section hors étapes connue d'une structure.

    Attributs :
        identifiant  : identifiant utilisé dans le fichier source (« epi »).
        titre_defaut : titre affiché quand la section n'en donne pas.
        obligatoire  : la section doit-elle figurer dans chaque document ?
    """

    identifiant: str
    titre_defaut: str
    obligatoire: bool = False


@dataclass(frozen=True)
class DefinitionNiveau:
    """Niveau de groupe de la partie opératoire (D37), ex. « Chapitre ».

    Attributs :
        nom : nom affiché dans l'éditeur et les messages (« Chapitre »,
              « Partie »). Le fichier du document ne l'écrit jamais
              (clé neutre « groupe: ») : changer de pack ne casse rien.
    """

    nom: str


@dataclass(frozen=True)
class Structure:
    """Règles d'un type de document.

    Attributs :
        nom                     : nom du type, comparé à la métadonnée
                                  « type » du document (ex. « mode-operatoire »).
        metadonnees_obligatoires: champs qui doivent être présents et non vides.
        metadonnees_facultatives: autres champs prévus ; tout champ hors de ces
                                  deux listes donne un avertissement (faute de
                                  frappe probable).
        types_blocs             : types de blocs autorisés (un style Word chacun).
        sections                : sections hors étapes connues, dans l'ordre où
                                  elles seront présentées dans le document.
        format_revision         : format de l'indice de révision.
        niveaux                 : niveaux de groupes de la partie opératoire,
                                  du plus haut au plus bas (0 à 2, D37) ;
                                  vide = étapes à plat.
        etapes_hors_groupe      : avec des niveaux, une étape peut-elle être
                                  hors d'un groupe du niveau le plus bas ?
        numerotation            : « continue » (1, 2, 3…) ou « par_niveau »
                                  (1.1, 1.2, 2.1…), voir ``modele.Document.numeros``.
    """

    nom: str
    metadonnees_obligatoires: tuple[str, ...]
    metadonnees_facultatives: tuple[str, ...] = ()
    types_blocs: tuple[str, ...] = ()
    sections: tuple[DefinitionSection, ...] = field(default=())
    format_revision: FormatRevision = FormatRevision.LETTRES
    niveaux: tuple[DefinitionNiveau, ...] = ()
    etapes_hors_groupe: bool = True
    numerotation: str = "continue"

    def nom_niveau(self, niveau: int) -> str:
        """Nom d'un niveau de groupe (« Chapitre »), ou « Groupe » s'il n'est pas prévu."""
        if 1 <= niveau <= len(self.niveaux):
            return self.niveaux[niveau - 1].nom
        return "Groupe"

    def section(self, identifiant: str) -> DefinitionSection | None:
        """Définition d'une section par son identifiant, ou ``None``."""
        for definition in self.sections:
            if definition.identifiant == identifiant:
                return definition
        return None

    @property
    def metadonnees_prevues(self) -> tuple[str, ...]:
        """Toutes les métadonnées prévues (obligatoires puis facultatives)."""
        return self.metadonnees_obligatoires + self.metadonnees_facultatives


#: Structure utilisée tant que les packs ne sont pas écrits (ARCHITECTURE §6).
STRUCTURE_PAR_DEFAUT = Structure(
    nom="mode-operatoire",
    metadonnees_obligatoires=("reference", "titre", "type", "revision", "auteur", "date"),
    metadonnees_facultatives=("verificateur", "approbateur"),
    types_blocs=("explication", "remarque", "attention", "danger"),
    sections=(
        DefinitionSection("materiel", "Matériel"),
        DefinitionSection("outillage", "Outillage"),
        DefinitionSection("epi", "Équipements de protection individuelle"),
        DefinitionSection("prerequis", "Prérequis"),
    ),
    format_revision=FormatRevision.LETTRES,
)
