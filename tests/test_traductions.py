"""
test_traductions.py — Langue d'affichage et fichiers de traduction (D72).

Vérifie :

- le **choix de la langue** (``traduction.resoudre_langue``) : réglage
  explicite, automatique (langue de Windows si disponible, sinon anglais),
  noms de « locale » reconnus, langues disponibles d'après les dossiers ;
- la **traduction du cœur** (gettext) : anglais installé, retour au
  français, pluriels, constantes marquées ``N_`` ;
- le réglage ``langue`` de ``mogen.toml`` (lecture, refus, écriture par les
  Préférences, redémarrage annoncé) ;
- la **traduction de l'interface** (Qt) : boutons standard de Qt en français
  ou en anglais, textes de MOGen traduits, retour au français ;
- que les **fichiers livrés sont complets et à jour** : chaque texte du
  code est dans les fichiers de chaque langue, chacun est traduit, les
  fichiers compilés (``.qm``, ``.mo``) correspondent aux fichiers sources
  (``.ts``, ``.po``). **C'est ce test qui signale un texte ajouté au code
  sans traduction** : lancer alors ``traductions.bat extraire``, traduire,
  ``traductions.bat compiler`` ;
- deux erreurs de code faciles à commettre : ``_`` masqué par une variable
  jetable, et texte variable (f-string) donné à une fonction de traduction.

Les parties qui demandent PySide6 ou Babel sont ignorées s'ils manquent ;
la comparaison avec le code de l'interface demande ``lupdate`` (fourni avec
PySide6-Essentials).

Lancement : lancer_tests.bat (ou python tests/lancer_tests.py test_traductions)
"""

from __future__ import annotations

import ast
import gettext
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mogen import traduction
from mogen.config import charger_configuration, modifier_configuration, reglage_langue
from mogen.erreurs import ErreurConfiguration

#: Dossier principal de MOGen.
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent


def _charger_outil():
    """Module ``outils/traductions.py`` (hors package : chargé par son chemin)."""
    chemin = DOSSIER_PRINCIPAL / "outils" / "traductions.py"
    spec = importlib.util.spec_from_file_location("outil_traductions", chemin)
    module = importlib.util.module_from_spec(spec)
    # Enregistré avant exécution : les dataclasses du module le cherchent
    # dans sys.modules (annotations différées).
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


OUTIL = _charger_outil()

try:
    import babel  # noqa: F401
    BABEL = True
except ImportError:
    BABEL = False

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QTranslator
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QMessageBox
    QT = True
except ImportError:
    QT = False

RAISON_BABEL = "Babel absent : lancez installer_dependances.bat"
RAISON_QT = "PySide6 absent : lancez installer_dependances.bat"

#: Un texte du cœur traduit en anglais dans les fichiers livrés (message de
#: ``config`` pour une langue inconnue), pour vérifier la chaîne complète.
TEXTE_COEUR = "[interface] langue « {langue} » inconnue ; valeurs possibles : {possibles}."
TRADUCTION_COEUR = "[interface] unknown language “{langue}”; possible values: {possibles}."


def setUpModule() -> None:  # noqa: N802 (nom imposé par unittest)
    """Une seule application Qt pour tout le module (Qt l'exige)."""
    if QT:
        global APPLICATION
        APPLICATION = QApplication.instance() or QApplication([])


class BaseLangue(unittest.TestCase):
    """Remet le cœur en français après chaque test (les autres modules de tests
    comparent des messages en français)."""

    def setUp(self) -> None:
        self.addCleanup(traduction.installer, traduction.LANGUE_SOURCE)


# ---------------------------------------------------------------------------
# Choix de la langue
# ---------------------------------------------------------------------------

class TestChoixLangue(BaseLangue):

    DISPONIBLES = ("fr", "en")

    def resoudre(self, reglage, systeme):
        return traduction.resoudre_langue(reglage, systeme, self.DISPONIBLES)

    def test_reglage_explicite(self) -> None:
        self.assertEqual(self.resoudre("fr", "de"), "fr")
        self.assertEqual(self.resoudre("en", "fr"), "en")

    def test_automatique_regle_retenue(self) -> None:
        # Windows en français → français ; toute autre langue → anglais.
        self.assertEqual(self.resoudre("auto", "fr"), "fr")
        self.assertEqual(self.resoudre("auto", "en"), "en")
        self.assertEqual(self.resoudre("auto", "de"), "en")
        self.assertEqual(self.resoudre("auto", "ja"), "en")
        self.assertEqual(self.resoudre("auto", "zz"), "en")

    def test_langue_systeme_inconnue(self) -> None:
        with mock.patch.object(traduction, "langue_systeme", return_value=None):
            self.assertEqual(traduction.resoudre_langue("auto", None, self.DISPONIBLES), "en")

    def test_langue_reglee_plus_disponible(self) -> None:
        # Dossier « de » supprimé après coup : règle automatique.
        self.assertEqual(self.resoudre("de", "fr"), "fr")
        self.assertEqual(self.resoudre("de", "de"), "en")

    def test_langue_ajoutee_disponible_automatiquement(self) -> None:
        # Une 3e langue ajoutée (dossier) est choisie pour un Windows dans cette langue.
        self.assertEqual(traduction.resoudre_langue("auto", "de", ("fr", "en", "de")), "de")

    def test_noms_de_locale(self) -> None:
        code = traduction._code_depuis_nom
        self.assertEqual(code("fr_FR.UTF-8"), "fr")
        self.assertEqual(code("fr_CA"), "fr")
        self.assertEqual(code("en-US"), "en")
        self.assertEqual(code("French_France"), "fr")        # nom Windows
        self.assertEqual(code("German_Germany.1252"), "de")
        self.assertEqual(code("fr_FR:en_US"), "fr")          # LANGUAGE (liste)
        self.assertIsNone(code("C"))
        self.assertIsNone(code("C.UTF-8"))
        self.assertIsNone(code("POSIX"))
        self.assertIsNone(code(""))
        self.assertIsNone(code(None))

    @unittest.skipIf(os.name == "nt", "Windows : langue lue dans le système, pas dans "
                                      "l'environnement")
    def test_langue_systeme_par_l_environnement(self) -> None:
        with mock.patch.dict(os.environ, {"LANGUAGE": "", "LC_ALL": "", "LC_MESSAGES": "",
                                          "LANG": "fr_FR.UTF-8"}):
            self.assertEqual(traduction.langue_systeme(), "fr")
        with mock.patch.dict(os.environ, {"LANGUAGE": "de_DE", "LANG": "fr_FR.UTF-8"}):
            self.assertEqual(traduction.langue_systeme(), "de")

    def test_langues_disponibles_d_apres_les_dossiers(self) -> None:
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            # « ES » (majuscules) est refusé ; pas « EN » : sous Windows, les
            # noms de dossier ignorent la casse et « EN » serait « en ».
            for nom in ("en", "de", "__pycache__", "fr", "pt_BR", "ES"):
                (dossier / nom).mkdir()
            (dossier / "it").write_text("pas un dossier", encoding="utf-8")
            self.assertEqual(traduction.langues_disponibles(dossier), ("fr", "de", "en"))
            self.assertEqual(traduction.reglages_langue(dossier), ("auto", "fr", "de", "en"))
        self.assertEqual(traduction.langues_disponibles(Path("/dossier/absent")), ("fr",))

    def test_langues_livrees(self) -> None:
        self.assertEqual(traduction.langues_disponibles(), ("fr", "en"))
        self.assertEqual(traduction.nom_langue("en"), "English")
        self.assertEqual(traduction.nom_langue("fr"), "Français")
        self.assertEqual(traduction.nom_langue("xx"), "xx")


# ---------------------------------------------------------------------------
# Traduction du cœur (gettext)
# ---------------------------------------------------------------------------

class TestTraductionCoeur(BaseLangue):

    def test_francais_par_defaut(self) -> None:
        self.assertEqual(traduction.langue_active(), "fr")
        self.assertEqual(traduction._(TEXTE_COEUR), TEXTE_COEUR)

    def test_anglais_puis_retour_au_francais(self) -> None:
        traduction.installer("en")
        self.assertEqual(traduction.langue_active(), "en")
        self.assertEqual(traduction._(TEXTE_COEUR), TRADUCTION_COEUR)
        # Texte sans traduction : reste en français, sans erreur.
        self.assertEqual(traduction._("Texte inconnu du catalogue."),
                         "Texte inconnu du catalogue.")
        traduction.installer("fr")
        self.assertEqual(traduction._(TEXTE_COEUR), TEXTE_COEUR)

    def test_langue_sans_fichier(self) -> None:
        with tempfile.TemporaryDirectory() as temporaire:
            traduction.installer("de", Path(temporaire))
        self.assertEqual(traduction.langue_active(), "de")
        self.assertEqual(traduction._(TEXTE_COEUR), TEXTE_COEUR)

    def test_pluriel_francais(self) -> None:
        # Langue source : singulier pour 0 et 1 (« 0 erreur »).
        formes = [traduction.ngettext("{n} erreur", "{n} erreurs", n).format(n=n)
                  for n in (0, 1, 2, 10)]
        self.assertEqual(formes, ["0 erreur", "1 erreur", "2 erreurs", "10 erreurs"])

    def test_constante_marquee(self) -> None:
        self.assertEqual(traduction.N_(TEXTE_COEUR), TEXTE_COEUR)

    def test_message_de_configuration_traduit(self) -> None:
        with tempfile.TemporaryDirectory() as temporaire:
            toml = Path(temporaire) / "mogen.toml"
            toml.write_text("[interface]\nlangue = 'xx'\n", encoding="utf-8")
            traduction.installer("en")
            with self.assertRaises(ErreurConfiguration) as contexte:
                charger_configuration(toml)
        self.assertIn("unknown language “xx”; possible values: auto, fr, en.",
                      str(contexte.exception.diagnostics))


class TestCoeurEnAnglais(BaseLangue):
    """Messages du cœur en anglais, de bout en bout (partie 3 de D72) : la
    vérification de l'exemple vitrine (un exemple de chaque contrôle) par la
    ligne de commande, avec la typographie et les pluriels de l'anglais."""

    VITRINE = DOSSIER_PRINCIPAL / "exemples" / "EXP099_vitrine-du-validateur.mogen"

    def _verifier(self) -> str:
        """Lance « mogen verifier » sur l'exemple vitrine ; rend tout ce qui est affiché."""
        import contextlib
        import io
        from mogen import cli
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            cli.main(["verifier", str(self.VITRINE)])
        return sortie.getvalue()

    def test_diagnostics_en_anglais(self) -> None:
        traduction.installer("en")
        texte = self._verifier()
        # Séparateur à l'anglaise (« fichier:17: »), message traduit.
        self.assertIn("EXP099_vitrine-du-validateur.mogen:17: required metadata missing: "
                      "“auteur”.", texte)
        # Avertissement : préfixe traduit.
        self.assertIn(": warning: 1 empty line in a list: it is ignored", texte)
        # Contexte composé (« la figure 1 de l'étape 4 ») et pluriel.
        self.assertIn("figure 1 of step 4 has no title.", texte)
        self.assertIn("“points” must contain 2 points [x, y]", texte)
        # Liste de valeurs possibles avec « or ».
        self.assertIn("must be dessous or cote", texte)
        # Bilan : pluriels de l'anglais.
        self.assertRegex(texte, r"\d+ errors, \d+ warnings\.")
        # Plus aucun mot français propre à MOGen dans les messages (les noms
        # venus du pack, « Chapitre », « Mode opératoire »…, restent tels quels).
        for francais in (" : ", "« ", "introuvable", "doit être", "lignes vides"):
            self.assertNotIn(francais, texte, francais)

    def test_retour_au_francais(self) -> None:
        traduction.installer("en")
        traduction.installer("fr")
        texte = self._verifier()
        self.assertIn("EXP099_vitrine-du-validateur.mogen:17 : métadonnée obligatoire "
                      "absente : « auteur ».", texte)
        self.assertIn("avertissement : 1 ligne vide dans une liste", texte)


# ---------------------------------------------------------------------------
# Réglage « langue » de mogen.toml
# ---------------------------------------------------------------------------

class TestReglageLangue(BaseLangue):

    def setUp(self) -> None:
        super().setUp()
        temporaire = tempfile.TemporaryDirectory(prefix="mogen-langue-test-",
                                                 ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.toml = Path(temporaire.name) / "mogen.toml"

    def lire(self, texte: str):
        self.toml.write_text(texte, encoding="utf-8")
        return charger_configuration(self.toml)

    def test_defaut_automatique(self) -> None:
        self.assertEqual(self.lire("[packs]\ndossier = 'packs'\n").langue, "auto")
        self.assertEqual(reglage_langue(self.toml.parent / "absent.toml"), "auto")

    def test_valeurs_acceptees(self) -> None:
        self.assertEqual(self.lire("[interface]\nlangue = 'en'\n").langue, "en")
        self.assertEqual(self.lire("[interface]\nlangue = 'FR'\n").langue, "fr")
        self.assertEqual(self.lire("[interface]\nlangue = \"auto\"\n").langue, "auto")

    def test_valeur_refusee(self) -> None:
        with self.assertRaises(ErreurConfiguration) as contexte:
            self.lire("[interface]\nlangue = 'klingon'\n")
        self.assertIn("langue « klingon » inconnue", str(contexte.exception.diagnostics))
        with self.assertRaises(ErreurConfiguration):
            self.lire("[interface]\nlangue = 3\n")

    def test_reglage_lu_au_demarrage_sans_erreur(self) -> None:
        self.toml.write_text("[interface]\nlangue = 'en'\n", encoding="utf-8")
        self.assertEqual(reglage_langue(self.toml), "en")
        # mogen.toml invalide : langue automatique, sans exception (l'erreur
        # est signalée ensuite par la lecture normale).
        self.toml.write_text("[interface\nlangue = 'en'\n", encoding="utf-8")
        self.assertEqual(reglage_langue(self.toml), "auto")

    def test_ecriture(self) -> None:
        self.toml.write_text("[interface]\n# theme = \"systeme\"\n# langue = \"auto\"\n",
                             encoding="utf-8")
        configuration = modifier_configuration({("interface", "langue"): "en"}, self.toml)
        self.assertEqual(configuration.langue, "en")
        self.assertIn("langue = 'en'", self.toml.read_text(encoding="utf-8"))
        self.assertIn("# theme = \"systeme\"", self.toml.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Interface (Qt)
# ---------------------------------------------------------------------------

@unittest.skipUnless(QT, RAISON_QT)
class TestLangueInterface(BaseLangue):

    def setUp(self) -> None:
        super().setUp()
        from mogen.gui import langue
        self.langue = langue
        self.addCleanup(langue.desinstaller_langue, APPLICATION)

    def boutons(self) -> list[str]:
        boite = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                 | QDialogButtonBox.StandardButton.Cancel)
        self.addCleanup(boite.deleteLater)
        return [bouton.text() for bouton in boite.buttons()]

    def test_francais(self) -> None:
        charges = self.langue.installer_langue(APPLICATION, "fr")
        self.assertEqual(charges, ["qtbase_fr.qm"])
        self.assertIn("Annuler", self.boutons())
        self.assertEqual(traduction.langue_active(), "fr")

    def test_anglais(self) -> None:
        charges = self.langue.installer_langue(APPLICATION, "en")
        self.assertEqual(len(charges), 1)
        self.assertTrue(charges[0].endswith("interface.qm"))
        self.assertIn("Cancel", self.boutons())
        from PySide6.QtCore import QCoreApplication
        self.assertEqual(QCoreApplication.translate("Application", "MOGen — erreur interne"),
                         "MOGen — internal error")
        # Le cœur suit (diagnostics affichés dans les fenêtres).
        self.assertEqual(traduction.langue_active(), "en")
        self.assertEqual(traduction._(TEXTE_COEUR), TRADUCTION_COEUR)

    def test_retour_au_francais(self) -> None:
        self.langue.installer_langue(APPLICATION, "en")
        self.langue.installer_langue(APPLICATION, "fr")
        from PySide6.QtCore import QCoreApplication
        self.assertEqual(QCoreApplication.translate("Application", "MOGen — erreur interne"),
                         "MOGen — erreur interne")
        self.assertIn("Annuler", self.boutons())
        self.assertEqual(traduction._(TEXTE_COEUR), TEXTE_COEUR)

    def test_fichier_absent_sans_erreur(self) -> None:
        with tempfile.TemporaryDirectory() as temporaire:
            charges = self.langue.installer_langue(APPLICATION, "en", Path(temporaire))
        self.assertEqual(charges, [])
        self.assertIn("Cancel", self.boutons())   # Qt est en anglais d'origine

    def test_preferences_langue(self) -> None:
        from mogen.gui.dialogue_preferences import DialoguePreferences
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporaire:
            toml = Path(temporaire) / "mogen.toml"
            toml.write_text("[packs]\ndossier = 'packs'\n[interface]\n# langue = \"auto\"\n",
                            encoding="utf-8")
            boite = DialoguePreferences(None, charger_configuration(toml), ["exemple"], toml)
            self.addCleanup(boite.deleteLater)
            self.assertEqual([boite.langue.itemData(i) for i in range(boite.langue.count())],
                             ["auto", "fr", "en"])
            self.assertEqual(boite.langue.itemText(2), "English")
            self.assertEqual(boite.langue.currentData(), "auto")
            self.assertEqual(boite.changements(), {})
            boite.langue.setCurrentIndex(boite.langue.findData("en"))
            self.assertEqual(boite.changements(), {("interface", "langue"): "en"})
            with mock.patch.object(QMessageBox, "warning"):
                boite.accept()
            self.assertTrue(boite.redemarrage_necessaire)
            self.assertEqual(boite.nouvelle_configuration.langue, "en")
            self.assertIn("langue = 'en'", toml.read_text(encoding="utf-8"))

    def test_preferences_en_anglais(self) -> None:
        from mogen.gui.dialogue_preferences import DialoguePreferences
        self.langue.installer_langue(APPLICATION, "en")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporaire:
            toml = Path(temporaire) / "mogen.toml"
            boite = DialoguePreferences(None, charger_configuration(toml), ["exemple"], toml)
            self.addCleanup(boite.deleteLater)
            self.assertEqual(boite.langue.itemText(0), "Automatic (Windows language)")
            self.assertEqual(boite.langue.itemText(1), "Français")   # jamais traduit


@unittest.skipUnless(QT, RAISON_QT)
class TestEditeurEnAnglais(BaseLangue):
    """Partie 2 (1.7.0) : l'éditeur entier est traduit ; quelques textes témoins."""

    def setUp(self) -> None:
        super().setUp()
        from mogen.gui import langue
        from tests.exemples_mogen import ARCHIVE_CORRECTE, ContexteFenetre
        langue.installer_langue(APPLICATION, "en")
        self.addCleanup(langue.desinstaller_langue, APPLICATION)
        self.contexte = ContexteFenetre(self)
        self.fenetre = self.contexte.fenetre()
        self.document = self.contexte.copie(ARCHIVE_CORRECTE)

    def test_menus_et_accueil(self) -> None:
        menus = [action.text() for action in self.fenetre.menuBar().actions()]
        self.assertEqual(menus, ["&File", "&Edit", "&Help"])
        self.assertEqual(self.fenetre.action_enregistrer.text(), "&Save")

    def test_cartes_de_bloc(self) -> None:
        from PySide6.QtWidgets import QToolButton
        onglet = self.fenetre.ouvrir(self.document)
        self.assertIsNotNone(onglet)
        cle = ("etape", 0)
        self.assertTrue(onglet.selectionner(cle))
        APPLICATION.processEvents()
        textes = {bouton.text() for bouton in onglet.findChildren(QToolButton)}
        self.assertTrue({"B", "I", "U"} <= textes, textes)
        self.assertNotIn("G", textes)

    def test_preferences(self) -> None:
        from mogen.gui.dialogue_preferences import DialoguePreferences
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporaire:
            toml = Path(temporaire) / "mogen.toml"
            boite = DialoguePreferences(None, charger_configuration(toml), ["exemple"], toml)
            self.addCleanup(boite.deleteLater)
            self.assertEqual(boite.windowTitle(), "Preferences")
            self.assertEqual([boite.onglets.tabText(i) for i in range(boite.onglets.count())],
                             ["PDF conversion", "Documents", "Appearance"])
            self.assertEqual(boite.moteur.itemText(0), "Microsoft Word (driven by PowerShell)")


# ---------------------------------------------------------------------------
# Fichiers livrés : complets et à jour
# ---------------------------------------------------------------------------

class TestFichiersLivres(unittest.TestCase):
    """Fichiers de chaque langue livrée (``mogen/traductions/<code>/``)."""

    def langues(self) -> tuple[str, ...]:
        langues = OUTIL.langues_traduites()
        self.assertIn("en", langues)
        return langues

    @unittest.skipUnless(BABEL, RAISON_BABEL)
    def test_tout_est_traduit(self) -> None:
        for langue in self.langues():
            with self.subTest(langue=langue):
                etat = OUTIL.bilan(langue)
                self.assertEqual(etat.fichiers_absents, [], "fichiers absents")
                self.assertEqual(etat.interface_a_traduire, [],
                                 "textes de l'interface à traduire (Qt Linguist, puis "
                                 "traductions.bat compiler)")
                self.assertEqual(etat.coeur_a_traduire, [],
                                 "textes du cœur à traduire (mogen.po, puis "
                                 "traductions.bat compiler)")

    @unittest.skipUnless(BABEL, RAISON_BABEL)
    def test_coeur_a_jour_avec_le_code(self) -> None:
        dans_le_code = {message.id for message in OUTIL.textes_du_code_coeur() if message.id}
        for langue in self.langues():
            with self.subTest(langue=langue):
                livres = {message.id for message in OUTIL._lire_po(OUTIL.chemin_po(langue))
                          if message.id}
                self.assertEqual(sorted(map(str, dans_le_code - livres)), [],
                                 "textes du code absents de mogen.po : lancez "
                                 "traductions.bat extraire")
                self.assertEqual(sorted(map(str, livres - dans_le_code)), [],
                                 "textes de mogen.po disparus du code : lancez "
                                 "traductions.bat extraire")

    @unittest.skipUnless(BABEL, RAISON_BABEL)
    def test_mo_compile_depuis_le_po(self) -> None:
        for langue in self.langues():
            with self.subTest(langue=langue):
                with OUTIL.chemin_mo(langue).open("rb") as fichier:
                    compile_ = gettext.GNUTranslations(fichier)
                for message in OUTIL._lire_po(OUTIL.chemin_po(langue)):
                    if not message.id or message.fuzzy:
                        continue
                    if isinstance(message.id, tuple):
                        for nombre, attendu in ((1, message.string[0]), (2, message.string[1])):
                            self.assertEqual(compile_.ngettext(*message.id, nombre), attendu,
                                             "mogen.mo périmé : traductions.bat compiler")
                    else:
                        self.assertEqual(compile_.gettext(message.id), message.string,
                                         "mogen.mo périmé : traductions.bat compiler")

    @unittest.skipUnless(QT, RAISON_QT)
    def test_qm_compile_depuis_le_ts(self) -> None:
        for langue in self.langues():
            with self.subTest(langue=langue):
                traducteur = QTranslator()
                self.assertTrue(traducteur.load(str(OUTIL.chemin_qm(langue))))
                for message in OUTIL.lire_ts(OUTIL.chemin_ts(langue)):
                    if not (message.actif and message.traduit) or len(message.traductions) > 1:
                        continue
                    commentaire = message.commentaire or None
                    self.assertEqual(
                        traducteur.translate(message.contexte, message.source, commentaire),
                        message.traductions[0],
                        f"interface.qm périmé ({message.source!r}) : traductions.bat compiler")

    @unittest.skipUnless(QT and OUTIL.outil_qt("lupdate") is not None,
                         "lupdate introuvable (PySide6-Essentials)")
    def test_interface_a_jour_avec_le_code(self) -> None:
        # Fichier temporaire dans le dossier du fichier livré (chemins
        # « location » identiques), supprimé ensuite.
        cible = OUTIL.dossier_langue("en") / f".~verification-{os.getpid()}.ts"
        try:
            OUTIL.mettre_a_jour_interface("en", cible)
            dans_le_code = {m.cle for m in OUTIL.lire_ts(cible) if m.actif}
        finally:
            cible.unlink(missing_ok=True)
        for langue in self.langues():
            with self.subTest(langue=langue):
                livres = {m.cle for m in OUTIL.lire_ts(OUTIL.chemin_ts(langue)) if m.actif}
                self.assertEqual(sorted(dans_le_code - livres), [],
                                 "textes de l'interface absents de interface.ts : lancez "
                                 "traductions.bat extraire")
                self.assertEqual(sorted(livres - dans_le_code), [],
                                 "textes de interface.ts disparus du code : lancez "
                                 "traductions.bat extraire")


# ---------------------------------------------------------------------------
# Erreurs de code faciles à commettre
# ---------------------------------------------------------------------------

#: Fonctions de traduction : nom → position de l'argument (des arguments)
#: qui doit être un texte fixe.
FONCTIONS_TRADUCTION = {"_": (0,), "N_": (0,), "ngettext": (0, 1), "tr": (0,),
                        "translate": (1,), "QT_TRANSLATE_NOOP": (1,), "QT_TR_NOOP": (0,)}


def _modules_mogen() -> list[Path]:
    """Tous les fichiers Python du package ``mogen``."""
    return sorted((DOSSIER_PRINCIPAL / "mogen").rglob("*.py"))


def _nom_appel(noeud: ast.Call) -> str | None:
    """Nom de la fonction appelée (``_``, ``self.tr`` → « tr »…)."""
    if isinstance(noeud.func, ast.Name):
        return noeud.func.id
    if isinstance(noeud.func, ast.Attribute):
        return noeud.func.attr
    return None


class TestCodeTraduisible(unittest.TestCase):

    def test_underscore_jamais_masque(self) -> None:
        """Dans un module qui importe ``_``, aucune variable ne s'appelle ``_``."""
        fautes = []
        for chemin in _modules_mogen():
            arbre = ast.parse(chemin.read_text(encoding="utf-8"))
            importe = any(isinstance(n, ast.ImportFrom) and any(a.name == "_" for a in n.names)
                          for n in ast.walk(arbre))
            if not importe:
                continue
            for noeud in ast.walk(arbre):
                if isinstance(noeud, ast.Name) and noeud.id == "_" and isinstance(
                        noeud.ctx, ast.Store):
                    fautes.append(f"{chemin.relative_to(DOSSIER_PRINCIPAL)}:{noeud.lineno}")
                elif isinstance(noeud, ast.arg) and noeud.arg == "_":
                    fautes.append(f"{chemin.relative_to(DOSSIER_PRINCIPAL)}:{noeud.lineno}")
        self.assertEqual(fautes, [], "variable « _ » qui masque la fonction de traduction")

    def test_textes_fixes(self) -> None:
        """Pas de f-string ni de « + » dans un texte à traduire : le texte cherché
        dans le catalogue serait différent à chaque fois (jamais traduit)."""
        fautes = []
        for chemin in _modules_mogen():
            arbre = ast.parse(chemin.read_text(encoding="utf-8"))
            for noeud in ast.walk(arbre):
                if not isinstance(noeud, ast.Call):
                    continue
                nom = _nom_appel(noeud)
                positions = FONCTIONS_TRADUCTION.get(nom)
                if positions is None:
                    continue
                if nom == "translate" and not (
                        noeud.args and isinstance(noeud.args[0], ast.Constant)
                        and isinstance(noeud.args[0].value, str)):
                    continue   # autre « translate » (déplacement d'un dessin…)
                for position in positions:
                    if position < len(noeud.args) and isinstance(
                            noeud.args[position], (ast.JoinedStr, ast.BinOp)):
                        fautes.append(f"{chemin.relative_to(DOSSIER_PRINCIPAL)}:{noeud.lineno}")
        self.assertEqual(fautes, [], "texte variable donné à une fonction de traduction")


if __name__ == "__main__":
    unittest.main()
