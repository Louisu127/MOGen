"""
Tests de mogen/rendu_docx.py — génération du document Word.

Le document produit est relu avec python-docx : on vérifie le contenu, les
styles appliqués, les champs Word (renvois, légendes) et les signets, pas
l'apparence (qui dépend du modèle Word).

Nécessite python-docx, docxtpl et ruamel.yaml, sinon ignorés.
Lancement : tests.bat test_rendu_docx
"""

import datetime
import shutil
import tempfile
import unittest
from pathlib import Path

try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    import ruamel.yaml  # noqa: F401
    DISPONIBLE = True
except ImportError:
    DISPONIBLE = False

RAISON = "python-docx, docxtpl ou ruamel.yaml absent : lancez installer_dependances.bat"

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"
#: ``document.yaml`` des exemples ``.mogen``, extraits dans un dossier
#: temporaire (le rendu travaille sur un dossier, D42).
from tests.exemples_mogen import EXEMPLE_CORRECT, EXEMPLE_FAUTIF  # noqa: E402

if DISPONIBLE:
    from docx import Document as ouvrir_docx
    from docx.oxml.ns import qn
    from docx.shared import Cm

    from mogen.erreurs import ErreurSaisie
    from mogen.lecteur import lire_fichier
    from mogen.pack import charger_pack
    from mogen.rendu_docx import (
        MARQUEUR_CORPS,
        chemin_sortie_par_defaut,
        generer_docx,
        generer_fichier,
        verifier_modele,
    )


def texte_complet(document_docx) -> str:
    """Tout le texte du corps (paragraphes et tableaux), une ligne par paragraphe."""
    return "\n".join("".join(t.text or "" for t in p.iter(qn("w:t")))
                     for p in document_docx.element.body.iter(qn("w:p")))


def codes_de_champs(document_docx) -> list[str]:
    """Codes des champs Word du corps (« REF … », « SEQ … », « TOC … »)."""
    return [t.text.strip() for t in document_docx.element.body.iter(qn("w:instrText"))]


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestGenerationExemple(unittest.TestCase):
    """PRO-012 rendu avec le pack d'exemple."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.sortie = Path(cls._tmp.name) / "PRO-012_B.docx"
        cls.pack = charger_pack(PACK_EXEMPLE)
        cls.chemin, cls.diagnostics = generer_fichier(EXEMPLE_CORRECT, cls.pack, cls.sortie)
        cls.docx = ouvrir_docx(str(cls.sortie))
        cls.paragraphes = cls.docx.paragraphs

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def paragraphe(self, debut: str):
        for paragraphe in self.paragraphes:
            if paragraphe.text.startswith(debut):
                return paragraphe
        self.fail(f"paragraphe « {debut}… » introuvable")

    def test_fichier_et_diagnostics(self):
        self.assertEqual(self.chemin, self.sortie)
        self.assertEqual(list(self.diagnostics), [])
        self.assertFalse(list(Path(self._tmp.name).glob(".~mogen-*")))  # pas de temporaire

    def test_champs_remplis(self):
        texte = texte_complet(self.docx)
        self.assertNotIn("{{", texte)
        self.assertNotIn("{%", texte)
        self.assertNotIn(MARQUEUR_CORPS, texte)
        self.assertIn("Démontage du carter de transmission", texte)
        self.assertIn("M. Contrôle", texte)        # vérificateur (cartouche)
        self.assertIn("27/10/2026", texte)         # date au format du pack
        entete = "".join(t.text or "" for t in
                         self.docx.sections[0].header._element.iter(qn("w:t")))
        self.assertIn("PRO-012 – Démontage du carter de transmission", entete)
        self.assertIn("Rév. B", entete)

    def test_historique(self):
        tableau = self.docx.tables[1]
        lignes = [[c.text for c in ligne.cells] for ligne in tableau.rows]
        self.assertEqual(lignes[1:], [["A", "02/03/2026", "L. Exemple", "Création"],
                                      ["B", "27/10/2026", "L. Exemple", "Ajout de la consignation"]])

    def test_sections_et_titres(self):
        self.assertEqual(self.paragraphe("Matériel nécessaire").style.name, "Heading 1")
        self.assertEqual(self.paragraphe("Mode opératoire").style.name, "Heading 1")
        titre = self.paragraphe("Étape 2 – Démonter le carter")
        self.assertEqual(titre.style.name, "Heading 2")
        signets = [s.get(qn("w:name")) for s in titre._p.iter(qn("w:bookmarkStart"))]
        self.assertEqual(signets, ["_MOGen_demontage_carter"])

    def test_blocs_styles_et_prefixes(self):
        danger = self.paragraphe("DANGER : ")
        self.assertEqual(danger.style.name, "MOGen Danger")
        self.assertTrue(danger.runs[0].bold)
        self.assertEqual(self.paragraphe("Clé dynamométrique").style.name, "MOGen Explication")
        explication = self.paragraphe("Desserrer les ")
        gras = [r.text for r in explication.runs if r.bold]
        self.assertIn("4 vis M8", gras)

    def test_exposant_et_retour_a_la_ligne(self):
        remarque = self.paragraphe("Remarque : Surface")
        self.assertIn("2", [r.text for r in remarque.runs if r.font.superscript])
        self.assertEqual(len(list(remarque._p.iter(qn("w:br")))), 1)

    def test_renvoi_vers_une_etape(self):
        self.assertIn("REF _MOGen_consignation \\h", codes_de_champs(self.docx))
        # Valeur déjà calculée : juste même sans mise à jour des champs.
        self.assertIn("voir étape 1.", self.paragraphe("Desserrer les ").text)

    def test_figure_et_legende(self):
        images = self.docx.inline_shapes
        self.assertEqual(len(images), 1)
        # 80 % de la largeur de texte (17 cm ; Word stocke les dimensions de page
        # en vingtièmes de point, d'où une tolérance de 0,1 %).
        self.assertAlmostEqual(images[0].width / (Cm(17) * 0.8), 1, delta=0.001)
        legende = self.paragraphe("Figure 1 – Carter vu de face")
        self.assertEqual(legende.style.name, "Caption")
        self.assertIn("SEQ Figure \\* ARABIC", codes_de_champs(self.docx))

    def test_mise_a_jour_des_champs_demandee(self):
        reglages = self.docx.settings.element
        mise_a_jour = reglages.find(qn("w:updateFields"))
        self.assertIsNotNone(mise_a_jour)
        # Ordre du schéma OOXML : avant <w:compat> (sinon Word refuse le fichier).
        enfants = [e.tag for e in reglages]
        compat = reglages.find(qn("w:compat"))
        if compat is not None:
            self.assertLess(enfants.index(mise_a_jour.tag), enfants.index(compat.tag))


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestVariantes(unittest.TestCase):
    """Disposition « côté », erreurs bloquantes, modèle incomplet."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        self.dossier_pack = self.racine / "pack"
        shutil.copytree(PACK_EXEMPLE, self.dossier_pack)

    def tearDown(self):
        self._tmp.cleanup()

    def modifier_structure(self, ancien: str, nouveau: str) -> None:
        chemin = self.dossier_pack / "structure.yaml"
        texte = chemin.read_text(encoding="utf-8")
        self.assertIn(ancien, texte)
        chemin.write_text(texte.replace(ancien, nouveau), encoding="utf-8")

    def modifier_modele(self, fonction) -> None:
        chemin = self.dossier_pack / "modele.docx"
        modele = ouvrir_docx(str(chemin))
        fonction(modele)
        modele.save(str(chemin))

    def paragraphe_corps(self, modele):
        return next(p for p in modele.paragraphs if p.text == "{{ corps }}")

    def test_disposition_cote(self):
        self.modifier_structure("disposition: dessous", "disposition: cote")
        sortie = self.racine / "cote.docx"
        generer_fichier(EXEMPLE_CORRECT, charger_pack(self.dossier_pack), sortie)
        resultat = ouvrir_docx(str(sortie))
        tableau = resultat.tables[-1]  # dernier tableau : celui de l'étape 2
        gauche, droite = tableau.rows[0].cells
        self.assertIn("Desserrer les 4 vis M8", gauche.text)
        self.assertIn("Figure 1 – Carter vu de face", droite.text)
        self.assertEqual(len(droite._tc.findall(f".//{qn('w:drawing')}")), 1)
        bordures = tableau._tbl.tblPr.find(qn("w:tblBorders"))
        self.assertEqual({b.get(qn("w:val")) for b in bordures}, {"nil"})

    def test_document_avec_erreurs_refuse(self):
        with self.assertRaises(ErreurSaisie) as contexte:
            generer_fichier(EXEMPLE_FAUTIF, charger_pack(self.dossier_pack),
                            self.racine / "x.docx")
        self.assertEqual(len(contexte.exception.diagnostics.erreurs), 18)
        self.assertFalse((self.racine / "x.docx").exists())

    def test_style_manquant(self):
        self.modifier_structure("style: MOGen Danger", "style: MOGen Péril")
        messages = [d.message for d in verifier_modele(charger_pack(self.dossier_pack))]
        self.assertEqual(len(messages), 1)
        self.assertIn("style « MOGen Péril » (bloc « danger ») absent", messages[0])

    def test_corps_absent(self):
        self.modifier_modele(lambda m: setattr(self.paragraphe_corps(m), "text", "rien"))
        messages = [d.message for d in verifier_modele(charger_pack(self.dossier_pack))]
        self.assertTrue(any("{{ corps }} absent" in m for m in messages), messages)

    def test_corps_pas_seul(self):
        self.modifier_modele(lambda m: setattr(self.paragraphe_corps(m), "text",
                                               "Voici : {{ corps }}"))
        messages = [d.message for d in verifier_modele(charger_pack(self.dossier_pack))]
        self.assertEqual(messages, ["le repère {{ corps }} doit être seul dans son paragraphe "
                                    "(aucun autre texte sur la même ligne)."])

    def test_variable_inconnue_avertie(self):
        self.modifier_modele(lambda m: m.add_paragraph("Site : {{ usine }}"))
        diagnostics = verifier_modele(charger_pack(self.dossier_pack))
        self.assertFalse(diagnostics.contient_erreurs)
        self.assertIn("{{ usine }}", diagnostics.avertissements[0].message)

    def test_caracteres_speciaux_et_document_modifie(self):
        """Titre avec « & » et « < » (échappés pour Word), document modifié en mémoire."""
        document = lire_fichier(EXEMPLE_CORRECT).document
        document.metadonnees.valeurs["titre"] = "Carter & joints <A>"
        document.etapes[1].titre = "Démonter & nettoyer"
        sortie = self.racine / "special.docx"
        generer_docx(document, charger_pack(self.dossier_pack), sortie,
                     date_generation=datetime.date(2026, 10, 27))
        texte = texte_complet(ouvrir_docx(str(sortie)))
        self.assertIn("Carter & joints <A>", texte)
        self.assertIn("Étape 2 – Démonter & nettoyer", texte)

    def test_nom_de_sortie_par_defaut(self):
        document = lire_fichier(EXEMPLE_CORRECT).document
        self.assertEqual(chemin_sortie_par_defaut(document),
                         EXEMPLE_CORRECT.parent / "PRO-012_B.docx")
        document.metadonnees.valeurs["reference"] = "PRO/12:a"
        self.assertEqual(chemin_sortie_par_defaut(document).name, "PRO-12-a_B.docx")


if __name__ == "__main__":
    unittest.main()
