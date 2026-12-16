"""
cli.py — Ligne de commande de MOGen.

Rôle du module
--------------
Point d'entrée utilisateur en mode texte. Il appelle les modules du cœur et
affiche leurs diagnostics au format « fichier:ligne : message », **sans
traceback** pour une erreur de saisie ou de configuration.

Place dans l'architecture
-------------------------
Couche la plus haute : dépend de tous les modules, aucun ne dépend d'elle.
Lancé par ``mogen.bat`` (dossier principal) via ``mogen/__main__.py``.

Commandes disponibles
---------------------
    mogen verifier FICHIER [--detail] [--pack DOSSIER]
        Lit le document (``.mogen``, ou ancien ``.mogen.yaml``) et signale
        tous les problèmes : forme et
        balisage (lecteur.py), règles métier (validateur.py, règles du pack
        du document ; pack introuvable = erreur).
        --detail affiche en plus le document tel que MOGen l'a compris.

    mogen generer FICHIER [--pack DOSSIER] [--sortie FICHIER.docx] [--pdf]
        Vérifie puis produit le document Word (rendu_docx.py). Refusé si le
        document contient des erreurs. Sortie par défaut :
        <dossier du fichier>/<référence>_<révision>.docx (à côté de
        l'archive pour un ``.mogen``). --pdf produit aussi le PDF, à côté du
        Word, avec le moteur de mogen.toml (conversion_pdf.py, D52).
    mogen diffuser FICHIER.mogen
        Diffuse la révision courante (diffusion.py, D49) : Word et PDF
        officiels et copie figée du document, en lecture seule, dans
        <dossier de diffusion>/<référence>/. Refusé sans dossier de diffusion
        (mogen.toml), sans vérificateur ou approbateur, avec des erreurs, ou
        pour une révision déjà diffusée.

    mogen pack verifier [DOSSIER]
        Contrôle un pack (structure.yaml et modèle Word) ; défaut : le pack
        de mogen.toml.
    mogen pack exporter DOSSIER ARCHIVE.zip
    mogen pack importer ARCHIVE.zip [--nom NOM] [--remplacer]
        Partage d'un pack entre postes (installé dans le dossier des packs).

    mogen bibliotheque lister [TEXTE]
        Liste les documents de l'index de la bibliothèque (D47), filtrés par
        les mots de TEXTE (référence, titre, dossier). Le dossier n'est pas
        parcouru : voir « actualiser ».
    mogen bibliotheque actualiser
        Reparcourt le dossier de la bibliothèque et met l'index à jour
        (documents ajoutés, déplacés ou supprimés hors de MOGen).
    mogen bibliotheque importer
        Palpe les dossiers des documents existants (Word, PDF ; mogen.toml,
        [bibliotheque] dossiers_existants) et crée ou met à jour leurs fiches
        « épouvantails » dans la bibliothèque (D65) ; affiche le bilan.
    mogen bibliotheque numerotation [oui|non]
        Sans argument : état de la numérotation automatique et prochaines
        références. « oui » l'active (dossier actualisé, chaque compteur part du
        plus haut numéro enregistré pour son préfixe, D48), « non » la désactive.

Références (D48) : pour un ``.mogen`` rangé dans la bibliothèque, ``verifier``
et ``generer`` contrôlent aussi la référence (hors format : avertissement ;
déjà portée par un autre document : erreur, génération refusée).
Références entre documents (D50) : avec une bibliothèque configurée, chaque
document cité par ``[[doc:DOC012]]`` doit y être (sinon : avertissement, la
génération continue).

Pack utilisé (D35) : ``--pack DOSSIER`` s'il est donné, sinon celui de la
clé « pack: » du document, sinon le pack par défaut de ``mogen.toml``.

Documents ``.mogen`` (D41) : l'archive est extraite dans un dossier
temporaire, supprimé à la fin de la commande ; l'archive n'est jamais
modifiée. Les diagnostics portent le nom de l'archive
(« PRO-012_carter.mogen:34 : … », ligne de ``document.yaml`` dans
l'archive). Un ancien ``.mogen.yaml`` reste accepté **en lecture** : la
ligne de commande ne convertit rien, seul l'éditeur convertit (D44).

Conventions
-----------
Code de sortie : 0 = aucun problème bloquant ; 1 = erreurs dans le
document ; 2 = problème d'utilisation, d'installation ou de configuration.
"""

from __future__ import annotations

import argparse
import contextlib
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import archive
from .bibliotheque import Bibliotheque
from .config import charger_configuration
from .erreurs import Diagnostics, ErreurConfiguration, ErreurMogen, ErreurSaisie
from .modele import Bloc, Document, Groupe, Reference, Segment, Style
from .traduction import _, ngettext
from .pack import (
    CataloguePacks,
    charger_pack,
    exporter_pack,
    importer_pack,
    verifier_fichier_avec_pack,
    verifier_pack,
)

CODE_OK = 0
CODE_ERREURS_DOCUMENT = 1
CODE_ERREUR_UTILISATION = 2


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------

def main(arguments: list[str] | None = None) -> int:
    """Analyse la ligne de commande et exécute la commande demandée.

    Paramètres :
        arguments : arguments sans le nom du programme ; ``None`` = ceux de
                    ``sys.argv``.

    Retour :
        Code de sortie (voir l'en-tête du module).
    """
    analyseur = _construire_analyseur()
    if arguments is None:
        arguments = sys.argv[1:]
    if not arguments:
        analyseur.print_help()
        return CODE_ERREUR_UTILISATION

    options = analyseur.parse_args(arguments)
    try:
        return options.fonction(options)
    except ErreurConfiguration as erreur:
        print(erreur.diagnostics)
        return CODE_ERREUR_UTILISATION
    except ErreurMogen as erreur:
        # Erreur bloquante de saisie (YAML invalide, fichier introuvable…).
        print(erreur.diagnostics)
        return CODE_ERREURS_DOCUMENT


def _construire_analyseur() -> argparse.ArgumentParser:
    """Décrit les commandes et options pour argparse."""
    analyseur = argparse.ArgumentParser(
        prog="mogen",
        description=_("MOGen — générateur de modes opératoires et procédures."),
    )
    commandes = analyseur.add_subparsers(title=_("commandes"), metavar=_("COMMANDE"))

    verifier = commandes.add_parser(
        "verifier",
        help=_("contrôler un fichier source sans générer de document"),
        description=_("Lit un document .mogen (ou un ancien .mogen.yaml) et signale les "
                      "problèmes trouvés."),
    )
    verifier.add_argument("fichier", help=_("chemin du document .mogen (ou .mogen.yaml)"))
    verifier.add_argument(
        "--detail", action="store_true",
        help=_("afficher aussi le document tel que MOGen l'a compris"),
    )
    _option_pack(verifier)
    verifier.set_defaults(fonction=_commande_verifier)

    generer = commandes.add_parser(
        "generer",
        help=_("produire le document Word d'un fichier source"),
        description=_("Vérifie le fichier puis produit le document Word avec le pack."),
    )
    generer.add_argument("fichier", help=_("chemin du document .mogen (ou .mogen.yaml)"))
    generer.add_argument("--sortie", metavar=_("FICHIER.docx"),
                         help=_("document à écrire (défaut : <référence>_<révision>.docx à côté "
                                "du document)"))
    generer.add_argument("--pdf", action="store_true",
                         help=_("produire aussi le PDF, à côté du Word (moteur de mogen.toml)"))
    _option_pack(generer)
    generer.set_defaults(fonction=_commande_generer)

    diffuser = commandes.add_parser(
        "diffuser",
        help=_("diffuser la révision courante (Word, PDF et copie figée)"),
        description=_("Range la révision courante dans le dossier de diffusion de mogen.toml : "
                      "Word et PDF officiels et copie figée du document, en lecture seule."),
    )
    diffuser.add_argument("fichier", help=_("chemin du document .mogen"))
    diffuser.set_defaults(fonction=_commande_diffuser)

    pack = commandes.add_parser(
        "pack", help=_("vérifier, exporter ou importer un pack"),
        description=_("Gestion des packs (modèle Word + structure)."))
    actions_pack = pack.add_subparsers(title=_("actions"), metavar=_("ACTION"))
    pack.set_defaults(fonction=lambda _o: (pack.print_help(), CODE_ERREUR_UTILISATION)[1])

    pack_verifier = actions_pack.add_parser("verifier", help=_("contrôler un pack"))
    pack_verifier.add_argument("dossier", nargs="?",
                               help=_("dossier du pack (défaut : pack de mogen.toml)"))
    pack_verifier.set_defaults(fonction=_commande_pack_verifier)

    pack_exporter = actions_pack.add_parser("exporter", help=_("écrire un pack dans un .zip"))
    pack_exporter.add_argument("dossier", help=_("dossier du pack"))
    pack_exporter.add_argument("archive", help=_("fichier .zip à créer"))
    pack_exporter.set_defaults(fonction=_commande_pack_exporter)

    pack_importer = actions_pack.add_parser(
        "importer", help=_("installer un pack depuis un .zip dans le dossier des packs"))
    pack_importer.add_argument("archive", help=_("fichier .zip"))
    pack_importer.add_argument("--nom", help=_("nom du pack installé (défaut : nom de l'archive)"))
    pack_importer.add_argument("--remplacer", action="store_true",
                               help=_("remplacer un pack existant du même nom"))
    pack_importer.set_defaults(fonction=_commande_pack_importer)

    bibliotheque = commandes.add_parser(
        "bibliotheque", help=_("lister, actualiser la bibliothèque des documents ; numérotation"),
        description=_("Bibliothèque des documents (dossier [bibliotheque] de mogen.toml)."))
    actions_bibliotheque = bibliotheque.add_subparsers(title=_("actions"), metavar=_("ACTION"))
    bibliotheque.set_defaults(
        fonction=lambda _o: (bibliotheque.print_help(), CODE_ERREUR_UTILISATION)[1])
    bibliotheque_lister = actions_bibliotheque.add_parser(
        "lister", help=_("lister les documents de l'index"))
    bibliotheque_lister.add_argument("texte", nargs="*",
                                     help=_("mots à chercher (référence, titre, dossier)"))
    bibliotheque_lister.set_defaults(fonction=_commande_bibliotheque_lister)
    bibliotheque_actualiser = actions_bibliotheque.add_parser(
        "actualiser", help=_("reparcourir le dossier et mettre l'index à jour"))
    bibliotheque_actualiser.set_defaults(fonction=_commande_bibliotheque_actualiser)
    bibliotheque_importer = actions_bibliotheque.add_parser(
        "importer", help=_("importer les documents existants (Word, PDF) de dossiers_existants"))
    bibliotheque_importer.set_defaults(fonction=_commande_bibliotheque_importer)
    bibliotheque_numerotation = actions_bibliotheque.add_parser(
        "numerotation", help=_("voir, activer ou désactiver la numérotation automatique"))
    bibliotheque_numerotation.add_argument("etat", nargs="?", choices=("oui", "non"),
                                           help=_("oui = activer, non = désactiver"))
    bibliotheque_numerotation.set_defaults(fonction=_commande_bibliotheque_numerotation)
    return analyseur


def _option_pack(sous_commande: argparse.ArgumentParser) -> None:
    """Ajoute l'option --pack commune à verifier et generer."""
    sous_commande.add_argument(
        "--pack", metavar=_("DOSSIER"),
        help=_("dossier d'un pack à utiliser à la place de celui du document (défaut : clé « "
               "pack: » du document, sinon pack de mogen.toml)"))


@dataclass
class SourceCli:
    """Document à traiter par une commande, une fois l'archive extraite.

    Attributs :
        yaml           : fichier YAML à lire (``document.yaml`` extrait, ou
                         l'ancien ``.mogen.yaml`` lui-même).
        nom            : nom à afficher (nom du fichier donné par l'utilisateur).
        dossier_sortie : dossier du Word par défaut : celui de l'archive ;
                         ``None`` pour un ancien document (dossier du document).
        archive        : fichier ``.mogen``, ou ``None`` pour un ancien document.
    """

    yaml: Path
    nom: str
    dossier_sortie: Path | None = None
    archive: Path | None = None

    def diagnostics(self, diagnostics: Diagnostics) -> Diagnostics:
        """Diagnostics à afficher : « document.yaml » devient le nom de l'archive."""
        if self.archive is None:
            return diagnostics
        return archive.nommer_diagnostics(diagnostics, self.archive)


@contextlib.contextmanager
def _ouvrir_source(fichier: str):
    """Prépare le document d'une commande (``with _ouvrir_source(...) as source``).

    Un ``.mogen`` est extrait dans un dossier temporaire, supprimé à la sortie
    du ``with`` ; les erreurs bloquantes levées pendant le ``with`` voient
    leurs positions renommées (« document.yaml » → nom de l'archive). Tout
    autre fichier est lu tel quel (ancien ``.mogen.yaml``, lecture seule).

    Exceptions :
        ErreurSaisie : archive introuvable, illisible ou incomplète.
    """
    chemin = Path(fichier)
    if not archive.est_archive(chemin):
        yield SourceCli(yaml=chemin, nom=chemin.name)
        return
    with tempfile.TemporaryDirectory(prefix="mogen-") as temporaire:
        yaml = archive.extraire(chemin, Path(temporaire))
        source = SourceCli(yaml=yaml, nom=chemin.name, dossier_sortie=chemin.absolute().parent,
                           archive=chemin)
        try:
            yield source
        except ErreurMogen as erreur:
            # Même type d'erreur (code de sortie inchangé), positions renommées.
            raise type(erreur)(source.diagnostics(erreur.diagnostics)) from None


def _verifier_avec_pack(options: argparse.Namespace, chemin: Path):
    """Lit et valide le fichier avec son pack.

    Pack utilisé : celui de --pack s'il est donné, sinon celui de la clé
    « pack: » du document, sinon le pack par défaut de mogen.toml (D35).
    Un pack de document introuvable devient une erreur du document.

    Paramètres :
        options : options de la ligne de commande (--pack).
        chemin  : fichier YAML à lire (``SourceCli.yaml``).

    Retour :
        (``ResultatLecture``, ``Pack`` ou ``None`` si le pack est introuvable).

    Exceptions :
        ErreurConfiguration : mogen.toml, pack --pack ou pack par défaut
        inutilisable (code de sortie 2).
    """
    catalogue = CataloguePacks.depuis_configuration(charger_configuration())
    pack_force = charger_pack(Path(options.pack)) if getattr(options, "pack", None) else None
    return verifier_fichier_avec_pack(chemin, catalogue, pack_force)


def _controler_dans_bibliotheque(resultat, source: SourceCli) -> None:
    """Ajoute aux diagnostics les contrôles qui demandent la bibliothèque de
    mogen.toml : la référence du document (D48, seulement pour un ``.mogen``
    rangé dans la bibliothèque) et les documents cités par ``[[doc:…]]``
    (D50, avertissement s'ils sont introuvables).

    Diagnostics remis dans l'ordre des lignes, comme ceux du validateur.
    """
    dossier = charger_configuration().dossier_bibliotheque
    if dossier is None:
        return
    bibliotheque = Bibliotheque(dossier)
    fichier = source.archive or source.yaml
    supplement = Diagnostics(bibliotheque.controler_references_documents(resultat.document,
                                                                         fichier))
    if source.archive is not None:
        supplement.etendre(bibliotheque.controler_reference(resultat.document, source.archive))
    if supplement:
        tous = list(resultat.diagnostics) + list(supplement)
        tous.sort(key=lambda d: (d.position.ligne or 0, d.position.colonne or 0))
        resultat.diagnostics = Diagnostics(tous)


# ---------------------------------------------------------------------------
# Commande « verifier »
# ---------------------------------------------------------------------------

def _commande_verifier(options: argparse.Namespace) -> int:
    """Lit et valide le fichier, affiche diagnostics, aperçu éventuel et bilan."""
    with _ouvrir_source(options.fichier) as source:
        resultat, _pack = _verifier_avec_pack(options, source.yaml)
        _controler_dans_bibliotheque(resultat, source)
    diagnostics = source.diagnostics(resultat.diagnostics)

    if diagnostics:
        print(diagnostics)
        print()
    if options.detail:
        print(apercu_document(resultat.document))
        print()

    print(_bilan(source.nom, diagnostics))
    return CODE_ERREURS_DOCUMENT if diagnostics.contient_erreurs else CODE_OK


# ---------------------------------------------------------------------------
# Commande « generer »
# ---------------------------------------------------------------------------

def _rendu_docx():
    """Importe ``rendu_docx`` ; message clair si python-docx/docxtpl manquent."""
    try:
        from . import rendu_docx
    except ImportError as erreur:
        raise ErreurConfiguration(
            _("bibliothèque manquante pour Word ({module}) : lancez installer_dependances.bat.").format(
                module=erreur.name)) from erreur
    return rendu_docx


def _commande_generer(options: argparse.Namespace) -> int:
    """Vérifie le fichier puis écrit le document Word ; affiche les avertissements."""
    rendu_docx = _rendu_docx()
    # Le rendu a lieu dans le ``with`` : les images d'un .mogen sont lues
    # dans le dossier temporaire, supprimé à la sortie.
    with _ouvrir_source(options.fichier) as source:
        resultat, pack = _verifier_avec_pack(options, source.yaml)
        _controler_dans_bibliotheque(resultat, source)
        diagnostics = source.diagnostics(resultat.diagnostics)
        if diagnostics.contient_erreurs:
            # Le document contient des erreurs (ou son pack est introuvable) :
            # on les liste toutes, puis on dit clairement que rien n'a été produit.
            print(diagnostics)
            print()
            print(_("Génération refusée : {bilan}").format(bilan=_bilan(source.nom, diagnostics)))
            return CODE_ERREURS_DOCUMENT
        document = resultat.document
        chemin = (Path(options.sortie) if options.sortie
                  else rendu_docx.chemin_sortie_par_defaut(document, source.dossier_sortie))
        # Moteur PDF lu avant le rendu : un réglage faux est signalé sans
        # avoir produit un Word pour rien.
        convertisseur = _convertisseur() if options.pdf else None
        # Révision non diffusée : filigrane « BROUILLON » (D63).
        brouillon = _est_brouillon(document)
        try:
            rendu_docx.generer_docx(document, pack, chemin, brouillon=brouillon)
        except ErreurSaisie as erreur:  # image illisible découverte au rendu
            print(source.diagnostics(erreur.diagnostics))
            print()
            print(_("Génération refusée."))
            return CODE_ERREURS_DOCUMENT
    if diagnostics:
        print(diagnostics)
        print()
    mention = _(" — brouillon (révision non diffusée)") if brouillon else ""
    print(_("Document Word écrit : {chemin} (pack « {nom} »){mention}.").format(
              chemin=chemin, nom=pack.nom, mention=mention))
    if convertisseur is not None:
        from .conversion_pdf import convertir_en_pdf
        print(_("Conversion en PDF ({nom})…").format(nom=convertisseur.nom))
        pdf = convertir_en_pdf(chemin, None, convertisseur)
        print(_("PDF écrit : {pdf}").format(pdf=pdf))
    return CODE_OK


def _convertisseur():
    """Moteur PDF de mogen.toml (``conversion_pdf``).

    Exceptions :
        ErreurConfiguration : moteur mal réglé (code de sortie 2).
    """
    from .conversion_pdf import convertisseur_depuis_configuration
    return convertisseur_depuis_configuration(charger_configuration())


def _est_brouillon(document) -> bool:
    """Le Word généré est-il un brouillon (D63) ? Oui si la révision courante
    n'est pas diffusée dans le dossier de diffusion de mogen.toml (pas de
    dossier réglé : toujours brouillon)."""
    from . import diffusion
    try:
        dossier = charger_configuration().dossier_diffusion
    except ErreurConfiguration:
        dossier = None
    return diffusion.est_brouillon(dossier, document)


# ---------------------------------------------------------------------------
# Commande « diffuser »
# ---------------------------------------------------------------------------

def _commande_diffuser(options: argparse.Namespace) -> int:
    """Vérifie le document puis diffuse sa révision courante (D49)."""
    from . import diffusion
    _rendu_docx()  # message clair si python-docx manque, avant tout travail
    chemin = Path(options.fichier)
    if not archive.est_archive(chemin):
        # Un ancien .mogen.yaml n'a pas de copie figée possible : l'éditeur
        # le convertit d'abord (D44).
        raise ErreurSaisie(_("{fichier} : seul un document .mogen peut être diffusé ; ouvrez-le "
                             "dans l'éditeur pour le convertir.").format(fichier=chemin.name))
    configuration = charger_configuration()
    convertisseur = _convertisseur()
    with _ouvrir_source(options.fichier) as source:
        resultat, pack = _verifier_avec_pack(options, source.yaml)
        _controler_dans_bibliotheque(resultat, source)
        diagnostics = source.diagnostics(resultat.diagnostics)
        if diagnostics.contient_erreurs:
            print(diagnostics)
            print()
            print(_("Diffusion refusée : {bilan}").format(bilan=_bilan(source.nom, diagnostics)))
            return CODE_ERREURS_DOCUMENT
        if diagnostics:
            print(diagnostics)
            print()
        meta = resultat.document.metadonnees
        print(_("Diffusion de la révision {revision} de {reference} (PDF : {nom})…").format(
                  revision=meta.revision, reference=meta.reference, nom=convertisseur.nom))
        try:
            fichiers = diffusion.diffuser(resultat.document, chemin, pack,
                                          configuration.dossier_diffusion, convertisseur,
                                          diagnostics)
        except ErreurSaisie as erreur:
            print(source.diagnostics(erreur.diagnostics))
            print()
            print(_("Diffusion refusée."))
            return CODE_ERREURS_DOCUMENT
    print(_("Révision diffusée dans {dossier} :").format(dossier=fichiers.dossier))
    for fichier in (fichiers.docx, fichiers.pdf, fichiers.mogen):
        print(f"  {fichier.name}")
    return CODE_OK


# ---------------------------------------------------------------------------
# Commandes « pack »
# ---------------------------------------------------------------------------

def _commande_pack_verifier(options: argparse.Namespace) -> int:
    """Contrôle un pack et affiche le bilan."""
    _rendu_docx()  # la vérification du modèle Word en a besoin
    dossier = (Path(options.dossier) if options.dossier
               else charger_configuration().chemin_pack_defaut)
    diagnostics = verifier_pack(dossier)
    if diagnostics:
        print(diagnostics)
        print()
    # Types de document du pack (D57), pour vérifier d'un coup d'œil que
    # chaque fichier structure-<nom>.yaml a bien été pris en compte.
    try:
        pack = charger_pack(dossier)
    except ErreurConfiguration:
        pack = None
    if pack is not None and len(pack.tous_les_types) > 1:
        print(_("Types de document :"))
        for numero, type_document in enumerate(pack.tous_les_types):
            defaut = _(" — par défaut") if numero == 0 else ""
            print(f"  {type_document.nom} « {type_document.structure.libelle} » "
                  f"({type_document.fichier}{defaut})")
    print(_bilan(_("pack « {nom} »").format(nom=dossier.name), diagnostics))
    return CODE_ERREUR_UTILISATION if diagnostics.contient_erreurs else CODE_OK


def _commande_pack_exporter(options: argparse.Namespace) -> int:
    noms = exporter_pack(Path(options.dossier), Path(options.archive))
    print(_("Pack exporté dans {archive} ({fichiers}).").format(
              archive=options.archive, fichiers=_pluriel(len(noms), "fichier")))
    return CODE_OK


def _commande_pack_importer(options: argparse.Namespace) -> int:
    dossier_packs = charger_configuration().dossier_packs
    destination = importer_pack(Path(options.archive), dossier_packs, options.nom,
                                options.remplacer)
    print(_("Pack installé : {destination}").format(destination=destination))
    print(_("Pour l'utiliser par défaut, indiquez son nom dans mogen.toml ([packs] defaut = "
            "\"{nom}\").").format(nom=destination.name))
    return CODE_OK


# ---------------------------------------------------------------------------
# Commandes « bibliotheque » (D47)
# ---------------------------------------------------------------------------

def _bibliotheque() -> Bibliotheque:
    """Bibliothèque de mogen.toml.

    Exceptions :
        ErreurConfiguration : aucune bibliothèque configurée (code de sortie 2).
    """
    configuration = charger_configuration()
    dossier = configuration.dossier_bibliotheque
    if dossier is None:
        raise ErreurConfiguration(
            _("aucune bibliothèque configurée : indiquez le dossier des documents dans "
              "mogen.toml, section [bibliotheque] (ex. dossier = 'D:\\ModesOperatoires')."))
    bibliotheque = Bibliotheque(dossier)
    bibliotheque.dossiers_existants = list(configuration.dossiers_existants)  # D65
    return bibliotheque


def _commande_bibliotheque_lister(options: argparse.Namespace) -> int:
    """Affiche les fiches de l'index (une ligne par document)."""
    bibliotheque = _bibliotheque()
    if bibliotheque.probleme:
        print(bibliotheque.probleme)
        return CODE_ERREUR_UTILISATION
    fiches = bibliotheque.rechercher(" ".join(options.texte))
    for fiche in fiches:
        etat = ("  [introuvable]" if not bibliotheque.existe(fiche)
                else "  [illisible]" if fiche.probleme else "")
        if fiche.est_existant:
            # Document existant hors MOGen (épouvantail, D65).
            etat += f"  [existant{' : ' + fiche.avertissement if fiche.avertissement else ''}]"
        print(f"{fiche.reference or '?':<12} {fiche.revision or '-':<4} "
              f"{fiche.date or '-':<10}  {fiche.titre}  ({fiche.chemin}){etat}")
    total = len(bibliotheque.fiches())
    print()
    if len(fiches) != total:
        print(_("{documents} sur {total} — {dossier}").format(
            documents=_pluriel(len(fiches), "document"), total=total,
            dossier=bibliotheque.dossier))
    else:
        print(f"{_pluriel(len(fiches), 'document')} — {bibliotheque.dossier}")
    return CODE_OK


def _commande_bibliotheque_actualiser(_options: argparse.Namespace) -> int:
    """Reparcourt le dossier, met l'index à jour et affiche le bilan."""
    bibliotheque = _bibliotheque()
    rapport = bibliotheque.actualiser()
    for chemin in rapport.illisibles:
        fiche = bibliotheque.fiche_de(bibliotheque.dossier / chemin)
        print(_("{chemin} : illisible — {probleme}").format(
                  chemin=chemin, probleme=fiche.probleme if fiche else '?'))
    print(_("Bibliothèque {dossier} : {resume}").format(
              dossier=bibliotheque.dossier, resume=rapport.resume()))
    return CODE_OK


def _commande_bibliotheque_importer(_options: argparse.Namespace) -> int:
    """Importe les documents existants hors MOGen (D65) et affiche le bilan."""
    from . import existants  # import local : ruamel.yaml seulement ici

    bibliotheque = _bibliotheque()
    rapport = existants.importer(bibliotheque, bibliotheque.dossiers_existants)
    for ligne in rapport.details():
        print(ligne)
    print(_("Import des documents existants : {resume}").format(resume=rapport.resume()))
    return CODE_OK


def _commande_bibliotheque_numerotation(options: argparse.Namespace) -> int:
    """Affiche ou change l'option de numérotation automatique (D48)."""
    bibliotheque = _bibliotheque()
    if options.etat is not None:
        rapport = bibliotheque.activer_numerotation(options.etat == "oui")
        if rapport is not None:
            print(_("Bibliothèque actualisée : {resume}").format(resume=rapport.resume()))
    if bibliotheque.probleme_options:
        print(bibliotheque.probleme_options)
    active = bibliotheque.options.numerotation_automatique
    print(_("Numérotation automatique : activée.") if active
          else _("Numérotation automatique : désactivée."))
    if active:
        prefixes = sorted(set(bibliotheque.options.compteurs)
                          | set(bibliotheque.plus_hauts_numeros()))
        for prefixe in prefixes:
            prochaine = bibliotheque.prochaine_reference(prefixe) or _("aucune (999 atteint)")
            print(_("  {prefixe:<10} prochaine référence : {prochaine}").format(
                      prefixe=prefixe, prochaine=prochaine))
    return CODE_OK


def _bilan(nom: str, diagnostics: Diagnostics) -> str:
    """Phrase de synthèse affichée en fin de vérification."""
    nb_erreurs = len(diagnostics.erreurs)
    nb_avertissements = len(diagnostics.avertissements)
    if not diagnostics:
        return _("{nom} : aucun problème détecté.").format(nom=nom)
    return _("{nom} : {erreurs}, {avertissements}.").format(
        nom=nom, erreurs=_pluriel(nb_erreurs, "erreur"),
        avertissements=_pluriel(nb_avertissements, "avertissement"))


def _pluriel(nombre: int, mot: str) -> str:
    """« 0 erreur », « 1 erreur », « 2 erreurs » (règle du français : singulier
    pour 0 et 1 ; les autres langues suivent leur fichier de traduction, D72).

    Paramètres :
        nombre : quantité.
        mot    : « fichier », « document », « erreur » ou « avertissement » (clé
                 interne, non affichée : chaque forme est écrite en entier ci-dessous
                 pour que l'outil d'extraction trouve les textes).
    """
    formes = {
        "fichier": lambda: ngettext("{n} fichier", "{n} fichiers", nombre),
        "document": lambda: ngettext("{n} document", "{n} documents", nombre),
        "erreur": lambda: ngettext("{n} erreur", "{n} erreurs", nombre),
        "avertissement": lambda: ngettext("{n} avertissement", "{n} avertissements", nombre),
    }
    return formes[mot]().format(n=nombre)


# ---------------------------------------------------------------------------
# Aperçu du document (option --detail)
# ---------------------------------------------------------------------------

def apercu_document(document: Document) -> str:
    """Représentation texte du document tel que compris par MOGen.

    Sert à vérifier la lecture : structure, numéros d'étapes, et découpage
    de chaque bloc en segments mis en forme et références.

    Paramètres :
        document : document à décrire.

    Retour :
        Texte sur plusieurs lignes.
    """
    lignes: list[str] = [_("=== Pack : {pack} ===").format(pack=document.pack or _("(par défaut)")),
                         _("=== Métadonnées ===")]
    for cle, valeur in document.metadonnees.valeurs.items():
        lignes.append(f"  {cle} : {valeur}")

    lignes.append(_("=== Historique ==="))
    for revision in document.historique:
        lignes.append(f"  {revision.indice} | {revision.date or '?'} | "
                      f"{revision.auteur} | {revision.objet}")

    lignes.append(_("=== Sections ==="))
    for section in document.sections:
        titre = section.titre or _("(titre par défaut du pack)")
        lignes.append(f"  [{section.identifiant}] {titre}")
        lignes.extend(_apercu_blocs(section.blocs))

    lignes.append(_("=== Étapes ==="))
    numeros = document.numeros()
    for element in document.operatoire:
        if isinstance(element, Groupe):
            # Groupe (chapitre…, D37) : le nom du niveau dépend du pack.
            retrait = "  " * element.niveau
            lignes.append(_("{retrait}§ groupe {numeros} (niveau {niveau}) : {titre}").format(
                              retrait=retrait, numeros=numeros[id(element)], niveau=element.niveau, titre=element.titre))
            lignes.extend(_apercu_blocs(element.blocs))
            continue
        lignes.append(f"  {numeros[id(element)]}. [{element.identifiant}] {element.titre}")
        lignes.extend(_apercu_blocs(element.blocs))
        if element.disposition_figures:
            lignes.append(_("       disposition des figures : {disposition_figures}").format(
                              disposition_figures=element.disposition_figures))
        for figure in element.figures:
            lignes.append(_("       figure : {fichier} — « {titre} »").format(
                              fichier=figure.fichier, titre=figure.titre))
    return "\n".join(lignes)


def _apercu_blocs(blocs: list[Bloc]) -> list[str]:
    """Une ligne par bloc : type puis éléments en ligne."""
    lignes = []
    for bloc in blocs:
        if bloc.schema is not None:  # schéma bloc (D68)
            titre = f" «{bloc.schema.titre}»" if bloc.schema.titre else ""
            nb_elements, nb_liaisons = len(bloc.schema.elements), len(bloc.schema.liaisons)
            elements = ngettext("{n} élément", "{n} éléments", nb_elements).format(n=nb_elements)
            liaisons = ngettext("{n} liaison", "{n} liaisons", nb_liaisons).format(n=nb_liaisons)
            lignes.append(_("       (schéma{titre}) {elements}, {liaisons}").format(
                              titre=titre, elements=elements, liaisons=liaisons))
            continue
        elements = " ".join(_apercu_element(e) for e in bloc.contenu)
        forme = _(", liste {liste}").format(liste=bloc.liste) if bloc.liste else ""
        lignes.append(f"       ({bloc.type_bloc}{forme}) {elements}")
    return lignes


def _apercu_element(element: Segment | Reference) -> str:
    """« «texte»[gras] » pour un segment, « →étape:x » pour une référence."""
    if isinstance(element, Reference):
        if element.est_externe:  # D50 : un document entier (« #… » : ancienne forme)
            cible = f"doc:{element.document}" + (f"#{element.etape}" if element.etape else "")
        else:
            cible = f"étape:{element.etape}"
        return f"→{cible}{_apercu_styles(element.styles)}"
    texte = element.texte.replace("\n", "⏎")
    couleur = f"[{element.couleur}]" if element.couleur else ""
    return f"«{texte}»{_apercu_styles(element.styles)}{couleur}"


def _apercu_styles(styles: frozenset[Style]) -> str:
    """« [gras+italique] », ou rien si aucun style (ordre fixe, lisible)."""
    if not styles:
        return ""
    noms = [s.value for s in Style if s in styles]
    return "[" + "+".join(noms) + "]"
