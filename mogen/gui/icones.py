"""
icones.py — Icônes de l'interface (jeu Lucide) et logo de MOGen.

Rôle du module
--------------
Fournir des ``QIcon`` à partir des fichiers SVG du dossier ``gui/icones``
(D70) :

- ``icone(nom, role)`` : icône d'interface désignée par un **nom MOGen**
  (« nouveau », « supprimer », « chapitre »…), traduit en fichier Lucide par
  ``FICHIERS`` ;
- ``logo()`` : logo de l'application (fenêtre, barre des tâches, À propos) ;
- ``pastille(role)`` : disque plein de couleur (état « Diffusée » /
  « Brouillon » des documents, D71) ;
- ``icone(nom, role, marque=…)`` : icône portant une **pastille de
  diagnostic** en bas à droite (lignes de l'arbre qui ont une erreur ou un
  avertissement, D71).

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``, utilisé par les fenêtres et panneaux. Lit les
couleurs du thème affiché dans ``apparence.teintes_courantes()``. Ne dépend
que de PySide6 (QtSvg, inclus dans PySide6-Essentials) : rien à installer.

Conventions
-----------
- Les SVG Lucide (licence ISC, ``icones/LICENCE-lucide.txt``) sont dessinés
  au trait avec la couleur ``currentColor`` ; MOGen la remplace par la
  couleur du **rôle** de l'icône au moment de la dessiner :
    * « normal » : trait des icônes ordinaires (``Teintes.icone``) ;
    * « accent » : couleur d'identité (icônes de structure de l'arbre) ;
    * « blanc »  : sur un bouton principal (aplat de la couleur d'identité) ;
    * « erreur », « avertissement » : diagnostics.
  Un élément désactivé prend toujours ``Teintes.texte_desactive``.
- Seules les icônes utilisées sont copiées dans ``gui/icones`` (quelques
  dizaines de fichiers). Pour en ajouter une : copier le SVG depuis le
  paquet ``lucide-static`` (dossier ``icons``), puis ajouter son nom MOGen
  dans ``FICHIERS``.
- Une icône inconnue ou un fichier absent donne une icône **vide** (le
  bouton garde son texte) : jamais d'exception pour un détail d'apparence.

Choix non évidents
------------------
- **Couleur décidée au dessin, pas à la création** : un moteur d'icône
  (``QIconEngine``) relit le thème à chaque dessin. Changer de thème dans les
  Préférences recolore donc toutes les icônes déjà posées, sans les
  recréer.
- Rendu SVG mis en cache par couleur (un ``QSvgRenderer`` par fichier et par
  couleur) : un arbre de 50 lignes ne relit pas 50 fois le même fichier.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .apparence import teintes_courantes

#: Dossier des fichiers SVG (dans le paquet, donc livré avec MOGen).
DOSSIER_ICONES = Path(__file__).resolve().parent / "icones"

#: Fichier du logo (dessin propre à MOGen, couleurs fixes).
FICHIER_LOGO = DOSSIER_ICONES / "mogen.svg"

#: Nom MOGen → fichier Lucide (sans « .svg »). Les noms disent **à quoi sert**
#: l'icône, pour qu'un changement de dessin se fasse ici seulement.
FICHIERS = {
    # Fichier
    "nouveau": "file-plus",
    "ouvrir": "folder-open",
    "convertir": "file-input",
    "enregistrer": "save",
    "recharger": "rotate-ccw",
    "fermer": "x",
    "quitter": "log-out",
    "word": "file-text",
    "pdf": "file-down",
    "diffuser": "send",
    "preferences": "settings",
    "bibliotheque": "library",
    "a_propos": "info",
    # Édition
    "annuler": "undo-2",
    "retablir": "redo-2",
    "ajouter": "plus",
    "ajouter_groupe": "folder-plus",
    "ajouter_section": "list-plus",
    "dupliquer": "copy",
    "supprimer": "trash-2",
    "retirer": "x",
    "monter": "arrow-up",
    "descendre": "arrow-down",
    # Bibliothèque
    "actualiser": "refresh-cw",
    "options": "sliders-horizontal",
    "importer": "download",
    "rechercher": "search",
    # Blocs, figures, schémas
    "schema": "workflow",
    "ajouter_images": "image-plus",
    "coller": "clipboard-paste",
    "modifier": "pencil",
    "retoucher": "crop",
    "remplacer": "replace",
    "liste_puces": "list",
    "liste_numeros": "list-ordered",
    "references": "link-2",
    # Arbre du document
    "metadonnees": "info",
    "historique": "history",
    "sections": "layers",
    "section": "file-text",
    "etapes": "list-ordered",
    "introduction": "align-left",
    "chapitre": "book-open",
    "etape": "circle-dot",
    # Diagnostics
    "erreur": "circle-x",
    "avertissement": "triangle-alert",
    "replie": "chevron-right",
    "deplie": "chevron-down",
    # Outils des éditeurs de schéma et de retouche
    "outil_selection": "mouse-pointer-2",
    "outil_rectangle": "square",
    "outil_arrondi": "rectangle-horizontal",
    "outil_losange": "diamond",
    "outil_cercle": "circle",
    "outil_texte": "type",
    "outil_liaison": "move-right",
    "outil_fleche": "move-up-right",
    "outil_trait": "minus",
    "outil_recadrer": "crop",
    "tourner_gauche": "rotate-ccw-square",
    "tourner_droite": "rotate-cw-square",
    "image_entiere": "maximize",
}

#: Rôles admis (voir l'en-tête) ; un rôle inconnu est traité comme « normal ».
#: « succes » et « neutre » : pastilles d'état des documents (D71).
ROLES = ("normal", "accent", "blanc", "erreur", "avertissement", "succes", "neutre")
#: Marques possibles d'une icône (pastille de diagnostic, D71).
MARQUES = ("erreur", "avertissement")


def couleur_du_role(role: str, actif: bool = True) -> str:
    """Couleur (#rrggbb) du trait d'une icône pour le thème affiché.

    Paramètres :
        role  : voir ``ROLES``.
        actif : faux pour un élément désactivé (couleur atténuée).
    """
    teintes = teintes_courantes()
    if not actif:
        return teintes.texte_desactive
    return {"accent": teintes.accent_vif, "blanc": "#ffffff", "erreur": teintes.erreur,
            "avertissement": teintes.avertissement, "succes": teintes.succes,
            "neutre": teintes.neutre}.get(role, teintes.icone)


def _dessiner_disque(peintre: QPainter, carre: QRectF, couleur: str,
                     anneau: str | None = None) -> None:
    """Disque plein dans ``carre`` ; ``anneau`` : liseré qui le détache du dessin
    placé dessous (couleur du fond des listes)."""
    peintre.save()
    peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
    if anneau:
        peintre.setPen(QPen(QColor(anneau), max(1.0, carre.width() * 0.18)))
    else:
        peintre.setPen(Qt.PenStyle.NoPen)
    peintre.setBrush(QColor(couleur))
    peintre.drawEllipse(carre)
    peintre.restore()


@lru_cache(maxsize=None)
def _texte_svg(fichier: str) -> str:
    """Contenu d'un fichier SVG du dossier des icônes ('' s'il est absent)."""
    try:
        return (DOSSIER_ICONES / f"{fichier}.svg").read_text(encoding="utf-8")
    except OSError:
        return ""


@lru_cache(maxsize=None)
def _rendu(fichier: str, couleur: str) -> QSvgRenderer | None:
    """Moteur de rendu d'une icône dans une couleur (mis en cache)."""
    texte = _texte_svg(fichier)
    if not texte:
        return None
    rendu = QSvgRenderer(QByteArray(texte.replace("currentColor", couleur).encode("utf-8")))
    return rendu if rendu.isValid() else None


class _MoteurIcone(QIconEngine):
    """Moteur d'icône : dessine le SVG dans la couleur du rôle, au moment du dessin.

    Voir l'en-tête du module (« couleur décidée au dessin »).
    """

    def __init__(self, fichier: str | None, role: str, marque: str | None = None) -> None:
        """Paramètres :
            fichier : fichier Lucide sans « .svg » ; ``None`` = pas de dessin
                      (pastille seule, voir ``pastille``).
            role    : couleur du trait (``ROLES``) ; pour une pastille seule,
                      couleur du disque.
            marque  : « erreur » / « avertissement » : pastille de diagnostic
                      en bas à droite (D71) ; ``None`` : aucune.
        """
        super().__init__()
        self._fichier = fichier
        self._role = role
        self._marque = marque

    def paint(self, peintre: QPainter, rectangle: QRect, mode: QIcon.Mode,
              etat: QIcon.State) -> None:  # noqa: D401 (nom imposé par Qt)
        """Dessine l'icône dans ``rectangle`` (carré centré, proportions gardées)."""
        actif = mode != QIcon.Mode.Disabled
        cote = min(rectangle.width(), rectangle.height())
        carre = QRectF(rectangle.x() + (rectangle.width() - cote) / 2,
                       rectangle.y() + (rectangle.height() - cote) / 2, cote, cote)
        if self._fichier is None:
            # Pastille seule : disque centré, un peu plus petit que l'icône
            # (même encombrement visuel qu'une icône au trait).
            marge = cote * 0.22
            _dessiner_disque(peintre, carre.adjusted(marge, marge, -marge, -marge),
                             couleur_du_role(self._role, actif))
            return
        rendu = _rendu(self._fichier, couleur_du_role(self._role, actif))
        if rendu is None:
            return
        peintre.save()
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        rendu.render(peintre, carre)
        peintre.restore()
        if self._marque in MARQUES:
            # Pastille de diagnostic (D71) : 45 % du côté, coin bas-droit,
            # liseré de la couleur du fond pour rester lisible sur le trait.
            taille = cote * 0.45
            coin = QRectF(carre.right() - taille, carre.bottom() - taille, taille, taille)
            _dessiner_disque(peintre, coin, couleur_du_role(self._marque, True),
                             teintes_courantes().base)

    def pixmap(self, taille: QSize, mode: QIcon.Mode, etat: QIcon.State) -> QPixmap:
        """Image de l'icône à la taille demandée (pixels physiques)."""
        image = QPixmap(taille)
        image.fill(Qt.GlobalColor.transparent)
        peintre = QPainter(image)
        self.paint(peintre, QRect(QPoint(0, 0), taille), mode, etat)
        peintre.end()
        return image

    def scaledPixmap(self, taille: QSize, mode: QIcon.Mode, etat: QIcon.State,
                     echelle: float) -> QPixmap:  # noqa: N802 (nom imposé par Qt)
        """Image nette sur un écran à mise à l'échelle (125 %, 150 %…)."""
        physique = QSize(max(1, round(taille.width() * echelle)),
                         max(1, round(taille.height() * echelle)))
        image = self.pixmap(physique, mode, etat)
        image.setDevicePixelRatio(echelle)
        return image

    def clone(self) -> QIconEngine:
        """Copie du moteur (exigée par Qt quand une icône est copiée)."""
        return _MoteurIcone(self._fichier, self._role, self._marque)

    def key(self) -> str:
        """Identifiant du type de moteur (diagnostic Qt)."""
        return "mogen-lucide"


def icone(nom: str, role: str = "normal", marque: str | None = None) -> QIcon:
    """Icône d'interface désignée par son nom MOGen.

    Paramètres :
        nom    : clé de ``FICHIERS`` (ex. « nouveau », « chapitre »).
        role   : voir ``ROLES`` (couleur du trait).
        marque : « erreur » ou « avertissement » : pastille de diagnostic en
                 bas à droite (D71) ; ``None`` ou valeur inconnue : aucune.

    Retour :
        ``QIcon`` qui suit le thème ; icône vide si le nom est inconnu ou le
        fichier absent (le bouton garde alors son texte seul).
    """
    fichier = FICHIERS.get(nom)
    if fichier is None or not _texte_svg(fichier):
        return QIcon()
    return QIcon(_MoteurIcone(fichier, role if role in ROLES else "normal",
                              marque if marque in MARQUES else None))


def pastille(role: str) -> QIcon:
    """Disque plein de la couleur d'un rôle (« succes », « neutre »…), qui suit le thème.

    Sert aux états « Diffusée » / « Brouillon » (D71) : une couleur seule ne
    suffit pas à porter le sens (daltonisme) ; elle accompagne toujours un
    texte.
    """
    return QIcon(_MoteurIcone(None, role if role in ROLES else "normal"))


def logo() -> QIcon:
    """Logo de MOGen (fenêtres, barre des tâches) ; icône vide si le fichier manque."""
    if not FICHIER_LOGO.is_file():
        return QIcon()
    return QIcon(str(FICHIER_LOGO))


def poser(bouton, nom: str, role: str = "normal", taille: int = 16,
          icone_seule: bool = False) -> None:
    """Pose une icône sur un bouton (QPushButton ou QToolButton).

    Paramètres :
        bouton      : bouton à habiller ; son texte n'est pas modifié.
        nom, role   : voir ``icone``.
        taille      : côté de l'icône en pixels logiques.
        icone_seule : pour un QToolButton, n'affiche que l'icône (le texte
                      reste celui du bouton : lecteurs d'écran, tests) ; une
                      infobulle doit alors expliquer le bouton.
    """
    bouton.setIcon(icone(nom, role))
    bouton.setIconSize(QSize(taille, taille))
    if icone_seule and hasattr(bouton, "setToolButtonStyle"):
        bouton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
