"""
lancer_tests.py — Lanceur des tests unitaires de MOGen.

Rôle du module
--------------
Trouver et exécuter les tests du dossier ``tests/`` avec ``unittest``, quel
que soit le Python utilisé. Il est appelé par ``tests.bat`` (dossier
principal), mais peut aussi être lancé directement :
``python tests/lancer_tests.py [test_xxx]``.

Place dans l'architecture
-------------------------
Outil de développement, hors du package ``mogen``. Son nom ne commence pas
par « test » : il n'est donc pas pris lui-même pour un fichier de tests.

Pourquoi un script plutôt que ``python -m unittest discover`` ?
---------------------------------------------------------------
Le Python portable peut être une distribution « embeddable ». Celle-ci
contient un fichier ``python3XX._pth`` qui fige ``sys.path`` : le dossier
courant n'y est pas ajouté et la variable PYTHONPATH est ignorée. Le package
``mogen`` serait alors introuvable. Ce script ajoute lui-même le dossier
principal de MOGen à ``sys.path``, ce qui fonctionne avec tous les types de
Python.

Conventions
-----------
- Tous les chemins sont calculés à partir de l'emplacement de ce fichier
  (``Path(__file__)``) : aucun chemin absolu, le dossier MOGen peut être
  déplacé librement.
- Les tests de l'interface utilisent Qt sans affichage (« offscreen ») : ils
  passent aussi sans écran, et aucune fenêtre n'apparaît.
- Code de retour : 0 si tous les tests réussissent, 1 sinon (utilisable dans
  un script ou une future intégration continue).
- Une exception levée **dans un événement Qt** (signal, minuterie) ne fait
  pas échouer le test en cours : Qt la confie à ``sys.excepthook``, qui se
  contente de l'afficher. Le lanceur remplace ce crochet pour les compter :
  s'il y en a eu, la série est déclarée en échec. Dans le logiciel, ces
  exceptions ouvriraient la boîte « erreur interne » (``gui.application``).
- **Aucune boîte modale ne peut bloquer la série.** Sans affichage, une boîte
  (« Enregistrer ? », « Convertir ? ») attendrait un clic que personne ne
  peut donner : la série resterait figée sans message. Le lanceur remplace
  donc toutes les boîtes de Qt par une erreur explicite
  (``_interdire_boites_modales``) : le test fautif échoue en nommant la
  boîte. Un test qui attend une boîte la remplace lui-même
  (``unittest.mock``, ou ``tests/exemples_mogen.ContexteFenetre``), ce qui
  passe avant ce filet.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

#: Dossier ``tests/`` (celui de ce fichier).
DOSSIER_TESTS = Path(__file__).resolve().parent

#: Dossier principal de MOGen, qui contient le package ``mogen/``.
DOSSIER_PRINCIPAL = DOSSIER_TESTS.parent


class BoiteModaleNonInterceptee(AssertionError):
    """Un test a ouvert une boîte de dialogue sans la remplacer (voir l'en-tête)."""


def _interdire_boites_modales() -> None:
    """Remplace les boîtes modales de Qt par une erreur (filet de sécurité).

    Concerne ``QDialog.exec`` (et donc ``QMessageBox(...).exec()``), les
    fonctions toutes faites de ``QMessageBox`` (``question``, ``warning``…)
    et les boîtes de choix de fichier. Sans PySide6 installé : rien à faire
    (les tests de l'interface sont alors ignorés).
    """
    try:
        from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
    except ImportError:
        return

    def refuser(nom: str):
        def remplacant(*arguments, **_options):
            titre = next((a for a in arguments if isinstance(a, str)), "")
            if not titre and arguments and hasattr(arguments[0], "windowTitle"):
                titre = arguments[0].windowTitle()
            raise BoiteModaleNonInterceptee(
                f"boîte modale non interceptée par le test : {nom} « {titre} » "
                "(elle aurait bloqué la série en attendant un clic)")
        return remplacant

    for classe, noms in ((QDialog, ("exec",)),
                         (QMessageBox, ("exec", "question", "warning", "critical",
                                        "information", "about")),
                         (QFileDialog, ("getOpenFileName", "getOpenFileNames",
                                        "getSaveFileName", "getExistingDirectory"))):
        for nom in noms:
            remplacant = refuser(f"{classe.__name__}.{nom}")
            # Les fonctions toutes faites sont statiques ; ``exec`` est une méthode.
            setattr(classe, nom, remplacant if nom == "exec" else staticmethod(remplacant))


def main(arguments: list[str]) -> int:
    """Lance les tests et retourne le code de sortie.

    Paramètres :
        arguments : arguments de la ligne de commande, sans le nom du script.
                    Vide → tous les tests. Sinon, noms d'un ou plusieurs
                    fichiers de tests, avec ou sans « .py »
                    (ex. « test_balisage test_archive »).

    Retour :
        0 si tous les tests réussissent, 1 sinon.
    """
    # Rend le package ``mogen`` importable (voir l'en-tête du module).
    sys.path.insert(0, str(DOSSIER_PRINCIPAL))
    # Qt sans affichage : les tests de l'interface passent sans écran et
    # aucune fenêtre n'apparaît (une valeur déjà définie est respectée).
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _interdire_boites_modales()

    chargeur = unittest.defaultTestLoader
    if arguments:
        # Un ou plusieurs fichiers de tests, avec ou sans « .py ».
        noms = [nom.removesuffix(".py") for nom in arguments]
        for nom in noms:
            if not (DOSSIER_TESTS / f"{nom}.py").is_file():
                print(f"Fichier de tests introuvable : tests\\{nom}.py")
                return 1
        suite = unittest.TestSuite(chargeur.loadTestsFromName(f"tests.{nom}") for nom in noms)
    else:
        suite = chargeur.discover(start_dir=str(DOSSIER_TESTS), pattern="test*.py",
                                  top_level_dir=str(DOSSIER_PRINCIPAL))

    exceptions_qt: list[str] = []
    crochet_initial = sys.excepthook

    def noter_exception(type_exc, valeur, trace) -> None:
        exceptions_qt.append(f"{type_exc.__name__}: {valeur}")
        crochet_initial(type_exc, valeur, trace)  # affichage habituel

    sys.excepthook = noter_exception

    resultat = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.excepthook = crochet_initial
    if exceptions_qt:
        print(f"\nÉCHEC : {len(exceptions_qt)} exception(s) levée(s) dans des événements Qt "
              "(voir les traces ci-dessus) :")
        for exception in exceptions_qt:
            print(f"  - {exception}")
        return 1
    return 0 if resultat.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
