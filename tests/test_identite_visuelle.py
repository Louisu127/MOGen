"""
test_identite_visuelle.py — Identité visuelle de l'éditeur (D70) : couleurs,
feuille de style, icônes Lucide, logo.

Vérifie :
- ``apparence`` : teintes claire et sombre (couleur d'identité sarcelle,
  contraste du texte), palette Qt (sélection = couleur d'identité), feuille
  de style (couleurs du thème, bouton principal, croix des onglets),
  Fusion dans les deux thèmes, ``style_de_base`` malgré la feuille de style,
  ``marquer_principal``, copie colorée d'une icône pour la feuille de style ;
- ``icones`` : chaque nom MOGen a son fichier, icône inconnue = icône vide
  (pas d'exception), couleur par rôle et par thème, **recoloration au
  changement de thème** sans recréer l'icône, élément désactivé atténué,
  image nette à l'échelle 2, logo lisible, licence Lucide livrée ;
- fenêtre : icônes des actions et des menus, actions d'ajout (propriété
  ``mogen_ajout``, texte court sans « + »), barres au-dessus de l'arbre
  (ajouts : icône et texte ; autres : icône seule), bouton principal de
  l'accueil, icônes des lignes de l'arbre et des diagnostics, boutons des
  cartes de blocs en icône seule (texte gardé pour les lecteurs d'écran).

Lancement : tests.bat test_identite_visuelle
"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtGui import QColor, QIcon, QPalette
    from PySide6.QtWidgets import QApplication, QPushButton, QToolBar, QToolButton
    import ruamel.yaml  # noqa: F401
    DISPONIBLE = True
except ImportError:
    DISPONIBLE = False

RAISON = "PySide6 ou ruamel.yaml absent : lancez installer_dependances.bat"


def setUpModule():  # noqa: N802 (nom imposé par unittest)
    """Une seule application Qt pour tout le module (Qt l'exige) ; fenêtres
    des modules précédents libérées."""
    if DISPONIBLE:
        global APPLICATION
        APPLICATION = QApplication.instance() or QApplication([])
        # Ce module change de thème : fenêtres des modules précédents
        # détruites d'abord (sinon plusieurs minutes, voir exemples_mogen).
        from tests.exemples_mogen import liberer_fenetres_restantes
        liberer_fenetres_restantes()


def couleur_centrale(icone: "QIcon", mode=None) -> "QColor":
    """Couleur du pixel le plus opaque d'une icône dessinée en 32 × 32.

    Les icônes Lucide sont au trait : le centre peut être vide ; on cherche
    donc le pixel le plus couvert, dont la couleur est celle du trait.
    """
    mode = mode if mode is not None else QIcon.Mode.Normal
    image = icone.pixmap(QSize(32, 32), mode).toImage()
    meilleur, couleur = -1, QColor()
    for x in range(32):
        for y in range(32):
            pixel = image.pixelColor(x, y)
            if pixel.alpha() > meilleur:
                meilleur, couleur = pixel.alpha(), pixel
    return couleur


def ecart(a: "QColor", b: str) -> int:
    """Écart maximal entre deux couleurs, composante par composante."""
    c = QColor(b)
    return max(abs(a.red() - c.red()), abs(a.green() - c.green()), abs(a.blue() - c.blue()))


def luminance(code: str) -> float:
    """Luminance relative (WCAG) d'une couleur #rrggbb."""
    c = QColor(code)

    def canal(v: int) -> float:
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * canal(c.red()) + 0.7152 * canal(c.green()) + 0.0722 * canal(c.blue())


def contraste(a: str, b: str) -> float:
    """Rapport de contraste WCAG entre deux couleurs."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestApparence(unittest.TestCase):
    """Couleurs, palette, feuille de style."""

    def setUp(self) -> None:
        from mogen.gui import apparence
        self.apparence = apparence
        self.addCleanup(APPLICATION.setStyleSheet, "")  # voir test_preferences
        self.addCleanup(apparence.appliquer_apparence, APPLICATION, "clair", 0)

    def test_couleur_identite(self) -> None:
        a = self.apparence
        self.assertEqual(a.COULEUR_IDENTITE, "#0e7c86")
        self.assertEqual(a.TEINTES_CLAIR.accent, a.COULEUR_IDENTITE)
        self.assertEqual(a.TEINTES_SOMBRE.accent, a.COULEUR_IDENTITE)

    def test_contrastes(self) -> None:
        for t in (self.apparence.TEINTES_CLAIR, self.apparence.TEINTES_SOMBRE):
            with self.subTest(fond=t.fond):
                self.assertGreaterEqual(contraste(t.texte, t.base), 7)
                self.assertGreaterEqual(contraste(t.texte, t.selection), 7)
                # Texte blanc du bouton principal sur la couleur d'identité.
                self.assertGreaterEqual(contraste("#ffffff", t.accent), 4.5)
                # Icônes de structure lisibles sur le fond des listes.
                self.assertGreaterEqual(contraste(t.accent_vif, t.base), 3)

    def test_fusion_dans_les_deux_themes(self) -> None:
        a = self.apparence
        for theme in ("clair", "sombre", "clair"):
            with self.subTest(theme=theme):
                self.assertEqual(a.appliquer_apparence(APPLICATION, theme), theme)
                self.assertEqual(a.style_de_base(APPLICATION).lower(), "fusion")
                self.assertEqual(a.teintes_courantes(), a.teintes_du_theme(theme))

    def test_palette_et_feuille_suivent_le_theme(self) -> None:
        a = self.apparence
        a.appliquer_apparence(APPLICATION, "sombre")
        palette = APPLICATION.palette()
        self.assertEqual(palette.color(QPalette.ColorRole.Highlight).name(), a.COULEUR_IDENTITE)
        self.assertEqual(palette.color(QPalette.ColorRole.Base).name(), a.TEINTES_SOMBRE.base)
        self.assertIn(a.TEINTES_SOMBRE.selection, APPLICATION.styleSheet())
        a.appliquer_apparence(APPLICATION, "clair")
        self.assertEqual(APPLICATION.palette().color(QPalette.ColorRole.Window).name(),
                         a.TEINTES_CLAIR.fond)
        self.assertIn(a.TEINTES_CLAIR.selection, APPLICATION.styleSheet())

    def test_feuille_de_style(self) -> None:
        feuille = self.apparence.feuille_de_style(self.apparence.TEINTES_CLAIR)
        self.assertIn('QPushButton[principal="true"]', feuille)
        self.assertIn("QLabel#titreAccueil", feuille)
        self.assertIn("QTabBar::close-button", feuille)
        # Pas de taille de police : réglage « taille_texte » respecté.
        self.assertNotIn("font-size", feuille)
        # Listes déroulantes non habillées (leur flèche disparaîtrait).
        self.assertNotIn("QComboBox", feuille)

    def test_image_pour_style(self) -> None:
        from pathlib import Path
        chemin = self.apparence.image_pour_style("x", "#123456")
        self.assertTrue(chemin.endswith("x_123456.svg"))
        texte = Path(chemin).read_text(encoding="utf-8")
        self.assertIn("#123456", texte)
        self.assertNotIn("currentColor", texte)
        self.assertNotIn("\\", chemin)
        self.assertEqual(self.apparence.image_pour_style("icone-inexistante", "#000000"), "")

    def test_marquer_principal(self) -> None:
        bouton = QPushButton("Créer")
        self.apparence.marquer_principal(bouton)
        self.assertTrue(bouton.property("principal"))


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestIcones(unittest.TestCase):
    """Jeu d'icônes Lucide et logo."""

    def setUp(self) -> None:
        from mogen.gui import apparence, icones
        self.apparence, self.icones = apparence, icones
        self.addCleanup(APPLICATION.setStyleSheet, "")
        self.addCleanup(apparence.appliquer_apparence, APPLICATION, "clair", 0)
        apparence.appliquer_apparence(APPLICATION, "clair")

    def test_chaque_nom_a_son_fichier(self) -> None:
        for nom, fichier in self.icones.FICHIERS.items():
            with self.subTest(nom=nom):
                self.assertTrue((self.icones.DOSSIER_ICONES / f"{fichier}.svg").is_file())
                self.assertFalse(self.icones.icone(nom).isNull())

    def test_seuls_les_fichiers_utilises_sont_livres(self) -> None:
        utilises = set(self.icones.FICHIERS.values()) | {"mogen"}
        livres = {p.stem for p in self.icones.DOSSIER_ICONES.glob("*.svg")}
        self.assertEqual(livres - utilises, set())
        self.assertTrue((self.icones.DOSSIER_ICONES / "LICENCE-lucide.txt").is_file())

    def test_icone_inconnue_vide(self) -> None:
        self.assertTrue(self.icones.icone("n'existe pas").isNull())
        # Rôle inconnu : traité comme « normal », sans exception.
        self.assertFalse(self.icones.icone("ajouter", "fuchsia").isNull())

    def test_couleur_par_role(self) -> None:
        t = self.apparence.TEINTES_CLAIR
        i = self.icones
        self.assertLess(ecart(couleur_centrale(i.icone("ajouter")), t.icone), 40)
        self.assertLess(ecart(couleur_centrale(i.icone("chapitre", "accent")), t.accent_vif), 40)
        self.assertLess(ecart(couleur_centrale(i.icone("nouveau", "blanc")), "#ffffff"), 40)
        self.assertLess(ecart(couleur_centrale(i.icone("erreur", "erreur")), t.erreur), 40)
        desactivee = couleur_centrale(i.icone("ajouter"), QIcon.Mode.Disabled)
        self.assertLess(ecart(desactivee, t.texte_desactive), 40)

    def test_recoloration_au_changement_de_theme(self) -> None:
        icone = self.icones.icone("ajouter")  # créée une seule fois
        self.assertLess(ecart(couleur_centrale(icone), self.apparence.TEINTES_CLAIR.icone), 40)
        self.apparence.appliquer_apparence(APPLICATION, "sombre")
        self.assertLess(ecart(couleur_centrale(icone), self.apparence.TEINTES_SOMBRE.icone), 40)

    def test_image_nette_a_l_echelle_2(self) -> None:
        image = self.icones.icone("ajouter").pixmap(QSize(16, 16), 2.0)
        self.assertEqual(image.size(), QSize(32, 32))
        self.assertEqual(image.devicePixelRatio(), 2.0)

    def test_logo(self) -> None:
        logo = self.icones.logo()
        self.assertFalse(logo.isNull())
        # Fond sarcelle au centre du bord gauche du carré arrondi.
        image = logo.pixmap(QSize(64, 64)).toImage()
        self.assertLess(ecart(image.pixelColor(6, 32), self.apparence.COULEUR_IDENTITE), 10)

    def test_poser(self) -> None:
        bouton = QToolButton()
        bouton.setText("↑")
        self.icones.poser(bouton, "monter", icone_seule=True)
        self.assertFalse(bouton.icon().isNull())
        self.assertEqual(bouton.text(), "↑")
        self.assertEqual(bouton.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonIconOnly)


@unittest.skipUnless(DISPONIBLE, RAISON)
class TestFenetre(unittest.TestCase):
    """Icônes posées dans la fenêtre, l'arbre, les cartes et les diagnostics."""

    def setUp(self) -> None:
        from tests.exemples_mogen import ARCHIVE_CORRECTE, ARCHIVE_FAUTIVE, ContexteFenetre
        self.contexte = ContexteFenetre(self)
        self.fenetre = self.contexte.fenetre()
        self.correct = self.contexte.copie(ARCHIVE_CORRECTE)
        self.fautif = ARCHIVE_FAUTIVE

    def test_actions_avec_icones(self) -> None:
        f = self.fenetre
        for action in (f.action_nouveau, f.action_ouvrir, f.action_enregistrer,
                       f.action_generer, f.action_generer_pdf, f.action_diffuser,
                       f.action_preferences, f.action_annuler, f.action_retablir,
                       f.action_bibliotheque, *f.actions_arbre):
            with self.subTest(action=action.text()):
                self.assertFalse(action.icon().isNull())

    def test_actions_d_ajout(self) -> None:
        f = self.fenetre
        f.ouvrir(self.correct)
        for action in (f.action_ajouter_etape, f.action_ajouter_section):
            self.assertTrue(action.property("mogen_ajout"))
            self.assertTrue(action.text().startswith("+ "))        # menus : « + Étape »
            self.assertFalse(action.iconText().startswith("+"))    # barre : icône + nom
        self.assertEqual(f.action_ajouter_etape.iconText(),
                         f.action_ajouter_etape.text()[2:])

    def test_barres_au_dessus_de_l_arbre(self) -> None:
        onglet = self.fenetre.ouvrir(self.correct)
        barres = onglet.findChildren(QToolBar)
        styles = [b.toolButtonStyle() for b in barres]
        self.assertIn(Qt.ToolButtonStyle.ToolButtonTextBesideIcon, styles)  # ajouts
        self.assertIn(Qt.ToolButtonStyle.ToolButtonIconOnly, styles)        # ⧉ ✕ ↑ ↓

    def test_accueil(self) -> None:
        accueil = self.fenetre.accueil
        self.assertTrue(accueil.bouton_nouveau.property("principal"))
        self.assertFalse(accueil.bouton_nouveau.icon().isNull())
        self.assertFalse(accueil.bouton_ouvrir.icon().isNull())

    def test_arbre_et_diagnostics(self) -> None:
        from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItemIterator
        onglet = self.fenetre.ouvrir(self.correct)
        arbre = onglet.findChildren(QTreeWidget)[0]
        iterateur = QTreeWidgetItemIterator(arbre)
        sans_icone = []
        while iterateur.value():
            if iterateur.value().icon(0).isNull():
                sans_icone.append(iterateur.value().text(0))
            iterateur += 1
        self.assertEqual(sans_icone, [])
        fautif = self.fenetre.ouvrir(self.contexte.copie(self.fautif))
        self.assertGreater(fautif.liste_diagnostics.count(), 0)
        self.assertFalse(fautif.liste_diagnostics.item(0).icon().isNull())

    def test_boutons_des_cartes(self) -> None:
        onglet = self.fenetre.ouvrir(self.correct)
        onglet.selectionner(("etape", 0))
        boutons = {b.text(): b for b in onglet.findChildren(QToolButton) if b.isVisibleTo(onglet)}
        for texte in ("↑", "↓", "⧉", "✕", "•", "1."):
            with self.subTest(bouton=texte):
                self.assertIn(texte, boutons)
                self.assertFalse(boutons[texte].icon().isNull())
                self.assertEqual(boutons[texte].toolButtonStyle(),
                                 Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.assertTrue(boutons[texte].toolTip())


if __name__ == "__main__":
    unittest.main()
