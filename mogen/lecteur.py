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
    etapes:       liste de {id, titre, blocs, disposition_figures, figures}
    bloc   = {type, texte}
    figure = {fichier, titre, rotation, recadrage, annotations}
             (rotation, recadrage : D59 ; annotations : D60)
    annotation = {forme, points, couleur, epaisseur, texte, taille, fond}  (fond : D62)
    figures = liste de figures (D58) ; l'ancienne forme « figure: » (une
              seule figure) reste lue, comme une liste d'un élément.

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
    COULEUR_ANNOTATION as COULEUR_PAR_DEFAUT,
    DISPOSITIONS_FIGURES,
    MOTIF_COULEUR,
    POINTS_PAR_FORME,
    Annotation,
    Bloc,
    Document,
    Etape,
    Figure,
    Groupe,
    Metadonnees,
    NIVEAUX_MAX,
    ROTATIONS_FIGURE,
    Revision,
    TYPES_LISTE,
    BLOCS_GENERES,
    COULEUR_SCHEMA,
    ElementSchema,
    FORMES_SCHEMA,
    LiaisonSchema,
    MOTIF_IDENTIFIANT_SCHEMA,
    Schema,
    Section,
    TYPE_BLOC_SCHEMA,
    nom_pack_valide,
)
from .traduction import _, ngettext

# ruamel.yaml est importé de façon à donner un message clair s'il manque,
# au lieu d'un ImportError brut au démarrage du programme.
try:
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedMap, CommentedSeq
    from ruamel.yaml.constructor import RoundTripConstructor
    from ruamel.yaml.representer import RoundTripRepresenter
    from ruamel.yaml.error import MarkedYAMLError, YAMLError
    from ruamel.yaml.scalarstring import LiteralScalarString
    _RUAMEL_DISPONIBLE = True
except ImportError:  # pragma: no cover - dépend de l'installation
    _RUAMEL_DISPONIBLE = False


class DateInexistante(str):
    """Texte d'une date de forme AAAA-MM-JJ qui n'existe pas (« 2026-13-45 »).

    Lue comme du texte (voir ``_ConstructeurTolerant``) : les contrôles la
    signalent comme une date illisible. Classe à part pour que l'écrivain la
    réécrive **telle quelle, sans guillemets** (réécriture fidèle, D26) : un
    texte ordinaire qui ressemble à une date serait mis entre guillemets.
    """


if _RUAMEL_DISPONIBLE:
    class _ConstructeurTolerant(RoundTripConstructor):
        """Constructeur ruamel.yaml qui lit une **date inexistante** comme du texte.

        YAML reconnaît « 2026-13-45 » comme une date (forme AAAA-MM-JJ) et
        ruamel.yaml lève alors une ``ValueError`` brute (« month must be in
        1..12 ») qui arrêtait la lecture avec un traceback (défaut corrigé en
        1.4.2, trouvé en écrivant l'exemple EXP099). Lue comme texte, la
        valeur est signalée par les contrôles habituels (« date illisible »,
        avec sa ligne) sans bloquer la lecture du reste du document.
        """

        def construct_yaml_timestamp(self, node, *arguments, **options):
            """Date ou horodatage YAML ; texte brut si la date n'existe pas."""
            try:
                return super().construct_yaml_timestamp(node, *arguments, **options)
            except ValueError:
                return DateInexistante(self.construct_scalar(node))

    _ConstructeurTolerant.add_constructor("tag:yaml.org,2002:timestamp",
                                          _ConstructeurTolerant.construct_yaml_timestamp)

    def _representer_date_inexistante(representer, valeur):
        """Réécrit une ``DateInexistante`` comme elle a été lue (sans guillemets) :
        avec l'étiquette « timestamp », YAML la reconnaît implicitement et
        l'écrit en style simple."""
        return representer.represent_scalar("tag:yaml.org,2002:timestamp", str(valeur))

    # Représentation enregistrée sur la classe : l'écrivain (ecrivain.py) crée
    # son propre objet YAML « rt », qui utilise ce même représentant.
    RoundTripRepresenter.add_representer(DateInexistante, _representer_date_inexistante)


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
# « figure » : ancienne forme (une figure), toujours lue (D58).
CLES_ETAPE = ("id", "titre", "blocs", "disposition_figures", "figure", "figures")
CLES_GROUPE = ("groupe", "blocs", "etapes")
CLES_BLOC = ("type", "liste", "genere", "texte", "schema")
CLES_FIGURE = ("fichier", "titre", "rotation", "recadrage", "annotations")
CLES_ANNOTATION = ("forme", "points", "couleur", "epaisseur", "texte", "taille", "fond")
# Schéma bloc (D68) : contenu de la clé « schema: » d'un bloc.
CLES_SCHEMA = ("titre", "elements", "liaisons")
CLES_ELEMENT_SCHEMA = ("id", "forme", "position", "taille", "texte", "couleur", "fond")
CLES_LIAISON_SCHEMA = ("de", "vers", "couleur")
#: Taille d'un élément de schéma acceptée par le lecteur (mm) : au-delà,
#: c'est une faute de saisie (une page A4 fait 210 mm de large).
TAILLE_MAX_SCHEMA = 1000.0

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
        raise ErreurSaisie(_("fichier introuvable : {chemin}").format(chemin=chemin)) from None
    except UnicodeDecodeError as erreur:
        raise ErreurSaisie(
            _("le fichier n'est pas encodé en UTF-8. Réenregistrez-le en UTF-8 (dans le "
              "Bloc-notes : « Enregistrer sous », codage « UTF-8 »)."),
            Position(nom, _ligne_de_l_octet(chemin, erreur.start)),
        ) from None
    except OSError as erreur:
        raise ErreurSaisie(_("lecture impossible de {chemin} : {detail}").format(
                               chemin=chemin, detail=erreur.strerror)) from None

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
            _("la bibliothèque ruamel.yaml n'est pas installée : lancez "
              "installer_dependances.bat.")
        )

    racine = _charger_yaml(texte, nom_fichier)
    source = SourceYaml(arbre=racine)
    lecteur = _Lecteur(nom_fichier, source)
    document = lecteur.lire_racine(racine)
    return ResultatLecture(document, lecteur.diagnostics, source)


# ---------------------------------------------------------------------------
# Chargement YAML
# ---------------------------------------------------------------------------

def _complement(groupe: str) -> str:
    """Complément « de … » d'un groupe nominal, avec la contraction du français.

    « le bloc 2 de l'étape 5 » → « du bloc 2 de l'étape 5 » ; « la figure 1 »
    → « de la figure 1 » ; « l'étape 3 » → « de l'étape 3 ». Sert aux
    messages qui emboîtent des contextes (« l'élément 1 du schéma du bloc 2 »,
    et non « du schéma de le bloc 2 »).

    Langues traduites (D72) : le complément est la traduction de « de
    {groupe} » (anglais « of {groupe} »), sans contraction ; la contraction
    ci-dessous ne vaut que pour le français, langue source (texte non traduit).
    """
    # Traducteurs : complément d'un groupe nominal (« of {groupe} » en anglais).
    traduit = _("de {groupe}")
    if traduit != "de {groupe}":
        return traduit.format(groupe=groupe)
    if groupe.startswith("le "):
        return "du " + groupe[3:]
    if groupe.startswith("les "):
        return "des " + groupe[4:]
    return "de " + groupe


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
    # Date inexistante (« 2026-13-45 ») lue comme du texte, pas d'exception
    # brute (voir _ConstructeurTolerant).
    yaml.Constructor = _ConstructeurTolerant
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
            message = _("clé en double : chaque clé ne peut apparaître qu'une fois à un même "
                        "niveau.")
        else:
            # Le détail fourni par ruamel.yaml est en anglais : on l'affiche
            # entre parenthèses, après une aide en français sur les causes
            # les plus fréquentes.
            message = _("syntaxe YAML invalide. Causes fréquentes : tabulation au lieu d'espaces, "
                  "indentation incohérente, « : » ou « # » dans un texte non entouré de "
                  "guillemets.")
            if probleme:
                message += _(" (détail : {probleme})").format(probleme=probleme)
        raise ErreurSaisie(message, position) from None
    except YAMLError as erreur:
        raise ErreurSaisie(_("syntaxe YAML invalide ({erreur}).").format(erreur=erreur), Position(nom_fichier)) from None

    if racine is None:
        raise ErreurSaisie(_("le fichier est vide."), Position(nom_fichier))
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
                    _("clé inconnue « {cle} » dans {contexte} ; clés possibles : {autorisees}.").format(
                        cle=cle, contexte=contexte, autorisees=', '.join(autorisees)),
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
                _("« {cle} » de {contexte} doit être une liste (chaque élément commence par « - "
                  "»).").format(cle=cle, contexte=contexte),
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
            _("« {cle} » de {contexte} doit être un texte, pas une liste ni un groupe de champs.").format(
                cle=cle, contexte=contexte),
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
                    _("{contexte} doit être un groupe de champs (« id: … », « titre: … »…), pas "
                      "une valeur seule.").format(contexte=contexte(indice + 1)),
                    self._pos_element(liste, indice),
                )
        return resultat

    # --- lecture des parties du document ------------------------------------

    def lire_racine(self, racine: Any) -> Document:
        """Construit le document à partir de la racine YAML."""
        document = Document()
        if not isinstance(racine, CommentedMap):
            self.diagnostics.erreur(
                _("le fichier doit commencer par des sections nommées (metadonnees:, "
                  "historique:, sections:, etapes:)."),
                self._pos_noeud(racine),
            )
            return document

        self._verifier_cles(racine, CLES_RACINE, _("le document"))
        self._lire_pack(racine, document)
        self._lire_options(racine, document)
        document.metadonnees = self._lire_metadonnees(racine)
        document.historique = self._lire_historique(racine)
        document.sections = self._lire_sections(racine)
        document.introduction = self._lire_blocs(racine, "l'introduction", "introduction")
        self._numero_etape = 0
        self._numero_groupe = 0
        document.operatoire = self._lire_operatoire(racine, 1, _("le document"))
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
                _("nom de pack invalide « {valeur} » : nom du dossier du pack (lettres sans "
                  "accent, chiffres, « - », « _ », « . »), ex. « pack: exemple ».").format(
                    valeur=valeur),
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
            self.diagnostics.erreur(_("« options » doit être un groupe de champs, ex. « "
                                      "titres_etapes_facultatifs: true »."),
                                    self._pos_cle(racine, "options"))
            return
        self._verifier_cles(noeud, tuple(OPTIONS_DOCUMENT), _("les options"))
        valeur = noeud.get("titres_etapes_facultatifs")
        if valeur is None:
            return
        if not isinstance(valeur, bool):
            self.diagnostics.erreur(
                _("« titres_etapes_facultatifs » doit valoir true ou false ; lu « {valeur} ».").format(
                    valeur=valeur),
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
                _("« metadonnees » doit être un groupe de champs (« reference: … », « titre: … "
                  "»…)."),
                metadonnees.position,
            )
            return metadonnees

        for cle, valeur in noeud.items():
            position = self._pos_cle(noeud, cle)
            metadonnees.positions[cle] = position
            if valeur is not None and not isinstance(valeur, _TYPES_SIMPLES):
                self.diagnostics.erreur(
                    _("la métadonnée « {cle} » doit être une valeur simple (texte, nombre ou "
                      "date).").format(cle=cle),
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
                _("l'indice de révision est lu comme le nombre {valeur} : écrivez-le entre "
                  "guillemets (ex. revision: \"02\") pour qu'il soit conservé tel quel.").format(
                    valeur=valeur),
                position,
            )

    def _lire_historique(self, racine: CommentedMap) -> list[Revision]:
        """Lit la liste « historique »."""
        liste = self._liste(racine, "historique", _("le document"))
        if liste is None:
            return []

        revisions = []
        for indice, noeud in self._dictionnaires(
                liste, lambda n: _("la ligne {n} de l'historique").format(n=n)):
            contexte = _("la ligne {numero} de l'historique").format(numero=indice + 1)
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
            _("date illisible « {valeur} » dans {contexte} : utilisez le format AAAA-MM-JJ (ex. "
              "2026-10-27).").format(valeur=valeur, contexte=contexte),
            self._pos_cle(parent, cle),
        )
        return None

    def _lire_sections(self, racine: CommentedMap) -> list[Section]:
        """Lit la liste « sections » (matériel, outillage, EPI…)."""
        liste = self._liste(racine, "sections", _("le document"))
        if liste is None:
            return []

        sections = []
        for indice, noeud in self._dictionnaires(liste, lambda n: _("la section {n}").format(n=n)):
            contexte = _("la section {numero}").format(numero=indice + 1)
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
                liste, lambda n: _("l'élément {n} des étapes de {contexte_parent}").format(
                                     n=n, contexte_parent=contexte_parent)):
            if "groupe" in noeud:
                sequence.extend(self._lire_groupe(liste, indice, noeud, niveau))
                continue
            self._numero_etape += 1
            contexte = _("l'étape {numero_etape}").format(numero_etape=self._numero_etape)
            self._verifier_cles(noeud, CLES_ETAPE, contexte)
            sequence.append(Etape(
                identifiant=self._texte(noeud, "id", contexte),
                titre=self._texte(noeud, "titre", contexte),
                blocs=self._lire_blocs(noeud, contexte),
                figures=self._lire_figures(noeud, contexte),
                position=self._pos_element(liste, indice),
                source=self.source.enregistrer(noeud),
                disposition_figures=self._lire_disposition(noeud, contexte),
            ))
        return sequence

    def _lire_groupe(self, liste, indice: int, noeud: CommentedMap,
                     niveau: int) -> list[Etape | Groupe]:
        """Lit un groupe et son contenu : [en-tête, contenu aplati…]."""
        self._numero_groupe += 1
        contexte = _("le groupe {numero_groupe}").format(numero_groupe=self._numero_groupe)
        self._verifier_cles(noeud, CLES_GROUPE, contexte)
        position = self._pos_element(liste, indice)
        if niveau > NIVEAUX_MAX:
            self.diagnostics.erreur(
                _("{contexte} est imbriqué trop profondément : au plus {maximum} niveaux de "
                  "groupes au-dessus des étapes.").format(
                    contexte=contexte, maximum=NIVEAUX_MAX), position)
        titre = noeud.get("groupe")
        if titre is not None and not isinstance(titre, str):
            self.diagnostics.erreur(_("le titre de {contexte} (« groupe: ») doit être un texte.").format(
                                        contexte=contexte),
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
                liste, lambda n: _("le bloc {n} de {contexte_parent}").format(
                                     n=n, contexte_parent=contexte_parent)):
            contexte = _("le bloc {numero} de {contexte_parent}").format(
                           numero=indice + 1, contexte_parent=contexte_parent)
            self._verifier_cles(noeud, CLES_BLOC, contexte)

            # Les retours à la ligne et espaces de fin sont retirés : un bloc
            # littéral « | » se termine toujours par un retour à la ligne, qui
            # ne doit pas devenir une ligne vide dans le Word.
            texte = self._texte(noeud, "texte", contexte).rstrip()
            resultat = analyser(texte, self._origine_texte(noeud, "texte")
                                if "texte" in noeud else None)
            self.diagnostics.etendre(resultat.diagnostics)

            bloc = Bloc(
                type_bloc=self._texte(noeud, "type", contexte),
                contenu=resultat.contenu,
                texte_source=texte,
                position=self._pos_element(liste, indice),
                source=self.source.enregistrer(noeud),
                liste=self._lire_liste(noeud, contexte),
                genere=self._lire_genere(noeud, contexte),
            )
            self._lire_schema(noeud, bloc, contexte)
            blocs.append(bloc)
        return blocs

    # --- schéma bloc (D68) ----------------------------------------------------

    def _lire_schema(self, noeud: CommentedMap, bloc: Bloc, contexte: str) -> None:
        """Clé « schema: » d'un bloc (D68) : remplit ``bloc.schema``.

        Règles de forme :
        - un bloc qui porte « schema: » est un schéma : son type est
          ``TYPE_BLOC_SCHEMA`` (« type: » absent ou égal à « schema ») ;
          un autre type est une erreur (le type est alors forcé) ;
        - « type: schema » sans « schema: » donne un schéma vide (signalé
          par le validateur) ;
        - un schéma n'a ni texte, ni liste, ni « genere » : erreur, ces clés
          sont ignorées (et conservées dans le fichier) ;
        - un élément ou une liaison mal formés sont signalés et **non lus** ;
          ils restent dans le fichier (l'écrivain ne retire que les nœuds
          qu'il connaît), comme les annotations (D60).
        """
        if "schema" not in noeud and bloc.type_bloc.strip() != TYPE_BLOC_SCHEMA:
            return
        if bloc.type_bloc.strip() not in ("", TYPE_BLOC_SCHEMA):
            self.diagnostics.erreur(
                _("{contexte} porte un schéma (« schema: ») : son type doit être « "
                  "{type_attendu} » ; lu « {type_bloc} ».").format(
                    contexte=contexte, type_attendu=TYPE_BLOC_SCHEMA, type_bloc=bloc.type_bloc),
                self._pos_cle(noeud, "type"))
        bloc.type_bloc = TYPE_BLOC_SCHEMA
        for cle in ("texte", "liste", "genere"):
            if cle in noeud:
                self.diagnostics.erreur(
                    _("{contexte} est un schéma bloc : la clé « {cle} » n'a pas de sens ici "
                      "(ignorée).").format(contexte=contexte, cle=cle), self._pos_cle(noeud, cle))
        bloc.contenu, bloc.texte_source, bloc.liste, bloc.genere = [], "", None, None
        schema = Schema()
        bloc.schema = schema
        valeur = noeud.get("schema")
        if valeur is None:
            return
        if not isinstance(valeur, CommentedMap):
            self.diagnostics.erreur(
                _("« schema » {complement} doit être un groupe de champs (« elements: », « "
                  "liaisons: »…).").format(complement=_complement(contexte)), self._pos_cle(noeud, "schema"))
            return
        ici = _("le schéma {complement}").format(complement=_complement(contexte))
        self._verifier_cles(valeur, CLES_SCHEMA, ici)
        schema.titre = self._texte(valeur, "titre", ici).strip()
        elements = self._liste(valeur, "elements", ici)
        if elements is not None:
            for rang, element in self._dictionnaires(
                    elements, lambda n: _("l'élément {n} du schéma {complement}").format(
                                            n=n, complement=_complement(contexte))):
                lu = self._element_schema(element,
                                          _("l'élément {numero} du schéma {complement}").format(
                                              numero=rang + 1, complement=_complement(contexte)),
                                          self._pos_element(elements, rang))
                if lu is not None:
                    schema.elements.append(lu)
        liaisons = self._liste(valeur, "liaisons", ici)
        if liaisons is not None:
            for rang, liaison in self._dictionnaires(
                    liaisons, lambda n: _("la liaison {n} du schéma {complement}").format(
                                            n=n, complement=_complement(contexte))):
                lue = self._liaison_schema(liaison, _("la liaison {numero} du schéma {complement}").format(
                                                        numero=rang + 1, complement=_complement(contexte)), self._pos_element(liaisons, rang))
                if lue is not None:
                    schema.liaisons.append(lue)

    def _couple(self, noeud: CommentedMap, cle: str) -> tuple[float, float] | None:
        """« [a, b] » : deux nombres (pas des booléens) ; ``None`` sinon."""
        valeur = noeud.get(cle)
        if (isinstance(valeur, CommentedSeq) and len(valeur) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in valeur)):
            return float(valeur[0]), float(valeur[1])
        return None

    def _couleur_schema(self, noeud: CommentedMap, cle: str, contexte: str,
                        defaut: str) -> str | None:
        """Couleur « #RRGGBB » d'un élément ou d'une liaison ; ``defaut`` si
        absente, ``None`` (avec erreur) si mal écrite."""
        couleur = self._texte(noeud, cle, contexte).strip()
        if cle not in noeud:
            return defaut
        if couleur and not MOTIF_COULEUR.fullmatch(couleur):
            self.diagnostics.erreur(
                _("{contexte} : couleur « {couleur} » invalide ; forme attendue « #RRGGBB » (ex. "
                  "« #0E7C86 »).").format(contexte=contexte, couleur=couleur), self._pos_cle(noeud, cle))
            return None
        return couleur

    def _element_schema(self, noeud: CommentedMap, contexte: str,
                        position: Position) -> ElementSchema | None:
        """Un élément de schéma ; ``None`` (avec erreur) s'il est mal formé.

        Fond absent = sans fond (le fichier écrit toujours le fond d'un
        élément qui en a un) ; couleur absente = anthracite par défaut.
        """
        self._verifier_cles(noeud, CLES_ELEMENT_SCHEMA, contexte)
        identifiant = self._texte(noeud, "id", contexte).strip()
        if not MOTIF_IDENTIFIANT_SCHEMA.fullmatch(identifiant):
            self.diagnostics.erreur(
                _("{contexte} : identifiant « {identifiant} » invalide ou absent (« id: » : "
                  "minuscules sans accent, chiffres et tirets, commençant par une lettre).").format(
                    contexte=contexte, identifiant=identifiant),
                self._pos_cle(noeud, "id") if "id" in noeud else position)
            return None
        forme = self._texte(noeud, "forme", contexte).strip()
        if forme not in FORMES_SCHEMA:
            self.diagnostics.erreur(
                _("{contexte} : forme « {forme} » inconnue ; formes possibles : {possibles}.").format(
                    contexte=contexte, forme=forme, possibles=', '.join(FORMES_SCHEMA)),
                self._pos_cle(noeud, "forme") if "forme" in noeud else position)
            return None
        coin = self._couple(noeud, "position")
        if coin is None:
            self.diagnostics.erreur(
                _("{contexte} : « position » doit être [x, y], deux nombres (millimètres, coin "
                  "haut gauche).").format(contexte=contexte), self._pos_cle(noeud, "position")
                if "position" in noeud else position)
            return None
        taille = self._couple(noeud, "taille")
        if taille is None or not all(0 < v <= TAILLE_MAX_SCHEMA for v in taille):
            self.diagnostics.erreur(
                _("{contexte} : « taille » doit être [largeur, hauteur], deux nombres positifs "
                  "(millimètres, {maximum:g} au plus).").format(
                    contexte=contexte, maximum=TAILLE_MAX_SCHEMA),
                self._pos_cle(noeud, "taille") if "taille" in noeud else position)
            return None
        couleur = self._couleur_schema(noeud, "couleur", contexte, COULEUR_SCHEMA)
        fond = self._couleur_schema(noeud, "fond", contexte, "")
        if couleur is None or fond is None:
            return None
        return ElementSchema(
            identifiant=identifiant, forme=forme, x=coin[0], y=coin[1],
            largeur=taille[0], hauteur=taille[1],
            texte=self._texte(noeud, "texte", contexte).rstrip(),
            couleur=couleur or COULEUR_SCHEMA, fond=fond,
            position=position, source=self.source.enregistrer(noeud))

    def _liaison_schema(self, noeud: CommentedMap, contexte: str,
                        position: Position) -> LiaisonSchema | None:
        """Une liaison de schéma ; ``None`` (avec erreur) si elle est mal formée.
        L'existence des éléments reliés est contrôlée par le validateur."""
        self._verifier_cles(noeud, CLES_LIAISON_SCHEMA, contexte)
        de = self._texte(noeud, "de", contexte).strip()
        vers = self._texte(noeud, "vers", contexte).strip()
        if not de or not vers:
            self.diagnostics.erreur(
                _("{contexte} : « de » et « vers » (identifiants des éléments reliés) sont "
                  "obligatoires.").format(contexte=contexte), position)
            return None
        couleur = self._couleur_schema(noeud, "couleur", contexte, COULEUR_SCHEMA)
        if couleur is None:
            return None
        return LiaisonSchema(de=de, vers=vers, couleur=couleur or COULEUR_SCHEMA,
                             position=position, source=self.source.enregistrer(noeud))

    def _lire_genere(self, noeud: CommentedMap, contexte: str) -> str | None:
        """Clé « genere: » d'un bloc (D67) : ``None`` ou une valeur de
        ``BLOCS_GENERES``. Valeur inconnue : erreur, bloc lu comme ordinaire,
        clé conservée à l'enregistrement."""
        if "genere" not in noeud:
            return None
        valeur = noeud["genere"]
        if isinstance(valeur, str) and valeur.strip() in BLOCS_GENERES:
            return valeur.strip()
        self.diagnostics.erreur(
            _("{contexte} : « genere » doit valoir {possibles} ; lu « {valeur} ».").format(
                contexte=contexte, possibles=_(" ou ").join(BLOCS_GENERES), valeur=valeur), self._pos_cle(noeud, "genere"))
        return None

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
            _("{contexte} : « liste » doit valoir {possibles} (ou être absente pour un texte "
              "normal) ; lu « {valeur} ».").format(
                contexte=contexte, possibles=_(" ou ").join(TYPES_LISTE), valeur=valeur),
            self._pos_cle(noeud, "liste"))
        return None

    def _lire_disposition(self, noeud: CommentedMap, contexte: str) -> str | None:
        """Clé « disposition_figures: » d'une étape (D58) : ``None`` ou une valeur
        de ``DISPOSITIONS_FIGURES``.

        Absente : ``None`` (disposition du pack). Valeur inconnue : erreur ;
        l'étape suit alors le pack et la clé est conservée telle quelle à
        l'enregistrement (règle générale de l'écrivain).
        """
        if "disposition_figures" not in noeud:
            return None
        valeur = noeud["disposition_figures"]
        if isinstance(valeur, str) and valeur.strip() in DISPOSITIONS_FIGURES:
            return valeur.strip()
        self.diagnostics.erreur(
            _("{contexte} : « disposition_figures » doit valoir {possibles} (ou être "
              "absente : disposition du pack) ; lu « {valeur} ».").format(
                contexte=contexte, possibles=_(" ou ").join(DISPOSITIONS_FIGURES), valeur=valeur),
            self._pos_cle(noeud, "disposition_figures"))
        return None

    def _lire_figures(self, parent: CommentedMap, contexte: str) -> list[Figure]:
        """Lit les figures d'une étape : liste « figures: » et/ou ancienne « figure: ».

        Les deux clés dans la même étape : erreur (le fichier a été retouché à
        la main), mais **aucune figure n'est perdue** : celle de « figure: »
        vient en premier, puis la liste.
        """
        figures: list[Figure] = []
        if "figure" in parent:
            unique = self._lire_figure_unique(parent, contexte)
            if unique is not None:
                figures.append(unique)
            if "figures" in parent:
                self.diagnostics.erreur(
                    _("{contexte} a à la fois « figure: » et « figures: » : gardez seulement la "
                      "liste « figures: » (une figure par élément « - »).").format(
                        contexte=contexte),
                    self._pos_cle(parent, "figure"))
        liste = self._liste(parent, "figures", contexte)
        if liste is None:
            return figures
        for indice, noeud in self._dictionnaires(
                liste, lambda n: _("la figure {n} de {contexte}").format(n=n, contexte=contexte)):
            contexte_figure = _("la figure {numero} de {contexte}").format(
                                  numero=indice + 1, contexte=contexte)
            figures.append(self._figure(noeud, contexte_figure, self._pos_element(liste, indice)))
        return figures

    def _lire_figure_unique(self, parent: CommentedMap, contexte: str) -> Figure | None:
        """Ancienne forme « figure: » (avant D58) : une seule figure."""
        noeud = parent.get("figure")
        if noeud is None:
            return None
        position = self._pos_cle(parent, "figure")
        if not isinstance(noeud, CommentedMap):
            self.diagnostics.erreur(
                _("la figure de {contexte} doit avoir deux champs, « fichier: » et « titre: », "
                  "écrits en retrait sous « figure: ».").format(contexte=contexte),
                position,
            )
            return None
        return self._figure(noeud, _("la figure de {contexte}").format(contexte=contexte), position)

    def _figure(self, noeud: CommentedMap, contexte_figure: str, position: Position) -> Figure:
        """Champs d'une figure ; son nœud est numéroté (réécriture fidèle, D26)."""
        self._verifier_cles(noeud, CLES_FIGURE, contexte_figure)
        return Figure(
            fichier=self._texte(noeud, "fichier", contexte_figure),
            titre=self._texte(noeud, "titre", contexte_figure),
            position=position,
            source=self.source.enregistrer(noeud),
            rotation=self._lire_rotation(noeud, contexte_figure),
            recadrage=self._lire_recadrage(noeud, contexte_figure),
            annotations=self._lire_annotations(noeud, contexte_figure),
        )

    def _lire_annotations(self, noeud: CommentedMap, contexte: str) -> list[Annotation]:
        """Liste « annotations: » d'une figure (D60).

        Une annotation mal formée (forme inconnue, points incorrects…) est
        signalée et **non lue** : elle reste dans le fichier tel quel, pour
        être corrigée (l'écrivain ne retire que les nœuds qu'il connaît).
        """
        liste = self._liste(noeud, "annotations", contexte)
        if liste is None:
            return []
        annotations = []
        for indice, element in self._dictionnaires(
                liste, lambda n: _("l'annotation {n} de {contexte}").format(n=n, contexte=contexte)):
            lue = self._annotation(element, _("l'annotation {numero} de {contexte}").format(
                                                numero=indice + 1, contexte=contexte),
                                   self._pos_element(liste, indice))
            if lue is not None:
                annotations.append(lue)
        return annotations

    def _annotation(self, noeud: CommentedMap, contexte: str,
                    position: Position) -> Annotation | None:
        """Une annotation ; ``None`` (avec erreur) si elle est mal formée."""
        self._verifier_cles(noeud, CLES_ANNOTATION, contexte)
        forme = self._texte(noeud, "forme", contexte).strip()
        if forme not in POINTS_PAR_FORME:
            self.diagnostics.erreur(
                _("{contexte} : forme « {forme} » inconnue ; formes possibles : "
                  "{possibles}.").format(
                    contexte=contexte, forme=forme, possibles=', '.join(POINTS_PAR_FORME)), self._pos_cle(noeud, "forme"))
            return None
        attendus = POINTS_PAR_FORME[forme]
        brut = noeud.get("points")
        points = []
        if isinstance(brut, CommentedSeq):
            for point in brut:
                if (isinstance(point, CommentedSeq) and len(point) == 2
                        and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                for v in point)):
                    points.append((float(point[0]), float(point[1])))
        if len(points) != attendus or (isinstance(brut, CommentedSeq) and len(brut) != attendus):
            self.diagnostics.erreur(
                ngettext("{contexte} : « points » doit contenir {n} point [x, y] (fractions "
                         "de l'image) pour la forme « {forme} ».",
                         "{contexte} : « points » doit contenir {n} points [x, y] (fractions "
                         "de l'image) pour la forme « {forme} ».", attendus).format(
                    contexte=contexte, n=attendus, forme=forme),
                self._pos_cle(noeud, "points"))
            return None
        couleur = self._texte(noeud, "couleur", contexte).strip() or COULEUR_PAR_DEFAUT
        if not MOTIF_COULEUR.fullmatch(couleur):
            self.diagnostics.erreur(
                _("{contexte} : couleur « {couleur} » invalide ; forme attendue « #RRGGBB » (ex. "
                  "« #0E7C86 »).").format(contexte=contexte, couleur=couleur), self._pos_cle(noeud, "couleur"))
            return None
        # Couleur gardée telle qu'écrite (majuscules ou minuscules) : pas de
        # réécriture du fichier pour une simple différence de casse.
        annotation = Annotation(forme=forme, points=points, couleur=couleur,
                                position=position, source=self.source.enregistrer(noeud))
        for cle in ("epaisseur", "taille"):
            if cle in noeud:
                valeur = noeud[cle]
                if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) \
                        or not 0 < valeur <= 0.5:
                    self.diagnostics.erreur(
                        _("{contexte} : « {cle} » doit être un nombre entre 0 et 0,5 (fraction "
                          "de la diagonale de l'image) ; lu « {valeur} ».").format(
                            contexte=contexte, cle=cle, valeur=valeur),
                        self._pos_cle(noeud, cle))
                    return None
                setattr(annotation, cle, float(valeur))
        fond = self._texte(noeud, "fond", contexte).strip()
        if fond and not MOTIF_COULEUR.fullmatch(fond):
            self.diagnostics.erreur(
                _("{contexte} : couleur de fond « {fond} » invalide ; forme attendue « #RRGGBB » "
                  "(ex. « #FFFFFF »).").format(contexte=contexte, fond=fond), self._pos_cle(noeud, "fond"))
            return None
        annotation.fond = fond
        annotation.texte = self._texte(noeud, "texte", contexte)
        if forme == "texte" and not annotation.texte.strip():
            self.diagnostics.erreur(_("{contexte} : texte vide.").format(contexte=contexte), position)
            return None
        return annotation

    def _lire_rotation(self, noeud: CommentedMap, contexte: str) -> int:
        """Clé « rotation: » d'une figure (D59) : 0, 90, 180 ou 270 (sens horaire).

        Valeur refusée : erreur, image non tournée ; la valeur écrite est
        conservée à l'enregistrement (règle générale de l'écrivain).
        """
        if "rotation" not in noeud:
            return 0
        valeur = noeud["rotation"]
        if isinstance(valeur, int) and not isinstance(valeur, bool) and valeur in ROTATIONS_FIGURE:
            return valeur
        self.diagnostics.erreur(
            _("{contexte} : « rotation » doit valoir 0, 90, 180 ou 270 (degrés, sens des "
              "aiguilles d'une montre) ; lu « {valeur} ».").format(
                contexte=contexte, valeur=valeur), self._pos_cle(noeud, "rotation"))
        return 0

    def _lire_recadrage(self, noeud: CommentedMap,
                        contexte: str) -> tuple[float, float, float, float] | None:
        """Clé « recadrage: [gauche, haut, droite, bas] » d'une figure (D59).

        Quatre nombres de 0 à 1 (fractions de l'image tournée), gauche < droite
        et haut < bas. Sinon : erreur, image entière ; valeur conservée.
        """
        if "recadrage" not in noeud:
            return None
        valeur = noeud["recadrage"]
        if (isinstance(valeur, CommentedSeq) and len(valeur) == 4
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in valeur)):
            gauche, haut, droite, bas = (float(v) for v in valeur)
            if 0 <= gauche < droite <= 1 and 0 <= haut < bas <= 1:
                return gauche, haut, droite, bas
        self.diagnostics.erreur(
            _("{contexte} : « recadrage » doit être [gauche, haut, droite, bas], quatre nombres "
              "de 0 à 1 (fractions de l'image) avec gauche < droite et haut < bas ; lu « "
              "{valeur} ».").format(contexte=contexte, valeur=valeur), self._pos_cle(noeud, "recadrage"))
        return None
