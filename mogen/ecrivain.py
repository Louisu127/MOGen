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
- Figures d'une étape (D58) : l'ancienne forme « figure: » (une figure) est
  **gardée** tant que l'étape n'a qu'une figure, celle-là même : un ancien
  fichier n'est pas réécrit sans raison. Dès qu'il y a deux figures (ou une
  figure nouvelle), l'étape passe à la liste « figures: » ; le nœud de
  l'ancienne figure y est repris avec ses commentaires.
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
    BLOCS_GENERES,
    DISPOSITIONS_FIGURES,
    ROTATIONS_FIGURE,
    TYPES_LISTE,
    Bloc,
    Document,
    Annotation,
    Etape,
    Figure,
    Groupe,
    Revision,
    Section,
    COULEUR_SCHEMA,
    TYPE_BLOC_SCHEMA,
    ElementSchema,
    LiaisonSchema,
    Schema,
    nom_pack_valide,
)

# Ordre habituel des champs à chaque niveau : un champ ajouté est inséré à
# sa place dans cet ordre, parmi les champs déjà présents.
ORDRE_RACINE = ("pack", "options", "metadonnees", "historique", "sections", "introduction",
                "etapes")
ORDRE_REVISION = ("revision", "date", "auteur", "objet")
ORDRE_SECTION = ("id", "titre", "blocs")
ORDRE_ETAPE = ("id", "titre", "blocs", "disposition_figures", "figure", "figures")
ORDRE_GROUPE = ("groupe", "blocs", "etapes")
ORDRE_BLOC = ("type", "liste", "genere", "texte", "schema")
ORDRE_FIGURE = ("fichier", "titre", "rotation", "recadrage", "annotations")
ORDRE_ANNOTATION = ("forme", "points", "couleur", "epaisseur", "texte", "taille", "fond")
# Schéma bloc (D68).
ORDRE_SCHEMA = ("titre", "elements", "liaisons")
ORDRE_ELEMENT_SCHEMA = ("id", "forme", "position", "taille", "texte", "couleur", "fond")
ORDRE_LIAISON_SCHEMA = ("de", "vers", "couleur")
#: Décimales des positions et tailles d'un élément de schéma (mm) : le
#: dixième de millimètre suffit largement à l'impression.
DECIMALES_SCHEMA = 1

#: Décimales gardées pour un recadrage (D59) : 1/10 000 de l'image, bien en
#: dessous du pixel pour une photo, et un fichier qui reste lisible.
DECIMALES_RECADRAGE = 4
#: Décimales d'une épaisseur ou d'une taille de texte d'annotation (D60).
DECIMALES_EPAISSEUR = 5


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
        for cle in ("id", "titre", "disposition_figures", "figure", "figures"):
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

        self._disposition(etape, noeud)
        self._figures(etape, noeud)

    def _disposition(self, etape: Etape, noeud: CommentedMap) -> None:
        """Clé « disposition_figures: » (D58) : écrite si l'étape déroge au pack.

        Retirée quand l'étape revient à la disposition du pack, sauf valeur non
        comprise par le lecteur (conservée, et signalée).
        """
        if etape.disposition_figures:
            _scalaire(noeud, "disposition_figures", etape.disposition_figures, ORDRE_ETAPE)
        elif "disposition_figures" in noeud and \
                str(noeud["disposition_figures"]).strip() in DISPOSITIONS_FIGURES:
            del noeud["disposition_figures"]

    def _figures(self, etape: Etape, noeud: CommentedMap) -> None:
        """Figures d'une étape : ancienne forme « figure: » ou liste « figures: »."""
        ancienne = noeud.get("figure")
        # Cas 1 : le fichier a « figure: » et l'étape a toujours exactement
        # cette figure-là (même nœud d'origine) → mise à jour sur place.
        if (len(etape.figures) == 1 and isinstance(ancienne, CommentedMap)
                and "figures" not in noeud
                and self.source.noeuds.get(etape.figures[0].source) is ancienne):
            self._figure(etape.figures[0], self._noeud_de(etape.figures[0]))
            return
        # Cas 2 : liste « figures: ». Une ancienne « figure: » bien formée
        # disparaît (son nœud est réutilisé dans la liste si la figure est
        # gardée) ; mal formée (non lue), elle est conservée pour être corrigée.
        if isinstance(ancienne, CommentedMap):
            del noeud["figure"]
        self._liste(noeud, "figures", etape.figures, self._figure, ORDRE_ETAPE)
        if isinstance(noeud.get("figures"), CommentedSeq) and not noeud["figures"]:
            del noeud["figures"]  # plus de figure : pas de « figures: [] »

    def _figure(self, figure: Figure, noeud: CommentedMap) -> None:
        """Champs d'une figure, retouches comprises (D59).

        « rotation: » et « recadrage: » ne sont écrits que s'ils servent
        (rotation ≠ 0, recadrage présent) ; retirés sinon, sauf valeur non
        comprise par le lecteur (conservée, et signalée).
        """
        _scalaire(noeud, "fichier", figure.fichier, ORDRE_FIGURE)
        _scalaire(noeud, "titre", figure.titre, ORDRE_FIGURE)
        if figure.rotation:
            if noeud.get("rotation") != figure.rotation:
                _placer(noeud, "rotation", figure.rotation, ORDRE_FIGURE)
        elif noeud.get("rotation") in ROTATIONS_FIGURE:
            del noeud["rotation"]
        actuel = noeud.get("recadrage")
        if figure.recadrage is not None:
            valeurs = [round(v, DECIMALES_RECADRAGE) for v in figure.recadrage]
            if not (isinstance(actuel, CommentedSeq) and list(actuel) == valeurs):
                liste = CommentedSeq(valeurs)
                liste.fa.set_flow_style()  # « [0.1, 0.05, 0.9, 0.95] » sur une ligne
                _placer(noeud, "recadrage", liste, ORDRE_FIGURE)
        elif isinstance(actuel, CommentedSeq) and _recadrage_lisible(actuel):
            del noeud["recadrage"]
        self._annotations(figure, noeud)

    def _annotations(self, figure: Figure, noeud: CommentedMap) -> None:
        """Liste « annotations: » (D60) : nœuds réutilisés, liste retirée si vide.

        Une annotation mal formée (non lue) n'est pas dans le modèle : sa liste
        est alors conservée telle quelle si le modèle n'a plus d'annotation,
        pour ne rien détruire de ce que le lecteur n'a pas compris.
        """
        existante = noeud.get("annotations")
        non_lues = []
        if isinstance(existante, CommentedSeq):
            connus = {id(n) for n in self.source.noeuds.values()}
            non_lues = [element for element in existante if id(element) not in connus]
        self._liste(noeud, "annotations", figure.annotations, self._annotation, ORDRE_FIGURE)
        liste = noeud.get("annotations")
        if non_lues and isinstance(liste, CommentedSeq):
            # Annotations non comprises par le lecteur : remises en fin de liste
            # (jamais détruites ; elles restent signalées).
            for element in non_lues:
                if all(element is not autre for autre in liste):
                    liste.append(element)
        elif non_lues:
            noeud["annotations"] = CommentedSeq(non_lues)
        if isinstance(noeud.get("annotations"), CommentedSeq) and not noeud["annotations"]:
            del noeud["annotations"]

    def _annotation(self, annotation: Annotation, noeud: CommentedMap) -> None:
        """Champs d'une annotation ; épaisseur pour les formes, texte et taille
        pour un texte (les champs sans objet sont retirés)."""
        _scalaire(noeud, "forme", annotation.forme, ORDRE_ANNOTATION)
        points = [[round(x, DECIMALES_RECADRAGE), round(y, DECIMALES_RECADRAGE)]
                  for x, y in annotation.points]
        actuels = noeud.get("points")
        if not (isinstance(actuels, CommentedSeq)
                and [list(p) for p in actuels] == points):
            liste = CommentedSeq()
            for x, y in points:
                point = CommentedSeq([x, y])
                point.fa.set_flow_style()
                liste.append(point)
            liste.fa.set_flow_style()  # « [[0.1, 0.2], [0.3, 0.4]] » sur une ligne
            _placer(noeud, "points", liste, ORDRE_ANNOTATION)
        _scalaire(noeud, "couleur", annotation.couleur, ORDRE_ANNOTATION)
        est_texte = annotation.forme == "texte"
        for cle, valeur, utile in (("epaisseur", annotation.epaisseur, not est_texte),
                                   ("taille", annotation.taille, est_texte)):
            if utile:
                arrondie = round(valeur, DECIMALES_EPAISSEUR)
                if noeud.get(cle) != arrondie:
                    _placer(noeud, cle, arrondie, ORDRE_ANNOTATION)
            elif cle in noeud:
                del noeud[cle]
        if est_texte:
            _scalaire(noeud, "texte", annotation.texte, ORDRE_ANNOTATION)
        elif "texte" in noeud:
            del noeud["texte"]
        # Fond (D62) : texte seulement ; clé retirée s'il n'y en a pas.
        if est_texte and annotation.fond:
            _scalaire(noeud, "fond", annotation.fond, ORDRE_ANNOTATION)
        elif "fond" in noeud:
            del noeud["fond"]

    def _bloc(self, bloc: Bloc, noeud: CommentedMap) -> None:
        """Type et texte d'un bloc ; texte réécrit seulement si son contenu a changé."""
        if bloc.schema is not None:
            # Schéma bloc (D68) : type réservé et clé « schema: » ; les clés
            # sans objet laissées par une saisie à la main (signalées par le
            # lecteur) ne sont pas détruites.
            _scalaire(noeud, "type", TYPE_BLOC_SCHEMA, ORDRE_BLOC)
            self._schema(bloc.schema, noeud)
            return
        _scalaire(noeud, "type", bloc.type_bloc, ORDRE_BLOC)
        # « genere: » (D67) : écrite pour un bloc produit par MOGen, retirée
        # sinon (sauf valeur non comprise, conservée).
        if bloc.genere:
            _scalaire(noeud, "genere", bloc.genere, ORDRE_BLOC)
        elif "genere" in noeud and str(noeud["genere"]).strip() in BLOCS_GENERES:
            del noeud["genere"]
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

    # --- schéma bloc (D68) ----------------------------------------------------

    def _schema(self, schema: Schema, noeud_bloc: CommentedMap) -> None:
        """Clé « schema: » d'un bloc : titre, éléments, liaisons.

        Chaque élément et chaque liaison garde son nœud (réécriture fidèle,
        D26) ; ceux que le lecteur n'a pas compris restent dans le fichier
        (``_liste_conservant``).
        """
        noeud = noeud_bloc.get("schema")
        if not isinstance(noeud, CommentedMap):
            noeud = CommentedMap()
            _placer(noeud_bloc, "schema", noeud, ORDRE_BLOC)
        if schema.titre:
            _scalaire(noeud, "titre", schema.titre, ORDRE_SCHEMA)
        elif "titre" in noeud:
            del noeud["titre"]
        self._liste_conservant(noeud, "elements", schema.elements, self._element_schema,
                               ORDRE_SCHEMA)
        self._liste_conservant(noeud, "liaisons", schema.liaisons, self._liaison_schema,
                               ORDRE_SCHEMA)

    def _liste_conservant(self, parent: CommentedMap, cle: str, elements: list,
                          ecrire: Callable[[Any, CommentedMap], None],
                          ordre: tuple[str, ...]) -> None:
        """Comme ``_liste``, mais les éléments **non lus** (mal formés, absents
        du modèle) sont remis en fin de liste au lieu d'être détruits ; une
        liste devenue vide est retirée. Même règle que les annotations (D60)."""
        existante = parent.get(cle)
        non_lus = []
        if isinstance(existante, CommentedSeq):
            connus = {id(n) for n in self.source.noeuds.values()}
            non_lus = [element for element in existante if id(element) not in connus]
        self._liste(parent, cle, elements, ecrire, ordre)
        liste = parent.get(cle)
        if non_lus and isinstance(liste, CommentedSeq):
            for element in non_lus:
                if all(element is not autre for autre in liste):
                    liste.append(element)
        elif non_lus:
            parent[cle] = CommentedSeq(non_lus)
        if isinstance(parent.get(cle), CommentedSeq) and not parent[cle]:
            del parent[cle]

    def _element_schema(self, element: ElementSchema, noeud: CommentedMap) -> None:
        """Champs d'un élément de schéma ; position et taille en listes sur une
        ligne (« [10, 5] »), au dixième de millimètre."""
        _scalaire(noeud, "id", element.identifiant, ORDRE_ELEMENT_SCHEMA)
        _scalaire(noeud, "forme", element.forme, ORDRE_ELEMENT_SCHEMA)
        for cle, valeurs in (("position", (element.x, element.y)),
                             ("taille", (element.largeur, element.hauteur))):
            _couple(noeud, cle, valeurs, ORDRE_ELEMENT_SCHEMA)
        if element.texte:
            valeur = (LiteralScalarString(element.texte) if "\n" in element.texte
                      else element.texte)
            if not _egal(noeud.get("texte"), element.texte):
                _placer(noeud, "texte", valeur, ORDRE_ELEMENT_SCHEMA)
        elif "texte" in noeud:
            del noeud["texte"]
        _couleur_schema(noeud, element.couleur, ORDRE_ELEMENT_SCHEMA)
        # Fond : écrit dès qu'il y en a un ; absent = sans fond.
        if element.fond:
            _scalaire(noeud, "fond", element.fond, ORDRE_ELEMENT_SCHEMA)
        elif "fond" in noeud:
            del noeud["fond"]

    def _liaison_schema(self, liaison: LiaisonSchema, noeud: CommentedMap) -> None:
        """Champs d'une liaison de schéma."""
        _scalaire(noeud, "de", liaison.de, ORDRE_LIAISON_SCHEMA)
        _scalaire(noeud, "vers", liaison.vers, ORDRE_LIAISON_SCHEMA)
        _couleur_schema(noeud, liaison.couleur, ORDRE_LIAISON_SCHEMA)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------

def _nombre_schema(valeur: float) -> int | float:
    """Nombre écrit pour un schéma : entier s'il l'est (« 10 » plutôt que
    « 10.0 »), sinon arrondi au dixième."""
    arrondi = round(float(valeur), DECIMALES_SCHEMA)
    return int(arrondi) if arrondi.is_integer() else arrondi


def _couleur_schema(noeud: CommentedMap, couleur: str, ordre: tuple[str, ...]) -> None:
    """« couleur: » d'un élément ou d'une liaison de schéma (D68).

    Absente du fichier = anthracite par défaut (``COULEUR_SCHEMA``, règle du
    format) : la clé n'est donc ajoutée que pour une autre couleur, ce qui
    laisse un fichier non modifié identique (D26). Présente, elle est tenue
    à jour (code exact, comme D66).
    """
    if "couleur" not in noeud and couleur.upper() == COULEUR_SCHEMA:
        return
    _scalaire(noeud, "couleur", couleur, ordre)


def _couple(noeud: CommentedMap, cle: str, valeurs: tuple[float, float],
            ordre: tuple[str, ...]) -> None:
    """Écrit « cle: [a, b] » sur une ligne, seulement si la valeur a changé."""
    nouveaux = [_nombre_schema(v) for v in valeurs]
    actuels = noeud.get(cle)
    if isinstance(actuels, CommentedSeq) and list(actuels) == nouveaux:
        return
    liste = CommentedSeq(nouveaux)
    liste.fa.set_flow_style()
    _placer(noeud, cle, liste, ordre)

def _recadrage_lisible(valeur: CommentedSeq) -> bool:
    """Vrai si un « recadrage » du fichier a la forme comprise par le lecteur
    (sinon il est conservé pour que l'utilisateur le corrige)."""
    if len(valeur) != 4 or not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in valeur):
        return False
    gauche, haut, droite, bas = valeur
    return 0 <= gauche < droite <= 1 and 0 <= haut < bas <= 1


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
