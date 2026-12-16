"""
test_bibliotheque.py — Bibliothèque des documents et son index (D47), sans Qt.

Vérifie :
- la section ``[bibliotheque]`` de ``mogen.toml`` (``config``) ;
- l'index : lecture, écriture atomique, chemins relatifs, index illisible ou
  d'un format plus récent ;
- ``actualiser`` : documents ajoutés, modifiés, retirés, illisibles ; fiches
  reprises sans relecture quand le fichier n'a pas changé ;
- ``enregistrer`` : document hors bibliothèque ignoré, pas d'écriture
  inutile, index relu avant écriture (deux fenêtres de MOGen) ;
- la recherche (majuscules et accents ignorés, plusieurs mots) ;
- les commandes ``mogen bibliotheque lister / actualiser``.

Conventions des tests (voir ``exemples_mogen``) : tout se passe dans des
dossiers temporaires ; les exemples livrés ne sont jamais modifiés.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mogen import bibliotheque as module_bibliotheque
from mogen import cli
from mogen.bibliotheque import NOM_INDEX, Bibliotheque, texte_de_recherche
from mogen.config import Configuration, charger_configuration
from mogen.erreurs import ErreurConfiguration
from mogen.lecteur import lire_fichier

from .exemples_mogen import ARCHIVE_CORRECTE, ARCHIVE_FAUTIVE, EXEMPLE_CORRECT, texte_archive
from .exemples_mogen import creer_archive_depuis_texte


class BaseBibliotheque(unittest.TestCase):
    """Dossier de bibliothèque temporaire, avec deux documents en sous-dossiers."""

    def setUp(self) -> None:
        temporaire = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)
        self.dossier = self.racine / "Modes opératoires"
        (self.dossier / "Presses").mkdir(parents=True)
        (self.dossier / "Tours").mkdir()
        self.carter = Path(shutil.copy2(ARCHIVE_CORRECTE,
                                        self.dossier / "Presses" / "PRO-012_carter.mogen"))
        self.fautif = Path(shutil.copy2(ARCHIVE_FAUTIVE,
                                        self.dossier / "Tours" / "PRO-099_erreurs.mogen"))

    def bibliotheque(self) -> Bibliotheque:
        return Bibliotheque(self.dossier)

    def index(self) -> dict:
        return json.loads((self.dossier / NOM_INDEX).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class TestConfiguration(unittest.TestCase):

    def ecrire(self, texte: str) -> Path:
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        chemin = Path(temporaire.name) / "mogen.toml"
        chemin.write_text(texte, encoding="utf-8")
        return chemin

    def test_sans_section(self) -> None:
        chemin = self.ecrire('[packs]\ndefaut = "exemple"\n')
        self.assertIsNone(charger_configuration(chemin).dossier_bibliotheque)

    def test_section_sans_dossier(self) -> None:
        chemin = self.ecrire("[bibliotheque]\n# dossier = 'D:\\Docs'\n")
        self.assertIsNone(charger_configuration(chemin).dossier_bibliotheque)

    def test_dossier_relatif_et_absolu(self) -> None:
        chemin = self.ecrire("[bibliotheque]\ndossier = 'documents'\n")
        self.assertEqual(charger_configuration(chemin).dossier_bibliotheque,
                         chemin.parent / "documents")
        absolu = Path(tempfile.gettempdir()).resolve()
        chemin = self.ecrire(f"[bibliotheque]\ndossier = '{absolu}'\n")
        self.assertEqual(charger_configuration(chemin).dossier_bibliotheque, absolu)

    def test_chemin_windows_entre_apostrophes(self) -> None:
        # Chaîne littérale TOML : la barre oblique inverse est gardée telle quelle.
        chemin = self.ecrire("[bibliotheque]\ndossier = 'D:\\ModesOperatoires'\n")
        self.assertIn("ModesOperatoires",
                      str(charger_configuration(chemin).dossier_bibliotheque))

    def test_dossier_vide_ou_cle_inconnue(self) -> None:
        with self.assertRaises(ErreurConfiguration) as contexte:
            charger_configuration(self.ecrire("[bibliotheque]\ndossier = ''\n"))
        self.assertIn("[bibliotheque] dossier", str(contexte.exception))
        with self.assertRaises(ErreurConfiguration):
            charger_configuration(self.ecrire("[bibliotheque]\ndosier = 'x'\n"))


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------

class TestIndex(BaseBibliotheque):

    def test_bibliotheque_neuve(self) -> None:
        bibliotheque = self.bibliotheque()
        self.assertEqual(bibliotheque.fiches(), [])
        self.assertIsNone(bibliotheque.probleme)
        self.assertFalse((self.dossier / NOM_INDEX).exists())  # rien n'est écrit à la lecture

    def test_dossier_introuvable(self) -> None:
        bibliotheque = Bibliotheque(self.racine / "absent")
        self.assertIn("introuvable", bibliotheque.probleme)
        with self.assertRaises(ErreurConfiguration):
            bibliotheque.actualiser()

    def test_actualiser_construit_l_index(self) -> None:
        bibliotheque = self.bibliotheque()
        rapport = bibliotheque.actualiser()
        self.assertEqual(rapport.nombre, 2)
        self.assertEqual(sorted(rapport.ajoutes),
                         ["Presses/PRO-012_carter.mogen", "Tours/PRO-099_erreurs.mogen"])
        fiche = bibliotheque.fiche_de(self.carter)
        self.assertEqual((fiche.reference, fiche.titre, fiche.revision, fiche.date),
                         ("PRO-012", "Démontage du carter de transmission", "B", "2026-10-27"))
        self.assertEqual(fiche.probleme, "")
        # Index : format, chemins relatifs avec « / », relu à l'identique.
        donnees = self.index()
        self.assertEqual(donnees["format"], module_bibliotheque.FORMAT_INDEX)
        self.assertIn("Presses/PRO-012_carter.mogen", [d["chemin"] for d in donnees["documents"]])
        self.assertEqual(self.bibliotheque().fiches(), bibliotheque.fiches())

    def test_metadonnees_d_un_document_fautif(self) -> None:
        # Le document a des erreurs mais reste lisible : fiche sans problème.
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        fiche = bibliotheque.fiche_de(self.fautif)
        self.assertEqual((fiche.reference, fiche.revision), ("PRO-099", "2"))
        self.assertEqual(fiche.probleme, "")

    def test_document_illisible(self) -> None:
        (self.dossier / "abime.mogen").write_bytes(b"pas une archive")
        creer_archive_depuis_texte(self.dossier / "yaml_faux.mogen", "metadonnees: [\n")
        bibliotheque = self.bibliotheque()
        rapport = bibliotheque.actualiser()
        self.assertEqual(sorted(rapport.illisibles), ["abime.mogen", "yaml_faux.mogen"])
        self.assertEqual(rapport.nombre, 4)
        self.assertIn("pas un document MOGen", bibliotheque.fiche_de(
            self.dossier / "abime.mogen").probleme)
        self.assertIn("2 illisibles", rapport.resume())

    def test_fichiers_ignores(self) -> None:
        (self.dossier / ".cache.mogen").write_bytes(b"x")                 # caché
        (self.dossier / ".PRO-012.mogen.abc.tmp").write_bytes(b"x")       # temporaire de MOGen
        (self.dossier / "notes.txt").write_text("x", encoding="utf-8")
        self.assertEqual(self.bibliotheque().actualiser().nombre, 2)

    def test_actualiser_sans_changement_ne_relit_rien(self) -> None:
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        with mock.patch.object(module_bibliotheque, "lire_fiche") as lire:
            rapport = bibliotheque.actualiser()
        lire.assert_not_called()
        self.assertEqual(rapport.resume(), "2 documents, index à jour.")

    def test_actualiser_fichier_modifie_deplace_supprime(self) -> None:
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        # Modifié : nouveau titre (taille différente).
        texte = texte_archive(self.carter).replace(
            "Démontage du carter de transmission", "Carter, nouvelle version")
        creer_archive_depuis_texte(self.carter, texte)
        # Déplacé dans l'Explorateur, et supprimé.
        self.fautif.rename(self.dossier / "PRO-099_erreurs.mogen")
        rapport = bibliotheque.actualiser()
        self.assertEqual(rapport.mis_a_jour, ["Presses/PRO-012_carter.mogen"])
        self.assertEqual(rapport.ajoutes, ["PRO-099_erreurs.mogen"])
        self.assertEqual(rapport.retires, ["Tours/PRO-099_erreurs.mogen"])
        self.assertEqual(bibliotheque.fiche_de(self.carter).titre, "Carter, nouvelle version")
        self.assertIn("1 mis à jour", rapport.resume())

    def test_index_illisible(self) -> None:
        (self.dossier / NOM_INDEX).write_text("{ abîmé", encoding="utf-8")
        bibliotheque = self.bibliotheque()
        self.assertIn("illisible", bibliotheque.probleme)
        self.assertEqual(bibliotheque.fiches(), [])
        # L'index abîmé n'est pas écrasé en silence par une simple ouverture…
        bibliotheque.enregistrer(self.carter)
        self.assertEqual((self.dossier / NOM_INDEX).read_text(encoding="utf-8"), "{ abîmé")
        # … « Actualiser » le reconstruit.
        self.assertEqual(bibliotheque.actualiser().nombre, 2)
        self.assertIsNone(bibliotheque.probleme)
        self.assertEqual(len(self.index()["documents"]), 2)

    def test_index_d_un_format_plus_recent(self) -> None:
        (self.dossier / NOM_INDEX).write_text(json.dumps({"format": 99, "documents": []}),
                                              encoding="utf-8")
        self.assertIn("format inconnu", self.bibliotheque().probleme)

    def test_entrees_inutilisables_ignorees(self) -> None:
        (self.dossier / NOM_INDEX).write_text(json.dumps({"format": 1, "documents": [
            {"chemin": "a.mogen", "titre": "A", "taille": "grand", "inconnue": 1},
            {"titre": "sans chemin"}, "texte"]}), encoding="utf-8")
        fiches = self.bibliotheque().fiches()
        self.assertEqual(len(fiches), 1)
        self.assertEqual((fiches[0].titre, fiches[0].taille), ("A", 0))


class TestEnregistrer(BaseBibliotheque):

    def test_document_de_la_bibliotheque(self) -> None:
        bibliotheque = self.bibliotheque()
        fiche = bibliotheque.enregistrer(self.carter)
        self.assertEqual(fiche.chemin, "Presses/PRO-012_carter.mogen")
        self.assertEqual(self.index()["documents"][0]["reference"], "PRO-012")

    def test_document_deja_lu(self) -> None:
        # L'éditeur passe le document enregistré : l'archive n'est pas relue.
        document = lire_fichier(EXEMPLE_CORRECT).document
        document.metadonnees.valeurs["titre"] = "Titre de l'éditeur"
        with mock.patch.object(module_bibliotheque, "lire_fiche") as lire:
            fiche = self.bibliotheque().enregistrer(self.carter, document)
        lire.assert_not_called()
        self.assertEqual(fiche.titre, "Titre de l'éditeur")

    def test_document_hors_bibliotheque(self) -> None:
        ailleurs = Path(shutil.copy2(ARCHIVE_CORRECTE, self.racine / "ailleurs.mogen"))
        bibliotheque = self.bibliotheque()
        self.assertFalse(bibliotheque.contient(ailleurs))
        self.assertIsNone(bibliotheque.enregistrer(ailleurs))
        self.assertFalse((self.dossier / NOM_INDEX).exists())
        # « .. » ne permet pas de sortir de la bibliothèque.
        self.assertIsNone(bibliotheque.chemin_relatif(self.dossier / ".." / "ailleurs.mogen"))
        # Un document d'un sous-dossier, lui, est bien dans la bibliothèque.
        self.assertTrue(bibliotheque.contient(self.carter))

    def test_pas_d_ecriture_inutile(self) -> None:
        bibliotheque = self.bibliotheque()
        bibliotheque.enregistrer(self.carter)
        with mock.patch.object(Bibliotheque, "_ecrire") as ecrire:
            bibliotheque.enregistrer(self.carter)
        ecrire.assert_not_called()

    def test_deux_fenetres_ne_s_effacent_pas(self) -> None:
        # Deux objets lisent l'index vide, puis enregistrent chacun un document.
        premiere, seconde = self.bibliotheque(), self.bibliotheque()
        premiere.enregistrer(self.carter)
        seconde.enregistrer(self.fautif)
        self.assertEqual(len(self.bibliotheque().fiches()), 2)

    def test_retirer(self) -> None:
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        self.assertTrue(bibliotheque.retirer(self.fautif))
        self.assertFalse(bibliotheque.retirer(self.fautif))
        self.assertEqual([f.reference for f in self.bibliotheque().fiches()], ["PRO-012"])

    def test_ecriture_atomique(self) -> None:
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        avant = (self.dossier / NOM_INDEX).read_bytes()
        with mock.patch.object(module_bibliotheque.os, "replace", side_effect=OSError("plein")):
            with self.assertRaises(OSError):
                bibliotheque.retirer(self.carter)
        self.assertEqual((self.dossier / NOM_INDEX).read_bytes(), avant)
        self.assertEqual([p.name for p in self.dossier.iterdir() if p.suffix == ".tmp"], [])


class TestRecherche(BaseBibliotheque):

    def test_texte_de_recherche(self) -> None:
        self.assertEqual(texte_de_recherche("Démontage ÉLECTRIQUE"), "demontage electrique")

    def test_rechercher(self) -> None:
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        def references(texte):
            return [f.reference for f in bibliotheque.rechercher(texte)]
        self.assertEqual(references(""), ["PRO-012", "PRO-099"])
        self.assertEqual(references("demontage"), ["PRO-012"])     # accent ignoré
        self.assertEqual(references("pro-0 CARTER"), ["PRO-012"])  # tous les mots
        self.assertEqual(references("tours"), ["PRO-099"])         # dossier
        self.assertEqual(references("carter tours"), [])

    def test_tri_par_reference(self) -> None:
        creer_archive_depuis_texte(self.dossier / "b.mogen",
                                   texte_archive(ARCHIVE_CORRECTE).replace("PRO-012", "MO-001"))
        bibliotheque = self.bibliotheque()
        bibliotheque.actualiser()
        self.assertEqual([f.reference for f in bibliotheque.fiches()],
                         ["MO-001", "PRO-012", "PRO-099"])


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------

class TestLigneDeCommande(BaseBibliotheque):

    def lancer(self, *arguments: str, dossier: Path | None = None) -> tuple[int, str]:
        configuration = Configuration(dossier_packs=self.racine / "packs", pack_defaut="exemple",
                                      dossier_bibliotheque=dossier)
        sortie = io.StringIO()
        with mock.patch.object(cli, "charger_configuration", return_value=configuration), \
                contextlib.redirect_stdout(sortie):
            code = cli.main(list(arguments))
        return code, sortie.getvalue()

    def test_sans_bibliotheque(self) -> None:
        code, texte = self.lancer("bibliotheque", "lister")
        self.assertEqual(code, cli.CODE_ERREUR_UTILISATION)
        self.assertIn("aucune bibliothèque configurée", texte)

    def test_actualiser_puis_lister(self) -> None:
        code, texte = self.lancer("bibliotheque", "actualiser", dossier=self.dossier)
        self.assertEqual(code, cli.CODE_OK)
        self.assertIn("2 documents (2 ajoutés)", texte)
        code, texte = self.lancer("bibliotheque", "lister", "carter", dossier=self.dossier)
        self.assertEqual(code, cli.CODE_OK)
        self.assertIn("PRO-012", texte)
        self.assertNotIn("PRO-099", texte)
        self.assertIn("1 document sur 2", texte)

    def test_lister_signale_introuvable_et_illisible(self) -> None:
        (self.dossier / "abime.mogen").write_bytes(b"x")
        self.lancer("bibliotheque", "actualiser", dossier=self.dossier)
        os.remove(self.fautif)
        code, texte = self.lancer("bibliotheque", "lister", dossier=self.dossier)
        self.assertIn("[introuvable]", texte)
        self.assertIn("[illisible]", texte)

    def test_actualiser_dossier_introuvable(self) -> None:
        code, texte = self.lancer("bibliotheque", "actualiser", dossier=self.racine / "absent")
        self.assertEqual(code, cli.CODE_ERREUR_UTILISATION)
        self.assertIn("introuvable", texte)


if __name__ == "__main__":
    unittest.main()
