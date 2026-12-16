"""
Tests des fichiers récents (D40) : stockage (mogen/gui/recents.py, sans Qt)
et page d'accueil de l'éditeur.

La partie éditeur demande PySide6 et ruamel.yaml, sinon ignorée.
Lancement : tests.bat test_recents
"""

import json
import os
import tempfile
import unittest
from pathlib import Path

from mogen.gui.recents import FichiersRecents

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    import ruamel.yaml  # noqa: F401
    QT = True
except ImportError:
    QT = False

#: Archives d'exemple : les tests de l'éditeur en ouvrent des copies (D41).
from tests.exemples_mogen import ARCHIVE_CORRECTE, ARCHIVE_FAUTIVE, ContexteFenetre  # noqa: E402


class TestStockage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.stockage = self.dossier / "recents.json"

    def tearDown(self):
        self._tmp.cleanup()

    def fichier(self, nom: str) -> Path:
        chemin = self.dossier / nom
        chemin.write_text("x", encoding="utf-8")
        return chemin

    def test_ordre_doublons_limite_et_relecture(self):
        recents = FichiersRecents(self.stockage, nombre=3)
        a, b, c, d = (self.fichier(f"{n}.mogen.yaml") for n in "abcd")
        for chemin in (a, b, c, a, d):
            recents.ajouter(chemin)
        self.assertEqual([p.name for p in recents.liste()],
                         ["d.mogen.yaml", "a.mogen.yaml", "c.mogen.yaml"])
        relu = FichiersRecents(self.stockage, nombre=3)
        self.assertEqual(relu.liste(), recents.liste())
        relu.retirer(a)
        self.assertEqual([p.name for p in FichiersRecents(self.stockage).liste()],
                         ["d.mogen.yaml", "c.mogen.yaml"])

    def test_meme_fichier_ecrit_autrement(self):
        recents = FichiersRecents(self.stockage)
        a = self.fichier("a.mogen.yaml")
        recents.ajouter(a)
        recents.ajouter(self.dossier / "." / ".." / self.dossier.name / "a.mogen.yaml")
        self.assertEqual(len(recents.liste()), 1)

    def test_fichier_de_stockage_illisible_ou_inaccessible(self):
        self.stockage.write_text("{ pas du json", encoding="utf-8")
        recents = FichiersRecents(self.stockage)
        self.assertEqual(recents.liste(), [])
        # Dossier de stockage absent : l'écriture échoue sans erreur.
        perdu = FichiersRecents(self.dossier / "absent" / "recents.json")
        perdu.ajouter(self.fichier("a.mogen.yaml"))
        self.assertEqual(len(perdu.liste()), 1)

    def test_format_du_fichier(self):
        recents = FichiersRecents(self.stockage)
        recents.ajouter(self.fichier("é.mogen.yaml"))
        donnees = json.loads(self.stockage.read_text(encoding="utf-8"))
        self.assertEqual(donnees["version"], 1)
        self.assertTrue(donnees["fichiers"][0].endswith("é.mogen.yaml"))


@unittest.skipUnless(QT, "PySide6 ou ruamel.yaml absent")
class TestPageAccueil(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        # Fenêtre de test : copies des archives, dossiers de travail
        # temporaires, onglets fermés et boîtes interceptées à la fin.
        self.contexte = ContexteFenetre(self)
        self.dossier = self.contexte.dossier
        self.correct = self.contexte.copie(ARCHIVE_CORRECTE)
        self.fautif = self.contexte.copie(ARCHIVE_FAUTIVE)
        self.recents = FichiersRecents(self.dossier / "recents.json")
        self.fenetre = self.contexte.fenetre(recents=self.recents)

    def noms_affiches(self):
        return [b.text() for b in self.fenetre.accueil.boutons_recents]

    def test_liste_puis_reouverture(self):
        self.assertEqual(self.noms_affiches(), [])
        self.assertFalse(self.fenetre.accueil.titre_recents.isVisibleTo(self.fenetre.accueil))
        self.fenetre.ouvrir(self.correct)
        self.fenetre.ouvrir(self.fautif)
        self.fenetre.fermer_onglet(1)
        self.fenetre.fermer_onglet(0)
        # Retour à l'accueil : le plus récent en premier.
        self.assertEqual(self.fenetre.pages.currentIndex(), 0)
        self.assertEqual(self.noms_affiches(), ["PRO-099_avec-erreurs.mogen", "PRO-012_demontage-carter.mogen"])
        # Un clic rouvre le fichier.
        self.fenetre.accueil.boutons_recents[1].click()
        self.assertEqual(self.fenetre.onglet_courant.chemin, self.correct)

    def test_fichier_disparu_grise(self):
        self.fenetre.ouvrir(self.correct)
        self.fenetre.fermer_onglet(0)
        self.correct.unlink()
        self.fenetre._actualiser_accueil()
        bouton = self.fenetre.accueil.boutons_recents[0]
        self.assertFalse(bouton.isEnabled())
        self.assertIn("introuvable", bouton.description())

    def test_fichier_absent_non_memorise(self):
        self.fenetre.ouvrir(self.dossier / "absent.mogen")
        self.assertEqual(self.recents.liste(), [])

    def test_boutons_nouveau_et_ouvrir(self):
        """Les boutons de l'accueil ouvrent les vraies boîtes « Ouvrir » et « Nouveau »."""
        from unittest import mock
        from PySide6.QtWidgets import QDialog, QFileDialog
        from mogen.gui import fenetre_principale as module
        with mock.patch.object(QFileDialog, "getOpenFileNames",
                               return_value=([str(self.correct)], "")) as boite:
            self.fenetre.accueil.bouton_ouvrir.click()
        boite.assert_called_once()
        self.assertEqual(self.fenetre.onglet_courant.chemin, self.correct)
        self.fenetre.fermer_onglet(0)
        with mock.patch.object(module.DialogueNouveauDocument, "exec",
                               return_value=QDialog.DialogCode.Rejected) as dialogue:
            self.fenetre.accueil.bouton_nouveau.click()
        dialogue.assert_called_once()

if __name__ == "__main__":
    unittest.main()
