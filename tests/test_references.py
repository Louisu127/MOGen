"""
test_references.py — Références de document (D48, étape 15).

Vérifie :
- le format imposé (D64, remplace celui de D48) : préfixe de 2 à 4
  majuscules + numéro de 2 ou 3 chiffres, sans séparateur ; PRO12 = PRO012
  (``analyser_reference``, ``formater_reference``, ``proposer_reference``,
  ``cle_reference``) ; numéro attribué sur 3 chiffres, 999 au plus ;
- le contrôle d'un document de la bibliothèque (``controler_reference``) :
  hors format = avertissement avec proposition, doublon = erreur, rien pour
  un document rangé ailleurs ;
- l'unicité avant enregistrement (``reference_en_double``, index relu) ;
- les options de la bibliothèque : fichier à part, numérotation automatique,
  compteur par préfixe parti du plus haut numéro à l'activation, numéro
  jamais réutilisé, options illisibles jamais écrasées en silence ;
- la ligne de commande (``verifier`` d'un document de la bibliothèque,
  ``bibliotheque numerotation``) ;
- l'éditeur : diagnostics de l'onglet, enregistrement refusé en nommant le
  document qui porte la référence, « Nouveau document » (doublon refusé,
  numéro attribué à un préfixe seul), bouton « Options… ».

Conventions (voir ``exemples_mogen``) : tout se passe dans des dossiers
temporaires ; les exemples livrés ne sont jamais modifiés. Les documents de
test sont des copies de l'exemple PRO-012 dont seule la ligne
``reference:`` change.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
#: Packs des tests : copie figée du pack « exemple » d'avant la refonte des
#: exemples (1.4.2). Le pack livré (packs/exemple) peut évoluer pour la
#: démonstration sans changer ce que les tests attendent.
DOSSIER_PACKS_TEST = Path(__file__).resolve().parent / "donnees" / "packs"
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mogen import cli  # noqa: E402
from mogen.bibliotheque import (  # noqa: E402
    NOM_OPTIONS,
    Bibliotheque,
    analyser_reference,
    cle_reference,
    formater_reference,
    prefixe_valide,
    proposer_reference,
)
from mogen.config import Configuration  # noqa: E402
from mogen.lecteur import lire_texte  # noqa: E402

from .exemples_mogen import (  # noqa: E402
    ARCHIVE_CORRECTE,
    copier_exemple,
    remplacer_document,
    texte_archive,
)

#: Ligne de la référence dans l'exemple PRO-012 (remplacée par les tests).
LIGNE_REFERENCE = "reference: PRO-012"


def creer_document(chemin: Path, reference: str, titre: str | None = None) -> Path:
    """Copie de l'exemple PRO-012 (image comprise) avec une autre référence (et un autre titre)."""
    texte = texte_archive(ARCHIVE_CORRECTE)
    assert LIGNE_REFERENCE in texte
    texte = texte.replace(LIGNE_REFERENCE, f"reference: {reference}")
    if titre is not None:
        texte = texte.replace("Démontage du carter de transmission", titre)
    copier_exemple(ARCHIVE_CORRECTE, chemin.parent, chemin.name)
    return remplacer_document(chemin, texte)


def document_de(chemin: Path):
    """Document lu dans une archive (sans l'ouvrir dans l'éditeur)."""
    return lire_texte(texte_archive(chemin), chemin.name).document


# ---------------------------------------------------------------------------
# Format
# ---------------------------------------------------------------------------

class TestFormat(unittest.TestCase):

    def test_references_valides(self):
        # D64 : 2 à 4 majuscules, puis 2 ou 3 chiffres.
        self.assertEqual(analyser_reference("PRO012"), ("PRO", 12))
        self.assertEqual(analyser_reference("PRO12"), ("PRO", 12))
        self.assertEqual(analyser_reference(" MO01 "), ("MO", 1))
        self.assertEqual(analyser_reference("ABCD999"), ("ABCD", 999))

    def test_references_refusees(self):
        for texte in ("PRO-012", "pro012", "PRO1", "PRO0012", "PRO1000", "PRO000", "PRO00",
                      "A001", "ABCDE001", "PRÉ012", "012", "PRO", "", None, 12):
            with self.subTest(texte=texte):
                self.assertIsNone(analyser_reference(texte))

    def test_formater_et_prefixe(self):
        self.assertEqual(formater_reference("PRO", 7), "PRO007")
        self.assertEqual(formater_reference("PRO", 12), "PRO012")  # toujours 3 chiffres
        with self.assertRaises(ValueError):
            formater_reference("PRO", 1000)
        self.assertTrue(prefixe_valide("PRO"))
        self.assertTrue(prefixe_valide("MO"))
        self.assertFalse(prefixe_valide("A"))
        self.assertFalse(prefixe_valide("ABCDE"))
        self.assertFalse(prefixe_valide("PRO012"))
        self.assertFalse(prefixe_valide("pro"))

    def test_proposition(self):
        self.assertEqual(proposer_reference("PRO-012"), "PRO012")
        self.assertEqual(proposer_reference("pro 12"), "PRO12")  # chiffres tapés gardés
        self.assertEqual(proposer_reference("MO_5"), "MO005")   # un chiffre : sur 3
        self.assertEqual(proposer_reference("PRO0012"), "PRO012")
        self.assertIsNone(proposer_reference("PRO012"))  # déjà au format
        self.assertIsNone(proposer_reference("PRO12"))
        self.assertIsNone(proposer_reference("PRO-1000"))  # numéro trop grand
        self.assertIsNone(proposer_reference("Carter n°12"))

    def test_meme_document_avec_ou_sans_zero(self):
        # Choix de l'auteur : PRO12 et PRO012 sont le même document.
        self.assertEqual(cle_reference("PRO12"), cle_reference("PRO012"))
        self.assertEqual(cle_reference("pro12"), cle_reference("PRO012"))
        self.assertNotEqual(cle_reference("PRO12"), cle_reference("PRO120"))
        self.assertEqual(cle_reference(" PRO-012 "), "pro-012")  # hors format : texte


# ---------------------------------------------------------------------------
# Contrôle et unicité
# ---------------------------------------------------------------------------

class BaseReferences(unittest.TestCase):
    """Bibliothèque temporaire : PRO012 (Presses) et PRO-099 (Tours), plus un dossier « ailleurs »."""

    def setUp(self):
        temporaire = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)
        self.dossier = self.racine / "bibliotheque"
        self.carter = creer_document(self.dossier / "Presses" / "PRO012_carter.mogen", "PRO012")
        self.ancien = creer_document(self.dossier / "Tours" / "PRO-099_ancien.mogen", "PRO-099",
                                     "Ancien format")
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.actualiser()


class TestControle(BaseReferences):

    def test_reference_au_format(self):
        diagnostics = self.bibliotheque.controler_reference(document_de(self.carter), self.carter)
        self.assertEqual(list(diagnostics), [])

    def test_hors_format_avertissement_avec_proposition(self):
        diagnostics = list(self.bibliotheque.controler_reference(document_de(self.ancien),
                                                                 self.ancien))
        self.assertEqual(len(diagnostics), 1)
        self.assertFalse(diagnostics[0].est_erreur)
        self.assertIn("ne suit pas le format", diagnostics[0].message)
        self.assertIn("proposition : PRO099", diagnostics[0].message)
        # Rattaché aux métadonnées, à la ligne de la référence, au nom de l'archive.
        self.assertEqual(diagnostics[0].cible.cle, ("metadonnees",))
        self.assertEqual(diagnostics[0].position.fichier, self.ancien.name)
        self.assertIsNotNone(diagnostics[0].position.ligne)

    def test_document_hors_bibliotheque_non_controle(self):
        ailleurs = creer_document(self.racine / "ailleurs" / "x.mogen", "PRO012")
        self.assertEqual(list(self.bibliotheque.controler_reference(document_de(ailleurs),
                                                                    ailleurs)), [])
        self.assertIsNone(self.bibliotheque.reference_en_double(document_de(ailleurs), ailleurs))

    def test_doublon_erreur_qui_nomme_le_document(self):
        copie = creer_document(self.dossier / "copie.mogen", "pro012")  # majuscules ignorées
        diagnostics = list(self.bibliotheque.controler_reference(document_de(copie), copie))
        erreurs = [d for d in diagnostics if d.est_erreur]
        self.assertEqual(len(erreurs), 1)
        self.assertIn("Presses/PRO012_carter.mogen", erreurs[0].message)
        self.assertIn("Démontage du carter de transmission", erreurs[0].message)

    def test_doublon_sans_zero_devant(self):
        # D64 : PRO12 est le même document que PRO012.
        copie = creer_document(self.dossier / "copie.mogen", "PRO12")
        erreurs = [d for d in self.bibliotheque.controler_reference(document_de(copie), copie)
                   if d.est_erreur]
        self.assertEqual(len(erreurs), 1)
        self.assertIn("Presses/PRO012_carter.mogen", erreurs[0].message)
        self.assertEqual(self.bibliotheque.document_portant("PRO12").chemin,
                         "Presses/PRO012_carter.mogen")

    def test_document_portant(self):
        # Le document lui-même n'est pas un doublon.
        self.assertIsNone(self.bibliotheque.document_portant("PRO012", sauf=self.carter))
        self.assertEqual(self.bibliotheque.document_portant("PRO012").chemin,
                         "Presses/PRO012_carter.mogen")
        self.assertIsNone(self.bibliotheque.document_portant(""))
        # Fichier disparu (pas encore actualisé) : ignoré.
        self.carter.unlink()
        self.assertIsNone(self.bibliotheque.document_portant("PRO012"))

    def test_reference_en_double_relit_l_index(self):
        # Une autre fenêtre enregistre un document PRO013 après notre lecture.
        autre = creer_document(self.dossier / "autre.mogen", "PRO013")
        Bibliotheque(self.dossier).enregistrer(autre)
        nouveau = creer_document(self.dossier / "nouveau.mogen", "PRO013")
        self.assertIsNone(self.bibliotheque.document_portant("PRO013"))  # index en mémoire
        trouve = self.bibliotheque.reference_en_double(document_de(nouveau), nouveau)
        self.assertEqual(trouve.chemin, "autre.mogen")


# ---------------------------------------------------------------------------
# Options et numérotation automatique
# ---------------------------------------------------------------------------

class TestNumerotation(BaseReferences):

    def options_sur_disque(self) -> dict:
        return json.loads((self.dossier / NOM_OPTIONS).read_text(encoding="utf-8"))

    def test_desactivee_par_defaut_sans_fichier(self):
        self.assertFalse(self.bibliotheque.options.numerotation_automatique)
        self.assertFalse((self.dossier / NOM_OPTIONS).exists())
        # Désactivée : noter une référence n'écrit rien.
        self.bibliotheque.noter_reference("PRO050")
        self.assertFalse((self.dossier / NOM_OPTIONS).exists())

    def test_activation_part_du_plus_haut_numero(self):
        creer_document(self.dossier / "MO004.mogen", "MO004")
        # Copié dans l'Explorateur, pas encore indexé : l'activation actualise d'abord.
        rapport = self.bibliotheque.activer_numerotation(True)
        self.assertIn("1 ajouté", rapport.resume())
        self.assertEqual(self.options_sur_disque()["compteurs"], {"MO": 4, "PRO": 12})
        self.assertTrue(Bibliotheque(self.dossier).options.numerotation_automatique)
        self.assertEqual(self.bibliotheque.prochaine_reference("PRO"), "PRO013")
        self.assertEqual(self.bibliotheque.prochaine_reference("MO"), "MO005")
        self.assertEqual(self.bibliotheque.prochaine_reference("NEW"), "NEW001")  # compteur par préfixe
        self.assertIsNone(self.bibliotheque.prochaine_reference("pro"))

    def test_numero_jamais_reutilise(self):
        self.bibliotheque.activer_numerotation(True)
        self.bibliotheque.noter_reference("PRO013")
        self.assertEqual(self.options_sur_disque()["compteurs"]["PRO"], 13)
        # Le PRO013 créé puis supprimé : le compteur garde 13.
        self.bibliotheque.actualiser()
        self.assertEqual(self.bibliotheque.prochaine_reference("PRO"), "PRO014")
        # Un numéro plus haut saisi à la main fait avancer le compteur ; un plus bas non.
        self.bibliotheque.noter_reference("PRO040")
        self.bibliotheque.noter_reference("PRO020")
        self.assertEqual(self.options_sur_disque()["compteurs"]["PRO"], 40)

    def test_index_plus_haut_que_le_compteur(self):
        self.bibliotheque.activer_numerotation(True)
        creer_document(self.dossier / "PRO030.mogen", "PRO030")
        self.bibliotheque.actualiser()
        self.assertEqual(self.bibliotheque.prochaine_reference("PRO"), "PRO031")

    def test_desactivation_et_reactivation(self):
        self.bibliotheque.activer_numerotation(True)
        self.bibliotheque.noter_reference("PRO050")
        self.assertIsNone(self.bibliotheque.activer_numerotation(False))
        self.assertFalse(self.options_sur_disque()["numerotation_automatique"])
        # Réactivation : les compteurs repartent du plus haut numéro enregistré
        # à ce moment-là (règle D48), ici PRO012.
        self.bibliotheque.activer_numerotation(True)
        self.assertEqual(self.bibliotheque.prochaine_reference("PRO"), "PRO013")

    def test_numero_sur_trois_chiffres_apres_deux(self):
        # Choix de l'auteur : le numéro attribué est toujours sur 3 chiffres.
        creer_document(self.dossier / "MO07.mogen", "MO07")
        self.bibliotheque.activer_numerotation(True)
        self.assertEqual(self.bibliotheque.prochaine_reference("MO"), "MO008")

    def test_numeros_epuises(self):
        creer_document(self.dossier / "DOC999.mogen", "DOC999")
        self.bibliotheque.activer_numerotation(True)
        self.assertIsNone(self.bibliotheque.prochaine_reference("DOC"))
        self.assertTrue(self.bibliotheque.numeros_epuises("DOC"))
        self.assertFalse(self.bibliotheque.numeros_epuises("PRO"))
        self.assertFalse(self.bibliotheque.numeros_epuises("pro"))  # pas un préfixe

    def test_options_gardees_par_actualiser(self):
        self.bibliotheque.activer_numerotation(True)
        (self.dossier / "bibliotheque_mogen.json").write_text("{ abîmé", encoding="utf-8")
        self.bibliotheque.actualiser()  # reconstruit l'index, pas les options
        self.assertTrue(Bibliotheque(self.dossier).options.numerotation_automatique)

    def test_options_illisibles(self):
        (self.dossier / NOM_OPTIONS).write_text("{ abîmé", encoding="utf-8")
        bibliotheque = Bibliotheque(self.dossier)
        self.assertIn("illisibles", bibliotheque.probleme_options)
        self.assertFalse(bibliotheque.options.numerotation_automatique)
        bibliotheque.noter_reference("PRO050")  # pas d'écrasement silencieux
        self.assertEqual((self.dossier / NOM_OPTIONS).read_text(encoding="utf-8"), "{ abîmé")
        bibliotheque.activer_numerotation(True)  # choix explicite : réécrit
        self.assertIsNone(bibliotheque.probleme_options)
        self.assertTrue(self.options_sur_disque()["numerotation_automatique"])

    def test_options_d_un_format_plus_recent(self):
        (self.dossier / NOM_OPTIONS).write_text(json.dumps({"format": 9}), encoding="utf-8")
        self.assertIn("format inconnu", Bibliotheque(self.dossier).probleme_options)

    def test_valeurs_inutilisables_ignorees(self):
        (self.dossier / NOM_OPTIONS).write_text(json.dumps({
            "format": 1, "numerotation_automatique": "oui",
            "compteurs": {"PRO": 3, "pro": 5, "MO": "x", "AB": -1}}), encoding="utf-8")
        options = Bibliotheque(self.dossier).options
        self.assertFalse(options.numerotation_automatique)
        self.assertEqual(options.compteurs, {"PRO": 3})


# ---------------------------------------------------------------------------
# Ligne de commande
# ---------------------------------------------------------------------------

class TestLigneDeCommande(BaseReferences):

    def lancer(self, *arguments) -> tuple[int, str]:
        configuration = Configuration(
            dossier_packs=DOSSIER_PACKS_TEST,
            pack_defaut="exemple", dossier_bibliotheque=self.dossier)
        sortie = io.StringIO()
        with mock.patch.object(cli, "charger_configuration", return_value=configuration), \
                contextlib.redirect_stdout(sortie):
            code = cli.main([str(a) for a in arguments])
        return code, sortie.getvalue()

    def test_verifier_document_de_la_bibliotheque(self):
        code, texte = self.lancer("verifier", self.ancien)
        self.assertEqual(code, cli.CODE_OK)  # simple avertissement
        self.assertIn("PRO-099_ancien.mogen:", texte)
        self.assertIn("proposition : PRO099", texte)
        code, texte = self.lancer("verifier", self.carter)
        self.assertIn("aucun problème détecté", texte)

    def test_verifier_doublon(self):
        copie = creer_document(self.dossier / "copie.mogen", "PRO012")
        code, texte = self.lancer("verifier", copie)
        self.assertEqual(code, cli.CODE_ERREURS_DOCUMENT)
        self.assertIn("déjà celle de Presses/PRO012_carter.mogen", texte)

    def test_numerotation(self):
        code, texte = self.lancer("bibliotheque", "numerotation")
        self.assertEqual(code, cli.CODE_OK)
        self.assertIn("désactivée", texte)
        code, texte = self.lancer("bibliotheque", "numerotation", "oui")
        self.assertIn("activée", texte)
        self.assertIn("PRO013", texte)
        code, texte = self.lancer("bibliotheque", "numerotation", "non")
        self.assertIn("désactivée", texte)


# ---------------------------------------------------------------------------
# Éditeur
# ---------------------------------------------------------------------------

try:
    from PySide6.QtWidgets import QApplication, QDialog
    APPLICATION = QApplication.instance() or QApplication([])
    QT = True
except ImportError:
    QT = False


@unittest.skipUnless(QT, "PySide6 absent")
class TestEditeur(unittest.TestCase):

    def setUp(self):
        from .exemples_mogen import ContexteFenetre
        self.contexte = ContexteFenetre(self)
        self.dossier = self.contexte.dossier / "bibliotheque"
        self.carter = creer_document(self.dossier / "Presses" / "PRO012_carter.mogen", "PRO012")
        self.bibliotheque = Bibliotheque(self.dossier)
        self.bibliotheque.actualiser()
        self.fenetre = self.contexte.fenetre(bibliotheque=self.bibliotheque)

    def test_diagnostics_de_l_onglet(self):
        ancien = creer_document(self.dossier / "PRO-013.mogen", "PRO-013")
        onglet = self.fenetre.ouvrir(ancien)
        avertissements = [d for d in onglet.diagnostics if "ne suit pas le format" in d.message]
        self.assertEqual(len(avertissements), 1)
        self.assertFalse(avertissements[0].est_erreur)
        # Hors bibliothèque : pas de contrôle.
        ailleurs = self.contexte.copie(ARCHIVE_CORRECTE)
        self.assertEqual(self.fenetre.ouvrir(ailleurs).diagnostics, [])

    def test_enregistrement_refuse_puis_accepte(self):
        from mogen import edition
        copie = creer_document(self.dossier / "copie.mogen", "PRO020")
        onglet = self.fenetre.ouvrir(copie)
        avant = copie.read_bytes()
        onglet.modifier("Référence", lambda d: edition.definir_metadonnee(d, "reference", "PRO012"))
        self.assertFalse(onglet.enregistrer())
        self.assertEqual(copie.read_bytes(), avant)  # archive intacte
        self.assertEqual(len(self.contexte.messages), 1)
        self.assertIn("Presses/PRO012_carter.mogen", self.contexte.messages[0])
        self.assertTrue(onglet.est_modifie)  # le travail est gardé
        self.assertTrue(any(d.est_erreur and "déjà celle de" in d.message
                            for d in onglet.diagnostics))
        # Refus : l'index garde l'ancienne référence.
        self.assertEqual(Bibliotheque(self.dossier).fiche_de(copie).reference, "PRO020")
        onglet.modifier("Référence", lambda d: edition.definir_metadonnee(d, "reference", "PRO021"))
        self.assertTrue(onglet.enregistrer())
        self.assertEqual(Bibliotheque(self.dossier).fiche_de(copie).reference, "PRO021")

    def remplir_nouveau(self, reference: str, titre: str = "Graissage"):
        """Remplace la boîte « Nouveau document » : un remplissage, puis Annuler."""
        from mogen.gui import fenetre_principale
        appels = []

        def executer(dialogue) -> int:
            appels.append(dialogue)
            if len(appels) > 1:
                return QDialog.DialogCode.Rejected  # après un refus : on abandonne
            dialogue.reference.setText(reference)
            dialogue.titre.setText(titre)
            return QDialog.DialogCode.Accepted

        with mock.patch.object(fenetre_principale.DialogueNouveauDocument, "exec",
                               executer):  # fonction simple (pas autospec, PySide6 6.12)
            self.fenetre.nouveau_document()
        return appels

    def test_nouveau_document_doublon_refuse(self):
        appels = self.remplir_nouveau("PRO012")
        self.assertEqual(len(appels), 2)  # refusé, boîte reproposée
        self.assertIn("Presses/PRO012_carter.mogen", self.contexte.messages[-1])
        self.assertEqual(len(Bibliotheque(self.dossier).fiches()), 1)

    def test_nouveau_document_numero_attribue(self):
        self.bibliotheque.activer_numerotation(True)
        appels = self.remplir_nouveau("PRO")
        self.assertEqual(len(appels), 1)
        self.assertIn("PRO013", appels[0].apercu.text())
        onglet = self.fenetre.onglet_courant
        self.assertEqual(onglet.document.metadonnees.reference, "PRO013")
        self.assertEqual(onglet.chemin.name, "PRO013_graissage.mogen")
        self.assertEqual(Bibliotheque(self.dossier).options.compteurs["PRO"], 13)
        # Second document : numéro suivant, même si le premier est supprimé.
        self.fenetre.fermer_onglet(0)
        onglet.chemin.unlink()
        self.bibliotheque.actualiser()
        self.remplir_nouveau("PRO", "Vidange")
        self.assertEqual(self.fenetre.onglet_courant.document.metadonnees.reference, "PRO014")

    def test_sans_numerotation_le_prefixe_reste_tel_quel(self):
        self.remplir_nouveau("PRO")
        self.assertEqual(self.fenetre.onglet_courant.document.metadonnees.reference, "PRO")

    def test_bouton_options(self):
        from mogen.gui.panneau_bibliotheque import DialogueOptionsBibliotheque
        panneau = self.fenetre.panneau_bibliotheque
        self.assertTrue(panneau.bouton_options.isEnabled())

        def cocher(dialogue) -> int:
            dialogue.case_numerotation.setChecked(True)
            return QDialog.DialogCode.Accepted

        with mock.patch.object(DialogueOptionsBibliotheque, "exec",
                               cocher):  # fonction simple (pas autospec, PySide6 6.12)
            panneau.bouton_options.click()
        self.assertTrue(Bibliotheque(self.dossier).options.numerotation_automatique)
        self.assertIn("prochaines références : PRO013", panneau.etat.text())
        self.assertIn("numérotation automatique", panneau.etat.text())
        # Boîte rouverte : l'état et les prochaines références sont affichés.
        dialogue = DialogueOptionsBibliotheque(panneau, self.bibliotheque)
        self.assertTrue(dialogue.case_numerotation.isChecked())
        self.assertIn("PRO013", dialogue.etiquette_prochaines.text())
        # Annuler ne change rien.
        with mock.patch.object(DialogueOptionsBibliotheque, "exec",
                               return_value=QDialog.DialogCode.Rejected):
            panneau.bouton_options.click()
        self.assertTrue(Bibliotheque(self.dossier).options.numerotation_automatique)

    def test_sans_bibliotheque_options_grise(self):
        from mogen.gui.panneau_bibliotheque import PanneauBibliotheque
        panneau = PanneauBibliotheque(None)  # gardé : Qt détruirait le bouton avec lui
        self.assertFalse(panneau.bouton_options.isEnabled())


if __name__ == "__main__":
    unittest.main()
