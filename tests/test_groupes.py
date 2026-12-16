"""
Tests des groupes de la partie opératoire (chapitres…, D37) : modèle,
fichier, structure du pack, validateur, opérations d'édition, rendu Word et
éditeur.

Les parties qui demandent ruamel.yaml, python-docx/docxtpl ou PySide6 sont
ignorées si la bibliothèque manque. Lancement : tests.bat test_groupes
"""

import os
import shutil
import tempfile
import textwrap
import unittest
from pathlib import Path

from mogen import edition
from mogen.modele import Bloc, Document, Etape, Groupe, Segment
from mogen.structure import STRUCTURE_PAR_DEFAUT, DefinitionNiveau
from mogen.validateur import valider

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
#: Exemple PRO-012 : ``document.yaml`` extrait (cœur, D42) ; l'éditeur ouvre
#: une archive construite à partir de lui (D41).
from tests.exemples_mogen import (  # noqa: E402
    EXEMPLE_CORRECT,
    ContexteFenetre,
    creer_archive_depuis_texte,
)

#: Partie « operatoire » ajoutée au structure.yaml du pack d'exemple.
OPERATOIRE_CHAPITRES = """
operatoire:
  niveaux:
    - nom: Chapitre
      format_titre: "{numero}. {titre}"
      style_titre: Titre 2
  etapes_hors_groupe: false
  numerotation: par_niveau
"""


def etape(identifiant: str) -> Etape:
    """Étape minimale valide."""
    return Etape(identifiant, identifiant.capitalize(), [Bloc("explication", [Segment("x")])])


def document_chapitres() -> Document:
    """a | Chapitre « Prep » : b, sous-chapitre « S » : c, d | Chapitre « Dep » : e."""
    return Document(operatoire=[
        etape("a"), Groupe(1, "Prep"), etape("b"), Groupe(2, "S"), etape("c"), etape("d"),
        Groupe(1, "Dep"), etape("e")])


def structure_chapitres(niveaux=("Chapitre",), hors_groupe=False, numerotation="continue"):
    """Règles par défaut + niveaux de groupes."""
    from dataclasses import replace
    return replace(STRUCTURE_PAR_DEFAUT, niveaux=tuple(DefinitionNiveau(n) for n in niveaux),
                   etapes_hors_groupe=hors_groupe, numerotation=numerotation)


def pack_chapitres(racine: Path) -> Path:
    """Copie du pack d'exemple avec des chapitres (numérotation 1.1, 1.2…)."""
    dossier = racine / "packs" / "chapitres"
    shutil.copytree(PACK_EXEMPLE, dossier)
    structure = dossier / "structure.yaml"
    texte = structure.read_text(encoding="utf-8").replace(
        "  style_titre_etape: Titre 2\n", "  style_titre_etape: Titre 3\n")
    structure.write_text(texte + OPERATOIRE_CHAPITRES, encoding="utf-8")
    return dossier


# ---------------------------------------------------------------------------
# Modèle
# ---------------------------------------------------------------------------

class TestModele(unittest.TestCase):

    def test_vues_et_arbre(self):
        document = document_chapitres()
        self.assertEqual([e.identifiant for e in document.etapes], list("abcde"))
        self.assertEqual([g.titre for g in document.groupes], ["Prep", "S", "Dep"])
        self.assertIsInstance(document.etapes, tuple)  # vue en lecture seule
        arbre = document.arbre_operatoire()
        self.assertEqual([type(n.element).__name__ for n in arbre], ["Etape", "Groupe", "Groupe"])
        prep = arbre[1]
        self.assertEqual([getattr(n.element, "identifiant", None) or n.element.titre
                          for n in prep.enfants], ["b", "S"])
        self.assertEqual(len(prep.enfants[1].enfants), 2)

    def test_etendue_et_parents(self):
        document = document_chapitres()
        prep, sous, dep = document.groupes
        self.assertEqual(document.etendue_groupe(prep), (1, 6))
        self.assertEqual(document.etendue_groupe(sous), (3, 6))
        self.assertEqual(document.etendue_groupe(dep), (6, 8))
        self.assertEqual(document.groupes_parents(document.etapes[2]), [prep, sous])
        self.assertEqual(document.groupes_parents(document.etapes[0]), [])
        self.assertEqual(document.groupes_parents(sous), [prep])

    def test_numerotations(self):
        document = document_chapitres()

        def libelles(mode):
            numeros = document.numeros(mode)
            return [numeros[id(e)] for e in document.operatoire]

        self.assertEqual(libelles("continue"), ["1", "1", "2", "1.1", "3", "4", "2", "5"])
        self.assertEqual(libelles("par_niveau"),
                         ["1", "1", "1.1", "1.1", "1.1.1", "1.1.2", "2", "2.1"])

    def test_document_sans_groupe_inchange(self):
        document = Document(operatoire=[etape("a"), etape("b")])
        self.assertEqual(document.numeros("par_niveau"),
                         {id(document.etapes[0]): "1", id(document.etapes[1]): "2"})


# ---------------------------------------------------------------------------
# Opérations d'édition
# ---------------------------------------------------------------------------

class TestEdition(unittest.TestCase):

    def ordre(self, document):
        return [getattr(e, "identifiant", None) or f"[{e.titre}]" for e in document.operatoire]

    def test_nouveau_groupe_devant_une_etape(self):
        document = Document(operatoire=[etape("a"), etape("b"), etape("c")])
        edition.nouveau_groupe(document, 1, document.etapes[1], "Dépose")
        self.assertEqual(self.ordre(document), ["a", "[Dépose]", "b", "c"])

    def test_nouvelle_etape_reste_dans_le_groupe(self):
        document = document_chapitres()
        rang = edition.nouvelle_etape(document, 1, "Nouvelle")  # après « a »
        self.assertEqual(self.ordre(document)[:2], ["a", "nouvelle"])
        self.assertEqual(rang, 1)
        rang = edition.nouvelle_etape(document, 3, "Après b")   # après « b », dans Prep
        self.assertEqual(self.ordre(document)[3:5], ["b", "apres-b"])

    def test_decaler_etape_change_de_groupe(self):
        document = document_chapitres()
        rang = edition.decaler_etape(document, 4, -1)  # « e » monte au-dessus de « Dep »
        self.assertEqual(rang, 4)
        self.assertEqual(self.ordre(document)[-2:], ["e", "[Dep]"])
        self.assertEqual(document.groupes_parents(document.etapes[4])[-1].titre, "S")

    def test_deplacer_groupe_avec_contenu(self):
        document = document_chapitres()
        prep = document.groupes[0]
        self.assertTrue(edition.decaler_groupe(document, document.groupes[2], -1))
        self.assertEqual(self.ordre(document), ["a", "[Dep]", "e", "[Prep]", "b", "[S]", "c", "d"])
        # Pas de voisin de même niveau plus haut : rien ne change.
        self.assertFalse(edition.decaler_groupe(document, document.groupes[0], -1))
        # Déposé dans son propre contenu : refusé.
        debut, fin = document.etendue_groupe(prep)
        self.assertFalse(edition.deplacer_element(document, prep, debut + 2))

    def test_supprimer_groupe(self):
        document = document_chapitres()
        edition.supprimer_groupe(document, document.groupes[1], avec_contenu=False)
        self.assertEqual(self.ordre(document), ["a", "[Prep]", "b", "c", "d", "[Dep]", "e"])
        edition.supprimer_groupe(document, document.groupes[0], avec_contenu=True)
        self.assertEqual(self.ordre(document), ["a", "[Dep]", "e"])

    def test_references_dans_un_groupe_renommees(self):
        from mogen.modele import Reference
        document = document_chapitres()
        document.groupes[0].blocs.append(Bloc("explication", [Reference("e")]))
        self.assertEqual(edition.references_vers(document, "e"), 1)
        edition.renommer_etape(document, 4, "fin")
        self.assertEqual(document.groupes[0].blocs[0].contenu, [Reference("fin")])


# ---------------------------------------------------------------------------
# Validateur
# ---------------------------------------------------------------------------

class TestValidateur(unittest.TestCase):

    def messages(self, document, structure):
        return [d.message for d in valider(document, structure)
                if "métadonnée" not in d.message and "historique" not in d.message
                and "révision" not in d.message]

    def test_pack_sans_niveaux(self):
        messages = self.messages(document_chapitres(), STRUCTURE_PAR_DEFAUT)
        self.assertEqual(sum("ne prévoit pas de groupes" in m for m in messages), 3)

    def test_etapes_hors_groupe(self):
        structure = structure_chapitres(("Partie", "Chapitre"))
        messages = self.messages(document_chapitres(), structure)
        # « a » hors de tout groupe, « b » dans une partie mais hors chapitre,
        # « e » idem : 3 étapes à ranger.
        self.assertEqual(sum("hors chapitre" in m for m in messages), 3, messages)
        permis = structure_chapitres(("Partie", "Chapitre"), hors_groupe=True)
        self.assertFalse(any("hors" in m for m in self.messages(document_chapitres(), permis)))

    def test_niveau_non_prevu_titre_vide_groupe_vide(self):
        document = document_chapitres()
        document.groupes[2].titre = ""
        document.operatoire.append(Groupe(1, "Vide"))
        messages = self.messages(document, structure_chapitres(hors_groupe=True))
        self.assertTrue(any("niveau 2" in m and "ne prévoit que 1" in m for m in messages))
        self.assertTrue(any("Chapitre 2 n'a pas de titre" in m for m in messages))
        self.assertTrue(any("« Vide » est vide" in m for m in messages))

    def test_numerotation_ambigue(self):
        structure = structure_chapitres(("Partie", "Chapitre"), hors_groupe=True,
                                        numerotation="par_niveau")
        messages = self.messages(document_chapitres(), structure)
        self.assertTrue(any("même numéro" in m for m in messages))


# ---------------------------------------------------------------------------
# Fichier et pack
# ---------------------------------------------------------------------------

SOURCE = """\
etapes:
  - id: a
    titre: A
  # Premier chapitre
  - groupe: Préparation
    blocs:
      - type: attention
        texte: Lire avant
    etapes:
      - id: b
        titre: B
      - groupe: Sous
        etapes:
          - id: c
            titre: C
  - groupe: Dépose
    etapes:
      - id: d
        titre: D
"""


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent")
class TestFichier(unittest.TestCase):

    def test_lecture_et_reecriture_identique(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte(SOURCE)
        self.assertEqual(list(resultat.diagnostics), [])
        document = resultat.document
        self.assertEqual([(type(e).__name__, getattr(e, "niveau", 0)) for e in document.operatoire],
                         [("Etape", 0), ("Groupe", 1), ("Etape", 0), ("Groupe", 2),
                          ("Etape", 0), ("Groupe", 1), ("Etape", 0)])
        self.assertEqual(document.groupes[0].blocs[0].type_bloc, "attention")
        self.assertEqual(texte_yaml(document, resultat.source), SOURCE)

    def test_deplacement_entre_chapitres(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte(SOURCE)
        edition.decaler_etape(resultat.document, 3, -1)  # « d » remonte dans « Sous »
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertIn("          - id: c\n            titre: C\n          - id: d\n", texte)
        self.assertTrue(texte.endswith("  - groupe: Dépose\n"))  # pas de « etapes: [] »
        self.assertIn("# Premier chapitre", texte)
        self.assertEqual(lire_texte(texte).document, resultat.document)

    def test_nouveau_chapitre_ecrit(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte("etapes:\n  - id: a\n    titre: A\n  - id: b\n    titre: B\n")
        edition.nouveau_groupe(resultat.document, 1, resultat.document.etapes[1], "Fin")
        texte = texte_yaml(resultat.document, resultat.source)
        self.assertEqual(texte, "etapes:\n  - id: a\n    titre: A\n  - groupe: Fin\n"
                                "    etapes:\n      - id: b\n        titre: B\n")

    def test_trop_de_niveaux(self):
        from mogen.lecteur import lire_texte
        texte = textwrap.dedent("""\
            etapes:
              - groupe: A
                etapes:
                  - groupe: B
                    etapes:
                      - groupe: C
                        etapes: []
            """)
        diagnostics = [d.message for d in lire_texte(texte).diagnostics]
        self.assertTrue(any("trop profondément" in m for m in diagnostics), diagnostics)

    def test_structure_yaml(self):
        from mogen.erreurs import ErreurConfiguration
        from mogen.pack import lire_structure
        base = (PACK_EXEMPLE / "structure.yaml").read_text(encoding="utf-8")
        structure, rendu = lire_structure(base + OPERATOIRE_CHAPITRES)
        self.assertEqual([n.nom for n in structure.niveaux], ["Chapitre"])
        self.assertFalse(structure.etapes_hors_groupe)
        self.assertEqual(structure.numerotation, "par_niveau")
        self.assertEqual(rendu.niveaux[0].style_titre, "Heading 2")
        sans, _rendu = lire_structure(base)
        self.assertEqual((sans.niveaux, sans.etapes_hors_groupe), ((), True))
        with self.assertRaises(ErreurConfiguration) as contexte:
            lire_structure(base + "operatoire:\n  niveaux: [{nom: A}, {nom: B}, {nom: C}]\n"
                           "  numerotation: romaine\n")
        messages = [d.message for d in contexte.exception.diagnostics]
        self.assertTrue(any("au plus 2 niveaux" in m for m in messages))
        self.assertTrue(any("numerotation" in m for m in messages))


@unittest.skipUnless(WORD, "python-docx, docxtpl ou ruamel.yaml absent")
class TestRenduWord(unittest.TestCase):

    def test_chapitres_et_numeros(self):
        from docx import Document as ouvrir_docx
        from docx.oxml.ns import qn
        from mogen.lecteur import lire_texte
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx
        source = EXEMPLE_CORRECT.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier)
            pack = charger_pack(pack_chapitres(racine))
            document = lire_texte(source).document
            document.chemin_source = EXEMPLE_CORRECT  # images relatives à son dossier
            edition.nouveau_groupe(document, 1, document.etapes[0], "Préparation")
            edition.nouveau_groupe(document, 1, document.etapes[1], "Dépose")
            document.groupes[0].blocs.append(Bloc("attention", [Segment("Lire avant.")]))
            sortie = racine / "chap.docx"
            generer_docx(document, pack, sortie)
            resultat = ouvrir_docx(str(sortie))
        textes = [(p.style.name, p.text) for p in resultat.paragraphs if p.text]
        self.assertIn(("Heading 2", "1. Préparation"), textes)
        self.assertIn(("MOGen Attention", "ATTENTION : Lire avant."), textes)
        self.assertIn(("Heading 3", "Étape 1.1 – Consigner la machine"), textes)
        self.assertIn(("Heading 2", "2. Dépose"), textes)
        self.assertIn(("Heading 3", "Étape 2.1 – Démonter le carter"), textes)
        # Le renvoi vers l'étape 1.1 affiche « 1.1 » (valeur déjà calculée).
        renvoi = next(t for _s, t in textes if t.startswith("Desserrer"))
        self.assertIn("voir étape 1.1.", renvoi)
        signets = [s.get(qn("w:name")) for s in resultat.element.body.iter(qn("w:bookmarkStart"))]
        self.assertIn("_MOGen_consignation", signets)


# ---------------------------------------------------------------------------
# Éditeur
# ---------------------------------------------------------------------------

@unittest.skipUnless(QT, "PySide6 ou ruamel.yaml absent")
class TestEditeur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        from mogen.pack import CataloguePacks
        # Fenêtre de test : dossiers de travail temporaires, onglets fermés
        # et boîtes interceptées à la fin (``ContexteFenetre``).
        self.contexte = ContexteFenetre(self)
        racine = self.contexte.dossier
        pack_chapitres(racine)
        # PRO-012 avec la clé « pack: chapitres », en .mogen avec son image.
        image = (EXEMPLE_CORRECT.parent / "images" / "carter.jpg").read_bytes()
        self.chemin = creer_archive_depuis_texte(
            racine / "doc" / "PRO-012_demontage-carter.mogen",
            "pack: chapitres\n" + EXEMPLE_CORRECT.read_text(encoding="utf-8"),
            {"images/carter.jpg": image})
        self.fenetre = self.contexte.fenetre(
            catalogue=CataloguePacks(racine / "packs", "chapitres"))
        self.onglet = self.fenetre.ouvrir(self.chemin)

    def libelles_arbre(self):
        return [ligne.text(0) for ligne, _e in self.onglet._lignes_operatoire]

    def test_ranger_un_document_a_plat(self):
        onglet = self.onglet
        onglet._valider()
        self.assertEqual(sum("hors chapitre" in d.message for d in onglet.diagnostics), 2)
        self.assertTrue(self.fenetre.action_ajouter_groupe.isVisible())
        self.assertEqual(self.fenetre.action_ajouter_groupe.text(), "+ Chapitre")
        # Chapitre devant l'étape 1, puis devant l'étape 2.
        onglet.selectionner(("etape", 0))
        self.fenetre.action_ajouter_groupe.trigger()
        self.assertEqual(onglet.cle_courante(), ("groupe", 0))
        onglet._panneau_element.champ_titre.textEdited.emit("Préparation")
        onglet.selectionner(("etape", 1))
        self.fenetre.action_ajouter_groupe.trigger()
        onglet._panneau_element.champ_titre.textEdited.emit("Dépose")
        self.assertEqual(self.libelles_arbre(), [
            "Chapitre 1 · Préparation", "Étape 1.1 · Consigner la machine",
            "Chapitre 2 · Dépose", "Étape 2.1 · Démonter le carter"])
        onglet._valider()
        self.assertEqual(onglet.diagnostics, [])
        # La ligne de l'étape est bien sous celle du chapitre dans l'arbre.
        premiere = onglet._lignes_operatoire[1][0]
        self.assertEqual(premiere.parent().text(0), "Chapitre 1 · Préparation")
        # Enregistré imbriqué ; Ctrl+Z annule le dernier ajout.
        onglet.enregistrer()
        from mogen.archive import lire_document_archive
        self.assertIn("  - groupe: Dépose\n    etapes:\n      - id: demontage-carter\n",
                      lire_document_archive(self.chemin).decode("utf-8"))

    def test_deplacements_et_suppression(self):
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        onglet = self.onglet
        onglet.selectionner(("etape", 1))
        onglet.ajouter_groupe(1)
        onglet._panneau_element.champ_titre.textEdited.emit("Dépose")
        # Alt+↑ sur l'étape 2 (après « Dépose ») : elle passe au-dessus du chapitre.
        onglet.selectionner(("etape", 1))
        self.fenetre.action_monter.trigger()
        self.assertEqual(self.libelles_arbre()[-1], "Chapitre 1 · Dépose")
        # Glisser l'étape 1 sur le chapitre : elle y entre en tête.
        onglet._deposer(("etape", 0), ("groupe", 0), "apres")
        self.assertEqual(self.libelles_arbre()[-1], "Étape 1.1 · Consigner la machine")
        # Supprimer le chapitre seul : ses étapes restent.
        onglet.selectionner(("groupe", 0))
        with mock.patch.object(QMessageBox, "exec"), \
                mock.patch.object(QMessageBox, "clickedButton", lambda boite: next(
                    b for b in boite.buttons() if b.text() == "Chapitre seul")):
            onglet.supprimer()
        self.assertEqual(len(onglet.document.groupes), 0)
        self.assertEqual(len(onglet.document.etapes), 2)

    def test_pastille_numerotee(self):
        onglet = self.onglet
        onglet.selectionner(("etape", 0))
        onglet.ajouter_groupe(1)
        onglet.selectionner(("etape", 1))
        texte = onglet._panneau_element.cartes[0].editeur_texte.toPlainText()
        self.assertIn("étape 1.1 · Consigner la machine", texte)


# ---------------------------------------------------------------------------
# Introduction de la partie opératoire (D38)
# ---------------------------------------------------------------------------

SOURCE_INTRODUCTION = """\
introduction:
  - type: danger
    texte: Travail à deux personnes.
etapes:
  - groupe: Préparation
    etapes:
      - id: a
        titre: A
        blocs:
          - type: explication
            texte: Voir [[etape:a]].
"""


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent")
class TestIntroduction(unittest.TestCase):

    def test_fichier(self):
        from mogen.ecrivain import texte_yaml
        from mogen.lecteur import lire_texte
        resultat = lire_texte(SOURCE_INTRODUCTION)
        self.assertEqual(list(resultat.diagnostics), [])
        document = resultat.document
        self.assertEqual([b.type_bloc for b in document.introduction], ["danger"])
        self.assertEqual(texte_yaml(document, resultat.source), SOURCE_INTRODUCTION)
        # Vidée : la clé disparaît ; ajoutée à un document qui n'en avait pas :
        # elle se place avant « etapes ».
        document.introduction.clear()
        sans = texte_yaml(document, resultat.source)
        self.assertTrue(sans.startswith("etapes:\n"))
        relu = lire_texte(sans)
        relu.document.introduction.append(Bloc("remarque", [Segment("Note.")]))
        self.assertTrue(texte_yaml(relu.document, relu.source).startswith(
            "introduction:\n  - type: remarque\n    texte: Note.\netapes:\n"))

    def test_validation_et_references(self):
        from mogen.lecteur import lire_texte
        document = lire_texte(SOURCE_INTRODUCTION).document
        document.introduction.append(Bloc("explication"))
        document.introduction.append(Bloc("explication", [Segment("Voir "),
                                                          __import__("mogen.modele").modele.Reference("x")]))
        diagnostics = [d for d in valider(document, structure_chapitres())
                       if d.cible is not None and d.cible.cle == ("introduction",)]
        self.assertEqual([(d.cible.bloc, "vide" in d.message or "n'existe" in d.message)
                          for d in diagnostics], [(1, True), (2, True)])
        self.assertEqual(edition.references_vers(document, "a"), 1)
        document.introduction[2] = Bloc("explication", [__import__("mogen.modele").modele.Reference("a")])
        edition.renommer_etape(document, 0, "debut")
        self.assertEqual(document.introduction[2].texte_source, "[[etape:debut]]")


@unittest.skipUnless(WORD, "python-docx, docxtpl ou ruamel.yaml absent")
class TestIntroductionWord(unittest.TestCase):

    def test_ordre_dans_le_document(self):
        from docx import Document as ouvrir_docx
        from mogen.lecteur import lire_texte
        from mogen.pack import charger_pack
        from mogen.rendu_docx import generer_docx
        source = EXEMPLE_CORRECT
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier)
            pack = charger_pack(pack_chapitres(racine))
            document = lire_texte(source.read_text(encoding="utf-8")).document
            document.chemin_source = source
            edition.nouveau_groupe(document, 1, document.etapes[0], "Préparation")
            edition.nouveau_groupe(document, 1, document.etapes[1], "Dépose")
            document.introduction.append(Bloc("danger", [Segment("Travail à deux.")]))
            sortie = racine / "intro.docx"
            generer_docx(document, pack, sortie)
            textes = [p.text for p in ouvrir_docx(str(sortie)).paragraphs if p.text]
        debut = textes.index("Mode opératoire")
        self.assertEqual(textes[debut:debut + 3],
                         ["Mode opératoire", "DANGER : Travail à deux.", "1. Préparation"])


@unittest.skipUnless(QT, "PySide6 ou ruamel.yaml absent")
class TestIntroductionEditeur(TestEditeur):
    """Ligne « Introduction » de l'arbre (mêmes réglages que TestEditeur)."""

    test_ranger_un_document_a_plat = None
    test_deplacements_et_suppression = None
    test_pastille_numerotee = None

    def test_blocs_et_chapitre_apres_l_introduction(self):
        onglet = self.onglet
        self.assertTrue(onglet.selectionner(("introduction",)))
        self.assertEqual(onglet._ligne_introduction.text(0), "Introduction (vide)")
        panneau = onglet._panneau_element
        self.assertFalse(panneau.champ_titre.isVisibleTo(panneau))
        panneau._ajouter_bloc()
        self.assertEqual(len(onglet.document.introduction), 1)
        self.assertEqual(onglet._ligne_introduction.text(0), "Introduction (1 bloc)")
        # « + Chapitre » avec l'introduction sélectionnée : devant le premier élément.
        onglet.selectionner(("introduction",))
        onglet.ajouter_groupe(1)
        self.assertIsInstance(onglet.document.operatoire[0], Groupe)
        # Glisser une étape sur « Introduction » : elle passe en tête.
        onglet._deposer(("etape", 1), ("introduction",), "debut")
        self.assertEqual(onglet.document.operatoire[0].identifiant, "demontage-carter")
        # Diagnostic d'un bloc vide de l'introduction : il y mène.
        onglet._valider()
        diagnostic = next(d for d in onglet.diagnostics
                          if d.cible is not None and d.cible.cle == ("introduction",))
        self.assertIn("bloc vide", diagnostic.message)


if __name__ == "__main__":
    unittest.main()
