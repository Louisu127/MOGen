"""
Tests de la liste des documents de référence (D67).

Couvre : clé « references: true » d'une section du pack, calcul de la liste
(doublons PRO12 / PRO012, ordre, bloc de liste exclu), insertion puis mise
à jour, clé « genere: » du fichier, avertissement « plus à jour », rendu Word
sur deux colonnes, bouton de l'éditeur.

Parties ignorées si ruamel.yaml, python-docx/docxtpl ou PySide6 manquent.
Lancement : tests.bat test_liste_references
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from mogen import liste_references
from mogen.balisage import analyser
from mogen.modele import Bloc, Document, Etape, Reference, Section, Segment

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False
try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    WORD = RUAMEL
except ImportError:
    WORD = False
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QT = RUAMEL
except ImportError:
    QT = False

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
TITRES = {"DOC012": "Graissage du palier", "PRO099": "Contrôle final"}


def bloc(texte: str) -> Bloc:
    return Bloc("explication", analyser(texte).contenu)


def document_exemple() -> Document:
    """Document citant PRO100, PRO99, DOC012 (deux fois, dont « DOC12 »)."""
    return Document(
        sections=[Section("materiel", blocs=[bloc("Voir [[doc:PRO100]].")])],
        operatoire=[Etape("a", "A", [bloc("Selon [[doc:DOC012]] et [[doc:PRO99]].")]),
                    Etape("b", "B", [bloc("Rappel : [[doc:DOC12]].")])])


class TestCalcul(unittest.TestCase):

    def test_references_citees(self):
        # Doublon DOC012 / DOC12 retiré (D64) ; ordre préfixe puis numéro.
        self.assertEqual(liste_references.references_citees(document_exemple()),
                         ["DOC012", "PRO99", "PRO100"])

    def test_contenu_avec_titres(self):
        contenu = liste_references.contenu_liste(["DOC012", "PRO100"], TITRES.get)
        self.assertEqual(contenu, [Reference("", document="DOC012"),
                                   Segment(" — Graissage du palier"), Segment("\n"),
                                   Reference("", document="PRO100")])

    def test_inserer_puis_mettre_a_jour(self):
        document = document_exemple()
        premier = liste_references.mettre_a_jour(
            document, "documents-reference", ("explication", "remarque"), TITRES.get,
            "Documents de référence")
        section = document.sections[-1]
        self.assertEqual((section.identifiant, section.titre),
                         ("documents-reference", "Documents de référence"))
        self.assertEqual((premier.genere, premier.liste, premier.type_bloc),
                         ("references", "puces", "explication"))
        self.assertEqual(len(premier.lignes()), 3)
        # Les références du bloc de liste ne comptent pas comme citations.
        document.etapes[1].blocs.clear()
        document.etapes[0].blocs[0] = bloc("Selon [[doc:PRO99]].")
        premier.type_bloc = "remarque"
        premier.source = 7
        second = liste_references.mettre_a_jour(document, "documents-reference",
                                                ("explication",), TITRES.get)
        self.assertIs(second, premier)                   # même bloc, type et nœud gardés
        self.assertEqual((second.type_bloc, second.source), ("remarque", 7))
        self.assertEqual([r.document for r in second.references], ["PRO99", "PRO100"])
        self.assertEqual(len(document.sections), 2)      # pas de seconde section

    def test_ecarts(self):
        document = document_exemple()
        liste = liste_references.mettre_a_jour(document, "documents-reference",
                                               ("explication",))
        self.assertEqual(liste_references.ecarts(document, liste), ([], []))
        document.sections[0].blocs[0] = bloc("Voir [[doc:XYZ01]].")
        self.assertEqual(liste_references.ecarts(document, liste), (["XYZ01"], ["PRO100"]))

    def test_avertissement_du_validateur(self):
        from mogen.validateur import valider
        document = document_exemple()
        liste_references.mettre_a_jour(document, "documents-reference", ("explication",))
        messages = [d.message for d in valider(document).avertissements]
        self.assertFalse(any("plus à jour" in m for m in messages))
        document.operatoire.append(Etape("c", "C", [bloc("Voir [[doc:ABC123]].")]))
        messages = [d.message for d in valider(document).avertissements]
        self.assertTrue(any("plus à jour" in m and "ABC123" in m for m in messages), messages)


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestFichierEtPack(unittest.TestCase):

    SOURCE = """\
sections:
  - id: documents-reference
    blocs:
      - type: explication
        liste: puces
        genere: references
        texte: |-
          [[doc:DOC012]] — Graissage du palier
          [[doc:PRO100]]
"""

    def test_lecture_et_fichier_inchange(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte(self.SOURCE, "document.yaml")
        self.assertFalse(resultat.diagnostics)
        self.assertEqual(resultat.document.sections[0].blocs[0].genere, "references")
        self.assertEqual(texte_yaml(resultat.document, resultat.source), self.SOURCE)

    def test_valeur_inconnue(self):
        from mogen.lecteur import lire_texte
        resultat = lire_texte(self.SOURCE.replace("genere: references", "genere: sommaire"),
                              "document.yaml")
        self.assertEqual(len(resultat.diagnostics.erreurs), 1)
        self.assertIsNone(resultat.document.sections[0].blocs[0].genere)

    def test_cle_du_pack(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import charger_pack
        pack = charger_pack(PACK_EXEMPLE)
        marquees = [s.identifiant for s in pack.structure.sections if s.references]
        self.assertEqual(marquees, ["documents-reference"])
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire) / "pack"
            shutil.copytree(PACK_EXEMPLE, dossier)
            chemin = dossier / "structure.yaml"
            chemin.write_text(chemin.read_text(encoding="utf-8").replace(
                "references: true", "references: oui"), encoding="utf-8")
            with self.assertRaises(ErreurConfiguration) as contexte:
                charger_pack(dossier)
            self.assertIn("references", str(contexte.exception))


@unittest.skipUnless(WORD, "python-docx / docxtpl non installés")
class TestRenduWord(unittest.TestCase):

    def test_deux_colonnes(self):
        from docx import Document as ouvrir_docx

        from mogen.lecteur import lire_fichier
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx
        from tests.exemples_mogen import EXEMPLE_CORRECT
        document = lire_fichier(EXEMPLE_CORRECT).document
        texte = " ".join(f"[[doc:PRO{n:03d}]]" for n in range(1, 6))
        document.etapes[0].blocs.append(bloc(f"Documents : {texte}."))
        liste_references.mettre_a_jour(document, "documents-reference", ("explication",),
                                       lambda r: f"Titre {r}", "Documents de référence")
        with tempfile.TemporaryDirectory() as temporaire:
            sortie = Path(temporaire) / "r.docx"
            generer_docx(document, charger_pack(PACK_EXEMPLE), sortie)
            resultat = ouvrir_docx(str(sortie))
        tableau = next(t for t in resultat.tables if "PRO001" in t.rows[0].cells[0].text)
        gauche, droite = tableau.rows[0].cells
        # 5 lignes : 3 à gauche, 2 à droite, dans l'ordre.
        self.assertEqual([p.text for p in gauche.paragraphs],
                         ["PRO001 — Titre PRO001", "PRO002 — Titre PRO002",
                          "PRO003 — Titre PRO003"])
        self.assertEqual([p.text for p in droite.paragraphs],
                         ["PRO004 — Titre PRO004", "PRO005 — Titre PRO005"])
        # Paragraphes numérotés (puces).
        from docx.oxml.ns import qn
        self.assertIsNotNone(gauche.paragraphs[0]._p.pPr.find(qn("w:numPr")))


@unittest.skipUnless(QT, "PySide6 non installé")
class TestEditeur(unittest.TestCase):

    def setUp(self):
        self.application = QApplication.instance() or QApplication([])
        from mogen.pack import CataloguePacks
        from tests.exemples_mogen import (ARCHIVE_CORRECTE, ContexteFenetre,
                                          creer_archive_depuis_texte, texte_archive)
        self.contexte = ContexteFenetre(self)
        texte = texte_archive(ARCHIVE_CORRECTE).replace(
            "voir [[etape:consignation]].", "voir [[etape:consignation]] et [[doc:DOC012]].")
        texte = texte.replace("\netapes:", """  - id: documents-reference
    blocs:
      - type: explication
        texte: Normes internes.

etapes:""", 1)
        import zipfile
        with zipfile.ZipFile(ARCHIVE_CORRECTE) as archive:
            image = archive.read("images/carter.jpg")
        self.archive = creer_archive_depuis_texte(self.contexte.dossier / "PRO-012.mogen",
                                                  texte, {"images/carter.jpg": image})
        self.fenetre = self.contexte.fenetre(
            catalogue=CataloguePacks(DOSSIER_PACKS_TEST, "exemple"))
        self.onglet = self.fenetre.ouvrir(self.archive)
        self.assertIsNotNone(self.onglet, self.contexte.messages)

    def rang_section(self, identifiant: str) -> int:
        return [s.identifiant for s in self.onglet.document.sections].index(identifiant)

    def test_bouton_seulement_dans_la_section_marquee(self):
        self.onglet.selectionner(("section", self.rang_section("materiel")))
        self.assertIsNone(self.onglet._panneau_element.bouton_references)
        self.onglet.selectionner(("section", self.rang_section("documents-reference")))
        bouton = self.onglet._panneau_element.bouton_references
        self.assertEqual(bouton.text(), "Liste des documents de référence")  # « + » devenu icône (D70)

    def test_inserer_avec_titres_puis_annuler(self):
        self.onglet.bibliotheque = SimpleNamespace(
            document_portant=lambda r, sauf=None: SimpleNamespace(titre=TITRES.get(r))
            if r in TITRES else None)
        rang = self.rang_section("documents-reference")
        self.onglet.selectionner(("section", rang))
        self.onglet._panneau_element.bouton_references.click()
        section = self.onglet.document.sections[rang]
        self.assertEqual(len(section.blocs), 2)              # bloc existant gardé
        liste = section.blocs[1]
        self.assertEqual(liste.genere, "references")
        self.assertEqual(liste.contenu, [Reference("", document="DOC012"),
                                         Segment(" — Graissage du palier")])
        self.onglet.selectionner(("section", rang))
        self.assertEqual(self.onglet._panneau_element.bouton_references.text(),
                         "Mettre à jour la liste des documents de référence")
        self.onglet.annuler()
        self.assertEqual(len(self.onglet.document.sections[rang].blocs), 1)


if __name__ == "__main__":
    unittest.main()
