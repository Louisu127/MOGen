"""
panneaux.py — Widgets d'édition du panneau central de l'interface.

Rôle du module
--------------
Construire, pour l'élément sélectionné dans l'arbre, la vue qui permet de
le modifier :

    PanneauAccueil      panneau sans élément (fichier illisible…)
    PanneauMetadonnees  champs de « metadonnees »
    PanneauHistorique   tableau des révisions, « Nouvelle révision »
    PanneauElement      section ou étape : titre, identifiant, blocs, figures
        CarteBloc       un bloc : type, barre de mise en forme, ↑ ↓ ⧉ ✕, texte
        CarteSchema     un schéma bloc (D68) : aperçu, légende, ↑ ↓ ⧉ ✕,
                        « Modifier le schéma… » (``schema_bloc.py``)
            EditeurBloc texte mis en forme (WYSIWYG restreint, D20)
            DialogueReferenceDocument  « → Document… » : recherche d'un document
                        de la bibliothèque par titre ou référence (D50)
        PanneauFigures  figures d'une étape (D58) : disposition, ajout par
                        bouton, collage (Ctrl+V) ou glisser-déposer
            CarteFigure miniature (retouches comprises), titre, ↑ ↓, retoucher
                        (rotation, recadrage : ``retouche.py``, D59), changer
                        l'image, retirer

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Les panneaux **ne modifient jamais le document
directement** : ils passent par l'objet ``editeur`` reçu à la création
(l'onglet du document, ``onglet_document.OngletDocument``), qui mémorise
l'état pour l'annulation, applique la modification, marque le document
modifié et relance la validation.

Contrat attendu de ``editeur`` :
    editeur.document          Document en cours
    editeur.structure         Structure (types de blocs, sections…)
    editeur.modifier(libelle, fonction, regroupement=None, reconstruire=True)
        applique ``fonction(document)`` ; ``regroupement`` : voir
        ``annulation`` ; ``reconstruire`` : refaire l'arbre et le panneau
        (faux pendant la frappe, pour ne pas perdre le curseur).
    editeur.catalogue         CataloguePacks ou None (pas de choix de pack)
    editeur.changer_pack(nom) change le pack du document (None = par défaut)
    editeur.dossier_images    dossier proposé par « Choisir une image » ;
                              mis à jour avec le dossier de l'image choisie
    editeur.pack              (facultatif) pack du document ou None : sert à
                              afficher la disposition des figures du pack (D58)
    editeur.focaliser_derniere_figure()  (facultatif) curseur dans le titre de
                              la dernière figure, après un ajout (D58)
    editeur.bibliotheque      (facultatif) bibliothèque des documents ou None :
                              titre des documents cités dans les pastilles,
                              recherche de « → Document… » (D50)

Conventions
-----------
- Un élément est retrouvé dans le document **par sa clé** (``("etape", 2)``)
  et l'indice de bloc, jamais par une référence Python gardée : après une
  annulation, le document est un autre objet.
- Les couleurs ne servent qu'à la lisibilité de l'interface, sans lien avec
  la charte Word.
- Les champs texte et l'éditeur de bloc laissent passer Ctrl+Z / Ctrl+Y à
  la fenêtre : l'annulation est globale (D28), pas propre à chaque champ.
"""

from __future__ import annotations

import copy
import datetime
from pathlib import Path
from typing import Callable

from PySide6.QtCore import (
    QT_TRANSLATE_NOOP,
    QBuffer,
    QCoreApplication,
    QEvent,
    QIODevice,
    QMimeData,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPixmap,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QColorDialog,
    QGridLayout,
    QWidgetAction,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import edition, liste_references, rendu_docx
from .. import schema as geometrie_schema
from ..balisage import analyser, serialiser
from ..modele import (
    DISPOSITIONS_FIGURES,
    Bloc,
    Document,
    Reference,
    Schema,
    Segment,
    Style,
    identifiant_etape_valide,
)
from ..pack import PALETTE_PAR_DEFAUT
from ..validateur import EXTENSIONS_IMAGES
from .conversion_texte import (
    SEPARATEUR_LIGNE,
    est_pastille,
    etendue_pastille,
    format_pour_styles,
    format_saisie,
    inserer_reference,
    lire_document,
    remplir_document,
    styles_du_format,
)
from .icones import poser
from .localisation import Cle, element_de_cle
from .retouche import DialogueRetouche, charger_image, image_retouchee, mesureur_police
from .schema_bloc import DialogueSchema, image_schema_qt

#: Couleur de repère de chaque type de bloc connu (bandeau de la carte).
COULEURS_TYPES = {
    "explication": "#8a8f98",
    "remarque": "#1e73be",
    "attention": "#e08a00",
    "danger": "#c62828",
}
#: Couleur d'un type sans couleur prévue.
COULEUR_TYPE_INCONNU = "#b0b0b0"

#: Cadre de la miniature d'une figure, en pixels : taille **fixe**, pour que
#: les titres des cartes de figures restent alignés quelle que soit l'image.
LARGEUR_MINIATURE = 240
HAUTEUR_MINIATURE = 160

#: Disposition des figures d'une étape (D58) : valeur du fichier → libellé.
#: Libellés marqués pour la traduction, traduits à l'affichage (D72, ``_traduire``).
LIBELLES_DISPOSITION = {"dessous": QT_TRANSLATE_NOOP("panneaux", "Sous le texte"),
                        "cote": QT_TRANSLATE_NOOP("panneaux", "À côté du texte")}

#: Type MIME interne du presse-papiers : contenu de bloc en balisage MOGen,
#: pour que copier-coller entre blocs conserve styles et pastilles.
MIME_CONTENU = "application/x-mogen-contenu"

#: Filtre de la boîte de choix d'image (formats acceptés par le validateur).
FILTRE_IMAGES = QT_TRANSLATE_NOOP("panneaux",
                                  "Images (*.jpg *.jpeg *.png *.gif *.bmp *.tif *.tiff)")


def _traduire(texte: str) -> str:
    """Traduction d'une constante marquée ``QT_TRANSLATE_NOOP("panneaux", …)`` (D72 :
    une constante de module est calculée à l'import, avant que la langue soit installée)."""
    return QCoreApplication.translate("panneaux", texte)


# ---------------------------------------------------------------------------
# Libellé des références (pastilles)
# ---------------------------------------------------------------------------

def libelle_reference(document: Document, reference: Reference,
                      numerotation: str = "continue",
                      bibliotheque=None, element: str | None = None) -> tuple[str, bool]:
    """Texte d'une pastille de référence et existence de sa cible.

    Paramètres :
        numerotation : mode de numérotation du pack (« 2 » ou « 1.2 », D37).
        bibliotheque : bibliothèque des documents (``bibliotheque.Bibliotheque``)
                       ou ``None`` : sert aux références vers un autre document
                       (D50), affichées avec le titre du document cité.
        element      : nom de l'élément en minuscules selon le type de
                       document (« tâche », D62) ; ``None`` = « étape » (traduit).

    Retour :
        (texte, trouvée). Exemples : (« étape 1 · Consigner la machine », True),
        (« étape ? · serrage », False), (« DOC012 · Graissage du palier », True),
        (« DOC099 · introuvable », False). Sans bibliothèque, une référence
        vers un autre document est affichée seule et considérée comme trouvée
        (rien ne permet de la vérifier).
    """
    if element is None:
        element = QCoreApplication.translate("panneaux", "étape")
    if reference.est_externe:
        if bibliotheque is None:
            return reference.document, True
        fiche = bibliotheque.document_portant(reference.document)
        if fiche is None:
            return QCoreApplication.translate(
                       "panneaux", "{document} · introuvable").format(document=reference.document), False
        return (f"{reference.document} · {fiche.titre}" if fiche.titre
                else reference.document), True
    etape = document.etape_par_identifiant(reference.etape)
    if etape is None:
        return f"{element} ? · {reference.etape}", False
    numero = document.numero_affiche(etape, numerotation)
    if not etape.titre.strip():
        return f"{element} {numero}", True  # étape sans titre (D39)
    return f"{element} {numero} · {etape.titre}", True


# ---------------------------------------------------------------------------
# Petits widgets
# ---------------------------------------------------------------------------

def _laisser_passer_annulation(evenement: QEvent) -> bool:
    """Vrai si l'événement est un raccourci Annuler/Rétablir à laisser à la fenêtre.

    Les champs de saisie Qt gèrent eux-mêmes Ctrl+Z ; on les en empêche pour
    que l'annulation reste globale et cohérente avec le document (D28).
    """
    return (evenement.type() == QEvent.Type.ShortcutOverride
            and (evenement.matches(QKeySequence.StandardKey.Undo)
                 or evenement.matches(QKeySequence.StandardKey.Redo)))


class ChampTexte(QLineEdit):
    """Champ d'une ligne dont Ctrl+Z / Ctrl+Y vont à l'annulation globale."""

    def event(self, evenement: QEvent) -> bool:  # noqa: D401 (nom imposé par Qt)
        if _laisser_passer_annulation(evenement):
            evenement.ignore()
            return False
        return super().event(evenement)


def _titre_panneau(texte: str) -> QLabel:
    """Grand titre en haut d'un panneau."""
    etiquette = QLabel(texte)
    police = etiquette.font()
    police.setPointSizeF(police.pointSizeF() * 1.45)
    police.setBold(True)
    etiquette.setFont(police)
    etiquette.setWordWrap(True)
    return etiquette


def _texte_discret(texte: str) -> QLabel:
    """Petit texte gris (identifiants, indications)."""
    etiquette = QLabel(texte)
    etiquette.setStyleSheet("color: #6b7280;")
    etiquette.setWordWrap(True)
    return etiquette


def _bouton_outil(texte: str, aide: str, action: Callable[[], None],
                  icone: str | None = None) -> QToolButton:
    """Petit bouton qui ne prend pas le focus (la sélection du texte est gardée).

    Paramètres :
        texte  : texte du bouton (affiché sans icône ; gardé avec une icône,
                 pour les lecteurs d'écran et les tests).
        aide   : infobulle (seule explication d'un bouton en icône seule).
        action : fonction appelée au clic (sans argument).
        icone  : nom d'icône (``icones.FICHIERS``) : le bouton n'affiche
                 alors que l'icône (D70).
    """
    bouton = QToolButton()
    bouton.setText(texte)
    bouton.setToolTip(aide)
    if icone is not None:
        poser(bouton, icone, icone_seule=True)
    bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    # « clicked » transmet l'état coché du bouton ; ``action`` ne le reçoit
    # pas : une action écrite « lambda s=style: … » verrait sinon son
    # paramètre remplacé par True/False (bouton à bascule).
    bouton.clicked.connect(lambda _coche=False: action())
    return bouton


def _grand_champ(champ: QLineEdit) -> QLineEdit:
    """Agrandit et met en gras la police d'un champ (titres)."""
    police = champ.font()
    police.setPointSizeF(police.pointSizeF() * 1.35)
    police.setBold(True)
    champ.setFont(police)
    return champ


# ---------------------------------------------------------------------------
# Panneaux simples
# ---------------------------------------------------------------------------

class PanneauAccueil(QWidget):
    """Panneau affiché quand aucun document n'est ouvert."""

    def __init__(self, message: str = "") -> None:
        super().__init__()
        disposition = QVBoxLayout(self)
        disposition.addStretch()
        titre = _titre_panneau("MOGen")
        titre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        disposition.addWidget(titre)
        indication = _texte_discret(
            message or self.tr("Fichier › Nouveau (Ctrl+N) ou Fichier › Ouvrir (Ctrl+O)."))
        indication.setAlignment(Qt.AlignmentFlag.AlignCenter)
        disposition.addWidget(indication)
        disposition.addStretch()


def lire_date(texte: str):
    """Date AAAA-MM-JJ → ``datetime.date`` ; sinon le texte tel quel.

    Un texte qui n'est pas une date est gardé : le validateur le signalera,
    et l'utilisateur ne perd pas ce qu'il est en train de taper.
    """
    try:
        return datetime.date.fromisoformat(texte.strip())
    except ValueError:
        return texte


#: Libellés affichés des métadonnées connues. Les clés du fichier restent sans
#: accent (D10 : clés YAML simples à taper) ; seul l'affichage est francisé.
#: Une métadonnée absente de cette table s'affiche sous le nom de sa clé.
LIBELLES_METADONNEES = {
    "reference": QT_TRANSLATE_NOOP("panneaux", "Référence"),
    "titre": QT_TRANSLATE_NOOP("panneaux", "Titre"),
    "type": QT_TRANSLATE_NOOP("panneaux", "Type"),
    "revision": QT_TRANSLATE_NOOP("panneaux", "Révision"),
    "auteur": QT_TRANSLATE_NOOP("panneaux", "Auteur"),
    "date": QT_TRANSLATE_NOOP("panneaux", "Date"),
    "verificateur": QT_TRANSLATE_NOOP("panneaux", "Vérificateur"),
    "approbateur": QT_TRANSLATE_NOOP("panneaux", "Approbateur"),
}


class PanneauMetadonnees(QWidget):
    """Champs de la section « metadonnees » (prévus par la structure + autres)."""

    def __init__(self, editeur) -> None:
        super().__init__()
        self.editeur = editeur
        document, structure = editeur.document, editeur.structure
        disposition = QVBoxLayout(self)
        disposition.addWidget(_titre_panneau(self.tr("Métadonnées")))
        disposition.addWidget(_texte_discret(
            self.tr("* champ obligatoire. La révision et sa date se mettent à jour avec « "
                    "Nouvelle révision » dans l'historique.")))

        formulaire = QFormLayout()
        formulaire.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.choix_pack = self._liste_packs(editeur)
        if self.choix_pack is not None:
            formulaire.addRow(self.tr("Pack :"), self.choix_pack)
        # Option du document (D39) : clé « options: » du fichier, pas une
        # métadonnée (elle n'apparaît pas dans le Word).
        self.titres_facultatifs = QCheckBox(self.tr("Titres d'étape facultatifs"))
        self.titres_facultatifs.setChecked(document.titres_etapes_facultatifs)
        self.titres_facultatifs.setToolTip(
            self.tr("Un élément sans titre est titré « {nom_element} n » dans le document.").format(
                nom_element=structure.nom_element))
        self.titres_facultatifs.toggled.connect(lambda coche: editeur.modifier(
            self.tr("Titres d'étape facultatifs"),
            lambda d: setattr(d, "titres_etapes_facultatifs", coche)))
        formulaire.addRow(self.tr("Options :"), self.titres_facultatifs)
        valeurs = document.metadonnees.valeurs
        noms = list(structure.metadonnees_prevues) + [
            n for n in valeurs if n not in structure.metadonnees_prevues]
        types = list(getattr(editeur, "types_document", None) or [])
        for nom in noms:
            valeur = valeurs.get(nom)
            if nom == "type" and types:
                # Type du document (D57) : choisi parmi ceux du pack.
                champ = self._liste_types(types, valeur)
                etiquette = _traduire(LIBELLES_METADONNEES["type"])
                if nom in structure.metadonnees_obligatoires:
                    etiquette += " *"
                formulaire.addRow(f"{etiquette} :", champ)
                continue
            champ = ChampTexte("" if valeur is None else str(valeur))
            if nom == "date":
                champ.setPlaceholderText("AAAA-MM-JJ")
            champ.textEdited.connect(lambda texte, n=nom: self._modifier(n, texte))
            champ.setToolTip(self.tr("Clé dans le fichier : {nom}").format(nom=nom))
            etiquette = _traduire(LIBELLES_METADONNEES[nom]) if nom in LIBELLES_METADONNEES else nom
            if nom in structure.metadonnees_obligatoires:
                etiquette += " *"
            if nom not in structure.metadonnees_prevues:
                etiquette += self.tr(" (non prévu)")
            formulaire.addRow(f"{etiquette} :", champ)
        disposition.addLayout(formulaire)
        disposition.addStretch()

    @staticmethod
    def _liste_packs(editeur) -> QComboBox | None:
        """Liste déroulante du pack du document (D35), ou ``None`` sans catalogue.

        Entrées : « Par défaut (nom) » — pas de clé « pack: » dans le
        fichier —, puis chaque pack installé. Un pack indiqué par le fichier
        mais absent du poste est ajouté avec la mention « introuvable »,
        pour que la liste montre la situation réelle.
        """
        catalogue = getattr(editeur, "catalogue", None)
        if catalogue is None:
            return None
        actuel = editeur.document.pack
        liste = QComboBox()
        liste.addItem(QCoreApplication.translate(
                          "PanneauMetadonnees", "Par défaut ({pack_defaut})").format(
                          pack_defaut=catalogue.pack_defaut), None)
        for nom in catalogue.noms():
            liste.addItem(nom, nom)
        if actuel is not None and liste.findData(actuel) < 0:
            liste.addItem(QCoreApplication.translate(
                              "PanneauMetadonnees", "{actuel} (introuvable sur ce poste)").format(
                              actuel=actuel), actuel)
        liste.setCurrentIndex(max(0, liste.findData(actuel)))
        liste.setToolTip(QCoreApplication.translate(
                             "PanneauMetadonnees", "Pack du document : modèle Word et règles "
                                                   "(clé « pack: » du fichier). Le document est "
                                                   "revérifié avec les règles du pack choisi."))
        liste.activated.connect(lambda indice: editeur.changer_pack(liste.itemData(indice)))
        return liste

    def _liste_types(self, types: list[tuple[str, str]], valeur) -> QComboBox:
        """Liste déroulante « Type » : types du pack du document (D57).

        Chaque entrée montre le libellé (« Procédure ») ; la valeur écrite
        dans le fichier est le nom du type (« procedure »). Une valeur que le
        pack ne connaît pas, ou une valeur vide, est ajoutée en tête pour que
        la liste montre la situation réelle (le diagnostic l'explique).
        """
        liste = QComboBox()
        self.choix_type = liste
        actuel = "" if valeur is None else str(valeur)
        noms = [nom for nom, _libelle in types]
        if not actuel:
            liste.addItem(self.tr("(choisir le type)"), "")
        elif actuel not in noms:
            liste.addItem(self.tr("{actuel} (inconnu du pack)").format(actuel=actuel), actuel)
        for nom, libelle in types:
            liste.addItem(libelle if libelle == nom else f"{libelle} ({nom})", nom)
        liste.setCurrentIndex(max(0, liste.findData(actuel)))
        liste.setToolTip(self.tr("Type de document : sections, règles et titres viennent du "
                                 "fichier de structure de ce type dans le pack (clé « type » du "
                                 "fichier)."))
        liste.activated.connect(lambda indice: self._choisir_type(liste.itemData(indice)))
        return liste

    def _choisir_type(self, nom: str) -> None:
        """Change le type du document ; arbre et panneaux sont refaits (sections,
        nom des éléments… dépendent du type)."""
        actuel = self.editeur.document.metadonnees.valeurs.get("type")
        if not nom or nom == actuel:
            return
        self.editeur.modifier(self.tr("Type de document"),
                              lambda d: edition.definir_metadonnee(d, "type", nom))

    def _modifier(self, nom: str, texte: str) -> None:
        valeur = lire_date(texte) if nom == "date" else texte
        self.editeur.modifier(
            self.tr("Métadonnée « {nom} »").format(nom=nom),
            lambda d: edition.definir_metadonnee(d, nom, valeur),
            regroupement=("metadonnee", nom), reconstruire=False)


class PanneauHistorique(QWidget):
    """Historique des révisions : tableau modifiable et nouvelle révision."""

    #: Titres des colonnes, traduits à l'affichage (D72).
    COLONNES = (QT_TRANSLATE_NOOP("PanneauHistorique", "Révision"),
                QT_TRANSLATE_NOOP("PanneauHistorique", "Date"),
                QT_TRANSLATE_NOOP("PanneauHistorique", "Auteur"),
                QT_TRANSLATE_NOOP("PanneauHistorique", "Objet"))
    CHAMPS = ("indice", "date", "auteur", "objet")

    def __init__(self, editeur) -> None:
        super().__init__()
        self.editeur = editeur
        document = editeur.document
        disposition = QVBoxLayout(self)
        disposition.addWidget(_titre_panneau(self.tr("Historique des révisions")))

        boutons = QHBoxLayout()
        nouvelle = QPushButton(self.tr("Nouvelle révision"))
        nouvelle.setToolTip(self.tr("Ajoute la révision suivante, datée d'aujourd'hui, et en "
                                    "fait la révision courante du document."))
        nouvelle.clicked.connect(self._nouvelle_revision)
        poser(nouvelle, "ajouter")
        boutons.addWidget(nouvelle)
        self.supprimer = QPushButton(self.tr("Supprimer la ligne"))
        self.supprimer.clicked.connect(self._supprimer_ligne)
        poser(self.supprimer, "supprimer")
        boutons.addWidget(self.supprimer)
        boutons.addStretch()
        disposition.addLayout(boutons)

        self.tableau = QTableWidget(len(document.historique), len(self.COLONNES))
        self.tableau.setHorizontalHeaderLabels([self.tr(titre) for titre in self.COLONNES])
        self.tableau.verticalHeader().setVisible(False)
        self.tableau.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for ligne, revision in enumerate(document.historique):
            valeurs = (revision.indice, "" if revision.date is None else revision.date.isoformat(),
                       revision.auteur, revision.objet)
            for colonne, valeur in enumerate(valeurs):
                self.tableau.setItem(ligne, colonne, QTableWidgetItem(valeur))
        entete = self.tableau.horizontalHeader()
        entete.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        entete.setStretchLastSection(True)
        self.tableau.itemChanged.connect(self._cellule_modifiee)
        disposition.addWidget(self.tableau)

    def _cellule_modifiee(self, element: QTableWidgetItem) -> None:
        ligne, champ, texte = element.row(), self.CHAMPS[element.column()], element.text()

        def appliquer(document: Document) -> None:
            revision = document.historique[ligne]
            if champ == "date":
                valeur = lire_date(texte) if texte.strip() else None
                # Une date illisible n'a pas sa place dans le modèle (date ou
                # rien) : elle est laissée vide et le validateur le signale.
                revision.date = valeur if isinstance(valeur, datetime.date) else None
            else:
                setattr(revision, champ, texte)

        self.editeur.modifier(self.tr("Historique"), appliquer,
                              regroupement=("historique", ligne, champ), reconstruire=False)

    def _nouvelle_revision(self) -> None:
        auteur = str(self.editeur.document.metadonnees.obtenir("auteur", "") or "")
        self.editeur.modifier(
            self.tr("Nouvelle révision"),
            lambda d: edition.nouvelle_revision(d, self.editeur.structure, auteur=auteur))

    def _supprimer_ligne(self) -> None:
        ligne = self.tableau.currentRow()
        if ligne < 0:
            return
        self.editeur.modifier(self.tr("Suppression d'une révision"),
                              lambda d: d.historique.pop(ligne))


# ---------------------------------------------------------------------------
# Éditeur de texte d'un bloc
# ---------------------------------------------------------------------------

class EditeurBloc(QTextEdit):
    """Texte mis en forme d'un bloc, modifiable, dont la hauteur suit le contenu.

    Règles de saisie (D20) :
      - Entrée insère un retour à la ligne **dans** le bloc (U+2028) : un bloc
        reste un seul paragraphe ; dans un bloc en liste (D36), Entrée crée
        un nouvel élément (paragraphe Qt de la liste) et Retour arrière en
        début d'élément le fusionne avec le précédent ;
      - une pastille de référence se comporte comme un seul caractère :
        le curseur ne s'arrête pas dedans, Retour arrière / Suppr l'effacent
        en entier, une sélection qui la coupe l'englobe ;
      - le texte tapé juste après une pastille ne la prolonge pas ;
      - coller : depuis un autre bloc MOGen, styles et pastilles sont gardés ;
        depuis une autre application, seul le texte brut est collé.

    Signaux :
        contenuModifie  : le texte a changé (par l'utilisateur).
        stylesCurseur   : styles au curseur, pour l'état des boutons G, I…
    """

    contenuModifie = Signal()
    stylesCurseur = Signal(frozenset)

    def __init__(self, libelle: Callable[[Reference], tuple[str, bool]]) -> None:
        """Paramètres : libelle — texte et validité d'une pastille (voir
        ``libelle_reference``)."""
        super().__init__()
        self._libelle = libelle
        self.liste: str | None = None   # forme de liste du bloc affiché (D36)
        self._remplissage = False
        self._position_precedente = 0
        self.setUndoRedoEnabled(False)  # annulation globale (D28)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(6)
        self.document().contentsChanged.connect(self._ajuster_hauteur)
        self.textChanged.connect(self._texte_change)
        self.cursorPositionChanged.connect(self._curseur_deplace)

    # --- contenu ------------------------------------------------------------

    def remplir(self, contenu: list, liste: str | None = None) -> None:
        """Affiche un contenu de bloc sans émettre ``contenuModifie``.

        Paramètres :
            liste : forme de liste du bloc (``None``, ``"puces"``, ``"numeros"``).
        """
        self.liste = liste
        self._remplissage = True
        try:
            remplir_document(self.document(), contenu, self._libelle, liste)
        finally:
            self._remplissage = False
        self._ajuster_hauteur()

    def contenu(self) -> list:
        """Contenu du bloc tel que saisi (segments et références)."""
        return lire_document(self.document())

    def _texte_change(self) -> None:
        if not self._remplissage:
            self.contenuModifie.emit()

    # --- hauteur automatique -------------------------------------------------

    def _ajuster_hauteur(self) -> None:
        """Adapte la hauteur du widget à celle du texte mis en page."""
        self.document().setTextWidth(self.viewport().width())
        hauteur = max(int(self.document().size().height()) + 2, 30)
        if self.height() != hauteur:
            self.setFixedHeight(hauteur)

    def resizeEvent(self, evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        super().resizeEvent(evenement)
        self._ajuster_hauteur()

    # --- mise en forme -------------------------------------------------------

    def basculer_style(self, style: Style) -> None:
        """Active ou désactive un style sur la sélection (ou pour la frappe)."""
        actif = style in styles_du_format(self.currentCharFormat())
        fmt = QTextCharFormat()
        if style is Style.GRAS:
            fmt.setFontWeight(QFont.Weight.Normal if actif else QFont.Weight.Bold)
        elif style is Style.ITALIQUE:
            fmt.setFontItalic(not actif)
        elif style is Style.SOULIGNE:
            fmt.setFontUnderline(not actif)
        else:
            # Exposant et indice s'excluent (D6) : activer l'un retire l'autre.
            alignement = (QTextCharFormat.VerticalAlignment.AlignSuperScript
                          if style is Style.EXPOSANT
                          else QTextCharFormat.VerticalAlignment.AlignSubScript)
            fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignNormal
                                     if actif else alignement)
        self.mergeCurrentCharFormat(fmt)
        self.setFocus()
        self._signaler_styles()

    def appliquer_couleur(self, couleur: str | None) -> None:
        """Couleur du texte sélectionné (ou de la frappe), « #RRGGBB » ; ``None``
        rend la couleur du style Word du bloc (D66).

        Les pastilles de référence ne sont pas touchées : leur couleur n'est
        qu'un affichage, et une référence ne prend pas de couleur dans le Word.
        """
        curseur = self.textCursor()
        if not curseur.hasSelection():
            fmt = self.currentCharFormat()
            if couleur:
                fmt.setForeground(QColor(couleur))
            else:
                fmt.clearForeground()
            self.setCurrentCharFormat(fmt)
            self.setFocus()
            return
        debut, fin = curseur.selectionStart(), curseur.selectionEnd()
        curseur.beginEditBlock()
        bloc_qt = self.document().findBlock(debut)
        while bloc_qt.isValid() and bloc_qt.position() < fin:
            iterateur = bloc_qt.begin()
            while not iterateur.atEnd():
                fragment = iterateur.fragment()
                iterateur += 1
                a = max(debut, fragment.position())
                b = min(fin, fragment.position() + fragment.length())
                if a >= b or est_pastille(fragment.charFormat()):
                    continue
                partie = QTextCursor(self.document())
                partie.setPosition(a)
                partie.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
                fmt = fragment.charFormat()
                if couleur:
                    fmt.setForeground(QColor(couleur))
                else:
                    fmt.clearForeground()
                partie.setCharFormat(fmt)
            bloc_qt = bloc_qt.next()
        curseur.endEditBlock()
        self.setFocus()

    def inserer_reference(self, identifiant: str) -> None:
        """Insère une pastille vers l'étape ``identifiant`` au curseur."""
        styles = styles_du_format(self.currentCharFormat())
        self._inserer(Reference(identifiant, styles=styles))

    def inserer_reference_document(self, reference_document: str) -> None:
        """Insère une pastille vers un autre document (« DOC012 », D50) au curseur.

        La référence vise le document entier : pas d'étape (``etape`` vide).
        """
        styles = styles_du_format(self.currentCharFormat())
        self._inserer(Reference("", document=reference_document, styles=styles))

    def _inserer(self, reference: Reference) -> None:
        """Insère la pastille d'une référence au curseur et rend le focus au texte."""
        curseur = self.textCursor()
        inserer_reference(curseur, reference, *self._libelle(reference))
        self.setTextCursor(curseur)
        self.setFocus()

    def _signaler_styles(self) -> None:
        self.stylesCurseur.emit(styles_du_format(self.currentCharFormat()))

    # --- pastilles atomiques --------------------------------------------------

    def _curseur_deplace(self) -> None:
        """Empêche le curseur de s'arrêter dans une pastille ; nettoie le format."""
        curseur = self.textCursor()
        position = curseur.position()
        if not curseur.hasSelection():
            etendue = etendue_pastille(self.document(), position)
            if etendue is not None and etendue[0] < position:
                # Dans la pastille : on sort du côté où l'on allait.
                debut, fin = etendue
                cible = debut if position < self._position_precedente else fin
                curseur.setPosition(cible)
                self.setTextCursor(curseur)
                position = cible
            if etendue_pastille(self.document(), position - 1) is not None:
                self.setCurrentCharFormat(format_saisie(self.currentCharFormat()))
        self._position_precedente = position
        self._signaler_styles()

    def _englober_pastilles(self, curseur: QTextCursor) -> None:
        """Étend une sélection pour qu'elle contienne les pastilles qu'elle coupe."""
        debut, fin = curseur.selectionStart(), curseur.selectionEnd()
        etendue = etendue_pastille(self.document(), debut)
        if etendue is not None:
            debut = etendue[0]
        etendue = etendue_pastille(self.document(), fin - 1)
        if etendue is not None:
            fin = etendue[1]
        curseur.setPosition(debut)
        curseur.setPosition(fin, QTextCursor.MoveMode.KeepAnchor)

    def keyPressEvent(self, evenement) -> None:  # noqa: N802
        """Raccourcis de style, Entrée, effacement des pastilles."""
        for touche, style in ((QKeySequence.StandardKey.Bold, Style.GRAS),
                              (QKeySequence.StandardKey.Italic, Style.ITALIQUE),
                              (QKeySequence.StandardKey.Underline, Style.SOULIGNE)):
            if evenement.matches(touche):
                self.basculer_style(style)
                return

        curseur = self.textCursor()
        touche = evenement.key()
        efface = touche in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
        tape = bool(evenement.text()) and evenement.text().isprintable()

        if curseur.hasSelection() and (efface or tape):
            self._englober_pastilles(curseur)
            self.setTextCursor(curseur)
        elif not curseur.hasSelection() and efface:
            position = curseur.position()
            voisin = position - 1 if touche == Qt.Key.Key_Backspace else position
            etendue = etendue_pastille(self.document(), voisin) if voisin >= 0 else None
            if etendue is not None:
                curseur.setPosition(etendue[0])
                curseur.setPosition(etendue[1], QTextCursor.MoveMode.KeepAnchor)
                curseur.removeSelectedText()
                self.setTextCursor(curseur)
                return

        if self.liste is not None:
            if touche in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                # Nouvel élément : paragraphe Qt, qui reste dans la liste.
                curseur.insertBlock()
                curseur.setCharFormat(format_saisie(self.currentCharFormat()))
                self.setTextCursor(curseur)
                return
            if (touche == Qt.Key.Key_Backspace and not curseur.hasSelection()
                    and curseur.atBlockStart() and curseur.blockNumber() > 0):
                # Qt sortirait l'élément de la liste (le modèle, lui, en ferait
                # toujours un élément) : on fusionne plutôt avec le précédent.
                curseur.deletePreviousChar()
                self.setTextCursor(curseur)
                return
        elif touche in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            curseur.insertText(SEPARATEUR_LIGNE, format_saisie(self.currentCharFormat()))
            self.setTextCursor(curseur)
            return
        super().keyPressEvent(evenement)

    def event(self, evenement: QEvent) -> bool:  # noqa: D401
        if _laisser_passer_annulation(evenement):
            evenement.ignore()
            return False
        return super().event(evenement)

    # --- presse-papiers -------------------------------------------------------

    def createMimeDataFromSelection(self) -> QMimeData:  # noqa: N802
        """Copie : texte brut + contenu MOGen (styles et pastilles)."""
        donnees = super().createMimeDataFromSelection()
        provisoire = QTextDocument()
        QTextCursor(provisoire).insertFragment(self.textCursor().selection())
        donnees.setData(MIME_CONTENU, serialiser(lire_document(provisoire)).encode("utf-8"))
        texte = donnees.text().replace(SEPARATEUR_LIGNE, "\n")
        donnees.setText(texte)
        return donnees

    def canInsertFromMimeData(self, source: QMimeData) -> bool:  # noqa: N802
        return source.hasFormat(MIME_CONTENU) or source.hasText()

    def insertFromMimeData(self, source: QMimeData) -> None:  # noqa: N802
        """Colle : contenu MOGen si disponible, sinon texte brut (D20)."""
        curseur = self.textCursor()
        if curseur.hasSelection():
            self._englober_pastilles(curseur)
        if source.hasFormat(MIME_CONTENU):
            texte = bytes(source.data(MIME_CONTENU)).decode("utf-8")
            curseur.removeSelectedText()
            for element in analyser(texte).contenu:
                if isinstance(element, Segment):
                    curseur.insertText(element.texte.replace("\n", SEPARATEUR_LIGNE),
                                       format_pour_styles(element.styles, element.couleur))
                else:
                    inserer_reference(curseur, element, *self._libelle(element))
        else:
            texte = source.text().replace("\r\n", "\n").replace("\r", "\n")
            curseur.insertText(texte.replace("\n", SEPARATEUR_LIGNE),
                               format_saisie(self.currentCharFormat()))
        self.setTextCursor(curseur)


# ---------------------------------------------------------------------------
# Carte d'un bloc
# ---------------------------------------------------------------------------

class CarteBloc(QFrame):
    """Carte d'un bloc : type, barre de mise en forme, déplacement, texte."""

    def __init__(self, editeur, cle: Cle, indice: int, nombre_blocs: int) -> None:
        """Crée la carte.

        Paramètres :
            editeur      : voir le contrat en tête de module.
            cle          : clé de l'étape ou de la section contenant le bloc.
            indice       : indice du bloc dans cet élément.
            nombre_blocs : nombre de blocs de l'élément (bornes de ↑ ↓).
        """
        super().__init__()
        self.editeur, self.cle, self.indice = editeur, cle, indice
        document, structure = editeur.document, editeur.structure
        bloc = element_de_cle(document, cle).blocs[indice]

        couleur = COULEURS_TYPES.get(bloc.type_bloc, COULEUR_TYPE_INCONNU)
        self.setObjectName("carteBloc")
        self._style_normal = (
            f"#carteBloc {{ border: 1px solid #d5d9e0; border-left: 5px solid {couleur};"
            " border-radius: 4px; background: palette(base); }")
        self._style_surligne = (
            f"#carteBloc {{ border: 2px solid #f2b705; border-left: 5px solid {couleur};"
            " border-radius: 4px; background: palette(base); }")
        self.setStyleSheet(self._style_normal)

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(8, 6, 8, 6)
        disposition.setSpacing(4)

        # --- en-tête : type, mise en forme, déplacement ---------------------------
        entete = QHBoxLayout()
        self.choix_type = QComboBox()
        types = list(structure.types_blocs)
        if bloc.type_bloc not in types:
            types.append(bloc.type_bloc)
        self.choix_type.addItems([t or self.tr("(sans type)") for t in types])
        self.choix_type.setCurrentIndex(types.index(bloc.type_bloc))
        self.choix_type.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.choix_type.activated.connect(lambda i: self._changer_type(types[i]))
        entete.addWidget(self.choix_type)
        if bloc.genere == liste_references.GENERE_REFERENCES:
            # Bloc produit par MOGen (D67) : modifiable, mais remplacé à la
            # prochaine mise à jour par le bouton de la section.
            repere = _texte_discret(self.tr("liste des documents de référence"))
            repere.setToolTip(self.tr("Bloc produit par MOGen, mis à jour par le bouton de la "
                                      "section ; une modification à la main est remplacée à la "
                                      "prochaine mise à jour."))
            entete.addWidget(repere)
        entete.addSpacing(12)

        self.editeur_texte = EditeurBloc(lambda ref: libelle_reference(
            editeur.document, ref, editeur.structure.numerotation,
            getattr(editeur, "bibliotheque", None), editeur.structure.element_minuscule))
        self.boutons_styles: dict[Style, QToolButton] = {}
        for texte, aide, style, reglage in (
            # Lettres des boutons traduites (D72) : G / I / S en français, B / I / U
            # en anglais ; le 2ᵉ argument de tr précise le sens au traducteur.
            (self.tr("G", "bouton gras"), self.tr("Gras (Ctrl+B)"), Style.GRAS,
             lambda f: f.setBold(True)),
            (self.tr("I", "bouton italique"), self.tr("Italique (Ctrl+I)"), Style.ITALIQUE,
             lambda f: f.setItalic(True)),
            (self.tr("S", "bouton souligné"), self.tr("Souligné (Ctrl+U)"), Style.SOULIGNE,
             lambda f: f.setUnderline(True)),
            ("x²", self.tr("Exposant"), Style.EXPOSANT, None),
            ("x₂", self.tr("Indice"), Style.INDICE, None),
        ):
            bouton = _bouton_outil(texte, aide,
                                   lambda s=style: self.editeur_texte.basculer_style(s))
            bouton.setCheckable(True)
            if reglage is not None:
                police = bouton.font()
                reglage(police)
                bouton.setFont(police)
            self.boutons_styles[style] = bouton
            entete.addWidget(bouton)

        # Couleur du texte (D66) : palette du pack, couleur libre, ou retour à
        # la couleur du style du bloc.
        self.bouton_couleur = self._bouton_couleur(editeur)
        entete.addWidget(self.bouton_couleur)

        # Listes (D36) : boutons à bascule, exclusifs ; recliquer le bouton
        # actif revient au texte normal.
        self.boutons_listes: dict[str, QToolButton] = {}
        for texte, aide, forme in (("•", self.tr("Liste à puces : une ligne = un élément"), "puces"),
                                   ("1.", self.tr("Liste numérotée : une ligne = un élément"), "numeros")):
            bouton = _bouton_outil(texte, aide, lambda f=forme: self._basculer_liste(f),
                                   f"liste_{forme}")
            bouton.setCheckable(True)
            bouton.setChecked(bloc.liste == forme)
            self.boutons_listes[forme] = bouton
            entete.addWidget(bouton)

        element = editeur.structure.nom_element  # « Tâche », « Contrôle »… (D62)
        reference = _bouton_outil(f"→ {element}", self.tr("Insérer une référence à un élément « "
                                                          "{element} » de ce document").format(
                                                      element=element), lambda: None)
        menu = QMenu(reference)
        menu.aboutToShow.connect(lambda: self._remplir_menu_references(menu))
        reference.setMenu(menu)
        reference.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        entete.addWidget(reference)
        # Référence à un autre document (D50) : recherche dans la bibliothèque.
        self.bouton_reference_document = _bouton_outil(
            self.tr("→ Document…"), self.tr("Insérer une référence à un autre document (recherche par "
                                   "titre ou par référence dans la bibliothèque)"), self._choisir_document)
        if getattr(editeur, "bibliotheque", None) is None:
            self.bouton_reference_document.setEnabled(False)
            self.bouton_reference_document.setToolTip(
                self.tr("Références à un autre document : indiquez le dossier de la bibliothèque "
                        "dans mogen.toml ([bibliotheque] dossier)."))
        entete.addWidget(self.bouton_reference_document)
        entete.addStretch()

        haut = _bouton_outil("↑", self.tr("Monter le bloc"), lambda: self._deplacer(-1), "monter")
        haut.setEnabled(indice > 0)
        bas = _bouton_outil("↓", self.tr("Descendre le bloc"), lambda: self._deplacer(+1), "descendre")
        bas.setEnabled(indice < nombre_blocs - 1)
        entete.addWidget(haut)
        entete.addWidget(bas)
        entete.addWidget(_bouton_outil("⧉", self.tr("Dupliquer le bloc"), self._dupliquer, "dupliquer"))
        entete.addWidget(_bouton_outil("✕", self.tr("Supprimer le bloc"), self._supprimer, "supprimer"))
        disposition.addLayout(entete)

        # --- texte ------------------------------------------------------------
        self.editeur_texte.remplir(bloc.contenu, bloc.liste)
        self.editeur_texte.setPlaceholderText(self.tr("Saisir le texte du bloc…"))
        self.editeur_texte.contenuModifie.connect(self._texte_modifie)
        self.editeur_texte.stylesCurseur.connect(self._styles_au_curseur)
        disposition.addWidget(self.editeur_texte)

    # --- actions ----------------------------------------------------------------

    def _bloc(self, document: Document) -> Bloc:
        """Le bloc de cette carte dans un document (état courant)."""
        return element_de_cle(document, self.cle).blocs[self.indice]

    def _texte_modifie(self) -> None:
        contenu = self.editeur_texte.contenu()
        self.editeur.modifier(
            self.tr("Saisie"), lambda d: edition.definir_contenu(self._bloc(d), contenu),
            regroupement=("texte", self.cle, self.indice), reconstruire=False)

    def _basculer_liste(self, forme: str) -> None:
        """Bouton « • » ou « 1. » : met le bloc en liste, change de forme, ou l'en sort."""
        actuelle = self._bloc(self.editeur.document).liste
        nouvelle = None if actuelle == forme else forme
        libelle = self.tr("Texte normal") if nouvelle is None else (
            self.tr("Liste à puces") if nouvelle == "puces" else self.tr("Liste numérotée"))
        self.editeur.modifier(libelle, lambda d: setattr(self._bloc(d), "liste", nouvelle))

    def _changer_type(self, type_bloc: str) -> None:
        if type_bloc != self._bloc(self.editeur.document).type_bloc:
            self.editeur.modifier(self.tr("Type de bloc"),
                                  lambda d: setattr(self._bloc(d), "type_bloc", type_bloc))

    def _bouton_couleur(self, editeur) -> QToolButton:
        """Bouton « A » : menu de la palette du pack (la même que pour les
        annotations des figures), « Autre couleur… », « Couleur du style »."""
        bouton = QToolButton()
        bouton.setText("A")
        police = bouton.font()
        police.setBold(True)
        bouton.setFont(police)
        bouton.setStyleSheet("QToolButton { color: #e53935; }")
        bouton.setToolTip(self.tr("Couleur du texte sélectionné"))
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(bouton)
        pack = getattr(editeur, "pack", None)
        palette = pack.rendu.palette if pack is not None else PALETTE_PAR_DEFAUT
        grille = QWidget()
        disposition = QGridLayout(grille)
        disposition.setContentsMargins(6, 6, 6, 6)
        disposition.setSpacing(3)
        self.boutons_palette: list[QToolButton] = []
        for rang, couleur in enumerate(palette):
            case = QToolButton()
            case.setFixedSize(QSize(20, 20))
            case.setStyleSheet(f"background: {couleur}; border: 1px solid #888;")
            case.setToolTip(couleur)
            case.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            case.clicked.connect(lambda _c=False, c=couleur: (menu.close(),
                                                              self.editeur_texte.appliquer_couleur(c)))
            disposition.addWidget(case, rang // 8, rang % 8)
            self.boutons_palette.append(case)
        action_grille = QWidgetAction(menu)
        action_grille.setDefaultWidget(grille)
        menu.addAction(action_grille)
        menu.addSeparator()
        menu.addAction(self.tr("Autre couleur…"), self._couleur_libre)
        menu.addAction(self.tr("Couleur du style"), lambda: self.editeur_texte.appliquer_couleur(None))
        bouton.setMenu(menu)
        return bouton

    def _couleur_libre(self) -> None:
        """Couleur libre (D66) : boîte de couleur, palette du pack proposée."""
        couleur = QColorDialog.getColor(QColor("#E53935"), self, self.tr("Couleur du texte"))
        if couleur.isValid():
            self.editeur_texte.appliquer_couleur(couleur.name().upper())

    def _deplacer(self, sens: int) -> None:
        self.editeur.modifier(
            self.tr("Déplacement d'un bloc"),
            lambda d: edition.deplacer(element_de_cle(d, self.cle).blocs,
                                       self.indice, self.indice + sens))

    def _dupliquer(self) -> None:
        def appliquer(document: Document) -> None:
            blocs = element_de_cle(document, self.cle).blocs
            blocs.insert(self.indice + 1, edition.copie_neuve(blocs[self.indice]))
        self.editeur.modifier(self.tr("Duplication d'un bloc"), appliquer)

    def _supprimer(self) -> None:
        self.editeur.modifier(self.tr("Suppression d'un bloc"),
                              lambda d: element_de_cle(d, self.cle).blocs.pop(self.indice))

    def _remplir_menu_references(self, menu: QMenu) -> None:
        """Liste les étapes du document dans le menu « → Étape »."""
        menu.clear()
        document = self.editeur.document
        etapes = document.etapes
        if not etapes:
            menu.addAction(self.tr("(aucune étape)")).setEnabled(False)
        numeros = document.numeros(self.editeur.structure.numerotation)
        for etape in etapes:
            numero = numeros[id(etape)]
            action = menu.addAction(
                f"{numero}. {etape.titre or f'{self.editeur.structure.nom_element} {numero}'}")
            action.setEnabled(bool(etape.identifiant))
            action.triggered.connect(
                lambda _c=False, i=etape.identifiant: self.editeur_texte.inserer_reference(i))

    def _choisir_document(self) -> None:
        """« → Document… » : boîte de recherche, puis pastille au curseur (D50)."""
        bibliotheque = getattr(self.editeur, "bibliotheque", None)
        if bibliotheque is None:
            return
        courante = (self.editeur.document.metadonnees.reference or "").strip()
        dialogue = DialogueReferenceDocument(self, bibliotheque, courante)
        if dialogue.exec() == QDialog.DialogCode.Accepted and dialogue.reference_choisie:
            self.editeur_texte.inserer_reference_document(dialogue.reference_choisie)

    def _styles_au_curseur(self, styles: frozenset) -> None:
        for style, bouton in self.boutons_styles.items():
            bouton.setChecked(style in styles)

    def surligner(self) -> None:
        """Entoure brièvement la carte pour la repérer (clic sur un diagnostic)."""
        self.setStyleSheet(self._style_surligne)
        QTimer.singleShot(1800, lambda: self.setStyleSheet(self._style_normal))


# ---------------------------------------------------------------------------
# Schéma bloc (D68)
# ---------------------------------------------------------------------------

#: Couleur du bandeau de la carte d'un schéma bloc.
COULEUR_CARTE_SCHEMA = "#5c6bc0"
#: Taille maximale de l'aperçu d'un schéma dans sa carte (pixels).
LARGEUR_APERCU_SCHEMA = 560
HAUTEUR_APERCU_SCHEMA = 320
#: Largeur de la zone de texte par modèle Word (mm), lue une fois.
_LARGEURS_PAGE: dict[str, float | None] = {}


def largeur_page_du_pack(pack) -> float | None:
    """Largeur de la zone de texte du modèle Word du pack (mm), ou ``None``.
    Lue une fois par modèle (``rendu_docx.largeur_texte_mm``)."""
    if pack is None:
        return None
    cle = str(pack.chemin_modele)
    if cle not in _LARGEURS_PAGE:
        _LARGEURS_PAGE[cle] = rendu_docx.largeur_texte_mm(pack)
    return _LARGEURS_PAGE[cle]


def ouvrir_editeur_schema(parent: QWidget, editeur, schema: Schema) -> Schema | None:
    """Ouvre la fenêtre « Schéma bloc » sur une copie de ``schema``.

    Retour : le schéma modifié après « OK », ``None`` après « Annuler ».
    """
    pack = getattr(editeur, "pack", None)
    dialogue = DialogueSchema(parent, schema,
                              pack.rendu.palette if pack is not None else PALETTE_PAR_DEFAUT,
                              pack.chemin_police() if pack is not None else None,
                              largeur_page_du_pack(pack))
    if dialogue.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialogue.resultat


class _ApercuSchema(QLabel):
    """Aperçu cliquable d'un schéma : un double-clic ouvre l'éditeur."""

    doubleClic = Signal()

    def mouseDoubleClickEvent(self, _evenement) -> None:  # noqa: N802 (nom imposé par Qt)
        self.doubleClic.emit()


class CarteSchema(QFrame):
    """Carte d'un schéma bloc (D68) : aperçu (= image du Word), légende
    facultative, ↑ ↓ ⧉ ✕ et « Modifier le schéma… »."""

    def __init__(self, editeur, cle: Cle, indice: int, nombre_blocs: int) -> None:
        """Paramètres : comme ``CarteBloc``."""
        super().__init__()
        self.editeur, self.cle, self.indice = editeur, cle, indice
        bloc = element_de_cle(editeur.document, cle).blocs[indice]
        schema = bloc.schema or Schema()
        self.setObjectName("carteBloc")
        self._style_normal = (
            f"#carteBloc {{ border: 1px solid #d5d9e0; border-left: 5px solid "
            f"{COULEUR_CARTE_SCHEMA}; border-radius: 4px; background: palette(base); }}")
        self._style_surligne = (
            f"#carteBloc {{ border: 2px solid #f2b705; border-left: 5px solid "
            f"{COULEUR_CARTE_SCHEMA}; border-radius: 4px; background: palette(base); }}")
        self.setStyleSheet(self._style_normal)

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(8, 6, 8, 6)
        disposition.setSpacing(4)
        entete = QHBoxLayout()
        titre = QLabel(self.tr("Schéma bloc"))
        police = titre.font()
        police.setBold(True)
        titre.setFont(police)
        entete.addWidget(titre)
        pack = getattr(editeur, "pack", None)
        self.police = pack.chemin_police() if pack is not None else None
        mesurer = mesureur_police(self.police)
        page = largeur_page_du_pack(pack)
        self.largeur_page = page
        # Cadre sur la largeur de la page (ajustement 1.4.1) : l'aperçu montre
        # la place des éléments sur la page, comme le Word.
        largeur, hauteur = geometrie_schema.taille_naturelle(schema, mesurer, page)
        infos = self.tr("{elements} élément(s), {fleches} flèche(s) — hauteur {hauteur:.0f} mm").format(
                     elements=len(schema.elements), fleches=len(schema.liaisons), hauteur=hauteur)
        if page and largeur > page + 0.5:
            infos += self.tr(" (déborde de la page : réduit à {page:.0f} mm de large dans le "
                              "Word)").format(page=page)
        entete.addWidget(_texte_discret(infos), stretch=1)
        haut = _bouton_outil("↑", self.tr("Monter le bloc"), lambda: self._deplacer(-1), "monter")
        haut.setEnabled(indice > 0)
        bas = _bouton_outil("↓", self.tr("Descendre le bloc"), lambda: self._deplacer(+1), "descendre")
        bas.setEnabled(indice < nombre_blocs - 1)
        entete.addWidget(haut)
        entete.addWidget(bas)
        entete.addWidget(_bouton_outil("⧉", self.tr("Dupliquer le bloc"), self._dupliquer, "dupliquer"))
        entete.addWidget(_bouton_outil("✕", self.tr("Supprimer le bloc"), self._supprimer, "supprimer"))
        disposition.addLayout(entete)

        # Aperçu : l'image du Word (mêmes calculs), réduite pour tenir.
        self.apercu = _ApercuSchema()
        self.apercu.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.apercu.setToolTip(self.tr("Double-clic : modifier le schéma"))
        if schema.elements:
            image = image_schema_qt(schema, 4.0, self.police, page)
            pixmap = QPixmap.fromImage(image)
            if pixmap.width() > LARGEUR_APERCU_SCHEMA or pixmap.height() > HAUTEUR_APERCU_SCHEMA:
                pixmap = pixmap.scaled(LARGEUR_APERCU_SCHEMA, HAUTEUR_APERCU_SCHEMA,
                                       Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
            self.apercu.setPixmap(pixmap)
            self.apercu.setStyleSheet("background: white; border: 1px solid #e3e6ea;")
        else:
            self.apercu.setText(self.tr("Schéma vide : cliquez sur « Modifier le schéma… »"))
            self.apercu.setStyleSheet("color: #842029; border: 1px dashed #c9a0a5; "
                                      "padding: 12px;")
        self.apercu.doubleClic.connect(self.modifier_schema)
        disposition.addWidget(self.apercu)

        ligne = QHBoxLayout()
        ligne.addWidget(_texte_discret(self.tr("Légende :")))
        self.champ_titre = ChampTexte(schema.titre)
        self.champ_titre.setPlaceholderText(self.tr("facultative — numérotée comme les figures "
                                                    "(« Figure n – … »)"))
        self.champ_titre.textEdited.connect(self._titre_modifie)
        ligne.addWidget(self.champ_titre, stretch=1)
        self.bouton_modifier = QPushButton(self.tr("Modifier le schéma…"))
        self.bouton_modifier.clicked.connect(self.modifier_schema)
        poser(self.bouton_modifier, "modifier")
        ligne.addWidget(self.bouton_modifier)
        disposition.addLayout(ligne)

    def _bloc(self, document: Document) -> Bloc:
        return element_de_cle(document, self.cle).blocs[self.indice]

    def modifier_schema(self) -> None:
        """Fenêtre « Schéma bloc » ; un seul pas d'annulation pour tout ce qui y
        a été fait. Rien ne change après « Annuler »."""
        schema = self._bloc(self.editeur.document).schema or Schema()
        nouveau = ouvrir_editeur_schema(self, self.editeur, schema)
        if nouveau is None or nouveau == schema:
            return
        nouveau.titre = schema.titre  # la légende se règle dans la carte

        def appliquer(document: Document) -> None:
            self._bloc(document).schema = copy.deepcopy(nouveau)
        self.editeur.modifier(self.tr("Schéma bloc"), appliquer)

    def _titre_modifie(self, texte: str) -> None:
        def appliquer(document: Document) -> None:
            schema = self._bloc(document).schema
            if schema is not None:
                schema.titre = texte.strip()
        self.editeur.modifier(self.tr("Légende du schéma"), appliquer,
                              regroupement=("titre-schema", self.cle, self.indice),
                              reconstruire=False)

    def _deplacer(self, sens: int) -> None:
        self.editeur.modifier(
            self.tr("Déplacement d'un bloc"),
            lambda d: edition.deplacer(element_de_cle(d, self.cle).blocs,
                                       self.indice, self.indice + sens))

    def _dupliquer(self) -> None:
        def appliquer(document: Document) -> None:
            blocs = element_de_cle(document, self.cle).blocs
            blocs.insert(self.indice + 1, edition.copie_neuve(blocs[self.indice]))
        self.editeur.modifier(self.tr("Duplication d'un bloc"), appliquer)

    def _supprimer(self) -> None:
        self.editeur.modifier(self.tr("Suppression d'un bloc"),
                              lambda d: element_de_cle(d, self.cle).blocs.pop(self.indice))

    def surligner(self) -> None:
        """Entoure brièvement la carte pour la repérer (clic sur un diagnostic)."""
        self.setStyleSheet(self._style_surligne)
        QTimer.singleShot(1800, lambda: self.setStyleSheet(self._style_normal))


# ---------------------------------------------------------------------------
# Référence à un autre document : recherche (D50)
# ---------------------------------------------------------------------------

#: Rôle Qt sous lequel chaque ligne de la recherche garde la référence du document.
ROLE_REFERENCE_DOCUMENT = Qt.ItemDataRole.UserRole


class DialogueReferenceDocument(QDialog):
    """Recherche d'un document de la bibliothèque à citer (« → Document… », D50).

    On tape un bout du titre (ou de la référence, ou du dossier) : la liste
    ne garde que les documents qui contiennent **tous** les mots, sans tenir
    compte des accents ni des majuscules (``Bibliotheque.rechercher``).
    Double-clic, Entrée ou OK : le document sélectionné est choisi.

    Ne sont proposés que les documents qui ont une référence, dont le fichier
    existe et qui sont lisibles ; le document en cours d'édition est écarté
    (se citer soi-même n'a pas de sens).

    Attribut après fermeture :
        reference_choisie : référence du document choisi (« DOC012 »), ou None.
    """

    def __init__(self, parent, bibliotheque, reference_courante: str = "") -> None:
        """Paramètres :
            bibliotheque       : ``bibliotheque.Bibliotheque`` (index relu ici).
            reference_courante : référence du document en cours d'édition.
        """
        super().__init__(parent)
        self.bibliotheque = bibliotheque
        self._exclue = reference_courante.strip().casefold()
        self.reference_choisie: str | None = None
        self.setWindowTitle(self.tr("Référence à un document"))
        self.setMinimumSize(560, 420)
        # L'index peut avoir changé (autre fenêtre, document enregistré) :
        # relecture une fois à l'ouverture (rapide : le dossier n'est pas parcouru).
        bibliotheque.charger()

        disposition = QVBoxLayout(self)
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText(self.tr("Titre, référence ou dossier (ex. graissage "
                                                  "palier)…"))
        self.recherche.setClearButtonEnabled(True)
        self.recherche.textChanged.connect(self._filtrer)
        self.recherche.returnPressed.connect(self._valider)
        disposition.addWidget(self.recherche)
        self.liste = QListWidget()
        self.liste.itemActivated.connect(lambda _element: self._valider())
        self.liste.currentItemChanged.connect(lambda *_a: self._activer_ok())
        disposition.addWidget(self.liste)
        self.etat = _texte_discret("")
        disposition.addWidget(self.etat)
        self.boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                        | QDialogButtonBox.StandardButton.Cancel)
        self.boutons.accepted.connect(self._valider)
        self.boutons.rejected.connect(self.reject)
        disposition.addWidget(self.boutons)
        self._filtrer()
        self.recherche.setFocus()

    def _candidates(self, texte: str) -> list:
        """Fiches proposées pour le texte cherché (voir la docstring de la classe)."""
        return [fiche for fiche in self.bibliotheque.rechercher(texte)
                if fiche.reference.strip() and not fiche.probleme
                and fiche.reference.strip().casefold() != self._exclue
                and self.bibliotheque.existe(fiche)]

    def _filtrer(self, *_ignores) -> None:
        """Remplit la liste avec les documents qui contiennent tous les mots tapés."""
        fiches = self._candidates(self.recherche.text())
        self.liste.clear()
        for fiche in fiches:
            element = QListWidgetItem(f"{fiche.reference}  —  {fiche.titre or self.tr("(sans titre)")}")
            element.setData(ROLE_REFERENCE_DOCUMENT, fiche.reference.strip())
            element.setToolTip(fiche.chemin)
            self.liste.addItem(element)
        if fiches:
            self.liste.setCurrentRow(0)  # Entrée choisit directement le premier
        nombre = len(fiches)
        # Singulier et pluriel en deux textes (D72).
        if nombre == 1:
            texte_etat = self.tr("1 document")
        elif nombre > 1:
            texte_etat = self.tr("{nombre} documents").format(nombre=nombre)
        self.etat.setText(texte_etat if nombre
                          else self.tr("Aucun document ne correspond (« Actualiser » dans la "
                                       "bibliothèque relit le dossier)."))
        self._activer_ok()

    def _activer_ok(self) -> None:
        self.boutons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            self.liste.currentItem() is not None)

    def _valider(self) -> None:
        """Choisit le document sélectionné et ferme la boîte (rien si aucun)."""
        element = self.liste.currentItem()
        if element is None:
            return
        self.reference_choisie = element.data(ROLE_REFERENCE_DOCUMENT)
        self.accept()


# ---------------------------------------------------------------------------
# Figures (D58)
# ---------------------------------------------------------------------------

def images_du_presse_papiers(mime: QMimeData | None) -> tuple[list[Path], list[Path], QImage | None]:
    """Ce que contient un presse-papiers ou un glisser-déposer, côté images.

    Deux sources possibles :
    - des **fichiers** (copiés ou glissés depuis l'Explorateur) : chemins
      locaux, triés en images acceptées (extensions du validateur) et refusés ;
    - une **image brute** (capture d'écran, image copiée dans un logiciel ou
      glissée depuis une page web), quand il n'y a pas de fichier.

    Retour :
        (images acceptées, fichiers refusés, image brute ou ``None``).
    """
    if mime is None:
        return [], [], None
    acceptes: list[Path] = []
    refuses: list[Path] = []
    for adresse in mime.urls():
        if not adresse.isLocalFile():
            continue
        chemin = Path(adresse.toLocalFile())
        (acceptes if chemin.suffix.lower() in EXTENSIONS_IMAGES else refuses).append(chemin)
    image = None
    if not acceptes and not refuses and mime.hasImage():
        donnee = mime.imageData()
        if isinstance(donnee, QPixmap):
            donnee = donnee.toImage()
        if isinstance(donnee, QImage) and not donnee.isNull():
            image = donnee
    return acceptes, refuses, image


def octets_png(image: QImage) -> bytes:
    """Image Qt → octets d'un fichier PNG (format sans perte, inséré tel quel par Word)."""
    tampon = QBuffer()
    tampon.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(tampon, "PNG")
    return bytes(tampon.data())


class CarteFigure(QFrame):
    """Une figure : miniature, titre, fichier, ↑ ↓, changer l'image, retirer."""

    def __init__(self, panneau: "PanneauFigures", indice: int, nombre: int) -> None:
        """Paramètres : panneau — panneau des figures de l'étape ; indice —
        rang de la figure ; nombre — nombre de figures (bornes de ↑ ↓)."""
        super().__init__()
        self.panneau, self.indice = panneau, indice
        editeur, cle = panneau.editeur, panneau.cle
        figure = element_de_cle(editeur.document, cle).figures[indice]
        self.setObjectName("carteFigure")
        self.setStyleSheet("#carteFigure { border: 1px solid #d5d9e0; border-radius: 4px; }")
        disposition = QHBoxLayout(self)
        disposition.setContentsMargins(8, 6, 8, 6)

        self.miniature = QLabel()
        self.miniature.setFixedSize(QSize(LARGEUR_MINIATURE, HAUTEUR_MINIATURE))
        self.miniature.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chemin = editeur.document.chemin_figure(figure) if figure.fichier else None
        # Miniature = ce que montrera le Word : image tournée, recadrée (D59) et
        # annotée (D60), orientation EXIF ignorée (``retouche.charger_image``).
        pack = getattr(editeur, "pack", None)
        self.police = pack.chemin_police() if pack is not None else None
        self.palette = pack.rendu.figure.palette if pack is not None else ()
        image = QPixmap.fromImage(image_retouchee(charger_image(chemin), figure.rotation,
                                                  figure.recadrage, figure.annotations,
                                                  self.police))
        self.image_trouvee = not image.isNull()
        if image.isNull():
            self.miniature.setText(self.tr("Image introuvable") if figure.fichier
                                   else self.tr("Aucun fichier"))
            self.miniature.setStyleSheet(
                "color: #842029; border: 1px dashed #c9a0a5; padding: 12px;")
        else:
            # Réduite pour tenir dans le cadre (jamais agrandie : une petite
            # image reste nette), proportions gardées.
            self.miniature.setPixmap(image.scaled(
                min(LARGEUR_MINIATURE, image.width()), min(HAUTEUR_MINIATURE, image.height()),
                Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        disposition.addWidget(self.miniature)

        infos = QVBoxLayout()
        entete = QHBoxLayout()
        entete.addWidget(_texte_discret(self.tr("Figure {numero} — titre (légende)").format(
                                            numero=indice + 1)))
        entete.addStretch()
        monter = _bouton_outil("↑", self.tr("Monter la figure"), lambda: self._deplacer(-1), "monter")
        monter.setEnabled(indice > 0)
        descendre = _bouton_outil("↓", self.tr("Descendre la figure"), lambda: self._deplacer(1),
                                  "descendre")
        descendre.setEnabled(indice < nombre - 1)
        entete.addWidget(monter)
        entete.addWidget(descendre)
        infos.addLayout(entete)
        self.champ_titre = ChampTexte(figure.titre)
        self.champ_titre.setPlaceholderText(self.tr("Titre obligatoire"))
        self.champ_titre.textEdited.connect(self._titre_modifie)
        infos.addWidget(self.champ_titre)
        retouches = ([self.tr("tournée de {rotation}°").format(rotation=figure.rotation)]
                     if figure.rotation else [])
        if figure.recadrage is not None:
            retouches.append(self.tr("recadrée"))
        if figure.annotations:
            retouches.append(f"{len(figure.annotations)} annotation(s)")
        infos.addWidget(_texte_discret(
            (figure.fichier or self.tr("(fichier non indiqué)"))
            + (f" — {', '.join(retouches)}" if retouches else "")))
        boutons = QHBoxLayout()
        self.bouton_retoucher = QPushButton(self.tr("Retoucher…"))
        self.bouton_retoucher.setToolTip(self.tr("Tourner (quarts de tour), recadrer et annoter "
                                                 "l'image ; l'image d'origine n'est pas modifiée."))
        self.bouton_retoucher.setEnabled(self.image_trouvee)
        self.bouton_retoucher.clicked.connect(self._retoucher)
        poser(self.bouton_retoucher, "retoucher")
        boutons.addWidget(self.bouton_retoucher)
        changer = QPushButton(self.tr("Changer l'image…"))
        changer.clicked.connect(self._changer_image)
        poser(changer, "remplacer")
        retirer = QPushButton(self.tr("Retirer"))
        retirer.clicked.connect(self._retirer)
        poser(retirer, "retirer")
        boutons.addWidget(changer)
        boutons.addWidget(retirer)
        boutons.addStretch()
        infos.addLayout(boutons)
        infos.addStretch()
        disposition.addLayout(infos, stretch=1)

    def _figure(self, document: Document):
        return element_de_cle(document, self.panneau.cle).figures[self.indice]

    def _titre_modifie(self, texte: str) -> None:
        self.panneau.editeur.modifier(
            self.tr("Titre de figure"),
            lambda d: setattr(self._figure(d), "titre", texte),
            regroupement=("titre-figure", self.panneau.cle, self.indice), reconstruire=False)

    def _deplacer(self, sens: int) -> None:
        self.panneau.editeur.modifier(
            self.tr("Déplacement d'une figure"),
            lambda d: edition.deplacer(element_de_cle(d, self.panneau.cle).figures,
                                       self.indice, self.indice + sens))

    def _retoucher(self) -> None:
        """Fenêtre « Retoucher et annoter » ; applique rotation, recadrage (D59)
        et annotations (D60) en un seul pas d'annulation."""
        editeur = self.panneau.editeur
        figure = self._figure(editeur.document)
        dialogue = DialogueRetouche(self, editeur.document.chemin_figure(figure),
                                    figure.rotation, figure.recadrage, figure.titre,
                                    figure.annotations, self.palette, self.police)
        if dialogue.exec() != QDialog.DialogCode.Accepted:
            return
        rotation, recadrage, annotations = dialogue.resultat
        if (rotation, recadrage, annotations) == (figure.rotation, figure.recadrage,
                                                  figure.annotations):
            return

        def appliquer(document: Document) -> None:
            cible = self._figure(document)
            cible.rotation, cible.recadrage = rotation, recadrage
            cible.annotations = copy.deepcopy(annotations)
        editeur.modifier(self.tr("Retouche d'une figure"), appliquer)

    def _changer_image(self) -> None:
        noms = self.panneau.choisir_fichiers(plusieurs=False)
        relatifs = self.panneau.importer(noms)
        if not relatifs:
            return
        self.panneau.editeur.modifier(
            self.tr("Changement d'image"),
            lambda d: edition.changer_image_figure(element_de_cle(d, self.panneau.cle),
                                                   self.indice, relatifs[0]))

    def _retirer(self) -> None:
        self.panneau.editeur.modifier(
            self.tr("Retrait d'une figure"),
            lambda d: edition.retirer_figure(element_de_cle(d, self.panneau.cle), self.indice))


class PanneauFigures(QFrame):
    """Figures d'une étape (D58) : disposition, une carte par figure, ajout.

    Trois façons d'ajouter des images, qui donnent toutes une figure par
    image, à la fin de la liste, titre à saisir (curseur placé dans le titre) :
    - bouton « + Ajouter des images… » (plusieurs fichiers à la fois) ;
    - **coller** (bouton, ou Ctrl+V quand la zone des figures a le focus —
      cliquer dans une partie vide de la zone) : capture d'écran, image
      copiée dans un logiciel, ou fichiers copiés dans l'Explorateur ;
    - **glisser-déposer** de fichiers (Explorateur) ou d'une image (page web).
    Les images sont copiées dans ``images/`` du document (D16) ; une image
    brute devient un fichier PNG « capture-AAAAMMJJ-HHMMSS.png ».

    Ctrl+V dans le champ du titre colle du texte, comme partout : seul le
    focus sur la zone elle-même colle une image.
    """

    def __init__(self, editeur, cle: Cle) -> None:
        super().__init__()
        self.editeur, self.cle = editeur, cle
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAcceptDrops(True)
        # Clic dans une partie vide : la zone prend le focus (Ctrl+V colle une image).
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        etape = element_de_cle(editeur.document, cle)
        disposition = QVBoxLayout(self)
        disposition.setSpacing(6)

        # --- en-tête : titre et disposition ----------------------------------------
        entete = QHBoxLayout()
        titre = QLabel(self.tr("Figures"))
        police = titre.font()
        police.setBold(True)
        titre.setFont(police)
        entete.addWidget(titre)
        entete.addStretch()
        entete.addWidget(_texte_discret(self.tr("Disposition :")))
        self.choix_disposition = QComboBox()
        self.choix_disposition.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pack = getattr(editeur, "pack", None)
        du_pack = pack.rendu.figure.disposition if pack is not None else None
        texte_pack = (self.tr("Selon le pack ({disposition})").format(
                          disposition=_traduire(LIBELLES_DISPOSITION[du_pack]).lower())
                      if du_pack in LIBELLES_DISPOSITION else self.tr("Selon le pack"))
        self._valeurs_disposition: list[str | None] = [None, *DISPOSITIONS_FIGURES]
        self.choix_disposition.addItems(
            [texte_pack] + [_traduire(LIBELLES_DISPOSITION[v]) for v in DISPOSITIONS_FIGURES])
        self.choix_disposition.setCurrentIndex(
            self._valeurs_disposition.index(etape.disposition_figures)
            if etape.disposition_figures in self._valeurs_disposition else 0)
        self.choix_disposition.setToolTip(
            self.tr("Place des figures de cette étape dans le document. « Selon le pack » suit "
                    "le réglage du pack (structure.yaml) ; les autres choix ne valent que pour "
                    "cette étape."))
        self.choix_disposition.activated.connect(self._disposition_choisie)
        entete.addWidget(self.choix_disposition)
        disposition.addLayout(entete)

        # --- une carte par figure -----------------------------------------------------
        self.cartes: list[CarteFigure] = []
        for indice in range(len(etape.figures)):
            carte = CarteFigure(self, indice, len(etape.figures))
            self.cartes.append(carte)
            disposition.addWidget(carte)
        if not etape.figures:
            disposition.addWidget(_texte_discret(self.tr("Aucune figure.")))

        # --- ajout ---------------------------------------------------------------------
        ajout = QHBoxLayout()
        ajouter = QPushButton(self.tr("Ajouter des images…"))  # icône d'ajout au lieu du « + » (D70)
        ajouter.clicked.connect(self._ajouter_par_choix)
        poser(ajouter, "ajouter_images")
        self.bouton_coller = QPushButton(self.tr("Coller une image"))
        self.bouton_coller.setToolTip(
            self.tr("Ajoute l'image du presse-papiers (capture d'écran, image copiée, ou "
                    "fichiers copiés dans l'Explorateur). Raccourci : cliquer dans la zone des "
                    "figures, puis Ctrl+V."))
        self.bouton_coller.clicked.connect(self.coller)
        poser(self.bouton_coller, "coller")
        ajout.addWidget(ajouter)
        ajout.addWidget(self.bouton_coller)
        ajout.addWidget(_texte_discret(self.tr("… ou glissez des images ici.")))
        ajout.addStretch()
        disposition.addLayout(ajout)

    # --- disposition ------------------------------------------------------------------

    def _disposition_choisie(self, rang: int) -> None:
        valeur = self._valeurs_disposition[rang]
        if valeur == element_de_cle(self.editeur.document, self.cle).disposition_figures:
            return
        self.editeur.modifier(
            self.tr("Disposition des figures"),
            lambda d: setattr(element_de_cle(d, self.cle), "disposition_figures", valeur))

    # --- choix, import et ajout d'images ----------------------------------------------

    def _dossier_document(self) -> Path | None:
        """Dossier (de travail) du document, ou ``None`` avec un message."""
        dossier = self.editeur.document.dossier
        if dossier is None:
            QMessageBox.information(self, self.tr("Figures"),
                                    self.tr("Enregistrez d'abord le document pour lui donner un "
                                            "dossier."))
        return dossier

    def choisir_fichiers(self, plusieurs: bool = True) -> list[Path]:
        """Boîte de choix d'images ; retourne les fichiers choisis (liste vide : annulé).

        Dossier proposé : celui de la dernière image choisie, au départ celui
        du fichier .mogen (pas ``document.dossier`` : depuis D42, c'est le
        dossier de travail de MOGen, caché à l'utilisateur).
        """
        dossier = self._dossier_document()
        if dossier is None:
            return []
        depart = str(getattr(self.editeur, "dossier_images", None) or dossier)
        if plusieurs:
            noms, _filtre = QFileDialog.getOpenFileNames(
                self, self.tr("Choisir les images à ajouter"), depart,
                _traduire(FILTRE_IMAGES))
        else:
            nom, _filtre = QFileDialog.getOpenFileName(
                self, self.tr("Choisir l'image de la figure"), depart,
                _traduire(FILTRE_IMAGES))
            noms = [nom] if nom else []
        if noms:
            self.editeur.dossier_images = Path(noms[0]).parent
        return [Path(nom) for nom in noms]

    def importer(self, fichiers: list[Path]) -> list[str]:
        """Copie des images dans le dossier du document (D16).

        Retour :
            Chemins relatifs (« images/a.jpg »), dans l'ordre ; liste vide si
            rien n'a pu être copié (message affiché).
        """
        if not fichiers:
            return []
        dossier = self._dossier_document()
        if dossier is None:
            return []
        relatifs = []
        for fichier in fichiers:
            try:
                relatifs.append(edition.importer_image(dossier, fichier))
            except OSError as erreur:
                QMessageBox.warning(self, self.tr("Figures"),
                                    self.tr("Copie de l'image « {fichier} » impossible : {erreur}").format(
                                        fichier=fichier.name, erreur=erreur))
        return relatifs

    def ajouter(self, relatifs: list[str], libelle: str | None = None) -> None:
        """Ajoute une figure par image (déjà copiée), puis place le curseur dans
        le titre de la dernière figure."""
        if libelle is None:
            libelle = self.tr("Ajout de figures")
        if not relatifs:
            return
        self.editeur.modifier(
            libelle, lambda d: edition.ajouter_figures(element_de_cle(d, self.cle), relatifs))
        # Le panneau a été reconstruit : le nouveau panneau donne le focus.
        focaliser = getattr(self.editeur, "focaliser_derniere_figure", None)
        if focaliser is not None:
            QTimer.singleShot(0, focaliser)

    def _ajouter_par_choix(self) -> None:
        self.ajouter(self.importer(self.choisir_fichiers()))

    def ajouter_depuis_mime(self, mime: QMimeData | None, libelle: str) -> bool:
        """Ajoute les images d'un presse-papiers ou d'un dépôt.

        Retour :
            Vrai si au moins une figure a été ajoutée.
        """
        fichiers, refuses, image = images_du_presse_papiers(mime)
        if refuses:
            QMessageBox.information(
                self, self.tr("Figures"),
                self.tr("Fichier(s) ignoré(s), format non accepté : {fichiers}.\n"
                        "Formats acceptés : {formats}.").format(
                    fichiers=', '.join(c.name for c in refuses), formats=', '.join(EXTENSIONS_IMAGES)))
        relatifs = self.importer(fichiers)
        if image is not None:
            dossier = self._dossier_document()
            if dossier is None:
                return False
            try:
                relatifs.append(edition.enregistrer_image_collee(dossier, octets_png(image)))
            except OSError as erreur:
                QMessageBox.warning(self, self.tr("Figures"), self.tr("Enregistrement de l'image "
                                                             "impossible : {erreur}").format(
                                                         erreur=erreur))
        if not relatifs:
            if not refuses:
                QMessageBox.information(self, self.tr("Figures"),
                                        self.tr("Le presse-papiers ne contient pas d'image."))
            return False
        self.ajouter(relatifs, libelle)
        return True

    def coller(self) -> bool:
        """Colle l'image (ou les fichiers image) du presse-papiers."""
        return self.ajouter_depuis_mime(QGuiApplication.clipboard().mimeData(),
                                        self.tr("Collage d'une image"))

    # --- clavier et glisser-déposer (noms imposés par Qt) -------------------------------

    def keyPressEvent(self, evenement) -> None:  # noqa: N802
        if evenement.matches(QKeySequence.StandardKey.Paste):
            self.coller()
            evenement.accept()
            return
        super().keyPressEvent(evenement)

    def dragEnterEvent(self, evenement) -> None:  # noqa: N802
        fichiers, refuses, image = images_du_presse_papiers(evenement.mimeData())
        if fichiers or image is not None or refuses:
            evenement.acceptProposedAction()
        else:
            evenement.ignore()

    def dragMoveEvent(self, evenement) -> None:  # noqa: N802
        self.dragEnterEvent(evenement)

    def dropEvent(self, evenement) -> None:  # noqa: N802
        evenement.acceptProposedAction()
        # Ajout différé : la modification reconstruit le panneau, qui ne doit
        # pas être détruit pendant le traitement de l'événement de dépôt.
        mime = QMimeData()
        for format_mime in evenement.mimeData().formats():
            mime.setData(format_mime, evenement.mimeData().data(format_mime))
        if evenement.mimeData().hasImage():
            mime.setImageData(evenement.mimeData().imageData())
        QTimer.singleShot(0, lambda: self.ajouter_depuis_mime(mime, self.tr("Ajout d'images glissées")))


# ---------------------------------------------------------------------------
# Section ou étape
# ---------------------------------------------------------------------------

class PanneauElement(QWidget):
    """Section, groupe (chapitre…) ou étape : titre, identifiant, blocs, figure.

    Un groupe (D37) se présente comme une section : titre et blocs
    d'introduction, sans identifiant ni figure.
    """

    def __init__(self, editeur, cle: Cle) -> None:
        """Paramètres : editeur — voir le contrat en tête de module ;
        cle — ("section", i), ("groupe", i) ou ("etape", i)."""
        super().__init__()
        self.editeur, self.cle = editeur, cle
        document, structure = editeur.document, editeur.structure
        element = element_de_cle(document, cle)
        est_etape = cle[0] == "etape"
        est_groupe = cle[0] == "groupe"
        est_introduction = tuple(cle) == ("introduction",)

        disposition = QVBoxLayout(self)
        disposition.setSpacing(8)
        if est_introduction:
            # Introduction de la partie opératoire (D38) : des blocs, sans titre.
            disposition.addWidget(_titre_panneau(self.tr("Introduction")))
            disposition.addWidget(_texte_discret(
                self.tr("Blocs placés au début de la partie opératoire, après son titre et avant "
                        "le premier chapitre ou la première étape (consignes générales…).")))

        numero = (document.numero_affiche(element, structure.numerotation)
                  if est_etape or est_groupe else "")
        if est_introduction:
            pass
        elif est_etape:
            disposition.addWidget(_texte_discret(f"{structure.nom_element} {numero}"))
        elif est_groupe:
            disposition.addWidget(_texte_discret(
                self.tr("{nom_niveau} {numero} — texte d'introduction facultatif ; ses étapes "
                        "suivent dans l'arbre.").format(
                    nom_niveau=structure.nom_niveau(element.niveau), numero=numero)))
        else:
            definition = structure.section(element.identifiant)
            disposition.addWidget(_texte_discret(self.tr("Section « {identifiant} »").format(
                                                     identifiant=element.identifiant)))
        self.champ_titre = _grand_champ(ChampTexte(element.titre))
        self.champ_titre.setVisible(not est_introduction)
        if est_etape and document.titres_etapes_facultatifs:
            self.champ_titre.setPlaceholderText(
                self.tr("Titre (facultatif : « {nom_element} {numero} » sinon)").format(
                    nom_element=structure.nom_element, numero=numero))
        elif est_etape:
            self.champ_titre.setPlaceholderText(
                self.tr("Titre — {element_minuscule} {numero} (obligatoire)").format(
                    element_minuscule=structure.element_minuscule, numero=numero))
        elif est_groupe:
            self.champ_titre.setPlaceholderText(
                self.tr("Titre du {niveau} (obligatoire)").format(
                    niveau=structure.nom_niveau(element.niveau).lower()))
        elif not est_introduction:
            self.champ_titre.setPlaceholderText(
                definition.titre_defaut if definition else self.tr("(titre par défaut du pack)"))
        self.champ_titre.textEdited.connect(self._titre_modifie)
        disposition.addWidget(self.champ_titre)

        if est_etape:
            ligne_id = QHBoxLayout()
            ligne_id.addWidget(_texte_discret(self.tr("identifiant :")))
            self.champ_identifiant = ChampTexte(element.identifiant)
            self.champ_identifiant.setToolTip(
                self.tr("Cible des références. Modifier l'identifiant met à jour les références "
                        "de ce document."))
            self.champ_identifiant.setMaximumWidth(320)
            self.champ_identifiant.editingFinished.connect(self._identifiant_modifie)
            ligne_id.addWidget(self.champ_identifiant)
            ligne_id.addStretch()
            disposition.addLayout(ligne_id)

        self.cartes: list[CarteBloc | CarteSchema] = []
        for indice, bloc in enumerate(element.blocs):
            # Schéma bloc (D68) : carte à part (aperçu, légende).
            classe = CarteSchema if bloc.schema is not None else CarteBloc
            carte = classe(editeur, cle, indice, len(element.blocs))
            self.cartes.append(carte)
            disposition.addWidget(carte)

        # Boutons d'ajout : l'icône remplace le « + » des textes d'avant D70.
        ajouter = QPushButton(self.tr("Ajouter un bloc"))
        ajouter.clicked.connect(self._ajouter_bloc)
        poser(ajouter, "ajouter")
        ligne_ajout = QHBoxLayout()
        ligne_ajout.addWidget(ajouter)
        # Schéma bloc (D68) : dans une étape, l'introduction de la partie
        # opératoire et l'introduction d'un chapitre (choix de l'auteur).
        self.bouton_schema: QPushButton | None = None
        if est_etape or est_groupe or est_introduction:
            self.bouton_schema = QPushButton(self.tr("Schéma"))
            poser(self.bouton_schema, "schema")
            self.bouton_schema.setToolTip(self.tr("Ajouter un schéma bloc (blocs, décisions, "
                                                  "flèches), construit dans une fenêtre de dessin"))
            self.bouton_schema.clicked.connect(self._ajouter_schema)
            ligne_ajout.addWidget(self.bouton_schema)
        # Section des documents de référence (D67, clé « references: true » du
        # pack) : bouton qui insère, puis met à jour, la liste des documents cités.
        self.bouton_references: QPushButton | None = None
        if cle[0] == "section" and definition is not None and definition.references:
            deja = liste_references.bloc_liste(element) is not None
            self.bouton_references = QPushButton(
                self.tr("Mettre à jour la liste des documents de référence") if deja
                else self.tr("Liste des documents de référence"))
            poser(self.bouton_references, "actualiser" if deja else "references")
            self.bouton_references.setToolTip(
                self.tr("Liste à puces de tous les documents cités par « → Document… » dans ce "
                        "document (référence et titre), écrite sur deux colonnes dans le Word. "
                        "Recliquer la met à jour."))
            self.bouton_references.clicked.connect(self._liste_references)
            ligne_ajout.addWidget(self.bouton_references)
        ligne_ajout.addStretch()
        disposition.addLayout(ligne_ajout)

        self.panneau_figures: PanneauFigures | None = None
        if est_etape:
            disposition.addSpacing(6)
            self.panneau_figures = PanneauFigures(editeur, cle)
            disposition.addWidget(self.panneau_figures)
        disposition.addStretch()

    def _titre_modifie(self, texte: str) -> None:
        def appliquer(document: Document) -> None:
            element = element_de_cle(document, self.cle)
            ancien = element.titre
            element.titre = texte
            # D27 : l'identifiant d'une étape jamais enregistrée ni référencée
            # suit son titre ; ensuite, il ne change plus tout seul.
            if self.cle[0] == "etape" and element.source is None:
                autres = {e.identifiant for e in document.etapes if e is not element}
                if (element.identifiant == edition.identifiant_depuis_titre(ancien, autres)
                        and edition.references_vers(document, element.identifiant) == 0):
                    element.identifiant = edition.identifiant_depuis_titre(texte, autres)
                    if hasattr(self, "champ_identifiant"):
                        self.champ_identifiant.setText(element.identifiant)

        self.editeur.modifier(self.tr("Titre"), appliquer,
                              regroupement=("titre", self.cle), reconstruire=False)

    def _identifiant_modifie(self) -> None:
        nouveau = self.champ_identifiant.text().strip()
        etape = element_de_cle(self.editeur.document, self.cle)
        if nouveau == etape.identifiant:
            return
        autres = {e.identifiant for e in self.editeur.document.etapes if e is not etape}
        if not identifiant_etape_valide(nouveau) or nouveau in autres:
            raison = (self.tr("déjà utilisé par une autre étape") if nouveau in autres else
                      self.tr("minuscules sans accent, chiffres et tirets, commençant par une "
                              "lettre, 32 caractères au plus"))
            QMessageBox.warning(self, self.tr("Identifiant"), self.tr("Identifiant « {nouveau} » refusé : "
                                                             "{raison}.").format(
                                                         nouveau=nouveau, raison=raison))
            self.champ_identifiant.setText(etape.identifiant)
            return
        self.editeur.modifier(
            self.tr("Renommage de l'étape"),
            lambda d: edition.renommer_etape(d, self.cle[1], nouveau))

    def _liste_references(self) -> None:
        """Insère ou met à jour la liste des documents de référence (D67)."""
        bibliotheque = getattr(self.editeur, "bibliotheque", None)

        def titre_de(reference: str) -> str | None:
            # Titre lu dans la bibliothèque (documents MOGen et documents
            # existants hors MOGen, D65) ; inconnu : référence seule.
            if bibliotheque is None:
                return None
            fiche = bibliotheque.document_portant(reference)
            return fiche.titre if fiche is not None else None

        section = element_de_cle(self.editeur.document, self.cle)
        structure = self.editeur.structure
        self.editeur.modifier(
            self.tr("Liste des documents de référence"),
            lambda d: liste_references.mettre_a_jour(d, section.identifiant,
                                                     structure.types_blocs, titre_de))

    def _ajouter_schema(self) -> None:
        """« + Schéma » : fenêtre de dessin sur un schéma vide ; le bloc n'est
        ajouté qu'après « OK » avec au moins un élément (un seul pas
        d'annulation)."""
        schema = ouvrir_editeur_schema(self, self.editeur, Schema())
        if schema is None or not schema.elements:
            return
        self.editeur.modifier(
            self.tr("Ajout d'un schéma"),
            lambda d: element_de_cle(d, self.cle).blocs.append(
                edition.nouveau_bloc_schema(copy.deepcopy(schema))))

    def _ajouter_bloc(self) -> None:
        self.editeur.modifier(
            self.tr("Ajout d'un bloc"),
            lambda d: element_de_cle(d, self.cle).blocs.append(edition.nouveau_bloc()))
        # Le panneau a été reconstruit : on place le curseur dans le nouveau bloc.
        QTimer.singleShot(0, self.editeur.focaliser_dernier_bloc)


def zone_defilante(contenu: QWidget) -> QScrollArea:
    """Place un panneau dans une zone qui défile verticalement."""
    zone = QScrollArea()
    zone.setWidgetResizable(True)
    zone.setFrameShape(QFrame.Shape.NoFrame)
    zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    contenu.setContentsMargins(12, 8, 12, 8)
    zone.setWidget(contenu)
    return zone
