"""
apparence.py — Thème (clair, sombre, système) et taille du texte de l'éditeur.

Rôle du module
--------------
Appliquer à toute l'application Qt les réglages d'apparence de
``mogen.toml``, section ``[interface]`` (D56) :

- ``theme`` : « systeme » (couleurs du système), « clair » ou « sombre » ;
- ``taille_texte`` : taille du texte en points, 0 = taille du système.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Appelé au démarrage (``application.main``) et par
la boîte des préférences (aperçu immédiat, puis rétablissement si
l'utilisateur annule). Ne dépend que de PySide6 et de ``config`` (noms des
thèmes).

Choix non évidents
------------------
- **Mode sombre = style « Fusion » + palette sombre.** Les styles natifs de
  Windows (« windowsvista ») ignorent la palette pour une partie des
  contrôles et resteraient clairs ; Fusion, fourni avec Qt, dessine tout à
  partir de la palette et donne le même rendu sur tous les postes. En mode
  clair, le style d'origine (natif) est rétabli.
- Qt ≥ 6.8 sait aussi imposer le **schéma de couleurs** clair ou sombre aux
  éléments dessinés par le système (barre de titre, boîtes de dialogue
  natives) : ``styleHints().setColorScheme``. Utilisé quand il existe, sans
  être indispensable (PySide6-Essentials ≥ 6.8 est requis, D21, mais un
  poste plus ancien ne doit pas planter pour autant).
- Les **couleurs fixes** de l'éditeur (pastilles de référence, bandeaux de
  couleur des types de blocs, textes gris) restent les mêmes dans les deux
  thèmes : elles posent à la fois leur fond et leur texte, ou sont des tons
  moyens lisibles sur fond clair comme sombre. Aucune ne va dans le Word.
- Le style et la police d'origine sont mémorisés au **premier appel** : on
  peut ensuite passer d'un thème à l'autre autant de fois qu'on veut et
  revenir exactement à l'état de départ.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from ..config import THEMES

#: Style Qt du thème sombre (dessiné entièrement à partir de la palette).
STYLE_SOMBRE = "Fusion"

#: Style et police de l'application avant le premier réglage (voir en-tête).
_etat_origine: dict = {}


def palette_sombre() -> QPalette:
    """Palette du thème sombre (gris foncé, texte clair, sélection bleue).

    Couleurs choisies pour un contraste suffisant du texte (≥ 7:1 sur les
    fonds) et des textes désactivés encore lisibles.
    """
    palette = QPalette()
    couleurs = {
        QPalette.ColorRole.Window: "#2b2d31",
        QPalette.ColorRole.WindowText: "#e6e6e6",
        QPalette.ColorRole.Base: "#1e1f22",
        QPalette.ColorRole.AlternateBase: "#2b2d31",
        QPalette.ColorRole.ToolTipBase: "#3a3c42",
        QPalette.ColorRole.ToolTipText: "#e6e6e6",
        QPalette.ColorRole.PlaceholderText: "#8a8f98",
        QPalette.ColorRole.Text: "#e6e6e6",
        QPalette.ColorRole.Button: "#35373c",
        QPalette.ColorRole.ButtonText: "#e6e6e6",
        QPalette.ColorRole.BrightText: "#ff6b6b",
        QPalette.ColorRole.Link: "#6cb4ff",
        QPalette.ColorRole.LinkVisited: "#b49cff",
        QPalette.ColorRole.Highlight: "#2f6fb5",
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.Light: "#4a4d54",
        QPalette.ColorRole.Midlight: "#3e4046",
        QPalette.ColorRole.Mid: "#2f3136",
        QPalette.ColorRole.Dark: "#1a1b1e",
        QPalette.ColorRole.Shadow: "#000000",
    }
    for role, couleur in couleurs.items():
        palette.setColor(role, QColor(couleur))
    # Éléments désactivés : texte atténué, mais lisible.
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#7a7d85"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,
                     QColor("#3e4046"))
    return palette


def systeme_en_sombre(application: QApplication) -> bool:
    """Vrai si le système est réglé en mode sombre (Windows : « Mode d'application
    par défaut : sombre »). Faux si Qt ne sait pas le dire."""
    try:
        return application.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # Qt < 6.5
        return False


def theme_effectif(application: QApplication, theme: str) -> str:
    """« clair » ou « sombre » : thème réellement affiché pour un réglage.

    Paramètres :
        theme : réglage (``config.THEMES``) ; « systeme » suit le système.
    """
    if theme == "systeme":
        # Schéma imposé par un appel précédent retiré d'abord : sinon Qt
        # répondrait par ce schéma au lieu de celui du système.
        _imposer_schema(application, None)
        return "sombre" if systeme_en_sombre(application) else "clair"
    return "sombre" if theme == "sombre" else "clair"


def _imposer_schema(application: QApplication, schema) -> None:
    """Impose (ou rend au système, ``None``) le schéma de couleurs, si Qt ≥ 6.8."""
    indications = application.styleHints()
    try:
        if schema is None:
            indications.unsetColorScheme()
        else:
            indications.setColorScheme(schema)
    except AttributeError:  # Qt < 6.8 : sans effet, le reste suffit
        pass


def appliquer_apparence(application: QApplication, theme: str = "systeme",
                        taille_texte: int = 0) -> str:
    """Applique thème et taille du texte à toute l'application.

    Paramètres :
        application  : application Qt.
        theme        : « systeme », « clair » ou « sombre » (``config.THEMES`` ;
                       valeur inconnue traitée comme « systeme »).
        taille_texte : taille en points ; 0 = taille d'origine (système).

    Retour :
        Thème réellement affiché (« clair » ou « sombre »).
    """
    if not _etat_origine:
        _etat_origine["style"] = application.style().name()
        _etat_origine["police"] = QFont(application.font())
    if theme not in THEMES:
        theme = "systeme"

    effectif = theme_effectif(application, theme)
    if effectif == "sombre":
        if theme == "sombre":
            _imposer_schema(application, Qt.ColorScheme.Dark)
        application.setStyle(STYLE_SOMBRE)
        application.setPalette(palette_sombre())
    else:
        if theme == "clair":
            _imposer_schema(application, Qt.ColorScheme.Light)
        application.setStyle(_etat_origine["style"])
        application.setPalette(application.style().standardPalette())

    police = QFont(_etat_origine["police"])
    if taille_texte:
        police.setPointSize(int(taille_texte))
    application.setFont(police)
    return effectif
