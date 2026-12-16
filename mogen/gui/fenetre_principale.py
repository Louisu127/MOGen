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

Sans document ouvert, la fenêtre affiche une page d'accueil : « Nouveau »,
« Ouvrir », les derniers fichiers ouverts (D40, ``recents``) et, à droite,
la **bibliothèque** (D47, D53) : recherche, filtre par préfixe, ouverture
d'un double-clic, « Nouveau document… » rangé dans la bibliothèque.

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

from PySide6.QtCore import QFile, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QCursor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QCommandLinkButton,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, archive, conversion_pdf, diffusion, edition
from ..archive import Session
from ..bibliotheque import Bibliotheque, prefixe_valide
from ..config import CHEMIN_CONFIGURATION, DOSSIER_PRINCIPAL, Configuration
from ..ecrivain import ecrire_fichier, nouvelle_source
from ..erreurs import Diagnostics, ErreurConfiguration, ErreurMogen, ErreurSaisie
from ..pack import CataloguePacks
from ..structure import STRUCTURE_PAR_DEFAUT, Structure
from .dialogue_preferences import DialoguePreferences
from .onglet_document import OngletDocument, cle_fichier
from .panneau_bibliotheque import PanneauBibliotheque
from .panneaux import ChampTexte
from .recents import FichiersRecents

#: Dossier des exemples livrés avec MOGen (relatif à ce fichier, D16).
DOSSIER_EXEMPLES = Path(__file__).resolve().parent.parent.parent / "exemples"

#: Dossier des dossiers de travail des documents ouverts (D45), par défaut.
DOSSIER_TRAVAIL = DOSSIER_PRINCIPAL / "travail"

#: Filtre de la boîte « Ouvrir » : un ancien document (*.mogen.yaml) choisi
#: ici est converti (D44).
FILTRE_DOCUMENTS = ("Documents MOGen (*.mogen);;"
                    "Anciens documents à convertir (*.mogen.yaml);;"
                    "Tous les fichiers (*)")


# ---------------------------------------------------------------------------
# Page d'accueil (aucun document ouvert)
# ---------------------------------------------------------------------------

class PageAccueil(QWidget):
    """Page affichée sans document ouvert : créer, ouvrir, fichiers récents
    (D40) et bibliothèque des documents (D53).

        ┌──────────────────────────┬───────────────────────────────────┐
        │ MOGen                    │ Bibliothèque                      │
        │ [Nouveau…] [Ouvrir…]     │ [Rechercher…][Préfixe ▾][Nouveau…]│
        │ Récemment ouverts        │ Référence │ Titre │ Rév. │ …      │
        │  PRO012_carter.mogen     │ …                                 │
        └──────────────────────────┴───────────────────────────────────┘

    Signaux :
        nouveauDemande       : bouton « Nouveau document… ».
        ouvrirDemande        : bouton « Ouvrir… ».
        fichierDemande(Path) : clic sur un fichier récent.
    La bibliothèque (``panneau_bibliotheque``) émet ses propres signaux
    (``ouvrirDemande``, ``nouveauDemande``), reliés par la fenêtre.
    """

    nouveauDemande = Signal()
    ouvrirDemande = Signal()
    fichierDemande = Signal(object)

    def __init__(self, bibliotheque: Bibliotheque | None = None) -> None:
        """Paramètres :
            bibliotheque : bibliothèque affichée à droite ; ``None`` : le
                           panneau explique comment la régler (mogen.toml).
        """
        super().__init__()
        exterieur = QHBoxLayout(self)
        exterieur.setContentsMargins(24, 24, 24, 24)
        exterieur.setSpacing(24)
        colonne = QWidget()
        colonne.setMaximumWidth(400)
        disposition = QVBoxLayout(colonne)

        titre = QLabel("MOGen")
        police = titre.font()
        police.setPointSizeF(police.pointSizeF() * 2)
        police.setBold(True)
        titre.setFont(police)
        disposition.addWidget(titre)
        sous_titre = QLabel("Générateur de modes opératoires et procédures")
        sous_titre.setStyleSheet("color: #6b7280;")
        disposition.addWidget(sous_titre)
        disposition.addSpacing(16)

        boutons = QHBoxLayout()
        self.bouton_nouveau = QPushButton("Nouveau document…  (Ctrl+N)")
        self.bouton_nouveau.clicked.connect(self.nouveauDemande)
        self.bouton_ouvrir = QPushButton("Ouvrir…  (Ctrl+O)")
        self.bouton_ouvrir.clicked.connect(self.ouvrirDemande)
        boutons.addWidget(self.bouton_nouveau)
        boutons.addWidget(self.bouton_ouvrir)
        boutons.addStretch()
        disposition.addLayout(boutons)
        disposition.addSpacing(16)

        self.titre_recents = QLabel("Récemment ouverts")
        police = self.titre_recents.font()
        police.setBold(True)
        self.titre_recents.setFont(police)
        disposition.addWidget(self.titre_recents)
        self._zone_recents = QVBoxLayout()
        self._zone_recents.setSpacing(2)
        disposition.addLayout(self._zone_recents)
        #: Boutons des fichiers récents (dans l'ordre affiché), pour les tests.
        self.boutons_recents: list[QCommandLinkButton] = []
        disposition.addStretch(1)
        exterieur.addWidget(colonne)

        # Bibliothèque (D53) : même panneau que le volet, sur la page d'accueil.
        droite = QVBoxLayout()
        titre_bibliotheque = QLabel("Bibliothèque")
        police = titre_bibliotheque.font()
        police.setBold(True)
        police.setPointSizeF(police.pointSizeF() * 1.3)
        titre_bibliotheque.setFont(police)
        droite.addWidget(titre_bibliotheque)
        self.panneau_bibliotheque = PanneauBibliotheque(bibliotheque)
        droite.addWidget(self.panneau_bibliotheque)
        exterieur.addLayout(droite, stretch=1)

    def afficher_recents(self, fichiers: list[Path]) -> None:
        """Remplace la liste des fichiers récents.

        Un fichier absent (déplacé, supprimé, lecteur réseau déconnecté)
        reste affiché mais grisé : il redeviendra accessible si le lecteur
        revient, et sortira de la liste quand d'autres fichiers seront ouverts.
        """
        for bouton in self.boutons_recents:
            self._zone_recents.removeWidget(bouton)
            bouton.deleteLater()
        self.boutons_recents = []
        for chemin in fichiers:
            existe = chemin.is_file()
            bouton = QCommandLinkButton(
                chemin.name, str(chemin.parent) if existe else f"introuvable : {chemin.parent}")
            bouton.setEnabled(existe)
            bouton.setToolTip(str(chemin))
            bouton.clicked.connect(lambda _c=False, c=chemin: self.fichierDemande.emit(c))
            self._zone_recents.addWidget(bouton)
            self.boutons_recents.append(bouton)
        self.titre_recents.setVisible(bool(fichiers))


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
                 bibliotheque: Bibliotheque | None = None) -> None:
        """Paramètres :
            dossier_par_defaut : dossier proposé pour ranger le document.
            packs              : packs installés (liste « Pack ») ; vide ou
                                 ``None`` : pas de choix (règles par défaut).
            pack_defaut        : pack présélectionné.
            bibliotheque       : bibliothèque (numérotation automatique) ou ``None``.
        """
        super().__init__(parent)
        self.bibliotheque = bibliotheque
        #: Vrai si un préfixe seul reçoit le numéro suivant (D48).
        self.numerotation = (bibliotheque is not None
                             and bibliotheque.options.numerotation_automatique)
        self.setWindowTitle("Nouveau document")
        self.setMinimumWidth(520)
        disposition = QVBoxLayout(self)
        formulaire = QFormLayout()
        self.pack: QComboBox | None = None
        if packs:
            self.pack = QComboBox()
            self.pack.addItems(packs)
            if pack_defaut in packs:
                self.pack.setCurrentText(pack_defaut)
            self.pack.setToolTip("Modèle Word et règles du document ; modifiable ensuite "
                                 "dans les métadonnées.")
            formulaire.addRow("Pack :", self.pack)
        self.reference = ChampTexte()
        if self.numerotation:
            self.reference.setPlaceholderText("préfixe seul (ex. PRO : numéro attribué) "
                                              "ou référence complète (ex. PRO013)")
        else:
            self.reference.setPlaceholderText("ex. PRO013")
        self.titre = ChampTexte()
        self.titre.setPlaceholderText("ex. Remplacement du filtre hydraulique")
        self.auteur = ChampTexte()
        self.dossier = ChampTexte(str(dossier_par_defaut))
        parcourir = QPushButton("Parcourir…")
        parcourir.clicked.connect(self._parcourir)
        ligne_dossier = QHBoxLayout()
        ligne_dossier.addWidget(self.dossier)
        ligne_dossier.addWidget(parcourir)
        formulaire.addRow("Référence :", self.reference)
        formulaire.addRow("Titre :", self.titre)
        formulaire.addRow("Auteur :", self.auteur)
        formulaire.addRow("Ranger dans :", ligne_dossier)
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
        dossier = QFileDialog.getExistingDirectory(self, "Ranger le document dans",
                                                   self.dossier.text())
        if dossier:
            self.dossier.setText(dossier)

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
            self.apercu.setText("La référence est obligatoire.")
        elif self.reference_finale() != texte:
            self.apercu.setText(f"Référence attribuée : {self.reference_finale()}\n"
                                f"Fichier créé : {self.chemin_fichier()}")
        else:
            self.apercu.setText(f"Fichier créé : {self.chemin_fichier()}")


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
        self.etiquette_pack = QLabel()  # pack de l'onglet courant
        self.statusBar().addPermanentWidget(self.etiquette_pack)

        self._creer_volet_bibliotheque()
        self._creer_menus()
        self._actualiser_accueil()
        self._mettre_a_jour()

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
        self.action_nouveau = self._action("&Nouveau…", S.New, self.nouveau_document)
        self.action_ouvrir = self._action("&Ouvrir…", S.Open, self.choisir_fichiers)
        self.action_convertir = self._action(
            "&Convertir un ancien document…", None, self.choisir_ancien_dossier,
            "Convertir un dossier de document (ancien format *.mogen.yaml) en fichier .mogen")
        self.action_enregistrer = self._action("&Enregistrer", S.Save,
                                               self._sur_onglet("enregistrer"))
        self.action_recharger = self._action("&Recharger", "F5", self._sur_onglet("recharger"))
        self.action_generer = self._action("&Générer le Word", "Ctrl+G", self.generer_word,
                                           "Produire le document Word avec le pack (Ctrl+G)")
        self.action_generer_pdf = self._action(
            "Générer le &PDF", "Ctrl+Shift+G", self.generer_pdf,
            "Produire le Word puis le PDF, à côté du document (Ctrl+Maj+G)")
        self.action_diffuser = self._action(
            "&Diffuser la révision…", None, self.diffuser_revision,
            "Ranger la révision dans le dossier de diffusion : Word et PDF officiels, copie "
            "figée du document")
        # Préférences (D55) : « Ctrl+, » est le raccourci habituel des préférences.
        self.action_preferences = self._action(
            "Pré&férences…", "Ctrl+,", self.ouvrir_preferences,
            "Moteur PDF, dossiers de la bibliothèque et de diffusion, thème (Ctrl+,)")
        self.action_fermer = self._action("&Fermer l'onglet", "Ctrl+W",
                                          lambda: self.fermer_onglet(self.onglets.currentIndex()))
        self.action_quitter = self._action("&Quitter", "Ctrl+Q", self.close)
        self.action_onglet_suivant = self._action("Onglet suivant", "Ctrl+Tab",
                                                  lambda: self._changer_onglet(+1))
        self.action_onglet_suivant.setShortcuts([QKeySequence("Ctrl+Tab"),
                                                 QKeySequence("Ctrl+PgDown")])
        self.action_onglet_precedent = self._action("Onglet précédent", "Ctrl+Shift+Tab",
                                                    lambda: self._changer_onglet(-1))
        self.action_onglet_precedent.setShortcuts([QKeySequence("Ctrl+Shift+Tab"),
                                                   QKeySequence("Ctrl+PgUp")])

        self.action_annuler = self._action("&Annuler", S.Undo, self._sur_onglet("annuler"))
        self.action_retablir = self._action("&Rétablir", "Ctrl+Y", self._sur_onglet("retablir"))
        self.action_retablir.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence(S.Redo)])

        self.action_ajouter_etape = self._action(
            "+ Étape", "Ctrl+E", self._sur_onglet("ajouter_etape"),
            "Ajouter une étape après l'étape sélectionnée (Ctrl+E)")
        # « + Chapitre » (D37) : nom et niveaux selon le pack de l'onglet
        # courant (voir ``_mettre_a_jour``) ; un menu quand le pack a deux
        # niveaux (Partie, Chapitre).
        self.action_ajouter_groupe = QAction("+ Groupe", self)
        self._menu_groupes = QMenu(self)
        self.action_ajouter_groupe.triggered.connect(self._ajouter_groupe_principal)
        self.action_ajouter_section = QAction("+ Section", self)
        self.action_ajouter_section.setToolTip("Ajouter une section prévue par la structure")
        self._menu_sections = QMenu(self)
        self._menu_sections.aboutToShow.connect(self._remplir_menu_sections)
        self.action_ajouter_section.setMenu(self._menu_sections)
        self.action_ajouter_section.triggered.connect(
            lambda: self._menu_sections.exec(QCursor.pos()))
        self.action_dupliquer = self._action("Dupliquer l'étape", "Ctrl+D",
                                             self._sur_onglet("dupliquer"),
                                             "Dupliquer l'étape sélectionnée (Ctrl+D)")
        self.action_supprimer = self._action("Supprimer", None, self._sur_onglet("supprimer"),
                                             "Supprimer l'étape ou la section sélectionnée")
        self.action_monter = self._action("Monter l'étape", "Alt+Up",
                                          self._sur_onglet("deplacer_selection", -1),
                                          "Monter l'étape (Alt+↑)")
        self.action_descendre = self._action("Descendre l'étape", "Alt+Down",
                                             self._sur_onglet("deplacer_selection", +1),
                                             "Descendre l'étape (Alt+↓)")
        # Texte court dans la barre d'outils (étroite, au-dessus de l'arbre) ;
        # les menus gardent le texte complet. Qt utilise ``iconText`` pour
        # les boutons d'une barre d'outils.
        for action, court in ((self.action_dupliquer, "⧉"), (self.action_supprimer, "✕"),
                              (self.action_monter, "↑"), (self.action_descendre, "↓")):
            action.setIconText(court)

        #: Actions affichées au-dessus de l'arbre de chaque onglet.
        self.actions_arbre = [self.action_ajouter_etape, self.action_ajouter_groupe,
                              self.action_ajouter_section,
                              self.action_dupliquer, self.action_supprimer,
                              self.action_monter, self.action_descendre]

    def _creer_menus(self) -> None:
        """Menus Fichier, Édition et Aide."""
        fichier = self.menuBar().addMenu("&Fichier")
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

        menu_edition = self.menuBar().addMenu("É&dition")
        menu_edition.addAction(self.action_annuler)
        menu_edition.addAction(self.action_retablir)
        menu_edition.addSeparator()
        for action in self.actions_arbre:
            menu_edition.addAction(action)

        aide = self.menuBar().addMenu("&Aide")
        aide.addAction(self._action("À &propos de MOGen", None, self._a_propos))

    def _a_propos(self) -> None:
        QMessageBox.about(
            self, "À propos de MOGen",
            f"<b>MOGen {__version__}</b><br>"
            "Générateur de modes opératoires et procédures.<br><br>"
            "Un onglet par fichier : Ctrl+Tab / Ctrl+Maj+Tab pour passer de l'un à "
            "l'autre, Ctrl+W pour fermer.<br>"
            "Annuler / rétablir : Ctrl+Z / Ctrl+Y, sur le document de l'onglet.<br>"
            "Dans un bloc : Ctrl+B, Ctrl+I, Ctrl+U ; Entrée = retour à la ligne.<br>"
            "Étapes : glisser-déposer dans l'arbre, ou Alt+↑ / Alt+↓.<br>"
            "Bibliothèque des documents : Ctrl+Maj+B (et page d'accueil).<br>"
            "Word : Ctrl+G ; Word et PDF : Ctrl+Maj+G ; Fichier › Diffuser la révision.<br>"
            "Préférences (moteur PDF, dossiers, thème) : Ctrl+,<br><br>"
            "Un document = un fichier .mogen (texte et images). Le Word est écrit à "
            "côté. En cas d'arrêt brutal, MOGen propose de récupérer le travail non "
            "enregistré à l'ouverture suivante.")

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
        """Libellé, menu et visibilité de « + Chapitre » selon le pack de l'onglet."""
        niveaux = onglet.structure.niveaux if onglet is not None else ()
        self.action_ajouter_groupe.setVisible(bool(niveaux))
        if not niveaux:
            return
        bas = niveaux[-1].nom
        self.action_ajouter_groupe.setText(f"+ {bas}")
        self.action_ajouter_groupe.setToolTip(
            f"Ajouter un {bas.lower()} devant l'élément sélectionné : les étapes qui "
            "suivent y entrent")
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
            self._menu_sections.addAction("(toutes les sections sont présentes)").setEnabled(False)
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
        onglets ouverts), apparence (déjà appliquée par l'aperçu de la boîte).
        Bibliothèque et pack par défaut : au prochain démarrage (le volet, la
        page d'accueil et les onglets ouverts gardent la bibliothèque lue au
        démarrage ; la changer en cours de route mélangerait deux index).

        Paramètres :
            configuration          : réglages relus après écriture.
            redemarrage_necessaire : vrai = message « au prochain démarrage ».
        """
        self.configuration = configuration
        self.dossier_diffusion = configuration.dossier_diffusion
        for onglet in self.liste_onglets():
            onglet.dossier_diffusion = self.dossier_diffusion
            onglet._signaler_etat()  # « révision diffusée » dans la barre d'état
        message = "Préférences enregistrées."
        if redemarrage_necessaire:
            message += (" La bibliothèque et le pack par défaut seront pris en compte au "
                        "prochain démarrage de MOGen.")
        self.statusBar().showMessage(message, 10000)
        self._mettre_a_jour()

    # ================================================================ bibliothèque

    def _creer_volet_bibliotheque(self) -> None:
        """Volet « Bibliothèque » (D47) et son action Fichier › Bibliothèque.

        Le volet est masqué au départ ; il est relu chaque fois qu'il devient
        visible (l'index a pu changer : autre fenêtre, ligne de commande).
        """
        self.panneau_bibliotheque = PanneauBibliotheque(self.bibliotheque)
        self.panneau_bibliotheque.ouvrirDemande.connect(self.ouvrir)
        self.panneau_bibliotheque.nouveauDemande.connect(
            lambda: self.nouveau_document(dans_bibliotheque=True))
        self.volet_bibliotheque = QDockWidget("Bibliothèque", self)
        self.volet_bibliotheque.setObjectName("voletBibliotheque")
        self.volet_bibliotheque.setWidget(self.panneau_bibliotheque)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.volet_bibliotheque)
        self.volet_bibliotheque.hide()
        self.volet_bibliotheque.visibilityChanged.connect(
            lambda visible: self.panneau_bibliotheque.afficher() if visible else None)
        # Action fournie par Qt : cochée quand le volet est affiché.
        self.action_bibliotheque = self.volet_bibliotheque.toggleViewAction()
        self.action_bibliotheque.setText("&Bibliothèque")
        self.action_bibliotheque.setShortcut(QKeySequence("Ctrl+Shift+B"))
        self.action_bibliotheque.setStatusTip(
            "Afficher ou masquer la liste des documents de la bibliothèque (Ctrl+Maj+B)")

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
                f"Index de la bibliothèque non mis à jour : {detail}", 8000)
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
                QMessageBox.warning(self, "Ouvrir",
                                    f"{chemin.name} n'est pas un document MOGen "
                                    f"(fichier *{archive.EXTENSION}).")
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
            QMessageBox.warning(self, "Ouvrir", f"Ouverture impossible :\n\n{erreur.diagnostics}")
            return None
        except OSError as erreur:
            QMessageBox.critical(self, "Ouvrir",
                                 f"Dossier de travail impossible à créer dans "
                                 f"{self.racine_travail} :\n{erreur}")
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
            QMessageBox.warning(self, "Ouvrir", f"Ouverture impossible :\n\n{detail}")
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
                date = f" (dernière modification le {moment:%d/%m/%Y à %H:%M})"
            except ValueError:
                pass
        boite = QMessageBox(QMessageBox.Icon.Warning, "Récupération",
                            f"MOGen s'est arrêté sans que {session.archive.name} soit "
                            f"enregistré. Des modifications non enregistrées ont été "
                            f"retrouvées{date}.", parent=self)
        texte = ("Récupérer : le document s'ouvre avec ces modifications ; enregistrez-le "
                 "pour les garder.\nAbandonner : elles sont supprimées définitivement, et "
                 "la dernière version enregistrée s'ouvre.")
        if not session.archive.is_file():
            texte += (f"\n\nAttention : le fichier {session.archive} est introuvable "
                      "(déplacé ou supprimé). Après récupération, l'enregistrement le recréera.")
        boite.setInformativeText(texte)
        recuperer = boite.addButton("Récupérer", QMessageBox.ButtonRole.AcceptRole)
        abandonner = boite.addButton("Abandonner les modifications",
                                     QMessageBox.ButtonRole.DestructiveRole)
        plus_tard = boite.addButton("Plus tard", QMessageBox.ButtonRole.RejectRole)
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
            self, "Dossier de l'ancien document à convertir", str(self._dossier_de_travail()))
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
            QMessageBox.warning(self, "Conversion", str(erreur.diagnostics))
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
            QMessageBox.warning(self, "Conversion", f"Conversion impossible :\n\n{detail}")
            return None
        QApplication.restoreOverrideCursor()
        if self.recents is not None:
            self.recents.retirer(yaml)  # l'ancien fichier n'existera plus
        if not QFile.moveToTrash(str(dossier)):
            QMessageBox.warning(
                self, "Conversion",
                f"{cible.name} a été créé, mais le dossier d'origine n'a pas pu être envoyé "
                f"à la corbeille (lecteur réseau, fichier ouvert dans un autre "
                f"programme…).\n\nVérifiez le nouveau fichier puis supprimez vous-même :\n"
                f"{dossier}")
        self.statusBar().showMessage(f"Converti : {cible.name}", 5000)
        return rapport.archive

    def _confirmer_conversion(self, dossier: Path, cible: Path) -> bool:
        """Demande confirmation avant de convertir ``dossier`` en ``cible``.

        Le nombre de fichiers est montré : le dossier entier part dans
        l'archive puis à la corbeille, il doit donc bien être le dossier du
        document et non un dossier de rangement plus large.
        """
        fichiers = [f for f in dossier.rglob("*") if f.is_file()]
        boite = QMessageBox(QMessageBox.Icon.Question, "Conversion",
                            f"« {dossier.name} » est un document MOGen à l'ancien format "
                            "(un dossier).", parent=self)
        boite.setInformativeText(
            f"Il va être converti en un seul fichier :\n{cible}\n\n"
            f"Ses {len(fichiers)} fichier(s) y sont repris (les Word et PDF générés sont "
            "placés à côté). Le dossier d'origine sera ensuite envoyé à la corbeille.")
        convertir = boite.addButton("Convertir", QMessageBox.ButtonRole.AcceptRole)
        boite.addButton(QMessageBox.StandardButton.Cancel)
        boite.setDefaultButton(convertir)
        boite.exec()
        return boite.clickedButton() is convertir

    def choisir_fichiers(self) -> None:
        """Demande un ou plusieurs documents (.mogen, ou anciens .mogen.yaml) et les ouvre."""
        noms, _filtre = QFileDialog.getOpenFileNames(
            self, "Ouvrir des documents MOGen", str(self._dossier_de_travail()),
            FILTRE_DOCUMENTS)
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
            self.bibliotheque)  # positionnel : des tests remplacent la classe par f(*args)
        while dialogue.exec() == QDialog.DialogCode.Accepted:
            if not dialogue.reference.text().strip():
                QMessageBox.warning(self, "Nouveau document", "La référence est obligatoire.")
                continue
            if self.bibliotheque is not None:
                self.bibliotheque.charger()  # numéro suivant et doublons d'après l'index à jour
            reference = dialogue.reference_finale()
            chemin = dialogue.chemin_fichier()
            if chemin.exists():
                QMessageBox.warning(self, "Nouveau document",
                                    f"Le fichier existe déjà :\n{chemin}")
                continue
            if dans_bibliotheque and not self.bibliotheque.contient(chemin):
                QMessageBox.warning(self, "Nouveau document",
                                    "Ce document est créé depuis la bibliothèque : rangez-le "
                                    f"dans son dossier ou l'un de ses sous-dossiers :\n"
                                    f"{self.bibliotheque.dossier}")
                continue
            # Unicité de la référence dans la bibliothèque (D48).
            autre = (self.bibliotheque.document_portant(reference)
                     if self.bibliotheque is not None and self.bibliotheque.contient(chemin)
                     else None)
            if autre is not None:
                titre = f" (« {autre.titre} »)" if autre.titre else ""
                QMessageBox.warning(self, "Nouveau document",
                                    f"La référence « {reference} » est déjà celle du "
                                    f"document :\n{autre.chemin}{titre}\n\nChoisissez une "
                                    "autre référence.")
                continue
            nom_pack = dialogue.pack_choisi()
            structure = self.structure
            if nom_pack is not None:
                try:
                    structure = self.catalogue.charger(nom_pack).structure
                except ErreurConfiguration as erreur:
                    QMessageBox.warning(self, "Nouveau document",
                                        f"Le pack « {nom_pack} » est invalide :\n\n"
                                        f"{erreur.diagnostics}")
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
                QMessageBox.critical(self, "Nouveau document", f"Création impossible :\n{erreur}")
                continue
            if self.bibliotheque is not None:
                try:
                    self.bibliotheque.noter_reference(reference)  # compteur du préfixe (D48)
                except OSError as erreur:
                    self.statusBar().showMessage(
                        f"Compteur de références non mis à jour : {erreur}", 8000)
            if dans_bibliotheque:
                # Demande de l'auteur (D53) : le document est enregistré dans la
                # bibliothèque et celle-ci est actualisée (documents copiés
                # dans l'Explorateur compris).
                try:
                    self.bibliotheque.actualiser()
                except (ErreurMogen, OSError) as erreur:
                    detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
                    self.statusBar().showMessage(f"Bibliothèque non actualisée : {detail}", 8000)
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
                                "Aucun pack n'est disponible : vérifiez mogen.toml et le "
                                "dossier des packs, puis relancez MOGen.")
            return None
        try:
            from .. import rendu_docx
        except ImportError as erreur:
            QMessageBox.critical(self, titre,
                                 f"Bibliothèque manquante ({erreur.name}) : lancez "
                                 "installer_dependances.bat.")
            return None

        if onglet.est_modifie:
            reponse = QMessageBox.question(
                self, titre,
                "Le document a des modifications non enregistrées.\n"
                f"Enregistrer puis {action} ?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save)
            if reponse != QMessageBox.StandardButton.Save or not onglet.enregistrer():
                return None

        onglet._valider()  # diagnostics et pack à jour (la validation en direct est différée)
        erreurs = [d for d in onglet.diagnostics if d.est_erreur]
        if erreurs or onglet.pack is None:  # pack introuvable = erreur des diagnostics
            QMessageBox.warning(
                self, titre,
                f"Le document contient {len(erreurs)} erreur(s) : corrigez-les (liste des "
                "diagnostics, sous le document) puis recommencez.")
            return None
        return onglet, rendu_docx

    def generer_word(self) -> Path | None:
        """Ctrl+G : produit le document Word du document courant.

        Enregistre d'abord si besoin, refuse s'il reste des erreurs, génère,
        puis propose d'ouvrir le document ou son dossier.

        Retour :
            Fichier écrit, ou ``None`` si la génération n'a pas eu lieu.
        """
        pret = self._document_pret("Générer le Word", "générer le Word")
        if pret is None:
            return None
        onglet, rendu_docx = pret
        # Le Word est écrit à côté du fichier .mogen (D41), pas dans le
        # dossier de travail.
        sortie = rendu_docx.chemin_sortie_par_defaut(onglet.document, onglet.chemin.parent)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rendu_docx.generer_docx(onglet.document, onglet.pack, sortie)
        except ErreurMogen as erreur:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Générer le Word",
                                 f"Le document Word n'a pas pu être produit :\n\n"
                                 f"{erreur.diagnostics}")
            return None
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Document Word écrit : {sortie.name}", 5000)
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
        pret = self._document_pret("Générer le PDF", "générer le PDF")
        if pret is None:
            return None
        onglet, rendu_docx = pret
        docx = rendu_docx.chemin_sortie_par_defaut(onglet.document, onglet.chemin.parent)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            _docx, pdf = conversion_pdf.generer_pdf(onglet.document, onglet.pack, docx,
                                                    self._convertisseur())
        except ErreurMogen as erreur:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Générer le PDF",
                                 f"Le PDF n'a pas pu être produit :\n\n{erreur.diagnostics}")
            return None
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Word et PDF écrits : {pdf.name}", 5000)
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
        titre = "Diffuser la révision"
        onglet = self.onglet_courant
        if onglet is None or onglet.document is None:
            return None
        # Règles propres à la diffusion d'abord : inutile d'enregistrer un
        # document qu'on ne pourra pas diffuser.
        problemes = diffusion.problemes_diffusion(onglet.document, self.dossier_diffusion)
        if problemes:
            QMessageBox.warning(self, titre, "Diffusion impossible :\n\n• "
                                + "\n• ".join(problemes))
            return None
        pret = self._document_pret(titre, "diffuser la révision")
        if pret is None:
            return None
        meta = onglet.document.metadonnees
        cible = diffusion.fichiers_revision(self.dossier_diffusion, meta.reference.strip(),
                                            meta.revision.strip())
        reponse = QMessageBox.question(
            self, titre,
            f"Diffuser la révision {meta.revision} de {meta.reference} ?\n\n"
            "MOGen va produire le Word et le PDF officiels et ranger une copie figée du "
            f"document dans :\n{cible.dossier}\n\n"
            "Une révision diffusée ne change plus : la prochaine modification du document "
            "ouvrira la révision suivante.",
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
                                 f"La révision n'a pas été diffusée :\n\n{erreur.diagnostics}")
            return None
        QApplication.restoreOverrideCursor()
        onglet._signaler_etat()  # barre d'état : « révision diffusée »
        self.statusBar().showMessage(
            f"Révision {meta.revision} diffusée : {resultat.dossier}", 8000)
        self._proposer_ouverture(resultat.docx, pdf=resultat.pdf, titre=titre,
                                 entete=f"Révision {meta.revision} de {meta.reference} "
                                        "diffusée (fichiers en lecture seule) :")
        return resultat

    def _proposer_ouverture(self, chemin: Path, pdf: Path | None = None,
                            titre: str = "Générer le Word", entete: str | None = None) -> None:
        """Boîte « document produit » : ouvrir le Word, le PDF, le dossier, ou fermer.

        Paramètres :
            chemin : document Word écrit.
            pdf    : PDF écrit, s'il y en a un (bouton « Ouvrir le PDF »).
            titre  : titre de la boîte.
            entete : première ligne du message (défaut : « Document Word écrit : »).
        """
        lignes = [entete or ("Word et PDF écrits :" if pdf else "Document Word écrit :"),
                  str(chemin)]
        if pdf is not None:
            lignes.append(str(pdf))
        else:
            lignes += ["", "À l'ouverture, Word propose de mettre à jour les champs : "
                           "répondez Oui pour calculer le sommaire."]
        boite = QMessageBox(QMessageBox.Icon.Information, titre, "\n".join(lignes), parent=self)
        ouvrir_pdf = (boite.addButton("Ouvrir le PDF", QMessageBox.ButtonRole.AcceptRole)
                      if pdf is not None else None)
        ouvrir = boite.addButton("Ouvrir le Word", QMessageBox.ButtonRole.AcceptRole)
        dossier = boite.addButton("Ouvrir le dossier", QMessageBox.ButtonRole.ActionRole)
        boite.addButton("Fermer", QMessageBox.ButtonRole.RejectRole)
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
        self.action_annuler.setText(f"&Annuler : {libelle}" if libelle else "&Annuler")
        libelle = onglet.annulation.libelle_retablir if onglet is not None else None
        self.action_retablir.setEnabled(ouvert and libelle is not None)
        self.action_retablir.setText(f"&Rétablir : {libelle}" if libelle else "&Rétablir")

        possibles = onglet.possibilites() if onglet is not None else {}
        self.action_ajouter_etape.setEnabled(possibles.get("ajouter", False))
        self.action_ajouter_section.setEnabled(possibles.get("ajouter", False))
        self.action_ajouter_groupe.setEnabled(possibles.get("ajouter_groupe", False))
        self._preparer_action_groupe(onglet)
        self.action_dupliquer.setEnabled(possibles.get("dupliquer", False))
        self.action_supprimer.setEnabled(possibles.get("supprimer", False))
        self.action_monter.setEnabled(possibles.get("monter", False))
        self.action_descendre.setEnabled(possibles.get("descendre", False))

        if onglet is None:
            self.setWindowTitle("MOGen")
            self.etat.setText("Aucun document ouvert.")
            return
        marque = " *" if onglet.est_modifie else ""
        self.setWindowTitle(f"MOGen — {onglet.titre_document()}{marque}")
        self.etat.setText(onglet.texte_etat())
