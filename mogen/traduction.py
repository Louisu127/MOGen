"""
traduction.py — Langue des messages de MOGen (cœur et ligne de commande).

Rôle du module
--------------
Choisir la langue d'affichage (réglage ``langue`` de ``mogen.toml``, D72) et
traduire les messages du **cœur** (diagnostics, erreurs, ligne de commande)
avec ``gettext``, de la bibliothèque standard Python. L'interface graphique
traduit ses propres textes avec les outils de Qt (``gui/langue.py``) ; elle
appelle aussi ``installer`` pour que les diagnostics du cœur affichés dans
ses fenêtres soient dans la même langue.

Place dans l'architecture
-------------------------
Module du cœur **sans aucune dépendance** (ni Qt, ni autre module de
``mogen``) : tous les modules peuvent l'importer sans risque de boucle,
``config`` compris (qui en lit les réglages possibles).

Règles de langue (choisies par l'auteur, D72)
------------------------------------------
- Le **français est la langue source** : les textes sont écrits en français
  dans le code. Traduire vers le français ne fait donc rien (aucun fichier).
- Réglage ``langue`` : ``"auto"`` (défaut), ``"fr"`` ou ``"en"``.
  ``"auto"`` = la langue de Windows si MOGen la connaît, **sinon l'anglais**
  (aujourd'hui : Windows en français → français ; toute autre langue →
  anglais).
- Une langue est **disponible** quand son dossier existe dans
  ``mogen/traductions/`` (plus le français, toujours disponible). Ajouter une
  langue ne demande donc pas de code : ``outils/traductions.py ajouter de``,
  puis traduire et compiler (voir ARCHITECTURE.md, D72).
- Un texte absent du fichier de traduction s'affiche **en français** (langue
  source) : le test ``tests/test_traductions.py`` signale ces oublis.
- La langue est fixée au **démarrage** (``mogen/__main__.py``,
  ``gui/application.py``) ; la changer dans les Préférences prend effet au
  prochain lancement.

Conventions pour marquer un texte à traduire (cœur)
----------------------------------------------------
    from .traduction import _, N_, ngettext

    _("Fichier introuvable.")                          texte simple
    _("Pack « {nom} » introuvable.").format(nom=nom)   texte avec valeurs
    ngettext("{n} erreur", "{n} erreurs", n).format(n=n)   pluriel
    MESSAGE = N_("Texte d'une constante")              marqué, traduit à
    ...  _(MESSAGE)                                    l'usage (voir ci-dessous)

- **Toujours une phrase complète**, avec des champs nommés ``{nom}`` : le
  traducteur doit pouvoir déplacer les valeurs (l'ordre des mots change
  d'une langue à l'autre). Jamais de phrase construite par morceaux, jamais
  de f-string dans ``_()`` (le texte à chercher dans le catalogue serait
  différent à chaque appel).
- **Constantes de module** : elles sont calculées à l'import, parfois avant
  que la langue soit installée. On les marque avec ``N_`` (qui ne traduit
  pas, mais permet à l'outil d'extraction de les trouver) et on les traduit
  au moment de les afficher avec ``_()``.
- Dans un module qui importe ``_``, ne jamais utiliser ``_`` comme nom de
  variable jetable (``for _ in …``, ``x, _ = …``) : la fonction serait
  masquée (``tests/test_traductions.py`` le vérifie).
- Un commentaire ``# Traducteurs : …`` juste avant la ligne est recopié dans
  le fichier de traduction, pour expliquer un texte ambigu.
- Ne se traduisent **pas** : les noms des commandes et options de la ligne
  de commande (``verifier``, ``--pack``…), les clés des fichiers YAML et TOML,
  les textes venant d'un pack (titres de sections, noms de types…).

Fichiers (un dossier par langue, ``mogen/traductions/<code>/``)
--------------------------------------------------------------
    mogen/traductions/
        mogen.pot                    modèle : textes du cœur (généré)
        en/
            LC_MESSAGES/mogen.po     textes du cœur traduits (gettext)
            LC_MESSAGES/mogen.mo     forme compilée, lue par ce module
            interface.ts             textes de l'interface (Qt Linguist)
            interface.qm             forme compilée, lue par gui/langue.py
"""

from __future__ import annotations

import gettext as _module_gettext
import locale
import os
import sys
from pathlib import Path

#: Dossier des traductions : un sous-dossier par langue (voir l'en-tête).
DOSSIER_TRADUCTIONS = Path(__file__).resolve().parent / "traductions"

#: Domaine gettext : nom des fichiers ``.po`` / ``.mo`` du cœur.
DOMAINE = "mogen"

#: Langue dans laquelle les textes sont écrits dans le code (D72).
LANGUE_SOURCE = "fr"

#: Langue utilisée quand la langue du système n'est pas disponible (D72).
LANGUE_REPLI = "en"

#: Réglage « automatique » : langue du système (voir ``resoudre_langue``).
AUTOMATIQUE = "auto"

#: Nom de chaque langue **dans cette langue** (jamais traduit : une personne
#: qui ne lit pas la langue affichée doit retrouver la sienne dans la liste).
NOMS_LANGUES = {
    "fr": "Français",
    "en": "English",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
}


def langues_disponibles(dossier: Path | None = None) -> tuple[str, ...]:
    """Langues proposées : le français (source) puis celles qui ont un dossier.

    Une langue est disponible dès que ``mogen/traductions/<code>/`` existe ;
    s'il manque un des fichiers compilés, les textes concernés restent en
    français (pas d'erreur), et le test des traductions le signale.

    Paramètres :
        dossier : dossier des traductions ; défaut : ``DOSSIER_TRADUCTIONS``.

    Retour :
        Codes de langue (« fr », « en »…), le français en premier, les autres
        par ordre alphabétique.
    """
    dossier = Path(dossier) if dossier is not None else DOSSIER_TRADUCTIONS
    autres = []
    if dossier.is_dir():
        autres = sorted(element.name for element in dossier.iterdir()
                        if element.is_dir() and _est_code_langue(element.name)
                        and element.name != LANGUE_SOURCE)
    return (LANGUE_SOURCE, *autres)


def reglages_langue(dossier: Path | None = None) -> tuple[str, ...]:
    """Valeurs acceptées pour le réglage ``langue`` de ``mogen.toml``.

    Retour :
        « auto » puis les langues disponibles (``langues_disponibles``).
    """
    return (AUTOMATIQUE, *langues_disponibles(dossier))


def nom_langue(code: str) -> str:
    """Nom d'une langue dans cette langue (« English »), ou son code s'il est inconnu."""
    return NOMS_LANGUES.get(code, code)


def _est_code_langue(texte: str) -> bool:
    """Vrai pour un code de langue à deux lettres minuscules (« en », « de »).

    Écarte les autres dossiers éventuels (``__pycache__``…).
    """
    return len(texte) == 2 and texte.isascii() and texte.isalpha() and texte.islower()


def _code_depuis_nom(nom: str | None) -> str | None:
    """Code de langue à deux lettres tiré d'un nom de « locale ».

    Exemples : « fr_FR.UTF-8 » → « fr » ; « French_France » (nom Windows) →
    « fr » ; « C » ou « POSIX » (aucune langue) → ``None``.
    """
    if not nom:
        return None
    # locale.normalize connaît les noms Windows (« French_France » →
    # « fr_FR.ISO8859-1 ») ; il rend le texte tel quel s'il ne le connaît pas.
    normalise = locale.normalize(nom.split(":")[0])
    code = normalise.split(".")[0].split("@")[0].replace("-", "_").split("_")[0].lower()
    if code in ("c", "posix") or not _est_code_langue(code):
        return None
    return code


def langue_systeme() -> str | None:
    """Langue d'affichage du système, en code à deux lettres (« fr », « de »…).

    Sous Windows : langue de l'**interface** de Windows (celle des menus),
    et non le format régional des dates et nombres (un poste en anglais
    réglé au format français reste un poste en anglais). Ailleurs : variables
    d'environnement habituelles (``LANGUAGE``, ``LC_ALL``, ``LC_MESSAGES``,
    ``LANG``), puis la locale de Python.

    Retour :
        Le code, ou ``None`` si la langue n'a pas pu être déterminée.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            identifiant = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = _code_depuis_nom(locale.windows_locale.get(identifiant))
            if code:
                return code
        except (AttributeError, OSError):
            pass   # cas suivants
    for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        code = _code_depuis_nom(os.environ.get(variable))
        if code:
            return code
    try:
        return _code_depuis_nom(locale.getlocale()[0])
    except ValueError:
        return None


def resoudre_langue(reglage: str, systeme: str | None = None,
                    disponibles: tuple[str, ...] | None = None) -> str:
    """Langue à utiliser pour un réglage de ``mogen.toml`` (règle D72).

    Paramètres :
        reglage     : « auto », ou un code de langue (« fr », « en »…).
        systeme     : langue du système ; ``None`` = ``langue_systeme()``.
                      Donnée par les tests pour simuler un poste.
        disponibles : langues disponibles ; ``None`` = ``langues_disponibles()``.

    Retour :
        - réglage = une langue disponible : cette langue ;
        - « auto » (ou langue réglée mais plus disponible) : la langue du
          système si elle est disponible, sinon l'anglais (``LANGUE_REPLI``).
    """
    disponibles = disponibles if disponibles is not None else langues_disponibles()
    if reglage != AUTOMATIQUE and reglage in disponibles:
        return reglage
    if systeme is None:
        systeme = langue_systeme()
    if systeme in disponibles:
        return systeme
    return LANGUE_REPLI


# ---------------------------------------------------------------------------
# Traduction des textes du cœur
# ---------------------------------------------------------------------------

#: Catalogue en service. Au départ (et en français) : aucun catalogue, les
#: textes sont rendus tels quels (langue source). Les tests ne règlent pas
#: la langue : ils voient donc toujours les messages en français.
_catalogue: _module_gettext.NullTranslations = _module_gettext.NullTranslations()

#: Langue en service (``installer``).
_langue_active = LANGUE_SOURCE


def installer(langue: str, dossier: Path | None = None) -> None:
    """Met en service la langue des messages du cœur.

    Paramètres :
        langue  : code de langue (« fr », « en »…), en général le résultat
                  de ``resoudre_langue``.
        dossier : dossier des traductions ; défaut : ``DOSSIER_TRADUCTIONS``.

    Sans fichier ``.mo`` pour cette langue (ou en français) : les textes
    restent en français, sans erreur (``fallback=True`` de gettext).
    """
    global _catalogue, _langue_active
    dossier = Path(dossier) if dossier is not None else DOSSIER_TRADUCTIONS
    if langue == LANGUE_SOURCE:
        _catalogue = _module_gettext.NullTranslations()
    else:
        _catalogue = _module_gettext.translation(DOMAINE, localedir=str(dossier),
                                                 languages=[langue], fallback=True)
    _langue_active = langue


def langue_active() -> str:
    """Code de la langue en service (« fr » tant que rien n'a été installé)."""
    return _langue_active


def _(message: str) -> str:
    """Traduction d'un texte du cœur dans la langue en service.

    Paramètres :
        message : texte en français, **littéral** (pour que l'outil
                  d'extraction le trouve), ou constante marquée par ``N_``.

    Retour :
        Le texte traduit, ou le texte d'origine s'il n'a pas de traduction.
    """
    return _catalogue.gettext(message)


def ngettext(singulier: str, pluriel: str, nombre: int) -> str:
    """Traduction d'un texte qui dépend d'un nombre (singulier / pluriel).

    Le français et l'anglais ont deux formes ; d'autres langues en ont plus,
    décrites dans leur fichier ``.po`` : le code n'a pas à les connaître.

    Exemple :
        ngettext("{n} erreur", "{n} erreurs", n).format(n=n)

    Règle du français (forme source) : singulier pour 0 et 1, comme le veut
    l'usage (« 0 erreur »).
    """
    if isinstance(_catalogue, _module_gettext.GNUTranslations):
        return _catalogue.ngettext(singulier, pluriel, nombre)
    return singulier if nombre in (0, 1) else pluriel


def N_(message: str) -> str:
    """Marque un texte à traduire **sans le traduire** (constantes de module).

    Rend le texte tel quel ; il sera traduit à l'affichage par ``_()``.
    Voir l'en-tête du module.
    """
    return message
