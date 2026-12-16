"""
localisation.py — Retrouver l'élément du document concerné par un diagnostic.

Rôle du module
--------------
Les diagnostics portent une position « fichier:ligne ». Dans l'interface,
un clic sur un diagnostic doit sélectionner l'élément concerné (étape,
section, bloc…). Ce module fait la correspondance ligne → élément, à partir
des positions conservées par le lecteur dans le modèle.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``, mais **sans aucune dépendance à Qt** : la logique
est testable seule. Elle n'utilise que ``modele``.

Conventions : clés d'élément
----------------------------
Un élément du document est désigné par une **clé** (tuple), partagée par
l'arbre, le panneau central et les diagnostics :

    ("metadonnees",)                  section « metadonnees »
    ("historique",)                   historique des révisions
    ("section", i)                    i-ème section (à partir de 0)
    ("groupe", i)                     i-ème groupe (chapitre…) de la partie
                                      opératoire (``Document.groupes``, D37)
    ("etape", i)                      i-ème étape (``Document.etapes``),
                                      quel que soit son groupe
    ("introduction",)                 blocs du début de la partie
                                      opératoire (``Document.introduction``)

Une localisation précise en plus, quand elle est connue, l'indice du bloc
(``bloc``, à partir de 0) ou ``None`` (titre, figure, élément entier).

Usage
-----
Les diagnostics du validateur portent déjà leur cible (``Diagnostic.cible``),
valable même après modification du document dans l'éditeur. Ce module ne
sert donc plus qu'aux diagnostics du **lecteur** (forme du fichier), qui
n'ont qu'une ligne.

Règle de correspondance
-----------------------
Un diagnostic de la ligne L appartient au **dernier élément qui commence à
une ligne ≤ L** dans le fichier. C'est exact pour tout ce qui est écrit à
l'intérieur d'un élément, ce qui couvre la quasi-totalité des cas.
"""

from __future__ import annotations

from ..erreurs import Cible
from ..modele import Document
from ..structure import Structure
from ..traduction import _

#: Clé d'un élément du document (voir l'en-tête du module).
Cle = tuple

#: Élément du document visé par un diagnostic. Défini dans le cœur
#: (``erreurs.Cible``) depuis que le validateur fournit lui-même la cible de
#: ses diagnostics ; ce nom est conservé pour l'interface.
Localisation = Cible


class Introduction:
    """Vue « élément » de l'introduction de la partie opératoire (D38).

    Les panneaux manipulent un élément qui a des ``blocs`` (et un ``titre``) ;
    l'introduction n'est qu'une liste de blocs dans le document. Cette vue
    donne accès à **la même liste** (pas une copie) : ajouter ou retirer un
    bloc ici modifie le document.
    """

    titre = ""

    def __init__(self, blocs: list) -> None:
        self.blocs = blocs


def element_de_cle(document: Document, cle: Cle):
    """Élément du document désigné par une clé de section, de groupe ou d'étape.

    Paramètres :
        document : document courant.
        cle      : ("section", i), ("groupe", i) ou ("etape", i).

    Retour :
        La ``Section``, le ``Groupe`` ou l'``Etape``, ou ``None`` si la clé ne
        désigne pas (ou plus) un élément existant.
    """
    if tuple(cle) == ("introduction",):
        return Introduction(document.introduction)
    if len(cle) != 2 or cle[0] not in ("section", "groupe", "etape"):
        return None
    liste = {"section": document.sections, "groupe": document.groupes,
             "etape": document.etapes}[cle[0]]
    indice = cle[1]
    return liste[indice] if 0 <= indice < len(liste) else None


def description_cible(document: Document, cible: Localisation,
                      structure: Structure | None = None) -> str:
    """Texte court désignant une cible, pour la liste des diagnostics.

    Exemples : « Métadonnées », « Historique », « Étape 2 › bloc 1 »,
    « Section materiel », « Chapitre 2 » (nom du niveau donné par la
    structure du pack ; « Groupe » sans structure).
    """
    cle = cible.cle
    numerotation = structure.numerotation if structure is not None else "continue"
    if cle == ("metadonnees",):
        texte = _("Métadonnées")
    elif cle == ("historique",):
        texte = _("Historique")
    elif cle == ("introduction",):
        texte = _("Introduction")
    elif cle[0] == "etape":
        etape = element_de_cle(document, cle)
        numero = document.numero_affiche(etape, numerotation) if etape else cle[1] + 1
        # Nom de l'élément selon le type de document (D62) : « Tâche 2 »…
        nom = structure.nom_element if structure is not None else _("Étape")
        texte = f"{nom} {numero}"
    elif cle[0] == "groupe":
        groupe = element_de_cle(document, cle)
        if groupe is None:
            texte = _("Groupe {numero}").format(numero=cle[1] + 1)
        else:
            nom = structure.nom_niveau(groupe.niveau) if structure is not None else _("Groupe")
            texte = f"{nom} {document.numero_affiche(groupe, numerotation)}"
    else:
        section = element_de_cle(document, cle)
        identifiant = section.identifiant if section and section.identifiant else cle[1] + 1
        texte = _("Section {identifiant}").format(identifiant=identifiant)
    if cible.bloc is not None:
        texte += _(" › bloc {numero}").format(numero=cible.bloc + 1)
    return texte


def localiser(document: Document, ligne: int | None) -> Localisation | None:
    """Retrouve l'élément du document qui contient une ligne du fichier.

    Paramètres :
        document : document lu (positions renseignées par le lecteur).
        ligne    : numéro de ligne (à partir de 1) du diagnostic.

    Retour :
        La ``Localisation``, ou ``None`` si la ligne est inconnue ou précède
        tout élément connu.
    """
    if ligne is None:
        return None

    meilleure: tuple[int, Localisation] | None = None
    for debut, localisation in _reperes(document):
        # On garde le repère le plus proche situé avant (ou sur) la ligne.
        if debut <= ligne and (meilleure is None or debut >= meilleure[0]):
            meilleure = (debut, localisation)
    return None if meilleure is None else meilleure[1]


def _reperes(document: Document) -> list[tuple[int, Localisation]]:
    """Liste (ligne de début, localisation) de tous les éléments positionnés.

    L'ordre de la liste suit le document ; ``localiser`` départage les
    repères de même ligne en gardant le dernier, c'est-à-dire le plus
    précis (un bloc plutôt que son étape).
    """
    reperes: list[tuple[int, Localisation]] = []

    def ajouter(position, localisation: Localisation) -> None:
        if position is not None and position.ligne is not None:
            reperes.append((position.ligne, localisation))

    ajouter(document.metadonnees.position, Localisation(("metadonnees",)))
    for revision in document.historique:
        ajouter(revision.position, Localisation(("historique",)))

    for i, section in enumerate(document.sections):
        cle = ("section", i)
        ajouter(section.position, Localisation(cle))
        for j, bloc in enumerate(section.blocs):
            ajouter(bloc.position, Localisation(cle, j))

    for j, bloc in enumerate(document.introduction):
        ajouter(bloc.position, Localisation(("introduction",), j))

    for i, groupe in enumerate(document.groupes):
        cle = ("groupe", i)
        ajouter(groupe.position, Localisation(cle))
        for j, bloc in enumerate(groupe.blocs):
            ajouter(bloc.position, Localisation(cle, j))

    for i, etape in enumerate(document.etapes):
        cle = ("etape", i)
        ajouter(etape.position, Localisation(cle))
        for j, bloc in enumerate(etape.blocs):
            ajouter(bloc.position, Localisation(cle, j))
        for figure in etape.figures:  # D58 : une étape peut en avoir plusieurs
            ajouter(figure.position, Localisation(cle))
    return reperes
