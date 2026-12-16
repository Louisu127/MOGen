"""
pack.py — Packs : charte (modèle Word) + structure (règles) d'un type de document.

Rôle du module
--------------
Un **pack** est un dossier (ARCHITECTURE §6) :

    packs/exemple/
    ├── modele.docx      apparence : styles, en-têtes, page de garde, cartouche
    ├── structure.yaml   règles (métadonnées, sections, types de blocs,
    │                    révisions) et réglages de mise en page
    └── …                fichiers annexes éventuels (logo…)

Ce module :
- lit ``structure.yaml`` et le transforme en objets : ``Structure`` (règles,
  utilisées par le validateur et l'éditeur) et ``ParametresRendu`` (styles
  Word et mise en page, utilisés par ``rendu_docx``) ;
- signale chaque problème de ``structure.yaml`` avec sa ligne ;
- exporte un pack en archive .zip et importe une archive dans le dossier
  des packs.

La vérification du **modèle Word** (styles présents, champs, repère
``{{ corps }}``) est faite par ``rendu_docx.verifier_modele`` : tout ce qui
touche à Word est dans ce module-là. ``verifier_pack`` réunit les deux.

Place dans l'architecture
-------------------------
    config (mogen.toml) ──► dossier du pack ──► pack.charger_pack ──► Pack
        Pack.structure ──► validateur, éditeur
        Pack.rendu     ──► rendu_docx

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
from .modele import NIVEAUX_MAX, NUMEROTATIONS, Document, nom_pack_valide
from .structure import DefinitionNiveau, DefinitionSection, FormatRevision, Structure

#: Nom des deux fichiers obligatoires d'un pack.
FICHIER_STRUCTURE = "structure.yaml"
FICHIER_MODELE = "modele.docx"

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

class DispositionFigure:
    """Place de la figure par rapport au texte d'une étape (décision D31)."""

    DESSOUS = "dessous"   # figure centrée sous les blocs de l'étape
    COTE = "cote"         # tableau sans bordure : blocs à gauche, figure à droite
    TOUTES = (DESSOUS, COTE)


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
        requis = [(s.style, f"bloc « {t} »") for t, s in self.styles_blocs.items()]
        requis.append((self.style_titre_section, "titre de section"))
        if self.titre_partie_etapes:
            requis.append((self.style_titre_partie_etapes, "titre avant les étapes"))
        requis.append((self.style_titre_etape, "titre d'étape"))
        for numero, niveau in enumerate(self.niveaux, start=1):
            requis.append((niveau.style_titre, f"titre de groupe de niveau {numero}"))
        requis.append((self.figure.style, "figure"))
        requis.append((self.figure.style_legende, "légende de figure"))
        return requis


@dataclass(frozen=True)
class Pack:
    """Pack chargé.

    Attributs :
        dossier   : dossier du pack.
        structure : règles du type de document.
        rendu     : réglages de mise en page.
    """

    dossier: Path
    structure: Structure
    rendu: ParametresRendu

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
    avant, _, apres = modele.partition("{numero}")
    return avant.replace("{titre}", titre), apres.replace("{titre}", titre)


# ---------------------------------------------------------------------------
# Lecture de structure.yaml
# ---------------------------------------------------------------------------

def charger_pack(dossier: Path) -> Pack:
    """Lit le pack d'un dossier (``structure.yaml``).

    Le modèle Word n'est pas ouvert ici (voir ``rendu_docx.verifier_modele``).

    Paramètres :
        dossier : dossier du pack.

    Retour :
        Le ``Pack``.

    Exceptions :
        ErreurConfiguration : dossier ou structure.yaml absent, YAML invalide,
        ou règle non respectée ; les diagnostics donnent fichier et ligne.
    """
    dossier = Path(dossier)
    if not dossier.is_dir():
        raise ErreurConfiguration(f"pack introuvable : le dossier « {dossier} » n'existe pas.")
    chemin = dossier / FICHIER_STRUCTURE
    nom_affiche = f"{dossier.name}/{FICHIER_STRUCTURE}"
    if not chemin.is_file():
        raise ErreurConfiguration(f"fichier absent : le pack doit contenir {FICHIER_STRUCTURE}.",
                                  Position(nom_affiche))
    try:
        texte = chemin.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as erreur:
        raise ErreurConfiguration(f"lecture impossible ({erreur}).",
                                  Position(nom_affiche)) from erreur
    structure, rendu = lire_structure(texte, nom_affiche)
    return Pack(dossier=dossier, structure=structure, rendu=rendu)


def lire_structure(texte: str, nom_fichier: str = FICHIER_STRUCTURE
                   ) -> tuple[Structure, ParametresRendu]:
    """Analyse le texte d'un structure.yaml.

    Paramètres :
        texte       : contenu du fichier.
        nom_fichier : nom affiché dans les messages.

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
        raise ErreurConfiguration(f"YAML invalide : {probleme}.",
                                  Position(nom_fichier, ligne)) from erreur
    lecture = _LectureStructure(nom_fichier)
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
    CLES_RACINE = {"nom", "metadonnees", "revision", "sections", "types_blocs", "rendu",
                   "operatoire"}
    CLES_OPERATOIRE = {"niveaux", "etapes_hors_groupe", "numerotation"}
    CLES_NIVEAU = {"nom", "format_titre", "style_titre"}
    CLES_METADONNEES = {"obligatoires", "facultatives"}
    CLES_SECTION = {"id", "titre", "obligatoire"}
    CLES_TYPE_BLOC = {"style", "prefixe"}
    CLES_RENDU = {"titre_partie_etapes", "style_titre_section", "style_titre_partie_etapes",
                  "style_titre_etape", "format_titre_etape", "format_titre_etape_sans_titre",
                  "format_reference",
                  "format_date", "figure", "style_liste_puces", "style_liste_numeros",
                  "style_reference_document"}
    CLES_FIGURE = {"disposition", "largeur_max", "hauteur_max", "largeur_colonne",
                   "style", "style_legende", "format_legende"}

    def __init__(self, nom_fichier: str) -> None:
        self.nom_fichier = nom_fichier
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
            self._erreur(f"{quoi} doit être une liste de « clé: valeur » écrite en retrait.",
                         position)
            return None
        return valeur

    def _cles_connues(self, noeud: dict, autorisees: set[str], ou: str) -> None:
        for cle in noeud:
            if cle not in autorisees:
                self._erreur(f"clé inconnue « {cle} » {ou} ; clés possibles : "
                             f"{', '.join(sorted(autorisees))}.", self._pos(noeud, cle))

    def _texte(self, noeud: dict, cle: str, defaut: str | None, ou: str,
               vide_permis: bool = False) -> str | None:
        """Texte d'une clé ; ``defaut`` si absente (``None`` = obligatoire)."""
        if cle not in noeud:
            if defaut is None:
                self._erreur(f"clé « {cle} » obligatoire {ou}.", self._pos(noeud))
            return defaut
        valeur = noeud[cle]
        if valeur is None and vide_permis:
            return ""
        if not isinstance(valeur, str) or (not vide_permis and not valeur.strip()):
            self._erreur(f"« {cle} » {ou} doit être un texte"
                         f"{'' if vide_permis else ' non vide'}.", self._pos(noeud, cle))
            return defaut
        return valeur.strip() if not vide_permis else valeur

    def _liste_noms(self, noeud: dict, cle: str, ou: str) -> tuple[str, ...]:
        valeur = noeud.get(cle, [])
        if valeur is None:
            return ()
        if not isinstance(valeur, list) or not all(isinstance(v, str) for v in valeur):
            self._erreur(f"« {cle} » {ou} doit être une liste de noms, ex. [reference, titre].",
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
            self._erreur(f"« {cle} » doit être un nombre entre {minimum} et {maximum} "
                         f"(fraction : 0.5 = moitié), lu « {valeur} ».", self._pos(noeud, cle))
            return defaut
        return float(valeur)

    def _format(self, noeud: dict, cle: str, defaut: str, titre_permis: bool) -> str:
        """Format de texte avec repères : {numero} une fois, {titre} au plus une fois."""
        valeur = self._texte(noeud, cle, defaut, "dans « rendu »")
        reperes = re.findall(r"\{[^{}]*\}", valeur)
        permis = {"{numero}", "{titre}"} if titre_permis else {"{numero}"}
        inconnus = [r for r in reperes if r not in permis]
        if inconnus or reperes.count("{numero}") != 1 or reperes.count("{titre}") > 1:
            self._erreur(
                f"« {cle} » doit contenir une fois {{numero}}"
                f"{' et au plus une fois {titre}' if titre_permis else ''}, sans autre "
                f"repère entre accolades ; lu « {valeur} ».", self._pos(noeud, cle))
            return defaut
        return valeur

    # --- lecture ------------------------------------------------------------------

    def lire(self, racine) -> tuple[Structure, ParametresRendu]:
        """Lit tout le fichier ; voir ``lire_structure``."""
        if not isinstance(racine, dict):
            self._erreur("le fichier doit commencer par des clés « nom: », « metadonnees: »…",
                         Position(self.nom_fichier, 1))
            return Structure(nom="?", metadonnees_obligatoires=()), ParametresRendu()
        self._cles_connues(racine, self.CLES_RACINE, "à la racine")

        nom = self._texte(racine, "nom", None, "à la racine") or "?"

        obligatoires, facultatives = (), ()
        if "metadonnees" not in racine:
            self._erreur("clé « metadonnees » obligatoire (avec « obligatoires: [...] »).",
                         self._pos(racine))
        else:
            meta = self._dictionnaire(racine["metadonnees"], "« metadonnees »",
                                      self._pos(racine, "metadonnees"))
            if meta is not None:
                self._cles_connues(meta, self.CLES_METADONNEES, "dans « metadonnees »")
                obligatoires = self._liste_noms(meta, "obligatoires", "dans « metadonnees »")
                facultatives = self._liste_noms(meta, "facultatives", "dans « metadonnees »")
                tous = obligatoires + facultatives
                for nom_meta in sorted({n for n in tous if tous.count(n) > 1}):
                    self._erreur(f"métadonnée « {nom_meta} » citée plusieurs fois.",
                                 self._pos(racine, "metadonnees"))

        format_revision = FormatRevision.LETTRES
        if "revision" in racine:
            valeur = racine["revision"]
            valeurs = [f.value for f in FormatRevision]
            if valeur not in valeurs:
                self._erreur(f"« revision » doit valoir {' ou '.join(valeurs)} ; lu « {valeur} ».",
                             self._pos(racine, "revision"))
            else:
                format_revision = FormatRevision(valeur)

        sections = self._lire_sections(racine)
        styles_blocs = self._lire_types_blocs(racine)
        niveaux, rendus_niveaux, hors_groupe, numerotation = self._lire_operatoire(racine)
        rendu = self._lire_rendu(racine, styles_blocs)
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
        )
        return structure, rendu

    def _lire_operatoire(self, racine: dict):
        """Partie « operatoire » : niveaux de groupes, étapes hors groupe, numérotation (D37).

        Retour :
            (niveaux de la structure, rendus des niveaux, étapes hors groupe
            permises, numérotation). Absente : étapes à plat, comme avant.
        """
        if "operatoire" not in racine or racine["operatoire"] is None:
            return (), (), True, "continue"
        noeud = self._dictionnaire(racine["operatoire"], "« operatoire »",
                                   self._pos(racine, "operatoire"))
        if noeud is None:
            return (), (), True, "continue"
        self._cles_connues(noeud, self.CLES_OPERATOIRE, "dans « operatoire »")

        niveaux: list[DefinitionNiveau] = []
        rendus: list[RenduNiveau] = []
        liste = noeud.get("niveaux", []) or []
        if not isinstance(liste, list):
            self._erreur("« niveaux » doit être une liste d'éléments « - nom: … ».",
                         self._pos(noeud, "niveaux"))
            liste = []
        if len(liste) > NIVEAUX_MAX:
            self._erreur(f"au plus {NIVEAUX_MAX} niveaux de groupes au-dessus des étapes "
                         f"({len(liste)} définis).", self._pos(noeud, "niveaux"))
            liste = liste[:NIVEAUX_MAX]
        for numero, element in enumerate(liste, start=1):
            position = self._pos(element) if hasattr(element, "lc") else self._pos(noeud, "niveaux")
            definition = self._dictionnaire(element, "chaque niveau", position)
            if definition is None:
                continue
            ou = f"dans le niveau {numero}"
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
            self._erreur("« etapes_hors_groupe » doit valoir true ou false.",
                         self._pos(noeud, "etapes_hors_groupe"))
            hors_groupe = False
        numerotation = noeud.get("numerotation", "continue")
        if numerotation not in NUMEROTATIONS:
            self._erreur(f"« numerotation » doit valoir {' ou '.join(NUMEROTATIONS)} ; "
                         f"lu « {numerotation} ».", self._pos(noeud, "numerotation"))
            numerotation = "continue"
        return tuple(niveaux), tuple(rendus), hors_groupe, numerotation

    def _lire_sections(self, racine: dict) -> tuple[DefinitionSection, ...]:
        valeur = racine.get("sections", [])
        if valeur is None:
            return ()
        if not isinstance(valeur, list):
            self._erreur("« sections » doit être une liste d'éléments « - id: … ».",
                         self._pos(racine, "sections"))
            return ()
        sections: list[DefinitionSection] = []
        for element in valeur:
            position = self._pos(element) if hasattr(element, "lc") else self._pos(racine, "sections")
            noeud = self._dictionnaire(element, "chaque section", position)
            if noeud is None:
                continue
            self._cles_connues(noeud, self.CLES_SECTION, "dans une section")
            identifiant = self._texte(noeud, "id", None, "dans une section")
            titre = self._texte(noeud, "titre", None, "dans une section")
            obligatoire = noeud.get("obligatoire", False)
            if not isinstance(obligatoire, bool):
                self._erreur("« obligatoire » doit valoir true ou false.",
                             self._pos(noeud, "obligatoire"))
                obligatoire = False
            if identifiant is None or titre is None:
                continue
            if not MOTIF_IDENTIFIANT.fullmatch(identifiant):
                self._erreur(f"identifiant de section « {identifiant} » invalide : minuscules "
                             "sans accent, chiffres et tirets, commençant par une lettre.",
                             self._pos(noeud, "id"))
            elif any(s.identifiant == identifiant for s in sections):
                self._erreur(f"section « {identifiant} » définie deux fois.", self._pos(noeud, "id"))
            else:
                sections.append(DefinitionSection(identifiant, titre, obligatoire))
        return tuple(sections)

    def _lire_types_blocs(self, racine: dict) -> dict[str, StyleBloc]:
        if "types_blocs" not in racine:
            self._erreur("clé « types_blocs » obligatoire (un style Word par type de bloc).",
                         self._pos(racine))
            return {}
        noeud = self._dictionnaire(racine["types_blocs"], "« types_blocs »",
                                   self._pos(racine, "types_blocs"))
        if noeud is None:
            return {}
        styles: dict[str, StyleBloc] = {}
        for type_bloc, valeur in noeud.items():
            ou = f"dans le type de bloc « {type_bloc} »"
            if not isinstance(type_bloc, str) or not MOTIF_IDENTIFIANT.fullmatch(type_bloc):
                self._erreur(f"type de bloc « {type_bloc} » invalide : minuscules sans accent, "
                             "chiffres et tirets.", self._pos(noeud, type_bloc))
                continue
            definition = self._dictionnaire(valeur, f"le type de bloc « {type_bloc} »",
                                            self._pos(noeud, type_bloc))
            if definition is None:
                continue
            self._cles_connues(definition, self.CLES_TYPE_BLOC, ou)
            style = self._texte(definition, "style", None, ou)
            prefixe = self._texte(definition, "prefixe", "", ou, vide_permis=True)
            if style is not None:
                styles[type_bloc] = StyleBloc(nom_style_word(style), prefixe)
        if not styles and not self.diagnostics.contient_erreurs:
            self._erreur("« types_blocs » doit définir au moins un type de bloc.",
                         self._pos(racine, "types_blocs"))
        return styles

    def _lire_rendu(self, racine: dict, styles_blocs: dict[str, StyleBloc]) -> ParametresRendu:
        defaut = ParametresRendu()
        noeud = racine.get("rendu", {})
        if noeud is None:
            noeud = {}
        noeud = self._dictionnaire(noeud, "« rendu »", self._pos(racine, "rendu"))
        if noeud is None:
            return ParametresRendu(styles_blocs=styles_blocs)
        self._cles_connues(noeud, self.CLES_RENDU, "dans « rendu »")
        ou = "dans « rendu »"

        format_date = self._texte(noeud, "format_date", defaut.format_date, ou)
        try:
            datetime.date(2026, 1, 2).strftime(format_date)
        except ValueError:
            self._erreur(f"« format_date » invalide : « {format_date} » (ex. %d/%m/%Y).",
                         self._pos(noeud, "format_date"))
            format_date = defaut.format_date

        figure = ParametresFigure()
        if "figure" in noeud:
            noeud_figure = self._dictionnaire(noeud["figure"], "« figure »",
                                              self._pos(noeud, "figure"))
            if noeud_figure is not None:
                figure = self._lire_figure(noeud_figure)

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
        ou = "dans « figure »"
        self._cles_connues(noeud, self.CLES_FIGURE, ou)
        disposition = noeud.get("disposition", defaut.disposition)
        if disposition not in DispositionFigure.TOUTES:
            self._erreur(f"« disposition » doit valoir {' ou '.join(DispositionFigure.TOUTES)} ; "
                         f"lu « {disposition} ».", self._pos(noeud, "disposition"))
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
        )


# ---------------------------------------------------------------------------
# Vérification complète
# ---------------------------------------------------------------------------

def verifier_pack(dossier: Path) -> Diagnostics:
    """Vérifie un pack : structure.yaml puis modèle Word.

    Retour :
        Tous les diagnostics (vide si le pack est correct).
    """
    try:
        pack = charger_pack(dossier)
    except ErreurConfiguration as erreur:
        return erreur.diagnostics
    from .rendu_docx import verifier_modele  # import local : python-docx seulement ici
    return verifier_modele(pack)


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
        raise ErreurConfiguration(f"écriture de l'archive impossible : {erreur}") from erreur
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
        raise ErreurConfiguration(f"nom de pack « {nom} » invalide : lettres sans accent, "
                                  "chiffres, « - », « _ » et « . » uniquement.")
    destination = Path(dossier_packs) / nom
    if destination.exists() and not remplacer:
        raise ErreurConfiguration(f"le pack « {nom} » existe déjà ({destination}) ; "
                                  "utilisez l'option de remplacement pour l'écraser.")
    try:
        zip_entree = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile) as erreur:
        raise ErreurConfiguration(f"archive illisible « {archive.name} » : {erreur}") from erreur

    with zip_entree, tempfile.TemporaryDirectory() as temporaire:
        racine_temporaire = Path(temporaire) / "pack"
        for entree in zip_entree.infolist():
            # Sécurité : refuse les chemins absolus ou remontants (« ../ »),
            # qui écriraient hors du dossier du pack.
            chemin = PurePosixPath(entree.filename.replace("\\", "/"))
            if chemin.is_absolute() or ".." in chemin.parts or ":" in entree.filename:
                raise ErreurConfiguration(
                    f"archive refusée : chemin dangereux « {entree.filename} ».")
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
            raise ErreurConfiguration(f"installation impossible dans {destination} : "
                                      f"{erreur}") from erreur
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
        # nom → (date de modification de structure.yaml, Pack)
        self._cache: dict[str, tuple[float, Pack]] = {}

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
            raise ErreurConfiguration(f"nom de pack invalide « {nom} ».")
        dossier = self.dossier_packs / nom
        chemin = dossier / FICHIER_STRUCTURE
        try:
            date = chemin.stat().st_mtime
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
        """Pack d'un document.

        Exceptions :
            ErreurConfiguration : pack absent du poste (message avec la ligne
            de la clé « pack: » et la liste des packs installés) ou invalide.
        """
        nom = self.nom_pour(document)
        if document.pack and not self.existe(nom):
            disponibles = ", ".join(self.noms()) or "aucun"
            raise ErreurConfiguration(
                f"pack « {nom} » introuvable sur ce poste (dossier {self.dossier_packs}) ; "
                f"packs installés : {disponibles}. Installez ce pack ou choisissez-en un "
                "autre (clé « pack: »).", document.position_pack)
        return self.charger(nom)


def verifier_fichier_avec_pack(chemin: Path, catalogue: CataloguePacks,
                               pack_force: Pack | None = None):
    """Lit un fichier, trouve son pack et le valide avec les règles de ce pack.

    Paramètres :
        chemin     : fichier .mogen.yaml.
        catalogue  : packs installés.
        pack_force : pack imposé (option --pack de la ligne de commande),
                     prioritaire sur la clé « pack: » du document.

    Retour :
        (``ResultatLecture``, ``Pack`` ou ``None``). Si le pack du document
        est introuvable, ``None`` est retourné et une **erreur** est ajoutée
        aux diagnostics (le document ne pourra pas être généré) ; la
        validation est alors faite avec le pack par défaut.

    Exceptions :
        Celles de ``lecteur.lire_fichier`` (fichier illisible) ;
        ErreurConfiguration si le pack par défaut lui-même est inutilisable.
    """
    from .lecteur import lire_fichier   # imports locaux : pack.py reste léger
    from .validateur import valider

    resultat = lire_fichier(chemin)
    probleme_pack = Diagnostics()
    if pack_force is not None:
        pack = pack_force
        structure = pack.structure
    else:
        try:
            pack = catalogue.pack_pour(resultat.document)
            structure = pack.structure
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
