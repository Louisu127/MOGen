"""
onglet_document.py — Un document ouvert dans l'éditeur (un onglet).

Rôle du module
--------------
Tout ce qui concerne **un** fichier ouvert : lecture, affichage, édition,
annulation, enregistrement, surveillance du fichier, diagnostics.

    ┌ onglet ────────────────────────────────────────────────────────┐
    │ [+ Étape][+ Section][⧉][✕][↑][↓]│                               │
    │ arbre du document               │ panneau de l'élément          │
    ├─────────────────────────────────┴───────────────────────────────┤
    │ Diagnostics (n) — clic → sélection de l'élément concerné        │
    └─────────────────────────────────────────────────────────────────┘

La fenêtre principale (``fenetre_principale``) contient un onglet par
fichier ouvert (D29) ; ses menus et raccourcis agissent sur l'onglet
courant en appelant les méthodes publiques de ``OngletDocument``.

L'onglet joue le rôle d'« éditeur » pour les panneaux (contrat décrit dans
``panneaux``) : toute modification passe par ``modifier``, qui mémorise
l'état pour l'annulation, applique la modification, met à jour l'affichage
et relance la validation.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Utilise ``validateur.verifier_fichier`` pour
ouvrir, ``validateur.valider`` pour la validation en direct, ``ecrivain``
pour enregistrer, ``edition`` pour les opérations, ``annulation`` pour
Ctrl+Z / Ctrl+Y. Ne connaît pas la fenêtre : il lui signale ses
changements par des signaux Qt (``etatChange``, ``message``, ``enregistre``).

Conventions
-----------
- Les éléments sont désignés par des **clés** : ``("metadonnees",)``,
  ``("historique",)``, ``("section", i)``, ``("etape", i)``.
- Un onglet est lié à **un** fichier ``.mogen`` pour toute sa durée de vie
  (ouvrir un autre fichier = ouvrir un autre onglet). Chaque onglet a sa propre
  annulation : Ctrl+Z n'agit que sur le document de l'onglet courant.
- Chaque onglet a **son pack** (D35) : celui de la clé « pack: » du document,
  sinon le pack par défaut. Il est recalculé à chaque reconstruction et
  validation (changement de pack, annulation de ce changement). Pack
  introuvable : erreur dans les diagnostics, validation avec le pack par
  défaut, génération impossible.
- « Modifié » = le document en mémoire diffère de celui enregistré
  (comparaison de contenu) : annuler jusqu'à l'état enregistré enlève donc
  l'astérisque.
- Diagnostics affichés = ceux du **lecteur** (forme du fichier, figés
  jusqu'au prochain enregistrement ou rechargement) + ceux du
  **validateur** (recalculés en direct à chaque modification).
- Surveillance du fichier : un enregistrement fait par MOGen lui-même est
  reconnu (même empreinte d'archive) et ignoré ; une modification extérieure
  recharge le document s'il n'a pas de modification en cours, et sinon
  demande quoi faire.

Fichier .mogen et dossier de travail (D41, D42, D45)
----------------------------------------------------
L'onglet reçoit une ``archive.Session`` déjà préparée par la fenêtre (verrou
pris, archive extraite ou travail récupéré). Le cœur travaille sur le
dossier de travail :

- lecture : ``session.document`` (``contenu/document.yaml``) ; les images
  sont relatives à ``session.contenu`` (``document.dossier``) ;
- **copie de sécurité** : ``DELAI_COPIE_TRAVAIL_MS`` après une modification,
  le document est réécrit dans le dossier de travail et la session marquée
  « modifiée » : après un plantage, ce travail est proposé à la récupération ;
- **enregistrer** (Ctrl+S) : réécriture de ``document.yaml`` puis
  reconstruction de l'archive (``Session.enregistrer`` : écriture atomique,
  images inutilisées écartées, D43) ;
- **fermer** : ``fermer`` rend le verrou et supprime le dossier de travail.

« Enregistré » = contenu de l'archive. Pour un travail récupéré, le document
enregistré est relu dans l'archive : l'onglet s'ouvre donc « modifié ».
Les diagnostics nomment l'archive (« PRO-012_carter.mogen:12 »), pas le
``document.yaml`` du dossier de travail.

Bibliothèque et références (D47, D48)
-------------------------------------
Si l'onglet reçoit la bibliothèque et que son fichier y est rangé :

- la référence du document est contrôlée à chaque validation
  (``Bibliotheque.controler_reference``) : hors format = avertissement,
  déjà portée par un autre document = erreur ;
- l'enregistrement est **refusé** si la référence est déjà celle d'un autre
  document (index relu juste avant) ; le message nomme ce document. Le
  travail reste dans le dossier de travail (copie de sécurité) : rien n'est
  perdu, il suffit de changer la référence puis d'enregistrer.
- les références à d'autres documents (``[[doc:DOC012]]``, D50) sont
  contrôlées à chaque validation, que le document soit rangé ou non dans la
  bibliothèque : document cité introuvable = avertissement
  (``Bibliotheque.controler_references_documents``). Les pastilles affichent
  le titre du document cité (``panneaux.libelle_reference``).

Révision diffusée (D49, choix « révision automatique à la modification »)
------------------------------------------------------------------------
Si la révision courante a été diffusée (son ``.mogen`` figé existe dans le
dossier de diffusion, ``diffusion.revision_diffusee``), la **première
modification** propose d'ouvrir la révision suivante :

- « Oui » : la révision suivante (B → C) est ajoutée à l'historique (auteur du
  document, date du jour, objet à remplir), puis la modification est
  appliquée ; Ctrl+Z annule les deux ensemble ;
- « Annuler » : la modification est retirée, le document reste celui de la
  révision diffusée.

Une opération qui ouvre elle-même une nouvelle révision (bouton « Nouvelle
révision » de l'historique) ne pose pas la question. L'annulation (Ctrl+Z)
peut revenir à l'état de la révision diffusée : c'est son contenu exact.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QSplitter,
    QStyle,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import archive, diffusion, edition
from ..annulation import HistoriqueAnnulation
from ..ecrivain import ecrire_fichier, nouvelle_source
from ..erreurs import Cible, Diagnostic, Diagnostics, ErreurConfiguration, ErreurMogen, Position
from ..archive import Session
from ..bibliotheque import Bibliotheque
from ..lecteur import SourceYaml, lire_fichier, lire_texte
from ..modele import Document, Etape, Groupe
from ..pack import CataloguePacks, Pack
from ..structure import Structure
from ..validateur import valider
from .localisation import Cle, Localisation, description_cible, element_de_cle, localiser
from .panneaux import (
    PanneauAccueil,
    PanneauElement,
    PanneauHistorique,
    PanneauMetadonnees,
    zone_defilante,
)

#: Rôle Qt sous lequel chaque ligne de l'arbre stocke la clé de son élément.
ROLE_CLE = Qt.ItemDataRole.UserRole
#: Rôle Qt sous lequel chaque diagnostic stocke son index dans la liste.
ROLE_DIAGNOSTIC = Qt.ItemDataRole.UserRole
#: Rôle Qt qui marque la ligne « Étapes » (racine de la partie opératoire).
ROLE_RACINE_ETAPES = Qt.ItemDataRole.UserRole + 1

#: Délai avant de relire un fichier modifié (ms), le temps que l'autre
#: programme ait fini d'écrire.
DELAI_RECHARGEMENT_MS = 300
#: Délai de validation après une modification (ms) : la frappe n'est pas
#: ralentie, la liste se met à jour dès une courte pause.
DELAI_VALIDATION_MS = 250
#: Délai de la copie de sécurité dans le dossier de travail (ms) après une
#: modification (D45) : assez court pour ne perdre que quelques secondes de
#: travail en cas de plantage, assez long pour ne pas écrire à chaque touche.
DELAI_COPIE_TRAVAIL_MS = 2000


def cle_fichier(chemin: Path) -> str:
    """Clé de comparaison d'un chemin, pour savoir si un fichier est déjà ouvert.

    Chemin absolu sans « .. » ni lien ; sous Windows, casse et séparateurs
    sont aussi uniformisés (``os.path.normcase``), car « D:\\Docs\\a.yaml »
    et « d:/docs/A.yaml » désignent le même fichier.
    """
    try:
        absolu = Path(chemin).resolve()
    except OSError:
        absolu = Path(chemin).absolute()
    return os.path.normcase(str(absolu))


# ---------------------------------------------------------------------------
# Arbre du document (avec glisser-déposer des étapes)
# ---------------------------------------------------------------------------

class ArbreDocument(QTreeWidget):
    """Arbre du document ; étapes et groupes s'y déplacent par glisser-déposer.

    Le glisser-déposer ne déplace jamais les lignes lui-même : il signale le
    déplacement voulu (``deplacementDemande``), l'onglet modifie le
    document, puis reconstruit l'arbre. L'arbre reste ainsi le reflet exact
    du document.
    """

    #: (clé de l'élément déplacé, clé de la ligne visée ou None, mode) ;
    #: mode : « avant », « apres » (sous la ligne visée, ou dans le groupe
    #: visé en premier), « debut » (déposé sur « Introduction ») ou « fin »
    #: (déposé sur « Étapes »).
    deplacementDemande = Signal(object, object, str)

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)

    def dropEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        """Calcule l'indice d'arrivée de l'étape glissée et le signale."""
        source = self.currentItem()
        cible = self.itemAt(evenement.position().toPoint())
        evenement.setDropAction(Qt.DropAction.IgnoreAction)
        evenement.accept()
        if source is None or cible is None:
            return
        cle_source, cle_cible = source.data(0, ROLE_CLE), cible.data(0, ROLE_CLE)
        if not cle_source or cle_source[0] not in ("etape", "groupe"):
            return
        indicateur = self.dropIndicatorPosition()
        if cle_cible and cle_cible[0] in ("etape", "groupe"):
            mode = ("avant" if indicateur == QAbstractItemView.DropIndicatorPosition.AboveItem
                    else "apres")
            self.deplacementDemande.emit(cle_source, cle_cible, mode)
        elif cle_cible == ("introduction",):
            self.deplacementDemande.emit(cle_source, None, "debut")
        elif cible.data(0, ROLE_RACINE_ETAPES):
            self.deplacementDemande.emit(cle_source, None, "fin")


# ---------------------------------------------------------------------------
# Onglet
# ---------------------------------------------------------------------------

class OngletDocument(QWidget):
    """Un fichier ouvert : arbre, panneau d'édition, diagnostics.

    Signaux :
        etatChange : titre, état modifié, diagnostics, sélection ou
                     possibilités d'annulation ont changé (la fenêtre met à
                     jour le libellé de l'onglet, ses actions et sa barre
                     d'état).
        message    : texte bref pour la barre d'état (« Enregistré. »).
        enregistre : le fichier .mogen vient d'être enregistré avec succès (la
                     fenêtre met à jour l'index de la bibliothèque, D47).
    """

    etatChange = Signal()
    message = Signal(str)
    enregistre = Signal()

    def __init__(self, session: Session, structure: Structure,
                 actions_arbre: list[QAction] | None = None,
                 catalogue: CataloguePacks | None = None,
                 bibliotheque: Bibliotheque | None = None,
                 dossier_diffusion: Path | None = None) -> None:
        """Crée l'onglet et lit le document.

        Paramètres :
            session       : dossier de travail du fichier .mogen, préparé par
                            la fenêtre (``Session.ouvrir`` puis ``preparer``).
                            L'onglet le ferme dans ``fermer``. Un
                            ``document.yaml`` illisible ouvre quand même
                            l'onglet, avec ses diagnostics.
            structure     : règles utilisées sans catalogue de packs (tests,
                            configuration invalide) ou en dernier recours.
            actions_arbre : actions de la fenêtre (ajouter, dupliquer…)
                            affichées dans la barre au-dessus de l'arbre et
                            dans son menu contextuel. Elles sont partagées
                            par tous les onglets et agissent sur l'onglet
                            courant.
            catalogue     : packs installés ; ``None`` = pas de pack (règles
                            ``structure``, génération impossible).
            bibliotheque  : bibliothèque des documents (D47) ; ``None`` = pas
                            de contrôle de la référence (D48).
            dossier_diffusion : dossier des révisions diffusées (D49) ;
                            ``None`` = aucune révision n'est considérée
                            comme diffusée.
        """
        super().__init__()
        self.catalogue = catalogue
        self.bibliotheque = bibliotheque
        self.dossier_diffusion = dossier_diffusion
        self.structure_secours = structure
        self.structure = structure            # règles du pack courant
        self.pack: Pack | None = None         # pack du document, si trouvé
        self.probleme_pack: list[Diagnostic] = []
        self.session = session
        #: Fichier .mogen de l'utilisateur (clé de l'onglet, titre, récents).
        self.chemin = session.archive
        #: Empreinte de l'archive telle que MOGen l'a lue ou écrite : un
        #: changement sur le disque avec une autre empreinte vient d'ailleurs.
        self._empreinte = archive.empreinte(self.chemin)
        #: Dossier proposé par « Choisir une image » (contrat ``panneaux``).
        self.dossier_images = self.chemin.parent
        self.document: Document | None = None
        self.source: SourceYaml | None = None
        self.document_enregistre: Document | None = None
        self.diagnostics_lecture: list[Diagnostic] = []
        self.diagnostics: list[Diagnostic] = []
        self.annulation = HistoriqueAnnulation()
        self._panneau_element: PanneauElement | None = None
        self._actions_arbre = list(actions_arbre or [])

        # --- arbre + panneau ------------------------------------------------------
        self.arbre = ArbreDocument()
        self.arbre.setMinimumWidth(240)
        self.arbre.currentItemChanged.connect(self._selection_changee)
        self.arbre.deplacementDemande.connect(self._deposer)
        self.arbre.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.arbre.customContextMenuRequested.connect(self._menu_contextuel)

        # Deux rangées d'outils au-dessus de l'arbre (la colonne est étroite) :
        # les ajouts (« + Étape », « + Chapitre », « + Section ») puis les
        # actions sur la sélection (⧉ ✕ ↑ ↓). Une action dont le texte court
        # commence par « + » est un ajout.
        gauche = QWidget()
        disposition_gauche = QVBoxLayout(gauche)
        disposition_gauche.setContentsMargins(0, 0, 0, 0)
        disposition_gauche.setSpacing(0)
        ajouts = [a for a in self._actions_arbre if a.iconText().startswith("+")]
        autres = [a for a in self._actions_arbre if a not in ajouts]
        for rangee in (ajouts, autres):
            if not rangee:
                continue
            outils = QToolBar()
            outils.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            for action in rangee:
                outils.addAction(action)
            disposition_gauche.addWidget(outils)
        disposition_gauche.addWidget(self.arbre)

        self.zone_panneau = zone_defilante(PanneauAccueil())
        haut = QSplitter(Qt.Orientation.Horizontal)
        haut.addWidget(gauche)
        haut.addWidget(self.zone_panneau)
        haut.setStretchFactor(1, 1)
        haut.setSizes([300, 900])

        # --- diagnostics ----------------------------------------------------------
        self.titre_diagnostics = QLabel("Diagnostics")
        self.liste_diagnostics = QListWidget()
        self.liste_diagnostics.itemActivated.connect(self._diagnostic_choisi)
        self.liste_diagnostics.itemClicked.connect(self._diagnostic_choisi)
        bas = QWidget()
        disposition_bas = QVBoxLayout(bas)
        disposition_bas.setContentsMargins(4, 2, 0, 0)
        disposition_bas.setSpacing(2)
        disposition_bas.addWidget(self.titre_diagnostics)
        disposition_bas.addWidget(self.liste_diagnostics)

        separateur = QSplitter(Qt.Orientation.Vertical)
        separateur.addWidget(haut)
        separateur.addWidget(bas)
        separateur.setStretchFactor(0, 1)
        separateur.setSizes([620, 160])
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(separateur)

        # --- minuteries et surveillance --------------------------------------------
        self._minuterie_validation = QTimer(self)
        self._minuterie_validation.setSingleShot(True)
        self._minuterie_validation.setInterval(DELAI_VALIDATION_MS)
        self._minuterie_validation.timeout.connect(self._valider)

        self._minuterie_travail = QTimer(self)
        self._minuterie_travail.setSingleShot(True)
        self._minuterie_travail.setInterval(DELAI_COPIE_TRAVAIL_MS)
        self._minuterie_travail.timeout.connect(self.copier_travail)

        self.surveillance = QFileSystemWatcher(self)
        self.surveillance.fileChanged.connect(
            lambda _chemin: QTimer.singleShot(DELAI_RECHARGEMENT_MS, self._fichier_change))

        self._lire(cle_a_conserver=None, recupere=session.recuperable)

    # ============================================================ contrat éditeur

    def modifier(self, libelle: str, fonction, regroupement=None,
                 reconstruire: bool = True, selection: Cle | None = None):
        """Applique une modification au document (contrat décrit dans ``panneaux``).

        Paramètres :
            libelle      : nom de l'action (menu Édition › Annuler …).
            fonction     : ``fonction(document)`` qui modifie le document.
            regroupement : clé de regroupement de la frappe (``annulation``).
            reconstruire : refaire arbre et panneau après la modification.
            selection    : clé à sélectionner après reconstruction (défaut :
                           l'élément sélectionné).

        Retour :
            Ce que retourne ``fonction``.
        """
        if self.document is None:
            return None
        diffusee = diffusion.revision_diffusee(self.dossier_diffusion, self.document)
        if diffusee is None:
            self.annulation.memoriser(self.document, libelle, regroupement)
            resultat = fonction(self.document)
        else:
            # Révision diffusée (D49) : la modification est appliquée, puis,
            # si elle n'a pas ouvert elle-même une nouvelle révision, la
            # question est posée. « Annuler » remet la copie prise avant.
            avant = copy.deepcopy(self.document)
            resultat = fonction(self.document)
            if self.document.metadonnees.revision == avant.metadonnees.revision:
                if not self._accepter_revision_suivante(diffusee):
                    self.document = avant
                    # Reconstruction différée : le panneau qui a émis la
                    # modification ne doit pas être détruit pendant son signal.
                    QTimer.singleShot(0, lambda: self._reconstruire(self.cle_courante()))
                    self._signaler_etat()
                    return None
                auteur = str(self.document.metadonnees.obtenir("auteur", "") or "")
                nouvelle = edition.nouvelle_revision(self.document, self.structure,
                                                     auteur=auteur)
                self.message.emit(f"Révision {nouvelle.indice} ouverte : indiquez son objet "
                                  "dans l'historique.")
                reconstruire = True  # historique et métadonnées ont changé
            # Pas de regroupement : la question et la nouvelle révision forment
            # un pas d'annulation à part entière.
            self.annulation.memoriser(avant, libelle)
        if reconstruire:
            self._reconstruire(selection if selection is not None else self.cle_courante())
        else:
            self._rafraichir_libelles()
        self._apres_modification()
        return resultat

    def _accepter_revision_suivante(self, diffusee) -> bool:
        """Question « révision diffusée : ouvrir la suivante ? ». Vrai = oui."""
        meta = self.document.metadonnees
        historique = self.document.historique
        suivante = edition.indice_suivant(historique[-1].indice if historique else None,
                                          self.structure.format_revision)
        date = f" le {diffusee.date:%d/%m/%Y}" if diffusee.date else ""
        reponse = QMessageBox.question(
            self, "Révision diffusée",
            f"La révision {meta.revision} de {meta.reference} a été diffusée{date} : elle ne "
            f"doit plus changer.\n\nOuvrir la révision {suivante} pour faire cette "
            "modification ?\n(Indiquez ensuite l'objet de la révision dans l'historique.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes)
        return reponse == QMessageBox.StandardButton.Yes

    @property
    def diffusion_courante(self):
        """Fichiers de la diffusion de la révision courante, ou ``None`` (non diffusée)."""
        return diffusion.revision_diffusee(self.dossier_diffusion, self.document)

    def focaliser_dernier_bloc(self) -> None:
        """Place le curseur dans le dernier bloc du panneau (après « + Ajouter un bloc »)."""
        if self._panneau_element is not None and self._panneau_element.cartes:
            carte = self._panneau_element.cartes[-1]
            self.zone_panneau.ensureWidgetVisible(carte, 0, 40)
            carte.editeur_texte.setFocus()

    def _apres_modification(self) -> None:
        self._signaler_etat()
        self._minuterie_validation.start()
        self._minuterie_travail.start()  # copie de sécurité différée (D45)

    @property
    def est_modifie(self) -> bool:
        """Vrai si le document diffère de celui enregistré."""
        return self.document is not None and self.document != self.document_enregistre

    # ============================================================ fichier

    def recharger(self) -> None:
        """F5 : relit le fichier .mogen (après confirmation s'il y a des modifications)."""
        if self.confirmer_abandon():
            self._recharger_archive()

    def _recharger_archive(self) -> bool:
        """Réextrait l'archive dans le dossier de travail et relit le document.

        Retour :
            Faux si l'archive est illisible (message affiché, document laissé
            tel quel).
        """
        try:
            self.session.recharger()
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            QMessageBox.warning(self, "Recharger",
                                f"{self.chemin.name} n'a pas pu être relu :\n\n{detail}")
            return False
        self._minuterie_travail.stop()
        self._empreinte = archive.empreinte(self.chemin)
        self.annulation.vider()
        self._lire(cle_a_conserver=self.cle_courante())
        return True

    def _lire(self, cle_a_conserver: Cle | None, recupere: bool = False) -> None:
        """Lit le document du dossier de travail et met à jour tout l'onglet.

        Paramètres :
            cle_a_conserver : élément à resélectionner.
            recupere        : le dossier de travail contient un travail
                              récupéré après plantage : la version enregistrée
                              est alors relue dans l'archive (sinon, c'est le
                              document lu lui-même).
        """
        try:
            resultat = lire_fichier(self.session.document)
            self.document = resultat.document
            self.source = resultat.source
            # Diagnostics du lecteur (forme du fichier) ; ceux du validateur
            # sont recalculés à chaque modification (``_valider``).
            self.diagnostics_lecture = list(
                archive.nommer_diagnostics(resultat.diagnostics, self.chemin))
        except ErreurMogen as erreur:
            self.document = self.source = None
            self.diagnostics_lecture = list(
                archive.nommer_diagnostics(erreur.diagnostics, self.chemin))
        if recupere:
            self.document_enregistre = self._document_de_l_archive()
        else:
            self.document_enregistre = copy.deepcopy(self.document)
        self._surveiller()
        self._reconstruire(cle_a_conserver)
        self._valider()

    def _document_de_l_archive(self) -> Document | None:
        """Document tel qu'enregistré dans l'archive, ou ``None`` (archive absente
        ou illisible : tout le travail récupéré est alors « non enregistré »)."""
        octets = self.session.document_archive()
        if octets is None:
            return None
        try:
            return lire_texte(octets.decode("utf-8-sig"), self.chemin.name).document
        except (ErreurMogen, UnicodeDecodeError):
            return None

    def _surveiller(self) -> None:
        """(Re)place la surveillance du fichier (perdue après un remplacement)."""
        if self.chemin.is_file() and str(self.chemin) not in self.surveillance.files():
            self.surveillance.addPath(str(self.chemin))

    def arreter_surveillance(self) -> None:
        """Cesse de surveiller le fichier (onglet fermé)."""
        if self.surveillance.files():  # Qt avertit si la liste est vide
            self.surveillance.removePaths(self.surveillance.files())

    def _ecrire_travail(self) -> None:
        """Réécrit ``document.yaml`` dans le dossier de travail (réécriture fidèle, D26).

        Exceptions :
            OSError : écriture impossible.
        """
        if self.source is None:
            self.source = nouvelle_source()
        ecrire_fichier(self.document, self.session.document, self.source)

    def copier_travail(self) -> None:
        """Copie de sécurité : écrit le document dans le dossier de travail (D45).

        Appelée ``DELAI_COPIE_TRAVAIL_MS`` après une modification. La session
        est marquée « modifiée » si le document diffère de l'archive : c'est ce
        qui le rend récupérable après un plantage. Un échec n'interrompt pas le
        travail (simple message dans la barre d'état).
        """
        self._minuterie_travail.stop()
        if self.document is None:
            return
        try:
            self._ecrire_travail()
        except OSError as erreur:
            self.message.emit(f"Copie de sécurité impossible : {erreur}")
            return
        self.session.marquer(self.est_modifie)

    def enregistrer(self) -> bool:
        """Enregistre le document dans son fichier .mogen. Vrai si réussi.

        ``document.yaml`` est réécrit dans le dossier de travail (réécriture
        fidèle, D26), puis l'archive est reconstruite (écriture atomique :
        en cas d'échec, l'ancien fichier est intact ; images inutilisées
        écartées, D43).
        """
        if self.document is None:
            return False
        if self._reference_refusee():
            return False
        self._minuterie_travail.stop()
        try:
            self._ecrire_travail()
            self._empreinte = self.session.enregistrer(archive.chemins_figures(self.document))
        except OSError as erreur:
            self.session.marquer(True)  # le travail reste récupérable
            QMessageBox.critical(self, "Enregistrement impossible",
                                 f"{self.chemin.name} n'a pas pu être écrit :\n{erreur}\n\n"
                                 "Vos modifications sont conservées dans MOGen : corrigez le "
                                 "problème (fichier ouvert ailleurs, disque plein, droits) "
                                 "puis enregistrez à nouveau.")
            return False
        self.document_enregistre = copy.deepcopy(self.document)
        # Les diagnostics de forme sont relus depuis le fichier écrit ; le
        # document en mémoire (et l'annulation) est gardé.
        try:
            relu = lire_fichier(self.session.document)
            self.diagnostics_lecture = list(
                archive.nommer_diagnostics(relu.diagnostics, self.chemin))
        except ErreurMogen as erreur:  # ne devrait pas arriver : fichier écrit par MOGen
            self.diagnostics_lecture = list(
                archive.nommer_diagnostics(erreur.diagnostics, self.chemin))
        self._surveiller()
        self._valider()
        self.message.emit(f"{self.chemin.name} enregistré.")
        self.enregistre.emit()
        return True

    def _reference_refusee(self) -> bool:
        """Refus d'enregistrer : référence déjà portée par un autre document (D48).

        Retour :
            Vrai si l'enregistrement doit être refusé (message affiché, copie
            de sécurité écrite pour que rien ne soit perdu).
        """
        if self.bibliotheque is None:
            return False
        try:
            autre = self.bibliotheque.reference_en_double(self.document, self.chemin)
        except OSError:
            return False  # index illisible : le contrôle ne doit pas bloquer le travail
        if autre is None:
            return False
        self.copier_travail()
        self._valider()  # l'erreur apparaît aussi dans les diagnostics
        titre = f" (« {autre.titre} »)" if autre.titre else ""
        QMessageBox.warning(
            self, "Enregistrement refusé",
            f"La référence « {self.document.metadonnees.reference} » est déjà celle du "
            f"document :\n{autre.chemin}{titre}\n\n"
            "Deux documents de la bibliothèque ne peuvent pas porter la même référence. "
            "Changez la référence dans les métadonnées, puis enregistrez. Vos "
            "modifications sont conservées dans MOGen.")
        return True

    def _fichier_change(self) -> None:
        """Le fichier .mogen a changé sur le disque : le nôtre, ou un autre programme ?"""
        self._surveiller()
        actuelle = archive.empreinte(self.chemin)
        if actuelle is None or actuelle == self._empreinte:
            # Fichier absent (en cours de remplacement, ou supprimé : le
            # prochain enregistrement le recréera), ou notre propre écriture.
            return
        if self.est_modifie:
            reponse = QMessageBox.question(
                self, "Fichier modifié ailleurs",
                f"{self.chemin.name} a été modifié par un autre programme.\n\n"
                "Recharger le fichier (vos modifications non enregistrées seront perdues) ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if reponse != QMessageBox.StandardButton.Yes:
                # On garde notre version ; ne pas reposer la question pour ce
                # même changement. Le prochain enregistrement l'écrasera.
                self._empreinte = actuelle
                return
        self._recharger_archive()

    def fermer(self) -> None:
        """Fermeture de l'onglet : surveillance arrêtée, dossier de travail supprimé.

        À appeler **après** ``confirmer_abandon`` : les modifications non
        enregistrées sont perdues (c'est le choix « Ne pas enregistrer »).
        """
        self._minuterie_travail.stop()
        self._minuterie_validation.stop()
        self.arreter_surveillance()
        self.session.fermer()

    def confirmer_abandon(self) -> bool:
        """Propose d'enregistrer les modifications en cours. Vrai = on peut continuer.

        Utilisé avant de recharger, de fermer l'onglet ou la fenêtre.
        """
        if not self.est_modifie:
            return True
        reponse = QMessageBox.question(
            self, "Modifications non enregistrées",
            f"{self.chemin.name} a été modifié. Enregistrer les modifications ?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if reponse == QMessageBox.StandardButton.Save:
            return self.enregistrer()
        return reponse == QMessageBox.StandardButton.Discard

    # ============================================================ pack

    def _actualiser_pack(self) -> None:
        """Retrouve le pack du document et ses règles (D35).

        Appelé avant chaque reconstruction et chaque validation : le pack
        suit donc un changement de pack comme son annulation.
        """
        self.probleme_pack = []
        self.pack = None
        self.structure = self.structure_secours
        if self.catalogue is None or self.document is None:
            return
        try:
            self.pack = self.catalogue.pack_pour(self.document)
            self.structure = self.pack.structure
            return
        except ErreurConfiguration as erreur:
            probleme = Diagnostics()
            for diagnostic in erreur.diagnostics:
                position = Position(self.chemin.name, diagnostic.position.ligne,
                                    diagnostic.position.colonne)
                probleme.erreur(diagnostic.message, position, Cible(("metadonnees",)))
            self.probleme_pack = list(probleme)
        # Pack du document introuvable : règles du pack par défaut si possible.
        if self.document.pack is not None:
            try:
                self.structure = self.catalogue.pack_defaut_charge().structure
            except ErreurConfiguration:
                pass

    def changer_pack(self, nom: str | None) -> None:
        """Change le pack du document (liste « Pack » des métadonnées).

        La métadonnée « type » suit le pack si elle valait le type de l'ancien
        pack (sinon elle est laissée : l'utilisateur l'a choisie). Annulable
        par Ctrl+Z comme toute modification.

        Paramètres :
            nom : nom du pack, ou ``None`` pour le pack par défaut (la clé
                  « pack: » est alors retirée du fichier).
        """
        if self.document is None or nom == self.document.pack:
            return
        ancien_type = self.structure.nom
        nouveau_type = None
        if self.catalogue is not None:
            try:
                nouveau_type = self.catalogue.charger(nom or self.catalogue.pack_defaut).structure.nom
            except ErreurConfiguration:
                nouveau_type = None

        def appliquer(document: Document) -> None:
            document.pack = nom
            meta = document.metadonnees
            if nouveau_type and meta.valeurs.get("type") == ancien_type:
                edition.definir_metadonnee(document, "type", nouveau_type)

        self.modifier("Changement de pack", appliquer)

    def nom_pack_affiche(self) -> str:
        """Texte de la barre d'état : « pack « exemple » » ou « … introuvable »."""
        if self.catalogue is None:
            return "aucun pack (règles par défaut)"
        if self.document is None:
            return ""
        nom = self.catalogue.nom_pour(self.document)
        defaut = "" if self.document.pack else " (par défaut)"
        return f"pack « {nom} »{defaut}" if self.pack is not None else f"pack « {nom} » introuvable"

    # ============================================================ annulation

    def annuler(self) -> None:
        """Ctrl+Z : revient à l'état d'avant la dernière action."""
        if self.document is None:
            return
        precedent = self.annulation.annuler(self.document)
        if precedent is not None:
            self.document = precedent
            self._reconstruire(self.cle_courante())
            self._apres_modification()

    def retablir(self) -> None:
        """Ctrl+Y : refait l'action annulée en dernier."""
        if self.document is None:
            return
        suivant = self.annulation.retablir(self.document)
        if suivant is not None:
            self.document = suivant
            self._reconstruire(self.cle_courante())
            self._apres_modification()

    # ============================================================ structure

    def cle_courante(self) -> Cle | None:
        """Clé de l'élément sélectionné dans l'arbre, ou ``None``."""
        element = self.arbre.currentItem()
        return element.data(0, ROLE_CLE) if element is not None else None

    def _cle_de(self, element) -> Cle | None:
        """Clé (« etape », i) ou (« groupe », i) d'un élément, par identité."""
        document = self.document
        if document is None:
            return None
        nature, liste = (("groupe", document.groupes) if isinstance(element, Groupe)
                         else ("etape", document.etapes))
        return next(((nature, i) for i, e in enumerate(liste) if e is element), None)

    def ajouter_etape(self) -> None:
        """Ajoute une étape : après l'étape sélectionnée, à la fin du groupe
        sélectionné, sinon à la fin du document."""
        if self.document is None:
            return
        cle = self.cle_courante()
        position, position_operatoire = None, None
        if cle and cle[0] == "etape":
            position = cle[1] + 1
        elif cle and cle[0] == "groupe":
            position_operatoire = self.document.etendue_groupe(
                element_de_cle(self.document, cle))[1]
        elif cle == ("introduction",):
            position_operatoire = 0  # juste après l'introduction
        # Titres facultatifs (D39) : l'étape naît sans titre (« Étape n »).
        titre = "" if self.document.titres_etapes_facultatifs else "Nouvelle étape"
        indice = self.modifier(
            "Ajout d'une étape",
            lambda d: edition.nouvelle_etape(d, position, titre,
                                             position_operatoire=position_operatoire),
            reconstruire=False)
        self._reconstruire(("etape", indice))
        QTimer.singleShot(0, self._focaliser_titre)

    def ajouter_groupe(self, niveau: int = 1) -> None:
        """Ajoute un groupe (chapitre…) devant l'élément sélectionné (D37).

        Les éléments qui suivent, jusqu'au groupe suivant, y entrent : pour
        ranger un ancien document, sélectionner la première étape du futur
        chapitre puis « + Chapitre ». Un sous-groupe demandé alors qu'un
        groupe de niveau supérieur est sélectionné se place au début de
        celui-ci. Sans sélection utile : à la fin.
        """
        if self.document is None:
            return
        cle = self.cle_courante()
        selection = element_de_cle(self.document, cle) if cle else None
        if not isinstance(selection, (Etape, Groupe)):
            selection = None
        apres_introduction = cle == ("introduction",)

        def appliquer(document: Document) -> Groupe:
            avant = element_de_cle(document, cle) if selection is not None else None
            if apres_introduction and document.operatoire:
                avant = document.operatoire[0]  # premier groupe du document
            if isinstance(avant, Groupe) and niveau > avant.niveau:
                debut = document.indice_operatoire(avant) + 1
                avant = document.operatoire[debut] if debut < len(document.operatoire) else None
            return edition.nouveau_groupe(document, niveau, avant)

        groupe = self.modifier(f"Ajout : {self.structure.nom_niveau(niveau).lower()}",
                               appliquer, reconstruire=False)
        self._reconstruire(self._cle_de(groupe))
        QTimer.singleShot(0, self._focaliser_titre)

    def _focaliser_titre(self) -> None:
        if self._panneau_element is not None:
            self._panneau_element.champ_titre.setFocus()
            self._panneau_element.champ_titre.selectAll()

    def sections_disponibles(self) -> list[str]:
        """Sections prévues par la structure et absentes du document."""
        if self.document is None:
            return []
        return edition.sections_disponibles(self.document, self.structure)

    def ajouter_section(self, identifiant: str) -> None:
        """Ajoute une section prévue par la structure, à sa place."""
        indice = self.modifier(
            "Ajout d'une section",
            lambda d: edition.nouvelle_section(d, identifiant, self.structure), reconstruire=False)
        self._reconstruire(("section", indice))

    def _deposer(self, cle_source: Cle, cle_cible: Cle | None, mode: str) -> None:
        """Glisser-déposer dans l'arbre : déplace une étape ou un groupe (et son contenu)."""
        document = self.document
        source = element_de_cle(document, cle_source) if document is not None else None
        if source is None:
            return
        if mode == "debut":
            arrivee = 0
        elif cle_cible is None or mode == "fin":
            arrivee = len(document.operatoire)
        else:
            cible = element_de_cle(document, cle_cible)
            if cible is None:
                return
            indice = document.indice_operatoire(cible)
            # Déposé sous une étape : juste après elle ; sur ou sous un groupe :
            # en tête de ce groupe (après son en-tête).
            arrivee = indice if mode == "avant" else indice + 1
        debut, fin = edition.tranche(document, source)
        if debut <= arrivee <= fin:
            return  # à sa place, ou dans son propre contenu
        self.modifier("Déplacement", lambda d: edition.deplacer_element(d, source, arrivee),
                      reconstruire=False)
        self._reconstruire(self._cle_de(source))

    def dupliquer(self) -> None:
        """Duplique l'étape sélectionnée."""
        cle = self.cle_courante()
        if not cle or cle[0] != "etape":
            return
        indice = self.modifier("Duplication d'une étape",
                               lambda d: edition.dupliquer_etape(d, cle[1]), reconstruire=False)
        self._reconstruire(("etape", indice))

    def supprimer(self) -> None:
        """Supprime l'étape, le groupe ou la section sélectionnée, après confirmation."""
        cle = self.cle_courante()
        if self.document is None or not cle or cle[0] not in ("etape", "section", "groupe"):
            return
        element = element_de_cle(self.document, cle)
        if cle[0] == "groupe":
            self._supprimer_groupe(cle, element)
            return
        if cle[0] == "etape":
            nombre = edition.references_vers(self.document, element.identifiant)
            question = f"Supprimer l'étape {cle[1] + 1} « {element.titre} » ?"
            if nombre:
                question += (f"\n\n{nombre} référence(s) vers cette étape deviendront "
                             "invalides (signalées dans les diagnostics).")
        else:
            question = f"Supprimer la section « {element.titre or element.identifiant} » ?"
        reponse = QMessageBox.question(self, "Supprimer", question + "\n\n(Ctrl+Z pour annuler.)")
        if reponse != QMessageBox.StandardButton.Yes:
            return
        if cle[0] == "etape":
            self.modifier("Suppression", lambda d: edition.supprimer_etape(d, cle[1]),
                          reconstruire=False)
        else:
            self.modifier("Suppression", lambda d: d.sections.pop(cle[1]), reconstruire=False)
        liste = self.document.etapes if cle[0] == "etape" else self.document.sections
        restant = len(liste)
        self._reconstruire((cle[0], min(cle[1], restant - 1)) if restant else ("metadonnees",))

    def _supprimer_groupe(self, cle: Cle, groupe: Groupe) -> None:
        """Suppression d'un groupe : avec son contenu, ou l'en-tête seul."""
        nom = self.structure.nom_niveau(groupe.niveau).lower()
        debut, fin = self.document.etendue_groupe(groupe)
        contenu = self.document.operatoire[debut + 1:fin]
        etapes = [e for e in contenu if isinstance(e, Etape)]
        references = sum(edition.references_vers(self.document, e.identifiant) for e in etapes)
        boite = QMessageBox(QMessageBox.Icon.Question, "Supprimer",
                            f"Supprimer le {nom} « {groupe.titre} » ?", parent=self)
        boite.setInformativeText(
            f"Il contient {len(etapes)} étape(s).\n« {nom.capitalize()} seul » garde ses "
            "étapes, qui rejoignent ce qui précède."
            + (f"\nAvec son contenu, {references} référence(s) deviendront invalides."
               if references else "") + "\n\n(Ctrl+Z pour annuler.)")
        avec = boite.addButton("Avec son contenu", QMessageBox.ButtonRole.DestructiveRole)
        seul = boite.addButton(f"{nom.capitalize()} seul", QMessageBox.ButtonRole.AcceptRole)
        boite.addButton(QMessageBox.StandardButton.Cancel)
        boite.exec()
        if boite.clickedButton() not in (avec, seul):
            return
        avec_contenu = boite.clickedButton() is avec
        self.modifier("Suppression", lambda d: edition.supprimer_groupe(
            d, element_de_cle(d, cle), avec_contenu), reconstruire=False)
        restant = len(self.document.groupes)
        self._reconstruire(("groupe", min(cle[1], restant - 1)) if restant
                           else ("etape", 0) if self.document.etapes else ("metadonnees",))

    def deplacer_selection(self, sens: int) -> None:
        """Monte (``sens`` = -1) ou descend (+1) l'étape ou le groupe sélectionné.

        Une étape avance d'une place dans la séquence : franchir un en-tête
        la fait changer de groupe. Un groupe s'échange avec son voisin de même
        niveau, avec tout son contenu.
        """
        cle = self.cle_courante()
        if self.document is None or not cle or cle[0] not in ("etape", "groupe"):
            return
        element = element_de_cle(self.document, cle)
        if cle[0] == "etape":
            position = self.document.indice_operatoire(element) + sens
            if not 0 <= position < len(self.document.operatoire):
                return
            self.modifier("Déplacement d'une étape",
                          lambda d: edition.decaler_etape(d, cle[1], sens), reconstruire=False)
        else:
            if edition.voisin_groupe(self.document, element, sens) is None:
                return
            self.modifier("Déplacement", lambda d: edition.decaler_groupe(
                d, element_de_cle(d, cle), sens), reconstruire=False)
        self._reconstruire(self._cle_de(element))

    def possibilites(self) -> dict[str, bool]:
        """Actions de structure possibles pour la sélection courante.

        Retour :
            Dictionnaire {nom: possible} avec les noms ``ajouter``,
            ``dupliquer``, ``supprimer``, ``monter``, ``descendre`` ; la
            fenêtre active ou grise ses actions en conséquence.
        """
        ouvert = self.document is not None
        cle = self.cle_courante()
        est_etape = bool(ouvert and cle and cle[0] == "etape")
        est_groupe = bool(ouvert and cle and cle[0] == "groupe")
        monter = descendre = False
        # La sélection de l'arbre peut viser un élément qui vient de disparaître
        # (suppression en cours, avant la reconstruction de l'arbre) : dans ce
        # cas, aucun déplacement n'est proposé.
        element = element_de_cle(self.document, cle) if (est_etape or est_groupe) else None
        if element is not None:
            if est_etape:
                position = self.document.indice_operatoire(element)
                monter, descendre = position > 0, position < len(self.document.operatoire) - 1
            else:
                monter = edition.voisin_groupe(self.document, element, -1) is not None
                descendre = edition.voisin_groupe(self.document, element, +1) is not None
        return {
            "ajouter": ouvert,
            "ajouter_groupe": ouvert and bool(self.structure.niveaux),
            "dupliquer": est_etape,
            "supprimer": bool(ouvert and cle and cle[0] in ("etape", "section", "groupe")),
            "monter": monter,
            "descendre": descendre,
        }

    # ============================================================ affichage

    def _menu_contextuel(self, point: QPoint) -> None:
        menu = QMenu(self)
        for action in self._actions_arbre:
            menu.addAction(action)
        menu.exec(self.arbre.viewport().mapToGlobal(point))

    def _reconstruire(self, cle: Cle | None) -> None:
        """Refait l'arbre et le panneau, en gardant si possible la sélection et
        la position de défilement."""
        self._actualiser_pack()  # les panneaux utilisent les règles du pack
        defilement = self.zone_panneau.verticalScrollBar().value()
        meme_element = cle is not None and cle == self.cle_courante()
        self._remplir_arbre()
        if not self.selectionner(cle):
            self._selectionner_premier_element()
        if meme_element:
            QTimer.singleShot(0, lambda: self.zone_panneau.verticalScrollBar().setValue(defilement))
        self._signaler_etat()

    def _remplir_arbre(self) -> None:
        """Reconstruit l'arbre à partir du document courant."""
        self.arbre.blockSignals(True)
        self.arbre.clear()
        self.arbre.blockSignals(False)
        document = self.document
        if document is None:
            self._afficher_panneau(PanneauAccueil(
                "Le document n'a pas pu être lu : voir les diagnostics.\n"
                "Son contenu (document.yaml, dans le fichier .mogen) est endommagé."))
            return

        def ligne(parent, cle: Cle | None, texte: str = "") -> QTreeWidgetItem:
            element = QTreeWidgetItem(parent, [texte])
            element.setData(0, ROLE_CLE, cle)
            drapeaux = Qt.ItemFlag.ItemIsEnabled
            if cle is not None:
                drapeaux |= Qt.ItemFlag.ItemIsSelectable
                if cle[0] == "etape":
                    drapeaux |= Qt.ItemFlag.ItemIsDragEnabled
            else:
                police = element.font(0)
                police.setBold(True)
                element.setFont(0, police)
            element.setFlags(drapeaux)
            return element

        ligne(self.arbre, ("metadonnees",))
        ligne(self.arbre, ("historique",))
        self._groupe_sections = ligne(self.arbre, None)
        for i in range(len(document.sections)):
            ligne(self._groupe_sections, ("section", i))
        self._groupe_etapes = ligne(self.arbre, None)
        self._groupe_etapes.setData(0, ROLE_RACINE_ETAPES, True)
        self._groupe_etapes.setFlags(self._groupe_etapes.flags() | Qt.ItemFlag.ItemIsDropEnabled)
        # Partie opératoire : arbre déduit de la séquence (D37). Chaque ligne
        # est retenue avec son élément, dans l'ordre de la séquence, pour
        # mettre à jour les libellés sans reconstruire.
        self._lignes_operatoire: list[tuple[QTreeWidgetItem, object]] = []
        rangs = {id(e): ("etape", i) for i, e in enumerate(document.etapes)}
        rangs.update({id(g): ("groupe", i) for i, g in enumerate(document.groupes)})

        def ajouter_noeuds(parent, noeuds) -> None:
            for noeud in noeuds:
                element = noeud.element
                item = ligne(parent, rangs[id(element)])
                if isinstance(element, Groupe):
                    police = item.font(0)
                    police.setBold(True)
                    item.setFont(0, police)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled
                                  | Qt.ItemFlag.ItemIsDropEnabled)
                self._lignes_operatoire.append((item, element))
                ajouter_noeuds(item, noeud.enfants)

        # Introduction (D38) : toujours présente en tête, pour pouvoir y
        # ajouter des blocs même quand elle est vide.
        self._ligne_introduction = ligne(self._groupe_etapes, ("introduction",))
        ajouter_noeuds(self._groupe_etapes, document.arbre_operatoire())
        # L'ordre de parcours de l'arbre est celui de la séquence.
        self._rafraichir_libelles()
        self.arbre.expandAll()

    def _rafraichir_libelles(self) -> None:
        """Met à jour les textes de l'arbre, sans reconstruire."""
        document = self.document
        if document is None or self.arbre.topLevelItemCount() == 0:
            self._signaler_etat()
            return
        # Ajout ou suppression d'étape/section : l'arbre n'a pas encore le
        # bon nombre de lignes. L'appelant le reconstruit juste après
        # (``_reconstruire``), qui refait aussi les libellés.
        lignes = getattr(self, "_lignes_operatoire", [])
        if (self._groupe_sections.childCount() != len(document.sections)
                or len(lignes) != len(document.operatoire)
                or any(e is not d for (_l, e), d in zip(lignes, document.operatoire))):
            self._signaler_etat()
            return
        self.arbre.topLevelItem(0).setText(0, "Métadonnées")
        self.arbre.topLevelItem(1).setText(0, f"Historique ({len(document.historique)})")
        self._groupe_sections.setText(0, f"Sections ({len(document.sections)})")
        for i, section in enumerate(document.sections):
            definition = self.structure.section(section.identifiant)
            defaut = definition.titre_defaut if definition else f"[{section.identifiant or '?'}]"
            self._groupe_sections.child(i).setText(0, section.titre or defaut)
        self._groupe_etapes.setText(0, f"Étapes ({len(document.etapes)})")
        nombre = len(document.introduction)
        self._ligne_introduction.setText(
            0, f"Introduction ({nombre} bloc{'s' if nombre > 1 else ''})" if nombre
            else "Introduction (vide)")
        numeros = document.numeros(self.structure.numerotation)
        for item, element in lignes:
            numero = numeros[id(element)]
            if isinstance(element, Groupe):
                nom = self.structure.nom_niveau(element.niveau)
                item.setText(0, f"{nom} {numero} · {element.titre or '(sans titre)'}")
            elif element.titre.strip():
                item.setText(0, f"{numero}. {element.titre}")
            elif document.titres_etapes_facultatifs:
                item.setText(0, f"Étape {numero}")  # titre au rendu (D39)
            else:
                item.setText(0, f"{numero}. (sans titre)")
        self._signaler_etat()

    def _element_de_cle(self, cle: Cle) -> QTreeWidgetItem | None:
        """Ligne de l'arbre portant la clé donnée, ou ``None``."""
        pile = [self.arbre.topLevelItem(i) for i in range(self.arbre.topLevelItemCount())]
        while pile:
            element = pile.pop()
            if element.data(0, ROLE_CLE) == cle:
                return element
            pile.extend(element.child(i) for i in range(element.childCount()))
        return None

    def selectionner(self, cle: Cle | None) -> bool:
        """Sélectionne la ligne d'une clé et affiche son panneau ; vrai si elle existe."""
        if cle is None:
            return False
        element = self._element_de_cle(cle)
        if element is None:
            return False
        if self.arbre.currentItem() is element:
            self._selection_changee(element, None)  # même ligne : on refait le panneau
        else:
            self.arbre.setCurrentItem(element)
        return True

    def _selectionner_premier_element(self) -> None:
        if self.document is None:
            return
        if not (self.document.etapes and self.selectionner(("etape", 0))):
            self.selectionner(("metadonnees",))

    def _selection_changee(self, element: QTreeWidgetItem | None, _ancien) -> None:
        """Affiche dans le panneau central l'élément choisi dans l'arbre."""
        self._signaler_etat()
        if element is None or self.document is None:
            return
        cle = element.data(0, ROLE_CLE)
        if cle is None:
            return
        self.annulation.couper_regroupement()
        self._panneau_element = None
        if cle == ("metadonnees",):
            panneau = PanneauMetadonnees(self)
        elif cle == ("introduction",):
            panneau = self._panneau_element = PanneauElement(self, cle)
        elif cle == ("historique",):
            panneau = PanneauHistorique(self)
        else:
            panneau = self._panneau_element = PanneauElement(self, cle)
        self._afficher_panneau(panneau)

    def _afficher_panneau(self, panneau) -> None:
        ancien = self.zone_panneau.takeWidget()
        if ancien is not None:
            ancien.deleteLater()
        panneau.setContentsMargins(12, 8, 12, 8)
        self.zone_panneau.setWidget(panneau)

    # ============================================================ diagnostics

    def _valider(self) -> None:
        """Recalcule les diagnostics : lecture (figés) + validation (en direct)."""
        self._actualiser_pack()
        diagnostics = list(self.diagnostics_lecture) + list(self.probleme_pack)
        if self.document is not None:
            diagnostics += list(valider(self.document, self.structure))
            if self.bibliotheque is not None:  # format et unicité de la référence (D48)
                diagnostics += list(self.bibliotheque.controler_reference(self.document,
                                                                         self.chemin))
                # Documents cités par [[doc:…]] (D50) : avertissement s'ils sont introuvables.
                diagnostics += list(self.bibliotheque.controler_references_documents(
                    self.document, self.chemin))
        self.diagnostics = diagnostics
        self._remplir_diagnostics()
        self._signaler_etat()

    def _remplir_diagnostics(self) -> None:
        """Affiche les diagnostics, erreurs d'abord."""
        self.liste_diagnostics.clear()
        style = self.style()
        icone_erreur = style.standardIcon(QStyle.StandardPixmap.SP_MessageBoxCritical)
        icone_avert = style.standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning)
        ordre = sorted(range(len(self.diagnostics)),
                       key=lambda i: not self.diagnostics[i].est_erreur)
        for indice in ordre:
            diagnostic = self.diagnostics[indice]
            if diagnostic.cible is not None and self.document is not None:
                prefixe = description_cible(self.document, diagnostic.cible,
                                            self.structure) + " : "
            elif diagnostic.position.ligne is not None:
                prefixe = f"ligne {diagnostic.position.ligne} : "
            else:
                prefixe = ""
            element = QListWidgetItem(
                icone_erreur if diagnostic.est_erreur else icone_avert,
                prefixe + diagnostic.message)
            element.setData(ROLE_DIAGNOSTIC, indice)
            element.setToolTip(str(diagnostic))
            self.liste_diagnostics.addItem(element)
        nombre = len(self.diagnostics)
        self.titre_diagnostics.setText(
            f"Diagnostics ({nombre})" if nombre else "Diagnostics — aucun problème")

    def _diagnostic_choisi(self, element: QListWidgetItem) -> None:
        """Sélectionne l'élément concerné par un diagnostic."""
        if self.document is None:
            return
        diagnostic = self.diagnostics[element.data(ROLE_DIAGNOSTIC)]
        localisation = diagnostic.cible or localiser(self.document, diagnostic.position.ligne)
        if localisation is None or not self.selectionner(localisation.cle):
            return
        self._montrer_bloc(localisation)

    def _montrer_bloc(self, localisation: Localisation) -> None:
        panneau = self._panneau_element
        if panneau is None or localisation.bloc is None:
            return
        if 0 <= localisation.bloc < len(panneau.cartes):
            carte = panneau.cartes[localisation.bloc]
            QTimer.singleShot(0, lambda: self.zone_panneau.ensureWidgetVisible(carte, 0, 40))
            carte.surligner()

    # ============================================================ libellés et état

    def _signaler_etat(self) -> None:
        self.etatChange.emit()

    def titre_onglet(self) -> str:
        """Texte de l'onglet : référence (ou nom du fichier), « * » si modifié."""
        reference = self.document.metadonnees.reference if self.document is not None else None
        nom = reference or self.chemin.name.removesuffix(archive.EXTENSION)
        return f"{nom} *" if self.est_modifie else nom

    def titre_document(self) -> str:
        """« référence · titre » (titre de la fenêtre), ou le nom du fichier."""
        if self.document is None:
            return self.chemin.name
        meta = self.document.metadonnees
        libelle = " · ".join(v for v in (meta.reference, meta.titre) if v)
        return libelle or self.chemin.name

    def texte_etat(self) -> str:
        """Ligne de la barre d'état : fichier, contenu, bilan des diagnostics."""
        bilan = Diagnostics(self.diagnostics)
        if not self.diagnostics:
            texte_diag = "aucun problème détecté"
        else:
            texte_diag = (f"{len(bilan.erreurs)} erreur(s), "
                          f"{len(bilan.avertissements)} avertissement(s)")
        contenu = ""
        if self.document is not None:
            contenu = (f" — {len(self.document.sections)} section(s), "
                       f"{len(self.document.etapes)} étape(s)")
        modifie = " — modifié, non enregistré" if self.est_modifie else ""
        diffusee = " — révision diffusée" if self.diffusion_courante is not None else ""
        return f"{self.chemin.name}{contenu} — {texte_diag}{diffusee}{modifie}"
