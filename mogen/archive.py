"""
archive.py — Fichier document ``.mogen`` (archive zip) et dossier de travail.

Rôle du module
--------------
Depuis D41, un document MOGen est **un seul fichier** ``.mogen`` : une
archive zip (comme un ``.FCStd`` de FreeCAD) qui contient

    PRO-012_demontage-carter.mogen
    ├── mogen.txt        version du format d'archive (FORMAT_ARCHIVE)
    ├── document.yaml    contenu du document (format décrit dans ARCHITECTURE §5)
    └── images/…         images utilisées par les figures, et elles seules (D43)

Le Word généré n'est **jamais** stocké dans l'archive : il est écrit à côté.

Ce module fait tout ce qui touche à ce fichier, sans connaître ni le contenu
du YAML, ni Qt :

- ``extraire`` / ``ecrire_archive`` / ``creer_archive`` : passage archive ⇄
  dossier, écriture **atomique** (fichier temporaire à côté, puis
  remplacement) ;
- ``fichiers_a_conserver`` : images à mettre dans l'archive (D43) ;
- ``convertir_dossier`` : conversion unique d'un ancien document en dossier
  (D44), avec vérification de l'archive produite ;
- ``Session`` : dossier de travail d'un document ouvert dans l'éditeur, avec
  son verrou et la récupération après plantage (D45).

Place dans l'architecture (D42)
-------------------------------
Le cœur (lecteur, validateur, écrivain, rendu) travaille toujours sur un
**dossier** : ``document.yaml`` + ``images/``. Ce module est une couche
autour :

    .mogen ──[extraire]──► dossier de travail ──[lecteur]──► Document
    .mogen ◄─[ecrire_archive]─ dossier de travail ◄─[ecrivain]── Document

Partie du cœur, **sans dépendance à Qt** (testable seul) ; dépend seulement
de ``erreurs`` et de la bibliothèque standard (``zipfile``). L'envoi d'un
ancien dossier à la corbeille est fait par l'appelant (l'interface utilise
``QFile.moveToTrash``) : ce module ne supprime jamais un dossier de
l'utilisateur.

Dossiers de travail et récupération (D45)
-----------------------------------------
Chaque document ouvert dans l'éditeur a un dossier de travail dans
``<racine>/<clé>/`` (racine : ``MOGen/travail/``, choisie par l'appelant) :

    travail/PRO-012_demontage-carter-3f2a9c1b04d5/
    ├── session.json     archive concernée, dates, travail « modifié » ou non
    ├── session.lock     verrou tenu par le processus qui a ouvert le document
    └── contenu/         document.yaml + images, extraits de l'archive

- Le **verrou** est un verrou de fichier du système (``msvcrt.locking`` sous
  Windows, ``fcntl.flock`` ailleurs). Le système le libère tout seul quand
  le processus s'arrête, même brutalement : un verrou libre sur un dossier
  existant signifie donc « MOGen s'est arrêté sans fermer ce document ».
  (Un numéro de processus enregistré ne suffirait pas : Windows réutilise
  ces numéros.)
- L'éditeur réécrit ``contenu/document.yaml`` peu après chaque modification
  et marque la session « modifiée » (``Session.marquer``). Après un
  plantage, un dossier de travail orphelin et modifié est **récupérable**.
- Fermeture normale (``Session.fermer``) : verrou rendu, dossier supprimé.

Conventions
-----------
- Noms dans l'archive : séparateur « / », toujours relatifs, jamais « .. ».
  Une archive qui ne respecte pas cette règle est refusée (elle pourrait
  écrire hors du dossier de travail).
- Images déjà compressées (jpg, png, gif) stockées sans recompression : rien
  à gagner, et l'enregistrement reste rapide malgré les photos. Le YAML et
  les autres fichiers sont compressés.
- Erreurs liées au contenu d'une archive (illisible, incomplète, version
  trop récente, document déjà ouvert) : ``ErreurSaisie`` avec le nom du
  fichier, sans traceback. Erreurs du disque (droits, disque plein) :
  ``OSError``, laissée à l'appelant qui l'affiche.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Iterable

from .erreurs import Diagnostic, Diagnostics, ErreurSaisie, Position
from .traduction import _

#: Extension d'un document MOGen (D41).
EXTENSION = ".mogen"

#: Extension des anciens documents en dossier (avant D41), à convertir (D44).
EXTENSION_ANCIENNE = ".mogen.yaml"

#: Nom fixe du fichier de contenu dans l'archive.
NOM_DOCUMENT = "document.yaml"

#: Fichier qui indique la version du format d'archive.
NOM_VERSION = "mogen.txt"

#: Version du format d'archive écrite par ce module. À augmenter seulement si
#: l'organisation de l'archive change (pas pour une nouvelle clé du YAML,
#: déjà tolérée par le lecteur). Une archive d'une version plus récente est
#: refusée : un MOGen plus ancien risquerait de la réécrire en perdant ce
#: qu'il ne connaît pas.
FORMAT_ARCHIVE = 1

#: Extensions d'images déjà compressées : stockées telles quelles.
EXTENSIONS_SANS_COMPRESSION = {".jpg", ".jpeg", ".png", ".gif"}

#: Fichiers d'un dossier de travail (voir l'en-tête du module).
NOM_SESSION = "session.json"
NOM_VERROU = "session.lock"
NOM_CONTENU = "contenu"

#: Fichiers d'un ancien dossier jamais repris à la conversion : verrous et
#: fichiers temporaires de Word, vignettes de Windows ou macOS.
MOTIFS_IGNORES = re.compile(r"^(~\$.*|.*\.tmp|thumbs\.db|desktop\.ini|\.ds_store)$",
                            re.IGNORECASE)

#: Documents produits rangés jusqu'ici dans le dossier du document : à la
#: conversion, ils sont déplacés à côté du .mogen (D41 : jamais dans l'archive).
EXTENSIONS_SORTIES = {".docx", ".pdf"}


# ---------------------------------------------------------------------------
# Reconnaissance des chemins
# ---------------------------------------------------------------------------

def est_archive(chemin: Path | str) -> bool:
    """Vrai si le chemin porte l'extension d'un document MOGen (``.mogen``)."""
    return str(chemin).lower().endswith(EXTENSION)


def est_ancien_document(chemin: Path | str) -> bool:
    """Vrai si le chemin désigne un ancien document à convertir (D44).

    Ancien document : un fichier ``*.mogen.yaml``, ou un dossier qui en
    contient un à sa racine.
    """
    chemin = Path(chemin)
    if chemin.is_dir():
        return any(chemin.glob(f"*{EXTENSION_ANCIENNE}"))
    return chemin.name.lower().endswith(EXTENSION_ANCIENNE)


def nom_dans_archive(chemin_relatif: str) -> str | None:
    """Forme normalisée d'un chemin relatif (« images/a.jpg »), ou ``None`` s'il est refusé.

    Refusés : chemin vide, absolu, avec lecteur Windows (« C: »), ou qui
    remonte (« .. ») : il désignerait un fichier hors du dossier du document.
    Les « \\ » écrits à la main sous Windows sont acceptés et convertis.

    Paramètres :
        chemin_relatif : chemin tel qu'écrit dans le document ou l'archive.
    """
    texte = (chemin_relatif or "").replace("\\", "/").strip()
    if not texte or texte.startswith("/") or ":" in texte:
        return None
    morceaux = [m for m in PurePosixPath(texte).parts if m not in ("", ".")]
    if not morceaux or ".." in morceaux:
        return None
    return "/".join(morceaux)


def nommer_diagnostics(diagnostics: Iterable[Diagnostic], archive: Path | str) -> Diagnostics:
    """Remplace « document.yaml » par le nom de l'archive dans les positions.

    Le cœur lit le ``document.yaml`` extrait de l'archive : ses diagnostics
    disent donc « document.yaml:12 ». L'utilisateur, lui, ne connaît que son
    fichier ``.mogen`` : « PRO-012_carter.mogen:12 » (la ligne est celle de
    ``document.yaml`` dans l'archive, ARCHITECTURE §5).

    Paramètres :
        diagnostics : diagnostics à présenter.
        archive     : fichier ``.mogen`` (seul son nom est utilisé).

    Retour :
        Nouvelle collection ; les positions d'autres fichiers (pack…) sont
        laissées telles quelles.
    """
    nom = Path(archive).name
    resultat = Diagnostics()
    for diagnostic in diagnostics:
        if diagnostic.position.fichier == NOM_DOCUMENT:
            diagnostic = replace(diagnostic, position=replace(diagnostic.position, fichier=nom))
        resultat.ajouter(diagnostic)
    return resultat


def chemins_figures(document) -> list[str]:
    """Chemins des images utilisées par les figures d'un document (D43).

    Paramètres :
        document : ``modele.Document`` (non typé ici : ce module ne dépend
                   pas du modèle, il ne lit que ``etapes[].figures[].fichier``).

    Retour :
        Chemins tels qu'écrits dans le document (« images/carter.jpg »), dans
        l'ordre des étapes puis des figures (D58) ; une image utilisée deux
        fois apparaît deux fois (sans conséquence pour l'archive).
    """
    return [figure.fichier for etape in document.etapes
            for figure in etape.figures if figure.fichier]


# ---------------------------------------------------------------------------
# Lecture d'une archive
# ---------------------------------------------------------------------------

def _ouvrir_zip(archive: Path) -> zipfile.ZipFile:
    """Ouvre une archive en lecture ; ``ErreurSaisie`` si ce n'en est pas une.

    Exceptions :
        ErreurSaisie : fichier introuvable ou pas une archive zip.
    """
    position = Position(archive.name)
    try:
        return zipfile.ZipFile(archive)
    except FileNotFoundError:
        raise ErreurSaisie(_("fichier introuvable : {archive}").format(archive=archive), position) from None
    except (zipfile.BadZipFile, OSError) as erreur:
        raise ErreurSaisie(
            _("ce fichier n'est pas un document MOGen lisible (archive endommagée ou d'un autre "
              "type) : {erreur}").format(erreur=erreur), position) from None


def _controler(zip_entree: zipfile.ZipFile, archive: Path) -> list[tuple[zipfile.ZipInfo, str]]:
    """Contrôle le contenu d'une archive avant extraction.

    Retour :
        Les fichiers à extraire : (entrée zip, nom normalisé).

    Exceptions :
        ErreurSaisie : nom dangereux, ``document.yaml`` absent, version du
        format plus récente que ce MOGen.
    """
    position = Position(archive.name)
    fichiers = []
    for entree in zip_entree.infolist():
        if entree.is_dir():
            continue
        nom = nom_dans_archive(entree.filename)
        if nom is None:
            raise ErreurSaisie(_("archive refusée : chemin dangereux « {chemin} ».").format(
                                   chemin=entree.filename),
                               position)
        fichiers.append((entree, nom))
    noms = {nom for _entree, nom in fichiers}
    if NOM_DOCUMENT not in noms:
        raise ErreurSaisie(_("ce fichier n'est pas un document MOGen : « {document} » est "
                             "absent de l'archive.").format(document=NOM_DOCUMENT), position)
    if NOM_VERSION in noms:
        version = _version_lue(zip_entree.read(NOM_VERSION))
        if version is not None and version > FORMAT_ARCHIVE:
            raise ErreurSaisie(
                _("ce document a été enregistré par une version plus récente de MOGen (format "
                  "{version}, ce MOGen lit le format {format_lisible}) : mettez MOGen à jour "
                  "pour l'ouvrir.").format(version=version, format_lisible=FORMAT_ARCHIVE), position)
    return fichiers


def _version_lue(octets: bytes) -> int | None:
    """Version lue dans ``mogen.txt`` (ligne « format: N »), ou ``None``."""
    trouve = re.search(rb"^format:\s*(\d+)", octets, re.MULTILINE)
    return int(trouve.group(1)) if trouve else None


def lire_document_archive(archive: Path) -> bytes:
    """Contenu brut de ``document.yaml`` d'une archive, sans rien extraire.

    Sert à comparer un travail récupéré avec la version enregistrée, et
    servira au futur catalogue (lecture des seules métadonnées).

    Exceptions :
        ErreurSaisie : archive illisible ou incomplète (voir ``_controler``).
    """
    archive = Path(archive)
    with _ouvrir_zip(archive) as zip_entree:
        _controler(zip_entree, archive)
        return zip_entree.read(NOM_DOCUMENT)


def extraire(archive: Path, dossier: Path) -> Path:
    """Extrait une archive dans un dossier (créé si besoin).

    Le dossier n'est pas vidé avant : l'appelant fournit un dossier vide
    (voir ``Session``).

    Paramètres :
        archive : fichier ``.mogen``.
        dossier : dossier de destination.

    Retour :
        Chemin du ``document.yaml`` extrait.

    Exceptions :
        ErreurSaisie : archive illisible, incomplète, endommagée (contrôle
        des sommes de contrôle), ou version trop récente.
        OSError      : écriture impossible dans ``dossier``.
    """
    archive, dossier = Path(archive), Path(dossier)
    with _ouvrir_zip(archive) as zip_entree:
        fichiers = _controler(zip_entree, archive)
        dossier.mkdir(parents=True, exist_ok=True)
        for entree, nom in fichiers:
            destination = dossier.joinpath(*nom.split("/"))
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                with zip_entree.open(entree) as source, open(destination, "wb") as cible:
                    shutil.copyfileobj(source, cible)
            except (zipfile.BadZipFile, zlib.error) as erreur:
                # Somme de contrôle fausse : fichier abîmé (copie interrompue…).
                raise ErreurSaisie(_("archive endommagée : « {nom} » est illisible ({erreur}).").format(
                                       nom=nom, erreur=erreur),
                                   Position(archive.name)) from None
    return dossier / NOM_DOCUMENT


def empreinte(chemin: Path) -> str | None:
    """Empreinte (SHA-256) du contenu d'un fichier, ou ``None`` s'il est illisible.

    Sert à l'éditeur à reconnaître, quand le fichier change sur le disque,
    son propre enregistrement (même empreinte) d'une modification extérieure.
    Une empreinte plutôt que les octets : une archive avec photos peut peser
    plusieurs dizaines de Mo.
    """
    calcul = hashlib.sha256()
    try:
        with open(chemin, "rb") as fichier:
            for morceau in iter(lambda: fichier.read(1 << 20), b""):
                calcul.update(morceau)
    except OSError:
        return None
    return calcul.hexdigest()


# ---------------------------------------------------------------------------
# Écriture d'une archive
# ---------------------------------------------------------------------------

def _texte_version() -> bytes:
    """Contenu de ``mogen.txt`` : lisible par un humain qui ouvre l'archive."""
    return (f"MOGen - document de mode opératoire\nformat: {FORMAT_ARCHIVE}\n"
            f"contenu: {NOM_DOCUMENT} + images\n").encode("utf-8")


def _compression(nom: str) -> int:
    """Méthode zip d'un fichier : stocké tel quel s'il est déjà compressé."""
    if Path(nom).suffix.lower() in EXTENSIONS_SANS_COMPRESSION:
        return zipfile.ZIP_STORED
    return zipfile.ZIP_DEFLATED


def _ecrire_zip(archive: Path, contenu: list[tuple[str, Path | bytes]]) -> None:
    """Écrit une archive de façon atomique.

    L'archive est écrite dans un fichier temporaire **du même dossier**, puis
    remplace l'ancienne en une opération (``os.replace``) : une coupure ou un
    disque plein pendant l'écriture laisse l'ancienne archive intacte.

    Paramètres :
        archive : fichier ``.mogen`` à écrire (créé ou remplacé).
        contenu : (nom dans l'archive, fichier source ou octets), dans
                  l'ordre d'écriture.

    Exceptions :
        OSError : écriture impossible (droits, disque plein, fichier ouvert
        par un autre programme sous Windows…).
    """
    archive = Path(archive)
    archive.parent.mkdir(parents=True, exist_ok=True)
    descripteur, temporaire = tempfile.mkstemp(prefix=f".{archive.name}.", suffix=".tmp",
                                               dir=archive.parent)
    os.close(descripteur)
    try:
        with zipfile.ZipFile(temporaire, "w") as zip_sortie:
            for nom, source in contenu:
                if isinstance(source, bytes):
                    zip_sortie.writestr(nom, source, compress_type=_compression(nom))
                else:
                    zip_sortie.write(source, nom, compress_type=_compression(nom))
        _droits_comme(archive, Path(temporaire))
        os.replace(temporaire, archive)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise


def _droits_comme(archive: Path, temporaire: Path) -> None:
    """Donne au fichier temporaire les droits d'accès qu'aura l'archive.

    ``mkstemp`` crée un fichier lisible par son seul propriétaire ; sans
    correction, chaque enregistrement retirerait la lecture aux autres
    utilisateurs (Linux, partages). Droits repris de l'archive remplacée,
    sinon droits ordinaires d'un nouveau fichier (masque du système).
    Sous Windows, seul l'attribut lecture seule est concerné. Un échec est
    ignoré : les droits ne justifient pas de refuser l'enregistrement.
    """
    try:
        if archive.exists():
            mode = stat.S_IMODE(archive.stat().st_mode)
        else:
            masque = os.umask(0)
            os.umask(masque)
            mode = 0o666 & ~masque
        os.chmod(temporaire, mode | stat.S_IWUSR)
    except OSError:
        pass


def fichiers_a_conserver(dossier: Path, chemins_figures: Iterable[str]) -> list[str]:
    """Fichiers à mettre dans l'archive en plus de ``document.yaml`` (D43).

    Règle métier : seules les images **utilisées par une figure** sont
    gardées ; une photo remplacée ou une figure retirée ne s'accumule pas
    dans le document. Une figure qui vise une image absente, un chemin absolu
    ou hors du dossier (signalés par le validateur) n'ajoute rien.

    Paramètres :
        dossier         : dossier de travail (celui de ``document.yaml``).
        chemins_figures : chemins des figures tels qu'écrits dans le document
                          (``Figure.fichier``).

    Retour :
        Noms normalisés (« images/carter.jpg »), sans doublon, dans l'ordre
        des figures.
    """
    dossier = Path(dossier)
    retenus: list[str] = []
    for chemin in chemins_figures:
        nom = nom_dans_archive(chemin)
        if nom is None or nom in retenus or nom in (NOM_DOCUMENT, NOM_VERSION):
            continue
        if dossier.joinpath(*nom.split("/")).is_file():
            retenus.append(nom)
    return retenus


def ecrire_archive(dossier: Path, archive: Path, chemins_figures: Iterable[str]) -> str:
    """Construit l'archive d'un document à partir de son dossier de travail.

    Contenu : ``mogen.txt``, ``document.yaml``, puis les images retenues par
    ``fichiers_a_conserver`` (D43).

    Paramètres :
        dossier         : dossier contenant ``document.yaml`` (déjà écrit par
                          l'écrivain) et les images.
        archive         : fichier ``.mogen`` à écrire (créé ou remplacé).
        chemins_figures : chemins des figures du document.

    Retour :
        Empreinte de l'archive écrite (voir ``empreinte``).

    Exceptions :
        OSError : ``document.yaml`` absent ou écriture impossible.
    """
    dossier = Path(dossier)
    document = dossier / NOM_DOCUMENT
    if not document.is_file():
        raise FileNotFoundError(_("{document} absent du dossier de travail ({dossier})").format(
                                    document=NOM_DOCUMENT, dossier=dossier))
    contenu: list[tuple[str, Path | bytes]] = [(NOM_VERSION, _texte_version()),
                                               (NOM_DOCUMENT, document)]
    for nom in fichiers_a_conserver(dossier, chemins_figures):
        contenu.append((nom, dossier.joinpath(*nom.split("/"))))
    _ecrire_zip(Path(archive), contenu)
    return empreinte(archive)


def creer_archive(archive: Path, octets_document: bytes) -> str:
    """Crée l'archive d'un nouveau document (sans image).

    Paramètres :
        archive         : fichier ``.mogen`` à créer.
        octets_document : contenu de ``document.yaml`` (écrit par l'écrivain).

    Retour :
        Empreinte de l'archive écrite.

    Exceptions :
        OSError : écriture impossible.
    """
    _ecrire_zip(Path(archive), [(NOM_VERSION, _texte_version()),
                                (NOM_DOCUMENT, octets_document)])
    return empreinte(archive)


# ---------------------------------------------------------------------------
# Conversion d'un ancien document en dossier (D44)
# ---------------------------------------------------------------------------

@dataclass
class RapportConversion:
    """Résultat d'une conversion d'ancien dossier.

    Attributs :
        archive  : fichier ``.mogen`` créé.
        dossier  : ancien dossier (laissé en place : l'appelant l'envoie à la
                   corbeille, après la conversion réussie).
        fichiers : noms mis dans l'archive (hors ``mogen.txt``).
        deplaces : Word / PDF générés, déplacés à côté de l'archive.
    """

    archive: Path
    dossier: Path
    fichiers: list[str] = field(default_factory=list)
    deplaces: list[Path] = field(default_factory=list)


def trouver_ancien_document(chemin: Path) -> Path:
    """Fichier ``*.mogen.yaml`` d'un ancien document (dossier ou fichier).

    Exceptions :
        ErreurSaisie : aucun document dans le dossier, ou plusieurs (la
        conversion envoie le dossier entier à la corbeille : elle n'est
        acceptée que pour un dossier qui ne contient qu'un document).
    """
    chemin = Path(chemin)
    dossier = chemin if chemin.is_dir() else chemin.parent
    trouves = sorted(p for p in dossier.rglob("*") if p.is_file()
                     and p.name.lower().endswith(EXTENSION_ANCIENNE))
    position = Position(dossier.name)
    if not trouves or (chemin.is_file() and chemin.resolve() not in
                       [p.resolve() for p in trouves]):
        raise ErreurSaisie(_("aucun document MOGen (*{extension}) dans le dossier "
                             "{dossier}.").format(
                               extension=EXTENSION_ANCIENNE, dossier=dossier), position)
    if len(trouves) > 1:
        noms = ", ".join(str(p.relative_to(dossier)) for p in trouves)
        raise ErreurSaisie(
            _("conversion impossible : le dossier {dossier} contient plusieurs documents "
              "({noms}). Un dossier converti est envoyé à la corbeille : rangez chaque document "
              "dans son propre dossier, puis ouvrez-les un par un.").format(
                dossier=dossier, noms=noms), position)
    if trouves[0].parent != dossier:
        raise ErreurSaisie(_("conversion impossible : le document doit être à la racine de son "
                             "dossier ({trouves}).").format(trouves=trouves[0]), position)
    return trouves[0]


def convertir_dossier(chemin: Path) -> RapportConversion:
    """Convertit un ancien document en dossier en fichier ``.mogen`` (D44).

    Étapes :
    1. trouver le ``*.mogen.yaml`` (seul document du dossier) ;
    2. archive ``<nom du dossier>.mogen``, **à côté** du dossier : le YAML
       devient ``document.yaml`` ; **tous** les autres fichiers du dossier
       sont repris (rien n'est perdu ; les images inutilisées seront écartées
       au premier enregistrement, D43), sauf les fichiers temporaires
       (``MOTIFS_IGNORES``) et les Word / PDF à la racine ;
    3. **vérification** : l'archive est relue, sa liste de fichiers et le
       contenu de chacun (somme de contrôle recalculée sur l'original) sont
       comparés au dossier ; en cas d'écart, l'archive est supprimée ;
    4. les Word / PDF générés sont déplacés à côté de l'archive (D41).

    Le dossier d'origine n'est **pas** supprimé : l'appelant l'envoie à la
    corbeille une fois la conversion réussie.

    Paramètres :
        chemin : ancien dossier de document, ou son fichier ``*.mogen.yaml``.

    Retour :
        ``RapportConversion``.

    Exceptions :
        ErreurSaisie : pas de document, plusieurs documents, archive ou
        Word homonyme déjà présent à côté, vérification échouée.
        OSError      : lecture ou écriture impossible.
    """
    yaml = trouver_ancien_document(Path(chemin))
    dossier = yaml.parent
    archive = dossier.parent / f"{dossier.name}{EXTENSION}"
    position = Position(dossier.name)
    if archive.exists():
        raise ErreurSaisie(_("conversion impossible : {fichier} existe déjà à côté du dossier. "
                             "Renommez ou déplacez l'un des deux, puis recommencez.").format(
                               fichier=archive.name),
                           position)

    contenu: list[tuple[str, Path]] = [(NOM_DOCUMENT, yaml)]
    sorties: list[Path] = []
    for fichier in sorted(p for p in dossier.rglob("*") if p.is_file()):
        relatif = fichier.relative_to(dossier)
        if fichier == yaml or MOTIFS_IGNORES.match(fichier.name):
            continue
        if len(relatif.parts) == 1 and fichier.suffix.lower() in EXTENSIONS_SORTIES:
            sorties.append(fichier)
            continue
        nom = relatif.as_posix()
        if nom in (NOM_DOCUMENT, NOM_VERSION):
            # Nom réservé de l'archive : improbable dans un ancien dossier ;
            # on refuse plutôt que d'écraser l'un par l'autre.
            raise ErreurSaisie(_("conversion impossible : le dossier contient déjà un fichier « "
                                 "{nom} », nom réservé du format .mogen.").format(nom=nom), position)
        contenu.append((nom, fichier))
    homonymes = [s.name for s in sorties if (archive.parent / s.name).exists()]
    if homonymes:
        raise ErreurSaisie(
            _("conversion impossible : {homonymes} existe déjà à côté du dossier ; ce Word ou "
              "PDF devait y être déplacé. Renommez l'un des deux, puis recommencez.").format(
                homonymes=', '.join(homonymes)),
            position)

    _ecrire_zip(archive, [(NOM_VERSION, _texte_version())] + list(contenu))
    try:
        _verifier_conversion(archive, contenu)
    except BaseException:
        archive.unlink(missing_ok=True)
        raise

    deplaces = []
    for sortie in sorties:
        destination = archive.parent / sortie.name
        shutil.move(str(sortie), str(destination))
        deplaces.append(destination)
    return RapportConversion(archive=archive, dossier=dossier,
                             fichiers=[nom for nom, _donnees in contenu], deplaces=deplaces)


def _crc32(chemin: Path) -> int:
    """Somme de contrôle CRC-32 d'un fichier (celle qu'utilise le format zip)."""
    valeur = 0
    with open(chemin, "rb") as fichier:
        for morceau in iter(lambda: fichier.read(1 << 20), b""):
            valeur = zlib.crc32(morceau, valeur)
    return valeur


def _verifier_conversion(archive: Path, contenu: list[tuple[str, Path]]) -> None:
    """Relit l'archive d'une conversion et la compare aux fichiers d'origine.

    Contrôles : liste des noms identique ; pour chaque fichier, taille et
    CRC-32 de l'archive égaux à ceux de l'original **relu sur le disque** ;
    archive entière décompressible (``testzip``).

    Exceptions :
        ErreurSaisie : un écart (le dossier d'origine ne doit alors pas être
        supprimé).
    """
    position = Position(archive.name)
    attendus = {nom: chemin for nom, chemin in contenu}
    with _ouvrir_zip(archive) as zip_entree:
        presents = {e.filename: e for e in zip_entree.infolist()}
        if set(presents) != set(attendus) | {NOM_VERSION}:
            raise ErreurSaisie(_("vérification de la conversion échouée : la liste des fichiers "
                                 "de l'archive ne correspond pas au dossier."), position)
        for nom, chemin in attendus.items():
            entree = presents[nom]
            if entree.file_size != chemin.stat().st_size or entree.CRC != _crc32(chemin):
                raise ErreurSaisie(_("vérification de la conversion échouée pour « {nom} » : "
                                     "contenu différent de l'original.").format(nom=nom), position)
        if zip_entree.testzip() is not None:
            raise ErreurSaisie(_("vérification de la conversion échouée : archive illisible."),
                               position)


# ---------------------------------------------------------------------------
# Verrou d'un dossier de travail
# ---------------------------------------------------------------------------

class _Verrou:
    """Verrou de fichier exclusif, libéré par le système à l'arrêt du processus.

    Windows : ``msvcrt.locking`` sur le premier octet du fichier ; ailleurs :
    ``fcntl.flock``. Dans les deux cas, une deuxième ouverture (autre
    processus, ou même processus par un autre descripteur) échoue tant que
    le verrou est tenu.
    """

    def __init__(self, chemin: Path) -> None:
        self.chemin = Path(chemin)
        self._descripteur: int | None = None

    @property
    def tenu(self) -> bool:
        """Vrai si ce verrou est tenu par cet objet."""
        return self._descripteur is not None

    def prendre(self) -> bool:
        """Essaie de prendre le verrou sans attendre. Vrai si réussi."""
        if self.tenu:
            return True
        drapeaux = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
        descripteur = os.open(self.chemin, drapeaux, 0o644)
        try:
            if os.name == "nt":  # pragma: no cover - testé sous Windows seulement
                import msvcrt
                os.lseek(descripteur, 0, os.SEEK_SET)
                msvcrt.locking(descripteur, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(descripteur, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(descripteur)
            return False
        self._descripteur = descripteur
        return True

    def rendre(self) -> None:
        """Libère le verrou (sans effet s'il n'est pas tenu)."""
        if self._descripteur is None:
            return
        try:
            if os.name == "nt":  # pragma: no cover
                import msvcrt
                os.lseek(self._descripteur, 0, os.SEEK_SET)
                msvcrt.locking(self._descripteur, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._descripteur, fcntl.LOCK_UN)
        except OSError:
            pass  # la fermeture ci-dessous libère de toute façon le verrou
        finally:
            os.close(self._descripteur)
            self._descripteur = None


def _supprimer_dossier(dossier: Path) -> None:
    """Supprime un dossier de travail, y compris ses fichiers en lecture seule.

    Une image importée garde l'attribut « lecture seule » de l'original
    (copie avec ``shutil.copy2``) ; sous Windows, ``shutil.rmtree`` refuse
    alors de la supprimer. On retire l'attribut et on réessaie.
    """
    def forcer(fonction, chemin, _erreur) -> None:
        os.chmod(chemin, stat.S_IWRITE)
        fonction(chemin)

    if not Path(dossier).exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(dossier, onexc=forcer)
    else:  # pragma: no cover - Python portable du poste : 3.13
        shutil.rmtree(dossier, onerror=forcer)


# ---------------------------------------------------------------------------
# Session : dossier de travail d'un document ouvert (D45)
# ---------------------------------------------------------------------------

def _maintenant() -> str:
    """Date et heure locales au format ISO, à la seconde (session.json)."""
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def cle_dossier(archive: Path) -> str:
    """Nom du dossier de travail d'une archive : « <nom>-<empreinte du chemin> ».

    Le début (nom de l'archive, nettoyé) aide à s'y retrouver dans
    ``travail/`` ; la fin (12 caractères de l'empreinte SHA-1 du chemin
    complet, casse uniformisée sous Windows) distingue deux documents de
    même nom rangés dans des dossiers différents.
    """
    try:
        absolu = Path(archive).resolve()
    except OSError:
        absolu = Path(archive).absolute()
    chemin = os.path.normcase(str(absolu))
    nom = re.sub(r"[^A-Za-z0-9._-]+", "-", absolu.stem)[:40].strip("-.") or "document"
    return f"{nom}-{hashlib.sha1(chemin.encode('utf-8')).hexdigest()[:12]}"


@dataclass
class InfoSession:
    """Dossier de travail laissé par un MOGen arrêté sans fermer le document.

    Attributs :
        archive    : document concerné.
        dossier    : dossier de travail.
        modifie_le : date du dernier travail enregistré dans le dossier de
                     travail (texte ISO), si connue.
    """

    archive: Path
    dossier: Path
    modifie_le: str | None = None


def _lire_session(dossier: Path) -> dict:
    """Contenu de ``session.json`` (dictionnaire vide s'il est absent ou illisible)."""
    try:
        donnees = json.loads((Path(dossier) / NOM_SESSION).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return donnees if isinstance(donnees, dict) else {}


def sessions_recuperables(racine: Path) -> list[InfoSession]:
    """Travaux non enregistrés laissés par un arrêt brutal de MOGen.

    Un dossier de travail est retenu s'il est marqué « modifié », contient
    son ``document.yaml`` et que son verrou est libre (aucun MOGen ne l'a
    ouvert). Utilisé au démarrage de l'éditeur pour proposer la récupération.

    Paramètres :
        racine : dossier des dossiers de travail (``MOGen/travail``).

    Retour :
        Les sessions récupérables, de la plus récente à la plus ancienne.
    """
    racine = Path(racine)
    if not racine.is_dir():
        return []
    trouvees = []
    for dossier in racine.iterdir():
        donnees = _lire_session(dossier)
        if not (dossier.is_dir() and donnees.get("modifie") and donnees.get("archive")
                and (dossier / NOM_CONTENU / NOM_DOCUMENT).is_file()):
            continue
        verrou = _Verrou(dossier / NOM_VERROU)
        if not verrou.prendre():
            continue  # ouvert par un MOGen en cours d'exécution
        verrou.rendre()
        trouvees.append(InfoSession(Path(donnees["archive"]), dossier,
                                    donnees.get("modifie_le")))
    trouvees.sort(key=lambda s: s.modifie_le or "", reverse=True)
    return trouvees


def nettoyer(racine: Path) -> int:
    """Supprime les dossiers de travail abandonnés **sans** travail à récupérer.

    Un dossier est supprimé si son verrou est libre et qu'il n'est pas
    marqué « modifié » (MOGen arrêté pendant qu'un document non modifié
    était ouvert). Les dossiers récupérables sont laissés : seul
    l'utilisateur décide de les abandonner.

    Retour :
        Nombre de dossiers supprimés.
    """
    racine = Path(racine)
    if not racine.is_dir():
        return 0
    supprimes = 0
    for dossier in racine.iterdir():
        if not dossier.is_dir() or _lire_session(dossier).get("modifie"):
            continue
        verrou = _Verrou(dossier / NOM_VERROU)
        try:
            if not verrou.prendre():
                continue
        except OSError:
            continue
        verrou.rendre()
        try:
            _supprimer_dossier(dossier)
            supprimes += 1
        except OSError:
            pass  # sera retenté au prochain démarrage
    return supprimes


class Session:
    """Dossier de travail d'un document ouvert dans l'éditeur (D42, D45).

    Usage :
        session = Session.ouvrir(archive, racine)   # verrou pris
        if session.recuperable:                     # travail laissé par un plantage
            … demander à l'utilisateur …
        session.preparer(recuperer=…)               # extraction (ou reprise)
        … lecteur sur session.document, éditions, ecrivain sur session.document …
        session.marquer(True)                       # travail modifié, à récupérer
        session.enregistrer(chemins_figures)        # reconstruit l'archive
        session.fermer()                            # verrou rendu, dossier supprimé

    Attributs :
        archive     : fichier ``.mogen`` de l'utilisateur.
        dossier     : dossier de travail (``<racine>/<clé>``).
        contenu     : dossier du document (``dossier/contenu``) : c'est le
                      « dossier du document » vu par le cœur (images
                      relatives à lui).
        document    : ``contenu/document.yaml``.
        recuperable : un travail modifié et non enregistré a été trouvé à
                      l'ouverture (arrêt brutal de MOGen).
        modifie_le  : date de ce travail (texte ISO), si connue.
    """

    def __init__(self, archive: Path, dossier: Path) -> None:
        """Constructeur interne : utiliser ``Session.ouvrir``."""
        self.archive = Path(archive)
        self.dossier = Path(dossier)
        self.contenu = self.dossier / NOM_CONTENU
        self.document = self.contenu / NOM_DOCUMENT
        self.recuperable = False
        self.modifie_le: str | None = None
        self._verrou = _Verrou(self.dossier / NOM_VERROU)

    @classmethod
    def ouvrir(cls, archive: Path, racine: Path) -> "Session":
        """Réserve le dossier de travail d'une archive.

        Le verrou est pris ; si un dossier de travail existait déjà (MOGen
        arrêté sans fermer ce document), ``recuperable`` indique s'il
        contient un travail modifié. Rien n'est extrait avant ``preparer``.

        Paramètres :
            archive : fichier ``.mogen``.
            racine  : dossier des dossiers de travail (``MOGen/travail``).

        Exceptions :
            ErreurSaisie : document déjà ouvert dans une autre fenêtre de
            MOGen (verrou tenu), ou archive introuvable sans travail à
            récupérer.
            OSError      : dossier de travail impossible à créer.
        """
        archive = Path(archive).absolute()
        session = cls(archive, Path(racine) / cle_dossier(archive))
        session.dossier.mkdir(parents=True, exist_ok=True)
        if not session._verrou.prendre():
            raise ErreurSaisie(_("ce document est déjà ouvert dans une autre fenêtre de MOGen : "
                                 "fermez-le là-bas avant de l'ouvrir ici."),
                               Position(archive.name))
        donnees = _lire_session(session.dossier)
        meme_document = os.path.normcase(str(donnees.get("archive", ""))) == \
            os.path.normcase(str(archive))
        session.recuperable = bool(donnees.get("modifie") and meme_document
                                   and session.document.is_file())
        session.modifie_le = donnees.get("modifie_le") if session.recuperable else None
        if not session.recuperable and not archive.is_file():
            session._verrou.rendre()
            raise ErreurSaisie(_("fichier introuvable : {archive}").format(archive=archive), Position(archive.name))
        return session

    def preparer(self, recuperer: bool = False) -> None:
        """Prépare le dossier de travail.

        Paramètres :
            recuperer : vrai = garder le travail trouvé (``recuperable``) ;
                        faux = repartir de l'archive (le travail trouvé, s'il
                        y en a un, est abandonné).

        Exceptions :
            ErreurSaisie : archive illisible (voir ``extraire``).
            OSError      : écriture impossible.
        """
        if recuperer and self.recuperable:
            return
        self.recharger()

    def recharger(self) -> None:
        """Remplace le contenu de travail par celui de l'archive.

        Utilisé à l'ouverture et quand l'archive a été modifiée par un autre
        programme. La session redevient « non modifiée ».

        Exceptions :
            ErreurSaisie, OSError : voir ``extraire``.
        """
        _supprimer_dossier(self.contenu)
        extraire(self.archive, self.contenu)
        self.recuperable = False
        self.modifie_le = None
        self.marquer(False)

    def marquer(self, modifie: bool) -> None:
        """Enregistre dans ``session.json`` si le travail diffère de l'archive.

        Appelé par l'éditeur après avoir réécrit ``document.yaml`` dans le
        dossier de travail : « modifié » rend le travail récupérable après un
        plantage. Une écriture impossible est ignorée (la récupération est
        une sécurité, pas une condition pour travailler).
        """
        donnees = {
            "version": 1,
            "archive": str(self.archive),
            "modifie": bool(modifie),
            "modifie_le": _maintenant() if modifie else None,
        }
        chemin = self.dossier / NOM_SESSION
        temporaire = chemin.with_name(NOM_SESSION + ".tmp")
        try:
            temporaire.write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")
            os.replace(temporaire, chemin)
        except OSError:
            temporaire.unlink(missing_ok=True)

    def document_archive(self) -> bytes | None:
        """``document.yaml`` de l'archive (version enregistrée), ou ``None``.

        ``None`` si l'archive a disparu ou est illisible : pour un travail
        récupéré, tout le document est alors « non enregistré ».
        """
        try:
            return lire_document_archive(self.archive)
        except ErreurSaisie:
            return None

    def enregistrer(self, chemins_figures: Iterable[str]) -> str:
        """Reconstruit l'archive depuis le dossier de travail (atomique).

        ``document.yaml`` doit déjà avoir été écrit par l'écrivain. La
        session redevient « non modifiée ».

        Paramètres :
            chemins_figures : chemins des figures du document (D43).

        Retour :
            Empreinte de l'archive écrite.

        Exceptions :
            OSError : écriture impossible (l'archive précédente est intacte).
        """
        resultat = ecrire_archive(self.contenu, self.archive, chemins_figures)
        self.marquer(False)
        return resultat

    def fermer(self) -> None:
        """Fermeture normale : verrou rendu, dossier de travail supprimé.

        Une suppression impossible est ignorée : le dossier, non marqué
        « modifié », sera retiré par ``nettoyer`` au prochain démarrage.
        """
        self._verrou.rendre()
        try:
            _supprimer_dossier(self.dossier)
        except OSError:
            pass

    def liberer(self) -> None:
        """Rend le verrou **sans** supprimer le dossier de travail.

        Équivaut, pour la récupération, à un arrêt brutal de MOGen. Sert
        aux tests ; l'éditeur utilise ``fermer``.
        """
        self._verrou.rendre()
