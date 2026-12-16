"""
liste_references.py — Liste des documents de référence d'un document (D67).

Rôle du module
--------------
Construire et tenir à jour le **bloc « liste des documents de référence »** :
une liste à puces de tous les documents cités dans le document par
``[[doc:REF]]`` (D50), une ligne par document, « DOC012 — Graissage du
palier » (référence, puis titre trouvé dans la bibliothèque s'il est connu).

- Le bloc est marqué ``Bloc.genere == "references"`` ; il vit dans la
  section que le pack désigne (``DefinitionSection.references``, clé
  ``references: true`` de la section dans structure.yaml).
- L'éditeur l'insère, puis le met à jour, avec le bouton de cette section
  (choix de l'auteur : bouton qui insère / actualise ; le bloc reste un bloc
  ordinaire, modifiable à la main).
- Le validateur signale par un **avertissement** une liste qui n'est plus à
  jour (document cité ajouté ou retiré depuis le dernier clic).
- Le rendu Word l'écrit sur **deux colonnes** (``rendu_docx``).

Place dans l'architecture
-------------------------
    modele.Document ──► liste_references ──► gui (bouton), validateur (contrôle)

Sans Qt. Dépend de ``modele`` et de ``bibliotheque.cle_reference`` (une
même référence peut s'écrire « PRO12 » ou « PRO012 », D64 : elle ne figure
qu'une fois dans la liste).

Conventions
-----------
- Les références de la liste sont de **vraies références** ``[[doc:…]]`` :
  elles ont la mise en forme des références dans le Word, et un document
  introuvable est signalé comme partout ailleurs.
- Les références écrites **dans le bloc de liste lui-même** ne comptent pas
  comme citations (sinon un document retiré du texte y resterait pour
  toujours).
- Ordre : préfixe puis numéro (« PRO99 » avant « PRO100 »), puis texte.
"""

from __future__ import annotations

import re
from typing import Callable

from .bibliotheque import analyser_reference, cle_reference
from .modele import Bloc, Document, ElementEnLigne, Reference, Segment

#: Valeur de ``Bloc.genere`` du bloc de liste.
GENERE_REFERENCES = "references"

#: Séparateur entre la référence et le titre d'une ligne de la liste.
SEPARATEUR_TITRE = " — "

#: Type de bloc préféré pour une nouvelle liste (s'il existe dans le pack).
TYPE_BLOC_LISTE = "explication"


def _blocs_du_document(document: Document):
    """Tous les blocs du document : sections, introduction, groupes, étapes."""
    for section in document.sections:
        yield from section.blocs
    yield from document.introduction
    for element in document.operatoire:
        yield from element.blocs


def references_citees(document: Document) -> list[str]:
    """Documents cités par ``[[doc:…]]`` hors bloc de liste, sans doublon, triés.

    Retour :
        Références telles qu'écrites à leur **première** citation.
    """
    vues: dict[str, str] = {}
    for bloc in _blocs_du_document(document):
        if bloc.genere == GENERE_REFERENCES:
            continue
        for reference in bloc.references:
            if reference.est_externe and reference.document:
                vues.setdefault(cle_reference(reference.document), reference.document)
    return sorted(vues.values(), key=_cle_de_tri)


def _cle_de_tri(reference: str):
    """Préfixe puis numéro pour une référence au format, sinon texte."""
    analyse = analyser_reference(reference.strip().upper())
    if analyse is not None:
        prefixe, numero = analyse
        return (0, prefixe, numero, "")
    morceaux = re.match(r"(\D*)(\d*)", reference.strip().upper())
    return (1, morceaux.group(1), int(morceaux.group(2) or 0), reference.casefold())


def contenu_liste(references: list[str],
                  titre_de: Callable[[str], str | None] | None = None) -> list[ElementEnLigne]:
    """Contenu du bloc de liste : une ligne par référence.

    Paramètres :
        references : références à lister (dans l'ordre voulu).
        titre_de   : fonction référence → titre du document (bibliothèque) ou
                     ``None`` ; ``None`` = références seules.

    Retour :
        Éléments en ligne (références et segments, lignes séparées par
        « \\n », une ligne = un élément de la liste à puces).
    """
    contenu: list[ElementEnLigne] = []
    for rang, reference in enumerate(references):
        if rang:
            contenu.append(Segment("\n"))
        contenu.append(Reference(etape="", document=reference))
        titre = (titre_de(reference) if titre_de is not None else None) or ""
        if titre.strip():
            contenu.append(Segment(f"{SEPARATEUR_TITRE}{titre.strip()}"))
    return contenu


def references_du_bloc(bloc: Bloc) -> set[str]:
    """Clés des documents listés dans un bloc (comparaison avec les citations)."""
    return {cle_reference(r.document) for r in bloc.references if r.est_externe and r.document}


def bloc_liste(section) -> Bloc | None:
    """Bloc de liste d'une section, ou ``None``."""
    return next((b for b in section.blocs if b.genere == GENERE_REFERENCES), None)


def mettre_a_jour(document: Document, identifiant_section: str, types_blocs,
                  titre_de: Callable[[str], str | None] | None = None,
                  titre_section: str = "") -> Bloc:
    """Insère ou met à jour la liste dans une section (créée si absente).

    Le bloc existant garde son type et son nœud du fichier (réécriture
    fidèle) ; seul son contenu est recalculé. Sinon, un bloc « liste à
    puces » est ajouté à la fin de la section.

    Paramètres :
        document            : document à modifier (en place).
        identifiant_section : section du pack marquée ``references: true``.
        types_blocs         : types de blocs du pack (type du nouveau bloc).
        titre_de            : voir ``contenu_liste``.
        titre_section       : titre de la section si elle doit être créée.

    Retour :
        Le bloc de liste.
    """
    section = next((s for s in document.sections if s.identifiant == identifiant_section), None)
    if section is None:
        from .modele import Section
        section = Section(identifiant=identifiant_section, titre=titre_section)
        document.sections.append(section)
    contenu = contenu_liste(references_citees(document), titre_de)
    bloc = bloc_liste(section)
    if bloc is None:
        types = list(types_blocs)
        type_bloc = TYPE_BLOC_LISTE if TYPE_BLOC_LISTE in types else (types[0] if types else
                                                                       TYPE_BLOC_LISTE)
        bloc = Bloc(type_bloc, contenu, liste="puces", genere=GENERE_REFERENCES)
        section.blocs.append(bloc)
    else:
        bloc.contenu = contenu
        bloc.liste = bloc.liste or "puces"
    return bloc


def ecarts(document: Document, bloc: Bloc) -> tuple[list[str], list[str]]:
    """Documents cités absents de la liste, et documents listés qui ne sont plus cités.

    Retour :
        (manquants, en trop), chacun trié ; deux listes vides = liste à jour.
    """
    citees = references_citees(document)
    listees = references_du_bloc(bloc)
    manquants = [r for r in citees if cle_reference(r) not in listees]
    cles_citees = {cle_reference(r) for r in citees}
    en_trop = sorted({r.document for r in bloc.references
                      if r.est_externe and r.document and cle_reference(r.document) not in
                      cles_citees}, key=_cle_de_tri)
    return manquants, en_trop
