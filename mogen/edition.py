"""
edition.py — Opérations d'édition d'un document (sans interface).

Rôle du module
--------------
Rassembler les modifications qu'un éditeur fait sur un document : créer un
document, ajouter, dupliquer, supprimer ou déplacer des étapes, sections et
blocs, renommer une étape (références comprises), ajouter une révision,
importer une image dans le dossier du document (fichier choisi, glissé, ou
image collée depuis le presse-papiers), gérer les figures d'une étape (D58).

Place dans l'architecture
-------------------------
Partie du cœur, **sans dépendance à Qt** : l'interface (``mogen.gui``)
appelle ces fonctions, ce qui permet de tester toute la logique d'édition
sans fenêtre. Dépend de ``modele``, ``structure`` et ``balisage``.

Conventions
-----------
- Les fonctions modifient le document **en place** (l'interface mémorise un
  instantané avant chaque appel, pour l'annulation : ``annulation.py``).
- Indices comptés à partir de 0, comme les clés de l'interface.
- Un élément copié ou créé a ``source = None`` et une position vide : il
  n'a pas de nœud dans le fichier d'origine (voir ``ecrivain.py``).
"""

from __future__ import annotations

import copy
import dataclasses
import datetime
import re
import shutil
import unicodedata
from pathlib import Path

from .balisage import serialiser
from .erreurs import Position
from .modele import (
    LONGUEUR_MAX_IDENTIFIANT,
    Bloc,
    Schema,
    TYPE_BLOC_SCHEMA,
    Document,
    Etape,
    Figure,
    Groupe,
    Metadonnees,
    Reference,
    Revision,
    Section,
)
from .structure import FormatRevision, Structure

#: Type de bloc proposé par défaut pour un nouveau bloc.
TYPE_BLOC_PAR_DEFAUT = "explication"

#: Dossier des images dans le dossier d'un document (ARCHITECTURE §5).
DOSSIER_IMAGES = "images"


# ---------------------------------------------------------------------------
# Identifiants (décision D27)
# ---------------------------------------------------------------------------

def texte_en_identifiant(texte: str) -> str:
    """Transforme un texte libre en morceau d'identifiant (« slug »).

    « Démonter le carter (côté droit) » → « demonter-le-carter-cote-droit ».
    Accents retirés, minuscules, tout autre caractère remplacé par un tiret.
    Peut retourner une chaîne vide (texte sans lettre ni chiffre).
    """
    # Minuscules d'abord : les ligatures « Œ », « Æ » (sans décomposition
    # Unicode) deviennent « œ », « æ » et sont alors remplacées ci-dessous.
    sans_accents = unicodedata.normalize("NFKD", texte.lower())
    sans_accents = "".join(c for c in sans_accents if not unicodedata.combining(c))
    sans_accents = sans_accents.replace("œ", "oe").replace("æ", "ae")
    morceau = re.sub(r"[^a-z0-9]+", "-", sans_accents)
    return morceau.strip("-")


def identifiant_depuis_titre(titre: str, existants: set[str] | list[str]) -> str:
    """Propose un identifiant d'étape valide et unique à partir d'un titre.

    Règles (identifiants : ARCHITECTURE §5.3) : forme de
    ``texte_en_identifiant``, commence par une lettre (« etape- » ajouté
    sinon), coupé à un tiret pour tenir en 32 caractères avec un suffixe
    éventuel, puis « -2 », « -3 »… en cas de doublon.

    Paramètres :
        titre     : titre de l'étape (peut être vide).
        existants : identifiants déjà utilisés dans le document.

    Retour :
        Identifiant valide (``modele.identifiant_etape_valide``) et absent de
        ``existants``.
    """
    base = texte_en_identifiant(titre)
    if not base or not base[0].isalpha():
        base = f"etape-{base}" if base else "etape"
    # Marge de 4 caractères pour un suffixe « -99 ».
    limite = LONGUEUR_MAX_IDENTIFIANT - 4
    if len(base) > limite:
        coupe = base[:limite]
        base = coupe.rsplit("-", 1)[0] if "-" in coupe[1:] else coupe
        base = base.strip("-")

    existants = set(existants)
    candidat, numero = base, 2
    while candidat in existants:
        candidat = f"{base}-{numero}"
        numero += 1
    return candidat


def references_vers(document: Document, identifiant: str) -> int:
    """Nombre de références internes visant une étape (avant suppression)."""
    elements = list(document.sections) + list(document.operatoire)
    references = [r for element in elements for r in element.references]
    references += [r for bloc in document.introduction for r in bloc.references]
    return sum(1 for r in references if not r.est_externe and r.etape == identifiant)


def renommer_etape(document: Document, indice: int, nouvel_identifiant: str) -> int:
    """Change l'identifiant d'une étape et met à jour les références internes.

    Paramètres :
        document           : document modifié.
        indice             : indice de l'étape.
        nouvel_identifiant : nouvel identifiant (la validité est contrôlée
                             par l'appelant, voir ``identifiant_etape_valide``).

    Retour :
        Nombre de références mises à jour.
    """
    ancien = document.etapes[indice].identifiant
    document.etapes[indice].identifiant = nouvel_identifiant
    if not ancien or ancien == nouvel_identifiant:
        return 0
    modifiees = 0
    tous_les_blocs = [b for e in list(document.sections) + list(document.operatoire)
                      for b in e.blocs] + list(document.introduction)
    for bloc in tous_les_blocs:
        nouveau_contenu = []
        for morceau in bloc.contenu:
            if (isinstance(morceau, Reference) and not morceau.est_externe
                    and morceau.etape == ancien):
                morceau = dataclasses.replace(morceau, etape=nouvel_identifiant)
                modifiees += 1
            nouveau_contenu.append(morceau)
        definir_contenu(bloc, nouveau_contenu)
    return modifiees


# ---------------------------------------------------------------------------
# Blocs
# ---------------------------------------------------------------------------

def definir_contenu(bloc: Bloc, contenu: list) -> None:
    """Remplace le contenu d'un bloc et tient son texte balisé à jour."""
    bloc.contenu = list(contenu)
    bloc.texte_source = serialiser(bloc.contenu)


def nouveau_bloc(type_bloc: str = TYPE_BLOC_PAR_DEFAUT) -> Bloc:
    """Bloc vide d'un type donné."""
    return Bloc(type_bloc=type_bloc)


def copie_neuve(element):
    """Copie profonde d'une étape, section ou d'un bloc, détachée du fichier.

    La copie n'a ni position ni nœud d'origine (``source = None``), elle ni
    ses blocs : l'écrivain lui donnera des nœuds neufs.
    """
    copie = copy.deepcopy(element)
    copie.position = Position()
    copie.source = None
    blocs = getattr(copie, "blocs", None)
    if blocs is None and hasattr(copie, "type_bloc"):
        blocs = []  # copie d'un bloc seul : son schéma est détaché ci-dessous
        _detacher_schema(copie)
    for bloc in blocs:
        bloc.position = Position()
        bloc.source = None
        _detacher_schema(bloc)
    for figure in getattr(copie, "figures", []):
        figure.position = Position()
        figure.source = None
        for annotation in figure.annotations:  # D60
            annotation.position = Position()
            annotation.source = None
    return copie


def _detacher_schema(bloc) -> None:
    """Retire positions et nœuds d'origine des éléments et liaisons du schéma
    d'un bloc copié (D68) : la copie reçoit des nœuds neufs à l'enregistrement."""
    schema = getattr(bloc, "schema", None)
    if schema is None:
        return
    for partie in (*schema.elements, *schema.liaisons):
        partie.position = Position()
        partie.source = None


def nouveau_bloc_schema(schema: Schema) -> Bloc:
    """Bloc schéma (D68) portant ``schema`` (type réservé, sans texte)."""
    return Bloc(type_bloc=TYPE_BLOC_SCHEMA, schema=schema)


def deplacer(liste: list, depart: int, arrivee: int) -> None:
    """Déplace un élément d'une liste (``arrivee`` : indice final de l'élément)."""
    element = liste.pop(depart)
    liste.insert(max(0, min(arrivee, len(liste))), element)


# ---------------------------------------------------------------------------
# Étapes et sections
# ---------------------------------------------------------------------------

def nouvelle_etape(document: Document, position: int | None = None,
                   titre: str = "Nouvelle étape",
                   position_operatoire: int | None = None) -> int:
    """Insère une étape avec un bloc vide et retourne son indice parmi les étapes.

    Paramètres :
        position            : rang qu'aura la nouvelle étape parmi les étapes
                              (0 = première) ; elle est placée juste **après**
                              l'étape précédente, donc dans le même groupe
                              qu'elle. ``None`` = à la fin du document.
        titre               : titre initial ; l'identifiant en est tiré (D27).
        position_operatoire : place exacte dans ``Document.operatoire``
                              (prioritaire ; ex. première étape d'un chapitre).
    """
    etape = Etape(
        identifiant=identifiant_depuis_titre(titre, {e.identifiant for e in document.etapes}),
        titre=titre,
        blocs=[nouveau_bloc()],
    )
    etapes = document.etapes
    if position_operatoire is not None:
        indice = position_operatoire
    elif position is None or position >= len(etapes):
        indice = len(document.operatoire)
    elif position <= 0:
        indice = document.indice_operatoire(etapes[0]) if etapes else len(document.operatoire)
    else:
        indice = document.indice_operatoire(etapes[position - 1]) + 1
    document.operatoire.insert(indice, etape)
    return _rang_etape(document, etape)


def _rang_etape(document: Document, etape: Etape) -> int:
    """Rang d'une étape parmi les étapes (par identité)."""
    return next(i for i, e in enumerate(document.etapes) if e is etape)


def dupliquer_etape(document: Document, indice: int) -> int:
    """Insère une copie de l'étape juste après elle ; retourne l'indice de la copie.

    La copie reçoit un identifiant neuf (« demontage-carter-2 ») : deux
    étapes ne peuvent pas partager un identifiant (cible des références).
    """
    original = document.etapes[indice]
    copie = copie_neuve(original)
    copie.identifiant = identifiant_depuis_titre(
        copie.titre or copie.identifiant, {e.identifiant for e in document.etapes})
    document.operatoire.insert(document.indice_operatoire(original) + 1, copie)
    return indice + 1


def supprimer_etape(document: Document, indice: int) -> Etape:
    """Retire l'étape de rang ``indice`` et la retourne."""
    etape = document.etapes[indice]
    document.operatoire.pop(document.indice_operatoire(etape))
    return etape


def decaler_etape(document: Document, indice: int, sens: int) -> int:
    """Monte (``sens`` = -1) ou descend (+1) une étape d'une place dans la séquence.

    Franchir un en-tête de groupe fait changer l'étape de groupe : montée
    au-dessus d'un en-tête de chapitre, elle termine le chapitre précédent ;
    descendue sous un en-tête, elle devient la première étape de ce groupe.
    Comme dans un plan Word.

    Retour :
        Nouveau rang de l'étape parmi les étapes.
    """
    etape = document.etapes[indice]
    position = document.indice_operatoire(etape)
    arrivee = position + sens
    if 0 <= arrivee < len(document.operatoire):
        deplacer(document.operatoire, position, arrivee)
    return _rang_etape(document, etape)


# ---------------------------------------------------------------------------
# Groupes de la partie opératoire : chapitres… (D37)
# ---------------------------------------------------------------------------

def tranche(document: Document, element: Etape | Groupe) -> tuple[int, int]:
    """Tranche ``[debut, fin)`` de ``operatoire`` occupée par un élément.

    Une étape occupe une place ; un groupe, son en-tête et tout son contenu.
    """
    if isinstance(element, Groupe):
        return document.etendue_groupe(element)
    debut = document.indice_operatoire(element)
    return debut, debut + 1


def deplacer_element(document: Document, element: Etape | Groupe, arrivee: int) -> bool:
    """Déplace une étape ou un groupe (avec son contenu) à la place ``arrivee``.

    Paramètres :
        arrivee : indice dans ``operatoire`` **avant** déplacement, devant
                  lequel l'élément est placé (``len(operatoire)`` = à la fin).

    Retour :
        Vrai si le document a changé. Un groupe déposé à l'intérieur de
        lui-même ne bouge pas.
    """
    debut, fin = tranche(document, element)
    if debut <= arrivee <= fin:
        return False  # à sa place, ou dans son propre contenu
    morceau = document.operatoire[debut:fin]
    del document.operatoire[debut:fin]
    if arrivee > fin:
        arrivee -= fin - debut
    document.operatoire[arrivee:arrivee] = morceau
    return True


def nouveau_groupe(document: Document, niveau: int = 1, avant: Etape | Groupe | None = None,
                   titre: str = "") -> Groupe:
    """Insère un en-tête de groupe (chapitre…) et le retourne.

    Placé **devant** ``avant`` (étape ou groupe) : les éléments qui suivent,
    jusqu'au groupe suivant, entrent dans le nouveau groupe. C'est ainsi
    qu'un ancien document à plat se range : on sélectionne la première
    étape du futur chapitre puis « + Chapitre ». ``None`` : à la fin.
    """
    groupe = Groupe(niveau=niveau, titre=titre)
    indice = len(document.operatoire) if avant is None else document.indice_operatoire(avant)
    document.operatoire.insert(indice, groupe)
    return groupe


def supprimer_groupe(document: Document, groupe: Groupe, avec_contenu: bool) -> None:
    """Retire un groupe.

    Paramètres :
        avec_contenu : vrai = l'en-tête et tout son contenu (étapes,
                       sous-groupes) ; faux = l'en-tête seul, son contenu
                       rejoint le groupe qui le précède.
    """
    debut, fin = document.etendue_groupe(groupe)
    del document.operatoire[debut:fin if avec_contenu else debut + 1]


def voisin_groupe(document: Document, groupe: Groupe, sens: int) -> Groupe | None:
    """Groupe de même niveau juste avant (``sens`` < 0) ou après, dans le même parent."""
    debut, fin = document.etendue_groupe(groupe)
    if sens < 0:
        for candidat in document.groupes:
            if candidat.niveau == groupe.niveau and document.etendue_groupe(candidat)[1] == debut:
                return candidat
        return None
    if fin < len(document.operatoire):
        suivant = document.operatoire[fin]
        if isinstance(suivant, Groupe) and suivant.niveau == groupe.niveau:
            return suivant
    return None


def decaler_groupe(document: Document, groupe: Groupe, sens: int) -> bool:
    """Échange un groupe (avec son contenu) avec son voisin de même niveau.

    Un groupe ne sort pas de son groupe parent : sans voisin de même niveau
    dans ce sens, rien ne change.

    Retour :
        Vrai si le document a changé.
    """
    voisin = voisin_groupe(document, groupe, sens)
    if voisin is None:
        return False
    if sens < 0:
        return deplacer_element(document, groupe, document.indice_operatoire(voisin))
    return deplacer_element(document, groupe, document.etendue_groupe(voisin)[1])


def nouvelle_section(document: Document, identifiant: str, structure: Structure) -> int:
    """Ajoute une section vide (un bloc) à sa place dans l'ordre de la structure.

    Retour :
        Indice de la nouvelle section.
    """
    ordre = [d.identifiant for d in structure.sections]
    rang = ordre.index(identifiant) if identifiant in ordre else len(ordre)
    position = 0
    for i, section in enumerate(document.sections):
        rang_existant = ordre.index(section.identifiant) if section.identifiant in ordre else len(ordre)
        if rang_existant <= rang:
            position = i + 1
    document.sections.insert(position, Section(identifiant=identifiant, blocs=[nouveau_bloc()]))
    return position


def sections_disponibles(document: Document, structure: Structure) -> list[str]:
    """Sections de la structure pas encore présentes dans le document."""
    presentes = {s.identifiant for s in document.sections}
    return [d.identifiant for d in structure.sections if d.identifiant not in presentes]


# ---------------------------------------------------------------------------
# Métadonnées et révisions
# ---------------------------------------------------------------------------

def definir_metadonnee(document: Document, cle: str, valeur) -> None:
    """Fixe une métadonnée ; une valeur vide la retire du document."""
    meta = document.metadonnees
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        meta.valeurs.pop(cle, None)
        meta.positions.pop(cle, None)
    else:
        meta.valeurs[cle] = valeur


def indice_suivant(indice: str | None, format_revision: FormatRevision) -> str:
    """Indice de révision qui suit ``indice`` (« A » → « B », « Z » → « AA »,
    « 02 » → « 03 », « 09 » → « 10 »). ``None`` ou invalide → premier indice."""
    if indice is None or not format_revision.est_valide(indice):
        return "A" if format_revision is FormatRevision.LETTRES else "01"
    rang = format_revision.rang(indice) + 1
    if format_revision is FormatRevision.NOMBRES:
        return str(rang).zfill(max(2, len(indice)))
    lettres = ""
    while rang:
        rang, reste = divmod(rang - 1, 26)
        lettres = chr(ord("A") + reste) + lettres
    return lettres


def nouvelle_revision(document: Document, structure: Structure, auteur: str = "",
                      date: datetime.date | None = None, objet: str = "") -> Revision:
    """Ouvre une nouvelle révision : ligne d'historique + métadonnées à jour.

    Règle métier (D23) : la révision courante est la dernière de
    l'historique et la date du document est la sienne ; les deux sont donc
    mises à jour ensemble.
    """
    derniere = document.historique[-1].indice if document.historique else None
    revision = Revision(
        indice=indice_suivant(derniere, structure.format_revision),
        date=date or datetime.date.today(),
        auteur=auteur,
        objet=objet,
    )
    document.historique.append(revision)
    definir_metadonnee(document, "revision", revision.indice)
    definir_metadonnee(document, "date", revision.date)
    return revision


# ---------------------------------------------------------------------------
# Nouveau document
# ---------------------------------------------------------------------------

def creer_document(reference: str, titre: str, auteur: str, structure: Structure,
                   date: datetime.date | None = None, pack: str | None = None) -> Document:
    """Document neuf, déjà valide une fois sa première étape rédigée.

    Contenu : métadonnées obligatoires remplies, révision initiale
    « Création », une première étape avec un bloc vide.

    Paramètres :
        structure : règles du pack choisi (type du document, format de révision).
        pack      : nom du pack, écrit dans la clé « pack: » (D35). L'éditeur
                    l'indique toujours, même pour le pack par défaut : changer
                    plus tard le pack par défaut du poste ne change pas celui
                    des documents déjà créés.
    """
    date = date or datetime.date.today()
    premier_indice = indice_suivant(None, structure.format_revision)
    document = Document(pack=pack, metadonnees=Metadonnees(valeurs={
        "reference": reference,
        "titre": titre,
        "type": structure.nom,
        "revision": premier_indice,
        "auteur": auteur,
        "date": date,
    }))
    document.historique.append(Revision(premier_indice, date, auteur, "Création"))
    nouvelle_etape(document, titre="Première étape")
    return document


def nom_dossier_document(reference: str, titre: str) -> str:
    """Nom du dossier d'un document : « PRO-012_demontage-du-carter ».

    Les caractères interdits dans un nom de fichier Windows sont retirés de
    la référence ; le titre est réduit à un identifiant court.
    """
    reference_propre = re.sub(r'[<>:"/\\|?*\s]+', "-", reference.strip()).strip("-.") or "document"
    morceau_titre = texte_en_identifiant(titre)[:40].strip("-")
    return f"{reference_propre}_{morceau_titre}" if morceau_titre else reference_propre


# ---------------------------------------------------------------------------
# Images (décision D16 : le dossier du document reste autonome)
# ---------------------------------------------------------------------------

def importer_image(dossier_document: Path, image: Path) -> str:
    """Rend une image utilisable par un document et retourne son chemin relatif.

    - Image déjà dans le dossier du document : chemin relatif inchangé.
    - Image ailleurs : **copiée** dans ``images/`` (nom conservé, suffixe
      « -2 », « -3 »… si un fichier différent porte déjà ce nom).

    Paramètres :
        dossier_document : dossier contenant le fichier .mogen.yaml.
        image            : image choisie par l'utilisateur.

    Retour :
        Chemin relatif au dossier du document, avec « / » (ex.
        « images/carter.jpg »), à écrire dans ``Figure.fichier``.

    Exceptions :
        OSError si la copie échoue.
    """
    dossier = dossier_document.resolve()
    image = image.resolve()
    if image.is_relative_to(dossier):
        return image.relative_to(dossier).as_posix()

    destination_dossier = dossier / DOSSIER_IMAGES
    destination_dossier.mkdir(parents=True, exist_ok=True)
    destination = destination_dossier / image.name
    numero = 2
    while destination.exists() and not _memes_octets(destination, image):
        destination = destination_dossier / f"{image.stem}-{numero}{image.suffix}"
        numero += 1
    if not destination.exists():
        shutil.copy2(image, destination)
    return destination.relative_to(dossier).as_posix()


def _memes_octets(a: Path, b: Path) -> bool:
    """Vrai si deux fichiers ont le même contenu (image déjà importée)."""
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


def enregistrer_image_collee(dossier_document: Path, donnees: bytes,
                             extension: str = ".png",
                             maintenant: datetime.datetime | None = None) -> str:
    """Enregistre une image venue du presse-papiers (ou glissée depuis une page
    web) dans ``images/`` et retourne son chemin relatif (D58).

    Le nom est fait de la date et de l'heure (« capture-20261103-142530.png »),
    avec suffixe « -2 », « -3 »… si ce nom est déjà pris par une autre image.
    La **même** image collée deux fois n'est pas dupliquée : le fichier déjà
    présent est réutilisé (comme ``importer_image``).

    Paramètres :
        dossier_document : dossier du document (dossier de travail du .mogen).
        donnees          : octets du fichier image (PNG en pratique : l'éditeur
                           convertit l'image du presse-papiers en PNG, format
                           sans perte que Word insère tel quel).
        extension        : extension du fichier écrit, avec le point.
        maintenant       : date et heure du nom (paramètre pour les tests).

    Retour :
        Chemin relatif au dossier du document, avec « / », à écrire dans
        ``Figure.fichier``.

    Exceptions :
        OSError si l'écriture échoue.
    """
    maintenant = maintenant or datetime.datetime.now()
    destination_dossier = dossier_document.resolve() / DOSSIER_IMAGES
    destination_dossier.mkdir(parents=True, exist_ok=True)
    # Image identique déjà collée : réutilisée (comparaison des octets, fichiers
    # « capture-* » seulement : les autres images ont été choisies à part).
    for existant in sorted(destination_dossier.glob(f"capture-*{extension}")):
        if existant.stat().st_size == len(donnees) and existant.read_bytes() == donnees:
            return existant.relative_to(dossier_document.resolve()).as_posix()
    base = f"capture-{maintenant:%Y%m%d-%H%M%S}"
    destination = destination_dossier / f"{base}{extension}"
    numero = 2
    while destination.exists():
        destination = destination_dossier / f"{base}-{numero}{extension}"
        numero += 1
    destination.write_bytes(donnees)
    return destination.relative_to(dossier_document.resolve()).as_posix()


# ---------------------------------------------------------------------------
# Figures d'une étape (D58)
# ---------------------------------------------------------------------------

def ajouter_figures(etape: Etape, fichiers: list[str]) -> None:
    """Ajoute une figure par image, à la fin de la liste de l'étape.

    Le titre est laissé vide : il est obligatoire (le validateur le
    signale) et l'éditeur place le curseur dans le champ du titre.

    Paramètres :
        etape    : étape à compléter.
        fichiers : chemins relatifs des images (« images/a.jpg »), déjà
                   copiés dans le dossier du document.
    """
    for fichier in fichiers:
        etape.figures.append(Figure(fichier=fichier))


def changer_image_figure(etape: Etape, indice: int, fichier: str) -> None:
    """Remplace l'image d'une figure ; son titre est gardé.

    Rotation, recadrage (D59) et annotations (D60) sont **remis à zéro** :
    ils avaient été placés sur l'ancienne photo et n'ont pas de raison de
    convenir à la nouvelle (Ctrl+Z rétablit l'ensemble si besoin).
    """
    figure = etape.figures[indice]
    figure.fichier = fichier
    figure.rotation = 0
    figure.recadrage = None
    figure.annotations = []


def tourner_recadrage(recadrage: tuple[float, float, float, float] | None,
                      sens: int) -> tuple[float, float, float, float] | None:
    """Recadrage exprimé dans l'image tournée d'un quart de tour de plus (D59).

    Le recadrage est donné dans le repère de l'image **après** rotation ;
    quand on tourne encore l'image, la même zone de la photo doit rester
    gardée : ses fractions changent de repère.

    Paramètres :
        recadrage : (gauche, haut, droite, bas) ou ``None`` (image entière).
        sens      : +1 = quart de tour horaire, -1 = antihoraire.

    Retour :
        Le recadrage dans le nouveau repère (``None`` reste ``None``).

    Exemple : la moitié gauche (0, 0, 0.5, 1), après un quart de tour
    horaire, devient la moitié haute (0, 0, 1, 0.5).
    """
    if recadrage is None:
        return None
    gauche, haut, droite, bas = recadrage
    if sens > 0:
        # Horaire : un point (x, y) va en (1 - y, x).
        return 1 - bas, gauche, 1 - haut, droite
    # Antihoraire : un point (x, y) va en (y, 1 - x).
    return haut, 1 - droite, bas, 1 - gauche


def tourner_figure(figure: Figure, sens: int) -> None:
    """Tourne une figure d'un quart de tour (+1 horaire, -1 antihoraire), D59.

    Le recadrage suit la rotation (la même zone de la photo reste gardée).
    """
    figure.rotation = (figure.rotation + 90 * (1 if sens > 0 else -1)) % 360
    figure.recadrage = tourner_recadrage(figure.recadrage, sens)


def retirer_figure(etape: Etape, indice: int) -> None:
    """Retire une figure de l'étape (l'image reste dans le dossier de travail
    jusqu'à l'enregistrement, D43 : Ctrl+Z la retrouve)."""
    del etape.figures[indice]
