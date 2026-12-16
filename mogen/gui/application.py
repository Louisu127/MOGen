"""
application.py — Démarrage de l'interface graphique de MOGen.

Rôle du module
--------------
Créer l'application Qt, la fenêtre principale, ouvrir les fichiers
passés en argument (un onglet chacun), et afficher toute erreur imprévue dans une boîte de
dialogue (l'interface est lancée sans console, voir ``mogen_gui.bat``).

Au démarrage (D45) : les dossiers de travail abandonnés sans travail à
récupérer sont supprimés (``archive.nettoyer``), puis la récupération est
proposée pour chaque travail non enregistré laissé par un arrêt brutal.

La bibliothèque des documents (D47) est celle de ``mogen.toml`` ; son index
est seulement lu au démarrage (le dossier n'est pas parcouru).

Le logo de MOGen (D70) est posé sur l'application, et MOGen se déclare à
Windows comme application distincte de Python (barre des tâches).

L'apparence (thème clair / sombre / système, taille du texte : D56) est
celle de ``mogen.toml``, section ``[interface]`` ; elle est appliquée
**avant** la création de la fenêtre, pour que tout soit dessiné d'emblée
avec les bonnes couleurs et la bonne taille de texte.

La langue (D72, réglage ``langue`` de la même section) est mise en service
**en tout premier**, juste après la création de l'application Qt : même le
message d'un ``mogen.toml`` invalide doit être dans la bonne langue. Un
``mogen.toml`` illisible donne la langue automatique (``config.reglage_langue``).

Place dans l'architecture
-------------------------
Point d'entrée de ``mogen.gui``, appelé par ``mogen/gui/__main__.py``.

Conventions
-----------
- Les erreurs de saisie ne passent jamais par ici : elles deviennent des
  diagnostics affichés dans la fenêtre. Seul un **bug** de MOGen arrive au
  gestionnaire d'exceptions ; il affiche alors le détail technique, à
  transmettre pour correction.
- Textes traduits (D72) : fonctions hors classe Qt, donc
  ``QCoreApplication.translate("Application", "…")`` (contexte
  « Application » dans le fichier de traduction), avec des champs nommés
  remplis par ``.format`` après traduction.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import archive, traduction
from ..bibliotheque import Bibliotheque
from ..config import DOSSIER_PRINCIPAL, Configuration, charger_configuration, reglage_langue
from ..erreurs import ErreurConfiguration
from ..pack import CataloguePacks
from .apparence import appliquer_apparence
from .icones import logo
from .langue import installer_langue
from .fenetre_principale import DOSSIER_TRAVAIL, FenetrePrincipale
from .recents import NOM_FICHIER, FichiersRecents


#: Identifiant d'application pour la barre des tâches de Windows (D70).
ID_APPLICATION_WINDOWS = "MOGen.Editeur"


def declarer_application_windows() -> None:
    """Sous Windows, donne à MOGen sa propre entrée dans la barre des tâches.

    Sans cet appel, l'interface lancée par ``pythonw.exe`` est regroupée avec
    Python et affiche **l'icône de Python** au lieu du logo de MOGen. L'appel
    ne touche ni au registre ni au système (réglage du seul processus
    courant) : aucun droit administrateur n'est nécessaire. Sans effet hors
    Windows, ou si l'appel échoue (le logo reste alors celui de Python dans
    la barre des tâches, rien d'autre ne change).
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APPLICATION_WINDOWS)
    except (AttributeError, OSError):
        pass


def _afficher_bug(type_exc, valeur, trace) -> None:
    """Gestionnaire des exceptions imprévues : boîte de dialogue + console.

    Sans lui, une exception dans un événement Qt serait invisible quand
    l'interface est lancée sans console (pythonw.exe).
    """
    detail = "".join(traceback.format_exception(type_exc, valeur, trace))
    if sys.stderr is not None:  # None sous pythonw.exe
        sys.stderr.write(detail)
    boite = QMessageBox(QMessageBox.Icon.Critical,
                        QCoreApplication.translate("Application", "MOGen — erreur interne"),
                        QCoreApplication.translate(
                            "Application",
                            "Une erreur imprévue s'est produite (bug de MOGen).\n"
                            "Le détail ci-dessous permet de la corriger."))
    boite.setDetailedText(detail)
    boite.exec()


def charger_catalogue() -> CataloguePacks | None:
    """Catalogue des packs (mogen.toml), avec un message si quelque chose ne va pas.

    - mogen.toml invalide : ``None`` (règles par défaut, pas de génération) ;
    - pack par défaut absent ou invalide : catalogue retourné quand même
      (les documents qui nomment un autre pack restent utilisables) ; les
      documents sans pack afficheront l'erreur dans leurs diagnostics.
    """
    try:
        catalogue = CataloguePacks.depuis_configuration(charger_configuration())
    except ErreurConfiguration as erreur:
        QMessageBox.warning(
            None, QCoreApplication.translate("Application", "MOGen — configuration invalide"),
            QCoreApplication.translate(
                "Application",
                "mogen.toml n'a pas pu être lu :\n\n{diagnostics}\n\n"
                "L'édition reste possible avec les règles par défaut ; la génération du "
                "document Word est indisponible.").format(diagnostics=erreur.diagnostics))
        return None
    try:
        catalogue.pack_defaut_charge()
    except ErreurConfiguration as erreur:
        QMessageBox.warning(
            None, QCoreApplication.translate(
                "Application", "MOGen — pack par défaut introuvable ou invalide"),
            QCoreApplication.translate(
                "Application",
                "Le pack par défaut « {pack} » n'a pas pu être chargé :\n\n"
                "{diagnostics}\n\n"
                "Les documents sans pack indiqué ne pourront pas être générés tant que "
                "mogen.toml ou le pack ne sont pas corrigés.").format(
                    pack=catalogue.pack_defaut, diagnostics=erreur.diagnostics))
    return catalogue


def charger_bibliotheque() -> Bibliotheque | None:
    """Bibliothèque de ``mogen.toml`` (D47), ou ``None`` s'il n'y en a pas.

    Sans message : une configuration invalide est déjà signalée par
    ``charger_catalogue`` ; un dossier introuvable est expliqué dans le volet
    « Bibliothèque » (``Bibliotheque.probleme``), sans bloquer le démarrage.
    """
    try:
        configuration = charger_configuration()
    except ErreurConfiguration:
        return None
    if configuration.dossier_bibliotheque is None:
        return None
    bibliotheque = Bibliotheque(configuration.dossier_bibliotheque)
    # Dossiers des documents existants à importer (D65).
    bibliotheque.dossiers_existants = list(configuration.dossiers_existants)
    return bibliotheque


def charger_reglages() -> Configuration | None:
    """Réglages du poste (moteur PDF, dossier de diffusion, apparence : D49, D52, D56).

    Sans message : une configuration invalide est déjà signalée par
    ``charger_catalogue`` ; la fenêtre prend alors les valeurs par défaut
    (PDF par Word, diffusion indisponible, thème du système).
    """
    try:
        return charger_configuration()
    except ErreurConfiguration:
        return None


#: Extensions de lanceurs : un argument qui en porte une n'est jamais un
#: document. Un convertisseur « .bat → .exe » transmet parfois le chemin de
#: l'exécutable lui-même au script (mogen.exe apparaissait alors comme un
#: onglet en erreur) ; un raccourci Windows peut faire de même.
EXTENSIONS_LANCEURS = {".exe", ".bat", ".cmd", ".com", ".lnk"}


def fichiers_a_ouvrir(arguments: list[str]) -> list[Path]:
    """Arguments de la ligne de commande qui désignent des documents à ouvrir.

    Sont écartés : les arguments vides, les lanceurs (``EXTENSIONS_LANCEURS``)
    et les dossiers, sauf un dossier d'ancien document (``*.mogen.yaml`` à sa
    racine), qui sera converti (D44). Tout le reste est gardé, même un
    fichier absent : son ouverture affichera « fichier introuvable », ce qui
    signale une faute de frappe au lieu de l'ignorer en silence. Un même
    fichier n'est gardé qu'une fois.

    Paramètres :
        arguments : arguments sans le nom du programme.

    Retour :
        Chemins à ouvrir, dans l'ordre reçu.
    """
    fichiers: list[Path] = []
    for argument in arguments:
        texte = argument.strip().strip('"')
        if not texte:
            continue
        chemin = Path(texte)
        if chemin.suffix.lower() in EXTENSIONS_LANCEURS:
            continue
        if chemin.is_dir() and not archive.est_ancien_document(chemin):
            continue
        if chemin not in fichiers:
            fichiers.append(chemin)
    return fichiers


def main(arguments: list[str] | None = None) -> int:
    """Lance l'interface graphique.

    Paramètres :
        arguments : arguments de la ligne de commande sans le nom du
                    programme : documents .mogen à ouvrir (ou anciens
                    documents à convertir), un onglet par fichier (voir ``fichiers_a_ouvrir``).
                    ``None`` = ``sys.argv[1:]``.

    Retour :
        Code de sortie de l'application Qt.
    """
    if arguments is None:
        arguments = sys.argv[1:]

    declarer_application_windows()  # avant toute fenêtre (barre des tâches)
    application = QApplication.instance() or QApplication([sys.argv[0]])
    application.setApplicationName("MOGen")
    # Logo de MOGen (D70) : fenêtres, boîtes de dialogue, barre des tâches.
    application.setWindowIcon(logo())
    sys.excepthook = _afficher_bug

    # Langue (D72) en tout premier : chaque fenêtre traduit ses textes au
    # moment où elle est construite.
    installer_langue(application, traduction.resoudre_langue(reglage_langue()))

    # Apparence (D56) avant toute fenêtre, y compris les boîtes de message
    # de charger_catalogue.
    reglages = charger_reglages()
    if reglages is not None:
        appliquer_apparence(application, reglages.theme, reglages.taille_texte)

    # Fichiers récents (D40) : dans le dossier principal de MOGen (portable,
    # pas de base de registre).
    recents = FichiersRecents(DOSSIER_PRINCIPAL / NOM_FICHIER)
    # Dossiers de travail (D45) : dans le dossier principal (portable). Ceux
    # d'un MOGen arrêté sans rien à récupérer sont supprimés ; les autres
    # sont proposés à la récupération, document par document.
    archive.nettoyer(DOSSIER_TRAVAIL)
    fenetre = FenetrePrincipale(catalogue=charger_catalogue(), recents=recents,
                                racine_travail=DOSSIER_TRAVAIL,
                                bibliotheque=charger_bibliotheque(),
                                configuration=reglages)
    fenetre.show()
    fenetre.recuperer_sessions()
    # Un onglet par fichier (plusieurs fichiers glissés sur mogen_gui.bat ou
    # sur mogen.exe) ; le chemin du lanceur lui-même est écarté.
    for chemin in fichiers_a_ouvrir(arguments):
        fenetre.ouvrir(chemin)
    return application.exec()
