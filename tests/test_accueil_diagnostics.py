"""
test_accueil_diagnostics.py — Identité visuelle, partie 2 (D71) : page
d'accueil, état « Diffusée / Brouillon », diagnostics repliables, repères
dans l'arbre, pastilles de la barre d'état.

Vérifie :
- ``diffusion.etat_revision`` : sans dossier de diffusion, référence ou
  indice vide = « brouillon » ; copie figée présente = « diffusee » ;
- ``icones`` : pastille de diagnostic sur une icône (coin bas-droit de la
  couleur d'erreur), pastille d'état (disque de la couleur « succes ») ;
- bibliothèque : colonne « État » (Diffusée / Brouillon, pastille), colonnes
  Date et Dossier masquées en présentation compacte seulement ;
- page d'accueil : bibliothèque compacte, cartes des récents (nom du
  fichier, référence, titre, état, dossier), deux cartes par rangée, carte
  grisée « introuvable », clic et touche Entrée qui rouvrent le document,
  message sans fichier récent ;
- diagnostics : liste repliée sans problème, dépliée avec des problèmes,
  dépliée d'office quand le premier problème apparaît, titre cliquable,
  ``montrer_diagnostics`` ;
- arbre : repère sur les lignes qui ont un problème, rien sur les autres ;
- barre d'état : compteurs d'erreurs et d'avertissements (grisés à zéro,
  clic = liste dépliée), état de la révision.

Lancement : tests.bat test_accueil_diagnostics
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QEvent, QSize, Qt
    from PySide6.QtGui import QColor, QKeyEvent
    from PySide6.QtWidgets import QApplication
    import ruamel.yaml  # noqa: F401
    DISPONIBLE = True
except ImportError:
    DISPONIBLE = False

RAISON = "PySide6 ou ruamel.yaml absent : lancez installer_dependances.bat"


def setUpModule():  # noqa: N802 (nom imposé par unittest)
    """Une seule application Qt pour tout le module (Qt l'exige)."""
    if DISPONIBLE:
        global APPLICATION
        APPLICATION = QApplication.instance() or QApplication([])


def ecart(couleur: "QColor", code: str) -> int:
    """Écart maximal entre deux couleurs, composante par composante."""
    autre = QColor(code)
    return max(abs(couleur.red() - autre.red()), abs(couleur.green() - autre.green()),
               abs(couleur.blue() - autre.blue()))


def simuler_diffusion(dossier_diffusion: Path, reference: str, revision: str) -> None:
    """Crée la copie figée d'une révision : c'est elle qui fait foi (D49)."""
    from mogen import diffusion
    copie = diffusion.fichiers_revision(dossier_diffusion, reference, revision).mogen
    copie.parent.mkdir(parents=True, exist_ok=True)
    copie.write_bytes(b"copie figee de test")


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestEtatRevision(unittest.TestCase):
    """``diffusion.etat_revision`` (sans Qt)."""

    def test_regles(self) -> None:
        from mogen import diffusion
        with tempfile.TemporaryDirectory() as dossier:
            dossier = Path(dossier)
            self.assertEqual(diffusion.etat_revision(None, "PRO012", "B"), "brouillon")
            self.assertEqual(diffusion.etat_revision(dossier, "", "B"), "brouillon")
            self.assertEqual(diffusion.etat_revision(dossier, "PRO012", " "), "brouillon")
            self.assertEqual(diffusion.etat_revision(dossier, "PRO012", "B"), "brouillon")
            simuler_diffusion(dossier, "PRO012", "B")
            self.assertEqual(diffusion.etat_revision(dossier, "PRO012", "B"), "diffusee")
            self.assertEqual(diffusion.etat_revision(dossier, "PRO012", "C"), "brouillon")


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestIconesD71(unittest.TestCase):
    """Pastille de diagnostic et pastille d'état."""

    def setUp(self) -> None:
        from mogen.gui import apparence
        self.apparence = apparence
        self.addCleanup(APPLICATION.setStyleSheet, "")
        self.addCleanup(apparence.appliquer_apparence, APPLICATION, "clair", 0)
        apparence.appliquer_apparence(APPLICATION, "clair")

    def test_icone_marquee(self) -> None:
        from mogen.gui import icones
        image = icones.icone("etape", marque="erreur").pixmap(QSize(32, 32)).toImage()
        self.assertLess(ecart(image.pixelColor(28, 28), self.apparence.TEINTES_CLAIR.erreur), 30)
        # Sans marque : rien de rouge dans le coin.
        image = icones.icone("etape").pixmap(QSize(32, 32)).toImage()
        self.assertGreater(ecart(image.pixelColor(28, 28), self.apparence.TEINTES_CLAIR.erreur), 60)
        # Marque inconnue : ignorée, sans exception.
        self.assertFalse(icones.icone("etape", marque="fuchsia").isNull())

    def test_pastille(self) -> None:
        from mogen.gui import icones
        image = icones.pastille("succes").pixmap(QSize(32, 32)).toImage()
        self.assertLess(ecart(image.pixelColor(16, 16), self.apparence.TEINTES_CLAIR.succes), 10)


class _AvecFenetre(unittest.TestCase):
    """Fenêtre de test avec bibliothèque et dossier de diffusion temporaires."""

    def setUp(self) -> None:
        from mogen.bibliotheque import Bibliotheque
        from mogen.config import DOSSIER_PRINCIPAL, Configuration
        from mogen.gui.recents import FichiersRecents
        from tests.exemples_mogen import ARCHIVE_CORRECTE, ARCHIVE_FAUTIVE, ContexteFenetre

        self.contexte = ContexteFenetre(self)
        dossier = self.contexte.dossier
        self.dossier_bibliotheque = dossier / "bibliotheque"
        self.correct = self.contexte.copie(ARCHIVE_CORRECTE)
        self.fautif = self.contexte.copie(ARCHIVE_FAUTIVE)
        self.dossier_bibliotheque.mkdir()
        self.dans_bibliotheque = Path(shutil.copy2(ARCHIVE_CORRECTE, self.dossier_bibliotheque))
        self.dossier_diffusion = dossier / "diffusion"
        self.bibliotheque = Bibliotheque(self.dossier_bibliotheque)
        self.bibliotheque.actualiser()
        self.recents = FichiersRecents(dossier / "recents.json")
        self.configuration = Configuration(
            dossier_packs=DOSSIER_PRINCIPAL / "packs", pack_defaut="exemple",
            dossier_bibliotheque=self.dossier_bibliotheque,
            dossier_diffusion=self.dossier_diffusion)

    def fenetre(self):
        return self.contexte.fenetre(recents=self.recents, bibliotheque=self.bibliotheque,
                                     configuration=self.configuration)

    def fiche(self):
        return self.bibliotheque.fiches()[0]


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestBibliothequeEtat(_AvecFenetre):
    """Colonne « État » et présentation compacte."""

    def test_colonne_etat(self) -> None:
        from mogen.gui.panneau_bibliotheque import COLONNE_ETAT
        fenetre = self.fenetre()
        panneau = fenetre.accueil.panneau_bibliotheque
        panneau.afficher()
        self.assertEqual(panneau.tableau.item(0, COLONNE_ETAT).text(), "Brouillon")
        fiche = self.fiche()
        simuler_diffusion(self.dossier_diffusion, fiche.reference, fiche.revision)
        panneau.afficher()
        element = panneau.tableau.item(0, COLONNE_ETAT)
        self.assertEqual(element.text(), "Diffusée")
        self.assertFalse(element.icon().isNull())

    def test_presentation_compacte(self) -> None:
        from mogen.gui.panneau_bibliotheque import COLONNES_MASQUEES_COMPACT
        fenetre = self.fenetre()
        for colonne in COLONNES_MASQUEES_COMPACT:
            self.assertTrue(fenetre.accueil.panneau_bibliotheque.tableau.isColumnHidden(colonne))
            self.assertFalse(fenetre.panneau_bibliotheque.tableau.isColumnHidden(colonne))
        # Date et dossier repris dans l'infobulle à l'accueil.
        fenetre.accueil.panneau_bibliotheque.afficher()
        self.assertIn("dossier", fenetre.accueil.panneau_bibliotheque.tableau.item(0, 0).toolTip())


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestAccueil(_AvecFenetre):
    """Cartes des fichiers récents."""

    def test_sans_recent(self) -> None:
        accueil = self.fenetre().accueil
        self.assertEqual(accueil.boutons_recents, [])
        self.assertTrue(accueil.aucun_recent.isVisibleTo(accueil))

    def test_cartes(self) -> None:
        fenetre = self.fenetre()
        fiche = self.fiche()
        simuler_diffusion(self.dossier_diffusion, fiche.reference, fiche.revision)
        for chemin in (self.correct, self.fautif, self.dans_bibliotheque):
            self.recents.ajouter(chemin)
        fenetre._actualiser_accueil()
        accueil = fenetre.accueil
        self.assertFalse(accueil.aucun_recent.isVisibleTo(accueil))
        cartes = accueil.boutons_recents
        self.assertEqual([c.text() for c in cartes],
                         [self.dans_bibliotheque.name, self.fautif.name, self.correct.name])
        premiere = cartes[0]
        self.assertEqual(premiere.etat, "diffusee")
        self.assertEqual(premiere.etiquette_etat.text(), "Diffusée")
        self.assertEqual(premiere.titre.text(), fiche.titre)
        self.assertEqual(premiere.description(), str(self.dans_bibliotheque.parent))
        self.assertEqual(cartes[1].etat, "brouillon")
        # Deux cartes par rangée.
        grille = accueil._grille_recents
        positions = [grille.getItemPosition(grille.indexOf(c))[:2] for c in cartes]
        self.assertEqual(positions, [(0, 0), (0, 1), (1, 0)])

    def test_carte_introuvable(self) -> None:
        fenetre = self.fenetre()
        self.recents.ajouter(self.correct)
        self.correct.unlink()
        fenetre._actualiser_accueil()
        carte = fenetre.accueil.boutons_recents[0]
        self.assertFalse(carte.isEnabled())
        self.assertIn("introuvable", carte.description())
        self.assertEqual(carte.etat, "")

    def test_clic_et_entree(self) -> None:
        fenetre = self.fenetre()
        self.recents.ajouter(self.correct)
        fenetre._actualiser_accueil()
        demandes = []
        fenetre.accueil.fichierDemande.disconnect()
        fenetre.accueil.fichierDemande.connect(demandes.append)
        carte = fenetre.accueil.boutons_recents[0]
        carte.click()
        QApplication.sendEvent(carte, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                                Qt.KeyboardModifier.NoModifier))
        self.assertEqual(demandes, [self.correct, self.correct])


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestDiagnostics(_AvecFenetre):
    """Liste repliable, repères de l'arbre, barre d'état."""

    def test_replie_sans_probleme(self) -> None:
        onglet = self.fenetre().ouvrir(self.correct)
        self.assertEqual(onglet.diagnostics, [])
        self.assertTrue(onglet.diagnostics_replies)
        self.assertIn("aucun problème", onglet.titre_diagnostics.text())

    def test_deplie_avec_problemes_et_titre_cliquable(self) -> None:
        onglet = self.fenetre().ouvrir(self.contexte.copie(self.fautif, "autre.mogen"))
        self.assertGreater(len(onglet.diagnostics), 0)
        self.assertFalse(onglet.diagnostics_replies)
        onglet.titre_diagnostics.click()
        self.assertTrue(onglet.diagnostics_replies)
        onglet.montrer_diagnostics()
        self.assertFalse(onglet.diagnostics_replies)
        self.assertEqual(onglet.liste_diagnostics.currentRow(), 0)

    def test_deplie_au_premier_probleme(self) -> None:
        from mogen import edition
        onglet = self.fenetre().ouvrir(self.correct)
        self.assertTrue(onglet.diagnostics_replies)
        onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", ""))
        onglet._valider()
        self.assertGreater(len(onglet.diagnostics), 0)
        self.assertFalse(onglet.diagnostics_replies)
        # Problème corrigé : la liste se replie.
        onglet.annuler()
        onglet._valider()
        self.assertTrue(onglet.diagnostics_replies)

    def test_reperes_de_l_arbre(self) -> None:
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        from mogen.gui import apparence
        from mogen.gui.onglet_document import ROLE_CLE
        onglet = self.fenetre().ouvrir(self.contexte.copie(self.fautif, "autre.mogen"))
        gravites = onglet.gravites_par_element()
        self.assertTrue(gravites)
        teintes = apparence.teintes_courantes()
        couleurs_marques = {"erreur": teintes.erreur, "avertissement": teintes.avertissement}
        vus = 0
        iterateur = QTreeWidgetItemIterator(onglet.arbre)
        while iterateur.value():
            ligne = iterateur.value()
            iterateur += 1
            cle = ligne.data(0, ROLE_CLE)
            if cle is None:
                continue
            coin = ligne.icon(0).pixmap(QSize(32, 32)).toImage().pixelColor(28, 28)
            marque = gravites.get(tuple(cle))
            if marque:
                vus += 1
                self.assertLess(ecart(coin, couleurs_marques[marque]), 30, cle)
                self.assertTrue(ligne.toolTip(0))
            else:
                self.assertFalse(ligne.toolTip(0))
        self.assertGreater(vus, 0)

    def test_barre_d_etat(self) -> None:
        fenetre = self.fenetre()
        onglet = fenetre.ouvrir(self.contexte.copie(self.fautif, "autre.mogen"))
        erreurs, avertissements = onglet.bilan_diagnostics()
        self.assertEqual(fenetre.compteur_erreurs.text(), str(erreurs))
        self.assertEqual(fenetre.compteur_avertissements.text(), str(avertissements))
        self.assertTrue(fenetre.compteur_erreurs.isEnabled())
        onglet.replier_diagnostics(True)
        fenetre.compteur_erreurs.click()
        self.assertFalse(onglet.diagnostics_replies)
        self.assertIn("Brouillon", fenetre.etat_revision.text())
        # Document sans problème : compteurs à zéro, grisés.
        fenetre.ouvrir(self.correct)
        self.assertEqual(fenetre.compteur_erreurs.text(), "0")
        self.assertFalse(fenetre.compteur_erreurs.isEnabled())

    def test_barre_d_etat_sans_document(self) -> None:
        fenetre = self.fenetre()
        self.assertTrue(fenetre.compteur_erreurs.isHidden())
        self.assertTrue(fenetre.etat_revision.isHidden())


if __name__ == "__main__":
    unittest.main()
