"""
langue.py — Langue de l'interface graphique (traductions Qt, D72).

Rôle du module
--------------
Mettre en service, au démarrage de l'éditeur, les traductions de
l'interface :

- les textes de **MOGen** (menus, boutons, messages des fenêtres), écrits en
  français dans le code et marqués ``self.tr("…")`` ou
  ``QCoreApplication.translate("Contexte", "…")`` ; leur traduction est dans
  ``mogen/traductions/<code>/interface.qm`` (compilé depuis
  ``interface.ts``, que l'on remplit dans Qt Linguist) ;
- les textes **de Qt lui-même** (boutons OK / Annuler / Oui / Non des boîtes
  standard, boîtes de choix de fichier, menus contextuels des champs de
  texte), traduits par les fichiers ``qtbase_<code>.qm`` fournis avec
  PySide6 ;
- les messages du **cœur** affichés dans l'interface (diagnostics…), par
  ``traduction.installer`` (gettext), pour que tout soit dans la même langue.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``, appelée une seule fois par ``gui.application.main``,
juste après la création de l'application Qt et **avant** toute fenêtre (les
textes sont traduits au moment où chaque fenêtre est construite). La langue
est choisie par ``traduction.resoudre_langue`` (règle D72) depuis le réglage
``langue`` de ``mogen.toml``.

Conventions
-----------
- Le français est la langue source : en français, aucun fichier de MOGen
  n'est chargé ; seul ``qtbase_fr.qm`` l'est, pour franciser les boutons
  standard de Qt (sinon en anglais, langue d'origine de Qt).
- En anglais, rien n'est chargé pour Qt (déjà en anglais) ; seul
  ``interface.qm`` de MOGen l'est.
- Un fichier absent ou illisible n'est pas une erreur : les textes
  concernés restent dans la langue source (français pour MOGen, anglais
  pour Qt). Le test ``tests/test_traductions.py`` vérifie que les fichiers
  livrés sont complets et à jour.
- Les traducteurs chargés sont gardés dans l'attribut ``traducteurs_mogen``
  de l'application : Qt ne les garde pas lui-même, et un traducteur détruit
  par Python cesserait de traduire.
- Changer de langue en cours de route n'est pas prévu (D72) : il faudrait
  reconstruire tous les textes des fenêtres. Le choix des Préférences prend
  effet au prochain démarrage.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

from .. import traduction

#: Nom des fichiers de traduction de l'interface, dans le dossier de chaque
#: langue (``mogen/traductions/<code>/interface.ts`` et ``.qm``).
NOM_FICHIER_INTERFACE = "interface"

#: Fichiers de Qt (fournis avec PySide6) chargés pour une langue autre que
#: l'anglais. « qtbase » couvre les boîtes et boutons standard utilisés par
#: MOGen (QtWidgets, QtGui) ; les autres modules de Qt ne servent pas ici.
PREFIXES_QT = ("qtbase",)


def chemin_interface(langue: str, dossier: Path | None = None) -> Path:
    """Fichier compilé ``interface.qm`` des textes de MOGen pour une langue.

    Paramètres :
        langue  : code de langue (« en »).
        dossier : dossier des traductions ; défaut :
                  ``traduction.DOSSIER_TRADUCTIONS``.
    """
    dossier = Path(dossier) if dossier is not None else traduction.DOSSIER_TRADUCTIONS
    return dossier / langue / f"{NOM_FICHIER_INTERFACE}.qm"


def installer_langue(application: QCoreApplication, langue: str,
                     dossier: Path | None = None) -> list[str]:
    """Met en service une langue pour toute l'interface (et pour le cœur).

    Paramètres :
        application : l'application Qt (déjà créée).
        langue      : code de langue (« fr », « en »…), résultat de
                      ``traduction.resoudre_langue``.
        dossier     : dossier des traductions de MOGen ; défaut :
                      ``traduction.DOSSIER_TRADUCTIONS`` (les tests en donnent
                      un autre).

    Retour :
        Les fichiers effectivement chargés (pour les tests et le
        dépannage) ; liste vide si aucun n'a été trouvé.

    Un appel remplace les traductions installées par un appel précédent
    (utile aux tests ; l'éditeur ne l'appelle qu'une fois).
    """
    desinstaller_langue(application)
    charges: list[str] = []
    traducteurs: list[QTranslator] = []

    # 1. Textes de Qt lui-même : rien à faire en anglais (langue d'origine).
    if langue != "en":
        dossier_qt = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        for prefixe in PREFIXES_QT:
            traducteur = QTranslator(application)
            if traducteur.load(f"{prefixe}_{langue}", dossier_qt):
                application.installTranslator(traducteur)
                traducteurs.append(traducteur)
                charges.append(f"{prefixe}_{langue}.qm")

    # 2. Textes de MOGen : rien à faire en français (langue source).
    if langue != traduction.LANGUE_SOURCE:
        fichier = chemin_interface(langue, dossier)
        traducteur = QTranslator(application)
        if fichier.is_file() and traducteur.load(str(fichier)):
            application.installTranslator(traducteur)
            traducteurs.append(traducteur)
            charges.append(str(fichier))

    # 3. Messages du cœur (gettext), affichés eux aussi dans les fenêtres.
    traduction.installer(langue, dossier)

    # Gardés en vie avec l'application (voir l'en-tête).
    application.traducteurs_mogen = traducteurs
    return charges


def desinstaller_langue(application: QCoreApplication) -> None:
    """Retire les traductions installées par ``installer_langue`` (retour au
    français pour MOGen et le cœur, à l'anglais pour les textes de Qt)."""
    for traducteur in getattr(application, "traducteurs_mogen", []):
        application.removeTranslator(traducteur)
    application.traducteurs_mogen = []
    traduction.installer(traduction.LANGUE_SOURCE)
