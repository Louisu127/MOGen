"""
bibliotheque.py — Bibliothèque des documents et son index (gestion documentaire).

Rôle du module
--------------
Savoir quels documents existent, sans avoir à les ouvrir un par un. La
**bibliothèque** est un dossier, désigné dans ``mogen.toml``
(``[bibliotheque] dossier``), où l'utilisateur range ses fichiers ``.mogen``
dans les sous-dossiers de son choix. MOGen y tient un **index**
(``bibliotheque_mogen.json``, D47) : une fiche par document, avec ses
métadonnées principales (référence, titre, révision, date…).

    D:\\ModesOperatoires\\                 ← dossier de la bibliothèque
    ├── bibliotheque_mogen.json          ← index tenu par MOGen
    ├── Presses\\PRO-012_carter.mogen
    └── Tours\\PRO-020_broche.mogen

Les **documents existants hors MOGen** (Word, PDF déjà écrits) y sont
représentés par des fiches « épouvantails » ``.mogenref`` (D65, module
``existants``), indexées comme les ``.mogen`` (``Fiche.nature`` =
« existant ») : elles comptent pour les références et les doublons.

L'index sert au catalogue de l'éditeur (recherche, ouverture), au contrôle
des références de document (format, unicité, numérotation automatique, D48),
et servira aux étapes suivantes : références entre documents, révisions
diffusées.

Place dans l'architecture
-------------------------
Partie du cœur, **sans Qt** (testable seule). Dépend de ``archive`` (lecture
de ``document.yaml`` dans un ``.mogen``), ``lecteur`` (métadonnées) et
``erreurs``. Utilisé par l'éditeur (``gui.panneau_bibliotheque``,
``gui.fenetre_principale``) et la ligne de commande (``mogen bibliotheque``).

Tenue de l'index (choix A2 de l'auteur, D47)
-----------------------------------------
- L'index est **tenu à jour par MOGen** : à chaque ouverture, création,
  conversion ou enregistrement d'un document **rangé dans la bibliothèque**,
  sa fiche est écrite (``Bibliotheque.enregistrer``). Le dossier n'est pas
  parcouru à chaque affichage : la liste s'affiche immédiatement, même avec
  beaucoup de documents.
- Contrepartie : un fichier déplacé, copié ou supprimé **dans l'Explorateur**
  n'est pas vu tout de suite. L'éditeur montre une fiche dont le fichier a
  disparu comme « introuvable » ; ``Bibliotheque.actualiser`` (bouton
  « Actualiser », ou ``mogen.bat bibliotheque actualiser``) reparcourt le
  dossier et remet l'index en accord avec lui.
- Un document rangé **hors** de la bibliothèque n'est pas indexé (il reste
  utilisable normalement).

Conventions
-----------
- Chemins de l'index **relatifs** au dossier de la bibliothèque, séparateur
  « / » (D16) : le dossier de la bibliothèque peut être déplacé ou renommé
  sans casser l'index.
- Écriture **atomique** (fichier temporaire puis remplacement), et index
  **relu juste avant chaque écriture** : deux fenêtres de MOGen ouvertes en
  même temps ne s'effacent pas leurs fiches. (Pas de partage réseau prévu :
  cette précaution suffit pour un seul poste.)
- Une fiche est reprise sans relire le ``.mogen`` si la taille et la date de
  modification du fichier n'ont pas changé : ``actualiser`` reste rapide.
- Un ``.mogen`` illisible (archive abîmée, YAML invalide) reçoit quand même
  une fiche, avec son problème (``Fiche.probleme``) : il apparaît dans le
  catalogue au lieu de disparaître sans explication.
- Un index illisible (fichier abîmé, version plus récente) n'empêche pas de
  travailler : la bibliothèque paraît vide, ``probleme`` l'explique, et
  « Actualiser » le reconstruit.

Références de document (D48, étape 15)
--------------------------------------
Règles choisies par l'auteur, appliquées aux documents **rangés dans la
bibliothèque** (un document rangé ailleurs n'est pas contrôlé) :

- **Format** (D64, révisé à l'étape 21 pour suivre les références de
  l'entreprise de l'auteur) : préfixe de **2 à 4 lettres majuscules**, puis le
  numéro, **sans séparateur**, sur **2 ou 3 chiffres** (« PRO12 », « PRO012 »).
  Une référence hors format donne un simple **avertissement**
  (``controler_reference``), avec une proposition quand elle est évidente
  (« PRO-012 » → « PRO012 »).
- **PRO12 et PRO012 désignent le même document** (choix de l'auteur) : deux
  références sont comparées sur leur préfixe et la **valeur** de leur numéro
  (``cle_reference``), majuscules ignorées. Une simple différence de zéro
  devant ne peut donc pas créer deux fiches pour un même document.
- **Unicité** dans la bibliothèque : une référence déjà portée par un autre
  document est une **erreur** des diagnostics, et l'éditeur **refuse
  l'enregistrement** en nommant ce document (``reference_en_double``).
  Comparaison sans tenir compte des majuscules. Seules comptent les fiches
  dont le fichier existe encore.
- **Numérotation automatique**, désactivée par défaut, réglée dans les
  **options de la bibliothèque** (``OptionsBibliotheque``, fichier
  ``bibliotheque_mogen_options.json`` à côté de l'index). **Un compteur par
  préfixe.** À l'activation, le dossier est actualisé et chaque compteur part
  du **plus haut numéro enregistré** pour son préfixe
  (``activer_numerotation``). Numéro attribué = 1 + le plus grand du
  compteur et des numéros présents dans l'index : un numéro n'est jamais
  réutilisé, même si le document qui le portait a été supprimé depuis
  l'activation. Le numéro attribué est **toujours écrit sur 3 chiffres**
  (« PRO013 », même après « PRO12 », choix de l'auteur) ; au-delà de 999, plus
  aucun numéro n'est attribué pour ce préfixe (``prochaine_reference`` rend
  ``None`` et l'éditeur l'explique).
- Les options sont dans un **fichier à part** de l'index : l'index est une
  donnée recalculable (« Actualiser » le reconstruit), les options sont des
  réglages de l'utilisateur et ne doivent pas être perdus avec lui.

Références entre documents (D50, étape 17)
------------------------------------------
Un texte de bloc peut citer un autre document : ``[[doc:DOC012]]`` (le
document entier, sans étape ni révision). ``controler_references_documents``
signale par un **avertissement** chaque document cité qu'aucune fiche de
l'index ne porte (choix de l'auteur : la génération n'est pas bloquée). La
recherche d'un document par son titre, dans l'éditeur, passe par
``rechercher``.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import archive
from .erreurs import Cible, Diagnostics, ErreurConfiguration, ErreurSaisie, Position
from .traduction import N_, _, ngettext

#: Nom du fichier d'index, à la racine du dossier de la bibliothèque.
NOM_INDEX = "bibliotheque_mogen.json"

#: Extension des fichiers épouvantails des documents existants hors MOGen
#: (D65 ; la même constante est dans ``existants``, qui dépend de ce module).
EXTENSION_EXISTANT = ".mogenref"

#: Version du format de l'index écrite par ce module. Un index d'une version
#: plus récente n'est ni lu ni réécrit (un MOGen plus ancien perdrait ce
#: qu'il ne connaît pas) : « Actualiser » le reconstruit alors entièrement.
FORMAT_INDEX = 1

#: Fichier des options de la bibliothèque (D48), à côté de l'index.
NOM_OPTIONS = "bibliotheque_mogen_options.json"

#: Version du format du fichier d'options (même règle que ``FORMAT_INDEX``).
FORMAT_OPTIONS = 1

#: Forme d'une référence (D48, D64) : préfixe de 2 à 4 lettres majuscules
#: (A à Z, sans accent), puis 2 ou 3 chiffres, sans séparateur. ``[0-9]`` et
#: non ``\d`` : ``\d`` accepterait aussi des chiffres d'autres écritures.
MOTIF_REFERENCE = re.compile(r"([A-Z]{2,4})([0-9]{2,3})")

#: Forme d'un préfixe seul (« PRO »), pour la numérotation automatique.
MOTIF_PREFIXE = re.compile(r"[A-Z]{2,4}")

#: Nombre de chiffres des numéros **attribués** par MOGen (numérotation
#: automatique, propositions de correction) : toujours 3 (choix de l'auteur).
CHIFFRES_NUMERO = 3

#: Plus grand numéro possible (3 chiffres au plus, D64).
NUMERO_MAXIMAL = 10 ** CHIFFRES_NUMERO - 1

#: Rappel du format, utilisé dans les messages. Marqué ``N_`` : traduit à
#: l'emploi, ``_(TEXTE_FORMAT_REFERENCE)`` (D72).
TEXTE_FORMAT_REFERENCE = N_("2 à 4 lettres majuscules puis un numéro de 2 ou 3 chiffres, "
                            "sans séparateur (ex. PRO012 ou PRO12)")


def formater_reference(prefixe: str, numero: int) -> str:
    """Référence d'un préfixe et d'un numéro, sur 3 chiffres : (« PRO », 12) → « PRO012 ».

    Exceptions :
        ValueError : numéro hors de 1 à 999 (il ne tiendrait pas dans le format).
    """
    if not 1 <= numero <= NUMERO_MAXIMAL:
        raise ValueError(f"numéro {numero} hors de 1 à {NUMERO_MAXIMAL}")
    return f"{prefixe}{numero:0{CHIFFRES_NUMERO}d}"


def analyser_reference(texte) -> tuple[str, int] | None:
    """Préfixe et numéro d'une référence au format de la bibliothèque, sinon ``None``.

    « PRO012 » → (« PRO », 12) ; « PRO12 » → (« PRO », 12) aussi (D64).
    Refusés : séparateur (« PRO-012 »), minuscules, 1 lettre ou plus de 4,
    1 chiffre ou plus de 3 (« PRO0012 »), numéro 0 (« PRO000 », « PRO00 »).
    """
    if not isinstance(texte, str):
        return None
    trouve = MOTIF_REFERENCE.fullmatch(texte.strip())
    if trouve is None:
        return None
    prefixe, chiffres = trouve.groups()
    numero = int(chiffres)
    if numero == 0:
        return None
    return prefixe, numero


def prefixe_valide(texte: str) -> bool:
    """Vrai si ``texte`` est un préfixe seul (« PRO ») : 2 à 4 lettres majuscules."""
    return isinstance(texte, str) and MOTIF_PREFIXE.fullmatch(texte.strip()) is not None


def proposer_reference(texte: str) -> str | None:
    """Référence au format la plus proche d'une saisie hors format, ou ``None``.

    Proposition seulement quand la correction est évidente : 2 à 4 lettres
    puis un numéro de 1 à 999, séparés ou non par des espaces, tirets,
    points, barres obliques ou soulignés. Les chiffres tapés sont gardés
    s'ils sont 2 ou 3 (« pro-12 » → « PRO12 », « PRO-012 » → « PRO012 ») ;
    un seul chiffre est complété sur 3 (« MO_5 » → « MO005 »). Rien n'est
    corrigé automatiquement : la proposition apparaît dans le message.
    """
    if not isinstance(texte, str):
        return None
    trouve = re.fullmatch(r"\s*([A-Za-z]{2,4})[\s\-_./]*([0-9]{1,})\s*", texte)
    if trouve is None:
        return None
    lettres, chiffres = trouve.group(1).upper(), trouve.group(2)
    numero = int(chiffres)
    if not 1 <= numero <= NUMERO_MAXIMAL:
        return None
    if len(chiffres) in (2, 3):
        proposition = f"{lettres}{chiffres}"
    else:
        # 1 chiffre, ou zéros en trop devant (« PRO0012 ») : forme sur 3 chiffres.
        proposition = formater_reference(lettres, numero)
    return proposition if proposition != texte.strip() else None


def cle_reference(reference) -> str:
    """Forme de comparaison de deux références (D64).

    Référence au format (majuscules ignorées) : préfixe et numéro sur 3
    chiffres, en minuscules (« PRO12 », « pro012 » → « pro012 ») : PRO12 et
    PRO012 sont le **même** document. Autre texte : tel quel, sans espaces
    autour, en minuscules.
    """
    texte = str(reference or "").strip()
    analyse = analyser_reference(texte.upper())
    if analyse is not None:
        return formater_reference(*analyse).casefold()
    return texte.casefold()


def _texte_simple(valeur) -> str:
    """Valeur de métadonnée en texte (date → AAAA-MM-JJ, absente → "")."""
    if valeur is None:
        return ""
    if isinstance(valeur, datetime.date):
        return valeur.isoformat()
    return str(valeur).strip()


def texte_de_recherche(texte: str) -> str:
    """Forme d'un texte pour la recherche : minuscules, sans accents.

    « Démontage » et « demontage » se trouvent ainsi l'un l'autre.
    """
    decompose = unicodedata.normalize("NFKD", texte.casefold())
    return "".join(c for c in decompose if not unicodedata.combining(c))


# ---------------------------------------------------------------------------
# Fiche d'un document
# ---------------------------------------------------------------------------

@dataclass
class Fiche:
    """Ce que l'index retient d'un document.

    Attributs :
        chemin        : fichier ``.mogen``, relatif au dossier de la
                        bibliothèque, séparateur « / »
                        (« Presses/PRO-012_carter.mogen »).
        reference     : métadonnée « reference » (ex. « PRO-012 »).
        titre         : métadonnée « titre ».
        type_document : métadonnée « type ».
        revision      : révision courante (métadonnée « revision »).
        date          : date du document (AAAA-MM-JJ, ou texte tel que lu).
        pack          : clé « pack: » du document ("" = pack par défaut).
        taille        : taille du fichier (octets) lors de la lecture.
        modifie_ns    : date de modification du fichier (nanosecondes)
                        lors de la lecture ; avec ``taille``, permet de
                        savoir sans le relire si le fichier a changé.
        probleme      : message si le document n'a pas pu être lu ("" sinon).
        nature        : "" pour un document MOGen (``.mogen``) ; "existant"
                        pour un document existant hors MOGen, représenté par
                        son fichier épouvantail (``.mogenref``, D65, module
                        ``existants``) : ``revision`` est alors l'indice saisi
                        à la main, ``type_document``, ``date`` et ``pack``
                        restent vides.
        avertissement : remarque qui n'empêche pas d'utiliser la fiche (""
                        sinon) ; aujourd'hui « fichier d'origine introuvable »
                        pour un épouvantail. Contrairement à ``probleme``, la
                        fiche compte toujours pour les doublons et les
                        références.
    """

    chemin: str
    reference: str = ""
    titre: str = ""
    type_document: str = ""
    revision: str = ""
    date: str = ""
    pack: str = ""
    taille: int = 0
    modifie_ns: int = 0
    probleme: str = ""
    nature: str = ""
    avertissement: str = ""

    @property
    def est_existant(self) -> bool:
        """Vrai pour un document existant hors MOGen (épouvantail, D65)."""
        return self.nature == "existant"

    @classmethod
    def depuis_json(cls, donnees: dict) -> "Fiche | None":
        """Fiche lue dans l'index, ou ``None`` si l'entrée est inutilisable.

        Les clés inconnues sont ignorées (index écrit par un MOGen un peu
        plus récent, même format) ; les valeurs de mauvais type sont
        remplacées par la valeur par défaut.
        """
        if not isinstance(donnees, dict) or not isinstance(donnees.get("chemin"), str):
            return None
        valeurs = {}
        for champ in fields(cls):
            valeur = donnees.get(champ.name)
            attendu = int if champ.name in ("taille", "modifie_ns") else str
            if isinstance(valeur, attendu) and not isinstance(valeur, bool):
                valeurs[champ.name] = valeur
        return cls(**valeurs)


def fiche_du_document(chemin_relatif: str, document, fichier: Path) -> Fiche:
    """Fiche d'un document déjà lu (``modele.Document``).

    Paramètres :
        chemin_relatif : chemin du ``.mogen`` dans la bibliothèque.
        document       : document lu (métadonnées et clé « pack: »).
        fichier        : fichier ``.mogen`` sur le disque (taille, date).
    """
    meta = document.metadonnees
    etat = fichier.stat()
    return Fiche(
        chemin=chemin_relatif,
        reference=_texte_simple(meta.valeurs.get("reference")),
        titre=_texte_simple(meta.valeurs.get("titre")),
        type_document=_texte_simple(meta.valeurs.get("type")),
        revision=_texte_simple(meta.valeurs.get("revision")),
        date=_texte_simple(meta.valeurs.get("date")),
        pack=document.pack or "",
        taille=etat.st_size,
        modifie_ns=etat.st_mtime_ns,
    )


def lire_fiche(fichier: Path, chemin_relatif: str, dossier: Path | None = None) -> Fiche:
    """Lit les métadonnées d'un ``.mogen`` (sans l'extraire) et en fait une fiche.

    Un épouvantail (``.mogenref``, D65) est lu par ``existants.fiche_existant``.

    Paramètres :
        fichier        : fichier à lire.
        chemin_relatif : son chemin dans la bibliothèque.
        dossier        : dossier de la bibliothèque (chemins relatifs des
                         fichiers d'origine d'un épouvantail) ; ``None`` =
                         déduit de ``fichier`` et ``chemin_relatif``.

    Un document illisible donne une fiche avec ``probleme`` renseigné, et
    jamais d'exception : un seul fichier abîmé ne doit pas empêcher de
    construire l'index.

    Exceptions :
        OSError : fichier disparu entre le parcours et la lecture (l'appelant
        l'ignore) ;
        ErreurConfiguration : ruamel.yaml absent (problème d'installation).
    """
    from .lecteur import lire_texte  # import local : ruamel.yaml seulement ici

    fichier = Path(fichier)
    if fichier.suffix.lower() == EXTENSION_EXISTANT:
        from . import existants  # import local : existants dépend de ce module
        if dossier is None:
            dossier = fichier.parents[len(chemin_relatif.split("/")) - 1]
        return existants.fiche_existant(fichier, chemin_relatif, Path(dossier))
    try:
        octets = archive.lire_document_archive(fichier)
        document = lire_texte(octets.decode("utf-8-sig"), fichier.name).document
    except ErreurSaisie as erreur:
        etat = fichier.stat()
        return Fiche(chemin=chemin_relatif, taille=etat.st_size, modifie_ns=etat.st_mtime_ns,
                     probleme=str(erreur.diagnostics))
    except UnicodeDecodeError:
        etat = fichier.stat()
        return Fiche(chemin=chemin_relatif, taille=etat.st_size, modifie_ns=etat.st_mtime_ns,
                     probleme=_("document.yaml n'est pas encodé en UTF-8."))
    return fiche_du_document(chemin_relatif, document, fichier)


def decrire_fiche(fiche: Fiche) -> str:
    """Fin de phrase qui désigne une fiche dans un message (après « celle »).

    Document MOGen : « de Presses/PRO012_carter.mogen (« Carter ») » ;
    document existant (D65) : « du document existant « Carter » (hors MOGen,
    fiche Documents existants/PRO012.mogenref) ».
    """
    # Quatre fins de phrase entières (avec ou sans titre), D72 ; les
    # traducteurs les adaptent à la phrase « … est déjà celle {document} ».
    if fiche.est_existant:
        if fiche.titre:
            return _("du document existant « {titre} » (hors MOGen, fiche {chemin})").format(
                titre=fiche.titre, chemin=fiche.chemin)
        return _("du document existant (hors MOGen, fiche {chemin})").format(chemin=fiche.chemin)
    if fiche.titre:
        return _("de {chemin} (« {titre} »)").format(chemin=fiche.chemin, titre=fiche.titre)
    return _("de {chemin}").format(chemin=fiche.chemin)


# ---------------------------------------------------------------------------
# Rapport d'actualisation
# ---------------------------------------------------------------------------

@dataclass
class RapportActualisation:
    """Ce qu'a changé ``Bibliotheque.actualiser`` (chemins relatifs).

    Attributs :
        nombre     : nombre de documents dans l'index après actualisation.
        ajoutes    : documents trouvés qui n'étaient pas dans l'index.
        mis_a_jour : documents modifiés depuis leur dernière lecture.
        retires    : fiches retirées (fichier déplacé ou supprimé).
        illisibles : documents qui n'ont pas pu être lus (fiche avec problème).
    """

    nombre: int = 0
    ajoutes: list[str] = field(default_factory=list)
    mis_a_jour: list[str] = field(default_factory=list)
    retires: list[str] = field(default_factory=list)
    illisibles: list[str] = field(default_factory=list)

    def resume(self) -> str:
        """Phrase de bilan : « 12 documents (2 ajoutés, 1 retiré, 1 illisible). »"""
        # Comptes entiers au pluriel géré par ngettext (D72), nombre en {n}.
        comptes = (
            (len(self.ajoutes), ngettext("{n} ajouté", "{n} ajoutés", len(self.ajoutes))),
            (len(self.mis_a_jour), ngettext("{n} mis à jour", "{n} mis à jour",
                                            len(self.mis_a_jour))),
            (len(self.retires), ngettext("{n} retiré", "{n} retirés", len(self.retires))),
            (len(self.illisibles), ngettext("{n} illisible", "{n} illisibles",
                                            len(self.illisibles))),
        )
        details = [texte.format(n=n) for n, texte in comptes if n]
        texte = ngettext("{n} document", "{n} documents", self.nombre).format(n=self.nombre)
        if details:
            # Traducteurs : bilan d'actualisation, « 12 documents (2 ajoutés, 1 retiré) ».
            return _("{documents} ({details}).").format(documents=texte,
                                                       details=_(", ").join(details))
        return _("{documents}, index à jour.").format(documents=texte)


# ---------------------------------------------------------------------------
# Options de la bibliothèque (D48)
# ---------------------------------------------------------------------------

@dataclass
class OptionsBibliotheque:
    """Réglages de la bibliothèque, gardés dans ``NOM_OPTIONS``.

    Attributs :
        numerotation_automatique : les nouveaux documents reçoivent le numéro
                    suivant de leur préfixe (désactivé par défaut, D48).
        compteurs : dernier numéro attribué (ou relevé à l'activation), par
                    préfixe : {« PRO » : 12}.
    """

    numerotation_automatique: bool = False
    compteurs: dict[str, int] = field(default_factory=dict)

    @classmethod
    def depuis_json(cls, donnees: dict) -> "OptionsBibliotheque":
        """Options lues dans le fichier ; valeurs de mauvais type ignorées."""
        automatique = donnees.get("numerotation_automatique")
        compteurs = donnees.get("compteurs")
        return cls(
            numerotation_automatique=automatique if isinstance(automatique, bool) else False,
            compteurs={p: n for p, n in (compteurs.items() if isinstance(compteurs, dict) else ())
                       if prefixe_valide(p) and isinstance(n, int) and not isinstance(n, bool)
                       and n >= 0},
        )


# ---------------------------------------------------------------------------
# Bibliothèque
# ---------------------------------------------------------------------------

class Bibliotheque:
    """Dossier de la bibliothèque et son index.

    Attributs :
        dossier  : dossier de la bibliothèque.
        index    : fichier d'index (``dossier / NOM_INDEX``).
        probleme : message si l'index n'a pas pu être lu (ou si le dossier
                   n'existe pas), sinon ``None``.
        fichier_options  : fichier des options (``dossier / NOM_OPTIONS``).
        options          : ``OptionsBibliotheque`` lues (défauts si absent).
        probleme_options : message si les options n'ont pas pu être lues
                   (valeurs par défaut utilisées), sinon ``None``.
        dossiers_existants : dossiers des documents existants hors MOGen à
                   importer (D65, ``mogen.toml`` ; réglés par l'appelant,
                   vide par défaut). Réglage du poste, pas de la bibliothèque :
                   un lecteur réseau peut porter une lettre différente selon
                   le poste.
    """

    def __init__(self, dossier: Path) -> None:
        """Ouvre la bibliothèque et lit son index et ses options (sans parcourir le dossier).

        Paramètres :
            dossier : dossier de la bibliothèque (``Configuration``).
        """
        self.dossier = Path(dossier)
        self.index = self.dossier / NOM_INDEX
        self.fichier_options = self.dossier / NOM_OPTIONS
        self.probleme: str | None = None
        self.options = OptionsBibliotheque()
        self.probleme_options: str | None = None
        self.dossiers_existants: list[Path] = []
        #: Fiches par clé (``_cle`` du chemin relatif).
        self._fiches: dict[str, Fiche] = {}
        self.charger()

    # --- lecture et écriture de l'index ----------------------------------------

    @staticmethod
    def _cle(chemin_relatif: str) -> str:
        """Clé d'une fiche : chemin relatif, casse uniformisée sous Windows.

        « Presses/PRO-012.mogen » et « presses/pro-012.mogen » désignent le
        même fichier sous Windows : une seule fiche.
        """
        return os.path.normcase(chemin_relatif.replace("/", os.sep))

    def charger(self) -> None:
        """(Re)lit l'index et les options. Index absent : bibliothèque vide, sans problème signalé.

        Index illisible ou d'une version plus récente : bibliothèque vide et
        ``probleme`` renseigné (l'index n'est pas écrasé tant que
        l'utilisateur n'a pas demandé « Actualiser »).
        """
        self._charger_index()
        self._charger_options()

    def _charger_index(self) -> None:
        """Lit l'index (voir ``charger``)."""
        self._fiches = {}
        self.probleme = None
        if not self.dossier.is_dir():
            self.probleme = _("dossier de la bibliothèque introuvable : {dossier}").format(
                                dossier=self.dossier)
            return
        try:
            donnees = json.loads(self.index.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as erreur:
            self.probleme = _("index illisible ({index} : {erreur}) ; « Actualiser » le "
                               "reconstruit.").format(index=NOM_INDEX, erreur=erreur)
            return
        version = donnees.get("format") if isinstance(donnees, dict) else None
        if not isinstance(version, int) or version > FORMAT_INDEX:
            self.probleme = _("index d'un format inconnu ({index}, format {version}) ; « "
                               "Actualiser » le reconstruit.").format(
                                 index=NOM_INDEX, version=version)
            return
        for entree in donnees.get("documents", []) or []:
            fiche = Fiche.depuis_json(entree)
            if fiche is not None:
                self._fiches[self._cle(fiche.chemin)] = fiche

    def _charger_options(self) -> None:
        """Lit les options. Absentes : valeurs par défaut, sans problème signalé.

        Illisibles ou d'une version plus récente : valeurs par défaut
        (numérotation automatique désactivée) et ``probleme_options``
        renseigné ; le fichier n'est réécrit que si l'utilisateur change les
        options (``activer_numerotation``).
        """
        self.options = OptionsBibliotheque()
        self.probleme_options = None
        try:
            donnees = json.loads(self.fichier_options.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as erreur:
            self.probleme_options = _("options de la bibliothèque illisibles ({fichier} : "
                                       "{erreur}) ; numérotation automatique désactivée.").format(
                                         fichier=NOM_OPTIONS, erreur=erreur)
            return
        version = donnees.get("format") if isinstance(donnees, dict) else None
        if not isinstance(version, int) or version > FORMAT_OPTIONS:
            self.probleme_options = _("options de la bibliothèque d'un format inconnu "
                                       "({fichier}, format {version}) ; numérotation "
                                       "automatique désactivée.").format(
                                         fichier=NOM_OPTIONS, version=version)
            return
        self.options = OptionsBibliotheque.depuis_json(donnees)

    def _ecrire_json(self, chemin: Path, donnees: dict) -> None:
        """Écrit un fichier JSON de la bibliothèque (atomique : temporaire puis remplacement).

        Le fichier temporaire commence par un point : ``actualiser`` l'ignore.

        Exceptions :
            OSError : écriture impossible (droits, disque plein…).
        """
        descripteur, temporaire = tempfile.mkstemp(prefix=f".{chemin.name}.", suffix=".tmp",
                                                   dir=self.dossier)
        try:
            with os.fdopen(descripteur, "w", encoding="utf-8") as fichier:
                json.dump(donnees, fichier, ensure_ascii=False, indent=1)
                fichier.write("\n")
            os.replace(temporaire, chemin)
        except BaseException:
            Path(temporaire).unlink(missing_ok=True)
            raise

    def _ecrire(self) -> None:
        """Écrit l'index (atomique, ``_ecrire_json``).

        Exceptions :
            OSError : écriture impossible (droits, disque plein…).
        """
        self._ecrire_json(self.index, {
            "format": FORMAT_INDEX,
            "outil": "MOGen — index de la bibliothèque, tenu automatiquement ; "
                     "ne pas modifier à la main.",
            "documents": [asdict(f) for f in self.fiches()],
        })
        self.probleme = None

    def _ecrire_options(self) -> None:
        """Écrit les options (atomique).

        Exceptions :
            OSError : écriture impossible.
        """
        self._ecrire_json(self.fichier_options, {
            "format": FORMAT_OPTIONS,
            "outil": "MOGen — options de la bibliothèque (Bibliothèque › Options).",
            "numerotation_automatique": self.options.numerotation_automatique,
            "compteurs": dict(sorted(self.options.compteurs.items())),
        })
        self.probleme_options = None

    # --- chemins ------------------------------------------------------------------

    def chemin_relatif(self, fichier: Path) -> str | None:
        """Chemin d'un fichier relatif à la bibliothèque, ou ``None`` s'il est hors d'elle.

        Comparaison sur les chemins absolus résolus (liens, « .. »), sans
        tenir compte de la casse sous Windows.
        """
        try:
            absolu = Path(fichier).resolve()
            base = self.dossier.resolve()
        except OSError:
            return None
        texte, texte_base = os.path.normcase(str(absolu)), os.path.normcase(str(base))
        if not texte.startswith(texte_base.rstrip(os.sep) + os.sep):
            return None
        try:
            relatif = absolu.relative_to(base)
        except ValueError:
            # Même dossier écrit avec une autre casse (Windows) : on découpe
            # le texte, normcase ne changeant que la casse et les séparateurs.
            relatif = Path(str(absolu)[len(str(base).rstrip(os.sep)) + 1:])
        return relatif.as_posix()

    def contient(self, fichier: Path) -> bool:
        """Vrai si le fichier est rangé dans la bibliothèque."""
        return self.chemin_relatif(fichier) is not None

    def chemin_absolu(self, fiche: Fiche) -> Path:
        """Fichier ``.mogen`` d'une fiche."""
        return self.dossier.joinpath(*fiche.chemin.split("/"))

    def existe(self, fiche: Fiche) -> bool:
        """Vrai si le fichier d'une fiche est toujours là."""
        return self.chemin_absolu(fiche).is_file()

    # --- consultation ---------------------------------------------------------------

    def fiches(self) -> list[Fiche]:
        """Toutes les fiches, triées par référence puis par chemin."""
        return sorted(self._fiches.values(),
                      key=lambda f: (texte_de_recherche(f.reference), f.chemin.casefold()))

    def fiche_de(self, fichier: Path) -> Fiche | None:
        """Fiche d'un fichier de la bibliothèque, ou ``None``."""
        relatif = self.chemin_relatif(fichier)
        return None if relatif is None else self._fiches.get(self._cle(relatif))

    def rechercher(self, texte: str) -> list[Fiche]:
        """Fiches dont la référence, le titre ou le chemin contiennent tous les mots de ``texte``.

        Sans tenir compte des majuscules ni des accents ; texte vide : tout.
        Exemple : « pro-01 carter » trouve « PRO-012 · Démontage du carter ».
        """
        mots = texte_de_recherche(texte).split()
        resultat = []
        for fiche in self.fiches():
            cible = texte_de_recherche(f"{fiche.reference} {fiche.titre} {fiche.chemin}")
            if all(mot in cible for mot in mots):
                resultat.append(fiche)
        return resultat

    # --- mise à jour ------------------------------------------------------------------

    def enregistrer(self, fichier: Path, document=None) -> Fiche | None:
        """Met à jour la fiche d'un document qui vient d'être ouvert ou enregistré.

        Paramètres :
            fichier  : fichier ``.mogen``.
            document : ``modele.Document`` tel qu'enregistré dans ce fichier,
                       s'il est déjà lu (évite de relire l'archive) ; ``None``
                       = lu dans le fichier.

        Retour :
            La fiche, ou ``None`` si le fichier est hors de la bibliothèque
            (rien n'est écrit).

        Exceptions :
            OSError : index impossible à écrire, ou fichier absent.
        """
        relatif = self.chemin_relatif(fichier)
        if relatif is None:
            return None
        fichier = Path(fichier)
        fiche = (fiche_du_document(relatif, document, fichier) if document is not None
                 else lire_fiche(fichier, relatif, self.dossier))
        # Relu juste avant d'écrire : une autre fenêtre de MOGen a pu ajouter
        # des fiches depuis notre lecture.
        self.charger()
        if self.probleme is not None and self.dossier.is_dir():
            # Index illisible : on ne l'écrase pas sans l'accord de
            # l'utilisateur (« Actualiser »), la fiche n'est pas écrite.
            return fiche
        if self._fiches.get(self._cle(relatif)) == fiche:
            return fiche  # rien de changé : pas d'écriture inutile
        self._fiches[self._cle(relatif)] = fiche
        self._ecrire()
        return fiche

    def relire(self, fichiers: list[Path]) -> None:
        """Relit les fiches de plusieurs fichiers de la bibliothèque, **une seule
        écriture** de l'index (import des documents existants, D65).

        Les fichiers hors de la bibliothèque sont ignorés ; un fichier disparu
        perd sa fiche.

        Exceptions :
            OSError : index impossible à écrire.
        """
        self.charger()
        if self.probleme is not None and self.dossier.is_dir():
            return  # index illisible : pas écrasé sans « Actualiser »
        change = False
        for fichier in fichiers:
            relatif = self.chemin_relatif(fichier)
            if relatif is None:
                continue
            cle = self._cle(relatif)
            try:
                fiche = lire_fiche(Path(fichier), relatif, self.dossier)
            except OSError:
                change |= self._fiches.pop(cle, None) is not None
                continue
            if self._fiches.get(cle) != fiche:
                self._fiches[cle] = fiche
                change = True
        if change:
            self._ecrire()

    def retirer(self, fichier: Path) -> bool:
        """Retire la fiche d'un fichier ; vrai si elle existait.

        Exceptions :
            OSError : index impossible à écrire.
        """
        relatif = self.chemin_relatif(fichier)
        if relatif is None:
            return False
        self.charger()
        if self._fiches.pop(self._cle(relatif), None) is None:
            return False
        self._ecrire()
        return True

    def actualiser(self) -> RapportActualisation:
        """Reparcourt le dossier et remet l'index en accord avec lui.

        - un ``.mogen`` (ou un épouvantail ``.mogenref``, D65) absent de
          l'index est lu et ajouté ;
        - un fichier dont la taille ou la date a changé est relu ;
        - une fiche dont le fichier a disparu est retirée.
        Les fichiers temporaires de MOGen (« .nom.mogen.xxx.tmp ») ne sont
        pas des ``.mogen`` et sont ignorés, comme les fichiers cachés
        (nom commençant par un point).

        Retour :
            ``RapportActualisation``.

        Exceptions :
            ErreurConfiguration : dossier de la bibliothèque introuvable.
            OSError             : index impossible à écrire.
        """
        if not self.dossier.is_dir():
            raise ErreurConfiguration(_("dossier de la bibliothèque introuvable : {dossier} "
                                        "(voir [bibliotheque] dans mogen.toml).").format(
                                          dossier=self.dossier))
        self.charger()
        anciennes = {} if self.probleme else dict(self._fiches)
        rapport = RapportActualisation()
        nouvelles: dict[str, Fiche] = {}
        trouves = (list(self.dossier.rglob(f"*{archive.EXTENSION}"))
                   + list(self.dossier.rglob(f"*{EXTENSION_EXISTANT}")))
        for fichier in sorted(trouves):
            if not fichier.is_file() or fichier.name.startswith("."):
                continue
            relatif = self.chemin_relatif(fichier)
            if relatif is None:
                continue
            cle = self._cle(relatif)
            try:
                etat = fichier.stat()
                ancienne = anciennes.get(cle)
                if (ancienne is not None and ancienne.taille == etat.st_size
                        and ancienne.modifie_ns == etat.st_mtime_ns):
                    fiche = ancienne
                    fiche.chemin = relatif  # casse éventuellement changée
                else:
                    fiche = lire_fiche(fichier, relatif, self.dossier)
                    (rapport.ajoutes if ancienne is None else rapport.mis_a_jour).append(relatif)
            except OSError:
                continue  # fichier disparu pendant le parcours
            if fiche.probleme:
                rapport.illisibles.append(relatif)
            nouvelles[cle] = fiche
        rapport.retires = sorted(f.chemin for c, f in anciennes.items() if c not in nouvelles)
        self._fiches = nouvelles
        self._ecrire()
        rapport.nombre = len(nouvelles)
        return rapport

    # --- références de document (D48) ------------------------------------------------

    def document_portant(self, reference, sauf: Path | None = None) -> Fiche | None:
        """Fiche d'un **autre** document de l'index qui porte déjà cette référence.

        Paramètres :
            reference : référence cherchée (comparée sans tenir compte des
                        majuscules ni des zéros devant le numéro : PRO12 =
                        PRO012, D64 ; vide : aucune recherche). Les documents
                        existants hors MOGen (épouvantails, D65) comptent.
            sauf      : fichier du document lui-même, écarté de la recherche.

        Retour :
            La première fiche trouvée (ordre des références), ou ``None``.
            Les fiches dont le fichier a disparu (déplacé dans l'Explorateur,
            pas encore actualisé) et les documents illisibles sont ignorés :
            ils ne doivent pas bloquer un enregistrement.

        L'index n'est pas relu : appeler ``charger`` avant si besoin
        (``reference_en_double`` le fait).
        """
        cle_cherchee = cle_reference(reference)
        if not cle_cherchee:
            return None
        relatif = self.chemin_relatif(sauf) if sauf is not None else None
        cle_sauf = self._cle(relatif) if relatif is not None else None
        for fiche in self.fiches():
            if fiche.probleme or cle_reference(fiche.reference) != cle_cherchee:
                continue
            if cle_sauf is not None and self._cle(fiche.chemin) == cle_sauf:
                continue
            if self.existe(fiche):
                return fiche
        return None

    def reference_en_double(self, document, fichier: Path) -> Fiche | None:
        """Avant d'enregistrer : document de la bibliothèque qui porte déjà la référence.

        L'index est **relu** (une autre fenêtre a pu enregistrer entre-temps).
        Document rangé hors de la bibliothèque : jamais de doublon (``None``).

        Paramètres :
            document : ``modele.Document`` à enregistrer.
            fichier  : son fichier ``.mogen``.
        """
        if not self.contient(fichier):
            return None
        self.charger()
        return self.document_portant(document.metadonnees.reference, sauf=fichier)

    def controler_reference(self, document, fichier: Path) -> Diagnostics:
        """Diagnostics de la référence d'un document de la bibliothèque (D48).

        - référence hors format : **avertissement** (avec une proposition
          quand elle est évidente) ;
        - référence déjà portée par un autre document : **erreur** (l'éditeur
          refuse aussi l'enregistrement).
        Référence vide (déjà signalée par le validateur) ou document rangé hors
        de la bibliothèque : aucun diagnostic. L'index n'est pas relu (contrôle
        fait à chaque modification) : il l'est avant l'enregistrement.

        Paramètres :
            document : document lu ou en cours d'édition.
            fichier  : son fichier ``.mogen`` (nom repris dans les positions).

        Retour :
            ``Diagnostics`` rattachés aux métadonnées (``Cible``).
        """
        diagnostics = Diagnostics()
        reference = (document.metadonnees.reference or "").strip()
        if not reference or not self.contient(fichier):
            return diagnostics
        lue = document.metadonnees.position_de("reference")
        position = Position(Path(fichier).name, lue.ligne, lue.colonne)
        cible = Cible(("metadonnees",))
        if analyser_reference(reference) is None:
            # Deux phrases entières, avec ou sans proposition (D72).
            proposition = proposer_reference(reference)
            if proposition is None:
                message = _("la référence « {reference} » ne suit pas le format de la "
                            "bibliothèque : {format}.")
            else:
                message = _("la référence « {reference} » ne suit pas le format de la "
                            "bibliothèque : {format} ; proposition : {proposition}.")
            message = message.format(reference=reference, format=_(TEXTE_FORMAT_REFERENCE),
                                     proposition=proposition)
            diagnostics.avertissement(message, position, cible)
        autre = self.document_portant(reference, sauf=fichier)
        if autre is not None:
            diagnostics.erreur(
                _("la référence « {reference} » est déjà celle {document} ; "
                  "l'enregistrement sera refusé.").format(
                    reference=reference, document=decrire_fiche(autre)), position, cible)
        return diagnostics

    def controler_references_documents(self, document, fichier: Path | None) -> Diagnostics:
        """Références vers d'autres documents (D50) : le document cité existe-t-il ?

        Chaque ``[[doc:DOC012]]`` dont la référence n'est portée par aucun
        document de la bibliothèque (index en mémoire, fichier présent,
        majuscules ignorées) donne un **avertissement** : choix de l'auteur, le
        document cité peut ne pas être encore rangé ou écrit, la génération
        n'est pas bloquée. Contrôle fait pour tout document, rangé ou non dans
        la bibliothèque : ce sont les documents **cités** qui doivent y être.

        Paramètres :
            document : document lu ou en cours d'édition.
            fichier  : son fichier (nom repris dans les positions), ou ``None``.

        Retour :
            ``Diagnostics`` rattachés au bloc de chaque référence (``Cible``),
            une seule fois par référence citée et par bloc.
        """
        from .validateur import blocs_par_element  # import local : pas de cycle au chargement

        diagnostics = Diagnostics()
        nom = Path(fichier).name if fichier is not None else None
        for cle, blocs in blocs_par_element(document):
            for indice_bloc, bloc in enumerate(blocs):
                deja_signalees: set[str] = set()
                for reference in bloc.references:
                    cite = (reference.document or "").strip()
                    if not reference.est_externe or not cite:
                        continue
                    if cite.casefold() in deja_signalees or self.document_portant(cite):
                        continue
                    deja_signalees.add(cite.casefold())
                    lue = reference.position
                    diagnostics.avertissement(
                        _("document cité « {cite} » introuvable dans la bibliothèque (référence "
                          "inconnue, ou document pas encore rangé ; « Actualiser » relit le "
                          "dossier).").format(cite=cite),
                        Position(nom or lue.fichier, lue.ligne, lue.colonne),
                        Cible(cle, indice_bloc))
        return diagnostics

    def plus_hauts_numeros(self) -> dict[str, int]:
        """Plus haut numéro de chaque préfixe parmi les références au format de l'index.

        Toutes les fiches comptent, même celles dont le fichier a disparu :
        un numéro déjà vu ne doit pas être attribué de nouveau.
        """
        numeros: dict[str, int] = {}
        for fiche in self._fiches.values():
            analyse = analyser_reference(fiche.reference)
            if analyse is not None:
                prefixe, numero = analyse
                numeros[prefixe] = max(numeros.get(prefixe, 0), numero)
        return numeros

    def prochaine_reference(self, prefixe: str) -> str | None:
        """Référence que recevrait un nouveau document de ce préfixe (rien n'est écrit).

        Numéro = 1 + le plus grand du compteur du préfixe et des numéros de
        l'index pour ce préfixe, écrit sur 3 chiffres. ``None`` si ``prefixe``
        n'est pas un préfixe valide (2 à 4 lettres majuscules), ou si les
        numéros de ce préfixe sont épuisés (999 atteint, voir
        ``numeros_epuises``).
        """
        if not prefixe_valide(prefixe):
            return None
        prefixe = prefixe.strip()
        numero = max(self.options.compteurs.get(prefixe, 0),
                     self.plus_hauts_numeros().get(prefixe, 0)) + 1
        if numero > NUMERO_MAXIMAL:
            # Numéros épuisés pour ce préfixe (format à 3 chiffres au plus, D64).
            return None
        return formater_reference(prefixe, numero)

    def numeros_epuises(self, prefixe: str) -> bool:
        """Vrai si un préfixe valide n'a plus de numéro libre (999 déjà atteint, D64).

        Sert à l'éditeur pour expliquer pourquoi aucun numéro n'est attribué.
        """
        return prefixe_valide(prefixe) and self.prochaine_reference(prefixe) is None

    def noter_reference(self, reference: str) -> None:
        """Retient qu'un document vient d'être créé avec cette référence (compteur du préfixe).

        Sans effet si la numérotation automatique est désactivée, si la
        référence est hors format, ou si le fichier d'options est illisible
        (il n'est pas écrasé sans l'accord de l'utilisateur).

        Exceptions :
            OSError : options impossibles à écrire.
        """
        analyse = analyser_reference(reference)
        self._charger_options()  # une autre fenêtre a pu attribuer un numéro
        if analyse is None or self.probleme_options or not self.options.numerotation_automatique:
            return
        prefixe, numero = analyse
        if numero > self.options.compteurs.get(prefixe, 0):
            self.options.compteurs[prefixe] = numero
            self._ecrire_options()

    def activer_numerotation(self, active: bool) -> RapportActualisation | None:
        """Active ou désactive la numérotation automatique (options de la bibliothèque).

        À l'activation (règle de l'auteur, D48), le dossier est d'abord
        **actualisé**, puis chaque compteur part du plus haut numéro
        enregistré pour son préfixe à ce moment-là. À la désactivation, les
        compteurs sont gardés dans le fichier (sans effet : une nouvelle
        activation les recalcule).

        Retour :
            Le rapport d'actualisation (activation), sinon ``None``.

        Exceptions :
            ErreurConfiguration : dossier de la bibliothèque introuvable.
            OSError             : index ou options impossibles à écrire.
        """
        rapport = None
        if active:
            rapport = self.actualiser()
            compteurs = self.plus_hauts_numeros()
        else:
            if not self.dossier.is_dir():
                raise ErreurConfiguration(_("dossier de la bibliothèque introuvable : {dossier}.").format(
                                              dossier=self.dossier))
            compteurs = dict(self.options.compteurs)
        self.options = OptionsBibliotheque(numerotation_automatique=active, compteurs=compteurs)
        self._ecrire_options()
        return rapport
