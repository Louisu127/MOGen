"""
Tests de l'interface graphique (mogen/gui) — conversion WYSIWYG et fenêtre.

Nécessite PySide6-Essentials et ruamel.yaml (installer_dependances.bat),
sinon ignorés. Aucune fenêtre n'apparaît : Qt est lancé en mode
« offscreen » (rendu en mémoire), sauf si QT_QPA_PLATFORM est déjà défini.

Documents : copies des archives d'exemple ``.mogen`` (D41), ouvertes avec des
dossiers de travail temporaires ; aucune boîte modale ne peut attendre un
clic (``tests/exemples_mogen.ContexteFenetre``).

Lancement : tests.bat test_gui
"""

import os
import random
import tempfile
import unittest
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"

from mogen.balisage import fusionner_segments
from mogen.modele import Document, Etape, Reference, Segment, Style

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextDocument
    from PySide6.QtWidgets import QApplication
    import ruamel.yaml  # noqa: F401
    DISPONIBLE = True
except ImportError:
    DISPONIBLE = False

RAISON = "PySide6 ou ruamel.yaml absent : lancez installer_dependances.bat"

#: Archives d'exemple (D41) : les tests en ouvrent des copies.
from tests.exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE as EXEMPLE_CORRECT,
    ARCHIVE_FAUTIVE as EXEMPLE_FAUTIF,
    ContexteFenetre,
    creer_archive_depuis_texte,
    remplacer_document,
    texte_archive,
)

G, I, S, E, N = Style.GRAS, Style.ITALIQUE, Style.SOULIGNE, Style.EXPOSANT, Style.INDICE


def setUpModule():
    """Une seule application Qt pour tout le module (Qt l'exige)."""
    if DISPONIBLE:
        global APPLICATION
        APPLICATION = QApplication.instance() or QApplication([])


def libelle_simple(reference):
    """Libellé de pastille pour les tests : la cible « b » n'existe pas."""
    return f"étape {reference.etape}", reference.etape != "b"


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestConversionTexte(unittest.TestCase):
    """Contenu de bloc ⇄ QTextDocument."""

    def aller_retour(self, contenu):
        from mogen.gui.conversion_texte import lire_document, remplir_document
        document_qt = QTextDocument()
        remplir_document(document_qt, contenu, libelle_simple)
        return lire_document(document_qt)

    def test_exemple(self):
        contenu = [Segment("Desserrer les "), Segment("4 vis", frozenset({G})),
                   Segment(", voir "), Reference("a"), Segment(".")]
        self.assertEqual(self.aller_retour(contenu), contenu)

    def test_retour_a_la_ligne_dans_un_passage(self):
        contenu = [Segment("a\nb", frozenset({G}))]
        self.assertEqual(self.aller_retour(contenu), contenu)

    def test_references_identiques_cote_a_cote(self):
        contenu = [Reference("a"), Reference("a"),
                   Reference("x", "PRO-1", styles=frozenset({I}))]
        self.assertEqual(self.aller_retour(contenu), contenu)

    def test_vide(self):
        self.assertEqual(self.aller_retour([]), [])

    def test_aleatoire(self):
        """2 000 contenus tirés au hasard (graine fixe)."""
        aleatoire = random.Random(27102026)
        alphabet = list("ab é*_^~[]\\#") + ["\n", " "]
        for essai in range(2000):
            contenu = []
            for _ in range(aleatoire.randint(0, 6)):
                styles = {s for s in (G, I, S, E, N) if aleatoire.random() < 0.3}
                if E in styles:
                    styles.discard(N)  # combinaison interdite (D6)
                styles = frozenset(styles)
                if aleatoire.random() < 0.2:
                    contenu.append(Reference(aleatoire.choice("ab"), styles=styles))
                else:
                    texte = "".join(aleatoire.choice(alphabet)
                                    for _ in range(aleatoire.randint(1, 6)))
                    contenu.append(Segment(texte, styles))
            with self.subTest(essai=essai):
                self.assertEqual(self.aller_retour(contenu), fusionner_segments(contenu))

    def test_mise_en_forme_non_autorisee_ignoree(self):
        """Police et taille n'entrent pas dans le modèle ; la couleur, si (D66)."""
        from mogen.gui.conversion_texte import lire_document
        document_qt = QTextDocument()
        fmt = QTextCharFormat()
        fmt.setFontFamilies(["Comic Sans MS"])
        fmt.setFontPointSize(30)
        fmt.setForeground(QColor("red"))
        fmt.setFontWeight(QFont.Weight.Bold)
        QTextCursor(document_qt).insertText("texte", fmt)
        self.assertEqual(lire_document(document_qt), [Segment("texte", frozenset({G}), "#FF0000")])

    def test_paragraphes_qt_deviennent_retours_a_la_ligne(self):
        from mogen.gui.conversion_texte import lire_document
        document_qt = QTextDocument()
        document_qt.setPlainText("un\ndeux")  # deux paragraphes Qt (texte collé)
        self.assertEqual(lire_document(document_qt), [Segment("un\ndeux")])


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestLibelleReference(unittest.TestCase):

    def test_libelles(self):
        from mogen.gui.panneaux import libelle_reference
        document = Document(operatoire=[Etape("a", "Consigner"), Etape("b")])
        self.assertEqual(libelle_reference(document, Reference("a")),
                         ("étape 1 · Consigner", True))
        # Étape sans titre : numéro seul (D39).
        self.assertEqual(libelle_reference(document, Reference("b")), ("étape 2", True))
        self.assertEqual(libelle_reference(document, Reference("z")), ("étape ? · z", False))
        # Autre document (D50) sans bibliothèque : la référence seule, non vérifiable.
        self.assertEqual(libelle_reference(document, Reference("", "DOC012")),
                         ("DOC012", True))


def copier_ailleurs(contexte, archive, sous_dossier):
    """Copie d'une archive dans un sous-dossier à part du dossier du test."""
    from tests.exemples_mogen import copier_exemple
    return copier_exemple(archive, contexte.dossier / sous_dossier)


def cles_arbre(onglet):
    """Clés de toutes les lignes sélectionnables de l'arbre d'un onglet."""
    from mogen.gui.onglet_document import ROLE_CLE
    cles, pile = [], [onglet.arbre.topLevelItem(i)
                      for i in range(onglet.arbre.topLevelItemCount())]
    while pile:
        element = pile.pop(0)
        if element.data(0, ROLE_CLE) is not None:
            cles.append(element.data(0, ROLE_CLE))
        pile.extend(element.child(i) for i in range(element.childCount()))
    return cles


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestFenetre(unittest.TestCase):
    """Un onglet s'ouvre, affiche chaque élément et suit les diagnostics."""

    def setUp(self):
        self.contexte = ContexteFenetre(self)
        self.fenetre = self.contexte.fenetre()

    def test_exemple_correct(self):
        onglet = self.fenetre.ouvrir(self.contexte.copie(EXEMPLE_CORRECT))
        self.assertEqual(onglet.diagnostics, [])
        self.assertIn("PRO-012", self.fenetre.windowTitle())
        cles = cles_arbre(onglet)
        self.assertEqual(len(cles), 7)  # métadonnées, historique, 2 sections, introduction, 2 étapes
        # Chaque élément s'affiche sans erreur.
        for cle in cles:
            with self.subTest(cle=cle):
                self.assertTrue(onglet.selectionner(cle))
                self.assertIsNotNone(onglet.zone_panneau.widget())
        # L'étape 2 a deux blocs ; la pastille vise l'étape 1.
        onglet.selectionner(("etape", 1))
        panneau = onglet._panneau_element
        self.assertEqual(len(panneau.cartes), 2)
        texte = panneau.cartes[0].editeur_texte.toPlainText()
        self.assertIn("étape 1 · Consigner la machine", texte)

    def test_exemple_fautif_et_navigation(self):
        onglet = self.fenetre.ouvrir(self.contexte.copie(EXEMPLE_FAUTIF))
        self.assertEqual(onglet.liste_diagnostics.count(), 19)
        # Un clic sur chaque diagnostic sélectionne un élément sans erreur.
        for i in range(onglet.liste_diagnostics.count()):
            onglet._diagnostic_choisi(onglet.liste_diagnostics.item(i))
        # Le diagnostic « exposant non fermé » (ligne 26) mène à l'étape 1.
        for i in range(onglet.liste_diagnostics.count()):
            element = onglet.liste_diagnostics.item(i)
            if element.text().startswith("ligne 26"):
                onglet._diagnostic_choisi(element)
        self.assertEqual(onglet.cle_courante(), ("etape", 0))

    def test_rechargement_conserve_la_selection(self):
        onglet = self.fenetre.ouvrir(self.contexte.copie(EXEMPLE_CORRECT))
        onglet.selectionner(("section", 1))
        onglet.recharger()
        self.assertEqual(onglet.cle_courante(), ("section", 1))

    def test_yaml_invalide(self):
        # Archive dont le document.yaml contient une tabulation (YAML invalide).
        chemin = creer_archive_depuis_texte(self.contexte.dossier / "x.mogen",
                                            "etapes:\n\t- id: a\n")
        onglet = self.fenetre.ouvrir(chemin)
        self.assertIsNone(onglet.document)
        self.assertEqual(onglet.liste_diagnostics.count(), 1)
        self.assertFalse(self.fenetre.action_enregistrer.isEnabled())
        # Correction du fichier puis rechargement : le document apparaît.
        remplacer_document(chemin, "etapes:\n  - id: a\n")
        onglet.recharger()
        self.assertIsNotNone(onglet.document)


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestOnglets(unittest.TestCase):
    """Plusieurs fichiers ouverts : un onglet chacun (D29)."""

    def setUp(self):
        self.contexte = ContexteFenetre(self)
        self.chemins = [self.contexte.copie(EXEMPLE_CORRECT), self.contexte.copie(EXEMPLE_FAUTIF)]
        self.fenetre = self.contexte.fenetre()

    def test_accueil_puis_onglets(self):
        self.assertEqual(self.fenetre.pages.currentIndex(), 0)  # page d'accueil
        self.assertFalse(self.fenetre.action_ajouter_etape.isEnabled())
        un = self.fenetre.ouvrir(self.chemins[0])
        deux = self.fenetre.ouvrir(self.chemins[1])
        self.assertEqual(self.fenetre.pages.currentIndex(), 1)
        self.assertEqual(self.fenetre.onglets.count(), 2)
        self.assertIs(self.fenetre.onglet_courant, deux)
        self.assertEqual(self.fenetre.onglets.tabText(0), "PRO-012")
        self.assertIn("PRO-099", self.fenetre.windowTitle())
        # Rouvrir un fichier déjà ouvert affiche son onglet, sans le dupliquer.
        self.assertIs(self.fenetre.ouvrir(self.chemins[0]), un)
        self.assertEqual(self.fenetre.onglets.count(), 2)
        self.assertIn("PRO-012", self.fenetre.windowTitle())

    def test_onglet_suivant_en_boucle(self):
        self.fenetre.ouvrir(self.chemins[0])
        self.fenetre.ouvrir(self.chemins[1])
        self.fenetre.action_onglet_suivant.trigger()
        self.assertEqual(self.fenetre.onglets.currentIndex(), 0)
        self.fenetre.action_onglet_precedent.trigger()
        self.assertEqual(self.fenetre.onglets.currentIndex(), 1)

    def test_annulation_propre_a_chaque_onglet(self):
        un = self.fenetre.ouvrir(self.chemins[0])
        deux = self.fenetre.ouvrir(self.chemins[1])
        self.fenetre.onglets.setCurrentWidget(un)
        un.selectionner(("etape", 0))
        un._panneau_element.champ_titre.textEdited.emit("Modifié")
        self.assertEqual(self.fenetre.onglets.tabText(0), "PRO-012 *")
        self.assertEqual(self.fenetre.onglets.tabText(1), "PRO-099")
        # Dans l'autre onglet, rien à annuler ; Ctrl+Z n'y touche pas au premier.
        self.fenetre.onglets.setCurrentWidget(deux)
        self.assertFalse(self.fenetre.action_annuler.isEnabled())
        self.fenetre.action_annuler.trigger()
        self.assertEqual(un.document.etapes[0].titre, "Modifié")
        # De retour dans le premier onglet, Ctrl+Z annule sa modification.
        self.fenetre.onglets.setCurrentWidget(un)
        self.assertTrue(self.fenetre.action_annuler.isEnabled())
        self.fenetre.action_annuler.trigger()
        self.assertEqual(un.document.etapes[0].titre, "Consigner la machine")
        self.assertEqual(self.fenetre.onglets.tabText(0), "PRO-012")

    def test_fermer_un_onglet_modifie(self):
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        un = self.fenetre.ouvrir(self.chemins[0])
        self.fenetre.ouvrir(self.chemins[1])
        un.modifier("Titre", lambda d: setattr(d.etapes[0], "titre", "X"))
        B = QMessageBox.StandardButton
        with mock.patch.object(QMessageBox, "question", return_value=B.Cancel):
            self.assertFalse(self.fenetre.fermer_onglet(0))
        self.assertEqual(self.fenetre.onglets.count(), 2)
        with mock.patch.object(QMessageBox, "question", return_value=B.Discard):
            self.assertTrue(self.fenetre.fermer_onglet(0))
        self.assertEqual(self.fenetre.onglets.count(), 1)
        # Non enregistré : l'archive garde l'ancien titre.
        self.assertIn("titre: Consigner la machine", texte_archive(self.chemins[0]))
        # Fermer le dernier onglet ramène la page d'accueil.
        self.assertTrue(self.fenetre.fermer_onglet(0))
        self.assertEqual(self.fenetre.pages.currentIndex(), 0)
        self.assertEqual(self.fenetre.windowTitle(), "MOGen")

    def test_fermeture_fenetre_enregistre_sur_demande(self):
        from unittest import mock
        from mogen.lecteur import lire_texte
        from PySide6.QtWidgets import QMessageBox
        un = self.fenetre.ouvrir(self.chemins[0])
        self.fenetre.ouvrir(self.chemins[1])
        un.modifier("Titre", lambda d: setattr(d.etapes[0], "titre", "Enregistré à la fermeture"))
        with mock.patch.object(QMessageBox, "question",
                               return_value=QMessageBox.StandardButton.Save) as question:
            self.assertTrue(self.fenetre.close())
        self.assertEqual(question.call_count, 1)  # seul l'onglet modifié pose la question
        relu = lire_texte(texte_archive(self.chemins[0])).document
        self.assertEqual(relu.etapes[0].titre, "Enregistré à la fermeture")


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestEdition(unittest.TestCase):
    """Édition dans un onglet, sur une copie de l'exemple PRO-012.

    Les saisies sont simulées en émettant les signaux que Qt émet pour une
    frappe réelle (``textEdited``, ``editingFinished``) : les tests ne
    dépendent pas du clavier ni du focus.
    """

    def setUp(self):
        self.contexte = ContexteFenetre(self)
        self.chemin = self.contexte.copie(EXEMPLE_CORRECT)
        self.fenetre = self.contexte.fenetre()
        self.onglet = self.fenetre.ouvrir(self.chemin)

    def panneau(self):
        return self.onglet._panneau_element

    def test_titre_annuler_retablir(self):
        self.onglet.selectionner(("etape", 0))
        for texte in ("C", "Co", "Contrôler"):  # frappe regroupée en une action
            self.panneau().champ_titre.textEdited.emit(texte)
        self.assertTrue(self.onglet.est_modifie)
        self.assertTrue(self.fenetre.windowTitle().endswith("*"))
        self.assertIn("Étape 1 · Contrôler", self.onglet.arbre.currentItem().text(0))
        self.fenetre.action_annuler.trigger()
        self.assertEqual(self.onglet.document.etapes[0].titre, "Consigner la machine")
        self.assertFalse(self.onglet.est_modifie)
        self.fenetre.action_retablir.trigger()
        self.assertEqual(self.onglet.document.etapes[0].titre, "Contrôler")

    def test_saisie_dans_un_bloc(self):
        self.onglet.selectionner(("etape", 0))
        editeur = self.panneau().cartes[0].editeur_texte
        curseur = editeur.textCursor()
        curseur.movePosition(QTextCursor.MoveOperation.End)
        editeur.setTextCursor(curseur)
        editeur.insertPlainText(" Fin.")
        texte = self.onglet.document.etapes[0].blocs[0].texte_source
        self.assertTrue(texte.endswith(" Fin."), texte)

    def test_ajouter_etape_identifiant_suit_le_titre(self):
        self.onglet.selectionner(("etape", 0))
        self.fenetre.action_ajouter_etape.trigger()
        self.assertEqual(self.onglet.cle_courante(), ("etape", 1))
        self.panneau().champ_titre.textEdited.emit("Vidanger l'huile")
        etape = self.onglet.document.etapes[1]
        self.assertEqual(etape.identifiant, "vidanger-l-huile")
        self.assertEqual(len(self.onglet.document.etapes), 3)

    def test_renommer_identifiant_met_a_jour_les_references(self):
        self.onglet.selectionner(("etape", 0))
        champ = self.panneau().champ_identifiant
        champ.setText("consigner")
        champ.editingFinished.emit()
        document = self.onglet.document
        self.assertEqual(document.etapes[0].identifiant, "consigner")
        self.assertIn("[[etape:consigner]]", document.etapes[1].blocs[0].texte_source)
        self.assertEqual(self.onglet.diagnostics, [])

    def test_supprimer_puis_annuler(self):
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        self.onglet.selectionner(("etape", 0))
        with mock.patch.object(QMessageBox, "question",
                               return_value=QMessageBox.StandardButton.Yes):
            self.fenetre.action_supprimer.trigger()
        self.assertEqual(len(self.onglet.document.etapes), 1)
        self.onglet._valider()
        # La référence vers l'étape supprimée est signalée.
        self.assertTrue(any("consignation" in d.message for d in self.onglet.diagnostics))
        self.onglet.annuler()
        self.assertEqual(len(self.onglet.document.etapes), 2)

    def test_deplacer_etape(self):
        self.onglet.selectionner(("etape", 0))
        self.fenetre.action_descendre.trigger()
        self.assertEqual(self.onglet.cle_courante(), ("etape", 1))
        self.assertEqual([e.identifiant for e in self.onglet.document.etapes],
                         ["demontage-carter", "consignation"])
        self.assertFalse(self.fenetre.action_descendre.isEnabled())
        self.assertTrue(self.fenetre.action_monter.isEnabled())

    def test_enregistrer_et_relire(self):
        from mogen.lecteur import lire_fichier
        self.onglet.selectionner(("etape", 1))
        self.panneau().champ_titre.textEdited.emit("Déposer le carter")
        self.fenetre.action_enregistrer.trigger()
        self.assertFalse(self.onglet.est_modifie)
        # document.yaml réécrit dans le dossier de travail, puis archive reconstruite.
        self.assertEqual(lire_fichier(self.onglet.session.document).document,
                         self.onglet.document)
        self.assertIn("titre: Déposer le carter", texte_archive(self.chemin))
        # Notre propre écriture est reconnue : l'annulation est conservée.
        self.onglet._fichier_change()
        self.assertIsNotNone(self.onglet.annulation.libelle_annuler)

    def test_modification_exterieure_rechargee(self):
        texte = texte_archive(self.chemin)
        remplacer_document(self.chemin, texte.replace("Consigner la machine", "Titre externe"))
        self.onglet._fichier_change()
        self.assertEqual(self.onglet.document.etapes[0].titre, "Titre externe")
        self.assertFalse(self.onglet.est_modifie)


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestGenerationWord(unittest.TestCase):
    """Ctrl+G dans l'éditeur, avec le pack d'exemple."""

    def setUp(self):
        try:
            import docx  # noqa: F401
            import docxtpl  # noqa: F401
        except ImportError:
            self.skipTest("python-docx ou docxtpl absent")
        from mogen.pack import CataloguePacks
        self.contexte = ContexteFenetre(self)
        # Chaque archive dans son dossier : le Word est écrit à côté (D41).
        self.correct = self.contexte.copie(EXEMPLE_CORRECT)
        self.fautif = copier_ailleurs(self.contexte, EXEMPLE_FAUTIF, "fautif")
        dossier_packs = DOSSIER_PACKS_TEST
        self.fenetre = self.contexte.fenetre(
            catalogue=CataloguePacks(dossier_packs, "exemple"))

    def test_generer_apres_enregistrement(self):
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        onglet = self.fenetre.ouvrir(self.correct)
        onglet.modifier("Titre", lambda d: setattr(d.etapes[0], "titre", "Consigner"))
        with mock.patch.object(QMessageBox, "question",
                               return_value=QMessageBox.StandardButton.Save), \
                mock.patch.object(self.fenetre, "_proposer_ouverture") as proposition:
            sortie = self.fenetre.generer_word()
        self.assertEqual(sortie, self.correct.parent / "PRO-012_B.docx")
        self.assertTrue(sortie.is_file())
        self.assertFalse(onglet.est_modifie)  # enregistré avant de générer
        proposition.assert_called_once_with(sortie)

    def test_refus_si_erreurs(self):
        from unittest import mock
        from PySide6.QtWidgets import QMessageBox
        self.fenetre.ouvrir(self.fautif)
        with mock.patch.object(QMessageBox, "warning") as avertissement:
            self.assertIsNone(self.fenetre.generer_word())
        self.assertIn("18 erreur(s)", avertissement.call_args.args[2])
        self.assertFalse(list(self.fautif.parent.glob("*.docx")))

    def test_sans_pack_action_inactive(self):
        sans_pack = self.contexte.fenetre()
        # Un document ne s'ouvre que dans une fenêtre à la fois (verrou, D45) :
        # la seconde fenêtre reçoit une autre copie.
        sans_pack.ouvrir(copier_ailleurs(self.contexte, EXEMPLE_CORRECT, "autre"))
        self.assertFalse(sans_pack.action_generer.isEnabled())
        self.fenetre.ouvrir(self.correct)
        self.assertTrue(self.fenetre.action_generer.isEnabled())


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestPackParDocument(unittest.TestCase):
    """Choix du pack (D35) : deux packs installés, « exemple » et « procedure »."""

    def setUp(self):
        import shutil
        from mogen.pack import CataloguePacks
        self.contexte = ContexteFenetre(self)
        self.racine = self.contexte.dossier
        packs = self.racine / "packs"
        source = DOSSIER_PACKS_TEST / "exemple"
        shutil.copytree(source, packs / "exemple")
        shutil.copytree(source, packs / "procedure")
        structure = packs / "procedure" / "structure.yaml"
        texte = structure.read_text(encoding="utf-8")
        structure.write_text(texte.replace("nom: mode-operatoire", "nom: procedure")
                             .replace("revision: lettres", "revision: nombres"),
                             encoding="utf-8")
        self.chemin = self.contexte.copie(EXEMPLE_CORRECT)
        self.catalogue = CataloguePacks(packs, "exemple")
        self.fenetre = self.contexte.fenetre(catalogue=self.catalogue)

    def test_document_sans_cle_pack_par_defaut(self):
        onglet = self.fenetre.ouvrir(self.chemin)
        self.assertEqual(onglet.pack.nom, "exemple")
        self.assertEqual(onglet.diagnostics, [])
        self.assertEqual(self.fenetre.etiquette_pack.text(), "pack « exemple » (par défaut)")
        onglet.selectionner(("metadonnees",))
        liste = onglet.zone_panneau.widget().choix_pack
        self.assertEqual([liste.itemText(i) for i in range(liste.count())],
                         ["Par défaut (exemple)", "exemple", "procedure"])
        self.assertEqual(liste.currentIndex(), 0)

    def test_changer_de_pack_puis_annuler(self):
        onglet = self.fenetre.ouvrir(self.chemin)
        onglet.selectionner(("metadonnees",))  # la liste « Pack » est dans ce panneau
        onglet.changer_pack("procedure")
        self.assertEqual(onglet.document.pack, "procedure")
        self.assertEqual(onglet.pack.nom, "procedure")
        # Le type suit le pack ; les règles du nouveau pack s'appliquent
        # (révisions en nombres : « A », « B » refusés).
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "procedure")
        onglet._valider()
        self.assertTrue(any("révision" in d.message for d in onglet.diagnostics))
        self.assertEqual(onglet.zone_panneau.widget().choix_pack.currentText(), "procedure")
        # Ctrl+Z : retour au pack par défaut, sans erreur.
        self.fenetre.action_annuler.trigger()
        self.assertIsNone(onglet.document.pack)
        self.assertEqual(onglet.pack.nom, "exemple")
        onglet._valider()
        self.assertEqual(onglet.diagnostics, [])

    def test_cle_pack_enregistree(self):
        onglet = self.fenetre.ouvrir(self.chemin)
        onglet.changer_pack("procedure")
        onglet.enregistrer()
        lignes = texte_archive(self.chemin).splitlines()
        # Première clé du fichier, après les commentaires d'en-tête éventuels.
        self.assertEqual(next(l for l in lignes if l and not l.startswith("#")),
                         "pack: procedure")

    def test_pack_introuvable(self):
        remplacer_document(self.chemin, "pack: usine\n" + texte_archive(self.chemin))
        onglet = self.fenetre.ouvrir(self.chemin)
        self.assertIsNone(onglet.pack)
        erreurs = [d for d in onglet.diagnostics if d.est_erreur]
        self.assertEqual(len(erreurs), 1)
        self.assertIn("pack « usine » introuvable", erreurs[0].message)
        self.assertEqual(erreurs[0].position.ligne, 1)
        self.assertFalse(self.fenetre.action_generer.isEnabled())
        self.assertEqual(self.fenetre.etiquette_pack.text(), "pack « usine » introuvable")
        onglet.selectionner(("metadonnees",))
        liste = onglet.zone_panneau.widget().choix_pack
        self.assertEqual(liste.currentText(), "usine (introuvable sur ce poste)")
        # Choisir un pack installé corrige le document.
        onglet.changer_pack("exemple")
        onglet._valider()
        self.assertEqual(onglet.diagnostics, [])
        self.assertTrue(self.fenetre.action_generer.isEnabled())

    def test_dialogue_nouveau_document(self):
        from mogen.gui.fenetre_principale import DialogueNouveauDocument
        dialogue = DialogueNouveauDocument(self.fenetre, self.racine,
                                           self.catalogue.noms(), "exemple")
        self.assertEqual(dialogue.pack_choisi(), "exemple")
        dialogue.pack.setCurrentText("procedure")
        self.assertEqual(dialogue.pack_choisi(), "procedure")
        sans_choix = DialogueNouveauDocument(self.fenetre, self.racine)
        self.assertIsNone(sans_choix.pack_choisi())

    def test_nouveau_document_avec_pack(self):
        from unittest import mock
        from PySide6.QtWidgets import QDialog
        from mogen.gui import fenetre_principale as module
        vrai_dialogue = module.DialogueNouveauDocument

        def dialogue_rempli(*arguments):
            dialogue = vrai_dialogue(*arguments)
            dialogue.pack.setCurrentText("procedure")
            dialogue.reference.setText("PRO-200")
            dialogue.titre.setText("Essai")
            dialogue.auteur.setText("L. Exemple")
            dialogue.dossier.setText(str(self.racine))
            dialogue.exec = lambda: QDialog.DialogCode.Accepted
            return dialogue

        with mock.patch.object(module, "DialogueNouveauDocument", side_effect=dialogue_rempli):
            self.fenetre.nouveau_document()
        onglet = self.fenetre.onglet_courant
        self.assertEqual(onglet.document.pack, "procedure")
        self.assertEqual(onglet.document.metadonnees.valeurs["revision"], "01")
        self.assertEqual(onglet.document.metadonnees.valeurs["type"], "procedure")
        # Nouveau document : un fichier .mogen (D41) dans le dossier choisi.
        self.assertEqual(onglet.chemin.parent, self.racine)
        self.assertTrue(onglet.chemin.name.startswith("PRO-200_"))
        self.assertTrue(texte_archive(onglet.chemin).startswith("pack: procedure\n"))


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestArgumentsDemarrage(unittest.TestCase):
    """Fichiers ouverts au démarrage : le lanceur (mogen.exe…) n'est pas un document."""

    def test_lanceurs_et_dossiers_ecartes(self):
        from mogen.gui.application import fichiers_a_ouvrir
        with tempfile.TemporaryDirectory() as dossier:
            arguments = [r"D:\PortableApps\MOGen\mogen.exe", "MOGEN_GUI.BAT", dossier, "",
                         '"' + str(EXEMPLE_CORRECT) + '"', str(EXEMPLE_CORRECT),
                         "absent.mogen"]
            self.assertEqual(fichiers_a_ouvrir(arguments),
                             [EXEMPLE_CORRECT, Path("absent.mogen")])


if __name__ == "__main__":
    unittest.main()
