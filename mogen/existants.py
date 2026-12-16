"""
existants.py — Documents existants hors MOGen (Word, PDF) et leurs fiches « épouvantails ».

Rôle du module
--------------
Une entreprise a souvent déjà beaucoup de modes opératoires en Word ou en
PDF. Sans les refaire, MOGen doit pouvoir **les citer** (``[[doc:PRO12]]``),
**éviter les doublons** de référence et **les ouvrir** depuis le catalogue
(D65, choix de l'auteur). Pour cela, ce module :

1. **palpe** un ou plusieurs dossiers (sur le poste ou sur un serveur,
   réglés dans ``mogen.toml`` : ``[bibliotheque] dossiers_existants``) ;
2. lit la **référence et le titre dans le nom de chaque fichier** :
   ``Titre - REF.pdf`` ou ``Titre -REF.docx`` (règle de nommage retenue,
   ``analyser_nom``) ;
3. écrit pour chaque référence un **fichier épouvantail** (``.mogenref``)
   dans la bibliothèque, sous-dossier ``Documents existants`` :

       D:\\ModesOperatoires\\
       ├── bibliotheque_mogen.json
       ├── Presses\\PRO012_carter.mogen               ← document MOGen
       └── Documents existants\\
           └── PRO020.mogenref                        ← épouvantail
                 reference: PRO20
                 titre: Réglage de la broche
                 indice: ''          (à renseigner à la main, facultatif)
                 fichiers:
                 - '\\\\serveur\\MO\\Réglage de la broche - PRO20.pdf'

L'épouvantail est indexé comme un document (``Fiche.nature`` =
``"existant"``) : il compte pour l'unicité des références, la numérotation
automatique, les références entre documents et la recherche. Le **fichier
d'origine n'est jamais modifié** ; MOGen l'ouvre seulement dans son
application (Word, lecteur PDF).

Place dans l'architecture
-------------------------
Partie du cœur, **sans Qt**. Dépend de ``bibliotheque`` (fiches, index,
format des références) et de ``ruamel.yaml`` (lecture et écriture des
épouvantails en gardant les commentaires ajoutés à la main). Utilisé par
``bibliotheque.lire_fiche`` (fiche d'un ``.mogenref``), la ligne de commande
(``mogen bibliotheque importer``) et l'éditeur (volet Bibliothèque :
« Importer les documents existants », « Modifier la fiche… »).

Règles de l'import (validées par l'auteur)
---------------------------------------
- Une **seule fiche par référence** : le Word et le PDF d'un même document
  (ou « PRO12 » et « PRO012 », qui sont le même document, D64) vont dans le
  même épouvantail, qui liste tous leurs fichiers.
- Référence **déjà portée par un document MOGen** : aucun épouvantail n'est
  créé (le bilan l'indique). Sans cette règle, le vieux Word resté sur le
  serveur referait apparaître, à chaque import, l'épouvantail d'un document
  déjà repris dans MOGen.
- Un nouvel import **ne perd pas la saisie** : le titre et les fichiers
  sont relus, mais l'**indice** et un **titre corrigé à la main** sont
  gardés. Le titre lu dans le nom est noté à part (``titre_lu``) : tant que
  ``titre`` lui est égal, il suit le nom du fichier ; dès qu'il en diffère,
  c'est une correction, conservée.
- Fichier d'origine **disparu** : l'épouvantail n'est pas supprimé ; sa
  fiche porte l'avertissement « fichier d'origine introuvable ».
- **Dossier inaccessible** (serveur éteint, lecteur réseau absent) : signalé
  dans le bilan ; les épouvantails de ce dossier ne sont pas touchés.
- Fichier dont le nom ne suit pas la règle : listé dans le bilan, sans
  épouvantail.

Conventions
-----------
- Fichiers d'origine reconnus : ``.pdf``, ``.docx``, ``.doc``. Ignorés : les
  fichiers temporaires de Word (``~$…``) et les fichiers cachés (nom
  commençant par un point).
- Chemin d'un fichier d'origine dans l'épouvantail : **relatif au dossier de
  la bibliothèque** s'il s'y trouve (D16) ; sinon **absolu** (un serveur
  ``\\\\serveur\\…`` ou un autre lecteur ne peut pas s'écrire autrement).
  Chaque import réécrit ces chemins : un dossier déplacé est réparé par
  l'import suivant.
- Nom de l'épouvantail : la référence sur 3 chiffres (« PRO012.mogenref »,
  même si le nom du fichier d'origine dit « PRO12 ») : un seul fichier par
  document. La référence **telle qu'écrite** dans le nom d'origine est
  gardée dans le champ ``reference`` (c'est elle que le catalogue affiche).
- Écriture **atomique** (fichier temporaire puis remplacement), comme
  l'index.
"""

from __future__ import annotations

import io
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .bibliotheque import (
    EXTENSION_EXISTANT,
    Fiche,
    analyser_reference,
    cle_reference,
    formater_reference,
)
from .erreurs import ErreurConfiguration, ErreurSaisie, Position
from .traduction import N_, _, ngettext

# EXTENSION_EXISTANT (« .mogenref ») : extension des fichiers épouvantails,
# définie dans ``bibliotheque`` (qui doit reconnaître ces fichiers dans le
# dossier sans importer ce module).

#: Sous-dossier de la bibliothèque où l'import range les épouvantails.
#: (L'utilisateur peut les déplacer ailleurs dans la bibliothèque : ils
#: restent reconnus, l'import retrouve chaque épouvantail par sa référence.)
SOUS_DOSSIER_EXISTANTS = "Documents existants"

#: Valeur de ``Fiche.nature`` pour un épouvantail ("" = document MOGen).
NATURE_EXISTANT = "existant"

#: Extensions des documents d'origine reconnus par l'import, en minuscules.
EXTENSIONS_ORIGINE = (".pdf", ".docx", ".doc")

#: Extensions ouvertes de préférence (double-clic) : le Word avant le PDF.
EXTENSIONS_WORD = (".docx", ".doc")

#: Version du format des épouvantails (même règle que ``FORMAT_INDEX``).
FORMAT_EXISTANT = 1

#: Avertissement d'une fiche dont aucun fichier d'origine n'existe plus.
#: Marqué ``N_`` (texte source français) et traduit là où il est affiché ou
#: rangé dans la fiche : ``_(AVERTISSEMENT_ORIGINE_ABSENTE)`` (D72).
AVERTISSEMENT_ORIGINE_ABSENTE = N_("fichier d'origine introuvable")

#: En-tête écrit dans chaque nouvel épouvantail (commentaires YAML).
ENTETE_EXISTANT = """\
# Document existant hors MOGen (fiche « épouvantail »).
# Créée par MOGen (Bibliothèque > Importer les documents existants). Elle
# tient la place du document dans la bibliothèque : référence (doublons,
# numérotation, citations [[doc:...]]) et ouverture du fichier d'origine.
# Le fichier d'origine n'est jamais modifié par MOGen.
# - indice : à renseigner à la main (facultatif) ;
# - titre  : peut être corrigé ; la correction est gardée aux imports suivants
#   (titre_lu = titre lu dans le nom du fichier, tenu par MOGen).
"""


# ---------------------------------------------------------------------------
# Nom des fichiers d'origine
# ---------------------------------------------------------------------------

def analyser_nom(nom_fichier: str) -> tuple[str, str] | None:
    """Titre et référence lus dans le nom d'un fichier d'origine, sinon ``None``.

    Règle de nommage retenue : ``Titre - REF.ext`` ou ``Titre -REF.ext``.
    Le nom (sans extension) est coupé au **dernier** « - » : un titre peut
    lui-même contenir des tirets (« Montage - réglage du frein - PRO12.pdf »
    → titre « Montage - réglage du frein »). La partie droite, sans espaces
    autour, doit être une référence au format (D64) ; la partie gauche, non
    vide, donne le titre.

    Paramètres :
        nom_fichier : nom du fichier, avec ou sans extension.

    Retour :
        (titre, référence telle qu'écrite), ou ``None`` si le nom ne suit pas
        la règle.
    """
    base = Path(nom_fichier).stem if Path(nom_fichier).suffix.lower() in EXTENSIONS_ORIGINE \
        else nom_fichier
    gauche, separateur, droite = base.rpartition("-")
    if not separateur:
        return None
    titre, reference = gauche.strip(), droite.strip()
    if not titre or analyser_reference(reference) is None:
        return None
    return titre, reference


def est_fichier_origine(chemin: Path) -> bool:
    """Vrai pour un fichier que l'import doit examiner (PDF, Word ; pas les
    fichiers temporaires « ~$… » de Word ni les fichiers cachés)."""
    nom = chemin.name
    return (chemin.suffix.lower() in EXTENSIONS_ORIGINE
            and not nom.startswith("~$") and not nom.startswith("."))


# ---------------------------------------------------------------------------
# Chemins des fichiers d'origine
# ---------------------------------------------------------------------------

def texte_origine(dossier_bibliotheque: Path, chemin: Path) -> str:
    """Chemin d'un fichier d'origine tel qu'écrit dans l'épouvantail.

    Relatif au dossier de la bibliothèque (séparateur « / ») s'il s'y trouve
    (D16), sinon absolu (serveur, autre lecteur).
    """
    absolu = os.path.abspath(chemin)
    base = os.path.abspath(dossier_bibliotheque)
    try:
        commun = os.path.commonpath([os.path.normcase(absolu), os.path.normcase(base)])
    except ValueError:  # Windows : lecteurs différents
        commun = ""
    if commun == os.path.normcase(base):
        return Path(os.path.relpath(absolu, base)).as_posix()
    return absolu


def chemin_origine(dossier_bibliotheque: Path, texte: str) -> Path:
    """Fichier d'origine désigné par un chemin de l'épouvantail (inverse de
    ``texte_origine``)."""
    chemin = Path(texte)
    if chemin.is_absolute() or texte.startswith(("\\\\", "//")):
        return chemin
    return Path(dossier_bibliotheque).joinpath(*texte.split("/"))


def _cle_chemin(chemin: Path | str) -> str:
    """Forme de comparaison de deux chemins (casse ignorée sous Windows)."""
    return os.path.normcase(os.path.abspath(chemin))


def _est_dans(chemin: Path, dossier: Path) -> bool:
    """Vrai si ``chemin`` est dans ``dossier`` (ou l'un de ses sous-dossiers)."""
    try:
        return os.path.commonpath([_cle_chemin(chemin), _cle_chemin(dossier)]) \
            == _cle_chemin(dossier)
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Épouvantail : contenu, lecture, écriture
# ---------------------------------------------------------------------------

@dataclass
class DocumentExistant:
    """Contenu d'un fichier épouvantail.

    Attributs :
        reference : référence telle qu'écrite dans le nom d'origine (« PRO12 »).
        titre     : titre affiché (lu dans le nom, ou corrigé à la main).
        titre_lu  : titre lu dans le nom du fichier au dernier import ; sert
                    à reconnaître une correction manuelle de ``titre``.
        indice    : indice de révision, saisi à la main ("" = inconnu).
        fichiers  : chemins des fichiers d'origine, tels qu'écrits (voir
                    ``texte_origine``).
    """

    reference: str
    titre: str = ""
    titre_lu: str = ""
    indice: str = ""
    fichiers: list[str] = field(default_factory=list)

    @property
    def titre_corrige(self) -> bool:
        """Vrai si le titre a été corrigé à la main (différent du titre lu)."""
        return self.titre != self.titre_lu


def _yaml():
    """Lecteur-écrivain YAML « aller-retour » (commentaires conservés).

    Import local : ``ruamel.yaml`` n'est nécessaire que si des épouvantails
    sont lus ou écrits.

    Exceptions :
        ErreurConfiguration : ruamel.yaml absent (problème d'installation).
    """
    try:
        from ruamel.yaml import YAML
    except ImportError as erreur:  # pragma: no cover - dépendance installée
        raise ErreurConfiguration(_("bibliothèque ruamel.yaml absente : lancez "
                                    "installer_dependances.bat.")) from erreur
    yaml = YAML(typ="rt")
    yaml.width = 4096  # pas de coupure des longs chemins
    yaml.indent(mapping=2, sequence=2, offset=0)
    return yaml


def _texte_champ(donnees, cle: str) -> str:
    """Valeur texte d'un champ de l'épouvantail ("" si absent ou vide)."""
    valeur = donnees.get(cle)
    return "" if valeur is None else str(valeur).strip()


def lire_existant(chemin: Path) -> DocumentExistant:
    """Lit un fichier épouvantail.

    Exceptions :
        ErreurSaisie : fichier illisible, YAML invalide, format inconnu ou
            référence absente (message pour l'utilisateur, avec le fichier).
        OSError      : fichier absent ou illisible sur le disque.
    """
    chemin = Path(chemin)
    position = Position(chemin.name)
    try:
        texte = chemin.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as erreur:
        raise ErreurSaisie(_("le fichier n'est pas encodé en UTF-8."), position) from erreur
    try:
        donnees = _yaml().load(texte)
    except Exception as erreur:  # ruamel lève plusieurs types d'erreurs de syntaxe
        raise ErreurSaisie(_("YAML invalide : {erreur}").format(erreur=erreur), position) from erreur
    if not isinstance(donnees, dict):
        raise ErreurSaisie(_("fiche de document existant vide ou mal formée."), position)
    version = donnees.get("format", FORMAT_EXISTANT)
    if not isinstance(version, int) or isinstance(version, bool) or version > FORMAT_EXISTANT:
        raise ErreurSaisie(_("fiche d'un format inconnu (format {version}) : écrite par un MOGen "
                             "plus récent ?").format(version=version), position)
    reference = _texte_champ(donnees, "reference")
    if not reference:
        raise ErreurSaisie(_("référence absente (champ « reference »)."), position)
    fichiers = donnees.get("fichiers") or []
    if isinstance(fichiers, str):
        fichiers = [fichiers]
    if not isinstance(fichiers, list):
        raise ErreurSaisie(_("« fichiers » doit être une liste de chemins."), position)
    titre = _texte_champ(donnees, "titre")
    return DocumentExistant(
        reference=reference, titre=titre,
        # Fiche écrite à la main sans titre_lu : son titre est pris pour le
        # titre lu (il suivra donc le nom du fichier au prochain import).
        titre_lu=_texte_champ(donnees, "titre_lu") if "titre_lu" in donnees else titre,
        indice=_texte_champ(donnees, "indice"),
        fichiers=[str(f).strip() for f in fichiers if str(f or "").strip()])


def ecrire_existant(chemin: Path, existant: DocumentExistant) -> None:
    """Écrit un fichier épouvantail (création, ou mise à jour qui garde les
    commentaires et l'ordre du fichier existant).

    Exceptions :
        OSError : écriture impossible (droits, disque plein…).
        ErreurConfiguration : ruamel.yaml absent.
    """
    chemin = Path(chemin)
    yaml = _yaml()
    donnees = None
    if chemin.is_file():
        try:
            donnees = yaml.load(chemin.read_bytes().decode("utf-8-sig"))
        except Exception:
            donnees = None  # fichier abîmé : réécrit entièrement
    if not isinstance(donnees, dict):
        donnees = yaml.load(ENTETE_EXISTANT + f"format: {FORMAT_EXISTANT}\n")
    donnees["format"] = FORMAT_EXISTANT
    donnees["reference"] = existant.reference
    donnees["titre"] = existant.titre
    donnees["titre_lu"] = existant.titre_lu
    donnees["indice"] = existant.indice
    donnees["fichiers"] = _liste_qui_garde_la_fin(donnees.get("fichiers"), existant.fichiers)
    sortie = io.StringIO()
    yaml.dump(donnees, sortie)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    descripteur, temporaire = tempfile.mkstemp(prefix=f".{chemin.name}.", suffix=".tmp",
                                               dir=chemin.parent)
    try:
        with os.fdopen(descripteur, "w", encoding="utf-8", newline="\n") as fichier:
            fichier.write(sortie.getvalue())
        os.replace(temporaire, chemin)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise


def _liste_qui_garde_la_fin(ancienne, elements: list[str]):
    """Nouvelle liste YAML des fichiers, qui reprend les commentaires de fin de l'ancienne.

    ``ruamel.yaml`` rattache les commentaires écrits **après** le dernier
    élément d'une liste (souvent la fin du fichier, où l'utilisateur ajoute
    une remarque) à ce dernier élément : remplacer la liste les perdrait.
    """
    from ruamel.yaml.comments import CommentedSeq

    nouvelle = CommentedSeq(elements)
    if isinstance(ancienne, CommentedSeq) and len(ancienne) and nouvelle:
        fin = ancienne.ca.items.get(len(ancienne) - 1)
        if fin is not None:
            nouvelle.ca.items[len(nouvelle) - 1] = fin
    return nouvelle


def fichiers_presents(dossier_bibliotheque: Path, existant: DocumentExistant) -> list[Path]:
    """Fichiers d'origine d'un épouvantail qui existent encore, le Word d'abord.

    Ordre : Word (``.docx``, ``.doc``), puis PDF, puis le reste ; ordre de la
    fiche à l'intérieur de chaque groupe. Sert à l'ouverture (double-clic :
    le premier) et au menu « Ouvrir le PDF ».
    """
    presents = []
    for texte in existant.fichiers:
        chemin = chemin_origine(dossier_bibliotheque, texte)
        try:
            if chemin.is_file():
                presents.append(chemin)
        except OSError:
            continue  # serveur injoignable : fichier compté comme absent

    def rang(chemin: Path) -> int:
        extension = chemin.suffix.lower()
        return 0 if extension in EXTENSIONS_WORD else 1 if extension == ".pdf" else 2

    return sorted(presents, key=rang)


def fiche_existant(fichier: Path, chemin_relatif: str, dossier_bibliotheque: Path) -> Fiche:
    """Fiche d'index d'un épouvantail (appelée par ``bibliotheque.lire_fiche``).

    Un épouvantail illisible donne une fiche avec ``probleme`` renseigné,
    jamais d'exception (comme un ``.mogen`` abîmé). Si aucun de ses fichiers
    d'origine n'existe, la fiche porte ``AVERTISSEMENT_ORIGINE_ABSENTE``.

    Exceptions :
        OSError : fichier disparu entre le parcours et la lecture.
    """
    fichier = Path(fichier)
    etat = fichier.stat()
    base = dict(chemin=chemin_relatif, nature=NATURE_EXISTANT, taille=etat.st_size,
                modifie_ns=etat.st_mtime_ns)
    try:
        existant = lire_existant(fichier)
    except ErreurSaisie as erreur:
        return Fiche(**base, probleme=str(erreur.diagnostics))
    avertissement = ("" if fichiers_presents(dossier_bibliotheque, existant)
                     else _(AVERTISSEMENT_ORIGINE_ABSENTE))
    return Fiche(**base, reference=existant.reference, titre=existant.titre,
                 revision=existant.indice, avertissement=avertissement)


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------

@dataclass
class RapportImport:
    """Bilan de ``importer`` (références telles qu'affichées, chemins en texte).

    Attributs :
        fichiers_lus     : nombre de fichiers PDF / Word examinés.
        crees            : références des épouvantails créés.
        mis_a_jour       : références des épouvantails modifiés (titre, fichiers).
        inchanges        : nombre d'épouvantails déjà à jour.
        deja_repris      : références déjà portées par un document MOGen
                           (aucun épouvantail créé).
        doublons_mogen   : références portées à la fois par un document MOGen
                           et par un épouvantail (épouvantail à retirer).
        hors_regle       : fichiers dont le nom ne suit pas « Titre - REF ».
        titres_differents: références dont les fichiers ont des titres
                           différents (titre du fichier le plus récent retenu).
        origines_absentes: références dont plus aucun fichier d'origine
                           n'existe (épouvantail gardé).
        inaccessibles    : dossiers introuvables ou illisibles (rien n'a été
                           touché pour eux).
    """

    fichiers_lus: int = 0
    crees: list[str] = field(default_factory=list)
    mis_a_jour: list[str] = field(default_factory=list)
    inchanges: int = 0
    deja_repris: list[str] = field(default_factory=list)
    doublons_mogen: list[str] = field(default_factory=list)
    hors_regle: list[str] = field(default_factory=list)
    titres_differents: list[str] = field(default_factory=list)
    origines_absentes: list[str] = field(default_factory=list)
    inaccessibles: list[str] = field(default_factory=list)

    def resume(self) -> str:
        """Phrase de bilan : « 25 fichiers lus : 12 fiches créées, 1 mise à jour… »."""
        # Chaque compte est un texte entier au pluriel géré par ngettext (D72) :
        # la règle du pluriel dépend de la langue (en français, 0 et 1 au
        # singulier). Le nombre est un paramètre nommé {n}.
        comptes = (
            (len(self.crees), ngettext("{n} fiche créée", "{n} fiches créées", len(self.crees))),
            (len(self.mis_a_jour), ngettext("{n} mise à jour", "{n} mises à jour",
                                            len(self.mis_a_jour))),
            (self.inchanges, ngettext("{n} déjà à jour", "{n} déjà à jour", self.inchanges)),
            (len(self.deja_repris), ngettext("{n} déjà dans MOGen", "{n} déjà dans MOGen",
                                             len(self.deja_repris))),
            (len(self.hors_regle), ngettext("{n} nom non reconnu", "{n} noms non reconnus",
                                            len(self.hors_regle))),
            (len(self.inaccessibles), ngettext("{n} dossier inaccessible",
                                               "{n} dossiers inaccessibles",
                                               len(self.inaccessibles))),
        )
        details = [texte.format(n=n) for n, texte in comptes if n]
        debut = ngettext("{n} fichier lu", "{n} fichiers lus",
                         self.fichiers_lus).format(n=self.fichiers_lus)
        if not details:
            return f"{debut}."
        # Traducteurs : bilan d'import ; {debut} = « 25 fichiers lus »,
        # {details} = comptes séparés par des virgules.
        return _("{debut} : {details}.").format(debut=debut, details=_(", ").join(details))

    def details(self) -> list[str]:
        """Lignes du détail du bilan (une par point à vérifier), pour l'utilisateur."""
        lignes = []
        for dossier in self.inaccessibles:
            lignes.append(_("Dossier inaccessible (rien n'a été modifié pour lui) : {dossier}").format(
                              dossier=dossier))
        for reference in self.doublons_mogen:
            lignes.append(_("{reference} : déjà dans MOGen ET fiche de document existant ; "
                            "supprimez la fiche du document existant (doublon de référence).").format(
                              reference=reference))
        for reference in self.origines_absentes:
            lignes.append(_("{reference} : {avertissement} (fiche gardée).").format(
                              reference=reference, avertissement=_(AVERTISSEMENT_ORIGINE_ABSENTE)))
        for reference in self.titres_differents:
            lignes.append(_("{reference} : fichiers aux titres différents ; titre du fichier le "
                            "plus récent retenu (à vérifier).").format(reference=reference))
        for chemin in self.hors_regle:
            lignes.append(_("Nom non reconnu (attendu « Titre - REF.pdf ») : {chemin}").format(
                              chemin=chemin))
        return lignes


@dataclass
class _Trouve:
    """Un fichier d'origine reconnu pendant le parcours."""

    chemin: Path
    titre: str
    reference: str
    modifie_ns: int


def _parcourir(dossiers: list[Path], rapport: RapportImport) -> tuple[dict[str, list[_Trouve]],
                                                                      list[Path]]:
    """Parcourt les dossiers ; fichiers reconnus groupés par clé de référence.

    Retour :
        (groupes {clé de référence : fichiers}, dossiers effectivement lus).
        Les dossiers introuvables ou illisibles vont dans
        ``rapport.inaccessibles`` ; un sous-dossier illisible aussi (son
        contenu est alors traité comme inaccessible).
    """
    groupes: dict[str, list[_Trouve]] = {}
    lus: list[Path] = []
    for dossier in dossiers:
        dossier = Path(dossier)
        try:
            accessible = dossier.is_dir()
        except OSError:
            accessible = False
        if not accessible:
            rapport.inaccessibles.append(str(dossier))
            continue
        erreurs: list[OSError] = []
        for racine, sous_dossiers, fichiers in os.walk(dossier, onerror=erreurs.append):
            # Dossiers cachés ignorés (ex. « .git ») ; ordre stable du parcours.
            sous_dossiers[:] = sorted(d for d in sous_dossiers if not d.startswith("."))
            for nom in sorted(fichiers):
                chemin = Path(racine) / nom
                if not est_fichier_origine(chemin):
                    continue
                rapport.fichiers_lus += 1
                analyse = analyser_nom(nom)
                if analyse is None:
                    rapport.hors_regle.append(str(chemin))
                    continue
                try:
                    modifie = chemin.stat().st_mtime_ns
                except OSError:
                    continue  # disparu pendant le parcours
                titre, reference = analyse
                groupes.setdefault(cle_reference(reference), []).append(
                    _Trouve(chemin, titre, reference, modifie))
        if erreurs:
            # Sous-dossier sans droit de lecture : signalé, et le dossier n'est
            # pas compté comme « lu » (ses épouvantails ne sont pas déclarés
            # introuvables à tort).
            rapport.inaccessibles.extend(str(getattr(e, "filename", "") or dossier)
                                         for e in erreurs)
        else:
            lus.append(dossier)
    return groupes, lus


def _nom_epouvantail(reference: str) -> str:
    """Nom du fichier épouvantail d'une référence : sur 3 chiffres (« PRO012.mogenref »)."""
    analyse = analyser_reference(reference)
    nom = formater_reference(*analyse) if analyse else reference
    return f"{nom}{EXTENSION_EXISTANT}"


def importer(bibliotheque, dossiers: list[Path]) -> RapportImport:
    """Palpe les dossiers et crée ou met à jour les épouvantails de la bibliothèque.

    Déroulement : la bibliothèque est d'abord **actualisée** (index à jour,
    épouvantails déplacés retrouvés) ; les dossiers sont parcourus ; chaque
    référence reconnue donne un épouvantail (créé ou mis à jour, voir les
    règles en tête du module) ; l'index est enfin mis à jour.

    Paramètres :
        bibliotheque : ``bibliotheque.Bibliotheque`` où ranger les épouvantails.
        dossiers     : dossiers à palper (``Configuration.dossiers_existants``).

    Retour :
        ``RapportImport``.

    Exceptions :
        ErreurConfiguration : aucun dossier à palper, ou dossier de la
            bibliothèque introuvable.
        OSError : index ou épouvantail impossible à écrire.
    """
    if not dossiers:
        raise ErreurConfiguration(
            _("aucun dossier de documents existants n'est réglé : indiquez-les dans Fichier > "
              "Préférences > Documents, ou dans mogen.toml, section [bibliotheque] (ex. "
              "dossiers_existants = ['\\\\serveur\\ModesOperatoires'])."))
    bibliotheque.actualiser()  # lève ErreurConfiguration si la bibliothèque est introuvable
    rapport = RapportImport()
    groupes, dossiers_lus = _parcourir(list(dossiers), rapport)

    # Fiches actuelles, par clé de référence : documents MOGen et épouvantails.
    mogen: dict[str, Fiche] = {}
    epouvantails: dict[str, Fiche] = {}
    for fiche in bibliotheque.fiches():
        cle = cle_reference(fiche.reference)
        if not cle or fiche.probleme:
            continue
        cible = epouvantails if fiche.nature == NATURE_EXISTANT else mogen
        cible.setdefault(cle, fiche)
    rapport.doublons_mogen = sorted(epouvantails[c].reference for c in epouvantails if c in mogen)

    dossier_bib = bibliotheque.dossier
    a_relire: list[Path] = []
    for cle in sorted(groupes):
        trouves = sorted(groupes[cle], key=lambda t: t.modifie_ns, reverse=True)
        plus_recent = trouves[0]
        if cle in mogen:
            rapport.deja_repris.append(mogen[cle].reference or plus_recent.reference)
            continue
        if len({t.titre for t in trouves}) > 1:
            rapport.titres_differents.append(plus_recent.reference)
        textes_trouves = [texte_origine(dossier_bib, t.chemin)
                          for t in sorted(trouves, key=lambda t: str(t.chemin).casefold())]
        fiche = epouvantails.get(cle)
        if fiche is None:
            existant = DocumentExistant(reference=plus_recent.reference,
                                        titre=plus_recent.titre, titre_lu=plus_recent.titre,
                                        fichiers=textes_trouves)
            chemin = dossier_bib / SOUS_DOSSIER_EXISTANTS / _nom_epouvantail(
                plus_recent.reference)
            if chemin.exists():
                # Fichier du même nom non indexé (illisible ?) : nom libre à côté.
                numero = 2
                while chemin.with_name(f"{chemin.stem} ({numero}){EXTENSION_EXISTANT}").exists():
                    numero += 1
                chemin = chemin.with_name(f"{chemin.stem} ({numero}){EXTENSION_EXISTANT}")
            ecrire_existant(chemin, existant)
            rapport.crees.append(existant.reference)
            a_relire.append(chemin)
            continue
        chemin = bibliotheque.chemin_absolu(fiche)
        try:
            ancien = lire_existant(chemin)
        except ErreurSaisie:
            continue  # fiche abîmée : laissée telle quelle (signalée dans le catalogue)
        nouveau = DocumentExistant(
            reference=ancien.reference, indice=ancien.indice,
            titre=ancien.titre if ancien.titre_corrige else plus_recent.titre,
            titre_lu=plus_recent.titre,
            fichiers=_fusionner_fichiers(dossier_bib, ancien.fichiers, textes_trouves,
                                         dossiers_lus))
        if nouveau != ancien:
            ecrire_existant(chemin, nouveau)
            rapport.mis_a_jour.append(nouveau.reference)
            a_relire.append(chemin)
        else:
            rapport.inchanges += 1

    # Épouvantails dont aucun fichier n'a été retrouvé : origine disparue
    # (fiche gardée, D65). Pas signalé si ses fichiers sont dans un dossier
    # inaccessible : le bilan en donne déjà la raison (serveur éteint…).
    inaccessibles = [Path(d) for d in rapport.inaccessibles]
    for cle, fiche in epouvantails.items():
        if cle in groupes:
            continue
        chemin = bibliotheque.chemin_absolu(fiche)
        try:
            existant = lire_existant(chemin)
        except (ErreurSaisie, OSError):
            continue
        if not fichiers_presents(dossier_bib, existant):
            dans_inaccessible = any(
                _est_dans(chemin_origine(dossier_bib, texte), dossier)
                for texte in existant.fichiers for dossier in inaccessibles)
            if not dans_inaccessible:
                rapport.origines_absentes.append(existant.reference)
        a_relire.append(chemin)  # avertissement de la fiche recalculé

    # Une seule écriture de l'index pour tous les épouvantails touchés.
    bibliotheque.relire(a_relire)
    return rapport


def _fusionner_fichiers(dossier_bib: Path, anciens: list[str], trouves: list[str],
                        dossiers_lus: list[Path]) -> list[str]:
    """Liste des fichiers d'origine après un import.

    Gardés : les fichiers trouvés, plus les anciens situés **hors** des
    dossiers lus cette fois (dossier inaccessible, ou retiré des réglages :
    on ne sait pas s'ils existent encore). Retirés : les anciens situés dans
    un dossier lu mais pas retrouvés (supprimés ou renommés).
    """
    deja = {_cle_chemin(chemin_origine(dossier_bib, t)) for t in trouves}
    resultat = list(trouves)
    for texte in anciens:
        chemin = chemin_origine(dossier_bib, texte)
        if _cle_chemin(chemin) in deja:
            continue
        if any(_est_dans(chemin, dossier) for dossier in dossiers_lus):
            continue  # dans un dossier lu, pas retrouvé : disparu
        resultat.append(texte)
        deja.add(_cle_chemin(chemin))
    return resultat


# ---------------------------------------------------------------------------
# Modification d'une fiche (éditeur : « Modifier la fiche… »)
# ---------------------------------------------------------------------------

def modifier_existant(chemin: Path, titre: str | None = None,
                      indice: str | None = None) -> DocumentExistant:
    """Change le titre et/ou l'indice d'un épouvantail (saisie de l'utilisateur).

    Un titre vide reprend le titre lu dans le nom du fichier (correction
    annulée). Les commentaires du fichier sont gardés.

    Paramètres :
        chemin : fichier épouvantail.
        titre  : nouveau titre, ou ``None`` (inchangé).
        indice : nouvel indice ("" = inconnu), ou ``None`` (inchangé).

    Retour :
        Le contenu enregistré.

    Exceptions :
        ErreurSaisie : épouvantail illisible.
        OSError      : écriture impossible.
    """
    existant = lire_existant(chemin)
    if titre is not None:
        existant.titre = titre.strip() or existant.titre_lu
    if indice is not None:
        existant.indice = indice.strip()
    ecrire_existant(chemin, existant)
    return existant
