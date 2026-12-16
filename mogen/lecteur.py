"""
lecteur.py — Lecture d'un fichier source ``*.mogen.yaml`` vers le modèle.

Rôle du module
--------------
Lire le fichier YAML d'un document et construire le ``Document`` du modèle,
en notant pour chaque élément sa **position** (fichier, ligne) afin que les
messages d'erreur pointent le bon endroit.

Place dans l'architecture
-------------------------
    fichier .mogen.yaml ──[lecteur]──► Document (modele.py) ──► validateur…
                            │
                            └─ texte des blocs ──[balisage.analyser]

Dépend de ``ruamel.yaml`` (décision D13), de ``modele``, ``balisage`` et
``erreurs``. La GUI (plus tard) utilisera ce même lecteur pour ouvrir un
document.

Partage des contrôles avec le validateur (choix de conception)
--------------------------------------------------------------
Le lecteur ne contrôle que la **forme** du fichier, c'est-à-dire ce qui
l'empêche de construire le modèle :
  - syntaxe YAML (bloquant → exception ``ErreurSaisie``) ;
  - type des éléments (une liste attendue, un texte attendu…) ;
  - clés inconnues (une faute de frappe comme « titr: » ferait sinon
    disparaître du contenu sans prévenir) ;
  - dates illisibles dans l'historique ;
  - balisage des textes (via ``balisage.analyser``).
Tout ce qui relève des **règles métier** est laissé au validateur, qui voit
le document entier et la structure du pack : champ obligatoire absent,
titre vide, identifiant en double, référence cassée, type de bloc inconnu,
image manquante… Un champ absent est donc simplement laissé vide ici.

Format lu (ARCHITECTURE.md §5)
------------------------------
    metadonnees:  dictionnaire libre (référence, titre, révision…)
    historique:   liste de {revision, date, auteur, objet}
    sections:     liste de {id, titre, blocs}          (matériel, EPI…)
    etapes:       liste de {id, titre, blocs, figure}
    bloc   = {type, texte}
    figure = {fichier, titre}

Conventions
-----------
- Les positions de ruamel.yaml sont comptées à partir de 0 ; elles sont
  converties à partir de 1 (convention de ``erreurs.Position``).
- Le nom de fichier affiché dans les messages est le **nom seul**
  (« PRO-012.mogen.yaml »), comme dans ARCHITECTURE.md §7.
- Précision des positions dans le texte d'un bloc : exacte pour un texte
  sur une ligne et pour un bloc littéral « | » ; approximative pour les
  autres textes sur plusieurs lignes, que YAML replie en une seule ligne.
- Le fichier est lu en UTF-8 (avec ou sans BOM).
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .balisage import analyser
from .erreurs import Diagnostics, ErreurConfiguration, ErreurSaisie, Position
from .modele import (
    Bloc,
    Document,
    Etape,
    Figure,
    Groupe,
    Metadonnees,
    NIVEAUX_MAX,
    Revision,
    TYPES_LISTE,
    Section,
    nom_pack_valide,
)

# ruamel.yaml est importé de façon à donner un message clair s'il manque,
# au lieu d'un ImportError brut au démarrage du programme.
try:
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedMap, CommentedSeq
    from ruamel.yaml.error import MarkedYAMLError, YAMLError
    from ruamel.yaml.scalarstring import LiteralScalarString
    _RUAMEL_DISPONIBLE = True
except ImportError:  # pragma: no cover - dépend de l'installation
    _RUAMEL_DISPONIBLE = False


# ---------------------------------------------------------------------------
# Clés autorisées à chaque niveau
# ---------------------------------------------------------------------------
# Toute autre clé est signalée comme erreur (faute de frappe probable).
# « metadonnees » n'a pas de liste fixe : ses champs dépendent du pack.

CLES_RACINE = ("pack", "options", "metadonnees", "historique", "sections", "introduction",
               "etapes")
#: Options du document (clé « options: », D39) : nom → type attendu.
OPTIONS_DOCUMENT = {"titres_etapes_facultatifs": bool}
CLES_REVISION = ("revision", "date", "auteur", "objet")
CLES_SECTION = ("id", "titre", "blocs")
CLES_ETAPE = ("id", "titre", "blocs", "figure")
CLES_GROUPE = ("groupe", "blocs", "etapes")
CLES_BLOC = ("type", "liste", "texte")
CLES_FIGURE = ("fichier", "titre")

#: Types de valeurs simples acceptés (texte, nombre, booléen, date).
_TYPES_SIMPLES = (str, int, float, bool, datetime.date)


# ---------------------------------------------------------------------------
# Résultat
# ---------------------------------------------------------------------------

@dataclass
class SourceYaml:
    """Ce qu'il faut garder du fichier lu pour pouvoir le réécrire fidèlement.

    Utilisé par ``ecrivain.py`` (éditeur) : le fichier est réécrit en
    modifiant cet arbre YAML, ce qui conserve commentaires, guillemets et
    ordre des champs de tout ce qui n'a pas changé.

    Attributs :
        arbre        : racine YAML lue par ruamel.yaml (mode « rt »).
        noeuds       : numéro → nœud YAML des blocs, sections, étapes et
                       lignes d'historique (champ ``source`` du modèle).
        fin_de_ligne : "\r\n" ou "\n", celle du fichier d'origine.
        bom          : le fichier commençait-il par un BOM UTF-8 ?
    """

    arbre: Any
    noeuds: dict[int, Any] = field(default_factory=dict)
    fin_de_ligne: str = "\n"
    bom: bool = False

    def enregistrer(self, noeud: Any) -> int:
        """Attribue un numéro à un nœud YAML et le retourne."""
        numero = len(self.noeuds) + 1
        while numero in self.noeuds:
            numero += 1
        self.noeuds[numero] = noeud
        return numero


@dataclass
class ResultatLecture:
    """Résultat de la lecture d'un fichier source.

    Attributs :
        document    : document construit. Il est toujours fourni, même si des
                      erreurs ont été trouvées : les parties fautives sont
                      laissées vides, ce qui permet au validateur de
                      poursuivre et de tout signaler en une passe.
        diagnostics : problèmes de forme et de balisage.
        source      : arbre YAML et informations de réécriture (éditeur).
    """

    document: Document
    diagnostics: Diagnostics = field(default_factory=Diagnostics)
    source: SourceYaml | None = None


# ---------------------------------------------------------------------------
# Points d'entrée
# ---------------------------------------------------------------------------

def lire_fichier(chemin: Path | str) -> ResultatLecture:
    """Lit un fichier ``*.mogen.yaml`` et construit le document.

    Paramètres :
        chemin : chemin du fichier source (relatif au dossier courant ou
                 absolu).

    Retour :
        ``ResultatLecture`` ; ``document.chemin_source`` est renseigné, ce qui
        permet de retrouver les images du dossier du document.

    Exceptions :
        ErreurSaisie        : fichier introuvable, illisible, pas en UTF-8,
                              ou YAML syntaxiquement invalide.
        ErreurConfiguration : bibliothèque ruamel.yaml absente.
    """
    chemin = Path(chemin)
    nom = chemin.name
    try:
        # « utf-8-sig » accepte aussi un fichier enregistré avec BOM
        # (cas du Bloc-notes de Windows).
        octets = chemin.read_bytes()
        texte = octets.decode("utf-8-sig")
    except FileNotFoundError:
        raise ErreurSaisie(f"fichier introuvable : {chemin}") from None
    except UnicodeDecodeError as erreur:
        raise ErreurSaisie(
            "le fichier n'est pas encodé en UTF-8. Réenregistrez-le en UTF-8 "
            "(dans le Bloc-notes : « Enregistrer sous », codage « UTF-8 »).",
            Position(nom, _ligne_de_l_octet(chemin, erreur.start)),
        ) from None
    except OSError as erreur:
        raise ErreurSaisie(f"lecture impossible de {chemin} : {erreur.strerror}") from None

    resultat = lire_texte(texte.replace("\r\n", "\n"), nom)
    resultat.document.chemin_source = chemin
    # Conventions du fichier d'origine, reprises à l'enregistrement.
    resultat.source.fin_de_ligne = "\r\n" if b"\r\n" in octets else "\n"
    resultat.source.bom = octets.startswith(b"\xef\xbb\xbf")
    return resultat


def lire_texte(texte: str, nom_fichier: str | None = None) -> ResultatLecture:
    """Construit un document à partir du contenu YAML déjà chargé en mémoire.

    Utile pour les tests et, plus tard, pour la GUI.

    Paramètres :
        texte       : contenu YAML complet.
        nom_fichier : nom affiché dans les diagnostics (facultatif).

    Retour :
        ``ResultatLecture`` (``document.chemin_source`` reste à ``None``).

    Exceptions :
        ErreurSaisie        : YAML syntaxiquement invalide ou fichier vide.
        ErreurConfiguration : bibliothèque ruamel.yaml absente.
    """
    if not _RUAMEL_DISPONIBLE:
        raise ErreurConfiguration(
            "la bibliothèque ruamel.yaml n'est pas installée : lancez "
            "installer_dependances.bat."
        )

    racine = _charger_yaml(texte, nom_fichier)
    source = SourceYaml(arbre=racine)
    lecteur = _Lecteur(nom_fichier, source)
    document = lecteur.lire_racine(racine)
    return ResultatLecture(document, lecteur.diagnostics, source)


# ---------------------------------------------------------------------------
# Chargement YAML
# ---------------------------------------------------------------------------

def _charger_yaml(texte: str, nom_fichier: str | None) -> Any:
    """Analyse la syntaxe YAML et retourne l'arbre ruamel.yaml.

    Le mode « rt » (round-trip) conserve les commentaires et les positions de
    chaque élément ; c'est aussi celui que la GUI utilisera pour réécrire le
    fichier sans perdre les commentaires.

    Exceptions :
        ErreurSaisie : erreur de syntaxe (avec sa ligne), clé en double, ou
                       fichier vide.
    """
    yaml = YAML(typ="rt")
    # Conserver les guillemets : utile pour la réécriture par la GUI, et pour
    # savoir qu'un texte commence après son guillemet (positions exactes).
    yaml.preserve_quotes = True
    try:
        racine = yaml.load(texte)
    except MarkedYAMLError as erreur:
        marque = erreur.problem_mark or erreur.context_mark
        position = Position(nom_fichier, marque.line + 1 if marque else None)
        probleme = (erreur.problem or "").strip()
        if "duplicate key" in probleme or type(erreur).__name__ == "DuplicateKeyError":
            message = "clé en double : chaque clé ne peut apparaître qu'une fois à un même niveau."
        else:
            # Le détail fourni par ruamel.yaml est en anglais : on l'affiche
            # entre parenthèses, après une aide en français sur les causes
            # les plus fréquentes.
            message = (
                "syntaxe YAML invalide. Causes fréquentes : tabulation au lieu "
                "d'espaces, indentation incohérente, « : » ou « # » dans un "
                "texte non entouré de guillemets."
            )
            if probleme:
                message += f" (détail : {probleme})"
        raise ErreurSaisie(message, position) from None
    except YAMLError as erreur:
        raise ErreurSaisie(f"syntaxe YAML invalide ({erreur}).", Position(nom_fichier)) from None

    if racine is None:
        raise ErreurSaisie("le fichier est vide.", Position(nom_fichier))
    return racine


def _ligne_de_l_octet(chemin: Path, indice_octet: int) -> int | None:
    """Numéro de ligne (à partir de 1) contenant l'octet donné, ou ``None``."""
    try:
        return chemin.read_bytes()[:indice_octet].count(b"\n") + 1
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Construction du modèle
# ---------------------------------------------------------------------------

class _Lecteur:
    """Parcourt l'arbre YAML et construit le modèle, en accumulant les diagnostics.

    Classe interne : elle ne sert qu'à partager le nom de fichier et la
    collection de diagnostics entre les méthodes de lecture.
    """

    def __init__(self, nom_fichier: str | None, source: SourceYaml) -> None:
        """Paramètres : nom_fichier — nom affiché dans les diagnostics ;
        source — registre où numéroter les nœuds lus (champ ``source``)."""
        self.nom_fichier = nom_fichier
        self.diagnostics = Diagnostics()
        self.source = source

    # --- positions ----------------------------------------------------------

    def _pos(self, ligne0: int | None, colonne0: int | None = None) -> Position:
        """Position à partir de coordonnées ruamel (comptées à partir de 0)."""
        return Position(
            self.nom_fichier,
            None if ligne0 is None else ligne0 + 1,
            None if colonne0 is None else colonne0 + 1,
        )

    def _pos_noeud(self, noeud: Any) -> Position:
        """Position d'un dictionnaire ou d'une liste YAML."""
        lc = getattr(noeud, "lc", None)
        if lc is None or lc.line is None:
            return Position(self.nom_fichier)
        return self._pos(lc.line)

    def _pos_cle(self, dictionnaire: CommentedMap, cle: str) -> Position:
        """Position d'une clé dans un dictionnaire YAML (ligne de la clé)."""
        try:
            ligne, _colonne = dictionnaire.lc.key(cle)
            return self._pos(ligne)
        except (AttributeError, KeyError, TypeError):
            return self._pos_noeud(dictionnaire)

    def _pos_element(self, liste: CommentedSeq, indice: int) -> Position:
        """Position du n-ième élément d'une liste YAML."""
        try:
            ligne, _colonne = liste.lc.item(indice)
            return self._pos(ligne)
        except (AttributeError, KeyError, TypeError):
            return self._pos_noeud(liste)

    def _origine_texte(self, dictionnaire: CommentedMap, cle: str) -> Position:
        """Position du premier caractère d'un texte, pour ``balisage.analyser``.

        ruamel.yaml donne la position du début de la valeur :
          - texte simple  : premier caractère → position exacte ;
          - texte entre guillemets : le guillemet → colonne + 1 ;
          - bloc littéral « | » : l'indicateur « | » ; le texte commence à
            la ligne suivante, colonne inconnue (indentation).
        """
        try:
            ligne, colonne = dictionnaire.lc.value(cle)
        except (AttributeError, KeyError, TypeError):
            return self._pos_noeud(dictionnaire)
        valeur = dictionnaire[cle]
        if isinstance(valeur, LiteralScalarString):
            return self._pos(ligne + 1)
        style = getattr(valeur, "style", None)  # non fourni pour un texte simple
        if style in ('"', "'"):
            return self._pos(ligne, colonne + 1)
        return self._pos(ligne, colonne)

    # --- contrôles de forme communs -----------------------------------------

    def _verifier_cles(self, dictionnaire: CommentedMap, autorisees: tuple[str, ...],
                       contexte: str) -> None:
        """Signale les clés inconnues d'un dictionnaire.

        Paramètres :
            dictionnaire : dictionnaire YAML à contrôler.
            autorisees   : clés acceptées à ce niveau.
            contexte     : description pour le message (« l'étape 3 »…).
        """
        for cle in dictionnaire:
            if cle not in autorisees:
                self.diagnostics.erreur(
                    f"clé inconnue « {cle} » dans {contexte} ; clés possibles : "
                    f"{', '.join(autorisees)}.",
                    self._pos_cle(dictionnaire, cle),
                )

    def _liste(self, parent: CommentedMap, cle: str, contexte: str) -> CommentedSeq | None:
        """Retourne ``parent[cle]`` s'il s'agit d'une liste, ``None`` sinon.

        Absente ou vide (« cle: » sans rien) → ``None`` sans diagnostic.
        Autre type → erreur.
        """
        valeur = parent.get(cle)
        if valeur is None:
            return None
        if not isinstance(valeur, CommentedSeq):
            self.diagnostics.erreur(
                f"« {cle} » de {contexte} doit être une liste (chaque élément "
                "commence par « - »).",
                self._pos_cle(parent, cle),
            )
            return None
        return valeur

    def _texte(self, parent: CommentedMap, cle: str, contexte: str) -> str:
        """Retourne la valeur texte de ``parent[cle]`` ("" si absente).

        Un nombre ou une date est converti en texte (un titre « 2024 » est
        valide). Une liste ou un dictionnaire est une erreur.
        """
        valeur = parent.get(cle)
        if valeur is None:
            return ""
        if isinstance(valeur, _TYPES_SIMPLES):
            # str() : convertit aussi les chaînes ruamel (LiteralScalarString…)
            # en vraies chaînes Python, pour que le modèle n'en dépende pas.
            return str(valeur)
        self.diagnostics.erreur(
            f"« {cle} » de {contexte} doit être un texte, pas une liste ni un "
            "groupe de champs.",
            self._pos_cle(parent, cle),
        )
        return ""

    def _dictionnaires(self, liste: CommentedSeq, contexte: Callable[[int], str]
                       ) -> list[tuple[int, CommentedMap]]:
        """Éléments d'une liste qui sont des dictionnaires, avec leur numéro.

        Les autres éléments sont signalés et ignorés.

        Paramètres :
            liste    : liste YAML.
            contexte : fonction numéro (à partir de 1) → description
                       (« l'étape 3 »).
        """
        resultat = []
        for indice, element in enumerate(liste):
            if isinstance(element, CommentedMap):
                resultat.append((indice, element))
            else:
                self.diagnostics.erreur(
                    f"{contexte(indice + 1)} doit être un groupe de champs "
                    "(« id: … », « titre: … »…), pas une valeur seule.",
                    self._pos_element(liste, indice),
                )
        return resultat

    # --- lecture des parties du document ------------------------------------

    def lire_racine(self, racine: Any) -> Document:
        """Construit le document à partir de la racine YAML."""
        document = Document()
        if not isinstance(racine, CommentedMap):
            self.diagnostics.erreur(
                "le fichier doit commencer par des sections nommées "
                "(metadonnees:, historique:, sections:, etapes:).",
                self._pos_noeud(racine),
            )
            return document

        self._verifier_cles(racine, CLES_RACINE, "le document")
        self._lire_pack(racine, document)
        self._lire_options(racine, document)
        document.metadonnees = self._lire_metadonnees(racine)
        document.historique = self._lire_historique(racine)
        document.sections = self._lire_sections(racine)
        document.introduction = self._lire_blocs(racine, "l'introduction", "introduction")
        self._numero_etape = 0
        self._numero_groupe = 0
        document.operatoire = self._lire_operatoire(racine, 1, "le document")
        return document

    def _lire_pack(self, racine: CommentedMap, document: Document) -> None:
        """Lit la clé « pack: » (nom du pack du document, D35).

        Absente : ``document.pack`` reste ``None`` (pack par défaut). Une
        valeur qui n'est pas un nom de pack est une erreur ; la clé est
        alors conservée telle quelle à l'enregistrement (voir ``ecrivain``).
        L'existence du pack sur le poste n'est pas contrôlée ici : c'est
        le rôle du catalogue des packs (``pack.CataloguePacks``).
        """
        if "pack" not in racine:
            return
        document.position_pack = self._pos_cle(racine, "pack")
        valeur = racine["pack"]
        if isinstance(valeur, str) and nom_pack_valide(valeur.strip()):
            document.pack = str(valeur).strip()
        else:
            self.diagnostics.erreur(
                f"nom de pack invalide « {valeur} » : nom du dossier du pack (lettres "
                "sans accent, chiffres, « - », « _ », « . »), ex. « pack: exemple ».",
                document.position_pack)

    def _lire_options(self, racine: CommentedMap, document: Document) -> None:
        """Lit la clé « options: » (réglages propres au document, D39).

        Une option inconnue ou de mauvais type est une erreur ; sa valeur est
        alors conservée telle quelle à l'enregistrement (voir ``ecrivain``).
        """
        if "options" not in racine or racine["options"] is None:
            return
        noeud = racine["options"]
        if not isinstance(noeud, CommentedMap):
            self.diagnostics.erreur("« options » doit être un groupe de champs, ex. "
                                    "« titres_etapes_facultatifs: true ».",
                                    self._pos_cle(racine, "options"))
            return
        self._verifier_cles(noeud, tuple(OPTIONS_DOCUMENT), "les options")
        valeur = noeud.get("titres_etapes_facultatifs")
        if valeur is None:
            return
        if not isinstance(valeur, bool):
            self.diagnostics.erreur(
                f"« titres_etapes_facultatifs » doit valoir true ou false ; lu « {valeur} ».",
                self._pos_cle(noeud, "titres_etapes_facultatifs"))
            return
        document.titres_etapes_facultatifs = bool(valeur)

    def _lire_metadonnees(self, racine: CommentedMap) -> Metadonnees:
        """Lit la section « metadonnees » (dictionnaire libre de valeurs simples)."""
        metadonnees = Metadonnees(position=self._pos_cle(racine, "metadonnees")
                                  if "metadonnees" in racine else self._pos_noeud(racine))
        noeud = racine.get("metadonnees")
        if noeud is None:
            return metadonnees
        if not isinstance(noeud, CommentedMap):
            self.diagnostics.erreur(
                "« metadonnees » doit être un groupe de champs (« reference: … », "
                "« titre: … »…).",
                metadonnees.position,
            )
            return metadonnees

        for cle, valeur in noeud.items():
            position = self._pos_cle(noeud, cle)
            metadonnees.positions[cle] = position
            if valeur is not None and not isinstance(valeur, _TYPES_SIMPLES):
                self.diagnostics.erreur(
                    f"la métadonnée « {cle} » doit être une valeur simple (texte, "
                    "nombre ou date).",
                    position,
                )
                continue
            if isinstance(valeur, str):
                valeur = str(valeur)  # chaîne ruamel → chaîne Python
            elif isinstance(valeur, bool):
                valeur = bool(valeur)
            elif isinstance(valeur, int):
                valeur = int(valeur)
            elif isinstance(valeur, float):
                valeur = float(valeur)
            metadonnees.valeurs[cle] = valeur

            # Règle métier : un indice de révision est un texte (« B », « 02 »).
            # Sans guillemets, YAML lit « 02 » comme le nombre 2 : le zéro est
            # perdu sans que l'auteur s'en rende compte.
            if cle == "revision":
                self._avertir_revision_numerique(valeur, position)
        return metadonnees

    def _avertir_revision_numerique(self, valeur: Any, position: Position) -> None:
        """Avertit si un indice de révision a été lu comme un nombre."""
        if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
            self.diagnostics.avertissement(
                f"l'indice de révision est lu comme le nombre {valeur} : écrivez-le "
                "entre guillemets (ex. revision: \"02\") pour qu'il soit conservé "
                "tel quel.",
                position,
            )

    def _lire_historique(self, racine: CommentedMap) -> list[Revision]:
        """Lit la liste « historique »."""
        liste = self._liste(racine, "historique", "le document")
        if liste is None:
            return []

        revisions = []
        for indice, noeud in self._dictionnaires(
                liste, lambda n: f"la ligne {n} de l'historique"):
            contexte = f"la ligne {indice + 1} de l'historique"
            self._verifier_cles(noeud, CLES_REVISION, contexte)
            if "revision" in noeud:
                self._avertir_revision_numerique(noeud["revision"], self._pos_cle(noeud, "revision"))
            revisions.append(Revision(
                indice=self._texte(noeud, "revision", contexte),
                date=self._date(noeud, "date", contexte),
                auteur=self._texte(noeud, "auteur", contexte),
                objet=self._texte(noeud, "objet", contexte),
                position=self._pos_element(liste, indice),
                source=self.source.enregistrer(noeud),
            ))
        return revisions

    def _date(self, parent: CommentedMap, cle: str, contexte: str) -> datetime.date | None:
        """Lit une date au format AAAA-MM-JJ ; ``None`` si absente ou invalide.

        YAML reconnaît lui-même « 2026-10-27 » comme une date. Un autre format
        (« 27/10/2026 ») arrive sous forme de texte : on le signale, car
        l'ordre des révisions sera contrôlé sur ces dates.
        """
        valeur = parent.get(cle)
        if valeur is None:
            return None
        if isinstance(valeur, datetime.datetime):
            return valeur.date()
        if isinstance(valeur, datetime.date):
            return valeur
        self.diagnostics.erreur(
            f"date illisible « {valeur} » dans {contexte} : utilisez le format "
            "AAAA-MM-JJ (ex. 2026-10-27).",
            self._pos_cle(parent, cle),
        )
        return None

    def _lire_sections(self, racine: CommentedMap) -> list[Section]:
        """Lit la liste « sections » (matériel, outillage, EPI…)."""
        liste = self._liste(racine, "sections", "le document")
        if liste is None:
            return []

        sections = []
        for indice, noeud in self._dictionnaires(liste, lambda n: f"la section {n}"):
            contexte = f"la section {indice + 1}"
            self._verifier_cles(noeud, CLES_SECTION, contexte)
            sections.append(Section(
                identifiant=self._texte(noeud, "id", contexte),
                titre=self._texte(noeud, "titre", contexte),
                blocs=self._lire_blocs(noeud, contexte),
                position=self._pos_element(liste, indice),
                source=self.source.enregistrer(noeud),
            ))
        return sections

    def _lire_operatoire(self, parent: CommentedMap, niveau: int,
                         contexte_parent: str) -> list[Etape | Groupe]:
        """Lit une liste « etapes » : étapes et groupes imbriqués (D37).

        Un élément qui porte la clé « groupe: » est un groupe (chapitre…) :
        son titre, ses blocs d'introduction et sa propre liste « etapes ».
        Le résultat est **aplati** en séquence (en-tête du groupe puis son
        contenu), forme du modèle (voir ``modele``).

        Paramètres :
            parent          : racine du document ou nœud d'un groupe.
            niveau          : niveau des groupes de cette liste (1 à la racine).
            contexte_parent : désignation pour les messages.
        """
        liste = self._liste(parent, "etapes", contexte_parent)
        if liste is None:
            return []
        sequence: list[Etape | Groupe] = []
        for indice, noeud in self._dictionnaires(
                liste, lambda n: f"l'élément {n} des étapes de {contexte_parent}"):
            if "groupe" in noeud:
                sequence.extend(self._lire_groupe(liste, indice, noeud, niveau))
                continue
            self._numero_etape += 1
            contexte = f"l'étape {self._numero_etape}"
            self._verifier_cles(noeud, CLES_ETAPE, contexte)
            sequence.append(Etape(
                identifiant=self._texte(noeud, "id", contexte),
                titre=self._texte(noeud, "titre", contexte),
                blocs=self._lire_blocs(noeud, contexte),
                figure=self._lire_figure(noeud, contexte),
                position=self._pos_element(liste, indice),
                source=self.source.enregistrer(noeud),
            ))
        return sequence

    def _lire_groupe(self, liste, indice: int, noeud: CommentedMap,
                     niveau: int) -> list[Etape | Groupe]:
        """Lit un groupe et son contenu : [en-tête, contenu aplati…]."""
        self._numero_groupe += 1
        contexte = f"le groupe {self._numero_groupe}"
        self._verifier_cles(noeud, CLES_GROUPE, contexte)
        position = self._pos_element(liste, indice)
        if niveau > NIVEAUX_MAX:
            self.diagnostics.erreur(
                f"{contexte} est imbriqué trop profondément : au plus {NIVEAUX_MAX} niveaux "
                "de groupes au-dessus des étapes.", position)
        titre = noeud.get("groupe")
        if titre is not None and not isinstance(titre, str):
            self.diagnostics.erreur(f"le titre de {contexte} (« groupe: ») doit être un texte.",
                                    self._pos_cle(noeud, "groupe"))
            titre = str(titre)
        groupe = Groupe(
            niveau=min(niveau, NIVEAUX_MAX),
            titre=(titre or "").strip(),
            blocs=self._lire_blocs(noeud, contexte),
            position=position,
            source=self.source.enregistrer(noeud),
        )
        return [groupe] + self._lire_operatoire(noeud, niveau + 1, contexte)

    def _lire_blocs(self, parent: CommentedMap, contexte_parent: str,
                    cle: str = "blocs") -> list[Bloc]:
        """Lit une liste de blocs, balisage compris.

        Paramètres :
            cle : clé de la liste : « blocs » (étape, section, groupe) ou
                  « introduction » (racine du document, D38).
        """
        liste = self._liste(parent, cle, contexte_parent)
        if liste is None:
            return []

        blocs = []
        for indice, noeud in self._dictionnaires(
                liste, lambda n: f"le bloc {n} de {contexte_parent}"):
            contexte = f"le bloc {indice + 1} de {contexte_parent}"
            self._verifier_cles(noeud, CLES_BLOC, contexte)

            # Les retours à la ligne et espaces de fin sont retirés : un bloc
            # littéral « | » se termine toujours par un retour à la ligne, qui
            # ne doit pas devenir une ligne vide dans le Word.
            texte = self._texte(noeud, "texte", contexte).rstrip()
            resultat = analyser(texte, self._origine_texte(noeud, "texte")
                                if "texte" in noeud else None)
            self.diagnostics.etendre(resultat.diagnostics)

            blocs.append(Bloc(
                type_bloc=self._texte(noeud, "type", contexte),
                contenu=resultat.contenu,
                texte_source=texte,
                position=self._pos_element(liste, indice),
                source=self.source.enregistrer(noeud),
                liste=self._lire_liste(noeud, contexte),
            ))
        return blocs

    def _lire_liste(self, noeud: CommentedMap, contexte: str) -> str | None:
        """Clé « liste: » d'un bloc (D36) : ``None``, ``"puces"`` ou ``"numeros"``.

        Une valeur inconnue est une erreur ; le bloc est alors lu comme un
        texte normal et la clé est conservée telle quelle à l'enregistrement.
        """
        if "liste" not in noeud:
            return None
        valeur = noeud["liste"]
        if isinstance(valeur, str) and valeur.strip() in TYPES_LISTE:
            return valeur.strip()
        self.diagnostics.erreur(
            f"{contexte} : « liste » doit valoir {' ou '.join(TYPES_LISTE)} "
            f"(ou être absente pour un texte normal) ; lu « {valeur} ».",
            self._pos_cle(noeud, "liste"))
        return None

    def _lire_figure(self, parent: CommentedMap, contexte: str) -> Figure | None:
        """Lit la figure facultative d'une étape."""
        noeud = parent.get("figure")
        if noeud is None:
            return None
        position = self._pos_cle(parent, "figure")
        if not isinstance(noeud, CommentedMap):
            self.diagnostics.erreur(
                f"la figure de {contexte} doit avoir deux champs, « fichier: » "
                "et « titre: », écrits en retrait sous « figure: ».",
                position,
            )
            return None
        contexte_figure = f"la figure de {contexte}"
        self._verifier_cles(noeud, CLES_FIGURE, contexte_figure)
        return Figure(
            fichier=self._texte(noeud, "fichier", contexte_figure),
            titre=self._texte(noeud, "titre", contexte_figure),
            position=position,
        )
