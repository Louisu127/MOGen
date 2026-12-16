"""
ecrivain.py — Enregistrement d'un document dans son fichier ``*.mogen.yaml``.

Rôle du module
--------------
Écrire le document du modèle dans le fichier source, par **réécriture
fidèle** (décision D26) : seules les parties modifiées changent ; les
commentaires, les guillemets, l'ordre des champs et le texte des blocs non
modifiés restent exactement tels qu'ils étaient. Un document ouvert puis
enregistré sans modification produit un fichier identique octet pour octet.

Place dans l'architecture
-------------------------
    fichier ──[lecteur]──► Document + SourceYaml (arbre YAML d'origine)
                               │ édition (GUI)
                               ▼
    fichier ◄──[ecrivain]── Document + SourceYaml

Dépend de ``ruamel.yaml``, ``modele``, ``balisage`` et ``lecteur``
(classe ``SourceYaml``). Utilisé par l'interface ; la ligne de commande
n'écrit pas de fichier source.

Principe
--------
Plutôt que de produire un nouveau YAML à partir du modèle, on **met à jour
l'arbre YAML lu** (``SourceYaml.arbre``) pour qu'il corresponde au modèle,
puis on l'écrit. Chaque bloc, section, étape ou ligne d'historique du modèle
porte le numéro de son nœud d'origine (champ ``source``) : un élément
déplacé, même d'une étape à une autre, retrouve son nœud et ses
commentaires.

Règles de mise à jour (choix non évidents)
------------------------------------------
- Une valeur n'est réécrite que si elle a changé (comparaison de valeur) :
  « titre: "Avec guillemets" » reste entre guillemets s'il n'a pas changé.
- Le texte d'un bloc n'est réécrit que si son **contenu** a changé (même
  segments, mêmes styles, mêmes références) ; sinon le texte d'origine est
  gardé, avec son balisage exact. Un texte réécrit l'est par
  ``balisage.serialiser`` ; s'il contient des retours à la ligne, il est
  écrit en bloc littéral « | ».
- Ce que le lecteur n'a pas pu interpréter n'est **jamais supprimé** : clé
  inconnue (« titr: »), date illisible, figure mal formée, métadonnée à
  valeur non simple. L'utilisateur garde ainsi la main pour corriger.
- Nouveaux champs : insérés à leur place habituelle (ex. « titre » après
  « id ») ; nouveaux éléments : ajoutés sans commentaire.
- Un nœud ne peut servir qu'à un seul élément : un élément dupliqué qui
  aurait gardé le numéro de son original reçoit un nœud neuf (sinon YAML
  écrirait une ancre « &id001 »).
- Fin de ligne et BOM du fichier d'origine sont conservés ; un nouveau
  fichier est écrit en UTF-8 sans BOM, avec les fins de ligne du système.
- Écriture **atomique** : fichier temporaire dans le même dossier, puis
  remplacement. Une coupure pendant l'enregistrement ne peut pas laisser un
  fichier à moitié écrit.

Limite connue
-------------
L'indentation est normalisée (2 espaces, listes décalées de 2), celle des
fichiers d'exemple et de ceux créés par MOGen. Un fichier écrit à la main
avec une autre indentation sera réindenté au premier enregistrement.
Après réordonnancement d'une liste, un commentaire placé entre deux éléments
peut rester attaché à l'élément qui le précédait.
"""

from __future__ import annotations

import datetime
import io
import os
import tempfile
from pathlib import Path
from typing import Any, Callable

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import LiteralScalarString

from .balisage import analyser, serialiser
from .lecteur import SourceYaml
from .modele import (
    TYPES_LISTE,
    Bloc,
    Document,
    Etape,
    Groupe,
    Revision,
    Section,
    nom_pack_valide,
)

# Ordre habituel des champs à chaque niveau : un champ ajouté est inséré à
# sa place dans cet ordre, parmi les champs déjà présents.
ORDRE_RACINE = ("pack", "options", "metadonnees", "historique", "sections", "introduction",
                "etapes")
ORDRE_REVISION = ("revision", "date", "auteur", "objet")
ORDRE_SECTION = ("id", "titre", "blocs")
ORDRE_ETAPE = ("id", "titre", "blocs", "figure")
ORDRE_GROUPE = ("groupe", "blocs", "etapes")
ORDRE_BLOC = ("type", "liste", "texte")
ORDRE_FIGURE = ("fichier", "titre")


# ---------------------------------------------------------------------------
# Points d'entrée
# ---------------------------------------------------------------------------

def nouvelle_source() -> SourceYaml:
    """Source vide pour un document créé dans MOGen (pas encore de fichier)."""
    return SourceYaml(arbre=CommentedMap(), fin_de_ligne=os.linesep)


def texte_yaml(document: Document, source: SourceYaml) -> str:
    """Met à jour l'arbre de ``source`` d'après le document et retourne le YAML.

    Paramètres :
        document : document à écrire.
        source   : arbre d'origine (``ResultatLecture.source``) ou
                   ``nouvelle_source()`` ; **modifié en place**, et les
                   éléments nouveaux du document reçoivent un numéro ``source``.

    Retour :
        Texte YAML avec fins de ligne « \\n » (la conversion vers la fin de
        ligne du fichier se fait à l'écriture).
    """
    _Synchronisation(source).document(document)
    flux = io.StringIO()
    _yaml().dump(source.arbre, flux)
    return flux.getvalue()


def ecrire_fichier(document: Document, chemin: Path | str, source: SourceYaml) -> bytes:
    """Enregistre le document dans un fichier, de façon fidèle et atomique.

    Paramètres :
        document : document à enregistrer.
        chemin   : fichier ``*.mogen.yaml`` à écrire (créé ou remplacé).
        source   : voir ``texte_yaml`` (modifiée en place).

    Retour :
        Les octets écrits (l'interface s'en sert pour reconnaître, dans la
        surveillance du fichier, son propre enregistrement).

    Exceptions :
        OSError si le fichier ne peut pas être écrit (droits, disque plein…).
    """
    chemin = Path(chemin)
    texte = texte_yaml(document, source)
    if source.fin_de_ligne != "\n":
        texte = texte.replace("\n", source.fin_de_ligne)
    octets = (b"\xef\xbb\xbf" if source.bom else b"") + texte.encode("utf-8")

    chemin.parent.mkdir(parents=True, exist_ok=True)
    descripteur, temporaire = tempfile.mkstemp(
        prefix=f".{chemin.name}.", suffix=".tmp", dir=chemin.parent)
    try:
        with os.fdopen(descripteur, "wb") as fichier:
            fichier.write(octets)
        os.replace(temporaire, chemin)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise
    return octets


def _yaml() -> YAML:
    """Réglages d'écriture, identiques pour tous les fichiers MOGen."""
    yaml = YAML(typ="rt")
    yaml.preserve_quotes = True
    # Indentation des fichiers MOGen : « cle: » puis « - » décalé de 2.
    yaml.indent(mapping=2, sequence=4, offset=2)
    # Sans cela, ruamel.yaml replie les textes longs à 80 caractères, ce
    # qui modifierait des lignes que l'utilisateur n'a pas touchées.
    yaml.width = 100_000
    return yaml


# ---------------------------------------------------------------------------
# Mise à jour de l'arbre
# ---------------------------------------------------------------------------

class _Synchronisation:
    """Met l'arbre YAML d'une source en accord avec un document."""

    def __init__(self, source: SourceYaml) -> None:
        self.source = source
        # Nœuds déjà attribués pendant cette mise à jour (voir l'en-tête :
        # un nœud ne sert qu'à un élément).
        self._utilises: set[int] = set()

    # --- racine ---------------------------------------------------------------

    def document(self, document: Document) -> None:
        """Met à jour toute la racine."""
        if not isinstance(self.source.arbre, CommentedMap):
            # Fichier dont la racine n'était pas un dictionnaire : il n'y a
            # rien à conserver, on repart d'une racine neuve.
            self.source.arbre = CommentedMap()
        racine = self.source.arbre
        self._pack(racine, document)
        self._options(racine, document)
        self._metadonnees(racine, document)
        self._liste(racine, "historique", document.historique, self._revision, ORDRE_RACINE)
        self._liste(racine, "sections", document.sections, self._section, ORDRE_RACINE)
        self._liste(racine, "introduction", document.introduction, self._bloc, ORDRE_RACINE)
        if isinstance(racine.get("introduction"), CommentedSeq) and not racine["introduction"]:
            del racine["introduction"]  # introduction vidée : pas de « introduction: [] »
        self._operatoire(racine, document.arbre_operatoire(), ORDRE_RACINE)

    def _pack(self, racine: CommentedMap, document: Document) -> None:
        """Clé « pack: » en tête du fichier (D35).

        - pack choisi : écrit (ou modifié) en première position ;
        - pack par défaut (``None``) : la clé est retirée, **sauf** si sa
          valeur actuelle n'est pas un nom de pack valide : le lecteur ne l'a
          pas comprise, elle est laissée telle quelle (règle générale : ne
          jamais détruire une saisie non comprise) et reste signalée.
        """
        if document.pack:
            if not _egal(racine.get("pack"), document.pack):
                _placer(racine, "pack", document.pack, ORDRE_RACINE)
        elif "pack" in racine and nom_pack_valide(str(racine["pack"]).strip()):
            del racine["pack"]

    def _options(self, racine: CommentedMap, document: Document) -> None:
        """Clé « options: » (D39) : écrite si une option est active, retirée sinon.

        Une valeur non booléenne (non comprise par le lecteur) est conservée.
        """
        noeud = racine.get("options")
        if document.titres_etapes_facultatifs:
            if not isinstance(noeud, CommentedMap):
                noeud = CommentedMap()
                _placer(racine, "options", noeud, ORDRE_RACINE)
            if noeud.get("titres_etapes_facultatifs") is not True:
                noeud["titres_etapes_facultatifs"] = True
            return
        if isinstance(noeud, CommentedMap):
            if noeud.get("titres_etapes_facultatifs") is True:
                del noeud["titres_etapes_facultatifs"]
            if not noeud:
                del racine["options"]

    def _metadonnees(self, racine: CommentedMap, document: Document) -> None:
        """Champs de « metadonnees » : ajout, modification, suppression."""
        meta = document.metadonnees
        noeud = racine.get("metadonnees")
        if not isinstance(noeud, CommentedMap):
            if not meta.valeurs:
                return
            noeud = CommentedMap()
            _placer(racine, "metadonnees", noeud, ORDRE_RACINE)

        for cle, valeur in meta.valeurs.items():
            if cle not in noeud:
                noeud[cle] = valeur  # nouveau champ : à la fin, ordre libre
            elif not _egal(noeud[cle], valeur):
                noeud[cle] = valeur
        # Champ supprimé dans l'éditeur. Un champ que le lecteur n'a pas pu
        # interpréter reste connu par sa position : il n'est pas supprimé.
        for cle in list(noeud):
            if cle not in meta.valeurs and cle not in meta.positions:
                del noeud[cle]

    # --- listes ---------------------------------------------------------------

    def _liste(self, parent: CommentedMap, cle: str, elements: list,
               ecrire: Callable[[Any, CommentedMap], None], ordre: tuple[str, ...]) -> None:
        """Met à jour une liste d'éléments (historique, sections, étapes, blocs).

        Chaque élément retrouve son nœud d'origine par son numéro ``source`` ;
        les éléments nouveaux reçoivent un nœud neuf. La liste YAML n'est
        reconstruite que si la suite des nœuds a changé (ajout, suppression,
        déplacement).
        """
        existante = parent.get(cle)
        noeuds = []
        for element in elements:
            noeud = self._noeud_de(element)
            ecrire(element, noeud)
            noeuds.append(noeud)

        if isinstance(existante, CommentedSeq):
            if [id(n) for n in existante] != [id(n) for n in noeuds]:
                del existante[:]
                existante.extend(noeuds)
        elif elements:
            _placer(parent, cle, CommentedSeq(noeuds), ordre)

    def _noeud_de(self, element: Any) -> CommentedMap:
        """Nœud d'origine d'un élément, ou nœud neuf (numéroté) s'il n'en a pas."""
        numero = element.source
        noeud = self.source.noeuds.get(numero) if numero is not None else None
        if not isinstance(noeud, CommentedMap) or numero in self._utilises:
            noeud = CommentedMap()
            numero = self.source.enregistrer(noeud)
            element.source = numero
        self._utilises.add(numero)
        return noeud

    # --- éléments -------------------------------------------------------------

    def _revision(self, revision: Revision, noeud: CommentedMap) -> None:
        """Champs d'une ligne d'historique."""
        _scalaire(noeud, "revision", revision.indice, ORDRE_REVISION)
        _date(noeud, "date", revision.date, ORDRE_REVISION)
        _scalaire(noeud, "auteur", revision.auteur, ORDRE_REVISION)
        _scalaire(noeud, "objet", revision.objet, ORDRE_REVISION)

    def _section(self, section: Section, noeud: CommentedMap) -> None:
        """Champs et blocs d'une section."""
        _scalaire(noeud, "id", section.identifiant, ORDRE_SECTION)
        _scalaire(noeud, "titre", section.titre, ORDRE_SECTION)
        self._liste(noeud, "blocs", section.blocs, self._bloc, ORDRE_SECTION)

    def _operatoire(self, parent: CommentedMap, noeuds_arbre: list,
                    ordre: tuple[str, ...]) -> None:
        """Liste « etapes » d'un niveau : étapes et groupes imbriqués (D37).

        Le modèle range la partie opératoire en séquence ; le fichier, lui,
        l'écrit imbriquée (un groupe contient ses étapes). L'arbre déduit de
        la séquence (``Document.arbre_operatoire``) donne cette imbrication ;
        chaque élément garde son nœud YAML d'origine, comme ailleurs.
        """
        enfants = {id(n.element): n.enfants for n in noeuds_arbre}

        def ecrire(element, noeud: CommentedMap) -> None:
            if isinstance(element, Groupe):
                self._groupe(element, noeud, enfants[id(element)])
            else:
                self._etape(element, noeud)

        self._liste(parent, "etapes", [n.element for n in noeuds_arbre], ecrire, ordre)

    def _groupe(self, groupe: Groupe, noeud: CommentedMap, enfants: list) -> None:
        """Titre (« groupe: », toujours écrit : il signale un groupe), blocs, contenu."""
        if "groupe" not in noeud or not _egal(noeud["groupe"], groupe.titre):
            _placer(noeud, "groupe", groupe.titre, ORDRE_GROUPE)
        # Un nœud réutilisé qui aurait été une étape perd ses clés d'étape.
        for cle in ("id", "titre", "figure"):
            if cle in noeud:
                del noeud[cle]
        self._liste(noeud, "blocs", groupe.blocs, self._bloc, ORDRE_GROUPE)
        self._operatoire(noeud, enfants, ORDRE_GROUPE)
        if isinstance(noeud.get("etapes"), CommentedSeq) and not noeud["etapes"]:
            del noeud["etapes"]  # groupe vidé : pas de « etapes: [] » résiduel

    def _etape(self, etape: Etape, noeud: CommentedMap) -> None:
        """Champs, blocs et figure d'une étape."""
        _scalaire(noeud, "id", etape.identifiant, ORDRE_ETAPE)
        _scalaire(noeud, "titre", etape.titre, ORDRE_ETAPE)
        self._liste(noeud, "blocs", etape.blocs, self._bloc, ORDRE_ETAPE)

        existante = noeud.get("figure")
        if etape.figure is None:
            # Une figure mal formée (« figure: images/a.jpg ») n'a pas été
            # lue : elle n'est pas supprimée, l'utilisateur la corrigera.
            if isinstance(existante, CommentedMap):
                del noeud["figure"]
            return
        if not isinstance(existante, CommentedMap):
            existante = CommentedMap()
            _placer(noeud, "figure", existante, ORDRE_ETAPE)
        _scalaire(existante, "fichier", etape.figure.fichier, ORDRE_FIGURE)
        _scalaire(existante, "titre", etape.figure.titre, ORDRE_FIGURE)

    def _bloc(self, bloc: Bloc, noeud: CommentedMap) -> None:
        """Type et texte d'un bloc ; texte réécrit seulement si son contenu a changé."""
        _scalaire(noeud, "type", bloc.type_bloc, ORDRE_BLOC)
        # « liste: » (D36) : écrite si le bloc est une liste ; retirée sinon,
        # sauf valeur non comprise par le lecteur (conservée, et signalée).
        if bloc.liste:
            _scalaire(noeud, "liste", bloc.liste, ORDRE_BLOC)
        elif "liste" in noeud and str(noeud["liste"]).strip() in TYPES_LISTE:
            del noeud["liste"]
        actuel = noeud.get("texte")
        if actuel is not None and analyser(str(actuel).rstrip()).contenu == bloc.contenu:
            return
        texte = serialiser(bloc.contenu)
        if not texte and actuel is None:
            return
        valeur = LiteralScalarString(texte) if "\n" in texte else texte
        _placer(noeud, "texte", valeur, ORDRE_BLOC)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------

def _egal(valeur_yaml: Any, valeur_modele: Any) -> bool:
    """Compare une valeur de l'arbre YAML et une valeur du modèle.

    « Absent » et « vide » sont équivalents. Un texte du modèle est comparé
    à la forme texte de la valeur YAML : « revision: 02 », lue « 2 »
    (avec avertissement), n'est pas réécrite tant qu'elle n'a pas changé.
    """
    if valeur_yaml in (None, "") and valeur_modele in (None, ""):
        return True
    if isinstance(valeur_modele, str) and not isinstance(valeur_yaml, str):
        return valeur_yaml is not None and str(valeur_yaml) == valeur_modele
    return valeur_yaml == valeur_modele


def _placer(noeud: CommentedMap, cle: str, valeur: Any, ordre: tuple[str, ...]) -> None:
    """Écrit ``noeud[cle]`` ; une clé nouvelle est insérée à sa place habituelle."""
    if cle in noeud:
        noeud[cle] = valeur
        return
    position = 0
    rang = ordre.index(cle) if cle in ordre else len(ordre)
    for i, existante in enumerate(noeud):
        if existante in ordre and ordre.index(existante) < rang:
            position = i + 1
    noeud.insert(position, cle, valeur)


def _scalaire(noeud: CommentedMap, cle: str, valeur: str, ordre: tuple[str, ...]) -> None:
    """Écrit une valeur texte si elle a changé ; n'ajoute pas un champ vide."""
    if cle not in noeud and valeur in (None, ""):
        return
    if cle in noeud and _egal(noeud[cle], valeur):
        return
    _placer(noeud, cle, valeur, ordre)


def _date(noeud: CommentedMap, cle: str, valeur: datetime.date | None,
          ordre: tuple[str, ...]) -> None:
    """Écrit une date ; une date illisible du fichier n'est pas effacée."""
    actuelle = noeud.get(cle)
    if valeur is None:
        # Modèle sans date : soit la date a été effacée dans l'éditeur (on
        # retire la clé), soit elle était illisible (on la laisse au fichier).
        if isinstance(actuelle, datetime.date):
            del noeud[cle]
        return
    if actuelle != valeur:
        _placer(noeud, cle, valeur, ordre)
