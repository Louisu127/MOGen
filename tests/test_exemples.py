"""
test_exemples.py — Exemples livrés (``exemples/EXP*.mogen``) et pack « exemple » livré.

Rôle
----
Les exemples livrés sont une **vitrine** des fonctionnalités de MOGen
(refonte 1.4.2) :

- ``EXP001_remplacement-du-joint-de-carter.mogen`` : mode opératoire complet
  (sections, listes, encadrés, mise en forme, couleurs, références, liste des
  documents de référence, introduction avec schéma bloc, étape hors chapitre,
  chapitres, figures multiples, disposition par étape, rotation, recadrage,
  annotations des cinq formes) ;
- ``EXP002_consignation-des-machines.mogen`` : procédure (second type du
  pack : tâches, chapitres numérotés par niveau, indice en nombres, tâche
  sans titre, schémas dans un chapitre et dans une tâche) ;
- ``EXP099_vitrine-du-validateur.mogen`` : document volontairement fautif,
  qui montre les contrôles du lecteur et du validateur.

Ces tests vérifient qu'ils le restent quand le logiciel évolue : EXP001 et
EXP002 sans aucun diagnostic avec le pack livré, générables en Word, chaque
fonctionnalité annoncée bien présente ; EXP099 lisible jusqu'au bout (aucune
erreur bloquante) avec ses diagnostics attendus.

Les **autres** tests n'utilisent pas ces exemples ni ce pack, mais leurs
propres données figées (``tests/donnees``, voir ``exemples_mogen``).

Place dans l'architecture
-------------------------
Tests ; lecture seule des exemples et du pack livrés (copies dans des
dossiers temporaires pour la bibliothèque et l'éditeur). Parties ignorées si
ruamel.yaml, python-docx/docxtpl ou PySide6 manquent.
Lancement : tests.bat test_exemples
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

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
    import PySide6  # noqa: F401
    QT = WORD
except ImportError:
    QT = False

#: Dossier principal, exemples et packs **livrés** (pas les données des tests).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
DOSSIER_EXEMPLES_LIVRES = DOSSIER_PRINCIPAL / "exemples"
DOSSIER_PACKS_LIVRES = DOSSIER_PRINCIPAL / "packs"
PACK_EXEMPLE_LIVRE = DOSSIER_PACKS_LIVRES / "exemple"

EXP001 = DOSSIER_EXEMPLES_LIVRES / "EXP001_remplacement-du-joint-de-carter.mogen"
EXP002 = DOSSIER_EXEMPLES_LIVRES / "EXP002_consignation-des-machines.mogen"
EXP099 = DOSSIER_EXEMPLES_LIVRES / "EXP099_vitrine-du-validateur.mogen"

RAISON = "ruamel.yaml absent : lancez installer_dependances.bat"


def catalogue_livre():
    """Catalogue des packs livrés, pack « exemple » par défaut."""
    from mogen.pack import CataloguePacks
    return CataloguePacks(DOSSIER_PACKS_LIVRES, "exemple")


class ExempleExtrait:
    """Exemple extrait dans un dossier temporaire (le cœur travaille sur un
    dossier, D42), lu et validé avec le pack livré du document."""

    def __init__(self, test: unittest.TestCase, archive: Path) -> None:
        from mogen import archive as module_archive
        from mogen.pack import verifier_fichier_avec_pack
        dossier = Path(tempfile.mkdtemp(prefix="mogen-exemple-"))
        test.addCleanup(shutil.rmtree, dossier, True)
        module_archive.extraire(archive, dossier)
        self.chemin = dossier / module_archive.NOM_DOCUMENT
        self.resultat, self.pack = verifier_fichier_avec_pack(self.chemin, catalogue_livre())
        self.document = self.resultat.document
        self.document.chemin_source = self.chemin
        self.diagnostics = list(self.resultat.diagnostics)

    def messages(self) -> list[str]:
        return [str(d) for d in self.diagnostics]


def blocs_de(document):
    """Tous les blocs du document (sections, introduction, groupes, étapes)."""
    for section in document.sections:
        yield from section.blocs
    yield from document.introduction
    for element in document.operatoire:
        yield from element.blocs


# ---------------------------------------------------------------------------
# Fichiers livrés
# ---------------------------------------------------------------------------

class TestFichiersLivres(unittest.TestCase):

    def test_trois_exemples_livres(self):
        self.assertEqual(sorted(p.name for p in DOSSIER_EXEMPLES_LIVRES.glob("*.mogen")),
                         [EXP001.name, EXP002.name, EXP099.name])

    def test_anciens_exemples_dans_les_donnees_des_tests(self):
        from tests.exemples_mogen import ARCHIVE_CORRECTE, ARCHIVE_FAUTIVE, DOSSIER_PACKS_TEST
        self.assertTrue(ARCHIVE_CORRECTE.is_file() and ARCHIVE_FAUTIVE.is_file())
        self.assertNotEqual(ARCHIVE_CORRECTE.parent, DOSSIER_EXEMPLES_LIVRES)
        self.assertTrue((DOSSIER_PACKS_TEST / "exemple" / "structure.yaml").is_file())


@unittest.skipUnless(RUAMEL, RAISON)
class TestPackLivre(unittest.TestCase):

    def test_deux_types(self):
        from mogen.pack import charger_pack
        pack = charger_pack(PACK_EXEMPLE_LIVRE)
        self.assertEqual(pack.noms_types(), ["mode-operatoire", "procedure"])
        procedure = pack.pour_type("procedure").structure
        self.assertEqual((procedure.libelle, procedure.nom_element), ("Procédure", "Tâche"))
        self.assertEqual(procedure.numerotation, "par_niveau")
        self.assertEqual([n.nom for n in pack.structure.niveaux], ["Chapitre"])

    @unittest.skipUnless(WORD, "python-docx / docxtpl absents")
    def test_pack_sans_probleme(self):
        from mogen.pack import verifier_pack
        self.assertEqual([str(d) for d in verifier_pack(PACK_EXEMPLE_LIVRE)], [])


# ---------------------------------------------------------------------------
# EXP001 et EXP002 : sans diagnostic, chaque fonctionnalité présente
# ---------------------------------------------------------------------------

@unittest.skipUnless(RUAMEL, RAISON)
class TestVitrinesCorrectes(unittest.TestCase):

    def test_sans_aucun_diagnostic(self):
        for archive in (EXP001, EXP002):
            with self.subTest(archive.name):
                exemple = ExempleExtrait(self, archive)
                self.assertEqual(exemple.messages(), [])
                self.assertIsNotNone(exemple.pack)

    def test_exp001_fonctionnalites(self):
        from mogen.modele import FORMES_ANNOTATION, Groupe
        document = ExempleExtrait(self, EXP001).document
        self.assertEqual(document.metadonnees.reference, "EXP001")
        self.assertEqual(document.metadonnees.type_document, "mode-operatoire")
        self.assertEqual([s.identifiant for s in document.sections],
                         ["materiel", "outillage", "epi", "prerequis", "documents-reference"])
        # Étape hors chapitre, puis trois chapitres.
        self.assertNotIsInstance(document.operatoire[0], Groupe)
        self.assertEqual([g.titre for g in document.groupes], ["Préparation", "Dépose", "Repose"])
        self.assertTrue(document.groupes[0].blocs)  # introduction de chapitre
        # Introduction avec schéma bloc.
        self.assertTrue(any(b.schema is not None for b in document.introduction))
        blocs = list(blocs_de(document))
        self.assertEqual({b.liste for b in blocs if b.liste}, {"puces", "numeros"})
        self.assertTrue(any(b.genere == "references" for b in blocs))
        self.assertEqual({b.type_bloc for b in blocs},
                         {"explication", "remarque", "attention", "danger", "schema"})
        from mogen.modele import Segment
        segments = [s for b in blocs for s in b.contenu if isinstance(s, Segment)]
        self.assertTrue(any(s.couleur for s in segments))
        styles = {style.name for s in segments for style in s.styles}
        self.assertEqual(styles, {"GRAS", "ITALIQUE", "SOULIGNE", "EXPOSANT", "INDICE"})
        references = [r for b in blocs for r in b.references]
        self.assertTrue(any(r.est_externe for r in references))
        self.assertTrue(any(not r.est_externe for r in references))
        # Figures : plusieurs dans une étape, disposition propre, retouches,
        # annotations des cinq formes, avec et sans fond.
        figures = [f for e in document.etapes for f in e.figures]
        self.assertTrue(any(len(e.figures) > 1 for e in document.etapes))
        self.assertTrue(any(e.disposition_figures == "cote" for e in document.etapes))
        self.assertTrue(any(f.rotation for f in figures))
        self.assertTrue(any(f.recadrage for f in figures))
        annotations = [a for f in figures for a in f.annotations]
        self.assertEqual({a.forme for a in annotations}, set(FORMES_ANNOTATION))
        self.assertEqual({bool(a.fond) for a in annotations if a.forme == "texte"}, {True, False})
        # Visas complets : la révision peut être diffusée.
        self.assertTrue(document.metadonnees.valeurs.get("approbateur"))

    def test_exp002_fonctionnalites(self):
        from mogen.modele import Groupe
        exemple = ExempleExtrait(self, EXP002)
        document = exemple.document
        self.assertEqual(document.metadonnees.type_document, "procedure")
        self.assertEqual(exemple.pack.structure.nom_element, "Tâche")
        self.assertEqual(document.metadonnees.revision, "02")
        self.assertTrue(document.titres_etapes_facultatifs)
        self.assertTrue(any(not e.titre for e in document.etapes))
        self.assertIsInstance(document.operatoire[0], Groupe)  # tâches en chapitres
        self.assertTrue(any(b.schema is not None for b in document.groupes[0].blocs))
        self.assertTrue(any(b.schema is not None for e in document.etapes for b in e.blocs))
        self.assertFalse(document.metadonnees.valeurs.get("approbateur"))  # visa encore vide

    def test_references_croisees_trouvees_dans_une_bibliotheque(self):
        from mogen.bibliotheque import Bibliotheque
        dossier = Path(tempfile.mkdtemp(prefix="mogen-biblio-"))
        self.addCleanup(shutil.rmtree, dossier, True)
        for archive in (EXP001, EXP002):
            shutil.copy2(archive, dossier / archive.name)
        bibliotheque = Bibliotheque(dossier)
        bibliotheque.actualiser()
        for archive in (EXP001, EXP002):
            with self.subTest(archive.name):
                document = ExempleExtrait(self, archive).document
                diagnostics = bibliotheque.controler_references_documents(
                    document, dossier / archive.name)
                self.assertEqual([str(d) for d in diagnostics], [])


@unittest.skipUnless(WORD, "python-docx / docxtpl absents")
class TestWordDesVitrines(unittest.TestCase):

    def generer(self, archive: Path):
        from docx import Document as ouvrir_docx
        from mogen.rendu_docx import generer_docx
        exemple = ExempleExtrait(self, archive)
        sortie = exemple.chemin.parent / "sortie.docx"
        generer_docx(exemple.document, exemple.pack, sortie)
        return ouvrir_docx(str(sortie))

    def test_exp001(self):
        resultat = self.generer(EXP001)
        textes = [p.text for p in resultat.paragraphs]
        self.assertIn("Mode opératoire", textes)                  # {{ libelle_type }}
        self.assertIn("1. Préparation", textes)                   # chapitre
        self.assertIn("Étape 1 – Préparer la zone de travail", textes)  # hors chapitre
        titre = next(p for p in resultat.paragraphs if p.text.startswith("Étape 4 – "))
        self.assertEqual(titre.style.name, "Heading 3")
        # 1 schéma + 4 figures (2 + 1 + 1), y compris celle de la disposition
        # « cote » (dans un tableau, que ``inline_shapes`` ne parcourt pas).
        images = resultat.element.body.xpath(".//pic:pic")
        self.assertEqual(len(images), 5)

    def test_exp002(self):
        from docx.shared import RGBColor
        resultat = self.generer(EXP002)
        textes = [p.text for p in resultat.paragraphs]
        self.assertIn("Procédure", textes)
        self.assertIn("Tâche 1.4", textes)                        # tâche sans titre
        self.assertTrue(any(t.startswith("Tâche 2.1 – ") for t in textes))
        couleurs = [r.font.color.rgb for p in resultat.paragraphs for r in p.runs
                    if r.text == "Chargé de consignation"]
        self.assertEqual(couleurs, [RGBColor(0x8E, 0x24, 0xAA)])  # couleur dans une liste


# ---------------------------------------------------------------------------
# EXP099 : vitrine du validateur
# ---------------------------------------------------------------------------

@unittest.skipUnless(RUAMEL, RAISON)
class TestVitrineDuValidateur(unittest.TestCase):

    def setUp(self):
        self.exemple = ExempleExtrait(self, EXP099)   # aucune erreur bloquante
        self.messages = [d.message for d in self.exemple.diagnostics]

    def test_beaucoup_d_erreurs_et_d_avertissements(self):
        erreurs = [d for d in self.exemple.diagnostics if d.est_erreur]
        self.assertGreaterEqual(len(erreurs), 45)
        self.assertGreaterEqual(len(self.exemple.diagnostics) - len(erreurs), 8)
        self.assertIsNone(self.exemple.pack)  # type inconnu : génération impossible

    def test_chaque_famille_de_controle(self):
        attendus = [
            "inconnu du pack « exemple »",            # type (D57)
            "métadonnée obligatoire absente",
            "date du document illisible",
            "non prévue par la structure",
            "en double dans l'historique",
            "date illisible « 2026-13-45 »",           # date inexistante (1.4.2)
            "lu comme le nombre 2",
            "ne figure pas dans l'historique",
            "référence mal formée",
            "vide dans une liste",                     # « 1 ligne vide » ou « 2 lignes vides »
            "section « materiel » en double",
            "inconnue de la structure",
            "ne contient aucun bloc",
            "n'est plus à jour",                       # liste des documents (D67)
            "exposant et indice",
            "n'est jamais fermé",
            "la partie « #etape-3 » est ignorée",
            "clé inconnue « titr »",
            "type de bloc « avertissement » inconnu",
            "bloc vide",
            "qui n'existe pas dans ce document",
            "identifiant d'étape « Etape-3 » mal formé",
            "n'a pas de titre",
            "« disposition_figures » doit valoir",
            "image introuvable",
            "format d'image non accepté",
            "hors du dossier du document",
            "« rotation » doit valoir",
            "« recadrage » doit être",
            "forme « etoile » inconnue",
            "« points » doit contenir",
            "couleur « rouge » invalide",
            "« epaisseur » doit être",
            "texte vide",
            "porte un schéma",
            "schéma vide",
            "forme « hexagone » inconnue",
            "identifiant d'élément « b » en double",
            "texte libre vide",
            "absent du schéma",
            "à lui-même",
            "liaison « b » → « note » en double",
            "« de » et « vers »",
            "« Chapitre vide » est vide",
        ]
        for attendu in attendus:
            with self.subTest(attendu):
                self.assertTrue(any(attendu in m for m in self.messages),
                                f"« {attendu} » absent des diagnostics")

    def test_messages_sans_faute_de_contraction(self):
        texte = "\n".join(self.messages)
        self.assertNotIn(" de le ", texte)
        self.assertNotIn("identifiant de étape", texte)


# ---------------------------------------------------------------------------
# Éditeur : les vitrines s'ouvrent
# ---------------------------------------------------------------------------

@unittest.skipUnless(QT, "PySide6 non installé")
class TestEditeur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.application = QApplication.instance() or QApplication([])

    def test_ouvrir_les_trois_exemples(self):
        from tests.exemples_mogen import ContexteFenetre
        contexte = ContexteFenetre(self)
        fenetre = contexte.fenetre(catalogue=catalogue_livre())
        for archive, erreurs_attendues in ((EXP001, False), (EXP002, False), (EXP099, True)):
            with self.subTest(archive.name):
                onglet = fenetre.ouvrir(contexte.copie(archive))
                self.assertIsNotNone(onglet, contexte.messages)
                erreurs = [d for d in onglet.diagnostics if d.est_erreur]
                self.assertEqual(bool(erreurs), erreurs_attendues,
                                 [str(d) for d in onglet.diagnostics])
                if not erreurs_attendues:
                    self.assertEqual([str(d) for d in onglet.diagnostics], [])


if __name__ == "__main__":
    unittest.main()
