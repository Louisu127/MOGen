"""
test_gui_bibliotheque.py — Bibliothèque dans l'éditeur (D47), Qt sans affichage.

Vérifie :
- le panneau seul : sans bibliothèque (explication, commandes grisées),
  liste, recherche, ligne « introuvable », ouverture par double-clic,
  « Actualiser », tri chronologique des dates ;
- la fenêtre : volet masqué au départ, Fichier › Bibliothèque (la page
  d'accueil a son propre panneau : test_pdf_diffusion) ; index mis à jour à
  l'ouverture et à l'enregistrement d'un document de la bibliothèque,
  jamais pour un document rangé ailleurs ; dossier proposé pour un nouveau
  document ; échec d'écriture de l'index sans conséquence sur
  l'enregistrement ;
- ``application.charger_bibliotheque``.

Aucune boîte modale (``ContexteFenetre``), aucune écriture dans les exemples.
"""

from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from mogen import edition  # noqa: E402
from mogen.bibliotheque import NOM_INDEX, Bibliotheque  # noqa: E402
from mogen.config import Configuration  # noqa: E402
from mogen.gui import application  # noqa: E402
from mogen.gui.panneau_bibliotheque import PanneauBibliotheque  # noqa: E402

from .exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE,
    ARCHIVE_FAUTIVE,
    ContexteFenetre,
    creer_archive_depuis_texte,
    texte_archive,
)

APPLICATION = QApplication.instance() or QApplication([])


class BaseGuiBibliotheque(unittest.TestCase):
    """Fenêtre de test et bibliothèque temporaire avec deux documents."""

    def setUp(self) -> None:
        self.contexte = ContexteFenetre(self)
        self.dossier = self.contexte.dossier / "bibliotheque"
        (self.dossier / "Presses").mkdir(parents=True)
        self.carter = Path(shutil.copy2(ARCHIVE_CORRECTE,
                                        self.dossier / "Presses" / "PRO-012_carter.mogen"))
        self.fautif = Path(shutil.copy2(ARCHIVE_FAUTIVE, self.dossier / "PRO-099_erreurs.mogen"))
        self.bibliotheque = Bibliotheque(self.dossier)

    def lignes(self, panneau: PanneauBibliotheque) -> list[str]:
        """Références des lignes visibles, dans l'ordre affiché."""
        return [panneau.tableau.item(i, 0).text() for i in range(panneau.tableau.rowCount())
                if not panneau.tableau.isRowHidden(i)]


class TestPanneau(BaseGuiBibliotheque):

    def test_sans_bibliotheque(self) -> None:
        panneau = PanneauBibliotheque(None)
        self.assertIn("mogen.toml", panneau.etat.text())
        self.assertFalse(panneau.bouton_actualiser.isEnabled())
        self.assertFalse(panneau.recherche.isEnabled())
        panneau.actualiser()  # sans effet, sans erreur

    def test_liste_et_recherche(self) -> None:
        self.bibliotheque.actualiser()
        panneau = PanneauBibliotheque(self.bibliotheque)
        self.assertEqual(self.lignes(panneau), ["PRO-012", "PRO-099"])
        self.assertIn("2 documents", panneau.etat.text())
        panneau.recherche.setText("démontage")
        self.assertEqual(self.lignes(panneau), ["PRO-012"])
        self.assertIn("1 sur 2", panneau.etat.text())
        panneau.recherche.setText("presses")  # dossier
        self.assertEqual(self.lignes(panneau), ["PRO-012"])
        panneau.recherche.clear()
        self.assertEqual(len(self.lignes(panneau)), 2)

    def test_index_seulement_et_actualiser(self) -> None:
        # Sans « Actualiser », un document copié dans l'Explorateur n'est pas vu.
        panneau = PanneauBibliotheque(self.bibliotheque)
        self.assertEqual(self.lignes(panneau), [])
        panneau.actualiser()
        self.assertEqual(self.lignes(panneau), ["PRO-012", "PRO-099"])
        self.assertIn("Actualisé : 2 documents (2 ajoutés)", panneau.etat.text())

    def test_fichier_introuvable(self) -> None:
        self.bibliotheque.actualiser()
        self.fautif.unlink()
        panneau = PanneauBibliotheque(self.bibliotheque)
        ligne = self.lignes(panneau).index("PRO-099")
        self.assertIn("introuvable", panneau.tableau.item(ligne, 1).text())
        demandes = []
        panneau.ouvrirDemande.connect(demandes.append)
        panneau._ligne_activee(panneau.tableau.item(ligne, 0))
        self.assertEqual(demandes, [])
        self.assertIn("introuvable", panneau.etat.text())

    def test_double_clic_ouvre(self) -> None:
        self.bibliotheque.actualiser()
        panneau = PanneauBibliotheque(self.bibliotheque)
        demandes = []
        panneau.ouvrirDemande.connect(demandes.append)
        panneau.tableau.itemActivated.emit(panneau.tableau.item(0, 1))
        self.assertEqual(demandes, [self.carter])

    def test_tri_des_dates(self) -> None:
        # Dates 2026-10-27 (PRO-012) et 2026-03-02 : triées dans le temps, pas
        # sur le texte affiché JJ/MM/AAAA.
        texte = texte_archive(ARCHIVE_CORRECTE).replace("PRO-012", "PRO-013").replace(
            "date: 2026-10-27\n\nhistorique", "date: 2026-03-02\n\nhistorique")
        creer_archive_depuis_texte(self.dossier / "PRO-013.mogen", texte)
        self.fautif.unlink()
        self.bibliotheque.actualiser()
        panneau = PanneauBibliotheque(self.bibliotheque)
        panneau.tableau.sortItems(3)
        self.assertEqual(self.lignes(panneau), ["PRO-013", "PRO-012"])
        self.assertEqual(panneau.tableau.item(0, 3).text(), "02/03/2026")


class TestFenetre(BaseGuiBibliotheque):

    def fenetre(self, **options):
        options.setdefault("bibliotheque", self.bibliotheque)
        return self.contexte.fenetre(**options)

    def test_volet_masque_puis_affiche(self) -> None:
        fenetre = self.fenetre()
        fenetre.show()  # l'action « Bibliothèque » suit l'état affiché du volet
        self.assertFalse(fenetre.volet_bibliotheque.isVisibleTo(fenetre))
        fenetre.action_bibliotheque.trigger()  # page d'accueil : bibliothèque intégrée (D53)
        self.assertTrue(fenetre.volet_bibliotheque.isVisibleTo(fenetre))
        fenetre.action_bibliotheque.trigger()
        self.assertFalse(fenetre.volet_bibliotheque.isVisibleTo(fenetre))
        self.assertEqual(fenetre.action_bibliotheque.shortcut().toString(), "Ctrl+Shift+B")

    def test_ouverture_depuis_le_volet(self) -> None:
        self.bibliotheque.actualiser()
        fenetre = self.fenetre()
        fenetre.afficher_bibliotheque()
        fenetre.panneau_bibliotheque.tableau.itemActivated.emit(
            fenetre.panneau_bibliotheque.tableau.item(0, 0))
        self.assertIsNotNone(fenetre.onglet_courant)
        self.assertEqual(fenetre.onglet_courant.chemin, self.carter.absolute())

    def test_ouvrir_et_enregistrer_mettent_l_index_a_jour(self) -> None:
        fenetre = self.fenetre()
        self.assertIsNone(self.bibliotheque.fiche_de(self.carter))
        onglet = fenetre.ouvrir(self.carter)
        self.assertEqual(Bibliotheque(self.dossier).fiche_de(self.carter).reference, "PRO-012")
        # Modification non enregistrée : l'index décrit le fichier, pas l'écran.
        onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", "Nouveau"))
        onglet.copier_travail()
        fenetre._indexer(onglet)
        self.assertEqual(Bibliotheque(self.dossier).fiche_de(self.carter).titre,
                         "Démontage du carter de transmission")
        self.assertTrue(onglet.enregistrer())
        self.assertEqual(Bibliotheque(self.dossier).fiche_de(self.carter).titre, "Nouveau")

    def test_volet_rafraichi_apres_enregistrement(self) -> None:
        fenetre = self.fenetre()
        fenetre.show()
        fenetre.afficher_bibliotheque()
        onglet = fenetre.ouvrir(self.carter)
        self.assertEqual(self.lignes(fenetre.panneau_bibliotheque), ["PRO-012"])
        onglet.modifier("Référence",
                        lambda d: edition.definir_metadonnee(d, "reference", "PRO-112"))
        onglet.enregistrer()
        self.assertEqual(self.lignes(fenetre.panneau_bibliotheque), ["PRO-112"])

    def test_document_hors_bibliotheque_non_indexe(self) -> None:
        ailleurs = self.contexte.copie(ARCHIVE_CORRECTE)
        fenetre = self.fenetre()
        onglet = fenetre.ouvrir(ailleurs)
        onglet.enregistrer()
        self.assertFalse((self.dossier / NOM_INDEX).exists())

    def test_sans_bibliotheque(self) -> None:
        fenetre = self.fenetre(bibliotheque=None)
        onglet = fenetre.ouvrir(self.carter)
        self.assertTrue(onglet.enregistrer())
        self.assertFalse((self.dossier / NOM_INDEX).exists())
        self.assertIn("mogen.toml", fenetre.panneau_bibliotheque.etat.text())

    def test_index_impossible_a_ecrire(self) -> None:
        fenetre = self.fenetre()
        onglet = fenetre.ouvrir(self.carter)
        with mock.patch.object(Bibliotheque, "_ecrire", side_effect=OSError("disque plein")):
            onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", "X"))
            self.assertTrue(onglet.enregistrer())  # le document, lui, est enregistré
        self.assertIn("disque plein", fenetre.statusBar().currentMessage())
        self.assertEqual(self.contexte.messages, [])  # aucune boîte

    def test_dossier_propose(self) -> None:
        fenetre = self.fenetre()
        self.assertEqual(fenetre._dossier_de_travail(), self.dossier)
        fenetre.ouvrir(self.carter)
        self.assertEqual(fenetre._dossier_de_travail(), self.carter.absolute().parent)

    def test_nouveau_document_range_dans_la_bibliotheque(self) -> None:
        fenetre = self.fenetre()

        def remplir(dialogue) -> int:
            self.assertEqual(Path(dialogue.dossier.text()), self.dossier)
            dialogue.reference.setText("PRO-200")
            dialogue.titre.setText("Graissage")
            return 1  # QDialog.DialogCode.Accepted

        from mogen.gui import fenetre_principale
        with mock.patch.object(fenetre_principale.DialogueNouveauDocument, "exec",
                               remplir):  # fonction simple (pas autospec, PySide6 6.12)
            fenetre.nouveau_document()
        fiche = Bibliotheque(self.dossier).fiches()
        self.assertEqual([f.reference for f in fiche], ["PRO-200"])
        self.assertEqual(fiche[0].chemin, "PRO-200_graissage.mogen")


class TestApplication(unittest.TestCase):

    def test_charger_bibliotheque(self) -> None:
        sans = Configuration(dossier_packs=Path("packs"), pack_defaut="exemple")
        with mock.patch.object(application, "charger_configuration", return_value=sans):
            self.assertIsNone(application.charger_bibliotheque())
        avec = Configuration(dossier_packs=Path("packs"), pack_defaut="exemple",
                             dossier_bibliotheque=Path("absent-pour-le-test"))
        with mock.patch.object(application, "charger_configuration", return_value=avec):
            bibliotheque = application.charger_bibliotheque()
        self.assertEqual(bibliotheque.dossier, Path("absent-pour-le-test"))
        self.assertIn("introuvable", bibliotheque.probleme)  # signalé dans le volet


if __name__ == "__main__":
    unittest.main()
