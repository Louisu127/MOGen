"""
Tests des types de document d'un pack (D57).

Un pack peut décrire plusieurs types de document qui partagent son modèle
Word : ``structure.yaml`` (type par défaut) et un fichier complet
``structure-<nom>.yaml`` par type supplémentaire. Le type d'un document est
sa métadonnée « type ». Couvre :

- lecture des fichiers (``pack.charger_pack``) : ordre des types, clés
  ``libelle`` et ``operatoire.element``, fichier mal nommé, type en double,
  problèmes de plusieurs fichiers donnés d'un coup ;
- choix du type d'un document (``Pack.pour_document``) : type par défaut,
  type supplémentaire, type vide, type inconnu (``TypeInconnu``), pack à un
  seul type (comportement d'avant D57) ;
- catalogue (cache relu quand un fichier de type apparaît) et vérification
  d'un fichier avec le pack et le type du document ;
- modèle Word : champ ``{{ libelle_type }}``, styles demandés par un type ;
- ligne de commande ``pack verifier`` (liste des types) ;
- éditeur : type inconnu signalé, changement de pack et métadonnée « type ».

Les packs de test sont construits dans un dossier temporaire à partir du
pack « exemple » (jamais modifié). Nécessite ruamel.yaml (et python-docx /
docxtpl pour les tests du modèle Word, PySide6 pour ceux de l'éditeur),
sinon ignorés. Lancement : tests.bat test_types_documents
"""

import io
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock
from contextlib import redirect_stdout
from pathlib import Path

try:
    import ruamel.yaml  # noqa: F401
    RUAMEL = True
except ImportError:
    RUAMEL = False

try:
    import docx  # noqa: F401
    import docxtpl  # noqa: F401
    WORD = True
except ImportError:
    WORD = False

DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
PACK_EXEMPLE = DOSSIER_PACKS_TEST / "exemple"

from tests.exemples_mogen import EXEMPLE_CORRECT  # noqa: E402

if RUAMEL:
    from mogen.erreurs import ErreurConfiguration
    from mogen.lecteur import lire_texte
    from mogen.pack import (
    lire_structure,
        CataloguePacks,
        TypeInconnu,
        charger_pack,
        verifier_fichier_avec_pack,
    )


#: Texte ajouté au structure.yaml du pack exemple pour en faire un type
#: « procedure » : nom affiché, nom des éléments, titres propres au type.
#: (Le structure.yaml d'exemple n'a pas de partie « operatoire » active ni
#: de clé « libelle » : on les ajoute.)
def texte_type(texte_exemple: str, nom: str, libelle: str, element: str,
               format_titre: str) -> str:
    """structure-<nom>.yaml complet, construit depuis le structure.yaml d'exemple.

    Paramètres :
        texte_exemple : contenu de packs/exemple/structure.yaml.
        nom, libelle  : nom du type et nom affiché.
        element       : nom des éléments de la partie opératoire (« Tâche »).
        format_titre  : rendu.format_titre_etape (« Tâche {numero} – {titre} »).
    """
    texte = texte_exemple.replace("nom: mode-operatoire", f"nom: {nom}\nlibelle: {libelle}")
    texte = texte.replace('format_titre_etape: "Étape {numero} – {titre}"',
                          f'format_titre_etape: "{format_titre}"')
    return texte + f"\noperatoire:\n  element: {element}\n"


def creer_pack_multi(dossier_packs: Path, nom: str = "entreprise") -> Path:
    """Pack à trois types : mode-operatoire (défaut), procedure, plan-controle."""
    dossier = dossier_packs / nom
    shutil.copytree(PACK_EXEMPLE, dossier)
    exemple = (dossier / "structure.yaml").read_text(encoding="utf-8")
    (dossier / "structure-procedure.yaml").write_text(
        texte_type(exemple, "procedure", "Procédure", "Tâche", "Tâche {numero} – {titre}"),
        encoding="utf-8")
    (dossier / "structure-plan-controle.yaml").write_text(
        texte_type(exemple, "plan-controle", "Plan de contrôle", "Contrôle",
                   "Contrôle {numero} – {titre}"), encoding="utf-8")
    return dossier


def document_de_type(type_document: str | None, entete: str = ""):
    """Document PRO-012 (lu en mémoire) dont la métadonnée « type » est remplacée.

    ``None`` retire la ligne « type: ».
    """
    texte = EXEMPLE_CORRECT.read_text(encoding="utf-8")
    remplacement = "" if type_document is None else f"  type: {type_document}\n"
    texte = entete + texte.replace("  type: mode-operatoire\n", remplacement)
    return lire_texte(texte, "document.yaml").document


@unittest.skipUnless(RUAMEL, "ruamel.yaml absent : lancez installer_dependances.bat")
class BaseTypes(unittest.TestCase):
    """Dossier temporaire avec un dossier de packs et un pack à trois types."""

    def setUp(self):
        self._temporaire = tempfile.TemporaryDirectory()
        self.racine = Path(self._temporaire.name)
        self.packs = self.racine / "packs"
        self.dossier = creer_pack_multi(self.packs)

    def tearDown(self):
        self._temporaire.cleanup()

    def erreurs_chargement(self) -> list[str]:
        """Messages « fichier:ligne : message » du chargement du pack (qui doit échouer)."""
        with self.assertRaises(ErreurConfiguration) as contexte:
            charger_pack(self.dossier)
        return [str(d) for d in contexte.exception.diagnostics]


# ---------------------------------------------------------------------------
# Lecture des fichiers de type
# ---------------------------------------------------------------------------

class TestLectureTypes(BaseTypes):

    def test_types_du_pack(self):
        pack = charger_pack(self.dossier)
        # Type par défaut en tête, puis les autres dans l'ordre des noms de fichier.
        self.assertEqual(pack.noms_types(), ["mode-operatoire", "plan-controle", "procedure"])
        self.assertEqual(pack.structure.nom, "mode-operatoire")
        self.assertEqual(pack.type_defaut.fichier, "structure.yaml")
        procedure = pack.type_nomme("procedure")
        self.assertEqual(procedure.fichier, "structure-procedure.yaml")
        self.assertEqual(procedure.structure.libelle, "Procédure")
        self.assertEqual(procedure.structure.nom_element, "Tâche")
        self.assertEqual(procedure.rendu.format_titre_etape, "Tâche {numero} – {titre}")
        self.assertIsNone(pack.type_nomme("fiche-reflexe"))

    def test_valeurs_par_defaut_de_structure_yaml(self):
        # Ni « libelle » ni « element » dans structure.yaml : valeurs d'avant D57.
        structure = charger_pack(self.dossier).structure
        self.assertEqual((structure.libelle, structure.nom_element), ("Mode opératoire", "Étape"))

    def test_libelle_et_element_dans_structure_yaml(self):
        chemin = self.dossier / "structure.yaml"
        texte = chemin.read_text(encoding="utf-8").replace(
            "nom: mode-operatoire", "nom: mode-operatoire\nlibelle: Mode opératoire Atelier")
        chemin.write_text(texte + "\noperatoire:\n  element: Opération\n", encoding="utf-8")
        structure = charger_pack(self.dossier).structure
        self.assertEqual((structure.libelle, structure.nom_element),
                         ("Mode opératoire Atelier", "Opération"))

    def test_pack_sans_fichier_de_type(self):
        pack = charger_pack(PACK_EXEMPLE)
        self.assertEqual(pack.noms_types(), ["mode-operatoire"])
        self.assertEqual(len(pack.tous_les_types), 1)

    def test_libelle_obligatoire_dans_un_fichier_de_type(self):
        chemin = self.dossier / "structure-procedure.yaml"
        chemin.write_text(chemin.read_text(encoding="utf-8").replace("libelle: Procédure\n", ""),
                          encoding="utf-8")
        erreurs = self.erreurs_chargement()
        self.assertEqual(len(erreurs), 1)
        self.assertIn("entreprise/structure-procedure.yaml", erreurs[0])
        self.assertIn("clé « libelle » obligatoire", erreurs[0])

    def test_nom_different_du_fichier(self):
        # Fichier copié puis oublié : il dit encore « nom: mode-operatoire ».
        shutil.copy(self.dossier / "structure.yaml", self.dossier / "structure-fiche.yaml")
        chemin = self.dossier / "structure-fiche.yaml"
        chemin.write_text(chemin.read_text(encoding="utf-8").replace(
            "nom: mode-operatoire", "nom: mode-operatoire\nlibelle: Fiche"), encoding="utf-8")
        erreurs = self.erreurs_chargement()
        self.assertEqual(len(erreurs), 1)
        self.assertIn("structure-fiche.yaml doit décrire le type « fiche »", erreurs[0])
        self.assertIn("nom: mode-operatoire", erreurs[0])

    def test_type_en_double(self):
        # structure.yaml décrit déjà « procedure » : le fichier de type fait doublon.
        chemin = self.dossier / "structure.yaml"
        chemin.write_text(chemin.read_text(encoding="utf-8").replace(
            "nom: mode-operatoire", "nom: procedure"), encoding="utf-8")
        erreurs = self.erreurs_chargement()
        self.assertEqual(len(erreurs), 1)
        self.assertIn("type « procedure » décrit deux fois (structure.yaml et "
                      "structure-procedure.yaml)", erreurs[0])

    def test_nom_de_type_invalide(self):
        chemin = self.dossier / "structure-Plan.yaml"
        exemple = (self.dossier / "structure.yaml").read_text(encoding="utf-8")
        chemin.write_text(texte_type(exemple, "Plan", "Plan", "Contrôle", "C {numero} {titre}"),
                          encoding="utf-8")
        self.assertTrue(any("nom de type « Plan » invalide" in e
                            for e in self.erreurs_chargement()))

    def test_problemes_de_plusieurs_fichiers_d_un_coup(self):
        for nom in ("structure-procedure.yaml", "structure-plan-controle.yaml"):
            chemin = self.dossier / nom
            chemin.write_text(chemin.read_text(encoding="utf-8") + "revison: lettres\n",
                              encoding="utf-8")
        erreurs = self.erreurs_chargement()
        self.assertEqual(len(erreurs), 2)
        self.assertTrue(any("structure-procedure.yaml" in e for e in erreurs))
        self.assertTrue(any("structure-plan-controle.yaml" in e for e in erreurs))

    def test_element_vide_refuse(self):
        chemin = self.dossier / "structure-procedure.yaml"
        chemin.write_text(chemin.read_text(encoding="utf-8").replace(
            "element: Tâche", 'element: ""'), encoding="utf-8")
        self.assertTrue(any("« element » dans « operatoire » doit être un texte non vide" in e
                            for e in self.erreurs_chargement()))


# ---------------------------------------------------------------------------
# Type d'un document
# ---------------------------------------------------------------------------

class TestTypeDuDocument(BaseTypes):

    def setUp(self):
        super().setUp()
        self.pack = charger_pack(self.dossier)

    def test_type_par_defaut(self):
        vu = self.pack.pour_document(document_de_type("mode-operatoire"))
        self.assertEqual(vu.structure.nom, "mode-operatoire")
        self.assertEqual(vu.nom, "entreprise")

    def test_type_supplementaire(self):
        vu = self.pack.pour_document(document_de_type("procedure"))
        self.assertEqual(vu.structure.nom, "procedure")
        self.assertEqual(vu.rendu.format_titre_etape, "Tâche {numero} – {titre}")
        # Le pack vu garde tous les types (listes de l'éditeur).
        self.assertEqual(vu.noms_types(), self.pack.noms_types())
        self.assertEqual(vu.chemin_modele, self.pack.chemin_modele)

    def test_type_absent_ou_vide(self):
        self.assertEqual(self.pack.pour_document(document_de_type(None)).structure.nom,
                         "mode-operatoire")
        self.assertEqual(self.pack.pour_document(document_de_type('""')).structure.nom,
                         "mode-operatoire")

    def test_type_inconnu(self):
        with self.assertRaises(TypeInconnu) as contexte:
            self.pack.pour_document(document_de_type("fiche-reflexe"))
        erreur = contexte.exception
        diagnostic = next(iter(erreur.diagnostics))
        self.assertIn("type de document « fiche-reflexe » inconnu du pack « entreprise »",
                      diagnostic.message)
        self.assertIn("procedure (Procédure)", diagnostic.message)
        self.assertEqual(diagnostic.position.ligne, 7)  # ligne de « type: »
        # Secours : le type par défaut, pour continuer à valider.
        self.assertEqual(erreur.pack_secours.structure.nom, "mode-operatoire")
        # C'est une erreur de configuration (même traitement qu'un pack introuvable).
        self.assertIsInstance(erreur, ErreurConfiguration)

    def test_pack_a_un_seul_type_accepte_tout(self):
        # Comportement d'avant D57 : le seul type du pack, quoi qu'il arrive.
        exemple = charger_pack(PACK_EXEMPLE)
        vu = exemple.pour_document(document_de_type("procedure"))
        self.assertEqual(vu.structure.nom, "mode-operatoire")

    def test_type_inconnu_du_pack_a_un_seul_type_avertissement(self):
        from mogen.validateur import valider
        exemple = charger_pack(PACK_EXEMPLE)
        diagnostics = list(valider(document_de_type("procedure"), exemple.structure))
        self.assertEqual(len(diagnostics), 1)
        self.assertFalse(diagnostics[0].est_erreur)
        self.assertIn("type de document « procedure » : le pack ne prévoit pas ce type",
                      diagnostics[0].message)


# ---------------------------------------------------------------------------
# Catalogue et vérification d'un fichier
# ---------------------------------------------------------------------------

class TestCatalogueTypes(BaseTypes):

    def setUp(self):
        super().setUp()
        self.catalogue = CataloguePacks(self.packs, "entreprise")

    def fichier(self, type_document: str) -> Path:
        """Copie du dossier de PRO-012 (images comprises), avec le type donné."""
        dossier = self.racine / "doc"
        if not dossier.exists():
            shutil.copytree(EXEMPLE_CORRECT.parent, dossier)
        chemin = dossier / EXEMPLE_CORRECT.name
        chemin.write_text(EXEMPLE_CORRECT.read_text(encoding="utf-8").replace(
            "type: mode-operatoire", f"type: {type_document}"), encoding="utf-8")
        return chemin

    def test_pack_pour_donne_le_type_du_document(self):
        pack = self.catalogue.pack_pour(document_de_type("plan-controle"))
        self.assertEqual((pack.nom, pack.structure.nom), ("entreprise", "plan-controle"))
        self.assertEqual(pack.structure.nom_element, "Contrôle")

    def test_cache_relu_quand_un_type_apparait(self):
        premier = self.catalogue.charger("entreprise")
        self.assertIs(self.catalogue.charger("entreprise"), premier)
        exemple = (self.dossier / "structure.yaml").read_text(encoding="utf-8")
        (self.dossier / "structure-fiche.yaml").write_text(
            texte_type(exemple, "fiche", "Fiche réflexe", "Action", "Action {numero} – {titre}"),
            encoding="utf-8")
        self.assertIn("fiche", self.catalogue.charger("entreprise").noms_types())

    def test_cache_relu_quand_un_type_change(self):
        self.catalogue.charger("entreprise")
        chemin = self.dossier / "structure-procedure.yaml"
        chemin.write_text(chemin.read_text(encoding="utf-8").replace(
            "libelle: Procédure", "libelle: Procédure qualité"), encoding="utf-8")
        futur = time.time() + 5  # précision d'une seconde sur certains disques
        os.utime(chemin, (futur, futur))
        procedure = self.catalogue.charger("entreprise").type_nomme("procedure")
        self.assertEqual(procedure.structure.libelle, "Procédure qualité")

    def test_verification_avec_le_type_du_document(self):
        resultat, pack = verifier_fichier_avec_pack(self.fichier("procedure"), self.catalogue)
        self.assertEqual(pack.structure.nom, "procedure")
        self.assertEqual(list(resultat.diagnostics), [])

    def test_verification_type_inconnu(self):
        resultat, pack = verifier_fichier_avec_pack(self.fichier("fiche"), self.catalogue)
        self.assertIsNone(pack)  # génération impossible
        erreurs = resultat.diagnostics.erreurs
        self.assertEqual(len(erreurs), 1)
        self.assertIn("type de document « fiche » inconnu", erreurs[0].message)
        self.assertEqual(str(erreurs[0].position), "document.yaml:7")
        # Validé avec le type par défaut : seul l'avertissement de type s'ajoute.
        self.assertEqual(len(resultat.diagnostics.avertissements), 1)

    def test_pack_force_suit_aussi_le_type(self):
        force = charger_pack(self.dossier)
        resultat, pack = verifier_fichier_avec_pack(self.fichier("plan-controle"),
                                                    self.catalogue, force)
        self.assertEqual(pack.structure.nom, "plan-controle")
        resultat, pack = verifier_fichier_avec_pack(self.fichier("fiche"), self.catalogue, force)
        self.assertIsNone(pack)
        self.assertTrue(resultat.diagnostics.contient_erreurs)


# ---------------------------------------------------------------------------
# Modèle Word : {{ libelle_type }} et styles par type
# ---------------------------------------------------------------------------

@unittest.skipUnless(WORD, "python-docx / docxtpl absents : lancez installer_dependances.bat")
class TestModeleWordTypes(BaseTypes):

    def ajouter_au_modele(self, texte: str) -> None:
        """Ajoute un paragraphe ``texte`` en tête du modèle Word du pack de test."""
        from docx import Document as ouvrir
        chemin = self.dossier / "modele.docx"
        docx = ouvrir(str(chemin))
        premier = docx.paragraphs[0]
        premier.insert_paragraph_before(texte)
        docx.save(str(chemin))

    def test_contexte_libelle_type(self):
        import datetime
        from mogen.rendu_docx import contexte_champs
        pack = charger_pack(self.dossier).pour_type("plan-controle")
        contexte = contexte_champs(document_de_type("plan-controle"), pack,
                                   datetime.date(2026, 11, 2))
        self.assertEqual(contexte["libelle_type"], "Plan de contrôle")
        self.assertEqual(contexte["type"], "plan-controle")

    def test_libelle_type_dans_le_word(self):
        from docx import Document as ouvrir
        from mogen.rendu_docx import generer_docx
        self.ajouter_au_modele("Type : {{ libelle_type }}")
        source = self.racine / "doc"
        shutil.copytree(EXEMPLE_CORRECT.parent, source)
        chemin = source / EXEMPLE_CORRECT.name
        chemin.write_text(EXEMPLE_CORRECT.read_text(encoding="utf-8").replace(
            "type: mode-operatoire", "type: procedure"), encoding="utf-8")
        document = lire_texte(chemin.read_text(encoding="utf-8"), chemin.name).document
        document.chemin_source = chemin
        pack = charger_pack(self.dossier).pour_document(document)
        sortie = self.racine / "sortie.docx"
        generer_docx(document, pack, sortie)
        textes = [p.text for p in ouvrir(str(sortie)).paragraphs]
        self.assertIn("Type : Procédure", textes)
        # Titres d'étape au format du type « procedure ».
        self.assertTrue(any(t.startswith("Tâche 1 – ") for t in textes), textes)

    def test_libelle_type_champ_connu(self):
        from mogen.pack import verifier_pack
        self.ajouter_au_modele("{{ libelle_type }}")
        self.assertEqual([str(d) for d in verifier_pack(self.dossier)], [])

    def test_style_manquant_demande_par_un_type(self):
        from mogen.pack import verifier_pack
        chemin = self.dossier / "structure-procedure.yaml"
        chemin.write_text(chemin.read_text(encoding="utf-8").replace(
            "style: MOGen Danger", "style: MOGen Danger procédure"), encoding="utf-8")
        messages = [d.message for d in verifier_pack(self.dossier) if d.est_erreur]
        self.assertEqual(len(messages), 1)
        self.assertIn("« MOGen Danger procédure »", messages[0])
        self.assertIn("(demandé par structure-procedure.yaml)", messages[0])

    def test_probleme_commun_donne_une_fois(self):
        from mogen.pack import verifier_pack
        self.ajouter_au_modele("{{ inconnu }}")
        avertissements = [d for d in verifier_pack(self.dossier) if "inconnu" in d.message]
        self.assertEqual(len(avertissements), 1)


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------

@unittest.skipUnless(WORD, "python-docx / docxtpl absents : lancez installer_dependances.bat")
class TestCommandePackVerifier(BaseTypes):

    def test_liste_des_types(self):
        from mogen import cli
        sortie = io.StringIO()
        with redirect_stdout(sortie):
            code = cli.main(["pack", "verifier", str(self.dossier)])
        texte = sortie.getvalue()
        self.assertEqual(code, cli.CODE_OK, texte)
        self.assertIn("Types de document :", texte)
        self.assertIn("  mode-operatoire « Mode opératoire » (structure.yaml — par défaut)", texte)
        self.assertIn("  procedure « Procédure » (structure-procedure.yaml)", texte)
        self.assertIn("  plan-controle « Plan de contrôle » (structure-plan-controle.yaml)", texte)


# ---------------------------------------------------------------------------
# Éditeur
# ---------------------------------------------------------------------------

try:
    from PySide6.QtWidgets import QApplication
    QT = True
except ImportError:
    QT = False


@unittest.skipUnless(RUAMEL and QT, "PySide6 ou ruamel.yaml absent")
class TestEditeurTypes(unittest.TestCase):
    """Onglet de l'éditeur : type du document et changement de pack."""

    def setUp(self):
        # Application Qt commune à tous les tests (créée une fois, comme test_gui).
        self.application = QApplication.instance() or QApplication([])
        from tests.exemples_mogen import ContexteFenetre, remplacer_document, texte_archive
        from tests.exemples_mogen import ARCHIVE_CORRECTE
        self.remplacer_document, self.texte_archive = remplacer_document, texte_archive
        self.contexte = ContexteFenetre(self)
        packs = self.contexte.dossier / "packs"
        creer_pack_multi(packs, "entreprise")
        shutil.copytree(PACK_EXEMPLE, packs / "exemple")
        self.catalogue = CataloguePacks(packs, "exemple")
        self.chemin = self.contexte.copie(ARCHIVE_CORRECTE)
        self.fenetre = self.contexte.fenetre(catalogue=self.catalogue)

    def avec_entete(self, type_document: str) -> None:
        """Le document de test passe dans le pack « entreprise », avec ce type."""
        texte = self.texte_archive(self.chemin).replace("type: mode-operatoire",
                                                        f"type: {type_document}")
        self.remplacer_document(self.chemin, "pack: entreprise\n" + texte)

    def test_noms_des_elements_dans_l_editeur(self):
        """Type « procedure » : « Tâche » partout dans l'éditeur (D62)."""
        self.avec_entete("procedure")
        onglet = self.fenetre.ouvrir(self.chemin)
        self.assertEqual(self.fenetre.action_ajouter_etape.text(), "+ Tâche")
        racine = onglet._groupe_etapes
        self.assertEqual(racine.text(0), "Tâches (2)")
        libelles = [racine.child(i).text(0) for i in range(racine.childCount())]
        self.assertIn("Tâche 1 · Consigner la machine", libelles)
        onglet.selectionner(("etape", 1))
        panneau = onglet._panneau_element
        # Pastille de la référence vers l'étape 1, dans le bloc de l'étape 2.
        from mogen.gui.panneaux import libelle_reference
        reference = onglet.document.etapes[1].references[0]
        self.assertEqual(libelle_reference(onglet.document, reference, "continue", None,
                                           onglet.structure.element_minuscule)[0],
                         "tâche 1 · Consigner la machine")
        from PySide6.QtWidgets import QLabel
        self.assertIn("Tâche 2", [etiquette.text() for etiquette in panneau.findChildren(QLabel)])

    def test_formats_par_defaut_selon_l_element(self):
        """Formats de titre absents du fichier : ils suivent le nom de l'élément (D62)."""
        exemple = (PACK_EXEMPLE / "structure.yaml").read_text(encoding="utf-8")
        sans_formats = "".join(l for l in exemple.splitlines(True)
                               if not l.lstrip().startswith(("format_titre_etape",
                                                             "format_reference")))
        texte = sans_formats.replace("nom: mode-operatoire",
                                     "nom: plan-controle\nlibelle: Plan de contrôle")
        texte += """
operatoire:
  element: Contrôle
  niveaux:
    - nom: Chapitre
  numerotation: par_niveau
"""
        _structure, rendu = lire_structure(texte, "structure-plan-controle.yaml", True)
        self.assertEqual(_structure.nom_element, "Contrôle")  # pas écrasé par les niveaux
        self.assertEqual(rendu.format_titre_etape, "Contrôle {numero} – {titre}")
        self.assertEqual(rendu.format_titre_etape_sans_titre, "Contrôle {numero}")
        self.assertEqual(rendu.format_reference, "contrôle {numero}")
        self.assertEqual(_structure.element_pluriel, "Contrôles")

    def test_type_du_document_dans_l_onglet(self):
        self.avec_entete("procedure")
        onglet = self.fenetre.ouvrir(self.chemin)
        self.assertEqual(onglet.structure.nom, "procedure")
        self.assertEqual(onglet.structure.nom_element, "Tâche")
        self.assertEqual(onglet.diagnostics, [])
        self.assertTrue(self.fenetre.action_generer.isEnabled())

    def panneau_metadonnees(self, onglet):
        onglet.selectionner(("metadonnees",))
        return onglet.zone_panneau.widget()

    def test_liste_des_types_dans_les_metadonnees(self):
        """Le type se choisit dans une liste des types du pack (libellés)."""
        self.avec_entete("procedure")
        onglet = self.fenetre.ouvrir(self.chemin)
        liste = self.panneau_metadonnees(onglet).choix_type
        self.assertEqual([liste.itemText(i) for i in range(liste.count())],
                         ["Mode opératoire (mode-operatoire)",  # type par défaut en tête
                          "Plan de contrôle (plan-controle)", "Procédure (procedure)"])
        self.assertEqual(liste.currentData(), "procedure")
        rang = liste.findData("plan-controle")
        liste.setCurrentIndex(rang)
        liste.activated.emit(rang)
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "plan-controle")
        self.assertEqual(onglet.structure.nom, "plan-controle")
        self.assertEqual(self.panneau_metadonnees(onglet).choix_type.currentData(),
                         "plan-controle")
        onglet.annuler()
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "procedure")

    def test_liste_des_types_avec_type_inconnu(self):
        """Type inconnu : montré en tête de liste, les types du pack proposés."""
        self.avec_entete("fiche")
        onglet = self.fenetre.ouvrir(self.chemin)
        liste = self.panneau_metadonnees(onglet).choix_type
        self.assertEqual(liste.itemText(0), "fiche (inconnu du pack)")
        self.assertEqual(liste.count(), 4)
        rang = liste.findData("procedure")
        liste.activated.emit(rang)
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "procedure")
        onglet._valider()  # validation différée dans l'éditeur : faite tout de suite
        self.assertEqual([d for d in onglet.diagnostics if d.est_erreur and "type" in d.message],
                         [])

    def test_nouveau_document_avec_type(self):
        """« Nouveau document » : liste « Type » du pack choisi (masquée s'il n'en a qu'un)."""
        from PySide6.QtWidgets import QDialog

        from mogen.gui import fenetre_principale as module
        vrai_dialogue = module.DialogueNouveauDocument
        vus = {}

        def dialogue_rempli(*arguments):
            dialogue = vrai_dialogue(*arguments)
            dialogue.pack.setCurrentText("exemple")
            vus["un_type"] = dialogue.type_document.count()
            dialogue.pack.setCurrentText("entreprise")
            vus["types"] = [dialogue.type_document.itemData(i)
                            for i in range(dialogue.type_document.count())]
            dialogue.type_document.setCurrentIndex(dialogue.type_document.findData("procedure"))
            dialogue.reference.setText("PRO-300")
            dialogue.titre.setText("Essai")
            dialogue.auteur.setText("L. Exemple")
            dialogue.dossier.setText(str(self.contexte.dossier))
            dialogue.exec = lambda: QDialog.DialogCode.Accepted
            return dialogue

        with mock.patch.object(module, "DialogueNouveauDocument", side_effect=dialogue_rempli):
            self.fenetre.nouveau_document()
        self.assertEqual(vus["un_type"], 1)
        self.assertEqual(vus["types"], ["mode-operatoire", "plan-controle", "procedure"])
        onglet = self.fenetre.onglet_courant
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "procedure")
        self.assertEqual(onglet.structure.nom, "procedure")

    def test_type_inconnu_dans_l_onglet(self):
        self.avec_entete("fiche")
        onglet = self.fenetre.ouvrir(self.chemin)
        self.assertIsNone(onglet.pack)
        self.assertEqual(onglet.structure.nom, "mode-operatoire")  # type par défaut du pack
        erreurs = [d for d in onglet.diagnostics if d.est_erreur]
        self.assertEqual(len(erreurs), 1)
        self.assertIn("type de document « fiche » inconnu", erreurs[0].message)
        self.assertFalse(self.fenetre.action_generer.isEnabled())

    def test_changer_de_pack_garde_un_type_prevu(self):
        # PRO-012 (mode-operatoire) passe de « exemple » à « entreprise » :
        # « entreprise » prévoit ce type, il est gardé.
        onglet = self.fenetre.ouvrir(self.chemin)
        onglet.changer_pack("entreprise")
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "mode-operatoire")
        self.assertEqual(onglet.structure.nom, "mode-operatoire")

    def test_changer_de_pack_type_non_prevu(self):
        # Une procédure passe dans « exemple », qui n'a qu'un type : le type
        # prend celui du nouveau pack ; Ctrl+Z rétablit les deux.
        self.avec_entete("procedure")
        onglet = self.fenetre.ouvrir(self.chemin)
        onglet.changer_pack("exemple")
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "mode-operatoire")
        self.fenetre.action_annuler.trigger()
        self.assertEqual(onglet.document.pack, "entreprise")
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "procedure")


if __name__ == "__main__":
    unittest.main()
