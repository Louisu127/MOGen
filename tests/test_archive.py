"""
test_archive.py — Tests du fichier document .mogen et des dossiers de travail.

Module testé : ``mogen.archive`` (D41–D45). Bibliothèque standard seulement
(aucune dépendance à installer) : ces tests tournent même sans ruamel.yaml
ni PySide6.

Organisation
------------
- ``TestArchive``      : écriture, lecture, sécurité, images conservées ;
- ``TestConversion``   : conversion d'un ancien dossier (D44) ;
- ``TestSession``      : dossier de travail, verrou, récupération (D45).

Chaque test travaille dans un dossier temporaire supprimé à la fin.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from mogen import archive
from mogen.archive import (
    NOM_DOCUMENT,
    NOM_VERSION,
    Session,
    convertir_dossier,
    creer_archive,
    ecrire_archive,
    empreinte,
    extraire,
    fichiers_a_conserver,
    lire_document_archive,
    nettoyer,
    nom_dans_archive,
    sessions_recuperables,
)
from mogen.erreurs import ErreurSaisie

#: Contenu YAML d'essai (le module ne l'interprète pas).
YAML = "metadonnees:\n  reference: PRO-001\n".encode("utf-8")
#: Faux contenu d'image (le module ne l'interprète pas non plus).
IMAGE = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 20


class _AvecDossier(unittest.TestCase):
    """Fournit ``self.dossier`` : dossier temporaire propre à chaque test."""

    def setUp(self) -> None:
        self.dossier = Path(tempfile.mkdtemp(prefix="mogen-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.dossier, ignore_errors=True)

    def ecrire(self, relatif: str, octets: bytes) -> Path:
        """Écrit un fichier sous le dossier temporaire et retourne son chemin."""
        chemin = self.dossier / relatif
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(octets)
        return chemin

    def zip_brut(self, nom: str, entrees: dict[str, bytes]) -> Path:
        """Archive écrite à la main (cas anormaux), sans passer par le module."""
        chemin = self.dossier / nom
        with zipfile.ZipFile(chemin, "w") as zip_sortie:
            for entree, octets in entrees.items():
                zip_sortie.writestr(entree, octets)
        return chemin


# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------

class TestArchive(_AvecDossier):

    def test_creation_puis_extraction(self) -> None:
        chemin = self.dossier / "PRO-001.mogen"
        signature = creer_archive(chemin, YAML)
        self.assertEqual(signature, empreinte(chemin))
        with zipfile.ZipFile(chemin) as zip_entree:
            self.assertEqual(zip_entree.namelist(), [NOM_VERSION, NOM_DOCUMENT])
            self.assertIn(b"format: 1", zip_entree.read(NOM_VERSION))
        document = extraire(chemin, self.dossier / "extrait")
        self.assertEqual(document.read_bytes(), YAML)
        self.assertEqual(lire_document_archive(chemin), YAML)

    def test_seules_les_images_utilisees_sont_gardees(self) -> None:
        travail = self.dossier / "travail"
        self.ecrire("travail/document.yaml", YAML)
        self.ecrire("travail/images/utilisee.jpg", IMAGE)
        self.ecrire("travail/images/remplacee.jpg", IMAGE)
        self.ecrire("travail/notes.txt", b"brouillon")
        chemin = self.dossier / "doc.mogen"
        ecrire_archive(travail, chemin, ["images/utilisee.jpg", "images/absente.png"])
        with zipfile.ZipFile(chemin) as zip_entree:
            self.assertEqual(sorted(zip_entree.namelist()),
                             [NOM_DOCUMENT, "images/utilisee.jpg", NOM_VERSION])
            # Photo stockée sans recompression, YAML compressé.
            self.assertEqual(zip_entree.getinfo("images/utilisee.jpg").compress_type,
                             zipfile.ZIP_STORED)
            self.assertEqual(zip_entree.getinfo(NOM_DOCUMENT).compress_type,
                             zipfile.ZIP_DEFLATED)

    def test_remplacement_atomique_sans_fichier_temporaire_restant(self) -> None:
        chemin = self.dossier / "doc.mogen"
        creer_archive(chemin, YAML)
        creer_archive(chemin, YAML + b"# v2\n")
        self.assertEqual(lire_document_archive(chemin), YAML + b"# v2\n")
        self.assertEqual([p.name for p in self.dossier.iterdir()], ["doc.mogen"])

    def test_echec_d_ecriture_laisse_l_ancienne_archive(self) -> None:
        chemin = self.dossier / "doc.mogen"
        creer_archive(chemin, YAML)
        travail = self.dossier / "travail"
        travail.mkdir()  # pas de document.yaml : écriture refusée
        with self.assertRaises(OSError):
            ecrire_archive(travail, chemin, [])
        self.assertEqual(lire_document_archive(chemin), YAML)

    def test_fichiers_a_conserver(self) -> None:
        self.ecrire("t/images/a.jpg", IMAGE)
        self.ecrire("t/photos/b.png", IMAGE)
        retenus = fichiers_a_conserver(self.dossier / "t", [
            "images/a.jpg", "images\\a.jpg",        # doublon, écrit à la Windows
            "photos/b.png",                          # hors images/ mais dans le dossier
            "../a.jpg", "C:/images/a.jpg", "/images/a.jpg",  # hors du dossier
            "images/absente.jpg", "",
        ])
        self.assertEqual(retenus, ["images/a.jpg", "photos/b.png"])

    def test_nom_dans_archive(self) -> None:
        self.assertEqual(nom_dans_archive("./images//a.jpg"), "images/a.jpg")
        self.assertEqual(nom_dans_archive("images\\a.jpg"), "images/a.jpg")
        for refuse in ("", "/a", "../a", "a/../../b", "C:a", "D:\\a"):
            self.assertIsNone(nom_dans_archive(refuse), refuse)

    def test_archive_refusee_chemin_dangereux(self) -> None:
        chemin = self.zip_brut("mauvais.mogen", {NOM_DOCUMENT: YAML, "../evasion.txt": b"x"})
        with self.assertRaises(ErreurSaisie) as contexte:
            extraire(chemin, self.dossier / "extrait")
        self.assertIn("chemin dangereux", str(contexte.exception))
        self.assertFalse((self.dossier / "evasion.txt").exists())

    def test_archive_sans_document(self) -> None:
        chemin = self.zip_brut("vide.mogen", {"images/a.jpg": IMAGE})
        with self.assertRaises(ErreurSaisie) as contexte:
            extraire(chemin, self.dossier / "extrait")
        self.assertIn(NOM_DOCUMENT, str(contexte.exception))

    def test_fichier_qui_n_est_pas_une_archive(self) -> None:
        chemin = self.ecrire("texte.mogen", b"metadonnees: {}\n")
        with self.assertRaises(ErreurSaisie) as contexte:
            extraire(chemin, self.dossier / "extrait")
        self.assertIn("texte.mogen", str(contexte.exception))
        with self.assertRaises(ErreurSaisie):
            lire_document_archive(self.dossier / "absent.mogen")

    def test_version_plus_recente_refusee(self) -> None:
        chemin = self.zip_brut("futur.mogen", {NOM_VERSION: b"format: 99\n",
                                               NOM_DOCUMENT: YAML})
        with self.assertRaises(ErreurSaisie) as contexte:
            extraire(chemin, self.dossier / "extrait")
        self.assertIn("plus récente", str(contexte.exception))

    def test_archive_endommagee(self) -> None:
        chemin = self.dossier / "doc.mogen"
        creer_archive(chemin, YAML * 50)
        octets = bytearray(chemin.read_bytes())
        debut = octets.find(b"document.yaml") + len("document.yaml")
        octets[debut + 5] ^= 0xFF  # un octet du contenu compressé abîmé
        chemin.write_bytes(bytes(octets))
        with self.assertRaises(ErreurSaisie):
            extraire(chemin, self.dossier / "extrait")


# ---------------------------------------------------------------------------
# Conversion d'un ancien dossier (D44)
# ---------------------------------------------------------------------------

class TestConversion(_AvecDossier):

    def ancien_document(self) -> Path:
        """Ancien dossier type : YAML, image, Word généré, verrou Word, note."""
        self.ecrire("PRO-001_essai/PRO-001.mogen.yaml", YAML)
        self.ecrire("PRO-001_essai/images/a.jpg", IMAGE)
        self.ecrire("PRO-001_essai/PRO-001_A.docx", b"word")
        self.ecrire("PRO-001_essai/~$O-001_A.docx", b"verrou")
        self.ecrire("PRO-001_essai/notes.txt", b"note")
        return self.dossier / "PRO-001_essai"

    def test_conversion_complete(self) -> None:
        dossier = self.ancien_document()
        rapport = convertir_dossier(dossier)
        self.assertEqual(rapport.archive, self.dossier / "PRO-001_essai.mogen")
        self.assertEqual(rapport.dossier, dossier)
        with zipfile.ZipFile(rapport.archive) as zip_entree:
            self.assertEqual(sorted(zip_entree.namelist()),
                             [NOM_DOCUMENT, "images/a.jpg", NOM_VERSION, "notes.txt"])
            self.assertEqual(zip_entree.read(NOM_DOCUMENT), YAML)
            self.assertEqual(zip_entree.read("images/a.jpg"), IMAGE)
        # Word déplacé à côté de l'archive ; le dossier reste (corbeille : appelant).
        self.assertEqual(rapport.deplaces, [self.dossier / "PRO-001_A.docx"])
        self.assertEqual((self.dossier / "PRO-001_A.docx").read_bytes(), b"word")
        self.assertTrue((dossier / "PRO-001.mogen.yaml").is_file())

    def test_conversion_depuis_le_fichier_yaml(self) -> None:
        dossier = self.ancien_document()
        rapport = convertir_dossier(dossier / "PRO-001.mogen.yaml")
        self.assertTrue(rapport.archive.is_file())

    def test_refus_si_archive_deja_presente(self) -> None:
        dossier = self.ancien_document()
        self.ecrire("PRO-001_essai.mogen", b"autre")
        with self.assertRaises(ErreurSaisie) as contexte:
            convertir_dossier(dossier)
        self.assertIn("existe déjà", str(contexte.exception))
        self.assertEqual((self.dossier / "PRO-001_essai.mogen").read_bytes(), b"autre")
        self.assertTrue((dossier / "PRO-001_A.docx").is_file())

    def test_refus_si_word_homonyme_a_cote(self) -> None:
        dossier = self.ancien_document()
        self.ecrire("PRO-001_A.docx", b"autre word")
        with self.assertRaises(ErreurSaisie):
            convertir_dossier(dossier)
        self.assertFalse((self.dossier / "PRO-001_essai.mogen").exists())

    def test_refus_si_plusieurs_documents(self) -> None:
        dossier = self.ancien_document()
        self.ecrire("PRO-001_essai/sous/PRO-002.mogen.yaml", YAML)
        with self.assertRaises(ErreurSaisie) as contexte:
            convertir_dossier(dossier)
        self.assertIn("plusieurs documents", str(contexte.exception))

    def test_refus_si_aucun_document(self) -> None:
        self.ecrire("vide/images/a.jpg", IMAGE)
        with self.assertRaises(ErreurSaisie):
            convertir_dossier(self.dossier / "vide")

    def test_reconnaissance_ancien_document(self) -> None:
        dossier = self.ancien_document()
        self.assertTrue(archive.est_ancien_document(dossier))
        self.assertTrue(archive.est_ancien_document(dossier / "PRO-001.mogen.yaml"))
        self.assertFalse(archive.est_ancien_document(self.dossier))
        self.assertTrue(archive.est_archive("a/PRO-001.MOGEN"))
        self.assertFalse(archive.est_archive("a/PRO-001.mogen.yaml"))


# ---------------------------------------------------------------------------
# Sessions (D45)
# ---------------------------------------------------------------------------

class TestSession(_AvecDossier):

    def setUp(self) -> None:
        super().setUp()
        self.racine = self.dossier / "travail"
        self.archive = self.dossier / "docs" / "PRO-001.mogen"
        creer_archive(self.archive, YAML)

    def ouvrir(self, recuperer: bool = False) -> Session:
        session = Session.ouvrir(self.archive, self.racine)
        session.preparer(recuperer=recuperer)
        return session

    def test_ouverture_et_fermeture(self) -> None:
        session = self.ouvrir()
        self.assertFalse(session.recuperable)
        self.assertEqual(session.document.read_bytes(), YAML)
        self.assertTrue(session.dossier.name.startswith("PRO-001-"))
        session.fermer()
        self.assertFalse(session.dossier.exists())

    def test_document_deja_ouvert_ailleurs(self) -> None:
        session = self.ouvrir()
        try:
            with self.assertRaises(ErreurSaisie) as contexte:
                Session.ouvrir(self.archive, self.racine)
            self.assertIn("déjà ouvert", str(contexte.exception))
        finally:
            session.fermer()

    def test_enregistrement(self) -> None:
        session = self.ouvrir()
        session.document.write_bytes(YAML + b"# modifie\n")
        (session.contenu / "images").mkdir()
        (session.contenu / "images" / "a.jpg").write_bytes(IMAGE)
        (session.contenu / "images" / "inutile.jpg").write_bytes(IMAGE)
        session.marquer(True)
        signature = session.enregistrer(["images/a.jpg"])
        self.assertEqual(signature, empreinte(self.archive))
        self.assertEqual(lire_document_archive(self.archive), YAML + b"# modifie\n")
        with zipfile.ZipFile(self.archive) as zip_entree:
            self.assertNotIn("images/inutile.jpg", zip_entree.namelist())
        donnees = json.loads((session.dossier / "session.json").read_text("utf-8"))
        self.assertFalse(donnees["modifie"])
        session.fermer()

    def test_recuperation_apres_arret_brutal(self) -> None:
        session = self.ouvrir()
        session.document.write_bytes(YAML + b"# travail\n")
        session.marquer(True)
        session.liberer()  # comme un plantage : dossier laissé, verrou libéré

        trouvees = sessions_recuperables(self.racine)
        self.assertEqual([s.archive for s in trouvees], [self.archive.absolute()])
        self.assertIsNotNone(trouvees[0].modifie_le)

        reprise = Session.ouvrir(self.archive, self.racine)
        self.assertTrue(reprise.recuperable)
        self.assertEqual(reprise.document_archive(), YAML)  # version enregistrée
        reprise.preparer(recuperer=True)
        self.assertEqual(reprise.document.read_bytes(), YAML + b"# travail\n")
        # Ouvert à nouveau : n'est plus proposé à la récupération.
        self.assertEqual(sessions_recuperables(self.racine), [])
        reprise.fermer()

    def test_abandon_du_travail_recupere(self) -> None:
        session = self.ouvrir()
        session.document.write_bytes(b"perdu")
        session.marquer(True)
        session.liberer()
        reprise = Session.ouvrir(self.archive, self.racine)
        reprise.preparer(recuperer=False)
        self.assertEqual(reprise.document.read_bytes(), YAML)
        self.assertFalse(reprise.recuperable)
        reprise.fermer()

    def test_dossier_abandonne_non_modifie_nettoye(self) -> None:
        session = self.ouvrir()
        session.document.write_bytes(b"jamais marque modifie")
        session.liberer()  # arrêt brutal, travail jamais marqué « modifié »
        self.assertEqual(sessions_recuperables(self.racine), [])
        reprise = Session.ouvrir(self.archive, self.racine)  # verrou libre : possible
        self.assertFalse(reprise.recuperable)
        reprise.preparer()
        self.assertEqual(reprise.document.read_bytes(), YAML)  # repart de l'archive
        reprise.fermer()

    def test_nettoyage(self) -> None:
        orpheline = self.ouvrir()
        orpheline.liberer()                       # non modifiée : supprimée
        autre = self.dossier / "docs" / "PRO-002.mogen"
        creer_archive(autre, YAML)
        a_recuperer = Session.ouvrir(autre, self.racine)
        a_recuperer.preparer()
        a_recuperer.marquer(True)
        a_recuperer.liberer()                     # modifiée : gardée
        troisieme = self.dossier / "docs" / "PRO-003.mogen"
        creer_archive(troisieme, YAML)
        en_cours = Session.ouvrir(troisieme, self.racine)
        en_cours.preparer()                       # verrou tenu : gardée
        try:
            self.assertEqual(nettoyer(self.racine), 1)
            restants = sorted(p.name.split("-")[1] for p in self.racine.iterdir())
            self.assertEqual(restants, ["002", "003"])
        finally:
            en_cours.fermer()

    def test_archive_absente(self) -> None:
        self.archive.unlink()
        with self.assertRaises(ErreurSaisie) as contexte:
            Session.ouvrir(self.archive, self.racine)
        self.assertIn("introuvable", str(contexte.exception))
        # Le verrou a été rendu : une nouvelle tentative échoue pour la même raison.
        with self.assertRaises(ErreurSaisie) as contexte:
            Session.ouvrir(self.archive, self.racine)
        self.assertIn("introuvable", str(contexte.exception))

    def test_travail_recuperable_meme_si_archive_disparue(self) -> None:
        session = self.ouvrir()
        session.marquer(True)
        session.liberer()
        self.archive.unlink()
        reprise = Session.ouvrir(self.archive, self.racine)
        self.assertTrue(reprise.recuperable)
        self.assertIsNone(reprise.document_archive())
        reprise.preparer(recuperer=True)
        reprise.enregistrer([])  # l'enregistrement recrée l'archive
        self.assertEqual(lire_document_archive(self.archive), YAML)
        reprise.fermer()

    def test_rechargement_apres_modification_exterieure(self) -> None:
        session = self.ouvrir()
        creer_archive(self.archive, YAML + b"# exterieur\n")
        session.recharger()
        self.assertEqual(session.document.read_bytes(), YAML + b"# exterieur\n")
        session.fermer()

    def test_fermeture_avec_image_en_lecture_seule(self) -> None:
        session = self.ouvrir()
        image = session.contenu / "images" / "a.jpg"
        image.parent.mkdir()
        image.write_bytes(IMAGE)
        image.chmod(0o444)
        session.fermer()
        self.assertFalse(session.dossier.exists())


if __name__ == "__main__":
    unittest.main()
