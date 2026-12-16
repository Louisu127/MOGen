r"""
Tests de mogen/balisage.py — analyse, diagnostics et aller-retour.

Lancement (depuis le dossier MOGen) :
    python -m unittest discover -s tests -v

Organisation :
- TestAnalyse        : chaque élément de syntaxe, cas simples.
- TestRegleEspaces   : symboles isolés laissés tels quels (« ~ 5 mm »).
- TestEchappement    : « \* », chemins Windows.
- TestReferences     : [[etape:x]], [[doc:R]] (D50), ancienne forme [[doc:R#x]],
                       formes invalides.
- TestDiagnostics    : messages et positions des erreurs.
- TestSerialisation  : réécriture lisible.
- TestAllerRetour    : analyser(serialiser(x)) == x sur des milliers de
                       contenus tirés au hasard (graine fixe, reproductible).
"""

import random
import unittest

from mogen.balisage import analyser, fusionner_segments, serialiser
from mogen.erreurs import Position
from mogen.modele import Reference, Segment, Style

G, I, S, E, N = Style.GRAS, Style.ITALIQUE, Style.SOULIGNE, Style.EXPOSANT, Style.INDICE


def seg(texte, *styles):
    """Raccourci : segment avec les styles donnés."""
    return Segment(texte, frozenset(styles))


def contenu(texte):
    """Analyse un texte et vérifie qu'il n'y a aucun diagnostic."""
    resultat = analyser(texte)
    if resultat.diagnostics:
        raise AssertionError(f"diagnostics inattendus pour {texte!r} :\n{resultat.diagnostics}")
    return resultat.contenu


class TestAnalyse(unittest.TestCase):

    def test_texte_simple(self):
        self.assertEqual(contenu("Couper l'alimentation."), [seg("Couper l'alimentation.")])

    def test_vide(self):
        self.assertEqual(contenu(""), [])

    def test_chaque_style(self):
        cas = {"**a**": G, "*a*": I, "__a__": S, "^a^": E, "~a~": N}
        for texte, style in cas.items():
            with self.subTest(texte=texte):
                self.assertEqual(contenu(texte), [seg("a", style)])

    def test_exemple_architecture(self):
        self.assertEqual(
            contenu("Desserrer les **4 vis M8** (couple 25 N·m)."),
            [seg("Desserrer les "), seg("4 vis M8", G), seg(" (couple 25 N·m).")],
        )
        self.assertEqual(contenu("120 mm^2^"), [seg("120 mm"), seg("2", E)])
        self.assertEqual(contenu("H~2~O"), [seg("H"), seg("2", N), seg("O")])

    def test_imbrication(self):
        self.assertEqual(contenu("**a *b* c**"),
                         [seg("a ", G), seg("b", G, I), seg(" c", G)])

    def test_triple_asterisque(self):
        self.assertEqual(contenu("***a***"), [seg("a", G, I)])

    def test_chevauchement_accepte(self):
        # Règle de bascule : les passages peuvent se croiser.
        self.assertEqual(contenu("**a *b** c*"),
                         [seg("a ", G), seg("b", G, I), seg(" c", I)])

    def test_souligne_n_est_pas_gras(self):
        self.assertEqual(contenu("__a__"), [seg("a", S)])

    def test_tiret_bas_isole(self):
        self.assertEqual(contenu("nom_du_fichier"), [seg("nom_du_fichier")])

    def test_multiligne(self):
        self.assertEqual(contenu("**a\nb**"), [seg("a\nb", G)])


class TestRegleEspaces(unittest.TestCase):
    """Un symbole entouré d'espaces reste du texte (règle 2)."""

    def test_symboles_isoles(self):
        for texte in ("~ 5 mm", "2 * 3 = 6", "a ^ b", "x ** y", "fin *", "* début"):
            with self.subTest(texte=texte):
                self.assertEqual(contenu(texte), [seg(texte)])

    def test_symbole_isole_dans_passage(self):
        self.assertEqual(contenu("*a * b*"), [seg("a * b", I)])

    def test_fermant_precede_d_espace_ne_ferme_pas(self):
        # « **a ** » : le second ** ne peut pas fermer → passage non fermé.
        resultat = analyser("**a **")
        self.assertTrue(resultat.diagnostics.contient_erreurs)


class TestEchappement(unittest.TestCase):

    def test_caracteres_speciaux(self):
        self.assertEqual(contenu(r"\*\*pas gras\*\*"), [seg("**pas gras**")])
        self.assertEqual(contenu(r"5\~6 mm"), [seg("5~6 mm")])
        self.assertEqual(contenu(r"\[\[etape:x]]"), [seg("[[etape:x]]")])
        self.assertEqual(contenu(r"a\\b"), [seg("a\\b")])

    def test_chemin_windows(self):
        texte = r"Fichier D:\PortableApps\notice.pdf"
        self.assertEqual(contenu(texte), [seg(texte)])

    def test_barre_finale(self):
        self.assertEqual(contenu("fin\\"), [seg("fin\\")])


class TestReferences(unittest.TestCase):

    def test_etape(self):
        self.assertEqual(
            contenu("voir [[etape:consignation]]."),
            [seg("voir "), Reference("consignation"), seg(".")],
        )

    def test_document(self):
        # D50 : référence à un document entier, sans étape.
        self.assertEqual(contenu("voir [[doc:DOC012]]"),
                         [seg("voir "), Reference("", document="DOC012")])

    def test_document_ancienne_forme(self):
        # Forme réservée par D8 : lue sans erreur, l'étape est gardée (D26) ;
        # le validateur avertit qu'elle est ignorée.
        resultat = analyser("[[doc:PRO-012#serrage]]")
        self.assertFalse(resultat.diagnostics)
        self.assertEqual(resultat.contenu, [Reference("serrage", document="PRO-012")])

    def test_espaces_toleres(self):
        self.assertEqual(contenu("[[ etape:a ]]"), [Reference("a")])

    def test_style_herite(self):
        self.assertEqual(contenu("**voir [[etape:a]]**"),
                         [seg("voir ", G), Reference("a", styles=frozenset({G}))])

    def test_pas_de_balisage_dans_reference(self):
        # Le contenu d'une référence n'est pas analysé : « ** » n'ouvre rien.
        resultat = analyser("[[etape:**a]] fin")
        self.assertEqual(resultat.contenu[0], Reference("**a"))

    def test_crochet_simple(self):
        self.assertEqual(contenu("[note] et ]]"), [seg("[note] et ]]")])

    def test_mal_formees(self):
        for texte in ("[[etap:a]]", "[[]]", "[[etape:]]", "[[etape:a b]]",
                      "[[doc:]]", "[[doc:#a]]", "[[doc:DOC 012]]"):
            with self.subTest(texte=texte):
                resultat = analyser(texte)
                self.assertTrue(resultat.diagnostics.contient_erreurs)
                # Le texte fautif est conservé, rien n'est perdu.
                self.assertEqual(resultat.contenu, [seg(texte)])

    def test_non_fermee(self):
        resultat = analyser("voir [[etape:a")
        self.assertTrue(resultat.diagnostics.contient_erreurs)
        self.assertEqual(resultat.contenu, [seg("voir [[etape:a")])


class TestDiagnostics(unittest.TestCase):

    def test_passage_non_ferme_position(self):
        resultat = analyser("Surface de 120 mm^2.")
        (diag,) = list(resultat.diagnostics)
        self.assertEqual(diag.position, Position(None, 1, 18))  # le « ^ »
        self.assertIn("exposant", diag.message)
        self.assertIn(r"\^", diag.message)  # propose l'échappement

    def test_position_avec_origine(self):
        origine = Position("PRO-012.mogen.yaml", 40, 15)
        resultat = analyser("abc **d", origine)
        (diag,) = list(resultat.diagnostics)
        self.assertEqual(str(diag.position), "PRO-012.mogen.yaml:40:19")

    def test_position_ligne_suivante_sans_colonne(self):
        origine = Position("f.yaml", 40, 15)
        resultat = analyser("ligne 1\nligne **2", origine)
        (diag,) = list(resultat.diagnostics)
        self.assertEqual(diag.position, Position("f.yaml", 41, None))

    def test_position_reference(self):
        resultat = analyser("ab\ncd [[etape:x]]", Position("f.yaml", 10))
        reference = resultat.contenu[-1]
        self.assertEqual(reference.position, Position("f.yaml", 11, None))

    def test_exposant_et_indice(self):
        resultat = analyser("^a~b~^")
        self.assertTrue(resultat.diagnostics.contient_erreurs)
        self.assertIn("combinés", resultat.diagnostics.erreurs[0].message)

    def test_plusieurs_erreurs_signalees(self):
        # L'analyse ne s'arrête pas à la première erreur.
        resultat = analyser("**a [[x]] ^b")
        self.assertEqual(len(resultat.diagnostics.erreurs), 3)


class TestSerialisation(unittest.TestCase):

    def test_simple(self):
        self.assertEqual(
            serialiser([seg("Desserrer les "), seg("4 vis M8", G),
                        seg(", voir "), Reference("consignation"), seg(".")]),
            "Desserrer les **4 vis M8**, voir [[etape:consignation]].",
        )

    def test_reference_externe(self):
        self.assertEqual(serialiser([Reference("", "DOC012")]), "[[doc:DOC012]]")
        # Ancienne forme réécrite telle quelle (rien n'est perdu à l'enregistrement).
        self.assertEqual(serialiser([Reference("a", "PRO-1")]), "[[doc:PRO-1#a]]")
        texte = "voir [[doc:DOC012]] et **[[doc:MO003]]**"
        self.assertEqual(serialiser(analyser(texte).contenu), texte)

    def test_echappement_minimal(self):
        # Rien d'échappé quand ce n'est pas nécessaire.
        for texte in ("2 * 3", "~ 5 mm", "nom_fichier", r"D:\Dossier", "[note]"):
            with self.subTest(texte=texte):
                self.assertEqual(serialiser([seg(texte)]), texte)

    def test_echappement_necessaire(self):
        self.assertEqual(serialiser([seg("a*b")]), r"a\*b")
        self.assertEqual(serialiser([seg("__init__")]), r"\_\_init\_\_")
        self.assertEqual(serialiser([seg("[[x]]")]), r"\[[x]]")

    def test_espaces_au_bord_sortis_du_balisage(self):
        self.assertEqual(serialiser([seg("a "), seg(" b ", G), seg(" c")]), "a  **b**  c")

    def test_espace_non_style_entre_deux_passages(self):
        texte = serialiser([seg("a", S), seg(" "), seg("b", S)])
        self.assertEqual(texte, "__a__ __b__")

    def test_styles_imbriques_lisibles(self):
        self.assertEqual(serialiser([seg("a", G, S)]), "**__a__**")


class TestAllerRetour(unittest.TestCase):
    """analyser(serialiser(x)) redonne x, sans diagnostic."""

    # Alphabet volontairement piégeux : tous les caractères spéciaux, espaces,
    # retours à la ligne, crochets, lettres accentuées.
    ALPHABET = list("ab é") + list("*_^~[]\\") + [" ", "\n", "#", ":"]
    STYLES = [G, I, S, E, N]

    def _texte_aleatoire(self, aleatoire, avec_bords_espaces):
        texte = "".join(aleatoire.choice(self.ALPHABET)
                        for _ in range(aleatoire.randint(1, 8)))
        if not avec_bords_espaces:
            texte = texte.strip()
        return texte

    def _contenu_aleatoire(self, aleatoire):
        elements = []
        for _ in range(aleatoire.randint(0, 6)):
            if aleatoire.random() < 0.15:
                styles = self._styles_aleatoires(aleatoire)
                if aleatoire.random() < 0.5:
                    elements.append(Reference("etape-a", styles=styles))
                else:
                    elements.append(Reference("x1", document="PRO-1", styles=styles))
                continue
            styles = self._styles_aleatoires(aleatoire)
            # Limite documentée : pas d'espace au bord d'un passage stylé.
            texte = self._texte_aleatoire(aleatoire, avec_bords_espaces=not styles)
            if texte:
                elements.append(Segment(texte, styles))
        return elements

    def _styles_aleatoires(self, aleatoire):
        styles = {s for s in self.STYLES if aleatoire.random() < 0.3}
        # Exposant + indice est une erreur par conception : exclu ici.
        if E in styles and N in styles:
            styles.discard(N)
        return frozenset(styles)

    def test_aleatoire(self):
        aleatoire = random.Random(20261027)
        for essai in range(5000):
            elements = self._contenu_aleatoire(aleatoire)
            texte = serialiser(elements)
            resultat = analyser(texte)
            with self.subTest(essai=essai, texte=texte):
                self.assertFalse(resultat.diagnostics, str(resultat.diagnostics))
                self.assertEqual(resultat.contenu, fusionner_segments(elements))

    def test_texte_ecrit_a_la_main(self):
        # Sens inverse : un texte correct, analysé puis réécrit, garde son sens.
        for texte in (
            "Desserrer les **4 vis M8** (couple 25 N·m), voir [[etape:consignation]].",
            "Surface d'appui de 120 mm^2^, H~2~O, ~ 5 mm, 2 * 3.",
            r"Ouvrir D:\PortableApps puis \*\*rien\*\*.",
            "***a*** __b__ *c **d** e*",
        ):
            with self.subTest(texte=texte):
                premier = contenu(texte)
                self.assertEqual(contenu(serialiser(premier)), premier)


if __name__ == "__main__":
    unittest.main()
