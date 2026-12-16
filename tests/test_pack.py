"""
Tests de mogen/pack.py et mogen/config.py — packs et configuration.

Nécessite ruamel.yaml (installer_dependances.bat), sinon ignorés.
Lancement : tests.bat test_pack
"""

import shutil
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"

from mogen.config import charger_configuration
from mogen.erreurs import ErreurConfiguration
from mogen.structure import STRUCTURE_PAR_DEFAUT

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

if RUAMEL:
    from mogen.pack import (
        DispositionFigure,
        charger_pack,
        decouper_format,
        exporter_pack,
        importer_pack,
        lire_structure,
        nom_style_word,
        remplir_format,
    )

PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
RAISON = "ruamel.yaml absent : lancez installer_dependances.bat"

#: structure.yaml minimal correct, complété par chaque test.
MINIMAL = """\
nom: essai
metadonnees:
  obligatoires: [reference, titre]
types_blocs:
  explication:
    style: Normal
"""


def messages(erreur: ErreurConfiguration) -> list[str]:
    """« ligne : message » de chaque diagnostic (pour des assertions lisibles)."""
    return [f"{d.position.ligne} : {d.message}" for d in erreur.diagnostics]


@unittest.skipUnless(RUAMEL, RAISON)
class TestPackExemple(unittest.TestCase):

    def test_meme_regles_que_la_structure_par_defaut(self):
        """Le pack livré reprend exactement les règles par défaut (D22–D24)."""
        pack = charger_pack(PACK_EXEMPLE)
        self.assertEqual(pack.structure, STRUCTURE_PAR_DEFAUT)
        self.assertEqual(pack.nom, "exemple")

    def test_reglages_de_rendu(self):
        rendu = charger_pack(PACK_EXEMPLE).rendu
        self.assertEqual(rendu.style_titre_etape, "Heading 2")      # « Titre 2 » traduit
        self.assertEqual(rendu.figure.style_legende, "Caption")    # « Légende » traduit
        self.assertEqual(rendu.styles_blocs["danger"].prefixe, "DANGER : ")
        self.assertEqual(rendu.figure.disposition, DispositionFigure.DESSOUS)


@unittest.skipUnless(RUAMEL, RAISON)
class TestLectureStructure(unittest.TestCase):

    def erreurs(self, texte):
        with self.assertRaises(ErreurConfiguration) as contexte:
            lire_structure(textwrap.dedent(texte))
        return messages(contexte.exception)

    def test_minimal_et_valeurs_par_defaut(self):
        structure, rendu = lire_structure(MINIMAL)
        self.assertEqual(structure.types_blocs, ("explication",))
        self.assertEqual(structure.sections, ())
        self.assertEqual(rendu.format_titre_etape, "Étape {numero} – {titre}")

    def test_cle_inconnue_avec_ligne(self):
        self.assertEqual(self.erreurs(MINIMAL + "revison: lettres\n"),
                         [f"7 : clé inconnue « revison » à la racine ; clés possibles : "
                          "libelle, metadonnees, nom, operatoire, rendu, revision, sections, "
                      "types_blocs."])

    def test_plusieurs_problemes_signales_ensemble(self):
        texte = MINIMAL + textwrap.dedent("""\
            revision: chiffres
            sections:
              - id: EPI
                titre: EPI
            rendu:
              format_reference: "voir {titre}"
              figure:
                disposition: gauche
                largeur_max: 2
            """)
        erreurs = self.erreurs(texte)
        self.assertEqual(len(erreurs), 5, erreurs)
        self.assertTrue(erreurs[0].startswith("7 : « revision » doit valoir lettres ou nombres"))
        self.assertTrue(erreurs[1].startswith("9 : identifiant de section « EPI » invalide"))
        self.assertTrue(any("format_reference" in e for e in erreurs))
        self.assertTrue(any("disposition" in e for e in erreurs))
        self.assertTrue(any("largeur_max" in e for e in erreurs))

    def test_section_en_double(self):
        texte = MINIMAL + "sections:\n  - {id: epi, titre: A}\n  - {id: epi, titre: B}\n"
        self.assertIn("section « epi » définie deux fois", self.erreurs(texte)[0])

    def test_types_blocs_obligatoires(self):
        erreurs = self.erreurs("nom: x\nmetadonnees:\n  obligatoires: [reference]\n")
        self.assertIn("« types_blocs » obligatoire", erreurs[0])

    def test_yaml_invalide(self):
        erreurs = self.erreurs("nom: x\n  metadonnees: [\n")
        self.assertTrue(erreurs[0].startswith("2 : YAML invalide"), erreurs)

    def test_noms_de_styles(self):
        self.assertEqual(nom_style_word("Titre 1"), "Heading 1")
        self.assertEqual(nom_style_word("légende"), "Caption")
        self.assertEqual(nom_style_word("MOGen Danger"), "MOGen Danger")

    def test_formats(self):
        self.assertEqual(remplir_format("Étape {numero} – {titre}", 3, "Purger"),
                         "Étape 3 – Purger")
        self.assertEqual(decouper_format("Étape {numero} – {titre}", "Purger"),
                         ("Étape ", " – Purger"))
        self.assertEqual(decouper_format("({numero})"), ("(", ")"))


@unittest.skipUnless(RUAMEL, RAISON)
class TestExportImport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        self.packs = self.racine / "packs"

    def tearDown(self):
        self._tmp.cleanup()

    def test_aller_retour(self):
        source = self.racine / "source"
        shutil.copytree(PACK_EXEMPLE, source)
        (source / "~$modele.docx").write_bytes(b"verrou Word")  # ne doit pas partir
        archive = self.racine / "entreprise.zip"
        noms = exporter_pack(source, archive)
        # Police des annotations (D60) et sa licence : partent avec le pack.
        self.assertEqual(noms, ["modele.docx", "polices/DejaVuSans-Bold.ttf",
                                "polices/LICENCE-DejaVu.txt", "structure.yaml"])
        destination = importer_pack(archive, self.packs)
        self.assertEqual(destination, self.packs / "entreprise")
        self.assertEqual(charger_pack(destination).structure, STRUCTURE_PAR_DEFAUT)
        # Déjà présent : refusé sans l'option de remplacement.
        with self.assertRaises(ErreurConfiguration):
            importer_pack(archive, self.packs)
        importer_pack(archive, self.packs, remplacer=True)

    def test_archive_avec_son_dossier(self):
        archive = self.racine / "a.zip"
        with zipfile.ZipFile(archive, "w") as zip_sortie:
            for fichier in PACK_EXEMPLE.rglob("*"):  # sous-dossiers compris (polices/)
                if fichier.is_file():
                    zip_sortie.write(fichier, "pack_entreprise/"
                                     + fichier.relative_to(PACK_EXEMPLE).as_posix())
        destination = importer_pack(archive, self.packs, nom="entreprise")
        self.assertTrue((destination / "structure.yaml").is_file())

    def test_chemin_dangereux_refuse(self):
        archive = self.racine / "piege.zip"
        with zipfile.ZipFile(archive, "w") as zip_sortie:
            zip_sortie.writestr("structure.yaml", MINIMAL)
            zip_sortie.writestr("../hors_du_pack.txt", "x")
        with self.assertRaises(ErreurConfiguration) as contexte:
            importer_pack(archive, self.packs)
        self.assertIn("chemin dangereux", str(contexte.exception))
        self.assertFalse((self.racine / "hors_du_pack.txt").exists())
        self.assertFalse(self.packs.exists())

    def test_pack_invalide_non_installe(self):
        archive = self.racine / "faux.zip"
        with zipfile.ZipFile(archive, "w") as zip_sortie:
            zip_sortie.writestr("structure.yaml", "nom: x\n")
        with self.assertRaises(ErreurConfiguration):
            importer_pack(archive, self.packs)
        self.assertFalse((self.packs / "faux").exists())


class TestConfiguration(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.chemin = self.dossier / "mogen.toml"

    def tearDown(self):
        self._tmp.cleanup()

    def test_fichier_absent_valeurs_par_defaut(self):
        config = charger_configuration(self.chemin)
        self.assertEqual(config.chemin_pack_defaut, self.dossier / "packs" / "exemple")
        self.assertIsNone(config.chemin)

    def test_chemin_relatif_au_fichier(self):
        self.chemin.write_text('[packs]\ndossier = "../communs/packs"\ndefaut = "usine"\n',
                               encoding="utf-8")
        config = charger_configuration(self.chemin)
        self.assertEqual(config.chemin_pack_defaut,
                         self.dossier / "../communs/packs" / "usine")

    def test_cle_inconnue(self):
        self.chemin.write_text('[packs]\ndefault = "usine"\n', encoding="utf-8")
        with self.assertRaises(ErreurConfiguration) as contexte:
            charger_configuration(self.chemin)
        self.assertIn("clé inconnue « default »", str(contexte.exception))

    def test_syntaxe_avec_ligne(self):
        self.chemin.write_text('[packs]\n\ndefaut = usine\n', encoding="utf-8")
        with self.assertRaises(ErreurConfiguration) as contexte:
            charger_configuration(self.chemin)
        self.assertEqual(next(iter(contexte.exception.diagnostics)).position.ligne, 3)

    def test_fichier_du_poste(self):
        """Le mogen.toml du poste se lit, et son pack par défaut est installé.

        Le pack par défaut n'est pas forcément « exemple » : l'utilisateur y
        met le sien (pack de l'entreprise). Sans mogen.toml : « exemple ».
        """
        config = charger_configuration()
        self.assertTrue((config.chemin_pack_defaut / "structure.yaml").is_file(),
                        f"pack par défaut introuvable : {config.chemin_pack_defaut}")
        self.assertTrue((PACK_EXEMPLE / "structure.yaml").is_file())  # pack livré présent


if __name__ == "__main__":
    unittest.main()
