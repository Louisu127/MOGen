"""
dialogue_preferences.py — Boîte « Préférences » de l'éditeur (Fichier › Préférences).

Rôle du module
--------------
Modifier les réglages du poste sans ouvrir ``mogen.toml`` à la main (D55) :

    ┌ Préférences ─────────────────────────────────────────────────┐
    │ [Conversion PDF] [Documents] [Apparence]                     │
    │  Moteur : [Microsoft Word ▾]                                 │
    │  docbuilder.exe : [outils\\Doc builder\\…] [Parcourir…][Détecter]│
    │  Délai : [300 s]                                             │
    │  (explication du moteur choisi)       [Tester la conversion] │
    │                                         [OK]  [Annuler]      │
    └──────────────────────────────────────────────────────────────┘

- **Conversion PDF** : moteur (Word, LibreOffice, Document Builder, D54),
  chemins des programmes, délai ; bouton « Tester la conversion » qui
  convertit un petit Word d'essai **avec les réglages affichés** (avant de
  les enregistrer) et propose d'ouvrir le PDF : on voit tout de suite si le
  moteur marche, s'il met à jour le sommaire, et s'il ajoute un filigrane.
- **Documents** : pack par défaut, dossier de la bibliothèque, dossier de
  diffusion.
- **Apparence** (D56) : thème (système, clair, sombre) et taille du texte,
  avec **aperçu immédiat** ; Annuler rétablit l'apparence d'avant.

Place dans l'architecture
-------------------------
Partie de ``mogen.gui``. Ouverte par ``FenetrePrincipale.ouvrir_preferences``,
qui applique ensuite la nouvelle configuration. Écrit ``mogen.toml`` par
``config.modifier_configuration`` (commentaires conservés, contrôle avant
remplacement) ; teste la conversion par ``conversion_pdf``.

Conventions
-----------
- Seuls les réglages **modifiés** sont écrits (``changements``) : un réglage
  laissé à sa valeur par défaut reste en commentaire dans ``mogen.toml``.
- Champ de chemin vide = réglage retiré (ligne remise en commentaire ; pas de
  bibliothèque, pas de diffusion…).
- Chemin choisi dans le dossier de MOGen : écrit **relatif** (D16,
  ``config.chemin_pour_configuration``).
- Bibliothèque et pack par défaut : pris en compte au **prochain démarrage**
  (la bibliothèque est déjà affichée et passée aux onglets ouverts) ; la
  boîte le signale (``redemarrage_necessaire``). Le reste s'applique tout
  de suite.
"""

from __future__ import annotations

import dataclasses
import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import conversion_pdf
from ..config import (
    DOSSIER_PRINCIPAL,
    TAILLE_TEXTE_MAX,
    TAILLE_TEXTE_MIN,
    Configuration,
    chemin_pour_configuration,
    modifier_configuration,
)
from ..erreurs import ErreurMogen
from .apparence import appliquer_apparence

#: Thèmes proposés : (valeur de mogen.toml, libellé).
CHOIX_THEMES = (("systeme", "Comme le système"), ("clair", "Clair"), ("sombre", "Sombre"))

#: Explication affichée sous le choix du moteur.
EXPLICATIONS_MOTEURS = {
    "word": "Word est piloté en arrière-plan : il recalcule le sommaire, les renvois et les "
            "numéros de page avant l'export. Nécessite Word sur le poste (Windows).",
    "libreoffice": "LibreOffice portable. Limite : il ne recalcule pas le sommaire Word, le "
                   "PDF garde le sommaire provisoire du modèle ; le rendu peut différer un "
                   "peu de Word (polices).",
    "docbuilder": "À l'essai. Document Builder met à jour le sommaire avant l'export. "
                  "Attention : la version gratuite ajoute un filigrane ONLYOFFICE aux "
                  "documents produits (une licence commerciale le retire). Le premier "
                  "lancement peut être long (recensement des polices).",
}

#: Filtre de la boîte de choix d'un programme.
FILTRE_PROGRAMMES = "Programmes (*.exe);;Tous les fichiers (*)"


def _texte_chemin(chemin: Path | None, dossier_base: Path) -> str:
    """Chemin affiché dans un champ : relatif s'il est dans le dossier de MOGen."""
    return "" if chemin is None else chemin_pour_configuration(chemin, dossier_base)


def creer_word_essai(chemin: Path) -> None:
    """Écrit un petit Word d'essai : un sommaire **non calculé** et trois titres.

    Sert au bouton « Tester la conversion » : dans le PDF obtenu, le sommaire
    montre si le moteur le met à jour (titres et numéros de page) ou s'il
    garde le texte provisoire « Sommaire non mis à jour par le moteur ».

    Exceptions :
        ImportError : python-docx absent (installer_dependances.bat).
    """
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    document = Document()
    document.add_heading("Essai de conversion PDF — MOGen", level=0)
    document.add_paragraph("Sommaire :")
    # Champ TOC écrit comme dans un modèle Word (début, code, séparation,
    # texte provisoire, fin) : seul un moteur qui recalcule les champs le remplit.
    paragraphe = document.add_paragraph()

    def morceau(element) -> None:
        paragraphe.add_run()._r.append(element)

    debut = OxmlElement("w:fldChar")
    debut.set(qn("w:fldCharType"), "begin")
    morceau(debut)
    code = OxmlElement("w:instrText")
    code.set(qn("xml:space"), "preserve")
    code.text = ' TOC \\o "1-2" \\h \\z \\u '
    morceau(code)
    separation = OxmlElement("w:fldChar")
    separation.set(qn("w:fldCharType"), "separate")
    morceau(separation)
    paragraphe.add_run("Sommaire non mis à jour par le moteur.")
    fin = OxmlElement("w:fldChar")
    fin.set(qn("w:fldCharType"), "end")
    morceau(fin)

    document.add_heading("Première partie", level=1)
    document.add_paragraph("Texte de la première partie (page 1).")
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    document.add_heading("Deuxième partie", level=1)
    document.add_paragraph("Texte de la deuxième partie (page 2).")
    document.add_heading("Sous-partie", level=2)
    document.add_paragraph("Si le sommaire ci-dessus liste ces trois titres avec leurs "
                           "pages (1, 2, 2), le moteur met bien à jour le sommaire.")
    document.save(str(chemin))


class ChampChemin(QWidget):
    """Champ de chemin + bouton « Parcourir… » (fichier ou dossier).

    Attributs :
        champ : le ``QLineEdit`` (texte = chemin tel qu'il sera écrit).
    """

    def __init__(self, texte: str, dossier_base: Path, titre: str,
                 dossier: bool = False, indication: str = "") -> None:
        """Paramètres :
            texte        : valeur affichée au départ.
            dossier_base : dossier de mogen.toml (chemins relatifs).
            titre        : titre de la boîte « Parcourir ».
            dossier      : vrai = choisir un dossier ; faux = un programme.
            indication   : texte gris quand le champ est vide.
        """
        super().__init__()
        self.dossier_base, self.titre, self.est_dossier = dossier_base, titre, dossier
        disposition = QHBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        self.champ = QLineEdit(texte)
        self.champ.setPlaceholderText(indication)
        self.champ.setClearButtonEnabled(True)
        self.bouton = QPushButton("Parcourir…")
        self.bouton.clicked.connect(self._parcourir)
        disposition.addWidget(self.champ, 1)
        disposition.addWidget(self.bouton)

    def texte(self) -> str:
        """Texte saisi, sans espaces ni guillemets autour (copie depuis l'Explorateur)."""
        return self.champ.text().strip().strip('"')

    def texte_configuration(self) -> str | None:
        """Chemin tel qu'il sera écrit dans mogen.toml : relatif s'il est dans le
        dossier de MOGen (même tapé ou collé en entier), ``None`` si le champ est vide."""
        texte = self.texte()
        return chemin_pour_configuration(texte, self.dossier_base) if texte else None

    def chemin_absolu(self) -> Path | None:
        """Chemin saisi, résolu par rapport au dossier de mogen.toml ; ``None`` si vide."""
        texte = self.texte()
        if not texte:
            return None
        chemin = Path(texte)
        return chemin if chemin.is_absolute() else self.dossier_base / chemin

    def definir(self, chemin: Path) -> None:
        """Affiche un chemin (relatif s'il est dans le dossier de MOGen)."""
        self.champ.setText(chemin_pour_configuration(chemin, self.dossier_base))

    def _parcourir(self) -> None:
        depart = self.chemin_absolu()
        depart = str(depart if depart is not None and depart.exists() else self.dossier_base)
        if self.est_dossier:
            choisi = QFileDialog.getExistingDirectory(self, self.titre, depart)
        else:
            choisi, _filtre = QFileDialog.getOpenFileName(self, self.titre, depart,
                                                          FILTRE_PROGRAMMES)
        if choisi:
            self.definir(Path(choisi))


class DialoguePreferences(QDialog):
    """Préférences de MOGen, enregistrées dans ``mogen.toml`` (D55).

    Après ``exec()`` accepté :
        nouvelle_configuration : ``Configuration`` relue après écriture.
        redemarrage_necessaire : vrai si un réglage changé ne s'applique qu'au
                                 prochain démarrage (bibliothèque, pack par défaut).
    """

    def __init__(self, parent, configuration: Configuration, packs: list[str],
                 chemin_configuration: Path) -> None:
        """Paramètres :
            configuration        : réglages actuels (affichés au départ).
            packs                : packs installés (liste « Pack par défaut »).
            chemin_configuration : fichier mogen.toml à écrire.
        """
        super().__init__(parent)
        self.configuration = configuration
        self.chemin_configuration = Path(chemin_configuration)
        self.dossier_base = self.chemin_configuration.parent
        self.nouvelle_configuration: Configuration | None = None
        self.redemarrage_necessaire = False
        #: PDF produits par « Tester », supprimés à la fermeture de la boîte.
        self._dossiers_essai: list[Path] = []
        self.setWindowTitle("Préférences")
        self.setMinimumWidth(640)

        disposition = QVBoxLayout(self)
        self.onglets = QTabWidget()
        self.onglets.addTab(self._onglet_pdf(), "Conversion PDF")
        self.onglets.addTab(self._onglet_documents(packs), "Documents")
        self.onglets.addTab(self._onglet_apparence(), "Apparence")
        disposition.addWidget(self.onglets)
        indication = QLabel(f"Réglages enregistrés dans {self.chemin_configuration}")
        indication.setStyleSheet("color: #6b7280;")
        indication.setWordWrap(True)
        disposition.addWidget(indication)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        disposition.addWidget(boutons)
        #: Valeurs de départ, pour n'écrire que ce qui a changé.
        self._initial = self.valeurs()
        self._moteur_change()

    # ================================================================ onglets

    def _onglet_pdf(self) -> QWidget:
        """Onglet « Conversion PDF » : moteur, programmes, délai, test."""
        configuration, base = self.configuration, self.dossier_base
        page = QWidget()
        disposition = QVBoxLayout(page)
        self.formulaire_pdf = QFormLayout()
        self.moteur = QComboBox()
        for moteur in conversion_pdf.MOTEURS:
            self.moteur.addItem(conversion_pdf.NOMS_MOTEURS[moteur], moteur)
        self.moteur.setCurrentIndex(max(0, self.moteur.findData(configuration.moteur_pdf)))
        self.moteur.currentIndexChanged.connect(lambda _i: self._moteur_change())
        self.formulaire_pdf.addRow("Moteur :", self.moteur)

        self.powershell = QLineEdit(configuration.commande_powershell)
        self.powershell.setPlaceholderText("powershell.exe")
        self.powershell.setToolTip("Commande ou chemin de PowerShell ; « powershell.exe » "
                                   "suffit sur un Windows standard.")
        self.formulaire_pdf.addRow("PowerShell :", self.powershell)
        self.libreoffice = ChampChemin(
            _texte_chemin(configuration.chemin_libreoffice, base), base,
            "Programme soffice.exe de LibreOffice",
            indication=r"ex. D:\PortableApps\LibreOfficePortable\App\libreoffice\program"
                       r"\soffice.exe")
        self.formulaire_pdf.addRow("soffice.exe :", self.libreoffice)
        self.docbuilder = ChampChemin(
            _texte_chemin(configuration.chemin_docbuilder, base), base,
            "Programme docbuilder.exe de Document Builder",
            indication=r"ex. outils\Doc builder\docbuilder.exe")
        self.bouton_detecter = QPushButton("Détecter")
        self.bouton_detecter.setToolTip("Chercher docbuilder.exe dans le dossier outils de MOGen")
        self.bouton_detecter.clicked.connect(self.detecter_docbuilder)
        self.docbuilder.layout().addWidget(self.bouton_detecter)
        self.formulaire_pdf.addRow("docbuilder.exe :", self.docbuilder)
        self.delai = QSpinBox()
        self.delai.setRange(10, 3600)
        self.delai.setSuffix(" s")
        self.delai.setValue(configuration.delai_pdf)
        self.delai.setToolTip("Au-delà, la conversion est abandonnée (programme bloqué).")
        self.formulaire_pdf.addRow("Délai maximal :", self.delai)
        disposition.addLayout(self.formulaire_pdf)

        self.explication_moteur = QLabel()
        self.explication_moteur.setWordWrap(True)
        disposition.addWidget(self.explication_moteur)
        disposition.addStretch(1)
        ligne = QHBoxLayout()
        ligne.addStretch(1)
        self.bouton_tester = QPushButton("Tester la conversion")
        self.bouton_tester.setToolTip("Convertir un petit Word d'essai avec les réglages "
                                      "affichés (rien n'est enregistré)")
        self.bouton_tester.clicked.connect(self.tester_conversion)
        ligne.addWidget(self.bouton_tester)
        disposition.addLayout(ligne)
        return page

    def _onglet_documents(self, packs: list[str]) -> QWidget:
        """Onglet « Documents » : pack par défaut, bibliothèque, diffusion."""
        configuration, base = self.configuration, self.dossier_base
        page = QWidget()
        disposition = QVBoxLayout(page)
        formulaire = QFormLayout()
        self.pack_defaut = QComboBox()
        noms = list(packs)
        if configuration.pack_defaut not in noms:
            noms.insert(0, configuration.pack_defaut)
        self.pack_defaut.addItems(noms)
        self.pack_defaut.setCurrentText(configuration.pack_defaut)
        self.pack_defaut.setToolTip("Pack des documents qui n'en indiquent pas, et pack "
                                    "proposé pour un nouveau document.")
        formulaire.addRow("Pack par défaut :", self.pack_defaut)
        self.bibliotheque = ChampChemin(
            _texte_chemin(configuration.dossier_bibliotheque, base), base,
            "Dossier de la bibliothèque", dossier=True,
            indication="vide : pas de bibliothèque")
        formulaire.addRow("Bibliothèque :", self.bibliotheque)
        self.diffusion = ChampChemin(
            _texte_chemin(configuration.dossier_diffusion, base), base,
            "Dossier de diffusion des révisions", dossier=True,
            indication="vide : diffusion impossible")
        formulaire.addRow("Diffusion :", self.diffusion)
        disposition.addLayout(formulaire)
        note = QLabel("Le dossier de diffusion doit être en dehors de la bibliothèque. "
                      "La bibliothèque et le pack par défaut sont pris en compte au prochain "
                      "démarrage de MOGen.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #6b7280;")
        disposition.addWidget(note)
        disposition.addStretch(1)
        return page

    def _onglet_apparence(self) -> QWidget:
        """Onglet « Apparence » : thème et taille du texte, aperçu immédiat."""
        page = QWidget()
        disposition = QVBoxLayout(page)
        formulaire = QFormLayout()
        self.theme = QComboBox()
        for valeur, libelle in CHOIX_THEMES:
            self.theme.addItem(libelle, valeur)
        self.theme.setCurrentIndex(max(0, self.theme.findData(self.configuration.theme)))
        formulaire.addRow("Thème :", self.theme)
        self.taille_texte = QSpinBox()
        self.taille_texte.setRange(TAILLE_TEXTE_MIN - 1, TAILLE_TEXTE_MAX)
        self.taille_texte.setSpecialValueText("Comme le système")  # valeur minimale = 0
        self.taille_texte.setSuffix(" pt")
        self.taille_texte.setValue(self.configuration.taille_texte or TAILLE_TEXTE_MIN - 1)
        formulaire.addRow("Taille du texte :", self.taille_texte)
        disposition.addLayout(formulaire)
        note = QLabel("Aperçu immédiat ; « Annuler » rétablit l'apparence précédente. "
                      "Certains titres ne changent de taille qu'au prochain démarrage.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #6b7280;")
        disposition.addWidget(note)
        disposition.addStretch(1)
        self.theme.currentIndexChanged.connect(lambda _i: self._apercu())
        self.taille_texte.valueChanged.connect(lambda _v: self._apercu())
        return page

    # ================================================================ valeurs

    def taille_choisie(self) -> int:
        """Taille du texte choisie, 0 = taille du système."""
        valeur = self.taille_texte.value()
        return 0 if valeur < TAILLE_TEXTE_MIN else valeur

    def valeurs(self) -> dict[tuple[str, str], str | int | None]:
        """Valeur de chaque réglage affiché, sous la forme écrite dans mogen.toml.

        Chemin vide = ``None`` (réglage retiré). Commande PowerShell vide :
        celle par défaut.
        """
        return {
            ("conversion_pdf", "moteur"): self.moteur.currentData(),
            ("conversion_pdf", "powershell"): self.powershell.text().strip() or "powershell.exe",
            ("conversion_pdf", "libreoffice"): self.libreoffice.texte_configuration(),
            ("conversion_pdf", "docbuilder"): self.docbuilder.texte_configuration(),
            ("conversion_pdf", "delai"): self.delai.value(),
            ("packs", "defaut"): self.pack_defaut.currentText().strip() or "exemple",
            ("bibliotheque", "dossier"): self.bibliotheque.texte_configuration(),
            ("diffusion", "dossier"): self.diffusion.texte_configuration(),
            ("interface", "theme"): self.theme.currentData(),
            ("interface", "taille_texte"): self.taille_choisie(),
        }

    def changements(self) -> dict[tuple[str, str], str | int | None]:
        """Réglages modifiés depuis l'ouverture de la boîte (seuls écrits, voir en-tête)."""
        initial = self._initial
        return {cle: valeur for cle, valeur in self.valeurs().items()
                if valeur != initial.get(cle)}

    def configuration_affichee(self) -> Configuration:
        """Configuration correspondant aux réglages PDF affichés (non enregistrés),
        pour « Tester la conversion »."""
        return dataclasses.replace(
            self.configuration,
            moteur_pdf=self.moteur.currentData(),
            commande_powershell=self.powershell.text().strip() or "powershell.exe",
            chemin_libreoffice=self.libreoffice.chemin_absolu(),
            chemin_docbuilder=self.docbuilder.chemin_absolu(),
            delai_pdf=self.delai.value())

    # ================================================================ actions

    def _moteur_change(self) -> None:
        """Lignes du formulaire et explication selon le moteur choisi."""
        moteur = self.moteur.currentData()
        self.formulaire_pdf.setRowVisible(self.powershell, moteur == "word")
        self.formulaire_pdf.setRowVisible(self.libreoffice, moteur == "libreoffice")
        self.formulaire_pdf.setRowVisible(self.docbuilder, moteur == "docbuilder")
        self.explication_moteur.setText(EXPLICATIONS_MOTEURS.get(moteur, ""))
        if moteur == "docbuilder" and not self.docbuilder.texte():
            self.detecter_docbuilder(silencieux=True)

    def detecter_docbuilder(self, silencieux: bool = False) -> Path | None:
        """Cherche docbuilder.exe dans ``outils`` puis dans le dossier de MOGen.

        Paramètres :
            silencieux : vrai = pas de message si rien n'est trouvé (appel
                         automatique au choix du moteur).

        Retour :
            Le programme trouvé (affiché dans le champ), ou ``None``.
        """
        for dossier in (self.dossier_base / "outils", DOSSIER_PRINCIPAL / "outils"):
            trouve = conversion_pdf.trouver_docbuilder(dossier)
            if trouve is not None:
                self.docbuilder.definir(trouve)
                return trouve
        if not silencieux:
            QMessageBox.information(
                self, "Préférences",
                "docbuilder.exe n'a pas été trouvé dans le dossier outils de MOGen.\n\n"
                "Extrayez l'archive de Document Builder dans ce dossier (par exemple "
                r"outils\Doc builder), ou indiquez le programme avec « Parcourir… ».")
        return None

    def tester_conversion(self) -> Path | None:
        """Convertit un Word d'essai avec les réglages affichés et montre le résultat.

        Rien n'est enregistré. Le PDF est gardé jusqu'à la fermeture de la
        boîte (pour pouvoir l'ouvrir).

        Retour :
            Le PDF produit, ou ``None`` (message affiché).
        """
        titre = "Tester la conversion"
        try:
            convertisseur = conversion_pdf.convertisseur_depuis_configuration(
                self.configuration_affichee())
        except ErreurMogen as erreur:
            QMessageBox.warning(self, titre, str(erreur.diagnostics))
            return None
        dossier = Path(tempfile.mkdtemp(prefix="mogen-essai-pdf-"))
        self._dossiers_essai.append(dossier)
        docx = dossier / "essai_conversion.docx"
        try:
            creer_word_essai(docx)
        except ImportError as erreur:
            QMessageBox.critical(self, titre, f"Bibliothèque manquante ({erreur.name}) : "
                                              "lancez installer_dependances.bat.")
            return None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        debut = time.monotonic()
        try:
            pdf = conversion_pdf.convertir_en_pdf(docx, None, convertisseur)
        except ErreurMogen as erreur:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, titre, f"La conversion a échoué :\n\n{erreur.diagnostics}")
            return None
        QApplication.restoreOverrideCursor()
        duree = time.monotonic() - debut
        boite = QMessageBox(
            QMessageBox.Icon.Information, titre,
            f"Conversion réussie avec {convertisseur.nom} en {duree:.1f} s.\n\n"
            "Ouvrez le PDF pour vérifier le sommaire (trois titres et leurs pages) et "
            "l'absence de filigrane.", parent=self)
        ouvrir = boite.addButton("Ouvrir le PDF", QMessageBox.ButtonRole.AcceptRole)
        boite.addButton("Fermer", QMessageBox.ButtonRole.RejectRole)
        boite.exec()
        if boite.clickedButton() is ouvrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdf)))
        return pdf

    def _apercu(self) -> None:
        """Aperçu immédiat du thème et de la taille du texte."""
        application = QApplication.instance()
        if application is not None:
            appliquer_apparence(application, self.theme.currentData(), self.taille_choisie())

    # ================================================================ fermeture

    def accept(self) -> None:
        """OK : écrit les réglages modifiés ; reste ouverte si un réglage est refusé."""
        changements = self.changements()
        try:
            if changements:
                self.nouvelle_configuration = modifier_configuration(
                    changements, self.chemin_configuration)
            else:
                self.nouvelle_configuration = self.configuration
        except ErreurMogen as erreur:
            QMessageBox.warning(self, "Préférences",
                                f"Réglages non enregistrés :\n\n{erreur.diagnostics}")
            return
        self.redemarrage_necessaire = any(
            cle in changements for cle in (("bibliotheque", "dossier"), ("packs", "defaut")))
        self._nettoyer()
        super().accept()

    def reject(self) -> None:
        """Annuler : rien n'est écrit ; l'apparence d'avant est rétablie."""
        application = QApplication.instance()
        if application is not None:
            appliquer_apparence(application, self.configuration.theme,
                                self.configuration.taille_texte)
        self._nettoyer()
        super().reject()

    def _nettoyer(self) -> None:
        """Supprime les fichiers d'essai (un PDF encore ouvert dans un lecteur
        peut résister : il reste alors dans le dossier temporaire du système)."""
        for dossier in self._dossiers_essai:
            shutil.rmtree(dossier, ignore_errors=True)
        self._dossiers_essai = []
