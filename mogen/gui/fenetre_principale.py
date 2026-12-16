"""
fenetre_principale.py — Fenêtre principale de l'éditeur MOGen : les onglets.

Rôle du module
--------------
Contenir les documents ouverts, **un onglet par fichier** (D29), et porter
les menus, raccourcis et la barre d'état, qui agissent toujours sur
l'onglet courant :

    ┌ menus Fichier / Édition / Aide ─────────────────────────────────┐
    │ [PRO-012] [PRO-013 *] [PRO-099]                                 │
    │ ┌ onglet courant (onglet_document.OngletDocument) ────────────┐ │
    │ │ arbre | panneau de l'élément                                │ │
    │ │ diagnostics                                                 │ │
    │ └─────────────────────────────────────────────────────────────┘ │
    └ barre d'état (onglet courant) ──────────────────────────────────┘

Sans document ouvert, la fenêtre affiche une page d'accueil (D71) : en tête
« Nouveau » et « Ouvrir » ; à gauche (un tiers) la **bibliothèque** (D47,
D53 : recherche, filtre par préfixe, ouverture d'un double-clic, « Nouveau
document… » rangé dans la bibliothèque, colonne « État ») ; à droite (deux
tiers) les derniers fichiers ouverts (D40, ``recents``) en cartes :
référence, révision, titre, état « Diffusée » / « Brouillon », dossier.

Bibliothèque (D47) : quand des documents sont ouverts, un volet (« dock »,
masqué au départ) donne la même liste ; Fichier › Bibliothèque (Ctrl+Maj+B)
l'affiche ou le masque.

PDF et diffusion (D49, D52) : Fichier › Générer le PDF (Ctrl+Maj+G) produit
le Word puis le PDF à côté du ``.mogen`` ; Fichier › Diffuser la révision…
range la révision dans le dossier de diffusion (``diffusion``).

Préférences (D55) : Fichier › Préférences… (Ctrl+,) ouvre
``dialogue_preferences.DialoguePreferences`` (moteur PDF, dossiers,
apparence), qui écrit ``mogen.toml`` ; la fenêtre applique ensuite la
nouvelle configuration (``appliquer_configuration``).

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Toute la logique d'un document (lecture, édition,
annulation, enregistrement, diagnostics) est dans ``onglet_document`` ;
cette fenêtre ne fait que créer, choisir et fermer les onglets, et relayer
les actions vers l'onglet courant.

Conventions
-----------
- Un fichier n'est ouvert qu'une fois : le rouvrir affiche son onglet
  (comparaison par ``onglet_document.cle_fichier``). Un fichier ouvert dans
  une **autre** fenêtre de MOGen est refusé (verrou de la session, D45).
- Documents ``.mogen`` (D41) : la fenêtre ouvre la ``archive.Session`` du
  fichier (dossier de travail dans ``racine_travail``), propose la
  récupération si un travail non enregistré y a été laissé par un arrêt
  brutal, puis la confie à l'onglet.
- Ancien document (dossier avec ``*.mogen.yaml``, D44) : converti une fois
  pour toutes en ``<dossier>.mogen`` à côté du dossier, après confirmation ;
  le dossier part ensuite à la **corbeille** (``QFile.moveToTrash``) et le
  ``.mogen`` est ouvert.
- Fermer un onglet ou la fenêtre propose d'enregistrer chaque document
  modifié (Enregistrer / Ne pas enregistrer / Annuler).
- Packs (D35) : la fenêtre détient le catalogue des packs installés ; chaque
  onglet utilise le pack de son document. « Nouveau document » demande le
  pack (pack par défaut présélectionné) et l'écrit dans le fichier.
- Les actions sont uniques et partagées par tous les onglets (un seul
  raccourci par action, pas d'ambiguïté Qt) ; leur état (actif, libellé
  « Annuler : … ») suit l'onglet courant.
- Index de la bibliothèque (D47) : la fenêtre met à jour la fiche d'un
  document à son ouverture et à chaque enregistrement (signal
  ``OngletDocument.enregistre``), s'il est rangé dans la bibliothèque. Un
  échec d'écriture de l'index n'empêche jamais de travailler : simple
  message dans la barre d'état.
- Raccourci de la bibliothèque : Ctrl+Maj+B, car Ctrl+B est le gras dans les
  blocs.
- Diffusion (D49) : chaque onglet reçoit le dossier de diffusion ; une
  révision diffusée propose la révision suivante à la première
  modification (``OngletDocument.modifier``). Diffuser est refusé sans
  vérificateur et approbateur, avec des erreurs, ou pour une révision déjà
  diffusée (``diffusion.problemes_diffusion``).
- « Nouveau document… » depuis la bibliothèque (D53) : le dossier proposé est
  celui de la bibliothèque, un dossier hors d'elle est refusé, et la
  bibliothèque est actualisée après la création.
- Références (D48) : chaque onglet reçoit la bibliothèque (contrôle de la
  référence, refus d'enregistrer un doublon). « Nouveau document » refuse une
  référence déjà portée par un document de la bibliothèque, en le nommant ;
  avec la numérotation automatique (options de la bibliothèque), un préfixe
  seul (« PRO ») reçoit le numéro suivant de ce préfixe (« PRO013 »).
- Préférences (D55) : moteur PDF, délai, dossier de diffusion et apparence
  s'appliquent tout de suite (onglets ouverts compris) ; bibliothèque et
  pack par défaut au prochain démarrage (message dans la barre d'état).
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QFile, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QCursor, QDesktopServices, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyleOption,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, archive, conversion_pdf, diffusion, edition
from ..archive import Session
from ..bibliotheque import Bibliotheque, lire_fiche, prefixe_valide
from ..config import CHEMIN_CONFIGURATION, DOSSIER_PRINCIPAL, Configuration
from ..ecrivain import ecrire_fichier, nouvelle_source
from ..erreurs import Diagnostics, ErreurConfiguration, ErreurMogen, ErreurSaisie
from ..pack import CataloguePacks
from ..structure import STRUCTURE_PAR_DEFAUT, Structure
from .apparence import marquer_principal
from .dialogue_preferences import DialoguePreferences
from .icones import icone, logo, pastille, poser
from .onglet_document import OngletDocument, cle_fichier, texte_doublon_existant, types_de
from .panneau_bibliotheque import ROLES_ETATS, PanneauBibliotheque
from .panneaux import ChampTexte
from .recents import FichiersRecents

#: Dossier des exemples livrés avec MOGen (relatif à ce fichier, D16).
DOSSIER_EXEMPLES = Path(__file__).resolve().parent.parent.parent / "exemples"

#: Dossier des dossiers de travail des documents ouverts (D45), par défaut.
DOSSIER_TRAVAIL = DOSSIER_PRINCIPAL / "travail"

#: Filtre de la boîte « Ouvrir » : un ancien document (*.mogen.yaml) choisi
#: ici est converti (D44).
#: Marqué pour la traduction, traduit à l'affichage (D72).
FILTRE_DOCUMENTS = QT_TRANSLATE_NOOP(
    "fenetre_principale",
    "Documents MOGen (*.mogen);;Anciens documents à convertir (*.mogen.yaml);;"
    "Tous les fichiers (*)")


# ---------------------------------------------------------------------------
# Page d'accueil (aucun document ouvert)
# ---------------------------------------------------------------------------

class TexteElide(QLabel):
    """Étiquette d'une ligne, coupée par « … » si elle ne tient pas (D71).

    Le texte complet reste dans ``texte_complet`` et dans l'infobulle.
    """

    def __init__(self, texte: str = "") -> None:
        super().__init__()
        self.texte_complet = texte
        self.setToolTip(texte)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def resizeEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        """Recoupe le texte à la nouvelle largeur."""
        super().resizeEvent(evenement)
        self.setText(self.fontMetrics().elidedText(
            self.texte_complet, Qt.TextElideMode.ElideMiddle, self.width()))


class CarteRecent(QAbstractButton):
    """Carte d'un fichier récent sur la page d'accueil (D71).

        ┌──────────────────────────────────────────┐
        │ EXP001 · Rév. B du 04/11/2026  ● Diffusée│
        │ Remplacement du joint de carter          │
        │ D:/ModesOperatoires/Presses              │
        └──────────────────────────────────────────┘

    Un bouton (clic, Espace ou Entrée) : ``clicked`` rouvre le document.
    Contenu lu dans le ``.mogen`` sans l'extraire (``bibliotheque.lire_fiche``,
    quelques millisecondes : quatre cartes au plus, D40). Fichier absent :
    carte grisée « introuvable » ; document illisible : « document illisible ».

    Conventions :
        - ``text()`` = nom du fichier (lecteurs d'écran, tests) : il n'est pas
          dessiné tel quel, la carte dessine ses propres étiquettes ;
        - ``description()`` = ligne du bas (dossier, ou « introuvable : … ») ;
        - apparence (cadre, survol, focus) par la feuille de style
          (sélecteur ``CarteRecent``, ``apparence.feuille_de_style``).
    """

    def __init__(self, chemin: Path, dossier_diffusion: Path | None = None) -> None:
        """Paramètres :
            chemin            : fichier récent (absent : carte « introuvable »).
            dossier_diffusion : dossier de diffusion (état de la révision) ;
                                ``None`` = « Brouillon ».
        """
        super().__init__()
        self.chemin = Path(chemin)
        self.setText(self.chemin.name)
        self.setToolTip(str(self.chemin))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)   # :hover de la feuille de style
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        existe = self.chemin.is_file()
        fiche = lire_fiche(self.chemin, self.chemin.name, self.chemin.parent) if existe else None
        lisible = fiche is not None and not fiche.probleme
        #: État de la révision (« diffusee » / « brouillon ») ; "" si inconnu.
        self.etat = (diffusion.etat_revision(dossier_diffusion, fiche.reference, fiche.revision)
                     if lisible else "")

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(14, 10, 14, 10)
        disposition.setSpacing(3)

        # Ligne 1 : référence, révision et date ; état à droite.
        haut = QHBoxLayout()
        haut.setSpacing(6)
        reference = QLabel(fiche.reference if lisible and fiche.reference
                           else self.chemin.stem)
        reference.setObjectName("referenceCarte")
        police = reference.font()
        police.setBold(True)
        reference.setFont(police)
        haut.addWidget(reference)
        if lisible and fiche.revision:
            date = _date_courte(fiche.date)
            if date:
                texte_revision = self.tr("· Rév. {revision} du {date}").format(
                    revision=fiche.revision, date=date)
            else:
                texte_revision = self.tr("· Rév. {revision}").format(revision=fiche.revision)
            revision = QLabel(texte_revision)
            revision.setStyleSheet("color: #6b7280;")
            haut.addWidget(revision)
        haut.addStretch()
        if self.etat:
            image = QLabel()
            image.setPixmap(pastille(ROLES_ETATS[self.etat]).pixmap(12, 12))
            haut.addWidget(image)
            #: Étiquette de l'état (tests).
            self.etiquette_etat = QLabel(diffusion.libelle_etat(self.etat))
            haut.addWidget(self.etiquette_etat)
        disposition.addLayout(haut)

        # Ligne 2 : titre du document, sur deux lignes au plus.
        if lisible:
            texte_titre = fiche.titre or self.tr("(sans titre)")
        else:
            texte_titre = self.chemin.name
        self.titre = QLabel(texte_titre)
        self.titre.setWordWrap(True)
        police = self.titre.font()
        police.setPointSizeF(police.pointSizeF() * 1.15)
        police.setBold(True)
        self.titre.setFont(police)
        self.titre.setMaximumHeight(self.titre.fontMetrics().lineSpacing() * 2 + 2)
        disposition.addWidget(self.titre)

        # Ligne 3 : dossier (ou problème).
        if not existe:
            self._description = self.tr("introuvable : {dossier}").format(dossier=self.chemin.parent)
        elif not lisible:
            self._description = self.tr("document illisible : {parent}").format(
                                    parent=self.chemin.parent)
        else:
            self._description = str(self.chemin.parent)
        bas = TexteElide(self._description)
        bas.setStyleSheet("color: #6b7280;")
        disposition.addWidget(bas)

        # Les étiquettes laissent passer la souris : le clic arrive à la carte.
        for enfant in self.findChildren(QLabel):
            enfant.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setEnabled(existe)

    def description(self) -> str:
        """Ligne du bas : dossier du fichier, ou « introuvable : … »."""
        return self._description

    def sizeHint(self) -> QSize:  # noqa: D102
        return self.layout().sizeHint()

    def paintEvent(self, _evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        """Fond et cadre de la carte selon la feuille de style (pas de texte :
        les étiquettes se dessinent elles-mêmes)."""
        option = QStyleOption()
        option.initFrom(self)
        peintre = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, peintre, self)

    def keyPressEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        """Entrée ouvre aussi le document (Espace : comportement de Qt)."""
        if evenement.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(evenement)


def _date_courte(date: str) -> str:
    """« 2026-11-04 » → « 04/11/2026 » ; autre texte rendu tel quel."""
    morceaux = date.split("-") if date else []
    if len(morceaux) == 3 and all(m.isdigit() for m in morceaux):
        return f"{morceaux[2]}/{morceaux[1]}/{morceaux[0]}"
    return date or ""


class PageAccueil(QWidget):
    """Page affichée sans document ouvert (D40, D53, D71).

        ┌────────────────────────────────────────────────────────────────┐
        │ [logo] MOGen                          [■ Nouveau…] [Ouvrir…]   │
        │        Générateur de modes opératoires et procédures           │
        ├─────────────────────┬──────────────────────────────────────────┤
        │ Bibliothèque  (1/3) │ Récemment ouverts                  (2/3) │
        │ [Rechercher…      ] │ ┌───────────────────┐┌───────────────────┐│
        │ [Préfixe▾][Nouveau] │ │EXP001 · Rév. B    ││EXP002 · Rév. 02   ││
        │ Réf. Titre Rév. État│ │Remplacement du…   ││Consignation des…  ││
        │ …                   │ └───────────────────┘└───────────────────┘│
        └─────────────────────┴──────────────────────────────────────────┘

    Disposition choisie par l'auteur (D71) : bibliothèque à gauche sur un tiers
    de la largeur (présentation compacte du panneau : Date et Dossier
    masqués), fichiers récents à droite en cartes (deux par rangée) sur les
    deux tiers.

    Signaux :
        nouveauDemande       : bouton « Nouveau document… ».
        ouvrirDemande        : bouton « Ouvrir… ».
        fichierDemande(Path) : clic sur une carte de fichier récent.
    La bibliothèque (``panneau_bibliotheque``) émet ses propres signaux
    (``ouvrirDemande``, ``nouveauDemande``), reliés par la fenêtre.
    """

    nouveauDemande = Signal()
    ouvrirDemande = Signal()
    fichierDemande = Signal(object)

    #: Cartes par rangée dans la zone des récents.
    CARTES_PAR_RANGEE = 2

    def __init__(self, bibliotheque: Bibliotheque | None = None) -> None:
        """Paramètres :
            bibliotheque : bibliothèque affichée à gauche ; ``None`` : le
                           panneau explique comment la régler (mogen.toml).
        """
        super().__init__()
        #: Dossier de diffusion (état des cartes) ; réglé par la fenêtre.
        self.dossier_diffusion: Path | None = None
        exterieur = QVBoxLayout(self)
        exterieur.setContentsMargins(24, 20, 24, 20)
        exterieur.setSpacing(18)

        # --- en-tête : logo, nom, actions ------------------------------------------
        # Le nom prend la couleur d'identité par la feuille de style
        # (QLabel#titreAccueil, D70), qui suit le thème.
        entete = QHBoxLayout()
        entete.setSpacing(12)
        image_logo = QLabel()
        image_logo.setPixmap(logo().pixmap(48, 48))
        entete.addWidget(image_logo)
        noms = QVBoxLayout()
        noms.setSpacing(0)
        titre = QLabel("MOGen")
        titre.setObjectName("titreAccueil")
        police = titre.font()
        police.setPointSizeF(police.pointSizeF() * 2.2)
        police.setBold(True)
        titre.setFont(police)
        noms.addWidget(titre)
        sous_titre = QLabel(self.tr("Générateur de modes opératoires et procédures"))
        sous_titre.setStyleSheet("color: #6b7280;")
        noms.addWidget(sous_titre)
        entete.addLayout(noms)
        entete.addStretch()
        self.bouton_nouveau = QPushButton(self.tr("Nouveau document…  (Ctrl+N)"))
        self.bouton_nouveau.clicked.connect(self.nouveauDemande)
        self.bouton_ouvrir = QPushButton(self.tr("Ouvrir…  (Ctrl+O)"))
        self.bouton_ouvrir.clicked.connect(self.ouvrirDemande)
        # Créer est l'action principale de la page (aplat sarcelle, D70).
        poser(self.bouton_nouveau, "nouveau", "blanc")
        marquer_principal(self.bouton_nouveau)
        poser(self.bouton_ouvrir, "ouvrir")
        entete.addWidget(self.bouton_nouveau)
        entete.addWidget(self.bouton_ouvrir)
        exterieur.addLayout(entete)

        corps = QHBoxLayout()
        corps.setSpacing(24)

        # --- gauche (1/3) : bibliothèque (D53), présentation compacte ---------------
        gauche = QVBoxLayout()
        gauche.addWidget(_titre_section(self.tr("Bibliothèque")))
        self.panneau_bibliotheque = PanneauBibliotheque(bibliotheque, compact=True)
        gauche.addWidget(self.panneau_bibliotheque)
        corps.addLayout(gauche, stretch=1)

        # --- droite (2/3) : fichiers récents (D40) en cartes -------------------------
        droite = QVBoxLayout()
        self.titre_recents = _titre_section(self.tr("Récemment ouverts"))
        droite.addWidget(self.titre_recents)
        self._grille_recents = QGridLayout()
        self._grille_recents.setSpacing(12)
        droite.addLayout(self._grille_recents)
        #: Message affiché sans fichier récent.
        self.aucun_recent = QLabel(self.tr("Les documents que vous ouvrez ou créez apparaîtront "
                                           "ici."))
        self.aucun_recent.setStyleSheet("color: #6b7280;")
        droite.addWidget(self.aucun_recent)
        droite.addStretch(1)
        corps.addLayout(droite, stretch=2)
        exterieur.addLayout(corps, stretch=1)

        #: Cartes des fichiers récents (dans l'ordre affiché), pour les tests.
        self.boutons_recents: list[CarteRecent] = []

    def afficher_recents(self, fichiers: list[Path]) -> None:
        """Remplace les cartes des fichiers récents.

        Un fichier absent (déplacé, supprimé, lecteur réseau déconnecté)
        reste affiché mais grisé : il redeviendra accessible si le lecteur
        revient, et sortira de la liste quand d'autres fichiers seront ouverts.
        """
        for carte in self.boutons_recents:
            self._grille_recents.removeWidget(carte)
            carte.deleteLater()
        self.boutons_recents = []
        for rang, chemin in enumerate(fichiers):
            carte = CarteRecent(chemin, self.dossier_diffusion)
            carte.clicked.connect(lambda _c=False, c=chemin: self.fichierDemande.emit(c))
            self._grille_recents.addWidget(carte, rang // self.CARTES_PAR_RANGEE,
                                           rang % self.CARTES_PAR_RANGEE)
            self.boutons_recents.append(carte)
        self.titre_recents.setVisible(bool(fichiers))
        self.aucun_recent.setVisible(not fichiers)


def _titre_section(texte: str) -> QLabel:
    """Titre d'une zone de la page d'accueil (gras, 1,3 fois la taille du texte)."""
    titre = QLabel(texte)
    titre.setObjectName("titreSection")
    police = titre.font()
    police.setBold(True)
    police.setPointSizeF(police.pointSizeF() * 1.3)
    titre.setFont(police)
    return titre

# ---------------------------------------------------------------------------
# Boîte « Nouveau document »
# ---------------------------------------------------------------------------

class DialogueNouveauDocument(QDialog):
    """Demande pack, référence, titre, auteur et dossier d'un nouveau document.

    Numérotation automatique (D48, options de la bibliothèque) : un préfixe
    seul (« PRO ») devient la référence suivante de ce préfixe (« PRO013 »),
    affichée dans l'aperçu ; une référence complète reste utilisée telle quelle.
    """

    def __init__(self, parent, dossier_par_defaut: Path,
                 packs: list[str] | None = None, pack_defaut: str | None = None,
                 bibliotheque: Bibliotheque | None = None,
                 types_du_pack=None) -> None:
        """Paramètres :
            dossier_par_defaut : dossier proposé pour ranger le document.
            packs              : packs installés (liste « Pack ») ; vide ou
                                 ``None`` : pas de choix (règles par défaut).
            pack_defaut        : pack présélectionné.
            bibliotheque       : bibliothèque (numérotation automatique) ou ``None``.
            types_du_pack      : fonction nom de pack → [(nom, libellé)] de ses
                                 types (D57) ; la liste « Type » n'apparaît que
                                 si le pack choisi en a plusieurs.
        """
        super().__init__(parent)
        self.bibliotheque = bibliotheque
        #: Vrai si un préfixe seul reçoit le numéro suivant (D48).
        self.numerotation = (bibliotheque is not None
                             and bibliotheque.options.numerotation_automatique)
        self.setWindowTitle(self.tr("Nouveau document"))
        self.setMinimumWidth(520)
        disposition = QVBoxLayout(self)
        formulaire = QFormLayout()
        self.pack: QComboBox | None = None
        if packs:
            self.pack = QComboBox()
            self.pack.addItems(packs)
            if pack_defaut in packs:
                self.pack.setCurrentText(pack_defaut)
            self.pack.setToolTip(self.tr("Modèle Word et règles du document ; modifiable ensuite "
                                         "dans les métadonnées."))
            formulaire.addRow(self.tr("Pack :"), self.pack)
        # Type de document (D57) : liste remplie d'après le pack choisi.
        self._types_du_pack = types_du_pack
        self.type_document = QComboBox()
        self.type_document.setToolTip(self.tr("Type du document (sections et règles) ; "
                                              "modifiable ensuite dans les métadonnées."))
        formulaire.addRow(self.tr("Type :"), self.type_document)
        self._ligne_type = formulaire.rowCount() - 1
        self._formulaire = formulaire
        if self.pack is not None:
            self.pack.currentTextChanged.connect(self._remplir_types)
        self._remplir_types()
        self.reference = ChampTexte()
        if self.numerotation:
            self.reference.setPlaceholderText(self.tr("préfixe seul (ex. PRO : numéro attribué) "
                                                      "ou référence complète (ex. PRO013)"))
        else:
            self.reference.setPlaceholderText(self.tr("ex. PRO013"))
        self.titre = ChampTexte()
        self.titre.setPlaceholderText(self.tr("ex. Remplacement du filtre hydraulique"))
        self.auteur = ChampTexte()
        self.dossier = ChampTexte(str(dossier_par_defaut))
        parcourir = QPushButton(self.tr("Parcourir…"))
        parcourir.clicked.connect(self._parcourir)
        ligne_dossier = QHBoxLayout()
        ligne_dossier.addWidget(self.dossier)
        ligne_dossier.addWidget(parcourir)
        formulaire.addRow(self.tr("Référence :"), self.reference)
        formulaire.addRow(self.tr("Titre :"), self.titre)
        formulaire.addRow(self.tr("Auteur :"), self.auteur)
        formulaire.addRow(self.tr("Ranger dans :"), ligne_dossier)
        disposition.addLayout(formulaire)
        self.apercu = QLabel()
        self.apercu.setStyleSheet("color: #6b7280;")
        disposition.addWidget(self.apercu)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        disposition.addWidget(boutons)
        for champ in (self.reference, self.titre, self.dossier):
            champ.textChanged.connect(self._mettre_a_jour_apercu)
        self._mettre_a_jour_apercu()

    def _parcourir(self) -> None:
        dossier = QFileDialog.getExistingDirectory(self, self.tr("Ranger le document dans"),
                                                   self.dossier.text())
        if dossier:
            self.dossier.setText(dossier)

    def _remplir_types(self, *_ignores) -> None:
        """Liste « Type » des types du pack choisi ; masquée s'il n'y en a qu'un."""
        types = []
        if self._types_du_pack is not None and self.pack is not None:
            types = self._types_du_pack(self.pack.currentText()) or []
        self.type_document.clear()
        for nom, libelle in types:
            self.type_document.addItem(libelle, nom)
        self._formulaire.setRowVisible(self._ligne_type, len(types) > 1)

    def type_choisi(self) -> str | None:
        """Nom du type choisi, ou ``None`` (type par défaut du pack)."""
        if self.type_document.count() <= 1:
            return None
        return self.type_document.currentData()

    def pack_choisi(self) -> str | None:
        """Nom du pack choisi, ou ``None`` si aucun choix n'était proposé."""
        return self.pack.currentText() if self.pack is not None else None

    def reference_finale(self) -> str:
        """Référence du document : la saisie, ou le numéro suivant d'un préfixe seul (D48).

        Calculée d'après l'index tel qu'il est en mémoire : la fenêtre relit
        l'index juste avant la création.
        """
        texte = self.reference.text().strip()
        if self.numerotation and prefixe_valide(texte):
            return self.bibliotheque.prochaine_reference(texte) or texte
        return texte

    def chemin_fichier(self) -> Path:
        """Fichier qui sera créé : dossier / REF_titre.mogen (D41)."""
        nom = edition.nom_dossier_document(self.reference_finale(), self.titre.text())
        return Path(self.dossier.text().strip()) / f"{nom}{archive.EXTENSION}"

    def _mettre_a_jour_apercu(self) -> None:
        texte = self.reference.text().strip()
        if not texte:
            self.apercu.setText(self.tr("La référence est obligatoire."))
        elif self.reference_finale() != texte:
            self.apercu.setText(self.tr("Référence attribuée : {reference_finale}\n"
                                        "Fichier créé : {chemin_fichier}").format(
                                    reference_finale=self.reference_finale(), chemin_fichier=self.chemin_fichier()))
        else:
            self.apercu.setText(self.tr("Fichier créé : {chemin_fichier}").format(
                                    chemin_fichier=self.chemin_fichier()))


# ---------------------------------------------------------------------------
# Fenêtre principale
# ---------------------------------------------------------------------------

class FenetrePrincipale(QMainWindow):
    """Éditeur MOGen : un onglet par fichier ouvert."""

    def __init__(self, structure: Structure = STRUCTURE_PAR_DEFAUT,
                 catalogue: CataloguePacks | None = None,
                 recents: FichiersRecents | None = None,
                 racine_travail: Path | None = None,
                 bibliotheque: Bibliotheque | None = None,
                 configuration: Configuration | None = None) -> None:
        """Crée la fenêtre.

        Paramètres :
            structure : règles utilisées sans catalogue (tests, mogen.toml
                        invalide) ou quand aucun pack n'est lisible.
            catalogue : packs installés (D35) ; ``None`` : règles
                        ``structure`` pour tous les documents, génération Word
                        indisponible.
            recents   : derniers fichiers ouverts (D40) ; ``None`` : pas de
                        liste (tests), rien n'est enregistré.
            racine_travail : dossier des dossiers de travail (D45) ; défaut
                        ``DOSSIER_TRAVAIL`` (MOGen/travail). Les tests passent
                        un dossier temporaire.
            bibliotheque : bibliothèque des documents (D47) ; ``None`` : aucune
                        configurée (le volet l'explique, rien n'est indexé).
            configuration : réglages du poste (``mogen.toml``) : moteur PDF et
                        dossier de diffusion ; ``None`` : valeurs par défaut
                        (PDF par Word, pas de diffusion).
        """
        super().__init__()
        self.racine_travail = Path(racine_travail) if racine_travail else DOSSIER_TRAVAIL
        self.catalogue = catalogue
        self.recents = recents
        self.structure = structure
        self.bibliotheque = bibliotheque
        self.configuration = configuration or Configuration(
            dossier_packs=DOSSIER_PRINCIPAL / "packs", pack_defaut="exemple")
        #: Dossier des révisions diffusées (D49), ou ``None``.
        self.dossier_diffusion = self.configuration.dossier_diffusion
        self.resize(1200, 800)

        self._creer_actions()

        # Page d'accueil (aucun document) ou onglets.
        self.onglets = QTabWidget()
        self.onglets.setTabsClosable(True)
        self.onglets.setMovable(True)
        self.onglets.setDocumentMode(True)
        self.onglets.tabCloseRequested.connect(self.fermer_onglet)
        self.onglets.currentChanged.connect(lambda _i: self._mettre_a_jour())
        self.pages = QStackedWidget()
        self.accueil = PageAccueil(bibliotheque)
        # État « Diffusée / Brouillon » des cartes et de la bibliothèque (D71).
        self.accueil.dossier_diffusion = self.dossier_diffusion
        self.accueil.panneau_bibliotheque.dossier_diffusion = self.dossier_diffusion
        self.accueil.nouveauDemande.connect(self.nouveau_document)
        self.accueil.ouvrirDemande.connect(self.choisir_fichiers)
        self.accueil.fichierDemande.connect(self.ouvrir)
        self.accueil.panneau_bibliotheque.ouvrirDemande.connect(self.ouvrir)
        self.accueil.panneau_bibliotheque.nouveauDemande.connect(
            lambda: self.nouveau_document(dans_bibliotheque=True))
        self.pages.addWidget(self.accueil)
        self.pages.addWidget(self.onglets)
        self.setCentralWidget(self.pages)

        self.etat = QLabel()
        self.statusBar().addWidget(self.etat, 1)
        # Pastilles de l'onglet courant (D71) : bilan des diagnostics
        # (cliquable : déplie la liste) et état de la révision.
        self.compteur_erreurs = self._compteur_diagnostics("erreur", self.tr("erreur(s)"))
        self.compteur_avertissements = self._compteur_diagnostics(
            "avertissement", self.tr("avertissement(s)"))
        self.statusBar().addPermanentWidget(self.compteur_erreurs)
        self.statusBar().addPermanentWidget(self.compteur_avertissements)
        self.etat_revision = QToolButton()
        self.etat_revision.setObjectName("etatRevision")
        self.etat_revision.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.etat_revision.setIconSize(QSize(12, 12))
        self.etat_revision.setAutoRaise(True)
        self.etat_revision.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.statusBar().addPermanentWidget(self.etat_revision)
        self.etiquette_pack = QLabel()  # pack de l'onglet courant
        self.statusBar().addPermanentWidget(self.etiquette_pack)

        self._creer_volet_bibliotheque()
        self._creer_menus()
        self._actualiser_accueil()
        self._mettre_a_jour()

    def _compteur_diagnostics(self, gravite: str, libelle: str) -> QToolButton:
        """Pastille « ✕ 3 » / « ⚠ 2 » de la barre d'état (D71).

        Un clic déplie la liste des diagnostics de l'onglet courant. À zéro,
        le bouton est désactivé (grisé) : le bilan reste lisible d'un coup
        d'œil sans attirer l'attention.
        """
        bouton = QToolButton()
        bouton.setObjectName("compteurDiagnostics")
        bouton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bouton.setIcon(icone(gravite, gravite))
        bouton.setIconSize(QSize(14, 14))
        bouton.setAutoRaise(True)
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setProperty("libelle", libelle)
        bouton.clicked.connect(self._sur_onglet("montrer_diagnostics"))
        return bouton

    # ================================================================ actions

    def _action(self, texte: str, raccourci: str | QKeySequence.StandardKey | None,
                fonction, aide: str = "") -> QAction:
        action = QAction(texte, self)
        if raccourci is not None:
            action.setShortcut(QKeySequence(raccourci))
        if aide:
            action.setToolTip(aide)
            action.setStatusTip(aide)
        action.triggered.connect(fonction)
        return action

    def _sur_onglet(self, nom_methode: str, *arguments):
        """Fonction qui appelle ``nom_methode`` sur l'onglet courant, s'il existe."""
        def appeler(*_ignores) -> None:
            onglet = self.onglet_courant
            if onglet is not None:
                getattr(onglet, nom_methode)(*arguments)
        return appeler

    def _creer_actions(self) -> None:
        """Actions des menus, des barres d'outils des onglets et du menu contextuel."""
        S = QKeySequence.StandardKey
        self.action_nouveau = self._action(self.tr("&Nouveau…"), S.New, self.nouveau_document)
        self.action_ouvrir = self._action(self.tr("&Ouvrir…"), S.Open, self.choisir_fichiers)
        self.action_convertir = self._action(
            self.tr("&Convertir un ancien document…"), None, self.choisir_ancien_dossier,
            self.tr("Convertir un dossier de document (ancien format *.mogen.yaml) en fichier "
                    ".mogen"))
        self.action_enregistrer = self._action(self.tr("&Enregistrer"), S.Save,
                                               self._sur_onglet("enregistrer"))
        self.action_recharger = self._action(self.tr("&Recharger"), "F5", self._sur_onglet("recharger"))
        self.action_generer = self._action(self.tr("&Générer le Word"), "Ctrl+G", self.generer_word,
                                           self.tr("Produire le document Word avec le pack "
                                                   "(Ctrl+G)"))
        self.action_generer_pdf = self._action(
            self.tr("Générer le &PDF"), "Ctrl+Shift+G", self.generer_pdf,
            self.tr("Produire le Word puis le PDF, à côté du document (Ctrl+Maj+G)"))
        self.action_diffuser = self._action(
            self.tr("&Diffuser la révision…"), None, self.diffuser_revision,
            self.tr("Ranger la révision dans le dossier de diffusion : Word et PDF officiels, "
                    "copie figée du document"))
        # Préférences (D55) : « Ctrl+, » est le raccourci habituel des préférences.
        self.action_preferences = self._action(
            self.tr("Pré&férences…"), "Ctrl+,", self.ouvrir_preferences,
            self.tr("Moteur PDF, dossiers de la bibliothèque et de diffusion, thème (Ctrl+,)"))
        self.action_fermer = self._action(self.tr("&Fermer l'onglet"), "Ctrl+W",
                                          lambda: self.fermer_onglet(self.onglets.currentIndex()))
        self.action_quitter = self._action(self.tr("&Quitter"), "Ctrl+Q", self.close)
        self.action_onglet_suivant = self._action(self.tr("Onglet suivant"), "Ctrl+Tab",
                                                  lambda: self._changer_onglet(+1))
        self.action_onglet_suivant.setShortcuts([QKeySequence("Ctrl+Tab"),
                                                 QKeySequence("Ctrl+PgDown")])
        self.action_onglet_precedent = self._action(self.tr("Onglet précédent"), "Ctrl+Shift+Tab",
                                                    lambda: self._changer_onglet(-1))
        self.action_onglet_precedent.setShortcuts([QKeySequence("Ctrl+Shift+Tab"),
                                                   QKeySequence("Ctrl+PgUp")])

        self.action_annuler = self._action(self.tr("&Annuler"), S.Undo, self._sur_onglet("annuler"))
        self.action_retablir = self._action(self.tr("&Rétablir"), "Ctrl+Y", self._sur_onglet("retablir"))
        self.action_retablir.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence(S.Redo)])

        self.action_ajouter_etape = self._action(
            self.tr("+ Étape"), "Ctrl+E", self._sur_onglet("ajouter_etape"),
            self.tr("Ajouter une étape après l'étape sélectionnée (Ctrl+E)"))
        # « + Chapitre » (D37) : nom et niveaux selon le pack de l'onglet
        # courant (voir ``_mettre_a_jour``) ; un menu quand le pack a deux
        # niveaux (Partie, Chapitre).
        self.action_ajouter_groupe = QAction(self.tr("+ Groupe"), self)
        self._menu_groupes = QMenu(self)
        self.action_ajouter_groupe.triggered.connect(self._ajouter_groupe_principal)
        self.action_ajouter_section = QAction(self.tr("+ Section"), self)
        self.action_ajouter_section.setToolTip(self.tr("Ajouter une section prévue par la "
                                                       "structure"))
        self._menu_sections = QMenu(self)
        self._menu_sections.aboutToShow.connect(self._remplir_menu_sections)
        self.action_ajouter_section.setMenu(self._menu_sections)
        self.action_ajouter_section.triggered.connect(
            lambda: self._menu_sections.exec(QCursor.pos()))
        self.action_dupliquer = self._action(self.tr("Dupliquer l'étape"), "Ctrl+D",
                                             self._sur_onglet("dupliquer"),
                                             self.tr("Dupliquer l'étape sélectionnée (Ctrl+D)"))
        self.action_supprimer = self._action(self.tr("Supprimer"), None, self._sur_onglet("supprimer"),
                                             self.tr("Supprimer l'étape ou la section "
                                                     "sélectionnée"))
        self.action_monter = self._action(self.tr("Monter l'étape"), "Alt+Up",
                                          self._sur_onglet("deplacer_selection", -1),
                                          self.tr("Monter l'étape (Alt+↑)"))
        self.action_descendre = self._action(self.tr("Descendre l'étape"), "Alt+Down",
                                             self._sur_onglet("deplacer_selection", +1),
                                             self.tr("Descendre l'étape (Alt+↓)"))
        # Texte court dans la barre d'outils (étroite, au-dessus de l'arbre) ;
        # les menus gardent le texte complet. Qt utilise ``iconText`` pour
        # les boutons d'une barre d'outils.
        for action, court in ((self.action_dupliquer, "⧉"), (self.action_supprimer, "✕"),
                              (self.action_monter, "↑"), (self.action_descendre, "↓")):
            action.setIconText(court)

        # Icônes des actions (D70) : menus et barres d'outils des onglets.
        for action, nom in ((self.action_nouveau, "nouveau"), (self.action_ouvrir, "ouvrir"),
                            (self.action_convertir, "convertir"),
                            (self.action_enregistrer, "enregistrer"),
                            (self.action_recharger, "recharger"),
                            (self.action_generer, "word"), (self.action_generer_pdf, "pdf"),
                            (self.action_diffuser, "diffuser"),
                            (self.action_preferences, "preferences"),
                            (self.action_fermer, "fermer"), (self.action_quitter, "quitter"),
                            (self.action_annuler, "annuler"), (self.action_retablir, "retablir"),
                            (self.action_ajouter_etape, "ajouter"),
                            (self.action_ajouter_groupe, "ajouter_groupe"),
                            (self.action_ajouter_section, "ajouter_section"),
                            (self.action_dupliquer, "dupliquer"),
                            (self.action_supprimer, "supprimer"),
                            (self.action_monter, "monter"), (self.action_descendre, "descendre")):
            action.setIcon(icone(nom))
        # Actions d'ajout : rangée « + Étape / + Chapitre / + Section » de la
        # barre au-dessus de l'arbre (propriété lue par ``OngletDocument``).
        # L'icône « + » remplace le « + » du texte court ; les menus gardent
        # le texte complet « + Étape ».
        for action, court in ((self.action_ajouter_etape, self.tr("Étape")),
                              (self.action_ajouter_groupe, self.tr("Groupe")),
                              (self.action_ajouter_section, self.tr("Section"))):
            action.setProperty("mogen_ajout", True)
            action.setIconText(court)

        #: Actions affichées au-dessus de l'arbre de chaque onglet.
        self.actions_arbre = [self.action_ajouter_etape, self.action_ajouter_groupe,
                              self.action_ajouter_section,
                              self.action_dupliquer, self.action_supprimer,
                              self.action_monter, self.action_descendre]

    def _creer_menus(self) -> None:
        """Menus Fichier, Édition et Aide."""
        fichier = self.menuBar().addMenu(self.tr("&Fichier"))
        for action in (self.action_nouveau, self.action_ouvrir, self.action_convertir,
                       self.action_enregistrer, self.action_recharger, self.action_fermer):
            fichier.addAction(action)
        fichier.addSeparator()
        fichier.addAction(self.action_bibliotheque)
        fichier.addSeparator()
        fichier.addAction(self.action_generer)
        fichier.addAction(self.action_generer_pdf)
        fichier.addAction(self.action_diffuser)
        fichier.addSeparator()
        fichier.addAction(self.action_onglet_suivant)
        fichier.addAction(self.action_onglet_precedent)
        fichier.addSeparator()
        fichier.addAction(self.action_preferences)
        fichier.addSeparator()
        fichier.addAction(self.action_quitter)

        menu_edition = self.menuBar().addMenu(self.tr("É&dition"))
        menu_edition.addAction(self.action_annuler)
        menu_edition.addAction(self.action_retablir)
        menu_edition.addSeparator()
        for action in self.actions_arbre:
            menu_edition.addAction(action)

        aide = self.menuBar().addMenu(self.tr("&Aide"))
        action_a_propos = self._action(self.tr("À &propos de MOGen"), None, self._a_propos)
        action_a_propos.setIcon(icone("a_propos"))
        aide.addAction(action_a_propos)

    def _a_propos(self) -> None:
        QMessageBox.about(
            self, self.tr("À propos de MOGen"),
            self.tr("<b>MOGen {version}</b><br>Générateur de modes opératoires et "
                    "procédures.<br><br>Un onglet par fichier : Ctrl+Tab / Ctrl+Maj+Tab pour "
                    "passer de l'un à l'autre, Ctrl+W pour fermer.<br>Annuler / rétablir : "
                    "Ctrl+Z / Ctrl+Y, sur le document de l'onglet.<br>Dans un bloc : Ctrl+B, "
                    "Ctrl+I, Ctrl+U ; Entrée = retour à la ligne.<br>Étapes : glisser-déposer "
                    "dans l'arbre, ou Alt+↑ / Alt+↓.<br>Bibliothèque des documents : Ctrl+Maj+B "
                    "(et page d'accueil).<br>Word : Ctrl+G ; Word et PDF : Ctrl+Maj+G ; Fichier "
                    "› Diffuser la révision.<br>Préférences (moteur PDF, dossiers, thème) : "
                    "Ctrl+,<br><br>Un document = un fichier .mogen (texte et images). Le Word "
                    "est écrit à côté. En cas d'arrêt brutal, MOGen propose de récupérer le "
                    "travail non enregistré à l'ouverture suivante.").format(version=__version__))

    def _ajouter_groupe_principal(self) -> None:
        """« + Chapitre » : groupe du niveau le plus bas prévu par le pack.

        Avec deux niveaux, le menu du bouton propose aussi le niveau
        supérieur ; un clic simple ajoute le niveau le plus courant (le plus
        bas : « Chapitre » sous « Partie »).
        """
        onglet = self.onglet_courant
        if onglet is not None and onglet.structure.niveaux:
            onglet.ajouter_groupe(len(onglet.structure.niveaux))

    def _preparer_action_groupe(self, onglet) -> None:
        """Libellé, menu et visibilité de « + Chapitre » selon le pack de l'onglet ;
        libellés de « + Étape » selon le type du document (« + Tâche », D62)."""
        element = onglet.structure.nom_element if onglet is not None else self.tr("Étape")
        minuscule = element[:1].lower() + element[1:]
        self.action_ajouter_etape.setText(f"+ {element}")
        self.action_ajouter_etape.setIconText(element)  # barre : icône « + » et nom
        self.action_ajouter_etape.setToolTip(
            self.tr("Ajouter un élément « {element} » après celui sélectionné (Ctrl+E)").format(
                element=element))
        self.action_dupliquer.setToolTip(self.tr("Dupliquer {minuscule} sélectionné(e) (Ctrl+D)").format(
                                             minuscule=minuscule))
        niveaux = onglet.structure.niveaux if onglet is not None else ()
        self.action_ajouter_groupe.setVisible(bool(niveaux))
        if not niveaux:
            return
        bas = niveaux[-1].nom
        self.action_ajouter_groupe.setText(f"+ {bas}")
        self.action_ajouter_groupe.setIconText(bas)
        self.action_ajouter_groupe.setToolTip(
            self.tr("Ajouter un {niveau} devant l'élément sélectionné : les étapes qui suivent y "
                    "entrent").format(niveau=bas.lower()))
        if len(niveaux) > 1:
            self._menu_groupes.clear()
            for numero, niveau in enumerate(niveaux, start=1):
                action = self._menu_groupes.addAction(f"+ {niveau.nom}")
                action.triggered.connect(
                    lambda _c=False, n=numero: self.onglet_courant.ajouter_groupe(n))
            self.action_ajouter_groupe.setMenu(self._menu_groupes)
        else:
            self.action_ajouter_groupe.setMenu(None)

    def _remplir_menu_sections(self) -> None:
        """Menu « + Section » : sections prévues absentes du document courant."""
        self._menu_sections.clear()
        onglet = self.onglet_courant
        if onglet is None or onglet.document is None:
            return
        disponibles = onglet.sections_disponibles()
        if not disponibles:
            self._menu_sections.addAction(self.tr("(toutes les sections sont présentes)")).setEnabled(False)
        for identifiant in disponibles:
            definition = onglet.structure.section(identifiant)
            action = self._menu_sections.addAction(definition.titre_defaut)
            action.triggered.connect(
                lambda _c=False, o=onglet, i=identifiant: o.ajouter_section(i))

    # ================================================================ préférences

    def ouvrir_preferences(self) -> Configuration | None:
        """Fichier › Préférences… (Ctrl+,) : boîte des réglages, puis application (D55).

        Le fichier écrit est celui d'où vient la configuration courante
        (``Configuration.chemin``), sinon ``mogen.toml`` du dossier principal
        (fichier absent : il est créé).

        Retour :
            La nouvelle configuration, ou ``None`` (boîte annulée).
        """
        packs = self.catalogue.noms() if self.catalogue is not None else []
        chemin = self.configuration.chemin or CHEMIN_CONFIGURATION
        dialogue = DialoguePreferences(self, self.configuration, packs, chemin)
        if dialogue.exec() != QDialog.DialogCode.Accepted:
            return None
        self.appliquer_configuration(dialogue.nouvelle_configuration,
                                     dialogue.redemarrage_necessaire)
        return dialogue.nouvelle_configuration

    def appliquer_configuration(self, configuration: Configuration,
                                redemarrage_necessaire: bool = False) -> None:
        """Prend en compte une configuration modifiée (préférences, D55).

        S'appliquent tout de suite : moteur PDF et délai (lus à chaque
        conversion, ``_convertisseur``), dossier de diffusion (fenêtre et
        onglets ouverts), dossiers des documents existants (D65), apparence (déjà appliquée par l'aperçu de la boîte).
        Bibliothèque et pack par défaut : au prochain démarrage (le volet, la
        page d'accueil et les onglets ouverts gardent la bibliothèque lue au
        démarrage ; la changer en cours de route mélangerait deux index).

        Paramètres :
            configuration          : réglages relus après écriture.
            redemarrage_necessaire : vrai = message « au prochain démarrage ».
        """
        self.configuration = configuration
        self.dossier_diffusion = configuration.dossier_diffusion
        if self.bibliotheque is not None:
            # Dossiers des documents existants (D65) : servent au prochain import.
            self.bibliotheque.dossiers_existants = list(configuration.dossiers_existants)
        for onglet in self.liste_onglets():
            onglet.dossier_diffusion = self.dossier_diffusion
            onglet._signaler_etat()  # état « Diffusée / Brouillon » de la barre d'état
        # Colonne « État » des bibliothèques et cartes de l'accueil (D71).
        self.accueil.dossier_diffusion = self.dossier_diffusion
        self.accueil.panneau_bibliotheque.dossier_diffusion = self.dossier_diffusion
        self.panneau_bibliotheque.dossier_diffusion = self.dossier_diffusion
        self._rafraichir_bibliotheques()
        if self.onglet_courant is None:
            self._actualiser_accueil()
        message = self.tr("Préférences enregistrées.")
        if redemarrage_necessaire:
            # D72 : la langue en fait partie (textes traduits à la construction).
            message += self.tr(" La bibliothèque, le pack par défaut et la langue sont "
                               "pris en compte au prochain démarrage de MOGen.")
        self.statusBar().showMessage(message, 10000)
        self._mettre_a_jour()

    # ================================================================ bibliothèque

    def _creer_volet_bibliotheque(self) -> None:
        """Volet « Bibliothèque » (D47) et son action Fichier › Bibliothèque.

        Le volet est masqué au départ ; il est relu chaque fois qu'il devient
        visible (l'index a pu changer : autre fenêtre, ligne de commande).
        """
        self.panneau_bibliotheque = PanneauBibliotheque(self.bibliotheque)
        self.panneau_bibliotheque.dossier_diffusion = self.dossier_diffusion  # colonne « État »
        self.panneau_bibliotheque.ouvrirDemande.connect(self.ouvrir)
        self.panneau_bibliotheque.nouveauDemande.connect(
            lambda: self.nouveau_document(dans_bibliotheque=True))
        self.volet_bibliotheque = QDockWidget(self.tr("Bibliothèque"), self)
        self.volet_bibliotheque.setObjectName("voletBibliotheque")
        self.volet_bibliotheque.setWidget(self.panneau_bibliotheque)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.volet_bibliotheque)
        self.volet_bibliotheque.hide()
        self.volet_bibliotheque.visibilityChanged.connect(
            lambda visible: self.panneau_bibliotheque.afficher() if visible else None)
        # Action fournie par Qt : cochée quand le volet est affiché.
        self.action_bibliotheque = self.volet_bibliotheque.toggleViewAction()
        self.action_bibliotheque.setText(self.tr("&Bibliothèque"))
        self.action_bibliotheque.setIcon(icone("bibliotheque"))
        self.action_bibliotheque.setShortcut(QKeySequence("Ctrl+Shift+B"))
        self.action_bibliotheque.setStatusTip(
            self.tr("Afficher ou masquer la liste des documents de la bibliothèque (Ctrl+Maj+B)"))

    def afficher_bibliotheque(self) -> None:
        """Affiche le volet de la bibliothèque (Fichier › Bibliothèque, tests)."""
        self.volet_bibliotheque.show()
        self.volet_bibliotheque.raise_()
        self.panneau_bibliotheque.recherche.setFocus()

    def _indexer(self, onglet: OngletDocument) -> None:
        """Met à jour la fiche du document d'un onglet dans l'index (D47).

        Utilise le document **tel qu'enregistré** (``document_enregistre``) :
        l'index décrit les fichiers, pas les modifications en cours. Sans
        bibliothèque, ou pour un document rangé ailleurs : rien.
        """
        if self.bibliotheque is None or not onglet.chemin.is_file():
            return
        try:
            fiche = self.bibliotheque.enregistrer(onglet.chemin, onglet.document_enregistre)
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            self.statusBar().showMessage(
                self.tr("Index de la bibliothèque non mis à jour : {detail}").format(detail=detail), 8000)
            return
        if fiche is not None:
            self._rafraichir_bibliotheques()

    def _rafraichir_bibliotheques(self) -> None:
        """Relit l'index dans les panneaux visibles (volet et page d'accueil)."""
        if self.volet_bibliotheque.isVisible():
            self.panneau_bibliotheque.afficher()
        if self.pages.currentIndex() == 0:
            self.accueil.panneau_bibliotheque.afficher()

    # ================================================================ onglets

    @property
    def onglet_courant(self) -> OngletDocument | None:
        """Onglet affiché, ou ``None`` si aucun fichier n'est ouvert."""
        return self.onglets.currentWidget()

    def liste_onglets(self) -> list[OngletDocument]:
        """Tous les onglets, dans l'ordre affiché."""
        return [self.onglets.widget(i) for i in range(self.onglets.count())]

    def onglet_du_fichier(self, chemin: Path) -> OngletDocument | None:
        """Onglet où ce fichier est déjà ouvert, ou ``None``."""
        cle = cle_fichier(chemin)
        for onglet in self.liste_onglets():
            if cle_fichier(onglet.chemin) == cle:
                return onglet
        return None

    def ouvrir(self, chemin: Path) -> OngletDocument | None:
        """Ouvre un document dans un nouvel onglet, ou affiche son onglet s'il est déjà ouvert.

        Paramètres :
            chemin : fichier ``.mogen`` ; ou ancien document (fichier
                     ``*.mogen.yaml`` ou son dossier), converti d'abord (D44).

        Retour :
            L'onglet du fichier (devenu l'onglet courant), ou ``None`` si le
            document n'a pas été ouvert (refus, erreur ou abandon : un message
            a été affiché).
        """
        chemin = Path(chemin)
        if not archive.est_archive(chemin):
            if not archive.est_ancien_document(chemin):
                QMessageBox.warning(self, self.tr("Ouvrir"),
                                    self.tr("{fichier} n'est pas un document MOGen (fichier "
                                            "*{extension}).").format(
                                        fichier=chemin.name, extension=archive.EXTENSION))
                return None
            chemin = self.convertir(chemin)
            if chemin is None:
                return None
        onglet = self.onglet_du_fichier(chemin)
        if onglet is None:
            session = self._ouvrir_session(chemin)
            if session is None:
                return None
            onglet = OngletDocument(session, self.structure, self.actions_arbre, self.catalogue,
                                    bibliotheque=self.bibliotheque,
                                    dossier_diffusion=self.dossier_diffusion)
            onglet.etatChange.connect(lambda o=onglet: self._onglet_change(o))
            onglet.message.connect(lambda texte: self.statusBar().showMessage(texte, 3000))
            onglet.enregistre.connect(lambda o=onglet: self._indexer(o))
            index = self.onglets.addTab(onglet, onglet.titre_onglet())
            self.onglets.setTabToolTip(index, str(onglet.chemin))
            self._indexer(onglet)  # document créé, converti ou copié dans la bibliothèque
        self.onglets.setCurrentWidget(onglet)
        if self.recents is not None and chemin.is_file():
            self.recents.ajouter(chemin)  # en tête de la liste d'accueil (D40)
        self._mettre_a_jour()
        return onglet

    def _ouvrir_session(self, chemin: Path) -> Session | None:
        """Prend le dossier de travail d'un fichier .mogen et le prépare (D45).

        Si un travail non enregistré y a été laissé par un arrêt brutal de
        MOGen, propose de le récupérer. Retour : la session prête, ou ``None``
        (message affiché, ou récupération remise à plus tard).
        """
        try:
            session = Session.ouvrir(chemin, self.racine_travail)
        except ErreurSaisie as erreur:
            QMessageBox.warning(self, self.tr("Ouvrir"), self.tr("Ouverture impossible :\n"
                                                        "\n{diagnostics}").format(
                                                    diagnostics=erreur.diagnostics))
            return None
        except OSError as erreur:
            QMessageBox.critical(self, self.tr("Ouvrir"),
                                 self.tr("Dossier de travail impossible à créer dans "
                                         "{racine_travail} :\n{erreur}").format(
                                     racine_travail=self.racine_travail, erreur=erreur))
            return None
        recuperer = False
        if session.recuperable:
            choix = self._demander_recuperation(session)
            if choix is None:          # « Plus tard » : le travail reste récupérable
                session.liberer()
                return None
            recuperer = choix
            if not recuperer and not session.archive.is_file():
                session.fermer()       # travail abandonné, fichier disparu : rien à ouvrir
                return None
        try:
            session.preparer(recuperer=recuperer)
        except (ErreurMogen, OSError) as erreur:
            # Rien à perdre ici : soit il n'y avait pas de travail récupérable,
            # soit l'utilisateur vient de l'abandonner.
            session.fermer()
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            QMessageBox.warning(self, self.tr("Ouvrir"), self.tr("Ouverture impossible :\n"
                                                        "\n{detail}").format(detail=detail))
            return None
        return session

    def _demander_recuperation(self, session: Session) -> bool | None:
        """Boîte « travail non enregistré retrouvé » : Récupérer / Abandonner / Plus tard.

        Retour :
            Vrai = récupérer ; faux = abandonner (définitivement) ;
            ``None`` = plus tard (le document n'est pas ouvert, la question
            sera reposée à la prochaine ouverture).
        """
        date = ""
        if session.modifie_le:
            try:
                moment = datetime.datetime.fromisoformat(session.modifie_le)
                date = self.tr(" (dernière modification le {moment:%d/%m/%Y à %H:%M})").format(
                           moment=moment)
            except ValueError:
                pass
        boite = QMessageBox(QMessageBox.Icon.Warning, self.tr("Récupération"),
                            self.tr("MOGen s'est arrêté sans que {fichier} soit enregistré. Des "
                                    "modifications non enregistrées ont été retrouvées{date}.").format(
                                fichier=session.archive.name, date=date), parent=self)
        texte = self.tr("Récupérer : le document s'ouvre avec ces modifications ; "
                         "enregistrez-le pour les garder.\nAbandonner : elles sont supprimées "
                         "définitivement, et la dernière version enregistrée s'ouvre.")
        if not session.archive.is_file():
            texte += self.tr("\n\nAttention : le fichier {archive} est introuvable (déplacé ou "
                              "supprimé). Après récupération, l'enregistrement le recréera.").format(
                          archive=session.archive)
        boite.setInformativeText(texte)
        recuperer = boite.addButton(self.tr("Récupérer"), QMessageBox.ButtonRole.AcceptRole)
        abandonner = boite.addButton(self.tr("Abandonner les modifications"),
                                     QMessageBox.ButtonRole.DestructiveRole)
        plus_tard = boite.addButton(self.tr("Plus tard"), QMessageBox.ButtonRole.RejectRole)
        boite.setDefaultButton(recuperer)
        boite.setEscapeButton(plus_tard)
        boite.exec()
        if boite.clickedButton() is recuperer:
            return True
        if boite.clickedButton() is abandonner:
            return False
        return None

    def recuperer_sessions(self) -> None:
        """Démarrage : propose de récupérer chaque travail laissé par un arrêt brutal."""
        for info in archive.sessions_recuperables(self.racine_travail):
            self.ouvrir(info.archive)

    # ================================================================ conversion

    def choisir_ancien_dossier(self) -> None:
        """Fichier › Convertir un ancien document… : choix du dossier, puis conversion."""
        dossier = QFileDialog.getExistingDirectory(
            self, self.tr("Dossier de l'ancien document à convertir"), str(self._dossier_de_travail()))
        if dossier:
            self.ouvrir(Path(dossier))

    def convertir(self, chemin: Path) -> Path | None:
        """Convertit un ancien document en fichier .mogen (D44), après confirmation.

        Le dossier d'origine est ensuite envoyé à la corbeille ; si c'est
        impossible (lecteur réseau sans corbeille, fichier ouvert ailleurs),
        il est laissé en place et l'utilisateur est prévenu.

        Paramètres :
            chemin : fichier ``*.mogen.yaml`` ou son dossier.

        Retour :
            Le fichier .mogen créé, ou ``None`` (refus, annulation, erreur).
        """
        try:
            yaml = archive.trouver_ancien_document(chemin)
        except ErreurSaisie as erreur:
            QMessageBox.warning(self, self.tr("Conversion"), str(erreur.diagnostics))
            return None
        dossier = yaml.parent
        cible = dossier.parent / f"{dossier.name}{archive.EXTENSION}"
        if not self._confirmer_conversion(dossier, cible):
            return None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rapport = archive.convertir_dossier(yaml)
        except (ErreurMogen, OSError) as erreur:
            QApplication.restoreOverrideCursor()
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            QMessageBox.warning(self, self.tr("Conversion"), self.tr("Conversion impossible :\n"
                                                            "\n{detail}").format(detail=detail))
            return None
        QApplication.restoreOverrideCursor()
        if self.recents is not None:
            self.recents.retirer(yaml)  # l'ancien fichier n'existera plus
        if not QFile.moveToTrash(str(dossier)):
            QMessageBox.warning(
                self, self.tr("Conversion"),
                self.tr("{fichier} a été créé, mais le dossier d'origine n'a pas pu être envoyé à "
                        "la corbeille (lecteur réseau, fichier ouvert dans un autre "
                        "programme…).\n\nVérifiez le nouveau fichier puis supprimez vous-même :\n"
                        "{dossier}").format(fichier=cible.name, dossier=dossier))
        self.statusBar().showMessage(self.tr("Converti : {fichier}").format(fichier=cible.name), 5000)
        return rapport.archive

    def _confirmer_conversion(self, dossier: Path, cible: Path) -> bool:
        """Demande confirmation avant de convertir ``dossier`` en ``cible``.

        Le nombre de fichiers est montré : le dossier entier part dans
        l'archive puis à la corbeille, il doit donc bien être le dossier du
        document et non un dossier de rangement plus large.
        """
        fichiers = [f for f in dossier.rglob("*") if f.is_file()]
        boite = QMessageBox(QMessageBox.Icon.Question, self.tr("Conversion"),
                            self.tr("« {fichier} » est un document MOGen à l'ancien format (un "
                                    "dossier).").format(fichier=dossier.name), parent=self)
        boite.setInformativeText(
            self.tr("Il va être converti en un seul fichier :\n{cible}\n"
                    "\nSes {nombre} fichier(s) y sont repris (les Word et PDF générés sont "
                    "placés à côté). Le dossier d'origine sera ensuite envoyé à la corbeille.").format(
                cible=cible, nombre=len(fichiers)))
        convertir = boite.addButton(self.tr("Convertir"), QMessageBox.ButtonRole.AcceptRole)
        boite.addButton(QMessageBox.StandardButton.Cancel)
        boite.setDefaultButton(convertir)
        boite.exec()
        return boite.clickedButton() is convertir

    def choisir_fichiers(self) -> None:
        """Demande un ou plusieurs documents (.mogen, ou anciens .mogen.yaml) et les ouvre."""
        noms, _filtre = QFileDialog.getOpenFileNames(
            self, self.tr("Ouvrir des documents MOGen"), str(self._dossier_de_travail()),
            QCoreApplication.translate("fenetre_principale", FILTRE_DOCUMENTS))
        for nom in noms:
            self.ouvrir(Path(nom))

    def _dossier_de_travail(self) -> Path:
        """Dossier proposé par « Ouvrir » et « Nouveau » : celui du document courant,
        sinon la bibliothèque (D47), sinon les exemples."""
        if self.onglet_courant is not None:
            return self.onglet_courant.chemin.parent
        if self.bibliotheque is not None and self.bibliotheque.dossier.is_dir():
            return self.bibliotheque.dossier
        return DOSSIER_EXEMPLES if DOSSIER_EXEMPLES.is_dir() else Path.cwd()

    def fermer_onglet(self, index: int) -> bool:
        """Ferme un onglet, après proposition d'enregistrer. Vrai si fermé."""
        onglet = self.onglets.widget(index)
        if onglet is None:
            return False
        self.onglets.setCurrentIndex(index)  # la question porte sur l'onglet visible
        if not onglet.confirmer_abandon():
            return False
        onglet.fermer()  # dossier de travail supprimé, verrou rendu
        self.onglets.removeTab(index)
        onglet.deleteLater()
        self._mettre_a_jour()
        return True

    def _changer_onglet(self, sens: int) -> None:
        """Ctrl+Tab / Ctrl+Maj+Tab : onglet suivant ou précédent (en boucle)."""
        nombre = self.onglets.count()
        if nombre > 1:
            self.onglets.setCurrentIndex((self.onglets.currentIndex() + sens) % nombre)

    def closeEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        """Fermeture de la fenêtre : propose d'enregistrer chaque document modifié."""
        for onglet in self.liste_onglets():
            if onglet.est_modifie:
                self.onglets.setCurrentWidget(onglet)
                if not onglet.confirmer_abandon():
                    evenement.ignore()
                    return
        for onglet in self.liste_onglets():
            onglet.fermer()
        evenement.accept()

    # ================================================================ nouveau

    def _types_du_pack(self, nom: str) -> list[tuple[str, str]]:
        """Types d'un pack installé (D57), pour « Nouveau document » ; vide si illisible."""
        if self.catalogue is None or not nom:
            return []
        try:
            return types_de(self.catalogue.charger(nom))
        except (ErreurConfiguration, KeyError):
            return []

    def nouveau_document(self, dans_bibliotheque: bool = False) -> None:
        """Crée un document (fichier .mogen) puis l'ouvre dans un nouvel onglet.

        Paramètres :
            dans_bibliotheque : bouton « Nouveau document… » de la bibliothèque
                (D53) : le dossier proposé est celui de la bibliothèque, un
                dossier hors d'elle est refusé, et la bibliothèque est
                actualisée après la création.
        """
        if dans_bibliotheque and self.bibliotheque is None:
            return
        dossier = self.bibliotheque.dossier if dans_bibliotheque else self._dossier_de_travail()
        packs = self.catalogue.noms() if self.catalogue is not None else []
        dialogue = DialogueNouveauDocument(
            self, dossier, packs, self.catalogue.pack_defaut if self.catalogue else None,
            self.bibliotheque, self._types_du_pack)  # positionnel : des tests remplacent la classe par f(*args)
        while dialogue.exec() == QDialog.DialogCode.Accepted:
            if not dialogue.reference.text().strip():
                QMessageBox.warning(self, self.tr("Nouveau document"), self.tr("La référence est "
                                                                      "obligatoire."))
                continue
            if self.bibliotheque is not None:
                self.bibliotheque.charger()  # numéro suivant et doublons d'après l'index à jour
            reference = dialogue.reference_finale()
            if (getattr(dialogue, "numerotation", False) and self.bibliotheque is not None
                    and self.bibliotheque.numeros_epuises(reference)):
                # Préfixe seul, mais plus de numéro libre (999 atteint, D64).
                QMessageBox.warning(self, self.tr("Nouveau document"),
                                    self.tr("Plus aucun numéro libre pour le préfixe « "
                                            "{reference} » (les numéros vont jusqu'à 999). "
                                            "Choisissez un autre préfixe, ou tapez une référence "
                                            "complète.").format(reference=reference))
                continue
            chemin = dialogue.chemin_fichier()
            if chemin.exists():
                QMessageBox.warning(self, self.tr("Nouveau document"),
                                    self.tr("Le fichier existe déjà :\n{chemin}").format(
                                        chemin=chemin))
                continue
            if dans_bibliotheque and not self.bibliotheque.contient(chemin):
                QMessageBox.warning(self, self.tr("Nouveau document"),
                                    self.tr("Ce document est créé depuis la bibliothèque : "
                                            "rangez-le dans son dossier ou l'un de ses "
                                            "sous-dossiers :\n{dossier}").format(
                                        dossier=self.bibliotheque.dossier))
                continue
            # Unicité de la référence dans la bibliothèque (D48).
            autre = (self.bibliotheque.document_portant(reference)
                     if self.bibliotheque is not None and self.bibliotheque.contient(chemin)
                     else None)
            if autre is not None:
                titre = f" (« {autre.titre} »)" if autre.titre else ""
                QMessageBox.warning(self, self.tr("Nouveau document"),
                                    self.tr("La référence « {reference} » est déjà celle du "
                                            "document :\n{chemin}{titre}\n\n").format(
                                        reference=reference, chemin=autre.chemin, titre=titre)
                                    + (texte_doublon_existant() if autre.est_existant else "")
                                    + self.tr("Choisissez une autre référence."))
                continue
            nom_pack = dialogue.pack_choisi()
            structure = self.structure
            if nom_pack is not None:
                try:
                    # Type choisi (D57) : ses règles donnent la métadonnée
                    # « type » et la première révision du document.
                    type_choisi = getattr(dialogue, "type_choisi", lambda: None)()
                    structure = self.catalogue.charger(nom_pack).pour_type(type_choisi).structure
                except ErreurConfiguration as erreur:
                    QMessageBox.warning(self, self.tr("Nouveau document"),
                                        self.tr("Le pack « {nom_pack} » est invalide :\n"
                                                "\n{diagnostics}").format(
                                            nom_pack=nom_pack, diagnostics=erreur.diagnostics))
                    continue
            # Le pack est toujours écrit dans le fichier (D35), même s'il est
            # le pack par défaut du poste.
            document = edition.creer_document(
                reference, dialogue.titre.text().strip(),
                dialogue.auteur.text().strip(), structure, pack=nom_pack)
            try:
                # L'écrivain écrit un fichier : document.yaml est produit dans un
                # dossier temporaire, puis placé dans l'archive.
                with tempfile.TemporaryDirectory(prefix="mogen-") as temporaire:
                    octets = ecrire_fichier(document, Path(temporaire) / archive.NOM_DOCUMENT,
                                            nouvelle_source())
                chemin.parent.mkdir(parents=True, exist_ok=True)
                archive.creer_archive(chemin, octets)
            except OSError as erreur:
                QMessageBox.critical(self, self.tr("Nouveau document"), self.tr("Création impossible :\n"
                                                                       "{erreur}").format(
                                                                   erreur=erreur))
                continue
            if self.bibliotheque is not None:
                try:
                    self.bibliotheque.noter_reference(reference)  # compteur du préfixe (D48)
                except OSError as erreur:
                    self.statusBar().showMessage(
                        self.tr("Compteur de références non mis à jour : {erreur}").format(
                            erreur=erreur), 8000)
            if dans_bibliotheque:
                # Demande de l'auteur (D53) : le document est enregistré dans la
                # bibliothèque et celle-ci est actualisée (documents copiés
                # dans l'Explorateur compris).
                try:
                    self.bibliotheque.actualiser()
                except (ErreurMogen, OSError) as erreur:
                    detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
                    self.statusBar().showMessage(self.tr("Bibliothèque non actualisée : {detail}").format(
                                                     detail=detail), 8000)
            self.ouvrir(chemin)
            self._rafraichir_bibliotheques()
            return

    # ================================================================ génération

    def _document_pret(self, titre: str, action: str):
        """Préparation commune à Générer le Word / le PDF et à Diffuser.

        Étapes : pack disponible, bibliothèques Word installées, enregistrer
        d'abord si besoin (les documents produits doivent correspondre au
        fichier), refuser s'il reste des erreurs.

        Paramètres :
            titre  : titre des boîtes de message.
            action : fin de la question « Enregistrer puis … ? ».

        Retour :
            (onglet, module ``rendu_docx``), ou ``None`` (message affiché).
        """
        onglet = self.onglet_courant
        if onglet is None or onglet.document is None:
            return None
        if self.catalogue is None:
            QMessageBox.warning(self, titre,
                                self.tr("Aucun pack n'est disponible : vérifiez mogen.toml et le "
                                        "dossier des packs, puis relancez MOGen."))
            return None
        try:
            from .. import rendu_docx
        except ImportError as erreur:
            QMessageBox.critical(self, titre,
                                 self.tr("Bibliothèque manquante ({module}) : lancez "
                                         "installer_dependances.bat.").format(module=erreur.name))
            return None

        if onglet.est_modifie:
            reponse = QMessageBox.question(
                self, titre,
                self.tr("Le document a des modifications non enregistrées.\n"
                        "Enregistrer puis {action} ?").format(action=action),
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save)
            if reponse != QMessageBox.StandardButton.Save or not onglet.enregistrer():
                return None

        onglet._valider()  # diagnostics et pack à jour (la validation en direct est différée)
        erreurs = [d for d in onglet.diagnostics if d.est_erreur]
        if erreurs or onglet.pack is None:  # pack introuvable = erreur des diagnostics
            QMessageBox.warning(
                self, titre,
                self.tr("Le document contient {nombre} erreur(s) : corrigez-les (liste des "
                        "diagnostics, sous le document) puis recommencez.").format(
                    nombre=len(erreurs)))
            return None
        return onglet, rendu_docx

    def generer_word(self) -> Path | None:
        """Ctrl+G : produit le document Word du document courant.

        Enregistre d'abord si besoin, refuse s'il reste des erreurs, génère,
        puis propose d'ouvrir le document ou son dossier.

        Retour :
            Fichier écrit, ou ``None`` si la génération n'a pas eu lieu.
        """
        pret = self._document_pret(self.tr("Générer le Word"), self.tr("générer le Word"))
        if pret is None:
            return None
        onglet, rendu_docx = pret
        # Le Word est écrit à côté du fichier .mogen (D41), pas dans le
        # dossier de travail.
        sortie = rendu_docx.chemin_sortie_par_defaut(onglet.document, onglet.chemin.parent)
        # Révision non diffusée : filigrane « BROUILLON » (D63).
        brouillon = diffusion.est_brouillon(self.dossier_diffusion, onglet.document)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rendu_docx.generer_docx(onglet.document, onglet.pack, sortie, brouillon=brouillon)
        except ErreurMogen as erreur:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, self.tr("Générer le Word"),
                                 self.tr("Le document Word n'a pas pu être produit :\n"
                                         "\n{diagnostics}").format(diagnostics=erreur.diagnostics))
            return None
        QApplication.restoreOverrideCursor()
        mention = self.tr(" (brouillon : révision non diffusée)") if brouillon else ""
        self.statusBar().showMessage(self.tr("Document Word écrit : {fichier}{mention}").format(
                                         fichier=sortie.name, mention=mention), 5000)
        self._proposer_ouverture(sortie)
        return sortie

    def _convertisseur(self):
        """Moteur PDF réglé dans mogen.toml (``conversion_pdf``).

        Exceptions :
            ErreurConfiguration : moteur mal réglé.
        """
        return conversion_pdf.convertisseur_depuis_configuration(self.configuration)

    def generer_pdf(self) -> Path | None:
        """Ctrl+Maj+G : produit le Word puis le PDF, à côté du document (D52).

        La conversion par Word peut prendre plusieurs secondes (Word est lancé
        en arrière-plan) : curseur d'attente pendant ce temps.

        Retour :
            PDF écrit, ou ``None`` (message affiché).
        """
        pret = self._document_pret(self.tr("Générer le PDF"), self.tr("générer le PDF"))
        if pret is None:
            return None
        onglet, rendu_docx = pret
        docx = rendu_docx.chemin_sortie_par_defaut(onglet.document, onglet.chemin.parent)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            _docx, pdf = conversion_pdf.generer_pdf(
                onglet.document, onglet.pack, docx, self._convertisseur(),
                brouillon=diffusion.est_brouillon(self.dossier_diffusion, onglet.document))
        except ErreurMogen as erreur:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, self.tr("Générer le PDF"),
                                 self.tr("Le PDF n'a pas pu être produit :\n"
                                         "\n{diagnostics}").format(diagnostics=erreur.diagnostics))
            return None
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(
            self.tr("Word et PDF écrits : {fichier}").format(fichier=pdf.name), 5000)
        self._proposer_ouverture(docx, pdf=pdf)
        return pdf

    def diffuser_revision(self):
        """Fichier › Diffuser la révision… : Word et PDF officiels + copie figée (D49).

        Refusée (message avec tous les motifs) sans dossier de diffusion, sans
        vérificateur ou approbateur, avec des erreurs, ou si la révision est
        déjà diffusée. Demande confirmation : la révision ne pourra plus
        changer.

        Retour :
            ``diffusion.Diffusion`` (fichiers écrits), ou ``None``.
        """
        titre = self.tr("Diffuser la révision")
        onglet = self.onglet_courant
        if onglet is None or onglet.document is None:
            return None
        # Règles propres à la diffusion d'abord : inutile d'enregistrer un
        # document qu'on ne pourra pas diffuser.
        problemes = diffusion.problemes_diffusion(onglet.document, self.dossier_diffusion)
        if problemes:
            QMessageBox.warning(self, titre, self.tr("Diffusion impossible :\n\n• ")
                                + "\n• ".join(problemes))
            return None
        pret = self._document_pret(titre, self.tr("diffuser la révision"))
        if pret is None:
            return None
        meta = onglet.document.metadonnees
        cible = diffusion.fichiers_revision(self.dossier_diffusion, meta.reference.strip(),
                                            meta.revision.strip())
        reponse = QMessageBox.question(
            self, titre,
            self.tr("Diffuser la révision {revision} de {reference} ?\n"
                    "\nMOGen va produire le Word et le PDF officiels et ranger une copie figée "
                    "du document dans :\n{dossier}\n\nUne révision diffusée ne change plus : la "
                    "prochaine modification du document ouvrira la révision suivante.").format(
                revision=meta.revision, reference=meta.reference, dossier=cible.dossier),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if reponse != QMessageBox.StandardButton.Yes:
            return None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            resultat = diffusion.diffuser(onglet.document, onglet.chemin, onglet.pack,
                                          self.dossier_diffusion, self._convertisseur(),
                                          Diagnostics(onglet.diagnostics))
        except ErreurMogen as erreur:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, titre,
                                 self.tr("La révision n'a pas été diffusée :\n"
                                         "\n{diagnostics}").format(diagnostics=erreur.diagnostics))
            return None
        QApplication.restoreOverrideCursor()
        onglet._signaler_etat()  # barre d'état : « révision diffusée »
        self.statusBar().showMessage(
            self.tr("Révision {revision} diffusée : {dossier}").format(
                revision=meta.revision, dossier=resultat.dossier), 8000)
        self._proposer_ouverture(resultat.docx, pdf=resultat.pdf, titre=titre,
                                 entete=self.tr("Révision {revision} de {reference} diffusée "
                                                "(fichiers en lecture seule) :").format(
                                            revision=meta.revision, reference=meta.reference))
        return resultat

    def _proposer_ouverture(self, chemin: Path, pdf: Path | None = None,
                            titre: str | None = None, entete: str | None = None) -> None:
        """Boîte « document produit » : ouvrir le Word, le PDF, le dossier, ou fermer.

        Paramètres :
            chemin : document Word écrit.
            pdf    : PDF écrit, s'il y en a un (bouton « Ouvrir le PDF »).
            titre  : titre de la boîte.
            entete : première ligne du message (défaut : « Document Word écrit : »).
        """
        if titre is None:
            titre = self.tr("Générer le Word")
        lignes = [entete or (self.tr("Word et PDF écrits :") if pdf else self.tr("Document Word écrit :")),
                  str(chemin)]
        if pdf is not None:
            lignes.append(str(pdf))
        else:
            lignes += ["", self.tr("À l'ouverture, Word propose de mettre à jour les champs : "
                                   "répondez Oui pour calculer le sommaire.")]
        boite = QMessageBox(QMessageBox.Icon.Information, titre, "\n".join(lignes), parent=self)
        ouvrir_pdf = (boite.addButton(self.tr("Ouvrir le PDF"), QMessageBox.ButtonRole.AcceptRole)
                      if pdf is not None else None)
        ouvrir = boite.addButton(self.tr("Ouvrir le Word"), QMessageBox.ButtonRole.AcceptRole)
        dossier = boite.addButton(self.tr("Ouvrir le dossier"), QMessageBox.ButtonRole.ActionRole)
        boite.addButton(self.tr("Fermer"), QMessageBox.ButtonRole.RejectRole)
        boite.exec()
        if ouvrir_pdf is not None and boite.clickedButton() is ouvrir_pdf:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdf)))
        elif boite.clickedButton() is ouvrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(chemin)))
        elif boite.clickedButton() is dossier:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(chemin.parent)))

    # ================================================================ état

    def _actualiser_accueil(self) -> None:
        """Fichiers récents et bibliothèque de la page d'accueil (relus à chaque affichage)."""
        self.accueil.afficher_recents(self.recents.liste() if self.recents is not None else [])
        self.accueil.panneau_bibliotheque.afficher()

    def _onglet_change(self, onglet: OngletDocument) -> None:
        """Un onglet signale un changement : son libellé, et la fenêtre s'il est courant."""
        index = self.onglets.indexOf(onglet)
        if index >= 0:
            self.onglets.setTabText(index, onglet.titre_onglet())
        if onglet is self.onglet_courant:
            self._mettre_a_jour()

    def _mettre_a_jour(self) -> None:
        """Page affichée, titre, barre d'état et actions selon l'onglet courant."""
        onglet = self.onglet_courant
        if onglet is None and self.pages.currentIndex() != 0:
            self._actualiser_accueil()
        self.pages.setCurrentIndex(0 if onglet is None else 1)

        ouvert = onglet is not None and onglet.document is not None
        self.action_enregistrer.setEnabled(ouvert)
        self.action_generer.setEnabled(ouvert and onglet.pack is not None)
        self.action_generer_pdf.setEnabled(ouvert and onglet.pack is not None)
        self.action_diffuser.setEnabled(ouvert and onglet.pack is not None)
        self.etiquette_pack.setText(onglet.nom_pack_affiche() if onglet is not None else "")
        self.action_recharger.setEnabled(onglet is not None)
        self.action_fermer.setEnabled(onglet is not None)
        plusieurs = self.onglets.count() > 1
        self.action_onglet_suivant.setEnabled(plusieurs)
        self.action_onglet_precedent.setEnabled(plusieurs)

        libelle = onglet.annulation.libelle_annuler if onglet is not None else None
        self.action_annuler.setEnabled(ouvert and libelle is not None)
        self.action_annuler.setText(self.tr("&Annuler : {libelle}").format(libelle=libelle)
                                    if libelle else self.tr("&Annuler"))
        libelle = onglet.annulation.libelle_retablir if onglet is not None else None
        self.action_retablir.setEnabled(ouvert and libelle is not None)
        self.action_retablir.setText(self.tr("&Rétablir : {libelle}").format(libelle=libelle)
                                     if libelle else self.tr("&Rétablir"))

        possibles = onglet.possibilites() if onglet is not None else {}
        self.action_ajouter_etape.setEnabled(possibles.get("ajouter", False))
        self.action_ajouter_section.setEnabled(possibles.get("ajouter", False))
        self.action_ajouter_groupe.setEnabled(possibles.get("ajouter_groupe", False))
        self._preparer_action_groupe(onglet)
        self.action_dupliquer.setEnabled(possibles.get("dupliquer", False))
        self.action_supprimer.setEnabled(possibles.get("supprimer", False))
        self.action_monter.setEnabled(possibles.get("monter", False))
        self.action_descendre.setEnabled(possibles.get("descendre", False))

        for widget in (self.compteur_erreurs, self.compteur_avertissements,
                       self.etat_revision):
            widget.setVisible(ouvert)
        if ouvert:
            erreurs, avertissements = onglet.bilan_diagnostics()
            for bouton, nombre in ((self.compteur_erreurs, erreurs),
                                   (self.compteur_avertissements, avertissements)):
                bouton.setText(str(nombre))
                bouton.setEnabled(nombre > 0)
                bouton.setToolTip(f"{nombre} {bouton.property('libelle')}"
                                  + (self.tr(" — cliquer pour afficher la liste") if nombre else ""))
            etat = onglet.etat_revision()
            revision = onglet.document.metadonnees.revision or "?"
            self.etat_revision.setIcon(pastille(ROLES_ETATS[etat]))
            self.etat_revision.setText(self.tr("Rév. {revision} · {libelle_etat}").format(
                                           revision=revision, libelle_etat=diffusion.libelle_etat(etat)))
            self.etat_revision.setToolTip(
                self.tr("Révision diffusée : la modifier ouvrira la révision suivante.") if etat == "diffusee"
                else self.tr("Révision non diffusée : le Word et le PDF portent le filigrane « "
                             "BROUILLON »."))
        if onglet is None:
            self.setWindowTitle("MOGen")
            self.etat.setText(self.tr("Aucun document ouvert."))
            return
        marque = " *" if onglet.est_modifie else ""
        self.setWindowTitle(self.tr("MOGen — {titre_document}{marque}").format(
                                titre_document=onglet.titre_document(), marque=marque))
        self.etat.setText(onglet.texte_etat())
