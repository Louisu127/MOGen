"""
Tests du filigrane « BROUILLON » (D63) : un Word ou un PDF généré pour une
révision non diffusée porte un filigrane sur toutes les pages ; la
diffusion, et la régénération d'une révision déjà diffusée, n'en ont pas.

Ignorés si python-docx / docxtpl / ruamel.yaml manquent (PySide6 en plus
pour le test de l'éditeur). Lancement : tests.bat test_brouillon
"""

import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    import ruamel.yaml  # noqa: F401
    WORD = True
except ImportError:
    WORD = False
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QT = WORD
except ImportError:
    QT = False

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"


def filigranes(chemin: Path) -> list[str]:
    """Textes des filigranes présents dans les en-têtes d'un .docx."""
    textes = []
    with zipfile.ZipFile(chemin) as archive:
        for nom in archive.namelist():
            if nom.startswith("word/header") and nom.endswith(".xml"):
                xml = archive.read(nom).decode("utf-8")
                debut = 0
                while (position := xml.find('string="', debut)) >= 0:
                    fin = xml.index('"', position + 8)
                    textes.append(xml[position + 8:fin])
                    debut = fin
    return textes


@unittest.skipUnless(WORD, "python-docx / docxtpl / ruamel.yaml non installés")
class TestBrouillon(unittest.TestCase):

    def setUp(self):
        from mogen.lecteur import lire_fichier
        from mogen.pack import charger_pack
        from tests.exemples_mogen import EXEMPLE_CORRECT
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.document = lire_fichier(EXEMPLE_CORRECT).document
        self.pack = charger_pack(PACK_EXEMPLE)

    def tearDown(self):
        self._tmp.cleanup()

    def generer(self, brouillon: bool) -> Path:
        from mogen.rendu_docx import generer_docx
        sortie = self.dossier / ("brouillon.docx" if brouillon else "officiel.docx")
        generer_docx(self.document, self.pack, sortie, brouillon=brouillon)
        return sortie

    def test_filigrane_sur_les_en_tetes(self):
        textes = filigranes(self.generer(True))
        self.assertGreaterEqual(len(textes), 1)
        self.assertEqual(set(textes), {"BROUILLON"})
        self.assertEqual(filigranes(self.generer(False)), [])

    def test_le_word_reste_lisible(self):
        from docx import Document as ouvrir_docx
        resultat = ouvrir_docx(str(self.generer(True)))
        self.assertIn("Démonter le carter", "\n".join(p.text for p in resultat.paragraphs))

    def test_premiere_page_distincte(self):
        """Modèle avec une page de garde à en-tête distinct : filigrane sur les deux."""
        from docx import Document as ouvrir_docx

        from mogen.rendu_docx import ajouter_filigrane
        document = ouvrir_docx(str(PACK_EXEMPLE / "modele.docx"))
        document.sections[0].different_first_page_header_footer = True
        self.assertEqual(ajouter_filigrane(document, "BROUILLON"), 2)

    def test_decision(self):
        """Brouillon tant que la révision courante n'est pas diffusée."""
        from mogen import diffusion
        self.assertTrue(diffusion.est_brouillon(None, self.document))
        dossier_diffusion = self.dossier / "Diffusion"
        self.assertTrue(diffusion.est_brouillon(dossier_diffusion, self.document))
        fichiers = diffusion.fichiers_revision(dossier_diffusion, "PRO-012", "B")
        fichiers.dossier.mkdir(parents=True)
        fichiers.mogen.write_bytes(b"copie figee")
        self.assertFalse(diffusion.est_brouillon(dossier_diffusion, self.document))

    def test_diffusion_sans_filigrane(self):
        from mogen import diffusion
        from tests.exemples_mogen import ARCHIVE_CORRECTE
        from tests.test_pdf_diffusion import FauxConvertisseur
        archive = Path(shutil.copy2(ARCHIVE_CORRECTE, self.dossier / "PRO-012.mogen"))
        fichiers = diffusion.diffuser(self.document, archive, self.pack,
                                      self.dossier / "Diffusion", FauxConvertisseur())
        self.assertEqual(filigranes(fichiers.docx), [])

    def test_ligne_de_commande(self):
        from tests.exemples_mogen import ARCHIVE_CORRECTE, lancer_cli
        sortie = self.dossier / "cli.docx"
        code, texte = lancer_cli("generer", ARCHIVE_CORRECTE, "--sortie", sortie)
        self.assertEqual(code, 0, texte)
        self.assertIn("brouillon (révision non diffusée)", texte)
        self.assertEqual(set(filigranes(sortie)), {"BROUILLON"})


@unittest.skipUnless(QT, "PySide6 non installé")
class TestEditeur(unittest.TestCase):
    """Générer le Word depuis l'éditeur : brouillon, puis plus après diffusion."""

    def setUp(self):
        self.application = QApplication.instance() or QApplication([])
        from mogen.pack import CataloguePacks
        from tests.exemples_mogen import ARCHIVE_CORRECTE, ContexteFenetre
        self.contexte = ContexteFenetre(self)
        self.archive = self.contexte.copie(ARCHIVE_CORRECTE)
        self.fenetre = self.contexte.fenetre(
            catalogue=CataloguePacks(DOSSIER_PACKS_TEST, "exemple"))
        self.fenetre.dossier_diffusion = self.contexte.dossier / "Diffusion"
        self.onglet = self.fenetre.ouvrir(self.archive)
        self.onglet.dossier_diffusion = self.fenetre.dossier_diffusion

    def generer(self) -> Path:
        with mock.patch.object(self.fenetre, "_proposer_ouverture"):
            return self.fenetre.generer_word()

    def test_brouillon_puis_officiel(self):
        from mogen import diffusion
        sortie = self.generer()
        self.assertEqual(set(filigranes(sortie)), {"BROUILLON"})
        self.assertIn("brouillon", self.fenetre.statusBar().currentMessage())
        # Révision diffusée (copie figée présente) : plus de filigrane.
        fichiers = diffusion.fichiers_revision(self.fenetre.dossier_diffusion, "PRO-012", "B")
        fichiers.dossier.mkdir(parents=True)
        fichiers.mogen.write_bytes(b"copie figee")
        sortie.unlink()
        self.assertEqual(filigranes(self.generer()), [])


if __name__ == "__main__":
    unittest.main()
