"""
panneau_bibliotheque.py — Catalogue des documents de la bibliothèque (éditeur).

Rôle du module
--------------
Afficher la liste des documents de la bibliothèque (D47), la filtrer, et
ouvrir un document d'un double-clic :

    ┌ Bibliothèque ──────────────────────────────────────────────┐
    │ [Rechercher…        ] [Préfixe : Tous ▾] [Nouveau document…]│
    │ [Actualiser] [Options…] [Importer…]                         │
    │ 12 documents — D:\\ModesOperatoires                         │
    │ Référence │ Titre              │ Rév. │ Date │ Dossier│ État │
    │ PRO-012   │ Démontage du carter│ B    │ …    │ Presses│ ● Dif.│
    │ PRO-020   │ (illisible)        │      │      │ Tours  │      │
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
- Colonne **« État »** (D71) : « Diffusée » (pastille verte) si la copie
  figée de la révision courante est dans le dossier de diffusion
  (``dossier_diffusion``, réglé par la fenêtre ; ``diffusion.etat_revision``),
  « Brouillon » (pastille grise) sinon, « Existant » pour une fiche de
  document hors MOGen ; vide pour un fichier introuvable ou illisible.
- **Présentation compacte** (``compact=True``, page d'accueil, D71) : la
  bibliothèque n'a qu'un tiers de la largeur ; recherche seule sur sa ligne,
  colonnes Date et Dossier masquées (reprises dans l'infobulle de la ligne).
- Bouton « Nouveau document… » : signal ``nouveauDemande`` ; la fenêtre crée
  le document **dans la bibliothèque** puis l'actualise.
- **Documents existants hors MOGen** (D65, module ``existants``) : bouton
  « Importer… » (palpe les dossiers ``dossiers_existants`` de mogen.toml et
  crée les fiches « épouvantails », bilan dans une boîte) ; leurs lignes sont
  en *italique*, la colonne « Rév. » montre l'indice saisi à la main.
  Double-clic : le fichier d'origine s'ouvre dans son application (le Word
  de préférence, sinon le PDF) ; MOGen ne le modifie jamais. Clic droit :
  ouvrir un fichier précis (Word ou PDF), son dossier, ou « Modifier la
  fiche… » (titre, indice : ``DialogueFicheExistant``). Fichier d'origine
  disparu : ligne grisée, « fichier d'origine introuvable ».
- Bouton « Options… » (D48) : options de la bibliothèque
  (``DialogueOptionsBibliotheque``), aujourd'hui la numérotation automatique
  des nouveaux documents. L'activer actualise d'abord le dossier : chaque
  compteur part du plus haut numéro enregistré pour son préfixe.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import diffusion, existants, traduction
from ..bibliotheque import Bibliotheque, Fiche, analyser_reference, texte_de_recherche
from ..erreurs import ErreurMogen
from .icones import icone, pastille, poser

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
#: « État » (D71) en dernier : les numéros des colonnes plus anciennes ne
#: changent pas (tri, tests).
#: Titres marqués pour la traduction, traduits à l'affichage (D72).
COLONNES = (
    (QT_TRANSLATE_NOOP("panneau_bibliotheque", "Référence"), 110),
    (QT_TRANSLATE_NOOP("panneau_bibliotheque", "Titre"), None),
    (QT_TRANSLATE_NOOP("panneau_bibliotheque", "Rév."), 50),
    (QT_TRANSLATE_NOOP("panneau_bibliotheque", "Date"), 90),
    (QT_TRANSLATE_NOOP("panneau_bibliotheque", "Dossier"), 140),
    (QT_TRANSLATE_NOOP("panneau_bibliotheque", "État"), 100),
)
#: Numéro de la colonne « État » (D71).
COLONNE_ETAT = 5
#: Colonnes masquées en présentation compacte (page d'accueil, D71 : la
#: bibliothèque n'y a qu'un tiers de la largeur) : Date et Dossier, gardés
#: dans l'infobulle de la ligne et dans le volet « Bibliothèque ».
COLONNES_MASQUEES_COMPACT = (3, 4)
#: Libellé de l'état d'un document existant hors MOGen (D65, D71).
ETAT_EXISTANT = QT_TRANSLATE_NOOP("panneau_bibliotheque", "Existant")

#: Couleurs (lisibilité seulement, sans lien avec la charte).
COULEUR_INTROUVABLE = QColor("#9ca3af")
COULEUR_ILLISIBLE = QColor("#b91c1c")

def libelle_etat(etat: str) -> str:
    """Libellé traduit de la colonne « État » (D71, D72) : état d'une révision
    (``diffusion.libelle_etat``) ou « Existant » pour une fiche hors MOGen."""
    if etat == "existant":
        return QCoreApplication.translate("panneau_bibliotheque", ETAT_EXISTANT)
    return diffusion.libelle_etat(etat)
#: Rôle de couleur de la pastille de chaque état (icones.pastille).
ROLES_ETATS = {"diffusee": "succes", "brouillon": "neutre"}

#: Nombre de lignes de détail montrées dans le bilan d'un import (le reste
#: est résumé : « … et 12 autres »), pour que la boîte tienne à l'écran.
LIGNES_BILAN_MAX = 15


def ouvrir_fichier_systeme(chemin: Path) -> bool:
    """Ouvre un fichier (ou un dossier) avec l'application de Windows (D65).

    Sert aux documents existants hors MOGen : Word, lecteur PDF, Explorateur.
    Fonction à part pour que les tests puissent la remplacer.

    Retour :
        Vrai si le système a accepté d'ouvrir le fichier.
    """
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(chemin)))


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

    def __init__(self, bibliotheque: Bibliotheque | None, compact: bool = False) -> None:
        """Paramètres :
            bibliotheque : bibliothèque configurée, ou ``None`` (aucune dans
                           mogen.toml : le panneau explique comment la régler).
            compact      : présentation étroite de la page d'accueil (D71) :
                           recherche seule sur sa ligne, colonnes Date et
                           Dossier masquées.
        """
        super().__init__()
        self.bibliotheque = bibliotheque
        self.compact = compact
        #: Dossier de diffusion (``mogen.toml``) : colonne « État » (D71) ;
        #: ``None`` = aucune révision diffusée. Réglé par la fenêtre.
        self.dossier_diffusion: Path | None = None
        disposition = QVBoxLayout(self)
        # Accueil : aligné sur le titre « Bibliothèque » placé au-dessus.
        disposition.setContentsMargins(*((0, 0, 0, 0) if compact else (4, 4, 4, 4)))

        ligne = QHBoxLayout()
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText(self.tr("Rechercher (référence, titre, dossier)…"))
        self.recherche.setClearButtonEnabled(True)
        # Loupe en tête du champ (D70) : signale un champ de recherche.
        self.recherche.addAction(icone("rechercher"), QLineEdit.ActionPosition.LeadingPosition)
        self.recherche.textChanged.connect(self._filtrer)
        ligne.addWidget(self.recherche, stretch=1)
        if compact:
            # Page d'accueil (D71) : préfixe et « Nouveau » sur une 2e ligne.
            disposition.addLayout(ligne)
            ligne = QHBoxLayout()
        self.filtre_prefixe = QComboBox()
        self.filtre_prefixe.setToolTip(self.tr("N'afficher que les documents d'un préfixe de "
                                               "référence"))
        self.filtre_prefixe.currentIndexChanged.connect(self._filtrer)
        ligne.addWidget(self.filtre_prefixe)
        self.bouton_nouveau = QPushButton(self.tr("Nouveau document…"))
        self.bouton_nouveau.setToolTip(self.tr("Créer un document rangé dans la bibliothèque"))
        self.bouton_nouveau.clicked.connect(self.nouveauDemande)
        poser(self.bouton_nouveau, "nouveau")
        ligne.addWidget(self.bouton_nouveau)
        disposition.addLayout(ligne)

        ligne = QHBoxLayout()
        self.bouton_actualiser = QPushButton(self.tr("Actualiser"))
        self.bouton_actualiser.setToolTip(
            self.tr("Reparcourir le dossier de la bibliothèque : documents ajoutés, déplacés ou "
                    "supprimés en dehors de MOGen (dans l'Explorateur)."))
        self.bouton_actualiser.clicked.connect(self.actualiser)
        poser(self.bouton_actualiser, "actualiser")
        ligne.addWidget(self.bouton_actualiser)
        self.bouton_options = QPushButton(self.tr("Options…"))
        self.bouton_options.setToolTip(self.tr("Options de la bibliothèque : numérotation "
                                               "automatique des nouveaux documents."))
        self.bouton_options.clicked.connect(self.ouvrir_options)
        poser(self.bouton_options, "options")
        ligne.addWidget(self.bouton_options)
        self.bouton_importer = QPushButton(self.tr("Importer…"))
        self.bouton_importer.setToolTip(
            self.tr("Importer les documents existants hors MOGen (Word, PDF) des dossiers réglés "
                    "dans Fichier › Préférences › Documents : une fiche par référence, pour les "
                    "citer, éviter les doublons et les ouvrir. Les fichiers ne sont pas modifiés."))
        self.bouton_importer.clicked.connect(self.importer_existants)
        poser(self.bouton_importer, "importer")
        ligne.addWidget(self.bouton_importer)
        ligne.addStretch()
        disposition.addLayout(ligne)

        self.etat = QLabel()
        self.etat.setWordWrap(True)
        self.etat.setStyleSheet("color: #6b7280;")
        disposition.addWidget(self.etat)

        self.tableau = QTableWidget(0, len(COLONNES))
        self.tableau.setHorizontalHeaderLabels(
            [QCoreApplication.translate("panneau_bibliotheque", titre) for titre, _l in COLONNES])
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
        for colonne in (COLONNES_MASQUEES_COMPACT if compact else ()):
            self.tableau.setColumnHidden(colonne, True)
        # Tri initial : référence croissante (Qt trierait sinon à l'envers).
        entete.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        self.tableau.itemActivated.connect(self._ligne_activee)
        # Clic droit : ouvrir un fichier d'origine précis, modifier la fiche (D65).
        self.tableau.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tableau.customContextMenuRequested.connect(self._menu_contextuel)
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
        self.bouton_importer.setEnabled(actif)
        self.bouton_nouveau.setEnabled(actif)
        self.filtre_prefixe.setEnabled(actif)
        if not actif:
            self.tableau.setRowCount(0)
            self.etat.setText(
                self.tr("Aucune bibliothèque configurée. Indiquez le dossier de vos documents "
                        "dans mogen.toml, section [bibliotheque] (ex. dossier = "
                        "'D:\\ModesOperatoires'), puis relancez MOGen."))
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
        self.filtre_prefixe.addItem(self.tr("Tous les préfixes ({nombre})").format(
                                        nombre=len(fiches)), TOUS_PREFIXES)
        for prefixe in sorted(p for p in comptes if p):
            self.filtre_prefixe.addItem(f"{prefixe} ({comptes[prefixe]})", prefixe)
        if HORS_FORMAT in comptes:
            self.filtre_prefixe.addItem(self.tr("Hors format ({nombre})").format(
                                            nombre=comptes[HORS_FORMAT]), HORS_FORMAT)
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
        titre = fiche.titre if not fiche.probleme else (fiche.titre or self.tr("(document illisible)"))
        if fiche.est_existant and fiche.avertissement and existe and not fiche.probleme:
            titre = f"{titre} — {fiche.avertissement}"
        etat = self._etat_fiche(fiche, existe)
        valeurs = (fiche.reference or Path(fiche.chemin).stem, titre, fiche.revision,
                   _date_affichee(fiche.date), dossier, libelle_etat(etat))
        if not existe:
            infobulle = self.tr("Introuvable : {chemin} (déplacé ou supprimé ?). « Actualiser » "
                                 "met la liste à jour.").format(chemin=fiche.chemin)
        elif fiche.probleme:
            infobulle = self.tr("{chemin}\nDocument illisible : {probleme}").format(
                            chemin=fiche.chemin, probleme=fiche.probleme)
        elif fiche.est_existant:
            infobulle = self.tr("Document existant hors MOGen (Word ou PDF), fiche {chemin}.\n"
                                 "Double-clic : ouvrir le fichier d'origine ; clic droit : "
                                 "autres fichiers, modifier la fiche (titre, indice).").format(
                             chemin=fiche.chemin)
            if fiche.avertissement:
                infobulle += self.tr("\n{avertissement} : relancez « Importer… ».").format(
                                 avertissement=fiche.avertissement.capitalize())
        else:
            infobulle = fiche.chemin
        if self.compact:
            # Date et dossier masqués à l'accueil : repris dans l'infobulle.
            infobulle += self.tr("\nDate : {date} ; dossier : {dossier}").format(
                             date=_date_affichee(fiche.date) or '—', dossier=dossier)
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
            if colonne == COLONNE_ETAT and etat in ROLES_ETATS:
                # Pastille de couleur + texte (la couleur seule ne suffit pas).
                element.setIcon(pastille(ROLES_ETATS[etat]))
            if not existe:
                element.setForeground(QBrush(COULEUR_INTROUVABLE))
                if colonne == 1:
                    element.setText(self.tr("{texte} — introuvable").format(texte=valeur))
            elif fiche.probleme:
                element.setForeground(QBrush(COULEUR_ILLISIBLE))
            elif fiche.est_existant and fiche.avertissement:
                element.setForeground(QBrush(COULEUR_INTROUVABLE))
            if fiche.est_existant:
                police = element.font()
                police.setItalic(True)
                element.setFont(police)
            self.tableau.setItem(ligne, colonne, element)

    def _etat_fiche(self, fiche: Fiche, existe: bool) -> str:
        """État affiché d'une fiche (D71) : « diffusee », « brouillon », « existant »
        ou "" (fichier introuvable ou illisible : pas d'état à donner)."""
        if not existe or fiche.probleme:
            return ""
        if fiche.est_existant:
            return "existant"
        return diffusion.etat_revision(self.dossier_diffusion, fiche.reference, fiche.revision)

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
                     else self.tr("{visibles} sur {total} documents").format(
                              visibles=visibles, total=total))
            texte += f" — {self.bibliotheque.dossier}"
            if self.bibliotheque.options.numerotation_automatique:
                texte += self.tr(" — numérotation automatique")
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
            self._dernier_bilan = self.tr("Actualisé : {resume}").format(resume=rapport.resume())
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            self._dernier_bilan = self.tr("Actualisation impossible : {detail}").format(
                                      detail=detail)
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
                self._dernier_bilan = (self.tr("Numérotation automatique activée")
                                       + (self.tr(" ; prochaines références : {prochaines}.").format(
                                              prochaines=prochaines)
                                          if prochaines else "."))
            else:
                self._dernier_bilan = self.tr("Numérotation automatique désactivée.")
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            self._dernier_bilan = self.tr("Options non modifiées : {detail}").format(detail=detail)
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
            self.etat.setText(self.tr("{fichier} est introuvable : « Actualiser » met la liste à "
                                      "jour.").format(fichier=chemin.name))
            return
        if chemin.suffix.lower() == existants.EXTENSION_EXISTANT:
            self.ouvrir_origine(chemin)
            return
        self.ouvrirDemande.emit(chemin)

    # --- documents existants hors MOGen (D65) ------------------------------------------

    def _existant_de(self, chemin: Path) -> existants.DocumentExistant | None:
        """Contenu d'un épouvantail, ou ``None`` (message dans la ligne d'état)."""
        try:
            return existants.lire_existant(chemin)
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            self.etat.setText(self.tr("Fiche illisible ({fichier}) : {detail}").format(
                                  fichier=chemin.name, detail=detail))
            return None

    def ouvrir_origine(self, chemin: Path, fichier: Path | None = None) -> bool:
        """Ouvre le fichier d'origine d'un document existant dans son application.

        Paramètres :
            chemin  : fichier épouvantail (``.mogenref``).
            fichier : fichier d'origine précis (menu du clic droit) ; ``None``
                      = le premier présent (le Word de préférence, sinon le PDF).

        Retour :
            Vrai si un fichier a été ouvert.
        """
        if fichier is None:
            existant = self._existant_de(chemin)
            if existant is None:
                return False
            presents = existants.fichiers_presents(self.bibliotheque.dossier, existant)
            if not presents:
                self.etat.setText(
                    self.tr("{reference} : {avertissement} (déplacé, supprimé, "
                            "ou serveur injoignable ?). « Importer… » met la fiche à jour.").format(
                        reference=existant.reference,
                        avertissement=traduction._(existants.AVERTISSEMENT_ORIGINE_ABSENTE)))
                return False
            fichier = presents[0]
        if not ouvrir_fichier_systeme(fichier):
            self.etat.setText(self.tr("Impossible d'ouvrir {fichier} (aucune application "
                                      "associée ?).").format(fichier=fichier))
            return False
        return True

    def _menu_contextuel(self, position) -> None:
        """Clic droit sur une ligne : actions sur un document existant (D65)."""
        element = self.tableau.itemAt(position)
        if element is None:
            return
        menu = self.menu_de_ligne(element.row())
        if menu is not None:
            menu.exec(self.tableau.viewport().mapToGlobal(position))

    def menu_de_ligne(self, ligne: int) -> QMenu | None:
        """Menu du clic droit d'une ligne, ou ``None`` si elle n'en a pas.

        Document MOGen : « Ouvrir ». Document existant : un « Ouvrir » par
        fichier d'origine présent (Word, PDF), « Ouvrir le dossier »,
        « Modifier la fiche… ». (Fonction à part pour les tests.)
        """
        chemin = self.chemin_de_ligne(ligne)
        if chemin is None or not chemin.is_file():
            return None
        menu = QMenu(self)
        if chemin.suffix.lower() != existants.EXTENSION_EXISTANT:
            menu.addAction(self.tr("Ouvrir"), lambda c=chemin: self.ouvrirDemande.emit(c))
            return menu
        existant = self._existant_de(chemin)
        presents = ([] if existant is None
                    else existants.fichiers_presents(self.bibliotheque.dossier, existant))
        for fichier in presents:
            nature = (self.tr("le Word") if fichier.suffix.lower() in existants.EXTENSIONS_WORD
                      else self.tr("le PDF") if fichier.suffix.lower() == ".pdf" else self.tr("le fichier"))
            menu.addAction(self.tr("Ouvrir {nature} « {fichier} »").format(
                               nature=nature, fichier=fichier.name),
                           lambda c=chemin, f=fichier: self.ouvrir_origine(c, f))
        if presents:
            menu.addAction(self.tr("Ouvrir le dossier du fichier d'origine"),
                           lambda f=presents[0]: ouvrir_fichier_systeme(f.parent))
        if not presents:
            action = menu.addAction(traduction._(existants.AVERTISSEMENT_ORIGINE_ABSENTE).capitalize())
            action.setEnabled(False)
        menu.addSeparator()
        action = menu.addAction(self.tr("Modifier la fiche…"), lambda c=chemin: self.modifier_fiche(c))
        action.setEnabled(existant is not None)
        return menu

    def modifier_fiche(self, chemin: Path) -> bool:
        """« Modifier la fiche… » d'un document existant : titre et indice.

        Retour :
            Vrai si la fiche a été modifiée et enregistrée.
        """
        existant = self._existant_de(chemin)
        if existant is None:
            return False
        dialogue = DialogueFicheExistant(self, existant)
        if dialogue.exec() != QDialog.DialogCode.Accepted:
            return False
        try:
            existants.modifier_existant(chemin, titre=dialogue.titre.text(),
                                        indice=dialogue.indice.text())
            self.bibliotheque.enregistrer(chemin)
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            QMessageBox.warning(self, self.tr("Modifier la fiche"), self.tr("Fiche non modifiée :\n"
                                                                   "\n{detail}").format(
                                                               detail=detail))
            return False
        self._dernier_bilan = self.tr("Fiche {reference} modifiée.").format(
                                  reference=existant.reference)
        self.afficher()
        return True

    def importer_existants(self) -> existants.RapportImport | None:
        """Bouton « Importer… » : documents existants des dossiers réglés (D65).

        Bilan : résumé dans la ligne d'état, et boîte avec le détail (dossiers
        inaccessibles, noms non reconnus…) s'il y a des points à vérifier.

        Retour :
            Le rapport, ou ``None`` si l'import n'a pas pu se faire (message).
        """
        if self.bibliotheque is None:
            return None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            rapport = existants.importer(self.bibliotheque, self.bibliotheque.dossiers_existants)
        except (ErreurMogen, OSError) as erreur:
            detail = erreur.diagnostics if isinstance(erreur, ErreurMogen) else erreur
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, self.tr("Importer les documents existants"),
                                self.tr("Import impossible :\n\n{detail}").format(detail=detail))
            self.afficher()
            return None
        QApplication.restoreOverrideCursor()
        self._dernier_bilan = self.tr("Import des documents existants : {resume}").format(
                                  resume=rapport.resume())
        details = rapport.details()
        if details:
            montrees = details[:LIGNES_BILAN_MAX]
            if len(details) > LIGNES_BILAN_MAX:
                montrees.append(self.tr("… et {nombre} autres points (liste complète : mogen.bat "
                                        "bibliotheque importer).").format(
                                    nombre=len(details) - LIGNES_BILAN_MAX))
            QMessageBox.information(self, self.tr("Importer les documents existants"),
                                    rapport.resume() + "\n\n" + "\n".join(montrees))
        self.afficher()
        return rapport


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
    # Préfixe épuisé (999 atteint, D64) : « PRO (épuisé) ».
    return ", ".join(bibliotheque.prochaine_reference(p) or QCoreApplication.translate(
                                                                "panneau_bibliotheque", "{prefixe} "
                                                                                        "(épuisé)").format(
                                                                prefixe=p) for p in prefixes)


class DialogueOptionsBibliotheque(QDialog):
    """Options de la bibliothèque (D48) : numérotation automatique des nouveaux documents."""

    def __init__(self, parent, bibliotheque: Bibliotheque) -> None:
        """Paramètres :
            bibliotheque : bibliothèque dont les options sont affichées (non
                           modifiées ici : l'appelant applique le choix).
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Options de la bibliothèque"))
        self.setMinimumWidth(480)
        disposition = QVBoxLayout(self)
        self.case_numerotation = QCheckBox(self.tr("Numérotation automatique des nouveaux "
                                                   "documents"))
        self.case_numerotation.setChecked(bibliotheque.options.numerotation_automatique)
        disposition.addWidget(self.case_numerotation)
        explication = QLabel(
            self.tr("Dans « Nouveau document », tapez seulement le préfixe (ex. PRO) : MOGen "
                    "attribue le numéro suivant de ce préfixe (ex. PRO013). Un compteur par "
                    "préfixe. À l'activation, le dossier est actualisé et chaque compteur part "
                    "du plus haut numéro enregistré pour son préfixe."))
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #6b7280;")
        disposition.addWidget(explication)
        if bibliotheque.options.numerotation_automatique:
            prochaines = texte_prochaines_references(bibliotheque)
            self.etiquette_prochaines = QLabel(
                self.tr("Prochaines références : {prochaines}").format(prochaines=prochaines) if prochaines
                else self.tr("Aucune référence au format dans la bibliothèque."))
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


class DialogueFicheExistant(QDialog):
    """« Modifier la fiche… » d'un document existant hors MOGen (D65).

    Modifiables : le **titre** (vide = titre lu dans le nom du fichier) et
    l'**indice** (facultatif). La référence et les fichiers d'origine sont
    affichés seulement : ils viennent des noms de fichiers (l'import les
    tient à jour).

    Attributs :
        titre, indice : champs ``QLineEdit`` (lus par l'appelant).
    """

    def __init__(self, parent, existant: existants.DocumentExistant) -> None:
        """Paramètres :
            existant : contenu actuel de la fiche (rien n'est écrit ici).
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Document existant {reference}").format(
                                reference=existant.reference))
        self.setMinimumWidth(520)
        disposition = QVBoxLayout(self)
        explication = QLabel(
            self.tr("Document existant hors MOGen (Word ou PDF). MOGen ne modifie jamais le "
                    "fichier d'origine ; cette fiche le représente dans la bibliothèque."))
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #6b7280;")
        disposition.addWidget(explication)
        formulaire = QFormLayout()
        formulaire.addRow(self.tr("Référence :"), QLabel(existant.reference))
        self.titre = QLineEdit(existant.titre)
        self.titre.setPlaceholderText(existant.titre_lu)
        self.titre.setToolTip(self.tr("Vide : titre lu dans le nom du fichier (« {titre_lu} »). "
                                      "Un titre corrigé est gardé aux imports suivants.").format(
                                  titre_lu=existant.titre_lu))
        formulaire.addRow(self.tr("Titre :"), self.titre)
        self.indice = QLineEdit(existant.indice)
        self.indice.setPlaceholderText(self.tr("inconnu"))
        self.indice.setToolTip(self.tr("Indice de révision du document existant (facultatif)."))
        formulaire.addRow(self.tr("Indice :"), self.indice)
        fichiers = QListWidget()
        fichiers.addItems(existant.fichiers)
        fichiers.setMaximumHeight(90)
        formulaire.addRow(self.tr("Fichiers d'origine :"), fichiers)
        disposition.addLayout(formulaire)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        disposition.addWidget(boutons)
