"""
exemples_mogen.py — Accès aux documents d'exemple et à l'éditeur pour les tests.

Rôle du module
--------------
Depuis D41, les exemples sont des archives ``.mogen``. Les tests utilisent
leurs propres exemples, ``tests/donnees/exemples/PRO-012_demontage-carter.mogen``
et ``PRO-099_avec-erreurs.mogen`` (anciens exemples livrés, déplacés en 1.4.2),
avec une copie figée du pack « exemple » (``tests/donnees/packs``). Ils ont
deux besoins :

- les tests du **cœur** (lecteur, validateur, écrivain, rendu…) travaillent
  sur un dossier, comme le cœur lui-même (D42) : ils reçoivent le
  ``document.yaml`` d'un exemple **extrait une fois** dans un dossier
  temporaire (``EXEMPLE_CORRECT``, ``EXEMPLE_FAUTIF``, ``extraire_exemple``) ;
- les tests de l'**interface** et de la **ligne de commande** travaillent sur
  une archive : ils reçoivent une **copie** du ``.mogen`` (``copier_exemple``),
  jamais l'original, et la fenêtre de test (``ContexteFenetre``) range ses
  dossiers de travail dans un dossier temporaire.

Place dans l'architecture
-------------------------
Outil des tests, hors du package ``mogen``. Son nom ne commence pas par
« test » : ``unittest`` ne le prend pas pour un fichier de tests.

Conventions
-----------
- Les exemples originaux ne sont **jamais** modifiés : extraction et copies
  vont dans des dossiers temporaires, supprimés à la fin (``atexit`` pour
  l'extraction partagée, ``addCleanup`` pour le reste).
- Une ligne de diagnostic d'un exemple extrait est celle de ``document.yaml``,
  identique à la ligne dans l'archive : les positions attendues par les
  tests (« document.yaml:19:32 ») restent celles des fichiers d'exemple.
- Aucune boîte modale ne doit bloquer un test : ``ContexteFenetre``
  intercepte les messages (``warning``, ``critical``, ``information``) et
  répond « Non » aux questions, sauf réponse choisie par le test
  (``repondre``). ``lancer_tests.py`` ajoute un filet de sécurité pour
  toute autre boîte.
"""

from __future__ import annotations

import atexit
import shutil
import tempfile
import zipfile
from pathlib import Path

#: Dossier principal de MOGen (chemins relatifs, D16).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent

#: Données propres aux tests (1.4.2) : les **anciens exemples** PRO-012 et
#: PRO-099 et une **copie figée du pack « exemple »** tel qu'il était avant la
#: refonte des exemples livrés. Les tests en attendent le contenu exact (lignes
#: des diagnostics, nombre d'étapes, règles du pack) ; les exemples livrés
#: (``exemples/EXP*.mogen``) et le pack livré (``packs/exemple``) servent à la
#: démonstration et peuvent évoluer sans casser les tests. Les exemples livrés
#: ont leurs propres tests (``test_exemples.py``).
DOSSIER_DONNEES = Path(__file__).resolve().parent / "donnees"
DOSSIER_EXEMPLES = DOSSIER_DONNEES / "exemples"
DOSSIER_PACKS_TEST = DOSSIER_DONNEES / "packs"

#: Archives d'exemple des tests.
ARCHIVE_CORRECTE = DOSSIER_EXEMPLES / "PRO-012_demontage-carter.mogen"
ARCHIVE_FAUTIVE = DOSSIER_EXEMPLES / "PRO-099_avec-erreurs.mogen"

#: Nom du contenu d'une archive (``archive.NOM_DOCUMENT``), répété ici pour
#: que ce module reste utilisable sans importer ``mogen``.
NOM_DOCUMENT = "document.yaml"

#: Dossier temporaire partagé où les exemples sont extraits une seule fois.
_DOSSIER_EXTRACTION = Path(tempfile.mkdtemp(prefix="mogen-exemples-"))
atexit.register(shutil.rmtree, _DOSSIER_EXTRACTION, True)


def configuration_de_test():
    """Configuration des tests de la ligne de commande : packs des tests
    (copie figée, ``DOSSIER_PACKS_TEST``), pack « exemple » par défaut, sans
    bibliothèque ni diffusion.

    Les tests ne doivent pas dépendre du ``mogen.toml`` du poste : chez
    l'utilisateur, il désigne son propre pack par défaut (ex. le pack de
    l'entreprise), pour lequel les exemples livrés ne sont pas écrits.
    """
    from mogen.config import Configuration
    return Configuration(dossier_packs=DOSSIER_PACKS_TEST, pack_defaut="exemple")


def lancer_cli(*arguments) -> tuple[int, str]:
    """Lance la ligne de commande ; retourne (code de sortie, texte affiché).

    La configuration est celle de ``configuration_de_test``, **sauf** si le
    test a déjà remplacé ``mogen.cli.charger_configuration`` lui-même
    (bibliothèque temporaire, dossier de packs temporaire…) : son
    remplacement est alors gardé.
    """
    import contextlib
    import io
    from unittest import mock

    from mogen import cli, config

    sortie = io.StringIO()
    with contextlib.ExitStack() as pile:
        if cli.charger_configuration is config.charger_configuration:
            pile.enter_context(mock.patch.object(
                cli, "charger_configuration", return_value=configuration_de_test()))
        pile.enter_context(contextlib.redirect_stdout(sortie))
        code = cli.main([str(a) for a in arguments])
    return code, sortie.getvalue()


def extraire_exemple(archive: Path, destination: Path | None = None) -> Path:
    """Extrait un exemple et retourne le chemin de son ``document.yaml``.

    Paramètres :
        archive     : archive d'exemple (``ARCHIVE_CORRECTE``…).
        destination : dossier d'extraction (créé si besoin). ``None`` : le
                      dossier partagé, en **lecture seule par convention**
                      (un test qui modifie des fichiers passe sa propre
                      destination).

    Retour :
        ``<destination>/document.yaml`` ; les images sont dans
        ``<destination>/images/``, comme dans un dossier de travail.
    """
    if destination is None:
        destination = _DOSSIER_EXTRACTION / archive.stem
        if (destination / NOM_DOCUMENT).is_file():
            return destination / NOM_DOCUMENT
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zip_entree:
        zip_entree.extractall(destination)
    return destination / NOM_DOCUMENT


def copier_exemple(archive: Path, dossier: Path, nom: str | None = None) -> Path:
    """Copie une archive d'exemple dans ``dossier`` (sous ``nom`` s'il est donné)."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copy2(archive, dossier / (nom or archive.name)))


def creer_archive_depuis_texte(chemin: Path, texte: str,
                               images: dict[str, bytes] | None = None) -> Path:
    """Écrit un ``.mogen`` à partir d'un texte YAML (et d'images éventuelles).

    Sert aux tests qui partent d'un exemple modifié (clé ``pack:`` ajoutée…).
    L'archive est écrite par ``mogen.archive`` : même format que l'éditeur.
    """
    from mogen import archive as module_archive

    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    module_archive.creer_archive(chemin, texte.encode("utf-8"))
    if images:
        with tempfile.TemporaryDirectory() as temporaire:
            module_archive.extraire(chemin, Path(temporaire))
            for nom, octets in images.items():
                fichier = Path(temporaire).joinpath(*nom.split("/"))
                fichier.parent.mkdir(parents=True, exist_ok=True)
                fichier.write_bytes(octets)
            module_archive.ecrire_archive(Path(temporaire), chemin, list(images))
    return chemin


def remplacer_document(chemin: Path, texte: str) -> Path:
    """Remplace le ``document.yaml`` d'une archive, en gardant ses images.

    Simule un autre programme (ou un autre poste) qui modifie le fichier
    ``.mogen`` pendant qu'il est ouvert dans l'éditeur.
    """
    from mogen import archive as module_archive

    chemin = Path(chemin)
    with tempfile.TemporaryDirectory() as temporaire:
        dossier = Path(temporaire)
        module_archive.extraire(chemin, dossier)
        (dossier / NOM_DOCUMENT).write_text(texte, encoding="utf-8")
        images = [p.relative_to(dossier).as_posix() for p in dossier.rglob("*")
                  if p.is_file() and p.name not in (NOM_DOCUMENT, module_archive.NOM_VERSION)]
        module_archive.ecrire_archive(dossier, chemin, images)
    return chemin


def texte_archive(chemin: Path) -> str:
    """``document.yaml`` d'une archive, en texte (version enregistrée).

    Les fins de ligne sont ramenées à « \\n », comme le fait le lecteur : un
    nouveau document est écrit avec celles du système (``os.linesep``, donc
    « \\r\\n » sous Windows, D26), et les tests comparent le contenu, pas les
    fins de ligne.
    """
    from mogen.archive import lire_document_archive

    return lire_document_archive(Path(chemin)).decode("utf-8-sig").replace("\r\n", "\n")


#: ``document.yaml`` des exemples, extraits dans le dossier partagé (lecture seule).
EXEMPLE_CORRECT = extraire_exemple(ARCHIVE_CORRECTE)
EXEMPLE_FAUTIF = extraire_exemple(ARCHIVE_FAUTIVE)


def liberer_fenetres_restantes() -> None:
    """Détruit les fenêtres laissées en mémoire par les modules de test précédents.

    À appeler dans ``setUpModule`` d'un module qui change l'apparence de
    l'application (thème, palette, feuille de style : D56, D70). Un tel
    changement repolit **tous** les widgets existants ; dans une série
    complète, des centaines de fenêtres et de panneaux des modules précédents
    sont encore en mémoire (``deleteLater`` n'est traité que par une boucle
    d'événements, que les tests ne lancent pas) et ces modules duraient alors
    plusieurs minutes au lieu de quelques secondes. Dans l'éditeur réel, la
    boucle d'événements détruit ces restes au fil de l'eau.

    ``hide()`` et non ``close()`` : ``close()`` demanderait d'enregistrer les
    documents modifiés par ces tests (boîte modale).
    """
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    for fenetre in QApplication.topLevelWidgets():
        fenetre.hide()
        fenetre.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class ContexteFenetre:
    """Fenêtres de l'éditeur pour un test, sans boîte modale ni trace laissée.

    Usage, dans ``setUp`` d'un ``unittest.TestCase`` :

        self.contexte = ContexteFenetre(self)          # nettoyage automatique
        fenetre = self.contexte.fenetre(catalogue=…)    # FenetrePrincipale
        archive = self.contexte.copie(ARCHIVE_CORRECTE)
        onglet = fenetre.ouvrir(archive)

    - dossiers de travail (D45) dans un dossier temporaire du test, jamais
      dans ``MOGen/travail`` ;
    - ``QMessageBox.warning / critical / information`` notés dans
      ``messages`` au lieu d'être affichés ;
    - ``QMessageBox.question`` : réponse ``reponse_question`` (défaut :
      « Non »), à changer par ``repondre`` ; questions notées dans
      ``questions``.
    - à la fin du test, les onglets sont fermés sans question (dossiers de
      travail supprimés) et les fenêtres détruites.
    """

    def __init__(self, test) -> None:
        from unittest import mock

        from PySide6.QtWidgets import QMessageBox

        self._test = test
        # ``ignore_cleanup_errors`` : sous Windows, un fichier encore ouvert
        # (antivirus, indexation) empêche parfois la suppression immédiate ;
        # un dossier temporaire oublié ne doit pas faire échouer le test.
        self._temporaire = tempfile.TemporaryDirectory(prefix="mogen-test-",
                                                       ignore_cleanup_errors=True)
        self.dossier = Path(self._temporaire.name)
        self.racine_travail = self.dossier / "travail"
        self.fenetres = []
        self.messages: list[str] = []
        self.questions: list[str] = []
        self.reponse_question = QMessageBox.StandardButton.No

        def noter(*arguments, **_options):
            self.messages.append(arguments[2] if len(arguments) > 2 else str(arguments))
            return QMessageBox.StandardButton.Ok

        def questionner(*arguments, **_options):
            self.questions.append(arguments[2] if len(arguments) > 2 else str(arguments))
            return self.reponse_question

        for nom, remplacant in (("warning", noter), ("critical", noter),
                                ("information", noter), ("question", questionner)):
            correctif = mock.patch.object(QMessageBox, nom, side_effect=remplacant)
            correctif.start()
            test.addCleanup(correctif.stop)
        # Ordre des nettoyages : inverse de l'enregistrement. Fermer les
        # fenêtres (enregistré en dernier) passe donc avant l'arrêt des
        # correctifs : fermer ne peut ainsi jamais afficher de boîte.
        test.addCleanup(self._temporaire.cleanup)
        test.addCleanup(self._fermer)

    def repondre(self, bouton) -> None:
        """Réponse donnée aux prochaines ``QMessageBox.question``."""
        self.reponse_question = bouton

    def copie(self, archive: Path, nom: str | None = None) -> Path:
        """Copie d'une archive d'exemple dans le dossier du test."""
        return copier_exemple(archive, self.dossier / "documents", nom)

    def fenetre(self, **options):
        """Nouvelle ``FenetrePrincipale`` (options transmises : catalogue, recents…)."""
        from mogen.gui.fenetre_principale import FenetrePrincipale

        options.setdefault("racine_travail", self.racine_travail)
        fenetre = FenetrePrincipale(**options)
        self.fenetres.append(fenetre)
        return fenetre

    def _fermer(self) -> None:
        """Ferme tous les onglets sans question puis détruit les fenêtres."""
        from PySide6.QtWidgets import QApplication

        for fenetre in self.fenetres:
            for onglet in fenetre.liste_onglets():
                try:
                    onglet.fermer()
                except OSError:
                    onglet.session.liberer()
            fenetre.deleteLater()
        QApplication.processEvents()
