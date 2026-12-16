"""
traductions.py — Outil des traductions de MOGen (extraire, compiler, vérifier).

Rôle du module
--------------
Tenir à jour les fichiers de traduction (D72), sans rien à installer en
dehors du Python portable :

- **interface** (``mogen/gui``) : outils de Qt fournis avec PySide6
  (``lupdate`` lit les ``self.tr("…")`` / ``QCoreApplication.translate`` et
  écrit ``interface.ts`` ; ``lrelease`` le compile en ``interface.qm``) ;
- **cœur** (tout ``mogen``, plus les rares modules de ``mogen/gui`` écrits
  sans Qt, comme ``gui/localisation.py``) : gettext, avec la
  bibliothèque **Babel** (pip, pur Python) pour extraire les ``_("…")`` dans
  ``mogen.pot``, tenir à jour ``mogen.po`` et le compiler en ``mogen.mo``.

Place dans l'architecture
-------------------------
Outil de développement, hors du package ``mogen`` (le logiciel n'en a pas
besoin pour fonctionner : il ne lit que les fichiers compilés ``.qm`` et
``.mo``). Lancé par ``traductions.bat`` ; ses fonctions de contrôle
(``bilan``, ``textes_du_code_*``) servent aussi à ``tests/test_traductions.py``.

Usage
-----
    traductions.bat extraire          met les fichiers à jour d'après le code
                                      (nouveaux textes ajoutés, à traduire ;
                                      textes disparus retirés)
    traductions.bat editer [en]       ouvre interface.ts dans Qt Linguist
    traductions.bat compiler          produit les .qm et .mo lus par MOGen
    traductions.bat verifier          liste ce qui reste à traduire
    traductions.bat ajouter de        crée une nouvelle langue (ici l'allemand)

Cycle normal après une modification du code : ``extraire``, traduire
(Qt Linguist pour ``interface.ts`` ; Poedit ou un éditeur de texte pour
``LC_MESSAGES/mogen.po``), ``compiler``, puis lancer les tests.

Conventions
-----------
- Chemins calculés depuis l'emplacement de ce fichier (D16).
- Une langue = un dossier ``mogen/traductions/<code>/`` (voir
  ``mogen/traduction.py``) ; le français est la langue source et n'a pas de
  dossier.
- Messages : en français, sans traceback pour une erreur d'utilisation
  (outil absent, langue inconnue) ; code de sortie 0 = correct, 1 = textes à
  traduire (``verifier``), 2 = problème d'utilisation ou d'installation.
- Notes au traducteur de l'interface : 2ᵉ argument de ``tr`` (« texte de
  précision »), jamais un commentaire. ``lupdate`` prendrait sinon les
  commentaires ``#:`` du code pour des notes au traducteur ; or MOGen s'en
  sert pour documenter ses attributs : ces fausses notes sont retirées du
  ``.ts`` après chaque extraction (``_retirer_notes_extraites``).
- Textes à traduire : un texte du cœur **flou** (« fuzzy » : Babel a
  proposé la traduction d'un texte voisin) compte comme non traduit et n'est
  pas compilé ; de même un texte de l'interface marqué « non fini » dans Qt
  Linguist.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

#: Dossier principal de MOGen (parent du dossier ``outils``).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
if str(DOSSIER_PRINCIPAL) not in sys.path:
    sys.path.insert(0, str(DOSSIER_PRINCIPAL))

from mogen import __version__, traduction  # noqa: E402  (après sys.path)

#: Dossier du package ``mogen``.
DOSSIER_MOGEN = DOSSIER_PRINCIPAL / "mogen"

#: Dossier de l'interface graphique (traduite par Qt, pas par gettext).
DOSSIER_GUI = DOSSIER_MOGEN / "gui"

#: Modèle des textes du cœur (généré par ``extraire``).
CHEMIN_MODELE = traduction.DOSSIER_TRADUCTIONS / f"{traduction.DOMAINE}.pot"

#: Mots-clés reconnus dans le cœur (voir ``mogen/traduction.py``) :
#: nom de fonction → position des arguments à traduire.
MOTS_CLES_COEUR = {"_": None, "N_": None, "ngettext": (1, 2)}

#: Commentaires recopiés pour le traducteur (« # Traducteurs : … »).
ETIQUETTE_COMMENTAIRE = "Traducteurs"


class ErreurOutil(Exception):
    """Problème d'utilisation ou d'installation, affiché sans traceback."""


# ---------------------------------------------------------------------------
# Emplacements
# ---------------------------------------------------------------------------

def dossier_langue(langue: str) -> Path:
    """Dossier des traductions d'une langue (``mogen/traductions/<code>``)."""
    return traduction.DOSSIER_TRADUCTIONS / langue


def chemin_ts(langue: str) -> Path:
    """Fichier ``interface.ts`` (textes de l'interface, Qt Linguist)."""
    return dossier_langue(langue) / "interface.ts"


def chemin_qm(langue: str) -> Path:
    """Fichier compilé ``interface.qm``, lu par ``mogen/gui/langue.py``."""
    return dossier_langue(langue) / "interface.qm"


def chemin_po(langue: str) -> Path:
    """Fichier ``mogen.po`` (textes du cœur, gettext)."""
    return dossier_langue(langue) / "LC_MESSAGES" / f"{traduction.DOMAINE}.po"


def chemin_mo(langue: str) -> Path:
    """Fichier compilé ``mogen.mo``, lu par ``mogen/traduction.py``."""
    return dossier_langue(langue) / "LC_MESSAGES" / f"{traduction.DOMAINE}.mo"


def langues_traduites() -> tuple[str, ...]:
    """Langues qui ont un dossier (toutes sauf le français, langue source)."""
    return traduction.langues_disponibles()[1:]


def fichiers_interface() -> list[Path]:
    """Fichiers Python de l'interface, lus par ``lupdate`` (ordre stable)."""
    return sorted(DOSSIER_GUI.rglob("*.py"))


def outil_qt(nom: str) -> Path | None:
    """Programme de Qt fourni avec PySide6 (``lupdate``, ``lrelease``, ``linguist``).

    PySide6-Essentials les place à la racine du package ``PySide6``
    (``lupdate.exe`` sous Windows).

    Retour :
        Le chemin du programme, ou ``None`` s'il est introuvable (PySide6
        absent ou trop ancien).
    """
    try:
        import PySide6
    except ImportError:
        return None
    dossier = Path(PySide6.__file__).resolve().parent
    for candidat in (dossier / f"{nom}.exe", dossier / nom,
                     dossier / "Qt" / "bin" / nom, dossier / "Qt" / "libexec" / nom):
        if candidat.is_file():
            return candidat
    return None


def _exiger_outil_qt(nom: str) -> Path:
    """Comme ``outil_qt``, mais une absence est une erreur expliquée."""
    chemin = outil_qt(nom)
    if chemin is None:
        raise ErreurOutil(f"programme « {nom} » de Qt introuvable : PySide6-Essentials doit "
                          "être installé (installer_dependances.bat).")
    return chemin


def _babel():
    """Modules de Babel utilisés ici ; absence = erreur expliquée."""
    try:
        from babel.messages import catalog, extract, mofile, pofile
    except ImportError as erreur:
        raise ErreurOutil("bibliothèque Babel absente : lancez installer_dependances.bat "
                          "(elle sert seulement aux traductions du cœur).") from erreur
    return catalog, extract, mofile, pofile


# ---------------------------------------------------------------------------
# Cœur : gettext / Babel
# ---------------------------------------------------------------------------

def textes_du_code_coeur():
    """Catalogue Babel des textes marqués ``_``, ``N_``, ``ngettext`` dans ``mogen``.

    Tout le package est lu, interface comprise : les modules de l'interface
    écrits sans Qt (``gui/localisation.py``, testables seuls) traduisent avec
    gettext comme le cœur ; les autres n'ont pas d'appel ``_(…)``.

    Retour :
        ``babel.messages.catalog.Catalog`` (modèle, sans traductions).
    """
    catalog, extract, _mofile, _pofile = _babel()
    modele = catalog.Catalog(project="MOGen", version=__version__,
                             msgid_bugs_address="", copyright_holder="",
                             fuzzy=False)
    resultats = extract.extract_from_dir(
        str(DOSSIER_MOGEN), method_map=[("**.py", "python")],
        keywords=MOTS_CLES_COEUR, comment_tags=[ETIQUETTE_COMMENTAIRE + " :",
                                                ETIQUETTE_COMMENTAIRE + ":"],
        strip_comment_tags=True)
    for nom_fichier, ligne, message, commentaires, contexte in resultats:
        modele.add(message, None, [(f"mogen/{nom_fichier}", ligne)],
                   auto_comments=commentaires, context=contexte)
    return modele


def _lire_po(chemin: Path):
    """Catalogue Babel d'un fichier ``.po``."""
    _catalog, _extract, _mofile, pofile = _babel()
    with chemin.open("rb") as fichier:
        return pofile.read_po(fichier)


def _ecrire_po(catalogue, chemin: Path) -> None:
    """Écrit un catalogue en ``.po`` / ``.pot`` (UTF-8, lignes de 100 colonnes)."""
    _catalog, _extract, _mofile, pofile = _babel()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tampon = io.BytesIO()
    pofile.write_po(tampon, catalogue, width=100, omit_header=False,
                    sort_output=False, ignore_obsolete=True,
                    include_previous=False)
    chemin.write_bytes(tampon.getvalue())


def mettre_a_jour_coeur(langues: tuple[str, ...]) -> None:
    """Extrait les textes du cœur dans ``mogen.pot`` et met chaque ``mogen.po`` à jour.

    Un ``mogen.po`` absent est créé (tous les textes à traduire) ; un texte
    retiré du code est retiré du fichier ; un texte proche d'un ancien
    reçoit l'ancienne traduction marquée « floue », à revoir.
    """
    catalog, _extract, _mofile, _pofile = _babel()
    modele = textes_du_code_coeur()
    _ecrire_po(modele, CHEMIN_MODELE)
    for langue in langues:
        chemin = chemin_po(langue)
        if chemin.is_file():
            catalogue = _lire_po(chemin)
        else:
            catalogue = catalog.Catalog(locale=langue, project="MOGen", version=__version__,
                                        fuzzy=False)
        catalogue.update(modele)
        catalogue.obsolete.clear()   # textes disparus : retirés (pas d'archives)
        catalogue.version = __version__   # en-tête « Project-Id-Version »
        _ecrire_po(catalogue, chemin)


def compiler_coeur(langue: str) -> int:
    """Compile ``mogen.po`` en ``mogen.mo`` ; textes flous et vides exclus.

    Retour :
        Nombre de textes traduits écrits dans le ``.mo``.
    """
    _catalog, _extract, mofile, _pofile = _babel()
    catalogue = _lire_po(chemin_po(langue))
    with chemin_mo(langue).open("wb") as fichier:
        mofile.write_mo(fichier, catalogue, use_fuzzy=False)
    return sum(1 for message in catalogue if message.id and message.string
               and not message.fuzzy
               and (all(message.string) if isinstance(message.string, tuple) else True))


# ---------------------------------------------------------------------------
# Interface : Qt (lupdate, lrelease)
# ---------------------------------------------------------------------------

@dataclass
class MessageTs:
    """Un texte d'un fichier ``.ts`` (Qt Linguist).

    Attributs :
        contexte   : nom de classe (``self.tr``) ou contexte donné à
                     ``QCoreApplication.translate``.
        source     : texte en français.
        traductions : traduction (une seule, ou une par forme du pluriel).
        etat       : attribut ``type`` de ``<translation>`` : ``""`` (fini),
                     ``"unfinished"`` (à traduire ou à revoir), ``"vanished"``
                     / ``"obsolete"`` (texte disparu du code).
        commentaire : précision donnée au traducteur (2ᵉ argument de ``tr``).
    """

    contexte: str
    source: str
    traductions: list[str] = field(default_factory=list)
    etat: str = ""
    commentaire: str = ""

    @property
    def cle(self) -> tuple[str, str, str]:
        """Identifie le texte (contexte, source, commentaire), comme Qt."""
        return (self.contexte, self.source, self.commentaire)

    @property
    def actif(self) -> bool:
        """Faux pour un texte disparu du code."""
        return self.etat not in ("vanished", "obsolete")

    @property
    def traduit(self) -> bool:
        """Vrai si le texte est traduit et marqué fini dans Qt Linguist."""
        return self.etat == "" and bool(self.traductions) and all(self.traductions)


def lire_ts(chemin: Path) -> list[MessageTs]:
    """Textes d'un fichier ``.ts`` (XML de Qt Linguist).

    Exceptions :
        ErreurOutil : fichier illisible ou XML invalide.
    """
    try:
        racine = ET.parse(chemin).getroot()
    except (OSError, ET.ParseError) as erreur:
        raise ErreurOutil(f"{chemin.name} illisible : {erreur}") from erreur
    messages = []
    for contexte in racine.iter("context"):
        nom = contexte.findtext("name", default="")
        for message in contexte.iter("message"):
            element = message.find("translation")
            if element is None:
                traductions, etat = [], "unfinished"
            else:
                etat = element.get("type", "")
                formes = element.findall("numerusform")
                traductions = ([forme.text or "" for forme in formes] if formes
                               else [element.text or ""])
            messages.append(MessageTs(nom, message.findtext("source", default=""),
                                      traductions, etat,
                                      message.findtext("comment", default="")))
    return messages


def mettre_a_jour_interface(langue: str, cible: Path | None = None) -> Path:
    """Lance ``lupdate`` sur ``mogen/gui`` pour écrire ou mettre à jour un ``.ts``.

    Paramètres :
        langue : langue cible (« en »).
        cible  : fichier ``.ts`` à écrire ; défaut : ``interface.ts`` de la
                 langue. Les tests donnent un fichier temporaire (textes
                 actuels du code, sans toucher au fichier livré).

    Retour :
        Le fichier ``.ts`` écrit.

    Exceptions :
        ErreurOutil : ``lupdate`` introuvable ou en échec.
    """
    lupdate = _exiger_outil_qt("lupdate")
    cible = cible if cible is not None else chemin_ts(langue)
    cible.parent.mkdir(parents=True, exist_ok=True)
    commande = [str(lupdate), *[str(f) for f in fichiers_interface()],
                "-ts", str(cible), "-no-obsolete", "-locations", "relative",
                "-source-language", "fr_FR", "-target-language", langue]
    resultat = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=str(DOSSIER_PRINCIPAL))
    if resultat.returncode != 0:
        raise ErreurOutil(f"lupdate a échoué :\n{resultat.stdout}{resultat.stderr}")
    _retirer_notes_extraites(cible)
    return cible


#: Note extraite d'un commentaire du code par lupdate (voir l'en-tête).
_NOTE_EXTRAITE = re.compile(r"\n[ \t]*<extracomment>.*?</extracomment>", re.DOTALL)


def _retirer_notes_extraites(chemin: Path) -> None:
    """Retire du ``.ts`` les notes tirées des commentaires ``#:`` du code.

    Travail sur le texte (et non par un analyseur XML) pour garder le
    fichier exactement tel que ``lupdate`` l'écrit (en-tête ``DOCTYPE``,
    indentation) : Qt Linguist et ``lupdate`` le relisent sans différence.
    """
    texte = chemin.read_text(encoding="utf-8")
    nettoye = _NOTE_EXTRAITE.sub("", texte)
    if nettoye != texte:
        chemin.write_text(nettoye, encoding="utf-8", newline="\n")


def compiler_interface(langue: str) -> None:
    """Compile ``interface.ts`` en ``interface.qm`` avec ``lrelease``.

    Les textes « non finis » ne sont pas compilés : ils restent en français.

    Exceptions :
        ErreurOutil : ``lrelease`` introuvable ou en échec.
    """
    lrelease = _exiger_outil_qt("lrelease")
    resultat = subprocess.run([str(lrelease), str(chemin_ts(langue)), "-qm",
                               str(chemin_qm(langue))],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    if resultat.returncode != 0:
        raise ErreurOutil(f"lrelease a échoué :\n{resultat.stdout}{resultat.stderr}")


# ---------------------------------------------------------------------------
# Bilan (commande « verifier » et tests)
# ---------------------------------------------------------------------------

@dataclass
class Bilan:
    """Ce qui reste à faire pour une langue.

    Attributs :
        langue             : code de la langue.
        interface_a_traduire : textes de l'interface non traduits ou non finis.
        coeur_a_traduire   : textes du cœur non traduits ou flous.
        fichiers_absents   : fichiers attendus qui n'existent pas.
    """

    langue: str
    interface_a_traduire: list[str] = field(default_factory=list)
    coeur_a_traduire: list[str] = field(default_factory=list)
    fichiers_absents: list[str] = field(default_factory=list)

    @property
    def complet(self) -> bool:
        """Vrai s'il ne reste rien à faire."""
        return not (self.interface_a_traduire or self.coeur_a_traduire
                    or self.fichiers_absents)


def bilan(langue: str) -> Bilan:
    """Textes non traduits des fichiers **livrés** d'une langue.

    Ne relit pas le code : lancer ``extraire`` avant pour un bilan à jour
    (le test des traductions, lui, compare aussi avec le code).
    """
    resultat = Bilan(langue)
    for chemin in (chemin_ts(langue), chemin_qm(langue), chemin_po(langue), chemin_mo(langue)):
        if not chemin.is_file():
            resultat.fichiers_absents.append(str(chemin.relative_to(DOSSIER_PRINCIPAL)))
    if chemin_ts(langue).is_file():
        resultat.interface_a_traduire = [
            f"[{message.contexte}] {message.source}"
            for message in lire_ts(chemin_ts(langue)) if message.actif and not message.traduit]
    if chemin_po(langue).is_file():
        for message in _lire_po(chemin_po(langue)):
            if not message.id:
                continue   # en-tête du fichier
            texte = message.id[0] if isinstance(message.id, tuple) else message.id
            traduit = (all(message.string) if isinstance(message.string, tuple)
                       else bool(message.string))
            if message.fuzzy or not traduit:
                resultat.coeur_a_traduire.append(texte)
    return resultat


# ---------------------------------------------------------------------------
# Commandes
# ---------------------------------------------------------------------------

def commande_extraire(langues: tuple[str, ...]) -> None:
    """Met à jour les fichiers de toutes les langues d'après le code."""
    if not langues:
        raise ErreurOutil("aucune langue à mettre à jour : créez-en une avec "
                          "« traductions.bat ajouter en ».")
    for langue in langues:
        mettre_a_jour_interface(langue)
    mettre_a_jour_coeur(langues)
    for langue in langues:
        etat = bilan(langue)
        print(f"{langue} : fichiers à jour ; à traduire : "
              f"{len(etat.interface_a_traduire)} texte(s) de l'interface, "
              f"{len(etat.coeur_a_traduire)} texte(s) du cœur.")


def commande_compiler(langues: tuple[str, ...]) -> None:
    """Compile les fichiers de toutes les langues (``.qm`` et ``.mo``)."""
    for langue in langues:
        if not chemin_ts(langue).is_file() or not chemin_po(langue).is_file():
            raise ErreurOutil(f"{langue} : fichiers de traduction absents ; lancez d'abord "
                              "« traductions.bat extraire ».")
        compiler_interface(langue)
        nombre = compiler_coeur(langue)
        print(f"{langue} : interface.qm et mogen.mo écrits ({nombre} texte(s) du cœur).")


def commande_verifier(langues: tuple[str, ...]) -> int:
    """Affiche ce qui reste à traduire ; code 1 s'il reste quelque chose."""
    code = 0
    for langue in langues:
        etat = bilan(langue)
        if etat.complet:
            print(f"{langue} : tout est traduit.")
            continue
        code = 1
        print(f"{langue} :")
        for fichier in etat.fichiers_absents:
            print(f"  fichier absent : {fichier}")
        for texte in etat.interface_a_traduire:
            print(f"  interface à traduire : {texte}")
        for texte in etat.coeur_a_traduire:
            print(f"  cœur à traduire : {texte}")
    return code


def commande_ajouter(langue: str) -> None:
    """Crée une langue (dossier et fichiers vides à traduire)."""
    if not traduction._est_code_langue(langue):
        raise ErreurOutil(f"« {langue} » n'est pas un code de langue à deux lettres "
                          "minuscules (ex. de, es, it).")
    if langue == traduction.LANGUE_SOURCE:
        raise ErreurOutil("le français est la langue source : il n'a pas de traduction.")
    if dossier_langue(langue).is_dir():
        raise ErreurOutil(f"la langue « {langue} » existe déjà.")
    dossier_langue(langue).mkdir(parents=True)
    commande_extraire((langue,))
    print(f"Langue « {langue} » créée. Traduisez interface.ts (traductions.bat editer "
          f"{langue}) et LC_MESSAGES\\mogen.po, puis lancez « traductions.bat compiler ». "
          "Pensez à donner son nom dans traduction.NOMS_LANGUES s'il n'y est pas.")


def commande_editer(langue: str) -> None:
    """Ouvre ``interface.ts`` dans Qt Linguist (sans attendre sa fermeture)."""
    if not chemin_ts(langue).is_file():
        raise ErreurOutil(f"{chemin_ts(langue)} absent : lancez « traductions.bat extraire ».")
    subprocess.Popen([str(_exiger_outil_qt("linguist")), str(chemin_ts(langue))])


def main(arguments: list[str] | None = None) -> int:
    """Analyse la ligne de commande (voir l'en-tête) ; retourne le code de sortie."""
    analyseur = argparse.ArgumentParser(prog="traductions",
                                        description="Fichiers de traduction de MOGen (D72).")
    commandes = analyseur.add_subparsers(dest="commande", metavar="COMMANDE")
    commandes.add_parser("extraire", help="mettre les fichiers à jour d'après le code")
    commandes.add_parser("compiler", help="produire les .qm et .mo lus par MOGen")
    commandes.add_parser("verifier", help="lister ce qui reste à traduire")
    editer = commandes.add_parser("editer", help="ouvrir interface.ts dans Qt Linguist")
    editer.add_argument("langue", nargs="?", default="en")
    ajouter = commandes.add_parser("ajouter", help="créer une nouvelle langue")
    ajouter.add_argument("langue")
    options = analyseur.parse_args(arguments)
    if options.commande is None:
        analyseur.print_help()
        return 2
    try:
        if options.commande == "extraire":
            commande_extraire(langues_traduites())
        elif options.commande == "compiler":
            commande_compiler(langues_traduites())
        elif options.commande == "verifier":
            return commande_verifier(langues_traduites())
        elif options.commande == "editer":
            commande_editer(options.langue)
        elif options.commande == "ajouter":
            commande_ajouter(options.langue)
    except ErreurOutil as erreur:
        print(f"Erreur : {erreur}")
        return 2
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
