"""
panneau_bibliotheque.py — Catalogue des documents de la bibliothèque (éditeur).

Rôle du module
--------------
Afficher la liste des documents de la bibliothèque (D47), la filtrer, et
ouvrir un document d'un double-clic :

    ┌ Bibliothèque ──────────────────────────────────────────────┐
    │ [Rechercher…        ] [Préfixe : Tous ▾] [Nouveau document…]│
    │ [Actualiser] [Options…]                                     │
    │ 12 documents — D:\\ModesOperatoires                         │
    │ Référence │ Titre                    │ Rév. │ Date │ Dossier│
    │ PRO-012   │ Démontage du carter      │ B    │ …    │ Presses│
    │ PRO-020   │ (illisible)              │      │      │ Tours  │
    └────────────────────────────────────────────────────────────┘

Le panneau est affiché à deux endroits de la fenêtre principale (deux
instances sur la même ``Bibliotheque``) : sur la **page d'accueil** (aucun
document ouvert), et dans un volet (« dock ») affiché ou masqué par
Fichier › Bibliothèque (Ctrl+Maj+B), détachable, quand des documents sont
ouverts.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Ne fait qu'afficher ce que donne
``bibliotheque.Bibliotheque`` (cœur, sans Qt) ; l'ouverture d'un document
est demandée à la fenêtre par le signal ``ouvrirDemande``.

Conventions
-----------
- La liste vient de l'**index** (pas de parcours du dossier à l'affichage) ;
  « Actualiser » reparcourt le dossier (``Bibliotheque.actualiser``).
- Fiche dont le fichier a disparu (déplacé dans l'Explorateur) : ligne
  grisée, « introuvable » ; elle part au prochain « Actualiser ».
- Document illisible : ligne en rouge, le problème en infobulle ; il reste
  ouvrable (l'éditeur affiche alors ses diagnostics).
- La recherche porte sur la référence, le titre et le dossier, sans tenir
  compte des majuscules ni des accents ; tous les mots tapés doivent être
  trouvés (« pro-01 carter »).
- Tri en cliquant sur un titre de colonne ; la date est triée dans l'ordre
  chronologique bien qu'affichée en JJ/MM/AAAA (clé de tri ``ROLE_TRI``).
- Liste « Préfixe » : n'affiche que les documents d'un préfixe de référence
  (« PRO », « MO »…, avec leur nombre), ou ceux dont la référence est hors
  format ; s'ajoute à la recherche. La colonne Référence se trie par préfixe
  puis par **numéro** (PRO999 avant PRO1000).
- Bouton « Nouveau document… » : signal ``nouveauDemande`` ; la fenêtre crée
  le document **dans la bibliothèque** puis l'actualise.
- Bouton « Options… » (D48) : options de la bibliothèque
  (``DialogueOptionsBibliotheque``), aujourd'hui la numérotation automatique
  des nouveaux documents. L'activer actualise d'abord le dossier : chaque
  compteur part du plus haut numéro enregistré pour son préfixe.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..bibliotheque import Bibliotheque, Fiche, analyser_reference, texte_de_recherche
from ..erreurs import ErreurMogen

#: Rôle Qt sous lequel chaque ligne garde le chemin relatif de sa fiche.
ROLE_CHEMIN = Qt.ItemDataRole.UserRole
#: Rôle Qt de la clé de tri d'une case (texte affiché sinon).
ROLE_TRI = Qt.ItemDataRole.UserRole + 1
#: Rôle Qt du préfixe de référence d'une ligne ("" : référence hors format).
ROLE_PREFIXE = Qt.ItemDataRole.UserRole + 2

#: Valeur de la liste « Préfixe » pour « tous les documents ».
TOUS_PREFIXES = None
#: Valeur de la liste « Préfixe » pour les références hors format.
HORS_FORMAT = ""

#: Colonnes du tableau : (titre, largeur fixe ou None pour étirer).
COLONNES = (("Référence", 110), ("Titre", None), ("Rév.", 50), ("Date", 90),
            ("Dossier", 140))

#: Couleurs (lisibilité seulement, sans lien avec la charte).
COULEUR_INTROUVABLE = QColor("#9ca3af")
COULEUR_ILLISIBLE = QColor("#b91c1c")


class _Case(QTableWidgetItem):
    """Case du tableau triée sur sa clé ``ROLE_TRI`` (sans accents ni majuscules).

    Sans clé, Qt trierait le texte affiché : « 27/10/2026 » avant
    « 28/03/2026 », et « É » après « Z ».
    """

    def __lt__(self, autre: QTableWidgetItem) -> bool:  # noqa: D105
        return str(self.data(ROLE_TRI)) < str(autre.data(ROLE_TRI))


class PanneauBibliotheque(QWidget):
    """Liste des documents de la bibliothèque, avec recherche et ouverture.

    Signaux :
        ouvrirDemande(Path) : double-clic (ou Entrée) sur un document existant.
        nouveauDemande      : bouton « Nouveau document… » (créer un document
                              rangé dans la bibliothèque).
    """

    ouvrirDemande = Signal(object)
    nouveauDemande = Signal()

    def __init__(self, bibliotheque: Bibliotheque | None) -> None:
        """Paramètres :
            bibliotheque : bibliothèque configurée, ou ``None`` (aucune dans
                           mogen.toml : le panneau explique comment la régler).
        """
        super().__init__()
        self.bibliotheque = bibliotheque
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(4, 4, 4, 4)

        ligne = QHBoxLayout()
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher (référence, titre, dossier)…")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.textChanged.connect(self._filtrer)
        ligne.addWidget(self.recherche, stretch=1)
        self.filtre_prefixe = QComboBox()
        self.filtre_prefixe.setToolTip("N'afficher que les documents d'un préfixe de référence")
        self.filtre_prefixe.currentIndexChanged.connect(self._filtrer)
        ligne.addWidget(self.filtre_prefixe)
        self.bouton_nouveau = QPushButton("Nouveau document…")
        self.bouton_nouveau.setToolTip("Créer un document rangé dans la bibliothèque")
        self.bouton_nouveau.clicked.connect(self.nouveauDemande)
        ligne.addWidget(self.bouton_nouveau)
        disposition.addLayout(ligne)

        ligne = QHBoxLayout()
        self.bouton_actualiser = QPushButton("Actualiser")
        self.bouton_actualiser.setToolTip(
            "Reparcourir le dossier de la bibliothèque : documents ajoutés, déplacés ou "
            "supprimés en dehors de MOGen (dans l'Explorateur).")
        self.bouton_actualiser.clicked.connect(self.actualiser)
        ligne.addWidget(self.bouton_actualiser)
        self.bouton_options = QPushButton("Options…")
        self.bouton_options.setToolTip("Options de la bibliothèque : numérotation automatique "
                                       "des nouveaux documents.")
        self.bouton_options.clicked.connect(self.ouvrir_options)
        ligne.addWidget(self.bouton_options)
        ligne.addStretch()
        disposition.addLayout(ligne)

        self.etat = QLabel()
        self.etat.setWordWrap(True)
        self.etat.setStyleSheet("color: #6b7280;")
        disposition.addWidget(self.etat)

        self.tableau = QTableWidget(0, len(COLONNES))
        self.tableau.setHorizontalHeaderLabels([titre for titre, _l in COLONNES])
        self.tableau.verticalHeader().setVisible(False)
        self.tableau.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tableau.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tableau.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tableau.setWordWrap(False)
        entete = self.tableau.horizontalHeader()
        for colonne, (_titre, largeur) in enumerate(COLONNES):
            if largeur is None:
                entete.setSectionResizeMode(colonne, QHeaderView.ResizeMode.Stretch)
            else:
                entete.setSectionResizeMode(colonne, QHeaderView.ResizeMode.Interactive)
                self.tableau.setColumnWidth(colonne, largeur)
        # Tri initial : référence croissante (Qt trierait sinon à l'envers).
        entete.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        self.tableau.itemActivated.connect(self._ligne_activee)
        disposition.addWidget(self.tableau)

        #: Message du dernier « Actualiser », affiché une seule fois (``afficher``).
        self._dernier_bilan: str | None = None
        self.afficher()

    # --- affichage ------------------------------------------------------------------

    def afficher(self) -> None:
        """Relit l'index et remplit le tableau (la recherche en cours est gardée)."""
        actif = self.bibliotheque is not None
        self.recherche.setEnabled(actif)
        self.bouton_actualiser.setEnabled(actif)
        self.bouton_options.setEnabled(actif)
        self.bouton_nouveau.setEnabled(actif)
        self.filtre_prefixe.setEnabled(actif)
        if not actif:
            self.tableau.setRowCount(0)
            self.etat.setText(
                "Aucune bibliothèque configurée. Indiquez le dossier de vos documents dans "
                "mogen.toml, section [bibliotheque] (ex. dossier = 'D:\\ModesOperatoires'), "
                "puis relancez MOGen.")
            return
        self.bibliotheque.charger()
        fiches = self.bibliotheque.fiches()
        self.tableau.setSortingEnabled(False)  # sinon les lignes bougent pendant le remplissage
        self.tableau.setRowCount(len(fiches))
        for ligne, fiche in enumerate(fiches):
            self._remplir_ligne(ligne, fiche)
        self.tableau.setSortingEnabled(True)
        self._remplir_prefixes(fiches)
        self._filtrer()
        # Le bilan d'« Actualiser » n'est montré qu'une fois (pas à chaque
        # rafraîchissement après un enregistrement).
        self._dernier_bilan = None

    def _remplir_prefixes(self, fiches: list[Fiche]) -> None:
        """Liste « Préfixe » : tous, puis chaque préfixe présent avec son nombre de documents.

        Le choix en cours est gardé s'il existe encore (rafraîchissement après
        un enregistrement).
        """
        comptes: dict[str, int] = {}
        for fiche in fiches:
            prefixe = _prefixe(fiche.reference)
            comptes[prefixe] = comptes.get(prefixe, 0) + 1
        choisi = self.filtre_prefixe.currentData()
        self.filtre_prefixe.blockSignals(True)
        self.filtre_prefixe.clear()
        self.filtre_prefixe.addItem(f"Tous les préfixes ({len(fiches)})", TOUS_PREFIXES)
        for prefixe in sorted(p for p in comptes if p):
            self.filtre_prefixe.addItem(f"{prefixe} ({comptes[prefixe]})", prefixe)
        if HORS_FORMAT in comptes:
            self.filtre_prefixe.addItem(f"Hors format ({comptes[HORS_FORMAT]})", HORS_FORMAT)
        index = self.filtre_prefixe.findData(choisi)
        self.filtre_prefixe.setCurrentIndex(index if index >= 0 else 0)
        self.filtre_prefixe.blockSignals(False)

    def choisir_prefixe(self, prefixe: str | None) -> bool:
        """Sélectionne un préfixe dans la liste (``None`` : tous ; "" : hors format).

        Retour : vrai si ce choix existe.
        """
        index = self.filtre_prefixe.findData(prefixe)
        if index < 0:
            return False
        self.filtre_prefixe.setCurrentIndex(index)
        return True

    def _remplir_ligne(self, ligne: int, fiche: Fiche) -> None:
        """Une ligne du tableau pour une fiche (couleur selon son état)."""
        existe = self.bibliotheque.existe(fiche)
        dossier = fiche.chemin.rpartition("/")[0] or "."
        titre = fiche.titre if not fiche.probleme else (fiche.titre or "(document illisible)")
        valeurs = (fiche.reference or Path(fiche.chemin).stem, titre, fiche.revision,
                   _date_affichee(fiche.date), dossier)
        if not existe:
            infobulle = (f"Introuvable : {fiche.chemin} (déplacé ou supprimé ?). "
                         "« Actualiser » met la liste à jour.")
        elif fiche.probleme:
            infobulle = f"{fiche.chemin}\nDocument illisible : {fiche.probleme}"
        else:
            infobulle = fiche.chemin
        for colonne, valeur in enumerate(valeurs):
            element = _Case(valeur)
            element.setData(ROLE_CHEMIN, fiche.chemin)
            # Clés de tri : référence par préfixe puis numéro (PRO999 avant
            # PRO1000) ; date AAAA-MM-JJ (ordre chronologique) ; autres :
            # texte simplifié.
            if colonne == 0:
                element.setData(ROLE_TRI, _cle_tri_reference(valeur))
            elif colonne == 3:
                element.setData(ROLE_TRI, fiche.date)
            else:
                element.setData(ROLE_TRI, texte_de_recherche(valeur))
            element.setData(ROLE_PREFIXE, _prefixe(fiche.reference))
            element.setToolTip(infobulle)
            if not existe:
                element.setForeground(QBrush(COULEUR_INTROUVABLE))
                if colonne == 1:
                    element.setText(f"{valeur} — introuvable")
            elif fiche.probleme:
                element.setForeground(QBrush(COULEUR_ILLISIBLE))
            self.tableau.setItem(ligne, colonne, element)

    def _filtrer(self, *_ignores) -> None:
        """Masque les lignes hors du préfixe choisi ou sans tous les mots recherchés."""
        mots = texte_de_recherche(self.recherche.text()).split()
        prefixe = self.filtre_prefixe.currentData()
        visibles = 0
        for ligne in range(self.tableau.rowCount()):
            # Référence, titre et chemin complet (le dossier en fait partie).
            reference, titre = self.tableau.item(ligne, 0), self.tableau.item(ligne, 1)
            cible = texte_de_recherche(
                f"{reference.text()} {titre.text()} {reference.data(ROLE_CHEMIN)}")
            visible = all(mot in cible for mot in mots) and (
                prefixe is TOUS_PREFIXES or reference.data(ROLE_PREFIXE) == prefixe)
            self.tableau.setRowHidden(ligne, not visible)
            visibles += visible
        self._afficher_etat(visibles)

    def _afficher_etat(self, visibles: int) -> None:
        """Ligne d'état : nombre de documents, problème d'index, bilan d'actualisation."""
        total = self.tableau.rowCount()
        if self.bibliotheque.probleme:
            texte = self.bibliotheque.probleme
        else:
            texte = (f"{total} document{'s' if total > 1 else ''}" if visibles == total
                     else f"{visibles} sur {total} documents")
            texte += f" — {self.bibliotheque.dossier}"
            if self.bibliotheque.options.numerotation_automatique:
                texte += " — numérotation automatique"
        if self.bibliotheque.probleme_options:
            texte += f"\n{self.bibliotheque.probleme_options}"
        if self._dernier_bilan:
            texte = f"{self._dernier_bilan}\n{texte}"
        self.etat.setText(texte)

    # --- actions ---------------------------------------------------------------------

    def actualiser(self) -> None:
        """Bouton « Actualiser » : reparcourt le dossier et met l'index à jour."""
        if self.bibliotheque is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rapport = self.bibliotheque.actualiser()
            self._dernier_bilan = f"Actualisé : {rapport.resume()}"
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            self._dernier_bilan = f"Actualisation impossible : {detail}"
        finally:
            QApplication.restoreOverrideCursor()
        self.afficher()

    def ouvrir_options(self) -> None:
        """Bouton « Options… » : boîte des options, appliquées si elles changent."""
        if self.bibliotheque is None:
            return
        self.bibliotheque.charger()
        dialogue = DialogueOptionsBibliotheque(self, self.bibliotheque)
        if dialogue.exec() != QDialog.DialogCode.Accepted:
            return
        active = dialogue.case_numerotation.isChecked()
        if active != self.bibliotheque.options.numerotation_automatique:
            self.appliquer_numerotation(active)

    def appliquer_numerotation(self, active: bool) -> None:
        """Active ou désactive la numérotation automatique ; bilan dans la ligne d'état."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.bibliotheque.activer_numerotation(active)
            if active:
                prochaines = texte_prochaines_references(self.bibliotheque)
                self._dernier_bilan = ("Numérotation automatique activée"
                                       + (f" ; prochaines références : {prochaines}."
                                          if prochaines else "."))
            else:
                self._dernier_bilan = "Numérotation automatique désactivée."
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            self._dernier_bilan = f"Options non modifiées : {detail}"
        finally:
            QApplication.restoreOverrideCursor()
        self.afficher()

    def chemin_de_ligne(self, ligne: int) -> Path | None:
        """Fichier ``.mogen`` d'une ligne du tableau, ou ``None``."""
        element = self.tableau.item(ligne, 0)
        if element is None or self.bibliotheque is None:
            return None
        return self.bibliotheque.dossier.joinpath(*element.data(ROLE_CHEMIN).split("/"))

    def _ligne_activee(self, element: QTableWidgetItem) -> None:
        """Double-clic ou Entrée : ouvre le document (s'il existe toujours)."""
        chemin = self.chemin_de_ligne(element.row())
        if chemin is None:
            return
        if not chemin.is_file():
            self.etat.setText(f"{chemin.name} est introuvable : « Actualiser » met la "
                              "liste à jour.")
            return
        self.ouvrirDemande.emit(chemin)


def _prefixe(reference: str) -> str:
    """Préfixe d'une référence au format (« PRO012 » → « PRO »), "" si hors format."""
    analyse = analyser_reference(reference)
    return analyse[0] if analyse else HORS_FORMAT


def _cle_tri_reference(texte: str) -> str:
    """Clé de tri de la colonne Référence : préfixe puis numéro sur 9 chiffres.

    Sans elle, « PRO1000 » serait classé avant « PRO999 » (ordre du texte).
    Les références hors format sont triées sur leur texte simplifié.
    """
    analyse = analyser_reference(texte)
    if analyse is None:
        return texte_de_recherche(texte)
    return f"{analyse[0].casefold()}{analyse[1]:09d}"


def _date_affichee(date: str) -> str:
    """AAAA-MM-JJ → JJ/MM/AAAA ; tout autre texte tel quel."""
    morceaux = date.split("-")
    if len(morceaux) == 3 and all(m.isdigit() for m in morceaux):
        return f"{morceaux[2]}/{morceaux[1]}/{morceaux[0]}"
    return date


def texte_prochaines_references(bibliotheque: Bibliotheque) -> str:
    """« MO002, PRO013 » : prochaine référence de chaque préfixe connu (compteurs, index)."""
    prefixes = sorted(set(bibliotheque.options.compteurs) | set(bibliotheque.plus_hauts_numeros()))
    return ", ".join(bibliotheque.prochaine_reference(p) for p in prefixes)


class DialogueOptionsBibliotheque(QDialog):
    """Options de la bibliothèque (D48) : numérotation automatique des nouveaux documents."""

    def __init__(self, parent, bibliotheque: Bibliotheque) -> None:
        """Paramètres :
            bibliotheque : bibliothèque dont les options sont affichées (non
                           modifiées ici : l'appelant applique le choix).
        """
        super().__init__(parent)
        self.setWindowTitle("Options de la bibliothèque")
        self.setMinimumWidth(480)
        disposition = QVBoxLayout(self)
        self.case_numerotation = QCheckBox("Numérotation automatique des nouveaux documents")
        self.case_numerotation.setChecked(bibliotheque.options.numerotation_automatique)
        disposition.addWidget(self.case_numerotation)
        explication = QLabel(
            "Dans « Nouveau document », tapez seulement le préfixe (ex. PRO) : MOGen "
            "attribue le numéro suivant de ce préfixe (ex. PRO013). Un compteur par "
            "préfixe. À l'activation, le dossier est actualisé et chaque compteur part du "
            "plus haut numéro enregistré pour son préfixe.")
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #6b7280;")
        disposition.addWidget(explication)
        if bibliotheque.options.numerotation_automatique:
            prochaines = texte_prochaines_references(bibliotheque)
            self.etiquette_prochaines = QLabel(
                f"Prochaines références : {prochaines}" if prochaines
                else "Aucune référence au format dans la bibliothèque.")
            self.etiquette_prochaines.setWordWrap(True)
            disposition.addWidget(self.etiquette_prochaines)
        if bibliotheque.probleme_options:
            probleme = QLabel(bibliotheque.probleme_options)
            probleme.setWordWrap(True)
            probleme.setStyleSheet("color: #b91c1c;")
            disposition.addWidget(probleme)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        disposition.addWidget(boutons)
