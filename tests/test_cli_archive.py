"""
test_cli_archive.py — Ligne de commande sur les documents .mogen (étape 13b).

Vérifie que ``mogen verifier`` et ``mogen generer`` acceptent un fichier
``.mogen`` (archive extraite dans un dossier temporaire), nomment l'archive
dans les diagnostics, écrivent le Word **à côté** de l'archive, ne modifient
jamais l'archive, et acceptent encore un ancien ``.mogen.yaml`` en lecture.

Données : les anciens exemples, gardés pour les tests
(``tests/donnees/exemples/*.mogen``), copiés dans un dossier temporaire. La génération Word utilise le pack de ``mogen.toml``
(pack « exemple ») ; elle est sautée si python-docx/docxtpl manquent.
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from mogen import archive, cli

#: Anciens exemples PRO-012 / PRO-099, déplacés dans les données des tests à la
#: refonte des exemples livrés (1.4.2) : les tests en attendent le contenu exact.
DOSSIER_EXEMPLES = Path(__file__).resolve().parent / "donnees" / "exemples"
EXEMPLE_CORRECT = DOSSIER_EXEMPLES / "PRO-012_demontage-carter.mogen"
EXEMPLE_FAUTIF = DOSSIER_EXEMPLES / "PRO-099_avec-erreurs.mogen"

try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    WORD_DISPONIBLE = True
except ImportError:
    WORD_DISPONIBLE = False


def lancer(*arguments: str) -> tuple[int, str]:
    """Exécute la ligne de commande ; retourne (code de sortie, texte affiché).

    Pack « exemple » par défaut, quel que soit le ``mogen.toml`` du poste
    (``exemples_mogen.lancer_cli``).
    """
    from tests.exemples_mogen import lancer_cli
    return lancer_cli(*arguments)


class TestCliArchive(unittest.TestCase):
    """Commandes verifier et generer sur un fichier .mogen."""

    def setUp(self) -> None:
        self._temporaire = tempfile.TemporaryDirectory()
        self.dossier = Path(self._temporaire.name)
        self.correct = Path(shutil.copy2(EXEMPLE_CORRECT, self.dossier))
        self.fautif = Path(shutil.copy2(EXEMPLE_FAUTIF, self.dossier))

    def tearDown(self) -> None:
        self._temporaire.cleanup()

    def test_verifier_document_correct(self) -> None:
        code, texte = lancer("verifier", self.correct)
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertIn("PRO-012_demontage-carter.mogen : aucun problème détecté", texte)

    def test_diagnostics_nomment_l_archive(self) -> None:
        code, texte = lancer("verifier", self.fautif)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("PRO-099_avec-erreurs.mogen:", texte)
        self.assertNotIn(archive.NOM_DOCUMENT, texte)

    def test_archive_jamais_modifiee(self) -> None:
        avant = archive.empreinte(self.correct)
        lancer("verifier", self.correct, "--detail")
        if WORD_DISPONIBLE:
            lancer("generer", self.correct)
        self.assertEqual(archive.empreinte(self.correct), avant)

    @unittest.skipUnless(WORD_DISPONIBLE, "python-docx / docxtpl absents")
    def test_generer_ecrit_le_word_a_cote(self) -> None:
        code, texte = lancer("generer", self.correct)
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertTrue((self.dossier / "PRO-012_B.docx").is_file(), texte)
        # Le dossier temporaire d'extraction a disparu : seuls restent les
        # deux exemples et le Word.
        self.assertEqual(sorted(p.name for p in self.dossier.iterdir()),
                         ["PRO-012_B.docx", "PRO-012_demontage-carter.mogen",
                          "PRO-099_avec-erreurs.mogen"])

    @unittest.skipUnless(WORD_DISPONIBLE, "python-docx / docxtpl absents")
    def test_generer_refuse_un_document_fautif(self) -> None:
        code, texte = lancer("generer", self.fautif)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("Génération refusée", texte)
        self.assertFalse(list(self.dossier.glob("*.docx")))

    def test_archive_introuvable_ou_illisible(self) -> None:
        code, texte = lancer("verifier", self.dossier / "absent.mogen")
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("introuvable", texte)
        faux = self.dossier / "faux.mogen"
        faux.write_bytes(b"pas un zip")
        code, texte = lancer("verifier", faux)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("faux.mogen", texte)
        self.assertNotIn("Traceback", texte)

    def test_yaml_invalide_dans_l_archive(self) -> None:
        """Erreur bloquante du lecteur : elle aussi nomme l'archive."""
        cassee = self.dossier / "cassee.mogen"
        archive.creer_archive(cassee, b"metadonnees: [\n")
        code, texte = lancer("verifier", cassee)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("cassee.mogen", texte)
        self.assertNotIn(archive.NOM_DOCUMENT, texte)

    def test_ancien_document_encore_lisible(self) -> None:
        """Un ancien .mogen.yaml reste accepté en lecture, sans conversion."""
        ancien = self.dossier / "ancien"
        archive.extraire(self.correct, ancien)
        yaml = ancien / "PRO-012.mogen.yaml"
        (ancien / archive.NOM_DOCUMENT).rename(yaml)
        (ancien / archive.NOM_VERSION).unlink(missing_ok=True)
        code, texte = lancer("verifier", yaml)
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertIn("PRO-012.mogen.yaml : aucun problème détecté", texte)
        self.assertFalse(list(self.dossier.glob("ancien.mogen")))  # rien de converti


if __name__ == "__main__":
    unittest.main()
