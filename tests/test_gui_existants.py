"""
test_gui_existants.py — Documents existants hors MOGen dans l'éditeur (D65), Qt sans affichage.

Vérifie :
- le bouton « Importer… » du panneau Bibliothèque : fiches créées et
  affichées (italique, indice dans « Rév. »), bilan dans la ligne d'état,
  boîte de détail seulement s'il y a des points à vérifier, message clair
  sans dossier réglé ;
- l'ouverture du fichier d'origine (double-clic : le Word d'abord ; menu du
  clic droit : un « Ouvrir » par fichier, « Modifier la fiche… ») ; fichier
  disparu : message, rien d'ouvert ;
- « Modifier la fiche… » (titre, indice) ;
- les préférences : liste « Documents existants » écrite dans mogen.toml,
  appliquée tout de suite à la bibliothèque de la fenêtre ;
- le refus d'enregistrer / de créer un document MOGen dont la référence est
  celle d'un document existant, avec un message qui le dit.

Le système n'ouvre jamais rien : ``panneau_bibliotheque.ouvrir_fichier_systeme``
est remplacé par une fonction qui note le fichier demandé.
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from mogen.bibliotheque import Bibliotheque  # noqa: E402
from mogen.config import charger_configuration  # noqa: E402
from mogen.existants import SOUS_DOSSIER_EXISTANTS, lire_existant  # noqa: E402
from mogen.gui import panneau_bibliotheque  # noqa: E402
from mogen.gui.panneau_bibliotheque import PanneauBibliotheque  # noqa: E402

from .exemples_mogen import ContexteFenetre  # noqa: E402
from .test_existants import creer_origine  # noqa: E402
from .test_references import creer_document  # noqa: E402

APPLICATION = QApplication.instance() or QApplication([])


class BaseGuiExistants(unittest.TestCase):
    """Bibliothèque avec PRO012 (MOGen) et un « serveur » de documents existants."""

    def setUp(self) -> None:
        self.contexte = ContexteFenetre(self)
        self.dossier = self.contexte.dossier / "bibliotheque"
        self.carter = creer_document(self.dossier / "Presses" / "PRO012_carter.mogen", "PRO012")
        self.serveur = self.contexte.dossier / "serveur"
        self.word = creer_origine(self.serveur / "Réglage de la broche - PRO20.docx")
        self.pdf = creer_origine(self.serveur / "Réglage de la broche - PRO20.pdf")
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.dossiers_existants = [self.serveur]
        self.bibliotheque.actualiser()
        self.ouverts: list[Path] = []
        correctif = mock.patch.object(panneau_bibliotheque, "ouvrir_fichier_systeme",
                                      side_effect=lambda c: self.ouverts.append(Path(c)) or True)
        correctif.start()
        self.addCleanup(correctif.stop)

    def panneau(self) -> PanneauBibliotheque:
        panneau = PanneauBibliotheque(self.bibliotheque)
        self.addCleanup(panneau.deleteLater)
        return panneau

    def ligne_de(self, panneau: PanneauBibliotheque, reference: str) -> int:
        for ligne in range(panneau.tableau.rowCount()):
            if panneau.tableau.item(ligne, 0).text() == reference:
                return ligne
        self.fail(f"{reference} absent du tableau")

    @property
    def epouvantail(self) -> Path:
        return self.dossier / SOUS_DOSSIER_EXISTANTS / "PRO020.mogenref"


class TestPanneau(BaseGuiExistants):

    def test_importer_et_afficher(self) -> None:
        panneau = self.panneau()
        rapport = panneau.importer_existants()
        self.assertEqual(rapport.crees, ["PRO20"])
        self.assertEqual(self.contexte.messages, [])  # rien à vérifier : pas de boîte
        self.assertIn("1 fiche créée", panneau.etat.text())
        ligne = self.ligne_de(panneau, "PRO20")
        element = panneau.tableau.item(ligne, 1)
        self.assertEqual(element.text(), "Réglage de la broche")
        self.assertTrue(element.font().italic())
        self.assertIn("hors MOGen", element.toolTip())
        self.assertFalse(panneau.tableau.item(self.ligne_de(panneau, "PRO012"), 1).font().italic())

    def test_bilan_avec_points_a_verifier(self) -> None:
        creer_origine(self.serveur / "Sans référence.pdf")
        self.panneau().importer_existants()
        self.assertEqual(len(self.contexte.messages), 1)
        self.assertIn("Nom non reconnu", self.contexte.messages[0])

    def test_sans_dossier_regle(self) -> None:
        self.bibliotheque.dossiers_existants = []
        self.assertIsNone(self.panneau().importer_existants())
        self.assertIn("Préférences", self.contexte.messages[0])

    def test_ouvrir_le_word_d_abord(self) -> None:
        panneau = self.panneau()
        panneau.importer_existants()
        demandes = []
        panneau.ouvrirDemande.connect(demandes.append)
        ligne = self.ligne_de(panneau, "PRO20")
        panneau.tableau.itemActivated.emit(panneau.tableau.item(ligne, 0))
        self.assertEqual(self.ouverts, [self.word])
        self.assertEqual(demandes, [])  # pas ouvert dans l'éditeur

    def test_menu_du_clic_droit(self) -> None:
        panneau = self.panneau()
        panneau.importer_existants()
        menu = panneau.menu_de_ligne(self.ligne_de(panneau, "PRO20"))
        textes = [a.text() for a in menu.actions() if a.text()]
        self.assertEqual(textes, [
            f"Ouvrir le Word « {self.word.name} »", f"Ouvrir le PDF « {self.pdf.name} »",
            "Ouvrir le dossier du fichier d'origine", "Modifier la fiche…"])
        menu.actions()[1].trigger()
        self.assertEqual(self.ouverts, [self.pdf])
        # Document MOGen : « Ouvrir » seulement.
        menu = panneau.menu_de_ligne(self.ligne_de(panneau, "PRO012"))
        self.assertEqual([a.text() for a in menu.actions()], ["Ouvrir"])

    def test_origine_disparue(self) -> None:
        panneau = self.panneau()
        panneau.importer_existants()
        self.word.unlink()
        self.pdf.unlink()
        panneau.importer_existants()
        ligne = self.ligne_de(panneau, "PRO20")
        self.assertIn("fichier d'origine introuvable", panneau.tableau.item(ligne, 1).text())
        panneau.tableau.itemActivated.emit(panneau.tableau.item(ligne, 0))
        self.assertEqual(self.ouverts, [])
        self.assertIn("introuvable", panneau.etat.text())
        menu = panneau.menu_de_ligne(ligne)
        self.assertFalse(menu.actions()[0].isEnabled())

    def test_modifier_la_fiche(self) -> None:
        panneau = self.panneau()
        panneau.importer_existants()

        def executer(dialogue) -> int:
            self.assertEqual(dialogue.titre.text(), "Réglage de la broche")
            dialogue.titre.setText("Réglage de la broche du tour")
            dialogue.indice.setText("C")
            return QDialog.DialogCode.Accepted

        with mock.patch.object(panneau_bibliotheque.DialogueFicheExistant, "exec", executer):
            self.assertTrue(panneau.modifier_fiche(self.epouvantail))
        existant = lire_existant(self.epouvantail)
        self.assertEqual((existant.titre, existant.indice), ("Réglage de la broche du tour", "C"))
        ligne = self.ligne_de(panneau, "PRO20")
        self.assertEqual(panneau.tableau.item(ligne, 2).text(), "C")  # colonne « Rév. »


class TestFenetre(BaseGuiExistants):

    def setUp(self) -> None:
        super().setUp()
        self.panneau().importer_existants()

    def test_creation_refusee_avec_explication(self) -> None:
        from mogen.gui import fenetre_principale
        fenetre = self.contexte.fenetre(bibliotheque=self.bibliotheque)
        appels = []

        def executer(dialogue) -> int:
            appels.append(dialogue)
            if len(appels) > 1:
                return QDialog.DialogCode.Rejected
            dialogue.dossier.setText(str(self.dossier))
            dialogue.reference.setText("PRO020")  # = PRO20 (D64)
            dialogue.titre.setText("Broche")
            return QDialog.DialogCode.Accepted

        with mock.patch.object(fenetre_principale.DialogueNouveauDocument, "exec", executer):
            fenetre.nouveau_document(dans_bibliotheque=True)
        self.assertTrue(any("document existant hors MOGen" in m for m in self.contexte.messages),
                        self.contexte.messages)

    def test_enregistrement_refuse_avec_explication(self) -> None:
        fenetre = self.contexte.fenetre(bibliotheque=self.bibliotheque)
        document = creer_document(self.dossier / "PRO20_broche.mogen", "PRO20")
        onglet = fenetre.ouvrir(document)
        self.assertIsNotNone(onglet, self.contexte.messages)
        self.assertFalse(onglet.enregistrer())
        self.assertTrue(any("document existant hors MOGen" in m for m in self.contexte.messages),
                        self.contexte.messages)

    def test_preferences_appliquees_tout_de_suite(self) -> None:
        from mogen.gui import dialogue_preferences
        toml = self.contexte.dossier / "mogen.toml"
        toml.write_text(f"[bibliotheque]\ndossier = '{self.dossier}'\n", encoding="utf-8")
        fenetre = self.contexte.fenetre(bibliotheque=self.bibliotheque,
                                        configuration=charger_configuration(toml))
        autre = self.contexte.dossier / "anciens"

        def executer(boite) -> int:
            self.assertEqual(boite.dossiers_existants.textes(), [])
            boite.dossiers_existants.ajouter(autre)
            boite.accept()
            return boite.result()

        with mock.patch.object(dialogue_preferences.DialoguePreferences, "exec", executer):
            self.assertIsNotNone(fenetre.ouvrir_preferences(), self.contexte.messages)
        self.assertEqual(self.bibliotheque.dossiers_existants, [autre])
        self.assertIn("dossiers_existants = [", toml.read_text(encoding="utf-8"))
        self.assertEqual(charger_configuration(toml).dossiers_existants, (autre,))


if __name__ == "__main__":
    unittest.main()
