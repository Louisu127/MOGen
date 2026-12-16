"""
apparence.py — Identité visuelle de MOGen : thème (clair, sombre, système),
couleurs, feuille de style et taille du texte de l'éditeur.

Rôle du module
--------------
Appliquer à toute l'application Qt les réglages d'apparence de
``mogen.toml``, section ``[interface]`` (D56) :

- ``theme`` : « systeme » (couleurs du système), « clair » ou « sombre » ;
- ``taille_texte`` : taille du texte en points, 0 = taille du système.

et l'**identité visuelle propre à MOGen** (D70) : couleur d'identité
sarcelle, palette claire et sombre, feuille de style commune (boutons,
onglets, arbre, champs, barres). Ces couleurs ne concernent que l'éditeur :
aucune ne va dans le Word, dont la charte vient du pack.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Appelé au démarrage (``application.main``) et par
la boîte des préférences (aperçu immédiat, puis rétablissement si
l'utilisateur annule). Ne dépend que de PySide6 et de ``config`` (noms des
thèmes). ``icones.py`` lit ici les teintes du thème affiché
(``teintes_courantes``) pour colorer les icônes au moment de les dessiner.

Conventions
-----------
- Toutes les couleurs de l'interface sont réunies dans deux objets
  ``Teintes`` (``TEINTES_CLAIR``, ``TEINTES_SOMBRE``) : un changement de
  couleur se fait **ici seulement**. La feuille de style
  (``feuille_de_style``) et la palette Qt en sont déduites.
- Une couleur d'identité unique, ``COULEUR_IDENTITE`` (sarcelle #0E7C86),
  choisie par l'auteur parmi trois propositions (sarcelle, bleu acier, indigo)
  sur captures du prototype. Elle se distingue du bleu des liens et des
  références, et des rouge / orange des blocs de sécurité.
- Un bouton « principal » (action la plus attendue d'un écran : « Nouveau
  document… ») se signale par la propriété Qt ``principal`` à ``True`` :
  ``marquer_principal(bouton)``. La feuille de style le remplit de la
  couleur d'identité.

Choix non évidents
------------------
- **Style « Fusion » dans les deux thèmes** (D70, auparavant en sombre
  seulement, D56). Les styles natifs de Windows (« windowsvista ») ignorent
  la palette et une grande partie de la feuille de style (arrondis, onglets,
  couleur de sélection) : le rendu varierait d'un poste à l'autre et ne
  ressemblerait pas aux captures de contrôle. Fusion, fourni avec Qt, dessine
  tout à partir de la palette et de la feuille de style.
- **Listes déroulantes et compteurs non habillés** par la feuille de style :
  dès qu'une feuille de style touche leur cadre, Qt cesse de dessiner leur
  flèche (il faudrait des images de flèche par thème). Fusion les dessine
  déjà en accord avec la palette.
- Qt ≥ 6.8 sait aussi imposer le **schéma de couleurs** clair ou sombre aux
  éléments dessinés par le système (barre de titre, boîtes de dialogue
  natives) : ``styleHints().setColorScheme``. Utilisé quand il existe, sans
  être indispensable (PySide6-Essentials ≥ 6.8 est requis, D21, mais un
  poste plus ancien ne doit pas planter pour autant).
- Les **couleurs fixes** de l'éditeur (pastilles de référence, bandeaux de
  couleur des types de blocs, textes gris posés par ``setStyleSheet`` sur un
  widget) restent les mêmes dans les deux thèmes : elles posent à la fois
  leur fond et leur texte, ou sont des tons moyens lisibles sur fond clair
  comme sombre. Une feuille de style posée sur un widget l'emporte sur la
  feuille de l'application : les cartes de blocs gardent donc leur bandeau.
- La police d'origine est mémorisée au **premier appel** : on peut ensuite
  passer d'un thème à l'autre autant de fois qu'on veut et revenir
  exactement à la taille de départ.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory, QWidget

from ..config import THEMES

#: Style Qt des deux thèmes (dessiné entièrement à partir de la palette, D70).
STYLE_INTERFACE = "Fusion"
#: Ancien nom (thème sombre seul, D56), gardé pour le code qui le cite.
STYLE_SOMBRE = STYLE_INTERFACE

#: Couleur d'identité de MOGen (sarcelle), choisie par l'auteur (D70).
COULEUR_IDENTITE = "#0e7c86"

#: Dossier des SVG Lucide (le même que celui de ``icones.py``, qui importe ce
#: module : il ne peut donc pas servir ici).
DOSSIER_ICONES = Path(__file__).resolve().parent / "icones"
#: Dossier des copies colorées des icônes citées par la feuille de style
#: (dossier temporaire de l'utilisateur : toujours inscriptible, sans droits).
DOSSIER_IMAGES_STYLE = Path(tempfile.gettempdir()) / "mogen_icones"


@dataclass(frozen=True)
class Teintes:
    """Couleurs de l'interface pour un thème (codes #rrggbb).

    Attributs :
        fond             : fond des fenêtres et des zones sans contenu.
        base             : fond des champs, listes, arbre, cartes.
        base_alternee    : fond d'une ligne sur deux dans les tableaux.
        bord             : filets et cadres.
        texte            : texte courant.
        texte_secondaire : textes d'aide, en-têtes de colonnes.
        texte_desactive  : texte et icônes d'un élément désactivé.
        icone            : trait des icônes ordinaires.
        accent           : couleur d'identité, en aplat (bouton principal,
                           sélection de texte, filet de l'onglet actif).
        accent_survol    : aplat d'un bouton principal survolé.
        accent_vif       : couleur d'identité posée sur le fond (icônes de
                           structure, titre de l'accueil) ; plus claire en
                           sombre pour rester lisible.
        selection        : fond d'une ligne choisie dans l'arbre ou une liste
                           (texte courant par-dessus, pas de texte blanc).
        survol           : fond d'un bouton ou d'une ligne survolés.
        erreur           : icône d'erreur (diagnostics).
        avertissement    : icône d'avertissement (diagnostics).
        succes           : pastille « Diffusée » (D71).
        neutre           : pastille « Brouillon » (D71).
    """

    fond: str
    base: str
    base_alternee: str
    bord: str
    texte: str
    texte_secondaire: str
    texte_desactive: str
    icone: str
    accent: str
    accent_survol: str
    accent_vif: str
    selection: str
    survol: str
    erreur: str
    avertissement: str
    succes: str
    neutre: str


#: Thème clair : fond gris très léger, champs blancs, sarcelle en accent.
TEINTES_CLAIR = Teintes(
    fond="#f4f5f7", base="#ffffff", base_alternee="#f8f9fb", bord="#d3d8df",
    texte="#1f2328", texte_secondaire="#6b7280", texte_desactive="#9aa0a8",
    icone="#4b5563", accent=COULEUR_IDENTITE, accent_survol="#0b6a73",
    accent_vif=COULEUR_IDENTITE, selection="#d6ecee", survol="#ecf5f6",
    erreur="#c62828", avertissement="#d97706", succes="#15803d", neutre="#9aa0a8")

#: Thème sombre : gris foncés de D56 (contraste du texte ≥ 7:1), sarcelle en
#: accent ; ``accent_vif`` éclairci pour les icônes posées sur fond sombre.
TEINTES_SOMBRE = Teintes(
    fond="#2b2d31", base="#1e1f22", base_alternee="#2b2d31", bord="#3e4046",
    texte="#e6e6e6", texte_secondaire="#9aa0a8", texte_desactive="#7a7d85",
    icone="#c4c7cc", accent=COULEUR_IDENTITE, accent_survol="#11929d",
    accent_vif="#3fb8c1", selection="#0f4a50", survol="#26393c",
    erreur="#ef5350", avertissement="#f0a020", succes="#4caf50", neutre="#7a7d85")

#: Style et police de l'application avant le premier réglage (voir en-tête).
_etat_origine: dict = {}
#: Thème réellement affiché (« clair » ou « sombre ») : lu par ``icones.py``.
_theme_affiche: dict = {"theme": "clair"}


def teintes_du_theme(theme: str) -> Teintes:
    """Teintes d'un thème affiché (« sombre » ; toute autre valeur = clair)."""
    return TEINTES_SOMBRE if theme == "sombre" else TEINTES_CLAIR


def teintes_courantes() -> Teintes:
    """Teintes du thème affiché en ce moment (dernier ``appliquer_apparence``).

    Avant tout appel (tests qui créent des widgets sans passer par
    ``application.main``) : thème clair.
    """
    return teintes_du_theme(_theme_affiche["theme"])


def _palette(teintes: Teintes) -> QPalette:
    """Palette Qt déduite des teintes d'un thème.

    Texte sélectionné dans les champs : blanc sur l'accent (contraste 4,8:1).
    """
    palette = QPalette()
    couleurs = {
        QPalette.ColorRole.Window: teintes.fond,
        QPalette.ColorRole.WindowText: teintes.texte,
        QPalette.ColorRole.Base: teintes.base,
        QPalette.ColorRole.AlternateBase: teintes.base_alternee,
        QPalette.ColorRole.ToolTipBase: teintes.base,
        QPalette.ColorRole.ToolTipText: teintes.texte,
        QPalette.ColorRole.PlaceholderText: teintes.texte_desactive,
        QPalette.ColorRole.Text: teintes.texte,
        QPalette.ColorRole.Button: teintes.base,
        QPalette.ColorRole.ButtonText: teintes.texte,
        QPalette.ColorRole.BrightText: "#ff6b6b",
        QPalette.ColorRole.Link: teintes.accent_vif,
        QPalette.ColorRole.LinkVisited: teintes.accent_vif,
        QPalette.ColorRole.Highlight: teintes.accent,
        QPalette.ColorRole.HighlightedText: "#ffffff",
    }
    if teintes is TEINTES_SOMBRE:
        # Reliefs de Fusion (cadres, poignées) : tons de D56.
        couleurs.update({
            QPalette.ColorRole.Light: "#4a4d54",
            QPalette.ColorRole.Midlight: "#3e4046",
            QPalette.ColorRole.Mid: "#2f3136",
            QPalette.ColorRole.Dark: "#1a1b1e",
            QPalette.ColorRole.Shadow: "#000000",
            QPalette.ColorRole.Button: "#35373c",
            QPalette.ColorRole.ToolTipBase: "#3a3c42",
        })
    for role, couleur in couleurs.items():
        palette.setColor(role, QColor(couleur))
    # Éléments désactivés : texte atténué, mais lisible.
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(teintes.texte_desactive))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight,
                     QColor(teintes.bord))
    return palette


def palette_claire() -> QPalette:
    """Palette du thème clair (D70)."""
    return _palette(TEINTES_CLAIR)


def palette_sombre() -> QPalette:
    """Palette du thème sombre (gris foncé, texte clair, accent sarcelle).

    Couleurs choisies pour un contraste suffisant du texte (≥ 7:1 sur les
    fonds) et des textes désactivés encore lisibles.
    """
    return _palette(TEINTES_SOMBRE)


def image_pour_style(fichier: str, couleur: str) -> str:
    """Chemin d'une copie colorée d'une icône Lucide, pour ``url(…)`` d'une feuille de style.

    Une feuille de style Qt ne peut citer qu'un **fichier** image, et le
    moteur SVG de Qt ne sait pas remplacer ``currentColor`` par une couleur
    choisie : on écrit donc, une fois par couleur, une copie du SVG où cette
    couleur est inscrite (``DOSSIER_IMAGES_STYLE``).

    Paramètres :
        fichier : nom du fichier Lucide, sans « .svg » (ex. « x »).
        couleur : #rrggbb.

    Retour :
        Chemin avec des « / » (accepté par Qt sous Windows), ou "" si l'icône
        manque ou si la copie n'a pas pu être écrite : la règle qui l'emploie
        est alors omise, Qt garde son dessin par défaut.
    """
    cible = DOSSIER_IMAGES_STYLE / f"{fichier}_{couleur.lstrip('#')}.svg"
    try:
        if not cible.is_file():
            texte = (DOSSIER_ICONES / f"{fichier}.svg").read_text(encoding="utf-8")
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(texte.replace("currentColor", couleur), encoding="utf-8")
    except OSError:
        return ""
    return cible.as_posix()


def feuille_de_style(teintes: Teintes) -> str:
    """Feuille de style Qt de l'application pour un thème.

    Ne fixe aucune taille de police (réglage ``taille_texte``) ni de largeur
    de widget : seulement couleurs, filets, arrondis et marges intérieures.
    Les listes déroulantes et compteurs ne sont pas habillés (voir l'en-tête).
    """
    t = teintes
    # Croix de fermeture des onglets : celle de Fusion est un carré rouge
    # vif, peu lisible et hors charte ; remplacée par la croix Lucide.
    croix = image_pour_style("x", t.icone)
    regle_croix = (f"QTabBar::close-button {{ image: url({croix}); subcontrol-position: right;"
                   f" margin: 2px; border-radius: 3px; }}\n"
                   f"QTabBar::close-button:hover {{ background: {t.selection}; }}\n"
                   if croix else "")
    return regle_croix + f"""
QMainWindow, QDialog {{ background: {t.fond}; }}
QLabel#titreAccueil {{ color: {t.accent_vif}; }}
QLabel#titreSection {{ color: {t.texte}; }}
CarteRecent {{ background: {t.base}; border: 1px solid {t.bord}; border-radius: 8px; }}
CarteRecent:hover {{ border-color: {t.accent}; background: {t.survol}; }}
CarteRecent:focus {{ border: 2px solid {t.accent}; }}
CarteRecent:disabled {{ background: {t.fond}; }}
CarteRecent QLabel {{ background: transparent; }}
CarteRecent QLabel#referenceCarte {{ color: {t.accent_vif}; }}
QToolButton#compteurDiagnostics {{ padding: 1px 6px; font-weight: 600; }}
QToolButton#titreDiagnostics {{ font-weight: 600; padding: 2px 4px; }}
QToolTip {{ background: {t.base}; color: {t.texte}; border: 1px solid {t.bord};
            padding: 4px; }}

QMenuBar {{ background: {t.base}; border-bottom: 1px solid {t.bord}; padding: 2px 4px; }}
QMenuBar::item {{ padding: 4px 10px; border-radius: 4px; background: transparent; }}
QMenuBar::item:selected {{ background: {t.survol}; }}
QMenu {{ background: {t.base}; border: 1px solid {t.bord}; padding: 4px; }}
QMenu::item {{ padding: 5px 24px 5px 8px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t.selection}; color: {t.texte}; }}
QMenu::item:disabled {{ color: {t.texte_desactive}; }}
QMenu::separator {{ height: 1px; background: {t.bord}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 6px; }}

QPushButton {{ background: {t.base}; color: {t.texte}; border: 1px solid {t.bord};
               border-radius: 5px; padding: 5px 12px; }}
QPushButton:hover {{ border-color: {t.accent}; background: {t.survol}; }}
QPushButton:pressed {{ background: {t.selection}; }}
QPushButton:focus {{ border-color: {t.accent}; }}
QPushButton:disabled {{ color: {t.texte_desactive}; background: {t.fond};
                        border-color: {t.bord}; }}
QPushButton[principal="true"] {{ background: {t.accent}; color: #ffffff;
                                 border: 1px solid {t.accent_survol}; font-weight: 600; }}
QPushButton[principal="true"]:hover {{ background: {t.accent_survol}; }}
QPushButton[principal="true"]:disabled {{ background: {t.bord}; color: {t.texte_desactive}; }}
QPushButton::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: right center;
                               right: 6px; }}

QToolButton {{ border: 1px solid transparent; border-radius: 4px; padding: 3px 5px;
               background: transparent; color: {t.texte}; }}
QToolButton:hover {{ background: {t.survol}; border-color: {t.bord}; }}
QToolButton:pressed {{ background: {t.selection}; }}
QToolButton:checked {{ background: {t.selection}; border-color: {t.accent}; }}
QToolButton:disabled {{ color: {t.texte_desactive}; }}
QToolButton[popupMode="1"] {{ padding-right: 16px; }}
QToolButton::menu-button {{ border: none; width: 14px; }}

QLineEdit, QPlainTextEdit, QTextEdit {{ background: {t.base}; color: {t.texte};
        border: 1px solid {t.bord}; border-radius: 4px; padding: 3px 5px;
        selection-background-color: {t.accent}; selection-color: #ffffff; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {t.accent}; }}
QLineEdit:disabled {{ color: {t.texte_desactive}; background: {t.fond}; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {t.bord}; }}
QTabBar::tab {{ background: transparent; color: {t.texte_secondaire}; border: none;
                border-bottom: 3px solid transparent; padding: 7px 12px; margin-right: 2px; }}
QTabBar::tab:selected {{ color: {t.texte}; border-bottom-color: {t.accent}; }}
QTabBar::tab:hover:!selected {{ background: {t.survol}; }}

QTreeView, QTreeWidget, QListView, QListWidget, QTableView, QTableWidget {{
        background: {t.base}; alternate-background-color: {t.base_alternee};
        color: {t.texte}; border: 1px solid {t.bord}; border-radius: 6px; outline: none; }}
QTreeView::item, QListView::item {{ padding: 3px 2px; }}
QTreeView::item:hover, QListView::item:hover {{ background: {t.survol}; }}
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {{
        background: {t.selection}; color: {t.texte}; }}
QHeaderView::section {{ background: {t.fond}; color: {t.texte_secondaire}; border: none;
        border-bottom: 1px solid {t.bord}; border-right: 1px solid {t.bord};
        padding: 5px 6px; font-weight: 600; }}
QTableCornerButton::section {{ background: {t.fond}; border: none; }}

QToolBar {{ background: transparent; border: none; spacing: 2px; padding: 2px; }}
QStatusBar {{ background: {t.base}; border-top: 1px solid {t.bord};
              color: {t.texte_secondaire}; }}
QStatusBar QLabel {{ color: {t.texte_secondaire}; padding: 0 4px; }}
QSplitter::handle {{ background: {t.fond}; }}
QSplitter::handle:hover {{ background: {t.selection}; }}
QGroupBox {{ border: 1px solid {t.bord}; border-radius: 6px; margin-top: 10px;
             padding-top: 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px;
                    color: {t.texte_secondaire}; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {t.bord}; border-radius: 4px; min-height: 28px;
                               margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t.bord}; border-radius: 4px; min-width: 28px;
                                 margin: 2px; }}
QScrollBar::handle:hover {{ background: {t.texte_desactive}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def marquer_principal(bouton: QWidget) -> None:
    """Signale le bouton principal d'un écran (aplat de la couleur d'identité).

    La feuille de style lit la propriété ``principal`` ; Qt ne relit les
    propriétés qu'au « polissage » du widget, d'où ``unpolish`` / ``polish``
    pour un bouton déjà affiché.
    """
    bouton.setProperty("principal", True)
    bouton.style().unpolish(bouton)
    bouton.style().polish(bouton)


def style_de_base(application: QApplication) -> str:
    """Nom du style Qt qui dessine l'interface (« fusion » après ``appliquer_apparence``).

    ``application.style().name()`` ne suffit pas : quand une feuille de style
    est posée sur l'application, Qt place devant le style choisi un style
    interne (« QStyleSheetStyle ») dont le nom est vide.
    """
    if application.style().metaObject().className() == "QStyleSheetStyle":
        return _theme_affiche.get("style", "")
    return application.style().name()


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
    """Applique thème, identité visuelle et taille du texte à toute l'application.

    Paramètres :
        application  : application Qt.
        theme        : « systeme », « clair » ou « sombre » (``config.THEMES`` ;
                       valeur inconnue traitée comme « systeme »).
        taille_texte : taille en points ; 0 = taille d'origine (système).

    Retour :
        Thème réellement affiché (« clair » ou « sombre »).
    """
    if not _etat_origine:
        _etat_origine["police"] = QFont(application.font())
    if theme not in THEMES:
        theme = "systeme"

    effectif = theme_effectif(application, theme)
    if theme == "sombre":
        _imposer_schema(application, Qt.ColorScheme.Dark)
    elif theme == "clair":
        _imposer_schema(application, Qt.ColorScheme.Light)
    teintes = teintes_du_theme(effectif)
    _theme_affiche["theme"] = effectif
    # Style créé ici pour retenir son nom : une fois une feuille de style
    # posée, application.style() est un style interne sans nom (style_de_base).
    style = QStyleFactory.create(STYLE_INTERFACE)
    if style is not None:
        _theme_affiche["style"] = style.name()
        application.setStyle(style)
    application.setPalette(_palette(teintes))
    # Feuille de style posée après la palette : un widget repolissé par
    # setStyleSheet relit aussi la palette, et les icônes (icones.py), qui
    # lisent teintes_courantes() en se dessinant, prennent la bonne couleur.
    application.setStyleSheet(feuille_de_style(teintes))

    police = QFont(_etat_origine["police"])
    if taille_texte:
        police.setPointSize(int(taille_texte))
    application.setFont(police)
    return effectif
