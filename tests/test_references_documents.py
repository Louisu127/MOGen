"""
test_references_documents.py — Références entre documents (D50, étape 17).

Vérifie :
- le contrôle avec la bibliothèque (``controler_references_documents``) :
  document cité trouvé (majuscules ignorées) ou introuvable (avertissement
  rattaché au bloc, une fois par document et par bloc), document citant
  rangé hors de la bibliothèque ;
- le pack : réglage ``rendu.style_reference_document`` (défaut et lecture) ;
- le Word : référence écrite seule (« DOC012 »), avec le style de caractère
  du modèle ; modèle sans ce style = avertissement, référence sans style ;
  ancienne forme ``[[doc:R#x]]`` écrite « R » ;
- la ligne de commande : avertissement de ``verifier``, ``generer`` non
  bloqué ;
- l'éditeur : libellé des pastilles (titre du document cité, introuvable),
  boîte « → Document… » (recherche par titre sans accents ni majuscules,
  document courant écarté, choix inséré dans le bloc), bouton grisé sans
  bibliothèque, diagnostics de l'onglet.

Tout se passe dans des dossiers temporaires (conventions de
``exemples_mogen``) ; les exemples livrés ne sont jamais modifiés.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from mogen import cli  # noqa: E402
from mogen.bibliotheque import Bibliotheque  # noqa: E402
from mogen.config import Configuration  # noqa: E402
from mogen.erreurs import Gravite  # noqa: E402
from mogen.lecteur import lire_fichier, lire_texte  # noqa: E402
from mogen.modele import Reference  # noqa: E402
from mogen.pack import charger_pack, lire_structure  # noqa: E402

from .exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE,
    DOSSIER_PRINCIPAL,
    ContexteFenetre,
    copier_exemple,
    extraire_exemple,
    remplacer_document,
    texte_archive,
)

APPLICATION = QApplication.instance() or QApplication([])
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"

#: Texte de l'exemple PRO-012 remplacé par les tests (étape 2, premier bloc).
RENVOI_INTERNE = "voir [[etape:consignation]]."


def texte_exemple(reference: str = "PRO-012", titre: str | None = None,
                  renvoi: str | None = None) -> str:
    """document.yaml de l'exemple avec une autre référence, un autre titre,
    et/ou le renvoi de l'étape 2 remplacé (``renvoi`` : texte mis à la place
    de « voir [[etape:consignation]]. »)."""
    texte = texte_archive(ARCHIVE_CORRECTE).replace("reference: PRO-012",
                                                    f"reference: {reference}")
    if titre is not None:
        texte = texte.replace("titre: Démontage du carter de transmission", f"titre: {titre}")
    if renvoi is not None:
        assert RENVOI_INTERNE in texte
        texte = texte.replace(RENVOI_INTERNE, renvoi)
    return texte


def creer_document(chemin: Path, reference: str, titre: str | None = None,
                   renvoi: str | None = None) -> Path:
    """Copie de l'exemple (image comprise) modifiée comme ``texte_exemple``."""
    copier_exemple(ARCHIVE_CORRECTE, chemin.parent, chemin.name)
    return remplacer_document(chemin, texte_exemple(reference, titre, renvoi))


class BaseBibliotheque(unittest.TestCase):
    """Bibliothèque temporaire : PRO013 « Graissage du palier » et MO004 « Vidange »."""

    def setUp(self) -> None:
        temporaire = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)
        self.dossier = self.racine / "bibliotheque"
        creer_document(self.dossier / "Presses" / "PRO013_graissage.mogen", "PRO013",
                       "Graissage du palier")
        creer_document(self.dossier / "MO004_vidange.mogen", "MO004", "Vidange de la centrale")
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.actualiser()


# ---------------------------------------------------------------------------
# Contrôle avec la bibliothèque
# ---------------------------------------------------------------------------

class TestControle(BaseBibliotheque):

    def controler(self, renvoi: str, fichier: Path | None = None):
        document = lire_texte(texte_exemple("PRO020", renvoi=renvoi), "document.yaml").document
        return list(self.bibliotheque.controler_references_documents(
            document, fichier or self.dossier / "PRO020.mogen"))

    def test_document_trouve(self) -> None:
        # Majuscules ignorées, comme pour l'unicité des références (D48).
        self.assertEqual(self.controler("voir [[doc:PRO013]] et [[doc:mo004]]."), [])

    def test_document_introuvable(self) -> None:
        diagnostics = self.controler("voir [[doc:DOC999]], puis [[doc:DOC999]].")
        self.assertEqual(len(diagnostics), 1)  # une fois par document cité et par bloc
        diagnostic = diagnostics[0]
        self.assertIs(diagnostic.gravite, Gravite.AVERTISSEMENT)
        self.assertIn("« DOC999 » introuvable dans la bibliothèque", diagnostic.message)
        self.assertEqual(diagnostic.cible.cle, ("etape", 1))
        self.assertEqual(diagnostic.cible.bloc, 0)
        self.assertEqual(diagnostic.position.fichier, "PRO020.mogen")
        self.assertIsNotNone(diagnostic.position.ligne)

    def test_document_citant_hors_bibliotheque(self) -> None:
        # Ce sont les documents cités qui doivent être dans la bibliothèque.
        ailleurs = self.racine / "ailleurs" / "x.mogen"
        self.assertEqual(len(self.controler("voir [[doc:DOC999]].", ailleurs)), 1)
        self.assertEqual(self.controler("voir [[doc:PRO013]].", ailleurs), [])

    def test_fichier_disparu(self) -> None:
        (self.dossier / "MO004_vidange.mogen").unlink()  # pas encore actualisé
        self.assertEqual(len(self.controler("voir [[doc:MO004]].")), 1)


# ---------------------------------------------------------------------------
# Pack et Word
# ---------------------------------------------------------------------------

class TestPack(unittest.TestCase):

    def test_reglage(self) -> None:
        self.assertEqual(charger_pack(PACK_EXEMPLE).rendu.style_reference_document,
                         "MOGen Référence")
        texte = ("nom: essai\nmetadonnees:\n  obligatoires: [reference]\n"
                 "types_blocs:\n  explication:\n    style: Normal\n"
                 "rendu:\n  style_reference_document: Référence doc\n")
        _structure, rendu = lire_structure(texte)
        self.assertEqual(rendu.style_reference_document, "Référence doc")


class TestRenduWord(unittest.TestCase):

    def setUp(self) -> None:
        temporaire = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)

    def generer(self, renvoi: str, pack_dossier: Path = PACK_EXEMPLE):
        """Word de l'exemple (dossier extrait, image comprise) avec ce renvoi."""
        from docx import Document as ouvrir_docx
        from mogen.rendu_docx import generer_docx
        yaml = extraire_exemple(ARCHIVE_CORRECTE, self.racine / "document")
        yaml.write_text(yaml.read_text(encoding="utf-8").replace(RENVOI_INTERNE, renvoi),
                        encoding="utf-8")
        resultat = lire_fichier(yaml)
        sortie = self.racine / "sortie.docx"
        avertissements = generer_docx(resultat.document, charger_pack(pack_dossier), sortie)
        return ouvrir_docx(str(sortie)), avertissements

    @staticmethod
    def morceaux(docx, texte: str) -> list:
        return [run for p in docx.paragraphs for run in p.runs if run.text == texte]

    def test_reference_seule_avec_son_style(self) -> None:
        docx, _ = self.generer("voir **[[doc:DOC012]]**.")
        runs = self.morceaux(docx, "DOC012")
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].style.name, "MOGen Référence")
        self.assertTrue(runs[0].bold)  # gras du texte autour gardé
        paragraphe = next(p for p in docx.paragraphs if "DOC012" in p.text)
        self.assertIn("voir DOC012.", paragraphe.text)

    def test_ancienne_forme(self) -> None:
        docx, avertissements = self.generer("voir [[doc:PRO-002#serrage]].")
        paragraphe = next(p for p in docx.paragraphs if "PRO-002" in p.text)
        self.assertIn("voir PRO-002.", paragraphe.text)  # étape ignorée
        self.assertTrue(any("ignorée" in d.message for d in avertissements))

    def test_modele_sans_style(self) -> None:
        from docx import Document as ouvrir_docx
        from mogen.rendu_docx import verifier_modele
        pack = self.racine / "pack"
        shutil.copytree(PACK_EXEMPLE, pack)
        modele = ouvrir_docx(str(pack / "modele.docx"))
        modele.styles["MOGen Référence"].delete()
        modele.save(str(pack / "modele.docx"))
        messages = [d for d in verifier_modele(charger_pack(pack))]
        self.assertEqual(len(messages), 1)
        self.assertIs(messages[0].gravite, Gravite.AVERTISSEMENT)
        self.assertIn("« MOGen Référence » absent", messages[0].message)
        docx, _ = self.generer("voir [[doc:DOC012]].", pack)
        runs = self.morceaux(docx, "DOC012")
        self.assertEqual(len(runs), 1)
        self.assertNotEqual(runs[0].style.name, "MOGen Référence")


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------

class TestLigneDeCommande(BaseBibliotheque):

    def lancer(self, *arguments) -> tuple[int, str]:
        configuration = Configuration(dossier_packs=DOSSIER_PACKS_TEST,
                                      pack_defaut="exemple", dossier_bibliotheque=self.dossier)
        sortie = io.StringIO()
        with mock.patch.object(cli, "charger_configuration", return_value=configuration), \
                contextlib.redirect_stdout(sortie):
            code = cli.main([str(a) for a in arguments])
        return code, sortie.getvalue()

    def test_verifier_et_generer(self) -> None:
        citant = creer_document(self.racine / "ailleurs" / "PRO020.mogen", "PRO020",
                                renvoi="voir [[doc:PRO013]] et [[doc:DOC999]].")
        code, texte = self.lancer("verifier", citant, "--detail")
        self.assertEqual(code, cli.CODE_OK, texte)  # simple avertissement
        self.assertIn("PRO020.mogen:", texte)
        self.assertIn("« DOC999 » introuvable", texte)
        self.assertNotIn("PRO013 » introuvable", texte)
        self.assertIn("→doc:PRO013", texte)  # aperçu --detail
        code, texte = self.lancer("generer", citant)
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertTrue((citant.parent / "PRO020_B.docx").is_file())


# ---------------------------------------------------------------------------
# Éditeur
# ---------------------------------------------------------------------------

class TestEditeur(unittest.TestCase):

    def setUp(self) -> None:
        self.contexte = ContexteFenetre(self)
        self.dossier = self.contexte.dossier / "bibliotheque"
        creer_document(self.dossier / "PRO013_graissage.mogen", "PRO013", "Graissage du palier")
        creer_document(self.dossier / "MO004_vidange.mogen", "MO004", "Vidange de la centrale")
        self.citant = creer_document(self.dossier / "PRO020_citant.mogen", "PRO020",
                                     "Remplacement du filtre",
                                     renvoi="voir [[doc:PRO013]] et [[doc:DOC999]].")
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.actualiser()

    def ouvrir(self, bibliotheque="defaut"):
        fenetre = self.contexte.fenetre(
            bibliotheque=self.bibliotheque if bibliotheque == "defaut" else bibliotheque)
        onglet = fenetre.ouvrir(self.citant)
        self.assertIsNotNone(onglet, self.contexte.messages)
        onglet.selectionner(("etape", 1))
        return onglet

    def test_libelles(self) -> None:
        from mogen.gui.panneaux import libelle_reference
        document = lire_texte(texte_exemple(), "document.yaml").document
        self.assertEqual(libelle_reference(document, Reference("", "pro013"),
                                           bibliotheque=self.bibliotheque),
                         ("pro013 · Graissage du palier", True))
        self.assertEqual(libelle_reference(document, Reference("", "DOC999"),
                                           bibliotheque=self.bibliotheque),
                         ("DOC999 · introuvable", False))

    def test_pastilles_et_diagnostics(self) -> None:
        onglet = self.ouvrir()
        texte = onglet._panneau_element.cartes[0].editeur_texte.toPlainText()
        self.assertIn("PRO013 · Graissage du palier", texte)
        self.assertIn("DOC999 · introuvable", texte)
        avertissements = [d for d in onglet.diagnostics if "introuvable dans la" in d.message]
        self.assertEqual(len(avertissements), 1)
        self.assertIn("DOC999", avertissements[0].message)

    def test_recherche(self) -> None:
        from mogen.gui.panneaux import DialogueReferenceDocument
        dialogue = DialogueReferenceDocument(None, self.bibliotheque, "PRO020")
        lignes = lambda: [dialogue.liste.item(i).text() for i in range(dialogue.liste.count())]
        self.assertEqual(len(lignes()), 2)  # le document courant (PRO020) est écarté
        dialogue.recherche.setText("GRAISSAGE palier")  # majuscules, ordre des mots
        self.assertEqual(lignes(), ["PRO013  —  Graissage du palier"])
        dialogue.recherche.setText("centrale vidange")
        self.assertEqual(lignes(), ["MO004  —  Vidange de la centrale"])
        dialogue.recherche.setText("aucun résultat")
        self.assertEqual(lignes(), [])
        self.assertFalse(dialogue.boutons.button(dialogue.boutons.StandardButton.Ok).isEnabled())
        dialogue.recherche.setText("vidange")
        dialogue._valider()
        self.assertEqual(dialogue.reference_choisie, "MO004")

    def test_inserer_depuis_la_recherche(self) -> None:
        from mogen.gui import panneaux
        onglet = self.ouvrir()
        carte = onglet._panneau_element.cartes[0]
        self.assertTrue(carte.bouton_reference_document.isEnabled())

        def choisir(dialogue) -> int:
            dialogue.recherche.setText("vidange")
            dialogue._valider()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(panneaux.DialogueReferenceDocument, "exec", choisir):
            carte.bouton_reference_document.click()
        references = [r for r in onglet.document.etapes[1].blocs[0].references if r.est_externe]
        self.assertIn(Reference("", "MO004"), references)
        self.assertTrue(onglet.est_modifie)

    def test_sans_bibliotheque(self) -> None:
        onglet = self.ouvrir(bibliotheque=None)
        carte = onglet._panneau_element.cartes[0]
        self.assertFalse(carte.bouton_reference_document.isEnabled())
        self.assertIn("DOC999", carte.editeur_texte.toPlainText())  # référence seule
        self.assertFalse(any("introuvable dans la" in d.message for d in onglet.diagnostics))


if __name__ == "__main__":
    unittest.main()
