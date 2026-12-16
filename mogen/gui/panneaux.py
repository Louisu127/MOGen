"""
panneaux.py — Widgets d'édition du panneau central de l'interface.

Rôle du module
--------------
Construire, pour l'élément sélectionné dans l'arbre, la vue qui permet de
le modifier :

    PanneauAccueil      panneau sans élément (fichier illisible…)
    PanneauMetadonnees  champs de « metadonnees »
    PanneauHistorique   tableau des révisions, « Nouvelle révision »
    PanneauElement      section ou étape : titre, identifiant, blocs, figure
        CarteBloc       un bloc : type, barre de mise en forme, ↑ ↓ ⧉ ✕, texte
            EditeurBloc texte mis en forme (WYSIWYG restreint, D20)
            DialogueReferenceDocument  « → Document… » : recherche d'un document
                        de la bibliothèque par titre ou référence (D50)
        PanneauFigure   miniature, titre, choix de l'image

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

import datetime
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QMimeData, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QPixmap, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QAbstractItemView,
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

from .. import edition
from ..balisage import analyser, serialiser
from ..modele import Bloc, Document, Reference, Segment, Style, identifiant_etape_valide
from .conversion_texte import (
    SEPARATEUR_LIGNE,
    etendue_pastille,
    format_pour_styles,
    format_saisie,
    inserer_reference,
    lire_document,
    remplir_document,
    styles_du_format,
)
from .localisation import Cle, element_de_cle

#: Couleur de repère de chaque type de bloc connu (bandeau de la carte).
COULEURS_TYPES = {
    "explication": "#8a8f98",
    "remarque": "#1e73be",
    "attention": "#e08a00",
    "danger": "#c62828",
}
#: Couleur d'un type sans couleur prévue.
COULEUR_TYPE_INCONNU = "#b0b0b0"

#: Largeur maximale de la miniature d'une figure, en pixels.
LARGEUR_MINIATURE = 360

#: Type MIME interne du presse-papiers : contenu de bloc en balisage MOGen,
#: pour que copier-coller entre blocs conserve styles et pastilles.
MIME_CONTENU = "application/x-mogen-contenu"

#: Filtre de la boîte de choix d'image (formats acceptés par le validateur).
FILTRE_IMAGES = "Images (*.jpg *.jpeg *.png *.gif *.bmp *.tif *.tiff)"


# ---------------------------------------------------------------------------
# Libellé des références (pastilles)
# ---------------------------------------------------------------------------

def libelle_reference(document: Document, reference: Reference,
                      numerotation: str = "continue",
                      bibliotheque=None) -> tuple[str, bool]:
    """Texte d'une pastille de référence et existence de sa cible.

    Paramètres :
        numerotation : mode de numérotation du pack (« 2 » ou « 1.2 », D37).
        bibliotheque : bibliothèque des documents (``bibliotheque.Bibliotheque``)
                       ou ``None`` : sert aux références vers un autre document
                       (D50), affichées avec le titre du document cité.

    Retour :
        (texte, trouvée). Exemples : (« étape 1 · Consigner la machine », True),
        (« étape ? · serrage », False), (« DOC012 · Graissage du palier », True),
        (« DOC099 · introuvable », False). Sans bibliothèque, une référence
        vers un autre document est affichée seule et considérée comme trouvée
        (rien ne permet de la vérifier).
    """
    if reference.est_externe:
        if bibliotheque is None:
            return reference.document, True
        fiche = bibliotheque.document_portant(reference.document)
        if fiche is None:
            return f"{reference.document} · introuvable", False
        return (f"{reference.document} · {fiche.titre}" if fiche.titre
                else reference.document), True
    etape = document.etape_par_identifiant(reference.etape)
    if etape is None:
        return f"étape ? · {reference.etape}", False
    numero = document.numero_affiche(etape, numerotation)
    if not etape.titre.strip():
        return f"étape {numero}", True  # étape sans titre (D39)
    return f"étape {numero} · {etape.titre}", True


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


def _bouton_outil(texte: str, aide: str, action: Callable[[], None]) -> QToolButton:
    """Petit bouton qui ne prend pas le focus (la sélection du texte est gardée)."""
    bouton = QToolButton()
    bouton.setText(texte)
    bouton.setToolTip(aide)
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
            message or "Fichier › Nouveau (Ctrl+N) ou Fichier › Ouvrir (Ctrl+O).")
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
    "reference": "Référence",
    "titre": "Titre",
    "type": "Type",
    "revision": "Révision",
    "auteur": "Auteur",
    "date": "Date",
    "verificateur": "Vérificateur",
    "approbateur": "Approbateur",
}


class PanneauMetadonnees(QWidget):
    """Champs de la section « metadonnees » (prévus par la structure + autres)."""

    def __init__(self, editeur) -> None:
        super().__init__()
        self.editeur = editeur
        document, structure = editeur.document, editeur.structure
        disposition = QVBoxLayout(self)
        disposition.addWidget(_titre_panneau("Métadonnées"))
        disposition.addWidget(_texte_discret(
            "* champ obligatoire. La révision et sa date se mettent à jour avec "
            "« Nouvelle révision » dans l'historique."))

        formulaire = QFormLayout()
        formulaire.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.choix_pack = self._liste_packs(editeur)
        if self.choix_pack is not None:
            formulaire.addRow("Pack :", self.choix_pack)
        # Option du document (D39) : clé « options: » du fichier, pas une
        # métadonnée (elle n'apparaît pas dans le Word).
        self.titres_facultatifs = QCheckBox("Titres d'étape facultatifs")
        self.titres_facultatifs.setChecked(document.titres_etapes_facultatifs)
        self.titres_facultatifs.setToolTip(
            "Une étape sans titre est titrée « Étape n » dans le document.")
        self.titres_facultatifs.toggled.connect(lambda coche: editeur.modifier(
            "Titres d'étape facultatifs",
            lambda d: setattr(d, "titres_etapes_facultatifs", coche)))
        formulaire.addRow("Options :", self.titres_facultatifs)
        valeurs = document.metadonnees.valeurs
        noms = list(structure.metadonnees_prevues) + [
            n for n in valeurs if n not in structure.metadonnees_prevues]
        for nom in noms:
            valeur = valeurs.get(nom)
            champ = ChampTexte("" if valeur is None else str(valeur))
            if nom == "date":
                champ.setPlaceholderText("AAAA-MM-JJ")
            champ.textEdited.connect(lambda texte, n=nom: self._modifier(n, texte))
            champ.setToolTip(f"Clé dans le fichier : {nom}")
            etiquette = LIBELLES_METADONNEES.get(nom, nom)
            if nom in structure.metadonnees_obligatoires:
                etiquette += " *"
            if nom not in structure.metadonnees_prevues:
                etiquette += " (non prévu)"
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
        liste.addItem(f"Par défaut ({catalogue.pack_defaut})", None)
        for nom in catalogue.noms():
            liste.addItem(nom, nom)
        if actuel is not None and liste.findData(actuel) < 0:
            liste.addItem(f"{actuel} (introuvable sur ce poste)", actuel)
        liste.setCurrentIndex(max(0, liste.findData(actuel)))
        liste.setToolTip("Pack du document : modèle Word et règles (clé « pack: » du "
                         "fichier). Le document est revérifié avec les règles du pack choisi.")
        liste.activated.connect(lambda indice: editeur.changer_pack(liste.itemData(indice)))
        return liste

    def _modifier(self, nom: str, texte: str) -> None:
        valeur = lire_date(texte) if nom == "date" else texte
        self.editeur.modifier(
            f"Métadonnée « {nom} »",
            lambda d: edition.definir_metadonnee(d, nom, valeur),
            regroupement=("metadonnee", nom), reconstruire=False)


class PanneauHistorique(QWidget):
    """Historique des révisions : tableau modifiable et nouvelle révision."""

    COLONNES = ("Révision", "Date", "Auteur", "Objet")
    CHAMPS = ("indice", "date", "auteur", "objet")

    def __init__(self, editeur) -> None:
        super().__init__()
        self.editeur = editeur
        document = editeur.document
        disposition = QVBoxLayout(self)
        disposition.addWidget(_titre_panneau("Historique des révisions"))

        boutons = QHBoxLayout()
        nouvelle = QPushButton("Nouvelle révision")
        nouvelle.setToolTip("Ajoute la révision suivante, datée d'aujourd'hui, et en fait "
                            "la révision courante du document.")
        nouvelle.clicked.connect(self._nouvelle_revision)
        boutons.addWidget(nouvelle)
        self.supprimer = QPushButton("Supprimer la ligne")
        self.supprimer.clicked.connect(self._supprimer_ligne)
        boutons.addWidget(self.supprimer)
        boutons.addStretch()
        disposition.addLayout(boutons)

        self.tableau = QTableWidget(len(document.historique), len(self.COLONNES))
        self.tableau.setHorizontalHeaderLabels(self.COLONNES)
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

        self.editeur.modifier("Historique", appliquer,
                              regroupement=("historique", ligne, champ), reconstruire=False)

    def _nouvelle_revision(self) -> None:
        auteur = str(self.editeur.document.metadonnees.obtenir("auteur", "") or "")
        self.editeur.modifier(
            "Nouvelle révision",
            lambda d: edition.nouvelle_revision(d, self.editeur.structure, auteur=auteur))

    def _supprimer_ligne(self) -> None:
        ligne = self.tableau.currentRow()
        if ligne < 0:
            return
        self.editeur.modifier("Suppression d'une révision",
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
                                       format_pour_styles(element.styles))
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
        self.choix_type.addItems([t or "(sans type)" for t in types])
        self.choix_type.setCurrentIndex(types.index(bloc.type_bloc))
        self.choix_type.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.choix_type.activated.connect(lambda i: self._changer_type(types[i]))
        entete.addWidget(self.choix_type)
        entete.addSpacing(12)

        self.editeur_texte = EditeurBloc(lambda ref: libelle_reference(
            editeur.document, ref, editeur.structure.numerotation,
            getattr(editeur, "bibliotheque", None)))
        self.boutons_styles: dict[Style, QToolButton] = {}
        for texte, aide, style, reglage in (
            ("G", "Gras (Ctrl+B)", Style.GRAS, lambda f: f.setBold(True)),
            ("I", "Italique (Ctrl+I)", Style.ITALIQUE, lambda f: f.setItalic(True)),
            ("S", "Souligné (Ctrl+U)", Style.SOULIGNE, lambda f: f.setUnderline(True)),
            ("x²", "Exposant", Style.EXPOSANT, None),
            ("x₂", "Indice", Style.INDICE, None),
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

        # Listes (D36) : boutons à bascule, exclusifs ; recliquer le bouton
        # actif revient au texte normal.
        self.boutons_listes: dict[str, QToolButton] = {}
        for texte, aide, forme in (("•", "Liste à puces : une ligne = un élément", "puces"),
                                   ("1.", "Liste numérotée : une ligne = un élément", "numeros")):
            bouton = _bouton_outil(texte, aide, lambda f=forme: self._basculer_liste(f))
            bouton.setCheckable(True)
            bouton.setChecked(bloc.liste == forme)
            self.boutons_listes[forme] = bouton
            entete.addWidget(bouton)

        reference = _bouton_outil("→ Étape", "Insérer une référence à une étape", lambda: None)
        menu = QMenu(reference)
        menu.aboutToShow.connect(lambda: self._remplir_menu_references(menu))
        reference.setMenu(menu)
        reference.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        entete.addWidget(reference)
        # Référence à un autre document (D50) : recherche dans la bibliothèque.
        self.bouton_reference_document = _bouton_outil(
            "→ Document…", "Insérer une référence à un autre document (recherche par titre "
            "ou par référence dans la bibliothèque)", self._choisir_document)
        if getattr(editeur, "bibliotheque", None) is None:
            self.bouton_reference_document.setEnabled(False)
            self.bouton_reference_document.setToolTip(
                "Références à un autre document : indiquez le dossier de la bibliothèque "
                "dans mogen.toml ([bibliotheque] dossier).")
        entete.addWidget(self.bouton_reference_document)
        entete.addStretch()

        haut = _bouton_outil("↑", "Monter le bloc", lambda: self._deplacer(-1))
        haut.setEnabled(indice > 0)
        bas = _bouton_outil("↓", "Descendre le bloc", lambda: self._deplacer(+1))
        bas.setEnabled(indice < nombre_blocs - 1)
        entete.addWidget(haut)
        entete.addWidget(bas)
        entete.addWidget(_bouton_outil("⧉", "Dupliquer le bloc", self._dupliquer))
        entete.addWidget(_bouton_outil("✕", "Supprimer le bloc", self._supprimer))
        disposition.addLayout(entete)

        # --- texte ------------------------------------------------------------
        self.editeur_texte.remplir(bloc.contenu, bloc.liste)
        self.editeur_texte.setPlaceholderText("Saisir le texte du bloc…")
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
            "Saisie", lambda d: edition.definir_contenu(self._bloc(d), contenu),
            regroupement=("texte", self.cle, self.indice), reconstruire=False)

    def _basculer_liste(self, forme: str) -> None:
        """Bouton « • » ou « 1. » : met le bloc en liste, change de forme, ou l'en sort."""
        actuelle = self._bloc(self.editeur.document).liste
        nouvelle = None if actuelle == forme else forme
        libelle = "Texte normal" if nouvelle is None else (
            "Liste à puces" if nouvelle == "puces" else "Liste numérotée")
        self.editeur.modifier(libelle, lambda d: setattr(self._bloc(d), "liste", nouvelle))

    def _changer_type(self, type_bloc: str) -> None:
        if type_bloc != self._bloc(self.editeur.document).type_bloc:
            self.editeur.modifier("Type de bloc",
                                  lambda d: setattr(self._bloc(d), "type_bloc", type_bloc))

    def _deplacer(self, sens: int) -> None:
        self.editeur.modifier(
            "Déplacement d'un bloc",
            lambda d: edition.deplacer(element_de_cle(d, self.cle).blocs,
                                       self.indice, self.indice + sens))

    def _dupliquer(self) -> None:
        def appliquer(document: Document) -> None:
            blocs = element_de_cle(document, self.cle).blocs
            blocs.insert(self.indice + 1, edition.copie_neuve(blocs[self.indice]))
        self.editeur.modifier("Duplication d'un bloc", appliquer)

    def _supprimer(self) -> None:
        self.editeur.modifier("Suppression d'un bloc",
                              lambda d: element_de_cle(d, self.cle).blocs.pop(self.indice))

    def _remplir_menu_references(self, menu: QMenu) -> None:
        """Liste les étapes du document dans le menu « → Étape »."""
        menu.clear()
        document = self.editeur.document
        etapes = document.etapes
        if not etapes:
            menu.addAction("(aucune étape)").setEnabled(False)
        numeros = document.numeros(self.editeur.structure.numerotation)
        for etape in etapes:
            numero = numeros[id(etape)]
            action = menu.addAction(f"{numero}. {etape.titre or f'Étape {numero}'}")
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
        self.setWindowTitle("Référence à un document")
        self.setMinimumSize(560, 420)
        # L'index peut avoir changé (autre fenêtre, document enregistré) :
        # relecture une fois à l'ouverture (rapide : le dossier n'est pas parcouru).
        bibliotheque.charger()

        disposition = QVBoxLayout(self)
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Titre, référence ou dossier (ex. graissage palier)…")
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
            element = QListWidgetItem(f"{fiche.reference}  —  {fiche.titre or '(sans titre)'}")
            element.setData(ROLE_REFERENCE_DOCUMENT, fiche.reference.strip())
            element.setToolTip(fiche.chemin)
            self.liste.addItem(element)
        if fiches:
            self.liste.setCurrentRow(0)  # Entrée choisit directement le premier
        nombre = len(fiches)
        self.etat.setText(f"{nombre} document{'s' if nombre > 1 else ''}" if nombre
                          else "Aucun document ne correspond (« Actualiser » dans la "
                               "bibliothèque relit le dossier).")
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
# Figure
# ---------------------------------------------------------------------------

class PanneauFigure(QFrame):
    """Figure d'une étape : miniature, titre, choix et retrait de l'image."""

    def __init__(self, editeur, cle: Cle) -> None:
        super().__init__()
        self.editeur, self.cle = editeur, cle
        self.setFrameShape(QFrame.Shape.StyledPanel)
        etape = element_de_cle(editeur.document, cle)
        figure = etape.figure
        disposition = QHBoxLayout(self)

        if figure is None:
            disposition.addWidget(_texte_discret("Aucune figure."))
            ajouter = QPushButton("Ajouter une figure…")
            ajouter.clicked.connect(self._choisir_image)
            disposition.addWidget(ajouter)
            disposition.addStretch()
            return

        miniature = QLabel()
        miniature.setMinimumSize(QSize(160, 100))
        miniature.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chemin = editeur.document.chemin_figure(figure) if figure.fichier else None
        image = QPixmap(str(chemin)) if chemin is not None and Path(chemin).is_file() else QPixmap()
        if image.isNull():
            miniature.setText("Image introuvable" if figure.fichier else "Aucun fichier")
            miniature.setStyleSheet("color: #842029; border: 1px dashed #c9a0a5; padding: 12px;")
        else:
            miniature.setPixmap(image.scaledToWidth(
                min(LARGEUR_MINIATURE, image.width()),
                Qt.TransformationMode.SmoothTransformation))
        disposition.addWidget(miniature)

        infos = QVBoxLayout()
        infos.addWidget(_texte_discret("Titre de la figure"))
        self.champ_titre = ChampTexte(figure.titre)
        self.champ_titre.setPlaceholderText("Titre obligatoire")
        self.champ_titre.textEdited.connect(self._titre_modifie)
        infos.addWidget(self.champ_titre)
        infos.addWidget(_texte_discret(figure.fichier or "(fichier non indiqué)"))
        boutons = QHBoxLayout()
        changer = QPushButton("Changer l'image…")
        changer.clicked.connect(self._choisir_image)
        retirer = QPushButton("Retirer la figure")
        retirer.clicked.connect(self._retirer)
        boutons.addWidget(changer)
        boutons.addWidget(retirer)
        boutons.addStretch()
        infos.addLayout(boutons)
        infos.addStretch()
        disposition.addLayout(infos, stretch=1)

    def _titre_modifie(self, texte: str) -> None:
        self.editeur.modifier(
            "Titre de figure",
            lambda d: setattr(element_de_cle(d, self.cle).figure, "titre", texte),
            regroupement=("titre-figure", self.cle), reconstruire=False)

    def _choisir_image(self) -> None:
        """Choisit une image ; si elle est hors du dossier du document, la copie (D16)."""
        dossier = self.editeur.document.dossier
        if dossier is None:
            QMessageBox.information(self, "Figure",
                                    "Enregistrez d'abord le document pour lui donner un dossier.")
            return
        # Dossier proposé : celui de la dernière image choisie, au départ celui
        # du fichier .mogen. Pas ``dossier`` : depuis D42, c'est le dossier de
        # travail de MOGen, caché à l'utilisateur.
        depart = getattr(self.editeur, "dossier_images", None) or dossier
        nom, _filtre = QFileDialog.getOpenFileName(
            self, "Choisir l'image de la figure", str(depart), FILTRE_IMAGES)
        if not nom:
            return
        self.editeur.dossier_images = Path(nom).parent
        try:
            relatif = edition.importer_image(dossier, Path(nom))
        except OSError as erreur:
            QMessageBox.warning(self, "Figure", f"Copie de l'image impossible : {erreur}")
            return
        self.editeur.modifier(
            "Choix d'une image",
            lambda d: edition.definir_figure(element_de_cle(d, self.cle), relatif))

    def _retirer(self) -> None:
        self.editeur.modifier(
            "Retrait de la figure",
            lambda d: edition.definir_figure(element_de_cle(d, self.cle), None))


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
            disposition.addWidget(_titre_panneau("Introduction"))
            disposition.addWidget(_texte_discret(
                "Blocs placés au début de la partie opératoire, après son titre et avant "
                "le premier chapitre ou la première étape (consignes générales…)."))

        numero = (document.numero_affiche(element, structure.numerotation)
                  if est_etape or est_groupe else "")
        if est_introduction:
            pass
        elif est_etape:
            disposition.addWidget(_texte_discret(f"Étape {numero}"))
        elif est_groupe:
            disposition.addWidget(_texte_discret(
                f"{structure.nom_niveau(element.niveau)} {numero} — texte d'introduction "
                "facultatif ; ses étapes suivent dans l'arbre."))
        else:
            definition = structure.section(element.identifiant)
            disposition.addWidget(_texte_discret(f"Section « {element.identifiant} »"))
        self.champ_titre = _grand_champ(ChampTexte(element.titre))
        self.champ_titre.setVisible(not est_introduction)
        if est_etape and document.titres_etapes_facultatifs:
            self.champ_titre.setPlaceholderText(
                f"Titre de l'étape (facultatif : « Étape {numero} » sinon)")
        elif est_etape:
            self.champ_titre.setPlaceholderText("Titre de l'étape (obligatoire)")
        elif est_groupe:
            self.champ_titre.setPlaceholderText(
                f"Titre du {structure.nom_niveau(element.niveau).lower()} (obligatoire)")
        elif not est_introduction:
            self.champ_titre.setPlaceholderText(
                definition.titre_defaut if definition else "(titre par défaut du pack)")
        self.champ_titre.textEdited.connect(self._titre_modifie)
        disposition.addWidget(self.champ_titre)

        if est_etape:
            ligne_id = QHBoxLayout()
            ligne_id.addWidget(_texte_discret("identifiant :"))
            self.champ_identifiant = ChampTexte(element.identifiant)
            self.champ_identifiant.setToolTip(
                "Cible des références. Modifier l'identifiant met à jour les "
                "références de ce document.")
            self.champ_identifiant.setMaximumWidth(320)
            self.champ_identifiant.editingFinished.connect(self._identifiant_modifie)
            ligne_id.addWidget(self.champ_identifiant)
            ligne_id.addStretch()
            disposition.addLayout(ligne_id)

        self.cartes: list[CarteBloc] = []
        for indice in range(len(element.blocs)):
            carte = CarteBloc(editeur, cle, indice, len(element.blocs))
            self.cartes.append(carte)
            disposition.addWidget(carte)

        ajouter = QPushButton("+ Ajouter un bloc")
        ajouter.clicked.connect(self._ajouter_bloc)
        ligne_ajout = QHBoxLayout()
        ligne_ajout.addWidget(ajouter)
        ligne_ajout.addStretch()
        disposition.addLayout(ligne_ajout)

        if est_etape:
            disposition.addSpacing(6)
            disposition.addWidget(PanneauFigure(editeur, cle))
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

        self.editeur.modifier("Titre", appliquer,
                              regroupement=("titre", self.cle), reconstruire=False)

    def _identifiant_modifie(self) -> None:
        nouveau = self.champ_identifiant.text().strip()
        etape = element_de_cle(self.editeur.document, self.cle)
        if nouveau == etape.identifiant:
            return
        autres = {e.identifiant for e in self.editeur.document.etapes if e is not etape}
        if not identifiant_etape_valide(nouveau) or nouveau in autres:
            raison = ("déjà utilisé par une autre étape" if nouveau in autres else
                      "minuscules sans accent, chiffres et tirets, commençant par une "
                      "lettre, 32 caractères au plus")
            QMessageBox.warning(self, "Identifiant", f"Identifiant « {nouveau} » refusé : {raison}.")
            self.champ_identifiant.setText(etape.identifiant)
            return
        self.editeur.modifier(
            "Renommage de l'étape",
            lambda d: edition.renommer_etape(d, self.cle[1], nouveau))

    def _ajouter_bloc(self) -> None:
        self.editeur.modifier(
            "Ajout d'un bloc",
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
