"""
Tests des figures multiples par étape et de la disposition par étape (D58).

Couvre : modèle, lecteur (liste « figures: », ancienne forme « figure: »,
clé « disposition_figures: »), écrivain (réécriture fidèle), validateur,
édition (ajout, retrait, image collée), archive, pack (``par_rangee``),
rendu Word (rangées, disposition « côté » choisie par l'étape) et éditeur
(panneau Figures : disposition, ajout, collage, dépôt, ↑ ↓, retrait).

Les parties qui demandent ruamel.yaml, python-docx/docxtpl ou PySide6 sont
ignorées si la bibliothèque manque. Lancement : tests.bat test_figures

Les images des tests sont de petits PNG fabriqués avec la bibliothèque
standard (``png_uni``) : aucune dépendance de plus (Pillow n'est pas
nécessaire à cette étape).
"""

import datetime
import os
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from mogen import edition
from mogen.archive import chemins_figures
from mogen.modele import Document, Etape, Figure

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
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QGuiApplication, QImage, QColor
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


def png_uni(largeur: int, hauteur: int, couleur=(200, 60, 30)) -> bytes:
    """PNG d'une seule couleur (bibliothèque standard seulement)."""
    ligne = b"\x00" + bytes(couleur) * largeur          # filtre 0 + pixels RVB
    donnees = zlib.compress(ligne * hauteur)

    def morceau(nature: bytes, contenu: bytes) -> bytes:
        return (struct.pack(">I", len(contenu)) + nature + contenu
                + struct.pack(">I", zlib.crc32(nature + contenu) & 0xFFFFFFFF))

    entete = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + morceau(b"IHDR", entete) + morceau(b"IDAT", donnees)
            + morceau(b"IEND", b""))


#: Document de test : étape 1 à l'ancienne forme « figure: », étape 2 avec
#: trois figures, étape 3 à disposition « cote » choisie par l'étape.
SOURCE = """\
metadonnees:
  reference: PRO-400
  titre: Figures
  type: mode-operatoire
  revision: A
  auteur: L. Exemple
  date: 2026-11-03
historique:
  - revision: A
    date: 2026-11-03
    auteur: L. Exemple
    objet: Création
etapes:
  - id: une
    titre: Une figure
    blocs:
      - type: explication
        texte: Texte.
    figure:
      fichier: images/a.png
      titre: Figure A
  - id: trois
    titre: Trois figures
    blocs:
      - type: explication
        texte: Texte.
    figures:
      # Commentaire à conserver.
      - fichier: images/a.png
        titre: Paysage
      - fichier: images/b.png
        titre: Portrait
      - fichier: images/c.png
        titre: Carré
  - id: cote
    titre: À côté
    blocs:
      - type: explication
        texte: Texte à gauche.
    disposition_figures: cote
    figures:
      - fichier: images/b.png
        titre: B à droite
      - fichier: images/c.png
        titre: C à droite
"""


def ecrire_dossier(dossier: Path, texte: str = SOURCE) -> Path:
    """Dossier de document : document.yaml + trois images (paysage, portrait, carré)."""
    (dossier / "images").mkdir(parents=True, exist_ok=True)
    (dossier / "images" / "a.png").write_bytes(png_uni(80, 40))
    (dossier / "images" / "b.png").write_bytes(png_uni(40, 80, (30, 90, 200)))
    (dossier / "images" / "c.png").write_bytes(png_uni(50, 50, (20, 160, 60)))
    chemin = dossier / "document.yaml"
    chemin.write_text(texte, encoding="utf-8")
    return chemin


class TestModeleEtEdition(unittest.TestCase):
    """Modèle, opérations d'édition, archive : sans YAML ni Word."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_etape_sans_figure_par_defaut(self):
        etape = Etape("a")
        self.assertEqual(etape.figures, [])
        self.assertIsNone(etape.disposition_figures)

    def test_ajouter_changer_retirer(self):
        etape = Etape("a")
        edition.ajouter_figures(etape, ["images/a.png", "images/b.png"])
        self.assertEqual([f.fichier for f in etape.figures], ["images/a.png", "images/b.png"])
        self.assertEqual([f.titre for f in etape.figures], ["", ""])  # titre à saisir
        etape.figures[0].titre = "Gardé"
        edition.changer_image_figure(etape, 0, "images/c.png")
        self.assertEqual((etape.figures[0].fichier, etape.figures[0].titre),
                         ("images/c.png", "Gardé"))
        edition.deplacer(etape.figures, 0, 1)
        self.assertEqual([f.fichier for f in etape.figures], ["images/b.png", "images/c.png"])
        edition.retirer_figure(etape, 0)
        self.assertEqual([f.fichier for f in etape.figures], ["images/c.png"])

    def test_copie_neuve_detache_les_figures(self):
        etape = Etape("a", figures=[Figure("images/a.png", "A", source=7)])
        copie = edition.copie_neuve(etape)
        self.assertIsNone(copie.figures[0].source)
        self.assertEqual(etape.figures[0].source, 7)
        self.assertIsNot(copie.figures[0], etape.figures[0])

    def test_chemins_figures(self):
        document = Document(operatoire=[
            Etape("a", figures=[Figure("images/a.png"), Figure("images/b.png")]),
            Etape("b"),
            Etape("c", figures=[Figure("images/c.png"), Figure("")]),
        ])
        self.assertEqual(chemins_figures(document),
                         ["images/a.png", "images/b.png", "images/c.png"])

    def test_image_collee(self):
        instant = datetime.datetime(2026, 11, 3, 14, 25, 30)
        donnees = png_uni(10, 10)
        relatif = edition.enregistrer_image_collee(self.dossier, donnees, maintenant=instant)
        self.assertEqual(relatif, "images/capture-20261103-142530.png")
        self.assertEqual((self.dossier / relatif).read_bytes(), donnees)
        # Même image collée une seconde fois : fichier réutilisé.
        self.assertEqual(edition.enregistrer_image_collee(self.dossier, donnees,
                                                          maintenant=instant), relatif)
        # Autre image, même seconde : suffixe.
        autre = edition.enregistrer_image_collee(self.dossier, png_uni(12, 10),
                                                 maintenant=instant)
        self.assertEqual(autre, "images/capture-20261103-142530-2.png")


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestLectureEcriture(unittest.TestCase):
    """Lecteur, écrivain et validateur."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.chemin = ecrire_dossier(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def lire(self, texte: str | None = None):
        from mogen.lecteur import lire_fichier, lire_texte
        return lire_texte(texte, "document.yaml") if texte is not None \
            else lire_fichier(self.chemin)

    def test_lecture(self):
        resultat = self.lire()
        self.assertFalse(resultat.diagnostics, resultat.diagnostics)
        une, trois, cote = resultat.document.etapes
        self.assertEqual([f.titre for f in une.figures], ["Figure A"])
        self.assertEqual([f.titre for f in trois.figures], ["Paysage", "Portrait", "Carré"])
        self.assertEqual([une.disposition_figures, trois.disposition_figures,
                          cote.disposition_figures], [None, None, "cote"])
        self.assertEqual(trois.figures[1].position.ligne,
                         SOURCE.splitlines().index("      - fichier: images/b.png") + 1)

    def test_validation_sans_erreur(self):
        from mogen.validateur import verifier_fichier
        self.assertFalse(verifier_fichier(self.chemin).diagnostics.erreurs)

    def test_disposition_inconnue(self):
        texte = SOURCE.replace("disposition_figures: cote", "disposition_figures: gauche")
        resultat = self.lire(texte)
        self.assertEqual(len(resultat.diagnostics.erreurs), 1)
        self.assertIn("disposition_figures", resultat.diagnostics.erreurs[0].message)
        self.assertIsNone(resultat.document.etapes[2].disposition_figures)

    def test_figure_et_figures_a_la_fois(self):
        texte = SOURCE.replace("""    figure:
      fichier: images/a.png
      titre: Figure A
""", """    figure:
      fichier: images/a.png
      titre: Figure A
    figures:
      - fichier: images/b.png
        titre: B
""")
        resultat = self.lire(texte)
        self.assertIn("à la fois", resultat.diagnostics.erreurs[0].message)
        # Rien n'est perdu : « figure: » d'abord, puis la liste.
        self.assertEqual([f.titre for f in resultat.document.etapes[0].figures],
                         ["Figure A", "B"])

    def test_messages_du_validateur_numerotes(self):
        from mogen.validateur import valider
        document = self.lire().document
        document.etapes[1].figures[1].titre = ""
        document.etapes[0].figures[0].titre = ""
        messages = [d.message for d in valider(document).erreurs]
        self.assertIn("la figure 2 de l'étape 2 n'a pas de titre.", messages)
        # Étape à une seule figure : message d'avant D58.
        self.assertIn("la figure de l'étape 1 n'a pas de titre.", messages)

    def test_fichier_inchange(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire()
        self.assertEqual(texte_yaml(resultat.document, resultat.source), SOURCE)

    def test_ancienne_forme_gardee_pour_une_figure(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire()
        resultat.document.etapes[0].figures[0].titre = "Titre modifié"
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("    figure:\n      fichier: images/a.png\n      titre: Titre modifié\n",
                      texte)
        self.assertEqual(texte.count("    figures:\n"), 2)  # étapes 2 et 3 seulement

    def test_passage_a_la_liste(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire()
        edition.ajouter_figures(resultat.document.etapes[0], ["images/b.png"])
        resultat.document.etapes[0].figures[1].titre = "Deuxième"
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("""    figures:
      - fichier: images/a.png
        titre: Figure A
      - fichier: images/b.png
        titre: Deuxième
  - id: trois""", texte)
        self.assertNotIn("    figure:\n", texte)
        relu = self.lire(texte)
        self.assertFalse(relu.diagnostics)
        self.assertEqual([f.titre for f in relu.document.etapes[0].figures],
                         ["Figure A", "Deuxième"])

    def test_reordonner_garde_les_commentaires(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire()
        figures = resultat.document.etapes[1].figures
        edition.deplacer(figures, 2, 0)
        texte = texte_yaml(resultat.document, resultat.source)
        relu = self.lire(texte).document
        self.assertEqual([f.titre for f in relu.etapes[1].figures],
                         ["Carré", "Paysage", "Portrait"])
        self.assertIn("# Commentaire à conserver.", texte)

    def test_tout_retirer_et_disposition(self):
        from mogen.ecrivain import texte_yaml
        resultat = self.lire()
        document = resultat.document
        document.etapes[0].figures.clear()
        document.etapes[1].figures.clear()
        document.etapes[1].disposition_figures = "dessous"
        document.etapes[2].disposition_figures = None
        texte = texte_yaml(document, resultat.source)
        self.assertNotIn("figure:", texte)
        self.assertEqual(texte.count("    figures:\n"), 1)       # étape 3 seulement
        self.assertEqual(texte.count("disposition_figures:"), 1)
        self.assertIn("    disposition_figures: dessous\n", texte)
        relu = self.lire(texte).document
        self.assertEqual([e.disposition_figures for e in relu.etapes], [None, "dessous", None])

    def test_nouveau_document(self):
        from mogen.ecrivain import nouvelle_source, texte_yaml
        document = Document(operatoire=[Etape("a", "A", disposition_figures="cote",
                                              figures=[Figure("images/a.png", "A")])])
        texte = texte_yaml(document, nouvelle_source())
        self.assertIn("""  - id: a
    titre: A
    disposition_figures: cote
    figures:
      - fichier: images/a.png
        titre: A
""", texte)


@unittest.skipUnless(RUAMEL, "ruamel.yaml non installé")
class TestPack(unittest.TestCase):
    """Réglage ``rendu.figure.par_rangee``."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier_pack = Path(self._tmp.name) / "pack"
        shutil.copytree(PACK_EXEMPLE, self.dossier_pack)

    def tearDown(self):
        self._tmp.cleanup()

    def regler(self, ligne: str) -> None:
        chemin = self.dossier_pack / "structure.yaml"
        texte = chemin.read_text(encoding="utf-8")
        self.assertIn("    par_rangee: 2\n", texte)
        chemin.write_text(texte.replace("    par_rangee: 2\n", ligne), encoding="utf-8")

    def test_valeur_par_defaut_et_lue(self):
        from mogen.pack import ParametresFigure, charger_pack
        self.assertEqual(ParametresFigure().par_rangee, 2)
        self.regler("    par_rangee: 3\n")
        self.assertEqual(charger_pack(self.dossier_pack).rendu.figure.par_rangee, 3)

    def test_valeur_refusee(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import charger_pack
        for valeur in ("0", "5", "1.5", "deux"):
            with self.subTest(valeur=valeur):
                self.regler(f"    par_rangee: {valeur}\n")
                with self.assertRaises(ErreurConfiguration) as contexte:
                    charger_pack(self.dossier_pack)
                self.assertIn("par_rangee", str(contexte.exception.diagnostics))
                shutil.rmtree(self.dossier_pack)
                shutil.copytree(PACK_EXEMPLE, self.dossier_pack)


@unittest.skipUnless(WORD, "python-docx / docxtpl non installés")
class TestRenduWord(unittest.TestCase):
    """Rangées de figures, disposition « côté » de l'étape, numérotation."""

    @classmethod
    def setUpClass(cls):
        from docx import Document as ouvrir_docx

        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        cls._tmp = tempfile.TemporaryDirectory()
        cls.racine = Path(cls._tmp.name)
        source = ecrire_dossier(cls.racine / "doc")
        cls.sortie = cls.racine / "figures.docx"
        generer_fichier(source, charger_pack(PACK_EXEMPLE), cls.sortie)
        cls.docx = ouvrir_docx(str(cls.sortie))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @staticmethod
    def images(element) -> list[tuple[int, int]]:
        """Tailles (EMU) des images d'un élément XML, dans l'ordre."""
        from docx.oxml.ns import qn
        return [(int(e.get("cx")), int(e.get("cy"))) for e in element.iter(qn("wp:extent"))]

    def test_legendes_numerotees_dans_l_ordre(self):
        from docx.oxml.ns import qn
        corps = self.docx.element.body
        valeurs = []
        for champ in corps.iter(qn("w:instrText")):
            if champ.text.strip().startswith("SEQ"):
                valeurs.append(champ)
        self.assertEqual(len(valeurs), 6)  # 1 + 3 + 2 figures
        texte = "\n".join(p.text for p in self.docx.paragraphs) + "\n" + "\n".join(
            c.text for t in self.docx.tables for r in t.rows for c in r.cells)
        for attendu in ("Figure 1 – Figure A", "Figure 2 – Paysage", "Figure 3 – Portrait",
                        "Figure 4 – Carré", "Figure 5 – B à droite", "Figure 6 – C à droite"):
            self.assertIn(attendu, texte)

    def test_figure_seule_hors_tableau(self):
        legende = next(p for p in self.docx.paragraphs if p.text.endswith("Figure A"))
        precedent = legende._p.getprevious()
        self.assertEqual(len(self.images(precedent)), 1)  # image dans le paragraphe d'avant

    def test_rangees(self):
        from docx.oxml.ns import qn
        rangees = [t for t in self.docx.tables
                   if any("Paysage" in c.text or "Carré" in c.text for c in t.rows[0].cells)]
        self.assertEqual([len(t.columns) for t in rangees], [2, 1])  # par_rangee: 2
        premiere, seconde = rangees
        # Tableaux centrés, sans bordure, ligne non sécable.
        for tableau in rangees:
            self.assertEqual(tableau._tbl.tblPr.find(qn("w:jc")).get(qn("w:val")), "center")
            self.assertIsNotNone(tableau.rows[0]._tr.trPr.find(qn("w:cantSplit")))
        # Même hauteur dans la rangée (paysage 2:1 et portrait 1:2).
        (l1, h1), (l2, h2) = self.images(premiere._tbl)
        self.assertEqual(h1, h2)
        self.assertAlmostEqual(l1 / h1, 2.0, places=2)
        self.assertAlmostEqual(l2 / h2, 0.5, places=2)
        # Paragraphe entre deux rangées (Word fusionnerait deux tableaux collés).
        self.assertEqual(premiere._tbl.getnext().tag, qn("w:p"))

    def test_disposition_cote_choisie_par_l_etape(self):
        tableau = next(t for t in self.docx.tables if "Texte à gauche" in t.rows[0].cells[0].text)
        gauche, droite = tableau.rows[0].cells
        self.assertIn("B à droite", droite.text)
        self.assertIn("C à droite", droite.text)
        self.assertEqual(len(self.images(droite._tc)), 2)  # empilées

    def test_pack_cote_etape_dessous(self):
        """Le pack dit « cote » ; une étape peut revenir à « dessous »."""
        from docx import Document as ouvrir_docx

        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        dossier_pack = self.racine / "pack-cote"
        shutil.copytree(PACK_EXEMPLE, dossier_pack)
        structure = dossier_pack / "structure.yaml"
        structure.write_text(structure.read_text(encoding="utf-8").replace(
            "disposition: dessous", "disposition: cote"), encoding="utf-8")
        texte = SOURCE.replace("    figures:\n      # Commentaire",
                               "    disposition_figures: dessous\n    figures:\n      # Commentaire")
        source = ecrire_dossier(self.racine / "doc-cote", texte)
        sortie = self.racine / "cote.docx"
        generer_fichier(source, charger_pack(dossier_pack), sortie)
        resultat = ouvrir_docx(str(sortie))
        # Étape 1 (pack : côté) : tableau texte | figure.
        self.assertTrue(any("Figure A" in t.rows[0].cells[-1].text and len(t.columns) == 2
                            and "Texte." in t.rows[0].cells[0].text for t in resultat.tables))
        # Étape 2 (dessous) : rangées de figures, sans texte dans les tableaux.
        rangees = [t for t in resultat.tables if "Paysage" in t.rows[0].cells[0].text]
        self.assertEqual(len(rangees), 1)
        self.assertNotIn("Texte.", rangees[0].rows[0].cells[0].text)

    def test_image_illisible(self):
        from mogen.erreurs import ErreurSaisie
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_fichier
        dossier = self.racine / "doc-abime"
        source = ecrire_dossier(dossier)
        (dossier / "images" / "c.png").write_bytes(b"pas une image")
        with self.assertRaises(ErreurSaisie) as contexte:
            generer_fichier(source, charger_pack(PACK_EXEMPLE), self.racine / "abime.docx")
        self.assertIn("image illisible « images/c.png »", str(contexte.exception))


@unittest.skipUnless(QT, "PySide6 non installé")
class TestEditeur(unittest.TestCase):
    """Panneau « Figures » de l'éditeur."""

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        from tests.exemples_mogen import ContexteFenetre, creer_archive_depuis_texte
        self.contexte = ContexteFenetre(self)
        self.archive = creer_archive_depuis_texte(
            self.contexte.dossier / "PRO-400.mogen", SOURCE,
            {"images/a.png": png_uni(80, 40), "images/b.png": png_uni(40, 80, (30, 90, 200)),
             "images/c.png": png_uni(50, 50, (20, 160, 60))})
        from mogen.pack import CataloguePacks
        # Catalogue des packs livrés : la liste « Disposition » affiche celle du pack.
        self.fenetre = self.contexte.fenetre(
            catalogue=CataloguePacks(DOSSIER_PACKS_TEST, "exemple"))
        self.onglet = self.fenetre.ouvrir(self.archive)
        self.assertIsNotNone(self.onglet, self.contexte.messages)

    def panneau(self, indice: int = 1):
        self.onglet.selectionner(("etape", indice))
        return self.onglet._panneau_element.panneau_figures

    def figures(self, indice: int = 1) -> list[str]:
        return [f.fichier for f in self.onglet.document.etapes[indice].figures]

    def test_cartes_et_disposition(self):
        panneau = self.panneau()
        self.assertEqual(len(panneau.cartes), 3)
        self.assertEqual(panneau.choix_disposition.currentText(), "Selon le pack (sous le texte)")
        self.assertEqual(self.panneau(2).choix_disposition.currentText(), "À côté du texte")
        panneau = self.panneau()
        panneau.choix_disposition.setCurrentIndex(2)
        panneau.choix_disposition.activated.emit(2)
        self.assertEqual(self.onglet.document.etapes[1].disposition_figures, "cote")
        self.onglet.annuler()
        self.assertIsNone(self.onglet.document.etapes[1].disposition_figures)

    def test_monter_retirer_titre(self):
        panneau = self.panneau()
        panneau.cartes[2]._deplacer(-1)
        self.assertEqual(self.figures(), ["images/a.png", "images/c.png", "images/b.png"])
        panneau = self.panneau()
        panneau.cartes[0]._retirer()
        self.assertEqual(self.figures(), ["images/c.png", "images/b.png"])
        panneau = self.panneau()
        panneau.cartes[1].champ_titre.textEdited.emit("Nouveau titre")
        self.assertEqual(self.onglet.document.etapes[1].figures[1].titre, "Nouveau titre")

    def test_coller_une_capture(self):
        image = QImage(30, 20, QImage.Format.Format_RGB32)
        image.fill(QColor("orange"))
        QGuiApplication.clipboard().setImage(image)
        self.assertTrue(self.panneau(0).coller())
        figures = self.figures(0)
        self.assertEqual(len(figures), 2)
        self.assertRegex(figures[1], r"^images/capture-\d{8}-\d{6}\.png$")
        self.assertTrue((self.onglet.document.dossier / figures[1]).is_file())
        # Le curseur va dans le titre de la nouvelle figure.
        self.application.processEvents()
        carte = self.onglet._panneau_element.panneau_figures.cartes[-1]
        self.assertEqual(carte.champ_titre.text(), "")
        # Enregistrée dans l'archive (image utilisée).
        self.onglet._panneau_element.panneau_figures.cartes[-1].champ_titre.textEdited.emit("Capture")
        self.assertTrue(self.onglet.enregistrer())
        import zipfile
        with zipfile.ZipFile(self.archive) as archive:
            self.assertIn(figures[1], archive.namelist())

    def test_presse_papiers_sans_image(self):
        QGuiApplication.clipboard().setText("du texte")
        self.assertFalse(self.panneau(0).coller())
        self.assertEqual(len(self.figures(0)), 1)
        self.assertTrue(any("ne contient pas d'image" in m for m in self.contexte.messages))

    def test_deposer_des_fichiers(self):
        ailleurs = self.contexte.dossier / "ailleurs"
        ailleurs.mkdir()
        (ailleurs / "photo.png").write_bytes(png_uni(20, 20))
        (ailleurs / "notes.txt").write_text("x", encoding="utf-8")
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(ailleurs / "photo.png")),
                      QUrl.fromLocalFile(str(ailleurs / "notes.txt"))])
        self.assertTrue(self.panneau(0).ajouter_depuis_mime(mime, "Dépôt"))
        self.assertEqual(self.figures(0), ["images/a.png", "images/photo.png"])
        self.assertTrue(any("notes.txt" in m for m in self.contexte.messages))
        # Un seul pas d'annulation.
        self.onglet.annuler()
        self.assertEqual(self.figures(0), ["images/a.png"])


if __name__ == "__main__":
    unittest.main()
