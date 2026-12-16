"""
pack.py — Packs : charte (modèle Word) + structures (règles) des types de document.

Rôle du module
--------------
Un **pack** est un dossier (ARCHITECTURE §6) :

    packs/entreprise/
    ├── modele.docx                  apparence : styles, en-têtes, page de garde, cartouche
    ├── structure.yaml               type par défaut du pack : règles (métadonnées,
    │                                sections, types de blocs, révisions) et mise en page
    ├── structure-procedure.yaml     types supplémentaires (facultatifs, D57) : un
    ├── structure-plan-controle.yaml fichier **complet** par type, même forme
    └── …                            fichiers annexes éventuels (logo…)

Types de document (D57)
-----------------------
Un pack décrit un ou plusieurs **types de document**, qui partagent le même
modèle Word (la charte reste à un seul endroit). ``structure.yaml`` décrit
le type **par défaut** ; chaque ``structure-<nom>.yaml`` décrit le type
``<nom>`` (sa clé ``nom:`` doit valoir ``<nom>`` : on ne peut pas se tromper
de fichier). Les fichiers sont complets : aucune valeur n'est héritée d'un
autre fichier (choix de l'auteur : chaque fichier se lit seul).

Le type d'un document est sa **métadonnée « type »** (déjà présente avant
D57). ``Pack.pour_document`` donne le pack « vu » avec la structure et le
rendu de ce type : le reste du logiciel (validateur, rendu Word, éditeur)
continue de lire ``pack.structure`` et ``pack.rendu`` sans rien savoir des
types. Type absent ou vide : type par défaut (le validateur signale la
métadonnée obligatoire manquante). Type inconnu du pack : ``TypeInconnu``
(erreur du document ; ``pack_secours`` permet de continuer à valider avec le
type par défaut, comme pour un pack introuvable).

Ce module :
- lit les fichiers ``structure*.yaml`` et les transforme en objets :
  ``Structure`` (règles, utilisées par le validateur et l'éditeur) et
  ``ParametresRendu`` (styles Word et mise en page, utilisés par
  ``rendu_docx``), un couple par type (``TypeDocument``) ;
- signale chaque problème de ``structure.yaml`` avec sa ligne ;
- exporte un pack en archive .zip et importe une archive dans le dossier
  des packs.

La vérification du **modèle Word** (styles présents, champs, repère
``{{ corps }}``) est faite par ``rendu_docx.verifier_modele`` : tout ce qui
touche à Word est dans ce module-là. ``verifier_pack`` réunit les deux.

Place dans l'architecture
-------------------------
    config (mogen.toml) ──► dossier du pack ──► pack.charger_pack ──► Pack (tous les types)
        Pack.pour_document(document) ──► Pack du type du document
            .structure ──► validateur, éditeur
            .rendu     ──► rendu_docx

Dépend de ``structure``, ``erreurs`` et ``ruamel.yaml``. N'importe pas les
bibliothèques Word : lire un pack ne demande que ruamel.yaml (l'éditeur et
la commande ``verifier`` restent utilisables sans python-docx).

Conventions
-----------
- Les styles Word sont désignés par leur **nom** tel qu'affiché dans Word.
  Pour les styles prédéfinis, le nom français usuel est accepté et traduit
  (« Titre 1 » → « Heading 1 », « Légende » → « Caption ») : Word enregistre
  ces styles sous leur nom anglais quelle que soit la langue.
- Les formats de texte (titre d'étape, référence, légende) utilisent les
  repères ``{numero}`` et ``{titre}``, remplacés par simple substitution
  (pas de ``str.format`` : aucune autre syntaxe n'est interprétée).
"""

from __future__ import annotations

import datetime
import fnmatch
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from .erreurs import Diagnostics, ErreurConfiguration, Position
from .modele import (DISPOSITIONS_FIGURES, MOTIF_COULEUR, NIVEAUX_MAX, NUMEROTATIONS, Document,
                     TYPE_BLOC_SCHEMA, nom_pack_valide)
from .structure import DefinitionNiveau, DefinitionSection, FormatRevision, Structure
from .traduction import _

#: Nom des deux fichiers obligatoires d'un pack. ``structure.yaml`` décrit
#: le type de document par défaut du pack.
FICHIER_STRUCTURE = "structure.yaml"
FICHIER_MODELE = "modele.docx"

#: Fichiers des types supplémentaires (D57) : ``structure-<nom du type>.yaml``,
#: à la racine du pack (pas de sous-dossier, choix de l'auteur).
PREFIXE_FICHIER_TYPE = "structure-"
SUFFIXE_FICHIER_TYPE = ".yaml"

#: Forme d'un identifiant de section ou de type de bloc : comme les
#: identifiants d'étape (minuscules sans accent, chiffres, tirets).
MOTIF_IDENTIFIANT = re.compile(r"[a-z][a-z0-9-]*")

#: Nom de style Word prédéfini : nom français usuel → nom enregistré par Word.
STYLES_PREDEFINIS_FRANCAIS = {
    **{f"titre {n}": f"Heading {n}" for n in range(1, 10)},
    "titre": "Title",
    "sous-titre": "Subtitle",
    "légende": "Caption",
    "normal": "Normal",
    "paragraphe de liste": "List Paragraph",
    "sans interligne": "No Spacing",
    "citation": "Quote",
    "liste à puces": "List Bullet",
    "liste numérotée": "List Number",
}

#: Fichiers jamais mis dans une archive de pack (verrou Word, caches).
MOTIFS_EXCLUS_EXPORT = ("~$*", "*.tmp", "__pycache__", ".DS_Store", "Thumbs.db")


# ---------------------------------------------------------------------------
# Objets du pack
# ---------------------------------------------------------------------------

#: Palette du pack quand il n'en donne pas (D60, élargie en D66) : couleurs
#: sarcelle et anthracite, neutres, puis des couleurs vives de
#: tout le cercle des teintes, pour donner à un élément une couleur repérable
#: dans tout le document. Commune au texte des blocs et aux annotations.
PALETTE_PAR_DEFAUT = (
    "#0E7C86", "#263238",                                   # sarcelle, anthracite
    "#6B7280", "#FFFFFF",                                   # gris, blanc
    "#E53935", "#B71C1C", "#EC407A", "#D500F9", "#8E24AA",  # rouge, cramoisi, rose, magenta, violet
    "#3949AB", "#1E88E5", "#29B6F6", "#00ACC1", "#00BFA5",  # indigo, bleu, ciel, cyan, turquoise
    "#43A047", "#00C853", "#7CB342", "#827717",             # vert, vert vif, anis, olive
    "#FDD835", "#FFB300", "#FB8C00", "#6D4C41",             # jaune, ambre, orange vif, brun
)

#: Nombre maximal de couleurs d'une palette de pack (D66).
TAILLE_MAX_PALETTE = 32

#: Extensions acceptées pour la police des annotations (D60).
EXTENSIONS_POLICE = (".ttf", ".otf", ".ttc")


class DispositionFigure:
    """Place des figures par rapport au texte d'une étape (décisions D31, D58).

    Valeurs reprises de ``modele.DISPOSITIONS_FIGURES`` : une étape peut
    aussi choisir la sienne (clé « disposition_figures: » du document).
    """

    DESSOUS = DISPOSITIONS_FIGURES[0]  # « dessous » : sous les blocs, en rangées
    COTE = DISPOSITIONS_FIGURES[1]     # « cote » : blocs à gauche, figures à droite
    TOUTES = DISPOSITIONS_FIGURES


@dataclass(frozen=True)
class StyleBloc:
    """Rendu d'un type de bloc.

    Attributs :
        style   : style de paragraphe Word (encadré, couleur… définis dans
                  le modèle, jamais dans le code).
        prefixe : texte écrit en gras au début du bloc (« ATTENTION : »),
                  vide pour aucun. Un style Word ne peut pas ajouter de
                  texte : le mot-clé des encadrés vient donc d'ici.
    """

    style: str
    prefixe: str = ""


@dataclass(frozen=True)
class ParametresFigure:
    """Mise en page des figures.

    Attributs :
        disposition     : ``DispositionFigure.DESSOUS`` ou ``COTE``.
        largeur_max     : largeur maximale, en fraction de la largeur de texte
                          (dessous) ou de la colonne de la figure (côté).
        hauteur_max     : hauteur maximale, en fraction de la hauteur de texte
                          de la page (évite une image plus haute que la page).
        largeur_colonne : disposition côté : part de la largeur de texte
                          réservée à la figure.
        par_rangee      : disposition dessous, étape à **plusieurs** figures
                          (D58) : nombre de figures côte à côte sur une rangée
                          (1 à 4) ; au-delà, rangée suivante. Une figure seule
                          garde la mise en page d'avant D58.
        resolution      : points par pouce des images dans le Word, à leur
                          taille imprimée (D59) : une photo plus fine est
                          réduite au rendu (l'original reste intact) ; 0 =
                          jamais réduite. 72 à 600.
        palette         : couleurs proposées pour les annotations (D60),
                          « #RRGGBB », la première étant la couleur par
                          défaut ; la couleur reste libre dans l'éditeur.
        police          : fichier de police (.ttf, .otf, .ttc) du texte des
                          annotations, **relatif au dossier du pack** (choix
                          de l'auteur : la police vient du pack) ; vide = pas
                          de texte possible dans les annotations.
        style           : style du paragraphe contenant l'image.
        style_legende   : style de la légende.
        format_legende  : texte de la légende (repères {numero}, {titre}).
    """

    disposition: str = DispositionFigure.DESSOUS
    largeur_max: float = 0.8
    hauteur_max: float = 0.45
    largeur_colonne: float = 0.45
    style: str = "MOGen Figure"
    style_legende: str = "Caption"
    format_legende: str = "Figure {numero} – {titre}"
    # En dernier : les champs précédents gardent leur rang.
    par_rangee: int = 2
    resolution: int = 200
    palette: tuple[str, ...] = PALETTE_PAR_DEFAUT
    police: str = ""


@dataclass(frozen=True)
class RenduNiveau:
    """Rendu d'un niveau de groupe (D37).

    Attributs :
        format_titre : texte du titre (repères {numero}, {titre}).
        style_titre  : style de paragraphe Word du titre (le sommaire suit
                       les styles de titre : Titre 1, Titre 2…).
    """

    format_titre: str = "{numero}. {titre}"
    style_titre: str = "Heading 2"


@dataclass(frozen=True)
class ParametresRendu:
    """Réglages de mise en page lus dans la partie ``rendu`` de structure.yaml.

    Attributs :
        styles_blocs              : type de bloc → ``StyleBloc``.
        titre_partie_etapes       : titre placé avant la première étape
                                    (vide : aucun).
        style_titre_section       : style du titre des sections.
        style_titre_partie_etapes : style du titre placé avant les étapes.
        style_titre_etape         : style du titre de chaque étape.
        format_titre_etape        : texte du titre (repères {numero}, {titre}).
        format_titre_etape_sans_titre : titre d'une étape sans titre (option
                                    du document, D39) ; repère {numero}.
        format_reference          : texte d'une référence à une étape
                                    (repère {numero}, devenu un renvoi Word).
        format_date               : format des dates dans les champs du
                                    modèle (codes ``strftime`` : %d/%m/%Y).
        figure                    : ``ParametresFigure``.
        style_liste_puces         : style Word dont la **numérotation** (puce)
        style_liste_numeros         et le retrait servent aux blocs en liste
                                    (D36) ; le style de paragraphe reste celui
                                    du type de bloc (encadré conservé).
        style_reference_document  : **style de caractère** Word des références
                                    à un autre document (D50, « DOC012 »).
                                    Absent du modèle : avertissement, la
                                    référence est écrite sans ce style.
    """

    styles_blocs: dict[str, StyleBloc] = field(default_factory=dict)
    titre_partie_etapes: str = "Mode opératoire"
    style_titre_section: str = "Heading 1"
    style_titre_partie_etapes: str = "Heading 1"
    style_titre_etape: str = "Heading 2"
    format_titre_etape: str = "Étape {numero} – {titre}"
    format_titre_etape_sans_titre: str = "Étape {numero}"
    format_reference: str = "étape {numero}"
    format_date: str = "%d/%m/%Y"
    figure: ParametresFigure = field(default_factory=ParametresFigure)

    @property
    def palette(self) -> tuple[str, ...]:
        """Palette commune du pack (D66) : texte des blocs et annotations."""
        return self.figure.palette
    style_liste_puces: str = "List Bullet"
    style_liste_numeros: str = "List Number"
    style_reference_document: str = "MOGen Référence"
    niveaux: tuple[RenduNiveau, ...] = ()

    def styles_listes(self) -> dict[str, str]:
        """Forme de liste (``modele.TYPES_LISTE``) → style Word portant sa numérotation.

        Ces styles ne sont pas dans ``styles_requis`` : un modèle sans eux
        reste utilisable tant qu'aucun document n'a de bloc en liste
        (``rendu_docx.verifier_modele`` le signale par un avertissement).
        """
        return {"puces": self.style_liste_puces, "numeros": self.style_liste_numeros}

    def styles_requis(self) -> list[tuple[str, str]]:
        """Styles que le modèle Word doit contenir : liste (style, usage)."""
        requis = [(s.style, _("bloc « {type_bloc} »").format(type_bloc=t)) for t, s in self.styles_blocs.items()]
        requis.append((self.style_titre_section, _("titre de section")))
        if self.titre_partie_etapes:
            requis.append((self.style_titre_partie_etapes, _("titre avant les étapes")))
        requis.append((self.style_titre_etape, _("titre d'étape")))
        for numero, niveau in enumerate(self.niveaux, start=1):
            requis.append((niveau.style_titre, _("titre de groupe de niveau {numero}").format(
                                                   numero=numero)))
        requis.append((self.figure.style, "figure"))
        requis.append((self.figure.style_legende, _("légende de figure")))
        return requis


@dataclass(frozen=True)
class TypeDocument:
    """Un type de document d'un pack (D57) : règles et mise en page.

    Attributs :
        structure : règles (``structure.nom`` = nom du type, valeur de la
                    métadonnée « type » des documents).
        rendu     : réglages de mise en page.
        fichier   : nom du fichier lu (« structure-procedure.yaml »), pour
                    les messages.
    """

    structure: Structure
    rendu: ParametresRendu
    fichier: str = FICHIER_STRUCTURE

    @property
    def nom(self) -> str:
        """Nom du type (« procedure »)."""
        return self.structure.nom


class TypeInconnu(ErreurConfiguration):
    """Le type d'un document (métadonnée « type ») n'est pas prévu par son pack.

    C'est une erreur **du document** (le pack est correct) : elle est
    affichée avec ses autres diagnostics et empêche la génération.

    Attributs :
        pack_secours : le pack vu avec son type par défaut, pour continuer à
                       valider le document (l'éditeur reste utilisable et
                       l'utilisateur peut corriger le type).
    """

    def __init__(self, message: str, position: Position, pack_secours: "Pack") -> None:
        super().__init__(message, position)
        self.pack_secours = pack_secours


@dataclass(frozen=True)
class Pack:
    """Pack chargé, **vu avec l'un de ses types** de document.

    ``structure`` et ``rendu`` sont ceux du type courant : celui par défaut
    (``structure.yaml``) pour le pack tel que ``charger_pack`` le retourne,
    celui d'un document après ``pour_document``. Tout le reste du logiciel
    ne lit que ces deux attributs.

    Attributs :
        dossier   : dossier du pack.
        structure : règles du type courant.
        rendu     : réglages de mise en page du type courant.
        types     : tous les types du pack, celui par défaut en premier
                    (D57). Vide pour un pack construit à la main (tests) :
                    le pack n'a alors que le type courant.
    """

    dossier: Path
    structure: Structure
    rendu: ParametresRendu
    types: tuple[TypeDocument, ...] = ()

    @property
    def tous_les_types(self) -> tuple[TypeDocument, ...]:
        """Types du pack, celui par défaut en premier (au moins un)."""
        return self.types or (TypeDocument(self.structure, self.rendu),)

    @property
    def type_defaut(self) -> TypeDocument:
        """Type par défaut du pack (``structure.yaml``)."""
        return self.tous_les_types[0]

    def noms_types(self) -> list[str]:
        """Noms des types, celui par défaut en premier (ordre des listes de l'éditeur)."""
        return [t.nom for t in self.tous_les_types]

    def type_nomme(self, nom: str | None) -> TypeDocument | None:
        """Type de ce nom, ou ``None`` s'il n'existe pas dans le pack."""
        for type_document in self.tous_les_types:
            if type_document.nom == nom:
                return type_document
        return None

    def chemin_police(self) -> Path | None:
        """Fichier de police des annotations du type courant (D60), ou ``None``."""
        police = self.rendu.figure.police
        return self.dossier / police if police else None

    def pour_type(self, nom: str | None) -> "Pack":
        """Le pack vu avec le type ``nom`` (``None`` : type par défaut).

        Exceptions :
            KeyError : type absent du pack (``pour_document`` donne un message
            pour l'utilisateur ; ceci sert au code qui a déjà vérifié).
        """
        type_document = self.type_defaut if nom is None else self.type_nomme(nom)
        if type_document is None:
            raise KeyError(nom)
        return replace(self, structure=type_document.structure, rendu=type_document.rendu,
                       types=self.tous_les_types)

    def pour_document(self, document: Document) -> "Pack":
        """Le pack vu avec le type du document (métadonnée « type », D57).

        Règles :
        - pack à **un seul type** (pas de ``structure-<nom>.yaml``) : ce type,
          quelle que soit la métadonnée — comportement d'avant D57, pour que
          les packs et documents existants ne changent pas ; une valeur
          différente donne l'avertissement du validateur ;
        - type absent ou vide : type par défaut (la métadonnée obligatoire
          manquante est signalée par le validateur, pas ici) ;
        - type prévu par le pack : ce type ;
        - autre valeur : ``TypeInconnu``, avec la ligne de la métadonnée et
          la liste des types du pack.

        Exceptions :
            TypeInconnu : type non prévu par le pack.
        """
        valeur = document.metadonnees.type_document
        nom = valeur.strip() if valeur is not None else ""
        if not nom or len(self.tous_les_types) == 1:
            return self.pour_type(None)
        if self.type_nomme(nom) is None:
            possibles = ", ".join(f"{t.nom} ({t.structure.libelle})" for t in self.tous_les_types)
            raise TypeInconnu(
                _("type de document « {nom} » inconnu du pack « {pack} » ; types possibles : "
                  "{possibles}. Corrigez la métadonnée « type ».").format(
                    nom=nom, pack=self.nom, possibles=possibles),
                document.metadonnees.position_de("type"), self.pour_type(None))
        return self.pour_type(nom)

    @property
    def nom(self) -> str:
        """Nom du pack (nom de son dossier)."""
        return self.dossier.name

    @property
    def chemin_modele(self) -> Path:
        """Modèle Word du pack."""
        return self.dossier / FICHIER_MODELE


def nom_style_word(nom: str) -> str:
    """Nom sous lequel Word enregistre un style (« Titre 1 » → « Heading 1 »)."""
    return STYLES_PREDEFINIS_FRANCAIS.get(nom.strip().lower(), nom.strip())


def remplir_format(modele: str, numero: str | int, titre: str = "") -> str:
    """Remplace {numero} et {titre} dans un format de texte du pack."""
    return modele.replace("{numero}", str(numero)).replace("{titre}", titre)


def decouper_format(modele: str, titre: str = "") -> tuple[str, str]:
    """Texte avant et après {numero}, {titre} remplacé.

    Le rendu place le numéro à part (dans un signet ou un champ Word) : il
    a besoin du texte qui l'entoure. Le format a été vérifié au chargement
    (un seul {numero}).
    """
    avant, _separateur, apres = modele.partition("{numero}")
    return avant.replace("{titre}", titre), apres.replace("{titre}", titre)


# ---------------------------------------------------------------------------
# Lecture de structure.yaml
# ---------------------------------------------------------------------------

def fichiers_structure(dossier: Path) -> list[Path]:
    """Fichiers de structure d'un pack : ``structure.yaml`` puis les
    ``structure-<nom>.yaml``, triés par nom (D57).

    ``structure.yaml`` n'est pas vérifié ici (``charger_pack`` signale son
    absence) ; il est en tête de liste s'il existe.
    """
    dossier = Path(dossier)
    principal = [dossier / FICHIER_STRUCTURE] if (dossier / FICHIER_STRUCTURE).is_file() else []
    autres = sorted((p for p in dossier.glob(f"{PREFIXE_FICHIER_TYPE}*{SUFFIXE_FICHIER_TYPE}")
                     if p.is_file()), key=lambda p: p.name.lower())
    return principal + autres


def charger_pack(dossier: Path) -> Pack:
    """Lit le pack d'un dossier : ``structure.yaml`` et les types supplémentaires.

    Le modèle Word n'est pas ouvert ici (voir ``rendu_docx.verifier_modele``).

    Paramètres :
        dossier : dossier du pack.

    Retour :
        Le ``Pack``, vu avec son type par défaut.

    Exceptions :
        ErreurConfiguration : dossier ou structure.yaml absent, YAML invalide,
        règle non respectée, fichier de type mal nommé ou type en double ;
        **tous** les problèmes de **tous** les fichiers sont donnés d'un coup,
        avec fichier et ligne.
    """
    dossier = Path(dossier)
    if not dossier.is_dir():
        raise ErreurConfiguration(_("pack introuvable : le dossier « {dossier} » n'existe pas.").format(
                                      dossier=dossier))
    if not (dossier / FICHIER_STRUCTURE).is_file():
        raise ErreurConfiguration(_("fichier absent : le pack doit contenir {fichier}.").format(
                                      fichier=FICHIER_STRUCTURE),
                                  Position(f"{dossier.name}/{FICHIER_STRUCTURE}"))
    diagnostics = Diagnostics()
    types: list[TypeDocument] = []
    for chemin in fichiers_structure(dossier):
        nom_affiche = f"{dossier.name}/{chemin.name}"
        supplementaire = chemin.name != FICHIER_STRUCTURE
        try:
            texte = chemin.read_text(encoding="utf-8-sig")
            structure, rendu = lire_structure(texte, nom_affiche, supplementaire)
        except (OSError, UnicodeDecodeError) as erreur:
            diagnostics.erreur(_("lecture impossible ({erreur}).").format(erreur=erreur), Position(nom_affiche))
            continue
        except ErreurConfiguration as erreur:
            diagnostics.etendre(erreur.diagnostics)
            continue
        if supplementaire:
            # Le nom du fichier doit dire le type qu'il contient : un fichier
            # copié puis oublié (« structure-procedure.yaml » qui dit encore
            # « nom: mode-operatoire ») serait sinon un doublon silencieux.
            attendu = chemin.name[len(PREFIXE_FICHIER_TYPE):-len(SUFFIXE_FICHIER_TYPE)]
            if structure.nom != attendu:
                diagnostics.erreur(
                    _("le fichier {fichier} doit décrire le type « {attendu} » (clé « nom: "
                      "{attendu} ») ; il contient « nom: {nom} ». Renommez le fichier ou "
                      "corrigez la clé.").format(
                        fichier=chemin.name, attendu=attendu, nom=structure.nom), Position(nom_affiche, 1))
                continue
        deja = next((t for t in types if t.nom == structure.nom), None)
        if deja is not None:
            diagnostics.erreur(_("type « {nom} » décrit deux fois ({premier} et {second}).").format(
                                   nom=structure.nom, premier=deja.fichier, second=chemin.name), Position(nom_affiche, 1))
            continue
        police = rendu.figure.police
        if police and not (dossier / police).is_file():
            diagnostics.erreur(_("police des annotations introuvable : « {police} » (chemin "
                                 "relatif au dossier du pack).").format(police=police), Position(nom_affiche))
            continue
        types.append(TypeDocument(structure, rendu, chemin.name))
    if diagnostics.contient_erreurs or not types:
        raise ErreurConfiguration(diagnostics)
    return Pack(dossier=dossier, structure=types[0].structure, rendu=types[0].rendu,
                types=tuple(types))


def lire_structure(texte: str, nom_fichier: str = FICHIER_STRUCTURE,
                   type_supplementaire: bool = False) -> tuple[Structure, ParametresRendu]:
    """Analyse le texte d'un structure.yaml (ou d'un structure-<nom>.yaml).

    Paramètres :
        texte               : contenu du fichier.
        nom_fichier         : nom affiché dans les messages.
        type_supplementaire : fichier ``structure-<nom>.yaml`` (D57) : la clé
                              ``libelle`` y est obligatoire (son défaut,
                              « Mode opératoire », serait faux pour un autre
                              type) et ``nom`` doit être un identifiant
                              (il forme le nom du fichier).

    Retour :
        (Structure, ParametresRendu).

    Exceptions :
        ErreurConfiguration avec **tous** les problèmes trouvés.
    """
    from ruamel.yaml import YAML
    from ruamel.yaml.error import YAMLError

    try:
        donnees = YAML(typ="rt").load(texte)
    except YAMLError as erreur:
        marque = getattr(erreur, "problem_mark", None)
        ligne = marque.line + 1 if marque is not None else None
        probleme = getattr(erreur, "problem", None) or str(erreur)
        raise ErreurConfiguration(_("YAML invalide : {probleme}.").format(probleme=probleme),
                                  Position(nom_fichier, ligne)) from erreur
    lecture = _LectureStructure(nom_fichier, type_supplementaire)
    resultat = lecture.lire(donnees)
    if lecture.diagnostics.contient_erreurs:
        raise ErreurConfiguration(lecture.diagnostics)
    return resultat


class _LectureStructure:
    """Lecture commentée de structure.yaml, avec diagnostics positionnés.

    Chaque méthode ``_xxx`` lit une valeur et signale (sans s'arrêter) ce
    qui ne va pas, pour que l'utilisateur voie tous les problèmes d'un coup.
    """

    #: Clés autorisées à chaque niveau.
    CLES_RACINE = {"nom", "libelle", "metadonnees", "revision", "sections", "types_blocs",
                   "rendu", "operatoire"}
    CLES_OPERATOIRE = {"niveaux", "etapes_hors_groupe", "numerotation", "element"}
    CLES_NIVEAU = {"nom", "format_titre", "style_titre"}
    CLES_METADONNEES = {"obligatoires", "facultatives"}
    CLES_SECTION = {"id", "titre", "obligatoire", "references"}
    CLES_TYPE_BLOC = {"style", "prefixe"}
    CLES_RENDU = {"titre_partie_etapes", "style_titre_section", "style_titre_partie_etapes",
                  "style_titre_etape", "format_titre_etape", "format_titre_etape_sans_titre",
                  "format_reference",
                  "format_date", "figure", "style_liste_puces", "style_liste_numeros",
                  "style_reference_document", "palette"}
    CLES_FIGURE = {"disposition", "largeur_max", "hauteur_max", "largeur_colonne",
                   "style", "style_legende", "format_legende", "par_rangee", "resolution",
                   "palette", "police"}

    def __init__(self, nom_fichier: str, type_supplementaire: bool = False) -> None:
        self.nom_fichier = nom_fichier
        self.type_supplementaire = type_supplementaire
        self.diagnostics = Diagnostics()

    # --- outils -----------------------------------------------------------------

    def _pos(self, noeud, cle=None) -> Position:
        """Position d'un nœud ruamel (ou d'une de ses clés), lignes à partir de 1."""
        try:
            if cle is not None:
                ligne, colonne = noeud.lc.key(cle)
            else:
                ligne, colonne = noeud.lc.line, noeud.lc.col
            return Position(self.nom_fichier, ligne + 1, colonne + 1)
        except (AttributeError, KeyError, TypeError):
            return Position(self.nom_fichier)

    def _erreur(self, message: str, position: Position) -> None:
        self.diagnostics.erreur(message, position)

    def _dictionnaire(self, valeur, quoi: str, position: Position) -> dict | None:
        if not isinstance(valeur, dict):
            self._erreur(_("{quoi} doit être une liste de « clé: valeur » écrite en retrait.").format(
                             quoi=quoi),
                         position)
            return None
        return valeur

    def _cles_connues(self, noeud: dict, autorisees: set[str], ou: str) -> None:
        for cle in noeud:
            if cle not in autorisees:
                self._erreur(_("clé inconnue « {cle} » {ou} ; clés possibles : {autorisees}.").format(
                                 cle=cle, ou=ou, autorisees=', '.join(sorted(autorisees))), self._pos(noeud, cle))

    def _texte(self, noeud: dict, cle: str, defaut: str | None, ou: str,
               vide_permis: bool = False) -> str | None:
        """Texte d'une clé ; ``defaut`` si absente (``None`` = obligatoire)."""
        if cle not in noeud:
            if defaut is None:
                self._erreur(_("clé « {cle} » obligatoire {ou}.").format(cle=cle, ou=ou), self._pos(noeud))
            return defaut
        valeur = noeud[cle]
        if valeur is None and vide_permis:
            return ""
        if not isinstance(valeur, str) or (not vide_permis and not valeur.strip()):
            message = (_("« {cle} » {ou} doit être un texte.") if vide_permis
                       else _("« {cle} » {ou} doit être un texte non vide."))
            self._erreur(message.format(cle=cle, ou=ou), self._pos(noeud, cle))
            return defaut
        return valeur.strip() if not vide_permis else valeur

    def _liste_noms(self, noeud: dict, cle: str, ou: str) -> tuple[str, ...]:
        valeur = noeud.get(cle, [])
        if valeur is None:
            return ()
        if not isinstance(valeur, list) or not all(isinstance(v, str) for v in valeur):
            self._erreur(_("« {cle} » {ou} doit être une liste de noms, ex. [reference, titre].").format(
                             cle=cle, ou=ou),
                         self._pos(noeud, cle))
            return ()
        return tuple(v.strip() for v in valeur)

    def _fraction(self, noeud: dict, cle: str, defaut: float, minimum: float,
                  maximum: float) -> float:
        if cle not in noeud:
            return defaut
        valeur = noeud[cle]
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) \
                or not minimum <= valeur <= maximum:
            self._erreur(_("« {cle} » doit être un nombre entre {minimum} et {maximum} (fraction "
                           ": 0.5 = moitié), lu « {valeur} ».").format(
                             cle=cle, minimum=minimum, maximum=maximum, valeur=valeur), self._pos(noeud, cle))
            return defaut
        return float(valeur)

    def _entier(self, noeud: dict, cle: str, defaut: int, minimum: int, maximum: int) -> int:
        """Nombre entier entre ``minimum`` et ``maximum`` (sinon erreur et défaut)."""
        if cle not in noeud:
            return defaut
        valeur = noeud[cle]
        if isinstance(valeur, bool) or not isinstance(valeur, int) \
                or not minimum <= valeur <= maximum:
            self._erreur(_("« {cle} » doit être un nombre entier de {minimum} à {maximum}, lu « "
                           "{valeur} ».").format(
                             cle=cle, minimum=minimum, maximum=maximum, valeur=valeur), self._pos(noeud, cle))
            return defaut
        return valeur

    def _format(self, noeud: dict, cle: str, defaut: str, titre_permis: bool) -> str:
        """Format de texte avec repères : {numero} une fois, {titre} au plus une fois."""
        valeur = self._texte(noeud, cle, defaut, _("dans « rendu »"))
        reperes = re.findall(r"\{[^{}]*\}", valeur)
        permis = {"{numero}", "{titre}"} if titre_permis else {"{numero}"}
        inconnus = [r for r in reperes if r not in permis]
        if inconnus or reperes.count("{numero}") != 1 or reperes.count("{titre}") > 1:
            self._erreur(
                (_("« {cle} » doit contenir une fois {{numero}} et au plus une fois {{titre}}, "
                   "sans autre repère entre accolades ; lu « {valeur} ».") if titre_permis
                 else _("« {cle} » doit contenir une fois {{numero}}, sans autre repère entre "
                        "accolades ; lu « {valeur} ».")).format(cle=cle, valeur=valeur),
                self._pos(noeud, cle))
            return defaut
        return valeur

    # --- lecture ------------------------------------------------------------------

    def lire(self, racine) -> tuple[Structure, ParametresRendu]:
        """Lit tout le fichier ; voir ``lire_structure``."""
        if not isinstance(racine, dict):
            self._erreur(_("le fichier doit commencer par des clés « nom: », « metadonnees: »…"),
                         Position(self.nom_fichier, 1))
            return Structure(nom="?", metadonnees_obligatoires=()), ParametresRendu()
        self._cles_connues(racine, self.CLES_RACINE, _("à la racine"))

        nom = self._texte(racine, "nom", None, _("à la racine")) or "?"
        if self.type_supplementaire and nom != "?" and not MOTIF_IDENTIFIANT.fullmatch(nom):
            self._erreur(_("nom de type « {nom} » invalide : minuscules sans accent, chiffres et "
                           "tirets, commençant par une lettre (ex. plan-controle).").format(
                             nom=nom),
                         self._pos(racine, "nom"))
        # Nom affiché du type (D57). Obligatoire dans un fichier de type
        # supplémentaire ; dans structure.yaml, défaut d'avant D57.
        libelle_defaut = None if self.type_supplementaire else Structure.libelle
        libelle = self._texte(racine, "libelle", libelle_defaut, _("à la racine")) \
            or Structure.libelle

        obligatoires, facultatives = (), ()
        if "metadonnees" not in racine:
            self._erreur(_("clé « metadonnees » obligatoire (avec « obligatoires: [...] »)."),
                         self._pos(racine))
        else:
            meta = self._dictionnaire(racine["metadonnees"], _("« metadonnees »"),
                                      self._pos(racine, "metadonnees"))
            if meta is not None:
                self._cles_connues(meta, self.CLES_METADONNEES, _("dans « metadonnees »"))
                obligatoires = self._liste_noms(meta, "obligatoires", _("dans « metadonnees »"))
                facultatives = self._liste_noms(meta, "facultatives", _("dans « metadonnees »"))
                tous = obligatoires + facultatives
                for nom_meta in sorted({n for n in tous if tous.count(n) > 1}):
                    self._erreur(_("métadonnée « {nom_meta} » citée plusieurs fois.").format(
                                     nom_meta=nom_meta),
                                 self._pos(racine, "metadonnees"))

        format_revision = FormatRevision.LETTRES
        if "revision" in racine:
            valeur = racine["revision"]
            valeurs = [f.value for f in FormatRevision]
            if valeur not in valeurs:
                self._erreur(_("« revision » doit valoir {valeurs} ; lu « {valeur} ».").format(
                                 valeurs=_(" ou ").join(valeurs), valeur=valeur),
                             self._pos(racine, "revision"))
            else:
                format_revision = FormatRevision(valeur)

        sections = self._lire_sections(racine)
        styles_blocs = self._lire_types_blocs(racine)
        niveaux, rendus_niveaux, hors_groupe, numerotation, element = \
            self._lire_operatoire(racine)
        rendu = self._lire_rendu(racine, styles_blocs, element)
        rendu = replace(rendu, niveaux=rendus_niveaux)

        structure = Structure(
            nom=nom,
            metadonnees_obligatoires=obligatoires,
            metadonnees_facultatives=facultatives,
            types_blocs=tuple(styles_blocs),
            sections=sections,
            format_revision=format_revision,
            niveaux=niveaux,
            etapes_hors_groupe=hors_groupe,
            numerotation=numerotation,
            libelle=libelle,
            nom_element=element,
        )
        return structure, rendu

    def _lire_operatoire(self, racine: dict):
        """Partie « operatoire » : niveaux de groupes, étapes hors groupe, numérotation (D37).

        Retour :
            (niveaux de la structure, rendus des niveaux, étapes hors groupe
            permises, numérotation, nom de l'élément). Absente : étapes à
            plat, comme avant, nommées « Étape ».
        """
        element_defaut = Structure.nom_element
        if "operatoire" not in racine or racine["operatoire"] is None:
            return (), (), True, "continue", element_defaut
        noeud = self._dictionnaire(racine["operatoire"], _("« operatoire »"),
                                   self._pos(racine, "operatoire"))
        if noeud is None:
            return (), (), True, "continue", element_defaut
        self._cles_connues(noeud, self.CLES_OPERATOIRE, _("dans « operatoire »"))
        # Nom de l'élément de la partie opératoire (D57) : « Tâche »,
        # « Contrôle »… Affichage seulement (le fichier garde « etapes: »).
        element = self._texte(noeud, "element", element_defaut, _("dans « operatoire »"))

        niveaux: list[DefinitionNiveau] = []
        rendus: list[RenduNiveau] = []
        liste = noeud.get("niveaux", []) or []
        if not isinstance(liste, list):
            self._erreur(_("« niveaux » doit être une liste d'éléments « - nom: … »."),
                         self._pos(noeud, "niveaux"))
            liste = []
        if len(liste) > NIVEAUX_MAX:
            self._erreur(_("au plus {maximum} niveaux de groupes au-dessus des étapes "
                           "({nombre} définis).").format(
                             maximum=NIVEAUX_MAX, nombre=len(liste)), self._pos(noeud, "niveaux"))
            liste = liste[:NIVEAUX_MAX]
        # « niveau_lu » et non « element » : ce nom désigne déjà le nom de
        # l'élément (« Tâche ») retourné plus bas ; le réutiliser ici le
        # remplaçait par la définition du dernier niveau (défaut corrigé en D62).
        for numero, niveau_lu in enumerate(liste, start=1):
            position = (self._pos(niveau_lu) if hasattr(niveau_lu, "lc")
                        else self._pos(noeud, "niveaux"))
            definition = self._dictionnaire(niveau_lu, _("chaque niveau"), position)
            if definition is None:
                continue
            ou = _("dans le niveau {numero}").format(numero=numero)
            self._cles_connues(definition, self.CLES_NIVEAU, ou)
            nom = self._texte(definition, "nom", None, ou) or f"Niveau {numero}"
            defaut = RenduNiveau(style_titre=f"Heading {numero + 1}")
            niveaux.append(DefinitionNiveau(nom))
            rendus.append(RenduNiveau(
                format_titre=self._format(definition, "format_titre", defaut.format_titre,
                                          titre_permis=True),
                style_titre=nom_style_word(self._texte(definition, "style_titre",
                                                       defaut.style_titre, ou)),
            ))

        hors_groupe = noeud.get("etapes_hors_groupe", not niveaux)
        if not isinstance(hors_groupe, bool):
            self._erreur(_("« etapes_hors_groupe » doit valoir true ou false."),
                         self._pos(noeud, "etapes_hors_groupe"))
            hors_groupe = False
        numerotation = noeud.get("numerotation", "continue")
        if numerotation not in NUMEROTATIONS:
            self._erreur(_("« numerotation » doit valoir {possibles} ; lu « {numerotation} ».").format(
                             possibles=_(" ou ").join(NUMEROTATIONS), numerotation=numerotation), self._pos(noeud, "numerotation"))
            numerotation = "continue"
        return tuple(niveaux), tuple(rendus), hors_groupe, numerotation, element

    def _lire_sections(self, racine: dict) -> tuple[DefinitionSection, ...]:
        valeur = racine.get("sections", [])
        if valeur is None:
            return ()
        if not isinstance(valeur, list):
            self._erreur(_("« sections » doit être une liste d'éléments « - id: … »."),
                         self._pos(racine, "sections"))
            return ()
        sections: list[DefinitionSection] = []
        for element in valeur:
            position = self._pos(element) if hasattr(element, "lc") else self._pos(racine, "sections")
            noeud = self._dictionnaire(element, _("chaque section"), position)
            if noeud is None:
                continue
            self._cles_connues(noeud, self.CLES_SECTION, _("dans une section"))
            identifiant = self._texte(noeud, "id", None, _("dans une section"))
            titre = self._texte(noeud, "titre", None, _("dans une section"))
            obligatoire = noeud.get("obligatoire", False)
            if not isinstance(obligatoire, bool):
                self._erreur(_("« obligatoire » doit valoir true ou false."),
                             self._pos(noeud, "obligatoire"))
                obligatoire = False
            # Section des documents de référence (D67) : bouton de la liste.
            references = noeud.get("references", False)
            if not isinstance(references, bool):
                self._erreur(_("« references » doit valoir true ou false."),
                             self._pos(noeud, "references"))
                references = False
            if identifiant is None or titre is None:
                continue
            if not MOTIF_IDENTIFIANT.fullmatch(identifiant):
                self._erreur(_("identifiant de section « {identifiant} » invalide : minuscules "
                               "sans accent, chiffres et tirets, commençant par une lettre.").format(
                                 identifiant=identifiant),
                             self._pos(noeud, "id"))
            elif any(s.identifiant == identifiant for s in sections):
                self._erreur(_("section « {identifiant} » définie deux fois.").format(
                                 identifiant=identifiant), self._pos(noeud, "id"))
            else:
                sections.append(DefinitionSection(identifiant, titre, obligatoire, references))
        return tuple(sections)

    def _lire_types_blocs(self, racine: dict) -> dict[str, StyleBloc]:
        if "types_blocs" not in racine:
            self._erreur(_("clé « types_blocs » obligatoire (un style Word par type de bloc)."),
                         self._pos(racine))
            return {}
        noeud = self._dictionnaire(racine["types_blocs"], _("« types_blocs »"),
                                   self._pos(racine, "types_blocs"))
        if noeud is None:
            return {}
        styles: dict[str, StyleBloc] = {}
        for type_bloc, valeur in noeud.items():
            ou = _("dans le type de bloc « {type_bloc} »").format(type_bloc=type_bloc)
            if not isinstance(type_bloc, str) or not MOTIF_IDENTIFIANT.fullmatch(type_bloc):
                self._erreur(_("type de bloc « {type_bloc} » invalide : minuscules sans accent, "
                               "chiffres et tirets.").format(type_bloc=type_bloc), self._pos(noeud, type_bloc))
                continue
            if type_bloc == TYPE_BLOC_SCHEMA:
                # D68 : nom réservé aux schémas blocs (une image, sans style
                # de paragraphe) ; un type du pack de ce nom serait ambigu.
                self._erreur(_("type de bloc « {type_bloc} » réservé aux schémas blocs de MOGen "
                               ": choisissez un autre nom.").format(type_bloc=type_bloc), self._pos(noeud, type_bloc))
                continue
            definition = self._dictionnaire(valeur, _("le type de bloc « {type_bloc} »").format(
                                                        type_bloc=type_bloc),
                                            self._pos(noeud, type_bloc))
            if definition is None:
                continue
            self._cles_connues(definition, self.CLES_TYPE_BLOC, ou)
            style = self._texte(definition, "style", None, ou)
            prefixe = self._texte(definition, "prefixe", "", ou, vide_permis=True)
            if style is not None:
                styles[type_bloc] = StyleBloc(nom_style_word(style), prefixe)
        if not styles and not self.diagnostics.contient_erreurs:
            self._erreur(_("« types_blocs » doit définir au moins un type de bloc."),
                         self._pos(racine, "types_blocs"))
        return styles

    def _lire_rendu(self, racine: dict, styles_blocs: dict[str, StyleBloc],
                    element: str = "Étape") -> ParametresRendu:
        """Partie « rendu » du fichier de structure.

        ``element`` : nom de l'élément de la partie opératoire (« Tâche »,
        D57). Les formats de titre et de référence **absents** du fichier en
        dépendent (D62) : « Tâche {numero} – {titre} », « Tâche {numero} »,
        « tâche {numero} ». Pour « Étape », ce sont les valeurs d'avant.
        """
        minuscule = element[:1].lower() + element[1:]
        defaut = ParametresRendu(
            format_titre_etape=f"{element} {{numero}} – {{titre}}",
            format_titre_etape_sans_titre=f"{element} {{numero}}",
            format_reference=f"{minuscule} {{numero}}")
        noeud = racine.get("rendu", {})
        if noeud is None:
            noeud = {}
        noeud = self._dictionnaire(noeud, _("« rendu »"), self._pos(racine, "rendu"))
        if noeud is None:
            return replace(defaut, styles_blocs=styles_blocs)
        self._cles_connues(noeud, self.CLES_RENDU, _("dans « rendu »"))
        ou = _("dans « rendu »")

        format_date = self._texte(noeud, "format_date", defaut.format_date, ou)
        try:
            datetime.date(2026, 1, 2).strftime(format_date)
        except ValueError:
            self._erreur(_("« format_date » invalide : « {format_date} » (ex. %d/%m/%Y).").format(
                             format_date=format_date),
                         self._pos(noeud, "format_date"))
            format_date = defaut.format_date

        figure = ParametresFigure()
        if "figure" in noeud:
            noeud_figure = self._dictionnaire(noeud["figure"], _("« figure »"),
                                              self._pos(noeud, "figure"))
            if noeud_figure is not None:
                figure = self._lire_figure(noeud_figure)
        # Palette commune (D66) : « rendu.palette », au même niveau que
        # « figure » ; l'ancienne place « rendu.figure.palette » (D60) reste lue.
        if "palette" in noeud:
            if isinstance(noeud.get("figure"), dict) and "palette" in noeud["figure"]:
                self._erreur(_("palette donnée deux fois (« rendu.palette » et « "
                               "rendu.figure.palette ») : gardez seulement « rendu.palette »."),
                             self._pos(noeud, "palette"))
            figure = replace(figure, palette=self._palette(noeud, figure.palette))

        return ParametresRendu(
            styles_blocs=styles_blocs,
            titre_partie_etapes=self._texte(noeud, "titre_partie_etapes",
                                            defaut.titre_partie_etapes, ou, vide_permis=True),
            style_titre_section=nom_style_word(self._texte(
                noeud, "style_titre_section", defaut.style_titre_section, ou)),
            style_titre_partie_etapes=nom_style_word(self._texte(
                noeud, "style_titre_partie_etapes", defaut.style_titre_partie_etapes, ou)),
            style_titre_etape=nom_style_word(self._texte(
                noeud, "style_titre_etape", defaut.style_titre_etape, ou)),
            style_liste_puces=nom_style_word(self._texte(
                noeud, "style_liste_puces", defaut.style_liste_puces, ou)),
            style_liste_numeros=nom_style_word(self._texte(
                noeud, "style_liste_numeros", defaut.style_liste_numeros, ou)),
            style_reference_document=self._texte(
                noeud, "style_reference_document", defaut.style_reference_document, ou),
            format_titre_etape=self._format(noeud, "format_titre_etape",
                                            defaut.format_titre_etape, titre_permis=True),
            format_titre_etape_sans_titre=self._format(
                noeud, "format_titre_etape_sans_titre", defaut.format_titre_etape_sans_titre,
                titre_permis=False),
            format_reference=self._format(noeud, "format_reference",
                                          defaut.format_reference, titre_permis=False),
            format_date=format_date,
            figure=figure,
        )

    def _lire_figure(self, noeud: dict) -> ParametresFigure:
        defaut = ParametresFigure()
        ou = _("dans « figure »")
        self._cles_connues(noeud, self.CLES_FIGURE, ou)
        disposition = noeud.get("disposition", defaut.disposition)
        if disposition not in DispositionFigure.TOUTES:
            self._erreur(_("« disposition » doit valoir {possibles} ; lu « {disposition} ».").format(
                             possibles=_(" ou ").join(DispositionFigure.TOUTES), disposition=disposition), self._pos(noeud, "disposition"))
            disposition = defaut.disposition
        return ParametresFigure(
            disposition=disposition,
            largeur_max=self._fraction(noeud, "largeur_max", defaut.largeur_max, 0.1, 1.0),
            hauteur_max=self._fraction(noeud, "hauteur_max", defaut.hauteur_max, 0.1, 1.0),
            largeur_colonne=self._fraction(noeud, "largeur_colonne", defaut.largeur_colonne,
                                           0.2, 0.8),
            style=nom_style_word(self._texte(noeud, "style", defaut.style, ou)),
            style_legende=nom_style_word(self._texte(noeud, "style_legende",
                                                     defaut.style_legende, ou)),
            format_legende=self._format(noeud, "format_legende", defaut.format_legende,
                                        titre_permis=True),
            par_rangee=self._entier(noeud, "par_rangee", defaut.par_rangee, 1, 4),
            resolution=self._resolution(noeud, defaut.resolution),
            palette=self._palette(noeud, defaut.palette),
            police=self._police(noeud),
        )

    def _palette(self, noeud: dict, defaut: tuple[str, ...]) -> tuple[str, ...]:
        """« palette » (D60, D66) : liste de 1 à ``TAILLE_MAX_PALETTE`` couleurs « #RRGGBB »."""
        if "palette" not in noeud:
            return defaut
        valeur = noeud["palette"]
        if (isinstance(valeur, list) and 1 <= len(valeur) <= TAILLE_MAX_PALETTE
                and all(isinstance(c, str) and MOTIF_COULEUR.fullmatch(c.strip())
                        for c in valeur)):
            return tuple(c.strip().upper() for c in valeur)
        self._erreur(_("« palette » doit être une liste de 1 à {maximum} couleurs « "
                       "#RRGGBB » entre guillemets, ex. [\"#0E7C86\", \"#263238\"].").format(
                         maximum=TAILLE_MAX_PALETTE),
                     self._pos(noeud, "palette"))
        return defaut

    def _police(self, noeud: dict) -> str:
        """« police » (D60) : chemin relatif au dossier du pack, .ttf / .otf / .ttc.

        L'existence du fichier est contrôlée par ``charger_pack``, qui connaît
        le dossier du pack.
        """
        if "police" not in noeud or noeud["police"] in (None, ""):
            return ""
        valeur = noeud["police"]
        chemin = str(valeur).strip().replace("\\", "/")
        if (not isinstance(valeur, str) or Path(chemin).is_absolute() or ":" in chemin
                or ".." in Path(chemin).parts or chemin.startswith("/")
                or Path(chemin).suffix.lower() not in EXTENSIONS_POLICE):
            self._erreur(_("« police » doit être un fichier {possibles} placé dans le "
                           "dossier du pack (chemin relatif, ex. « polices/DejaVuSans-Bold.ttf "
                           "») ; lu « {valeur} ».").format(
                             possibles=', '.join(EXTENSIONS_POLICE), valeur=valeur),
                         self._pos(noeud, "police"))
            return ""
        return chemin

    def _resolution(self, noeud: dict, defaut: int) -> int:
        """« resolution » (D59) : 0 (pas de réduction) ou 72 à 600 points par pouce."""
        if noeud.get("resolution") == 0 and not isinstance(noeud.get("resolution"), bool):
            return 0
        return self._entier(noeud, "resolution", defaut, 72, 600)


# ---------------------------------------------------------------------------
# Vérification complète
# ---------------------------------------------------------------------------

def verifier_pack(dossier: Path) -> Diagnostics:
    """Vérifie un pack : fichiers de structure, puis modèle Word pour **chaque** type.

    Le modèle Word est partagé par tous les types (D57) : il doit contenir
    les styles demandés par chacun. Un problème commun à plusieurs types
    (champ inconnu, repère {{ corps }}…) n'est donné qu'une fois ; un style
    manquant nomme le fichier de type qui le demande.

    Retour :
        Tous les diagnostics (vide si le pack est correct).
    """
    try:
        pack = charger_pack(dossier)
    except ErreurConfiguration as erreur:
        return erreur.diagnostics
    from .rendu_docx import verifier_modele  # import local : python-docx seulement ici
    diagnostics = Diagnostics()
    deja_vus: set[tuple[str, str]] = set()
    plusieurs = len(pack.tous_les_types) > 1
    for type_document in pack.tous_les_types:
        for diagnostic in verifier_modele(pack.pour_type(type_document.nom)):
            cle = (diagnostic.gravite.name, diagnostic.message)
            if cle in deja_vus:
                continue
            deja_vus.add(cle)
            message = diagnostic.message
            if plusieurs and "style" in message and type_document.fichier != FICHIER_STRUCTURE:
                message = _("{message} (demandé par {fichier})").format(
                              message=message, fichier=type_document.fichier)
            diagnostics.ajouter(replace(diagnostic, message=message))
    return diagnostics


# ---------------------------------------------------------------------------
# Export / import
# ---------------------------------------------------------------------------

def _exclu(chemin_relatif: Path) -> bool:
    """Vrai pour un fichier à ne pas exporter (verrou Word ~$…, cache…).

    Un motif s'applique à chaque partie du chemin : un fichier rangé dans
    ``__pycache__/`` est exclu comme le dossier lui-même.
    """
    return any(fnmatch.fnmatch(partie, motif)
               for partie in chemin_relatif.parts for motif in MOTIFS_EXCLUS_EXPORT)


def exporter_pack(dossier: Path, archive: Path) -> list[str]:
    """Écrit le contenu d'un pack dans une archive .zip.

    Les fichiers sont rangés à la racine de l'archive (sans le nom du
    dossier) : à l'import, le nom du pack est choisi librement.

    Paramètres :
        dossier : dossier du pack (doit pouvoir être chargé).
        archive : fichier .zip à créer (remplacé s'il existe).

    Retour :
        Liste des fichiers mis dans l'archive (chemins relatifs, avec « / »).

    Exceptions :
        ErreurConfiguration : pack invalide (structure.yaml) ou écriture
        impossible.
    """
    dossier = Path(dossier)
    charger_pack(dossier)  # refuse d'exporter un pack illisible
    fichiers = sorted(p for p in dossier.rglob("*")
                      if p.is_file() and not _exclu(p.relative_to(dossier)))
    noms = [p.relative_to(dossier).as_posix() for p in fichiers]
    try:
        archive = Path(archive)
        archive.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zip_sortie:
            for chemin, nom in zip(fichiers, noms):
                zip_sortie.write(chemin, nom)
    except OSError as erreur:
        raise ErreurConfiguration(_("écriture de l'archive impossible : {erreur}").format(
                                      erreur=erreur)) from erreur
    return noms


def importer_pack(archive: Path, dossier_packs: Path, nom: str | None = None,
                  remplacer: bool = False) -> Path:
    """Installe un pack depuis une archive .zip dans le dossier des packs.

    L'archive est d'abord extraite à part et le pack vérifié
    (structure.yaml) ; le dossier final n'est créé ou remplacé qu'ensuite.
    Une archive qui contient elle-même un unique dossier (pack zippé « avec
    son dossier ») est aussi acceptée.

    Paramètres :
        archive       : fichier .zip.
        dossier_packs : dossier des packs (``Configuration.dossier_packs``).
        nom           : nom du pack installé ; défaut = nom de l'archive.
        remplacer     : autorise le remplacement d'un pack existant.

    Retour :
        Dossier du pack installé.

    Exceptions :
        ErreurConfiguration : archive illisible ou dangereuse, pack invalide,
        pack déjà présent sans ``remplacer``.
    """
    archive = Path(archive)
    nom = (nom or archive.stem).strip()
    if not nom_pack_valide(nom):
        raise ErreurConfiguration(_("nom de pack « {nom} » invalide : lettres sans accent, "
                                    "chiffres, « - », « _ » et « . » uniquement.").format(nom=nom))
    destination = Path(dossier_packs) / nom
    if destination.exists() and not remplacer:
        raise ErreurConfiguration(_("le pack « {nom} » existe déjà ({destination}) ; utilisez "
                                    "l'option de remplacement pour l'écraser.").format(
                                      nom=nom, destination=destination))
    try:
        zip_entree = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile) as erreur:
        raise ErreurConfiguration(_("archive illisible « {fichier} » : {erreur}").format(
                                      fichier=archive.name, erreur=erreur)) from erreur

    with zip_entree, tempfile.TemporaryDirectory() as temporaire:
        racine_temporaire = Path(temporaire) / "pack"
        for entree in zip_entree.infolist():
            # Sécurité : refuse les chemins absolus ou remontants (« ../ »),
            # qui écriraient hors du dossier du pack.
            chemin = PurePosixPath(entree.filename.replace("\\", "/"))
            if chemin.is_absolute() or ".." in chemin.parts or ":" in entree.filename:
                raise ErreurConfiguration(
                    _("archive refusée : chemin dangereux « {chemin} ».").format(
                        chemin=entree.filename))
        zip_entree.extractall(racine_temporaire)

        source = racine_temporaire
        if not (source / FICHIER_STRUCTURE).is_file():
            sous_dossiers = [p for p in source.iterdir() if p.is_dir()]
            if len(sous_dossiers) == 1 and (sous_dossiers[0] / FICHIER_STRUCTURE).is_file():
                source = sous_dossiers[0]
        charger_pack(source)  # lève ErreurConfiguration si le pack est invalide

        try:
            if destination.exists():
                shutil.rmtree(destination)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, destination)
        except OSError as erreur:
            raise ErreurConfiguration(_("installation impossible dans {destination} : {erreur}").format(
                                          destination=destination, erreur=erreur)) from erreur
    return destination


# ---------------------------------------------------------------------------
# Catalogue des packs installés et pack d'un document (D35)
# ---------------------------------------------------------------------------

class CataloguePacks:
    """Packs installés dans le dossier des packs, et pack de chaque document.

    Règle (D35) : un document utilise le pack nommé par sa clé « pack: » ;
    sans cette clé, le pack par défaut de mogen.toml.

    Les packs lus sont gardés en mémoire et relus si leur structure.yaml a
    changé sur le disque (date de modification) : l'éditeur voit une
    correction du pack sans être relancé.

    Attributs :
        dossier_packs : dossier contenant un sous-dossier par pack.
        pack_defaut   : nom du pack par défaut.
    """

    def __init__(self, dossier_packs: Path, pack_defaut: str) -> None:
        self.dossier_packs = Path(dossier_packs)
        self.pack_defaut = pack_defaut
        # nom → (dates de modification des fichiers de structure, Pack). Toutes
        # les dates (D57) : modifier, ajouter ou retirer un fichier de type
        # fait relire le pack.
        self._cache: dict[str, tuple[tuple, Pack]] = {}

    @classmethod
    def depuis_configuration(cls, configuration) -> "CataloguePacks":
        """Catalogue décrit par une ``config.Configuration``."""
        return cls(configuration.dossier_packs, configuration.pack_defaut)

    def noms(self) -> list[str]:
        """Noms des packs installés (sous-dossiers contenant structure.yaml), triés."""
        if not self.dossier_packs.is_dir():
            return []
        return sorted((d.name for d in self.dossier_packs.iterdir()
                       if d.is_dir() and nom_pack_valide(d.name)
                       and (d / FICHIER_STRUCTURE).is_file()), key=str.lower)

    def existe(self, nom: str) -> bool:
        """Vrai si le pack ``nom`` est installé."""
        return nom_pack_valide(nom) and (self.dossier_packs / nom / FICHIER_STRUCTURE).is_file()

    def charger(self, nom: str) -> Pack:
        """Pack installé ``nom`` (lu ou repris du cache).

        Exceptions :
            ErreurConfiguration : pack absent ou structure.yaml invalide.
        """
        if not nom_pack_valide(nom):
            raise ErreurConfiguration(_("nom de pack invalide « {nom} ».").format(nom=nom))
        dossier = self.dossier_packs / nom
        try:
            date = tuple((p.name, p.stat().st_mtime) for p in fichiers_structure(dossier)) or None
        except OSError:
            date = None
        en_cache = self._cache.get(nom)
        if en_cache is not None and date is not None and en_cache[0] == date:
            return en_cache[1]
        pack = charger_pack(dossier)
        if date is not None:
            self._cache[nom] = (date, pack)
        return pack

    def pack_defaut_charge(self) -> Pack:
        """Le pack par défaut (``ErreurConfiguration`` s'il est absent ou invalide)."""
        return self.charger(self.pack_defaut)

    def nom_pour(self, document: Document) -> str:
        """Nom du pack d'un document : sa clé « pack: », sinon le pack par défaut."""
        return document.pack or self.pack_defaut

    def pack_pour(self, document: Document) -> Pack:
        """Pack d'un document, vu avec le type du document (D35, D57).

        Exceptions :
            TypeInconnu : type du document non prévu par son pack (erreur du
            document ; ``pack_secours`` = pack avec son type par défaut).
            ErreurConfiguration : pack absent du poste (message avec la ligne
            de la clé « pack: » et la liste des packs installés) ou invalide.
        """
        nom = self.nom_pour(document)
        if document.pack and not self.existe(nom):
            disponibles = ", ".join(self.noms()) or "aucun"
            raise ErreurConfiguration(
                _("pack « {nom} » introuvable sur ce poste (dossier {dossier_packs}) ; packs "
                  "installés : {disponibles}. Installez ce pack ou choisissez-en un autre (clé « "
                  "pack: »).").format(
                    nom=nom, dossier_packs=self.dossier_packs, disponibles=disponibles), document.position_pack)
        return self.charger(nom).pour_document(document)


def verifier_fichier_avec_pack(chemin: Path, catalogue: CataloguePacks,
                               pack_force: Pack | None = None):
    """Lit un fichier, trouve son pack et le valide avec les règles de ce pack.

    Paramètres :
        chemin     : fichier .mogen.yaml.
        catalogue  : packs installés.
        pack_force : pack imposé (option --pack de la ligne de commande),
                     prioritaire sur la clé « pack: » du document.

    Retour :
        (``ResultatLecture``, ``Pack`` ou ``None``). Le pack retourné est vu
        avec le type du document (D57). Si le pack du document est
        introuvable, ou si son type n'y est pas prévu, ``None`` est retourné
        et une **erreur** est ajoutée aux diagnostics (le document ne pourra
        pas être généré) ; la validation est alors faite avec le pack par
        défaut, ou avec le type par défaut du pack du document.

    Exceptions :
        Celles de ``lecteur.lire_fichier`` (fichier illisible) ;
        ErreurConfiguration si le pack par défaut lui-même est inutilisable.
    """
    from .lecteur import lire_fichier   # imports locaux : pack.py reste léger
    from .validateur import valider

    resultat = lire_fichier(chemin)
    probleme_pack = Diagnostics()
    if pack_force is not None:
        try:
            pack = pack_force.pour_document(resultat.document)
            structure = pack.structure
        except TypeInconnu as erreur:
            pack = None
            probleme_pack.etendre(erreur.diagnostics)
            structure = erreur.pack_secours.structure
    else:
        try:
            pack = catalogue.pack_pour(resultat.document)
            structure = pack.structure
        except TypeInconnu as erreur:
            pack = None
            probleme_pack.etendre(erreur.diagnostics)
            structure = erreur.pack_secours.structure
        except ErreurConfiguration as erreur:
            if resultat.document.pack is None:
                raise  # pack par défaut inutilisable : problème de configuration
            pack = None
            probleme_pack.etendre(erreur.diagnostics)
            structure = catalogue.pack_defaut_charge().structure

    nom_fichier = Path(chemin).name
    for diagnostic in probleme_pack:
        # Le message vient du catalogue ; on le rattache au fichier du document.
        position = Position(nom_fichier, diagnostic.position.ligne, diagnostic.position.colonne)
        resultat.diagnostics.erreur(diagnostic.message, position)
    tous = list(resultat.diagnostics) + list(valider(resultat.document, structure))
    tous.sort(key=lambda d: (d.position.ligne or 0, d.position.colonne or 0))
    resultat.diagnostics = Diagnostics(tous)
    return resultat, pack
