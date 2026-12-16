"""
test_gui_archive.py — L'éditeur et les fichiers .mogen (étape 13b).

Vérifie, avec Qt sans affichage (« offscreen ») :
- ouverture d'un .mogen : session, dossier de travail, verrou ;
- copie de sécurité et marque « modifié » (D45) ;
- enregistrement : archive reconstruite, images inutilisées écartées (D43) ;
- fermeture : dossier de travail supprimé ;
- récupération après un arrêt brutal simulé (Récupérer / Abandonner / Plus tard) ;
- refus d'un document déjà ouvert dans une autre fenêtre ;
- rechargement après une modification extérieure ;
- conversion d'un ancien dossier (D44) et envoi à la corbeille ;
- nouveau document : nom ``REF_titre.mogen`` ;
- fichiers passés à l'application (dossier d'ancien document accepté).

Les boîtes de dialogue modales sont remplacées (``unittest.mock``) : un
test ne doit jamais attendre un clic.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from mogen import archive, edition  # noqa: E402
from mogen.archive import Session  # noqa: E402
from mogen.gui import fenetre_principale  # noqa: E402
from mogen.gui.application import fichiers_a_ouvrir  # noqa: E402
from mogen.gui.fenetre_principale import DialogueNouveauDocument, FenetrePrincipale  # noqa: E402

#: Ancien exemple PRO-012, gardé dans les données des tests (1.4.2).
DOSSIER_EXEMPLES = Path(__file__).resolve().parent / "donnees" / "exemples"
EXEMPLE = DOSSIER_EXEMPLES / "PRO-012_demontage-carter.mogen"

APPLICATION = QApplication.instance() or QApplication([])


def noms_archive(chemin: Path) -> list[str]:
    """Noms des fichiers d'une archive, triés."""
    import zipfile
    with zipfile.ZipFile(chemin) as zip_entree:
        return sorted(zip_entree.namelist())


class BaseGui(unittest.TestCase):
    """Dossier temporaire avec une copie de l'exemple, et racine de travail."""

    def setUp(self) -> None:
        self._temporaire = tempfile.TemporaryDirectory()
        self.dossier = Path(self._temporaire.name)
        self.racine = self.dossier / "travail"
        self.archive = Path(shutil.copy2(EXEMPLE, self.dossier / "PRO-012_carter.mogen"))
        self.fenetres: list[FenetrePrincipale] = []
        # Aucune boîte modale ne doit bloquer un test : on les intercepte.
        self.avertissements = []
        for nom in ("warning", "critical", "information"):
            correctif = mock.patch.object(
                QMessageBox, nom,
                side_effect=lambda *a, **k: self.avertissements.append(a[2] if len(a) > 2 else a))
            correctif.start()
            self.addCleanup(correctif.stop)

    def tearDown(self) -> None:
        for fenetre in self.fenetres:
            for onglet in fenetre.liste_onglets():
                onglet.session.liberer()
            fenetre.deleteLater()
        APPLICATION.processEvents()
        self._temporaire.cleanup()

    def fenetre(self) -> FenetrePrincipale:
        fenetre = FenetrePrincipale(racine_travail=self.racine)
        self.fenetres.append(fenetre)
        return fenetre

    @staticmethod
    def modifier_titre(onglet, titre: str) -> None:
        onglet.modifier("Titre", lambda d: edition.definir_metadonnee(d, "titre", titre))


class TestOuvertureEnregistrement(BaseGui):

    def test_ouvrir_un_mogen(self) -> None:
        onglet = self.fenetre().ouvrir(self.archive)
        self.assertIsNotNone(onglet, self.avertissements)
        self.assertEqual(onglet.chemin, self.archive.absolute())
        self.assertEqual(onglet.titre_onglet(), "PRO-012")
        self.assertFalse(onglet.est_modifie)
        # Le cœur travaille dans le dossier de travail : images comprises.
        self.assertTrue(str(onglet.document.dossier).startswith(str(self.racine)))
        figure = onglet.document.etapes[1].figures[0]
        self.assertTrue(onglet.document.chemin_figure(figure).is_file())
        # Les diagnostics éventuels nomment l'archive.
        for diagnostic in onglet.diagnostics:
            self.assertNotEqual(diagnostic.position.fichier, archive.NOM_DOCUMENT)

    def test_rouvrir_affiche_le_meme_onglet(self) -> None:
        fenetre = self.fenetre()
        premier = fenetre.ouvrir(self.archive)
        self.assertIs(fenetre.ouvrir(self.archive), premier)
        self.assertEqual(fenetre.onglets.count(), 1)

    def test_copie_de_securite_puis_enregistrement(self) -> None:
        onglet = self.fenetre().ouvrir(self.archive)
        avant = archive.empreinte(self.archive)
        self.modifier_titre(onglet, "Titre modifié")
        self.assertTrue(onglet.est_modifie)
        onglet.copier_travail()
        # Copie de sécurité : archive intacte, travail marqué « modifié ».
        self.assertEqual(archive.empreinte(self.archive), avant)
        self.assertIn("Titre modifié", onglet.session.document.read_text(encoding="utf-8"))
        self.assertTrue(archive._lire_session(onglet.session.dossier)["modifie"])

        self.assertTrue(onglet.enregistrer())
        self.assertFalse(onglet.est_modifie)
        self.assertIn("Titre modifié".encode(), archive.lire_document_archive(self.archive))
        self.assertFalse(archive._lire_session(onglet.session.dossier)["modifie"])

    def test_image_inutilisee_ecartee_a_l_enregistrement(self) -> None:
        onglet = self.fenetre().ouvrir(self.archive)
        self.assertIn("images/carter.jpg", noms_archive(self.archive))
        onglet.modifier("Retrait", lambda d: edition.retirer_figure(d.etapes[1], 0))
        onglet.enregistrer()
        self.assertNotIn("images/carter.jpg", noms_archive(self.archive))

    def test_fermer_supprime_le_dossier_de_travail(self) -> None:
        fenetre = self.fenetre()
        onglet = fenetre.ouvrir(self.archive)
        dossier_travail = onglet.session.dossier
        self.assertTrue(dossier_travail.is_dir())
        self.assertTrue(fenetre.fermer_onglet(0))
        self.assertFalse(dossier_travail.exists())

    def test_document_deja_ouvert_ailleurs(self) -> None:
        autre = Session.ouvrir(self.archive, self.racine)  # « autre fenêtre de MOGen »
        try:
            self.assertIsNone(self.fenetre().ouvrir(self.archive))
            self.assertTrue(any("déjà ouvert" in str(m) for m in self.avertissements))
        finally:
            autre.liberer()

    def test_fichier_introuvable(self) -> None:
        self.assertIsNone(self.fenetre().ouvrir(self.dossier / "absent.mogen"))
        self.assertTrue(any("introuvable" in str(m) for m in self.avertissements))

    def test_modification_exterieure_rechargee(self) -> None:
        onglet = self.fenetre().ouvrir(self.archive)
        # Un autre programme remplace l'archive (ici : une autre version).
        dossier = self.dossier / "autre"
        yaml = archive.extraire(self.archive, dossier)
        yaml.write_text(yaml.read_text(encoding="utf-8").replace(
            "Démontage du carter de transmission", "Version extérieure"), encoding="utf-8")
        archive.ecrire_archive(dossier, self.archive, ["images/carter.jpg"])
        onglet._fichier_change()
        self.assertEqual(onglet.document.metadonnees.titre, "Version extérieure")
        self.assertFalse(onglet.est_modifie)

    def test_propre_enregistrement_ignore(self) -> None:
        onglet = self.fenetre().ouvrir(self.archive)
        self.modifier_titre(onglet, "Mien")
        onglet.enregistrer()
        with mock.patch.object(onglet, "_recharger_archive") as recharger:
            onglet._fichier_change()
        recharger.assert_not_called()

    def test_word_genere_a_cote_de_l_archive(self) -> None:
        try:
            from mogen import rendu_docx
        except ImportError:
            self.skipTest("python-docx / docxtpl absents")
        onglet = self.fenetre().ouvrir(self.archive)
        sortie = rendu_docx.chemin_sortie_par_defaut(onglet.document, onglet.chemin.parent)
        self.assertEqual(sortie, self.archive.absolute().parent / "PRO-012_B.docx")


class TestRecuperation(BaseGui):

    def preparer_plantage(self) -> None:
        """Ouvre, modifie, fait la copie de sécurité, puis « plante » (verrou rendu
        sans fermeture : c'est ce que fait le système quand MOGen s'arrête)."""
        fenetre = FenetrePrincipale(racine_travail=self.racine)
        onglet = fenetre.ouvrir(self.archive)
        self.modifier_titre(onglet, "Travail perdu ?")
        onglet.copier_travail()
        onglet.session.liberer()
        onglet.arreter_surveillance()
        fenetre.onglets.removeTab(0)
        fenetre.deleteLater()

    def test_recuperer(self) -> None:
        self.preparer_plantage()
        self.assertEqual(len(archive.sessions_recuperables(self.racine)), 1)
        fenetre = self.fenetre()
        with mock.patch.object(FenetrePrincipale, "_demander_recuperation", return_value=True):
            fenetre.recuperer_sessions()
        onglet = fenetre.onglet_courant
        self.assertIsNotNone(onglet)
        self.assertEqual(onglet.document.metadonnees.titre, "Travail perdu ?")
        self.assertTrue(onglet.est_modifie)  # pas encore enregistré dans l'archive
        self.assertIn("*", onglet.titre_onglet())
        self.assertTrue(onglet.enregistrer())
        self.assertIn("Travail perdu ?".encode(), archive.lire_document_archive(self.archive))

    def test_abandonner(self) -> None:
        self.preparer_plantage()
        fenetre = self.fenetre()
        with mock.patch.object(FenetrePrincipale, "_demander_recuperation", return_value=False):
            onglet = fenetre.ouvrir(self.archive)
        self.assertEqual(onglet.document.metadonnees.titre, "Démontage du carter de transmission")
        self.assertFalse(onglet.est_modifie)
        self.assertEqual(archive.sessions_recuperables(self.racine), [])

    def test_plus_tard(self) -> None:
        self.preparer_plantage()
        fenetre = self.fenetre()
        with mock.patch.object(FenetrePrincipale, "_demander_recuperation", return_value=None):
            self.assertIsNone(fenetre.ouvrir(self.archive))
        # Le travail reste récupérable, et n'est pas supprimé par le nettoyage.
        archive.nettoyer(self.racine)
        self.assertEqual(len(archive.sessions_recuperables(self.racine)), 1)

    def test_recuperer_archive_disparue(self) -> None:
        self.preparer_plantage()
        self.archive.unlink()
        fenetre = self.fenetre()
        with mock.patch.object(FenetrePrincipale, "_demander_recuperation", return_value=True):
            onglet = fenetre.ouvrir(self.archive)
        self.assertIsNotNone(onglet, self.avertissements)
        self.assertTrue(onglet.est_modifie)
        self.assertTrue(onglet.enregistrer())  # recrée le fichier
        self.assertTrue(self.archive.is_file())
        self.assertIn("images/carter.jpg", noms_archive(self.archive))

    def test_fermeture_normale_sans_recuperation(self) -> None:
        fenetre = self.fenetre()
        onglet = fenetre.ouvrir(self.archive)
        self.modifier_titre(onglet, "Abandonné")
        onglet.copier_travail()
        with mock.patch.object(onglet, "confirmer_abandon", return_value=True):
            fenetre.fermer_onglet(0)  # « Ne pas enregistrer »
        self.assertEqual(archive.sessions_recuperables(self.racine), [])


class TestConversionEtNouveau(BaseGui):

    def ancien_dossier(self) -> Path:
        """Fabrique un ancien document : dossier avec PRO-012.mogen.yaml, image et Word."""
        dossier = self.dossier / "PRO-012_demontage-carter"
        archive.extraire(EXEMPLE, dossier)
        (dossier / archive.NOM_DOCUMENT).rename(dossier / "PRO-012.mogen.yaml")
        (dossier / archive.NOM_VERSION).unlink(missing_ok=True)
        (dossier / "PRO-012_B.docx").write_bytes(b"word")
        return dossier

    def test_conversion_a_l_ouverture(self) -> None:
        dossier = self.ancien_dossier()
        fenetre = self.fenetre()
        with mock.patch.object(FenetrePrincipale, "_confirmer_conversion", return_value=True), \
                mock.patch.object(fenetre_principale.QFile, "moveToTrash",
                                  side_effect=lambda c: shutil.rmtree(c) is None) as corbeille:
            onglet = fenetre.ouvrir(dossier / "PRO-012.mogen.yaml")
        self.assertIsNotNone(onglet, self.avertissements)
        cible = self.dossier / "PRO-012_demontage-carter.mogen"
        self.assertEqual(onglet.chemin, cible.absolute())
        corbeille.assert_called_once_with(str(dossier))
        self.assertFalse(dossier.exists())
        self.assertTrue((self.dossier / "PRO-012_B.docx").is_file())  # Word déplacé à côté
        self.assertEqual(onglet.document.metadonnees.reference, "PRO-012")

    def test_conversion_annulee(self) -> None:
        dossier = self.ancien_dossier()
        with mock.patch.object(FenetrePrincipale, "_confirmer_conversion", return_value=False):
            self.assertIsNone(self.fenetre().ouvrir(dossier))
        self.assertTrue(dossier.is_dir())
        self.assertFalse((self.dossier / "PRO-012_demontage-carter.mogen").exists())

    def test_corbeille_impossible(self) -> None:
        dossier = self.ancien_dossier()
        with mock.patch.object(FenetrePrincipale, "_confirmer_conversion", return_value=True), \
                mock.patch.object(fenetre_principale.QFile, "moveToTrash", return_value=False):
            onglet = self.fenetre().ouvrir(dossier)
        self.assertIsNotNone(onglet)
        self.assertTrue(dossier.is_dir())  # laissé en place…
        self.assertTrue(any("corbeille" in str(m) for m in self.avertissements))  # …et signalé

    def test_fichier_qui_n_est_pas_un_document(self) -> None:
        texte = self.dossier / "notes.txt"
        texte.write_text("x", encoding="utf-8")
        self.assertIsNone(self.fenetre().ouvrir(texte))

    def test_nom_du_nouveau_document(self) -> None:
        dialogue = DialogueNouveauDocument(None, self.dossier)
        dialogue.reference.setText("PRO-013")
        dialogue.titre.setText("Remplacement du filtre")
        chemin = dialogue.chemin_fichier()
        self.assertEqual(chemin.parent, self.dossier)
        self.assertTrue(chemin.name.startswith("PRO-013_"))
        self.assertTrue(chemin.name.endswith(".mogen"))

    def test_fichiers_a_ouvrir_accepte_un_ancien_dossier(self) -> None:
        ancien = self.ancien_dossier()
        autre = self.dossier / "vide"
        autre.mkdir()
        self.assertEqual(fichiers_a_ouvrir([str(ancien), str(autre), str(self.archive)]),
                         [ancien, self.archive])


if __name__ == "__main__":
    unittest.main()
