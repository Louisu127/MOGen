"""
config.py — Configuration de MOGen (fichier ``mogen.toml``).

Rôle du module
--------------
Lire ``mogen.toml``, le fichier de réglages du poste, et fournir les chemins
utiles au reste du logiciel : dossier des packs, pack utilisé par défaut,
dossier de la bibliothèque des documents (D47) et dossiers des documents
existants à y importer (D65), conversion PDF (D4, D52,
D54), dossier de diffusion des révisions (D49), apparence de l'éditeur
(D56) et langue d'affichage (D72). **Écrire** aussi ``mogen.toml`` quand l'utilisateur change un réglage
dans Fichier › Préférences (D55, ``modifier_configuration``).

Place dans l'architecture
-------------------------
Utilisé par ``cli`` et ``gui.application`` pour trouver le pack (D32), la
bibliothèque (D47), le moteur de conversion PDF et le dossier de diffusion ;
par ``gui.dialogue_preferences`` pour enregistrer les préférences. Ne dépend
que de la bibliothèque standard (``tomllib``, Python ≥ 3.11), de
``erreurs`` et de ``traduction`` (langues possibles, D72).

Conventions
-----------
- ``mogen.toml`` est cherché dans le **dossier principal** de MOGen (parent
  du package ``mogen``), calculé depuis ``__file__`` : aucun chemin absolu
  codé en dur (D16).
- Les chemins **relatifs** du fichier sont résolus par rapport au dossier de
  ``mogen.toml`` ; un chemin absolu reste accepté.
- Fichier absent : valeurs par défaut (packs dans ``packs/``, pack
  « exemple », pas de bibliothèque, PDF par Word, pas de diffusion, thème du
  système). Une clé inconnue est une erreur (faute de frappe probable, qui
  sinon passerait inaperçue).
- Les programmes externes (PowerShell, LibreOffice, Doc Builder) sont
  désignés ici, jamais dans le code (D12).
- Écriture (D55) : **un seul fichier de réglages**, ``mogen.toml``, que
  l'utilisateur peut toujours modifier à la main. ``modifier_configuration``
  ne touche que les lignes des clés modifiées : les commentaires, l'ordre et
  les autres réglages restent tels quels. Le résultat est relu et contrôlé
  (``charger_configuration``) **avant** de remplacer le fichier : un réglage
  invalide ne peut pas abîmer ``mogen.toml``.

Format
------
    [packs]
    dossier = "packs"      # dossier contenant un sous-dossier par pack
    defaut = "exemple"     # pack utilisé par défaut

    [bibliotheque]         # facultatif (D47)
    dossier = 'D:\\ModesOperatoires'   # dossier où sont rangés les .mogen
    dossiers_existants = ['\\\\serveur\\MO', 'Anciens']   # D65 : documents Word /
                           # PDF existants à importer (fiches « épouvantails »)

    [conversion_pdf]       # facultatif (D52, D54)
    moteur = "word"        # "word" (défaut), "libreoffice" ou "docbuilder"
    powershell = "powershell.exe"      # moteur word : commande PowerShell
    libreoffice = '..\\LibreOfficePortable\\App\\libreoffice\\program\\soffice.exe'
    docbuilder = 'outils\\Doc builder\\docbuilder.exe'   # moteur docbuilder
    delai = 300            # secondes au plus par conversion

    [diffusion]            # facultatif (D49)
    dossier = 'D:\\Diffusion'          # révisions diffusées, figées ; hors de la
                                       # bibliothèque (sinon erreur, voir _est_dans)

    [interface]            # facultatif (D56)
    theme = "systeme"      # "systeme" (défaut), "clair" ou "sombre"
    taille_texte = 0       # taille du texte en points ; 0 = celle du système
    langue = "auto"        # D72 : "auto" (défaut : langue de Windows si
                           # disponible, sinon anglais), "fr" ou "en" ;
                           # vaut aussi pour la ligne de commande

Chemin Windows : entre apostrophes (chaîne littérale TOML), sinon chaque
« \\ » devrait être doublé.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .erreurs import ErreurConfiguration, Position
from .traduction import AUTOMATIQUE, _, reglages_langue

#: Dossier principal de MOGen (contient mogen.bat, mogen/, python/…).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent

#: Fichier de configuration lu par défaut.
CHEMIN_CONFIGURATION = DOSSIER_PRINCIPAL / "mogen.toml"

#: Clés autorisées, par section du fichier (les autres sont refusées).
CLES_AUTORISEES = {
    "packs": {"dossier", "defaut"},
    "bibliotheque": {"dossier", "dossiers_existants"},
    "conversion_pdf": {"moteur", "powershell", "libreoffice", "docbuilder", "delai"},
    "diffusion": {"dossier"},
    "interface": {"theme", "taille_texte", "langue"},
}

#: Moteurs de conversion PDF reconnus (voir ``conversion_pdf``).
MOTEURS_PDF = ("word", "libreoffice", "docbuilder")

#: Thèmes de l'éditeur (D56) : couleurs du système, clair, sombre.
THEMES = ("systeme", "clair", "sombre")

#: Bornes de la taille du texte de l'éditeur, en points (0 = taille du
#: système, hors bornes). Au-delà, les fenêtres ne tiennent plus à l'écran.
TAILLE_TEXTE_MIN = 7
TAILLE_TEXTE_MAX = 20


@dataclass(frozen=True)
class Configuration:
    """Réglages lus dans ``mogen.toml``.

    Attributs :
        dossier_packs : dossier contenant les packs (un sous-dossier chacun).
        pack_defaut   : nom du pack utilisé par défaut (nom de sous-dossier).
        chemin        : fichier lu, ou ``None`` si les valeurs par défaut sont
                        utilisées (fichier absent).
        dossier_bibliotheque : dossier de la bibliothèque des documents (D47),
                        ou ``None`` si aucune n'est configurée (section
                        ``[bibliotheque]`` absente). Son existence n'est pas
                        vérifiée ici : l'éditeur et la ligne de commande
                        signalent un dossier introuvable au moment de s'en servir.
        moteur_pdf    : « word » (défaut), « libreoffice » ou « docbuilder »
                        (D52, D54).
        commande_powershell : commande ou chemin de PowerShell (moteur word).
        chemin_libreoffice  : chemin de ``soffice.exe`` (moteur libreoffice),
                        ou ``None``.
        chemin_docbuilder   : chemin de ``docbuilder.exe`` (moteur docbuilder,
                        D54), ou ``None``.
        delai_pdf     : délai maximal d'une conversion, en secondes.
        dossier_diffusion : dossier des révisions diffusées (D49), ou
                        ``None`` (diffusion impossible tant qu'il n'est pas réglé).
        theme         : thème de l'éditeur (D56) : « systeme », « clair » ou
                        « sombre ».
        taille_texte  : taille du texte de l'éditeur en points ; 0 = taille
                        du système.
        dossiers_existants : dossiers où chercher les documents existants hors
                        MOGen (Word, PDF) à importer dans la bibliothèque
                        (D65) ; vide = aucun. Leur existence n'est pas
                        vérifiée ici (un serveur peut être momentanément
                        injoignable) : l'import le signale.
        langue        : réglage de langue (D72) : « auto » ou un code de
                        langue disponible (« fr », « en »). La langue
                        réellement utilisée se calcule avec
                        ``traduction.resoudre_langue``.
    """

    dossier_packs: Path
    pack_defaut: str
    chemin: Path | None = None
    dossier_bibliotheque: Path | None = None
    moteur_pdf: str = "word"
    commande_powershell: str = "powershell.exe"
    chemin_libreoffice: Path | None = None
    delai_pdf: int = 300
    dossier_diffusion: Path | None = None
    chemin_docbuilder: Path | None = None
    theme: str = "systeme"
    taille_texte: int = 0
    dossiers_existants: tuple[Path, ...] = ()
    langue: str = AUTOMATIQUE

    @property
    def chemin_pack_defaut(self) -> Path:
        """Dossier du pack par défaut."""
        return self.dossier_packs / self.pack_defaut


def charger_configuration(chemin: Path | None = None) -> Configuration:
    """Lit ``mogen.toml`` (ou les valeurs par défaut si le fichier n'existe pas).

    Paramètres :
        chemin : fichier à lire ; ``None`` = ``mogen.toml`` du dossier principal.

    Retour :
        La ``Configuration``.

    Exceptions :
        ErreurConfiguration : fichier illisible, syntaxe TOML invalide, clé
        inconnue ou valeur du mauvais type. Le message donne le fichier et,
        pour une erreur de syntaxe, la ligne.
    """
    chemin = Path(chemin) if chemin is not None else CHEMIN_CONFIGURATION
    dossier_base = chemin.parent
    if not chemin.is_file():
        return Configuration(dossier_packs=dossier_base / "packs", pack_defaut="exemple")

    nom = chemin.name
    try:
        texte = chemin.read_text(encoding="utf-8-sig")
    except OSError as erreur:
        raise ErreurConfiguration(_("lecture impossible : {erreur}").format(erreur=erreur), Position(nom)) from erreur
    except UnicodeDecodeError as erreur:
        raise ErreurConfiguration(_("le fichier n'est pas encodé en UTF-8."),
                                  Position(nom)) from erreur
    return _configuration_depuis_texte(texte, nom, dossier_base, chemin)


def _configuration_depuis_texte(texte: str, nom: str, dossier_base: Path,
                                chemin: Path | None) -> Configuration:
    """Analyse le texte de ``mogen.toml`` (partagé par la lecture et l'écriture).

    Paramètres :
        texte        : contenu du fichier.
        nom          : nom affiché dans les messages.
        dossier_base : dossier de référence des chemins relatifs.
        chemin       : fichier, gardé dans ``Configuration.chemin``.

    Exceptions :
        ErreurConfiguration : voir ``charger_configuration``.
    """
    try:
        donnees = tomllib.loads(texte)
    except tomllib.TOMLDecodeError as erreur:
        # Message de tomllib : « … (at line 3, column 7) » → ligne extraite.
        trouve = re.search(r"line (\d+)", str(erreur))
        ligne = int(trouve.group(1)) if trouve else None
        raise ErreurConfiguration(_("syntaxe TOML invalide : {erreur}").format(erreur=erreur),
                                  Position(nom, ligne)) from erreur

    for section, valeurs in donnees.items():
        if section not in CLES_AUTORISEES:
            raise ErreurConfiguration(
                _("section inconnue [{section}] ; sections possibles : {possibles}.").format(
                    section=section,
                    possibles=", ".join("[" + s + "]" for s in CLES_AUTORISEES)), Position(nom))
        inconnues = set(valeurs) - CLES_AUTORISEES[section]
        if inconnues:
            raise ErreurConfiguration(
                _("clé inconnue « {cle} » dans [{section}] ; clés possibles : "
                  "{possibles}.").format(
                    cle=sorted(inconnues)[0], section=section,
                    possibles=", ".join(sorted(CLES_AUTORISEES[section]))), Position(nom))

    packs = donnees.get("packs", {})
    dossier = _texte(packs, "dossier", "packs", nom)
    defaut = _texte(packs, "defaut", "exemple", nom)
    dossier_packs = _resoudre(dossier, dossier_base)

    # Bibliothèque (D47) : facultative. Section présente mais sans « dossier »
    # = pas de bibliothèque (section laissée vide en attendant de la régler).
    dossier_bibliotheque = None
    bibliotheque = donnees.get("bibliotheque", {})
    if "dossier" in bibliotheque:
        dossier_bibliotheque = _resoudre(
            _texte(bibliotheque, "dossier", "", nom, nom_section="bibliotheque"), dossier_base)

    # Documents existants hors MOGen (D65) : liste de dossiers, facultative.
    dossiers_existants: list[Path] = []
    if "dossiers_existants" in bibliotheque:
        valeurs = bibliotheque["dossiers_existants"]
        if (not isinstance(valeurs, list)
                or not all(isinstance(v, str) and v.strip() for v in valeurs)):
            raise ErreurConfiguration(
                _("[bibliotheque] dossiers_existants doit être une liste de chemins entre "
                  "apostrophes, ex. dossiers_existants = ['\\\\serveur\\MO', 'D:\\Anciens']."),
                Position(nom))
        dossiers_existants = [_resoudre(v.strip(), dossier_base) for v in valeurs]

    # Conversion PDF (D52, D54) : toutes les clés sont facultatives.
    pdf = donnees.get("conversion_pdf", {})
    moteur = _texte(pdf, "moteur", "word", nom, nom_section="conversion_pdf").lower()
    if moteur not in MOTEURS_PDF:
        raise ErreurConfiguration(
            _("[conversion_pdf] moteur « {moteur} » inconnu ; valeurs possibles : {possibles}.").format(
                moteur=moteur, possibles=', '.join(MOTEURS_PDF)), Position(nom))
    powershell = _commande(_texte(pdf, "powershell", "powershell.exe", nom,
                                  nom_section="conversion_pdf"), dossier_base)
    libreoffice = None
    if "libreoffice" in pdf:
        libreoffice = _resoudre(_texte(pdf, "libreoffice", "", nom,
                                       nom_section="conversion_pdf"), dossier_base)
    docbuilder = None
    if "docbuilder" in pdf:
        docbuilder = _resoudre(_texte(pdf, "docbuilder", "", nom,
                                      nom_section="conversion_pdf"), dossier_base)
    delai = pdf.get("delai", 300)
    if not isinstance(delai, int) or isinstance(delai, bool) or delai <= 0:
        raise ErreurConfiguration(_("[conversion_pdf] delai doit être un nombre entier de "
                                    "secondes, positif (ex. delai = 300)."), Position(nom))

    # Diffusion (D49) : facultative ; sans dossier, la diffusion est refusée
    # avec un message qui renvoie à ce réglage.
    dossier_diffusion = None
    diffusion = donnees.get("diffusion", {})
    if "dossier" in diffusion:
        dossier_diffusion = _resoudre(
            _texte(diffusion, "dossier", "", nom, nom_section="diffusion"), dossier_base)

    if (dossier_diffusion is not None and dossier_bibliotheque is not None
            and _est_dans(dossier_diffusion, dossier_bibliotheque)):
        # Les copies figées sont des .mogen : rangées dans la bibliothèque,
        # « Actualiser » les indexerait et chaque référence deviendrait un
        # doublon (D48) de son document courant.
        raise ErreurConfiguration(
            _("[diffusion] dossier est dans le dossier de la bibliothèque : choisissez un "
              "dossier à part (les révisions diffusées y apparaîtraient comme des doublons de "
              "référence)."),
            Position(nom))

    # Apparence de l'éditeur (D56) : sans effet sur la ligne de commande
    # (la langue, plus bas, vaut aussi pour elle).
    interface = donnees.get("interface", {})
    theme = _texte(interface, "theme", "systeme", nom, nom_section="interface").lower()
    if theme not in THEMES:
        raise ErreurConfiguration(
            _("[interface] theme « {theme} » inconnu ; valeurs possibles : {possibles}.").format(
                theme=theme, possibles=', '.join(THEMES)), Position(nom))
    taille = interface.get("taille_texte", 0)
    if (not isinstance(taille, int) or isinstance(taille, bool)
            or (taille != 0 and not TAILLE_TEXTE_MIN <= taille <= TAILLE_TEXTE_MAX)):
        raise ErreurConfiguration(
            _("[interface] taille_texte doit être 0 (taille du système) ou un nombre entier de "
              "points entre {minimum} et {maximum}.").format(
                minimum=TAILLE_TEXTE_MIN, maximum=TAILLE_TEXTE_MAX), Position(nom))
    # Langue (D72) : interface ET ligne de commande, malgré le nom de la
    # section (« interface » au sens de « ce que voit l'utilisateur »).
    possibles = reglages_langue()
    langue = _texte(interface, "langue", AUTOMATIQUE, nom, nom_section="interface").lower()
    if langue not in possibles:
        raise ErreurConfiguration(
            _("[interface] langue « {langue} » inconnue ; valeurs possibles : {possibles}.")
            .format(langue=langue, possibles=", ".join(possibles)), Position(nom))

    return Configuration(dossier_packs=dossier_packs, pack_defaut=defaut, chemin=chemin,
                         dossier_bibliotheque=dossier_bibliotheque, moteur_pdf=moteur,
                         commande_powershell=powershell, chemin_libreoffice=libreoffice,
                         delai_pdf=delai, dossier_diffusion=dossier_diffusion,
                         chemin_docbuilder=docbuilder, theme=theme, taille_texte=taille,
                         dossiers_existants=tuple(dossiers_existants), langue=langue)


def _resoudre(texte: str, dossier_base: Path) -> Path:
    """Chemin du fichier de configuration : relatif au dossier de ``mogen.toml`` (D16)."""
    chemin = Path(texte)
    return chemin if chemin.is_absolute() else dossier_base / chemin


def _est_dans(dossier: Path, parent: Path) -> bool:
    """Vrai si ``dossier`` est ``parent`` ou l'un de ses sous-dossiers (casse
    ignorée sous Windows, « .. » résolus)."""
    dossier_normal = os.path.normcase(os.path.abspath(dossier))
    parent_normal = os.path.normcase(os.path.abspath(parent))
    try:
        return os.path.commonpath([dossier_normal, parent_normal]) == parent_normal
    except ValueError:
        # Windows : lecteurs différents (C: et D:) → pas de chemin commun.
        return False


def _commande(texte: str, dossier_base: Path) -> str:
    """Commande d'un programme : un nom seul (« powershell.exe », cherché dans
    le PATH) reste tel quel ; un chemin relatif est résolu comme les autres."""
    if "/" in texte or "\\" in texte:
        return str(_resoudre(texte, dossier_base))
    return texte


def _texte(section: dict, cle: str, defaut: str, nom_fichier: str,
           nom_section: str = "packs") -> str:
    """Valeur texte non vide d'une clé, ou ``defaut`` si elle est absente.

    Paramètres :
        nom_section : nom de la section, pour le message d'erreur.
    """
    valeur = section.get(cle, defaut)
    if not isinstance(valeur, str) or not valeur.strip():
        raise ErreurConfiguration(
            _("[{nom_section}] {cle} doit être un texte non vide entre guillemets.").format(
                nom_section=nom_section, cle=cle),
            Position(nom_fichier))
    return valeur.strip()


def reglage_langue(chemin: Path | None = None) -> str:
    """Réglage ``langue`` de ``mogen.toml`` (D72), lu au démarrage.

    Sert aux points d'entrée (``mogen/__main__.py``, ``gui/application.py``),
    qui doivent fixer la langue **avant** d'afficher quoi que ce soit, y
    compris le message d'un ``mogen.toml`` invalide : dans ce cas (ou fichier
    absent), « auto » est rendu sans message ; l'erreur sera signalée ensuite
    par la lecture normale de la configuration.

    Paramètres :
        chemin : fichier à lire ; ``None`` = ``mogen.toml`` du dossier principal.

    Retour :
        « auto » ou un code de langue.
    """
    try:
        return charger_configuration(chemin).langue
    except ErreurConfiguration:
        return AUTOMATIQUE


# ---------------------------------------------------------------------------
# Écriture de mogen.toml (Préférences, D55)
# ---------------------------------------------------------------------------

def chemin_pour_configuration(chemin: Path | str, dossier_base: Path | None = None) -> str:
    """Texte à écrire dans ``mogen.toml`` pour un chemin choisi dans l'interface.

    Un chemin situé dans le dossier de ``mogen.toml`` (le dossier principal de
    MOGen) est écrit **relatif** (D16 : MOGen reste déplaçable avec ses outils,
    par exemple ``outils\\Doc builder\\docbuilder.exe``) ; un chemin ailleurs
    (autre lecteur, ``D:\\PortableApps``) est écrit tel quel.

    Paramètres :
        chemin       : chemin absolu ou relatif.
        dossier_base : dossier de ``mogen.toml`` ; défaut : dossier principal.
    """
    dossier_base = Path(dossier_base) if dossier_base is not None else DOSSIER_PRINCIPAL
    chemin = Path(chemin)
    if not chemin.is_absolute():
        return str(chemin)
    if _est_dans(chemin, dossier_base):
        relatif = os.path.relpath(os.path.abspath(chemin), os.path.abspath(dossier_base))
        return relatif
    return str(chemin)


def valeur_toml(valeur: str | int | bool | list | tuple) -> str:
    """Valeur écrite dans ``mogen.toml``.

    Liste (D65, dossiers des documents existants) : sur une ligne,
    ``['a', 'b']``, chaque élément écrit comme un texte.

    Texte : chaîne **littérale** entre apostrophes (les « \\ » des chemins
    Windows s'écrivent tels quels, comme dans le fichier livré) ; s'il contient
    une apostrophe, chaîne entre guillemets avec échappements (JSON en est un
    sous-ensemble valide pour TOML).
    """
    if isinstance(valeur, bool):
        return "true" if valeur else "false"
    if isinstance(valeur, int):
        return str(valeur)
    if isinstance(valeur, (list, tuple)):
        return "[" + ", ".join(valeur_toml(str(element)) for element in valeur) + "]"
    texte = str(valeur)
    if "'" not in texte and "\n" not in texte and "\r" not in texte:
        return f"'{texte}'"
    return json.dumps(texte, ensure_ascii=False)


#: Ligne d'en-tête de section : « [nom] », commentaire de fin permis.
_ENTETE = re.compile(r"^\s*\[\s*([A-Za-z0-9_\-]+)\s*\]\s*(#.*)?$")


def _ligne_cle(ligne: str, cle: str) -> str | None:
    """« active » si la ligne règle ``cle``, « commentee » si elle est en
    commentaire (« # cle = … », modèle du fichier livré), sinon ``None``."""
    if re.match(rf"^\s*{re.escape(cle)}\s*=", ligne):
        return "active"
    if re.match(rf"^\s*#\s*{re.escape(cle)}\s*=", ligne):
        return "commentee"
    return None


def _lignes_de_suite(lignes: list[str], numero: int, fin: int) -> list[int]:
    """Numéros des lignes qui prolongent un réglage ouvert sur la ligne ``numero``.

    Seul cas en TOML : une liste ``cle = [`` écrite sur plusieurs lignes
    (crochets non refermés). Le décompte des crochets ignore ceux des
    chaînes simples et des commentaires, ce qui suffit pour des chemins.
    """
    def solde(ligne: str) -> int:
        compte, chaine = 0, None
        for caractere in ligne:
            if chaine:
                if caractere == chaine:
                    chaine = None
            elif caractere in "'\"":
                chaine = caractere
            elif caractere == "#":
                break
            elif caractere == "[":
                compte += 1
            elif caractere == "]":
                compte -= 1
        return compte

    valeur = lignes[numero].split("=", 1)[1] if "=" in lignes[numero] else ""
    ouverts = solde(valeur)
    suite = []
    j = numero + 1
    while ouverts > 0 and j < fin:
        suite.append(j)
        ouverts += solde(lignes[j])
        j += 1
    return suite


def remplacer_reglage(texte: str, section: str, cle: str,
                      valeur: str | int | bool | list | None) -> str:
    """Texte de ``mogen.toml`` avec un réglage changé, le reste intact.

    Règles (D55) :
        - la ligne active ``cle = …`` de la section est remplacée ;
        - sinon, la **première ligne en commentaire** ``# cle = …`` de la
          section devient la ligne active (le fichier livré contient ces
          modèles : le réglage apparaît à l'endroit prévu, sous son explication) ;
        - sinon, la ligne est ajoutée à la fin de la section ;
        - section absente : ajoutée à la fin du fichier ;
        - ``valeur`` ``None`` : la ligne active est **mise en commentaire**
          (valeur par défaut rétablie, l'ancienne valeur reste visible comme
          exemple) ; rien n'est fait s'il n'y en a pas.

    Paramètres :
        texte : contenu actuel (fins de ligne « \\n »).

    Retour :
        Le nouveau contenu.
    """
    lignes = texte.split("\n")
    debut = fin = None
    for numero, ligne in enumerate(lignes):
        trouve = _ENTETE.match(ligne)
        if trouve is None:
            continue
        if debut is not None:
            fin = numero
            break
        if trouve.group(1) == section:
            debut = numero
    nouvelle = None if valeur is None else f"{cle} = {valeur_toml(valeur)}"

    if debut is None:
        if nouvelle is None:
            return texte
        while lignes and lignes[-1] == "":
            lignes.pop()
        lignes += ["", f"[{section}]", nouvelle, ""]
        return "\n".join(lignes)

    fin = len(lignes) if fin is None else fin
    actives = [i for i in range(debut + 1, fin) if _ligne_cle(lignes[i], cle) == "active"]
    commentees = [i for i in range(debut + 1, fin) if _ligne_cle(lignes[i], cle) == "commentee"]
    # Une liste écrite à la main sur plusieurs lignes (D65) : ses lignes de
    # suite font partie du réglage et sont traitées avec lui.
    suites = {i: _lignes_de_suite(lignes, i, fin) for i in actives}
    if nouvelle is None:
        for i in actives:
            for j in [i] + suites[i]:
                lignes[j] = "# " + lignes[j].lstrip()
        return "\n".join(lignes)
    for i in sorted(actives, reverse=True):
        for j in reversed(suites[i]):
            del lignes[j]
    if actives:
        lignes[actives[0]] = nouvelle
        for i in reversed(actives[1:]):   # doublon : TOML le refuserait de toute façon
            del lignes[i]
    elif commentees:
        lignes[commentees[0]] = nouvelle
    else:
        # Après la dernière ligne non vide de la section (avant les lignes
        # vides qui la séparent de la suivante).
        position = fin
        while position - 1 > debut and not lignes[position - 1].strip():
            position -= 1
        lignes.insert(position, nouvelle)
    return "\n".join(lignes)


def modifier_configuration(changements: dict[tuple[str, str], str | int | bool | list | None],
                           chemin: Path | None = None) -> Configuration:
    """Enregistre des réglages dans ``mogen.toml`` (Fichier › Préférences, D55).

    Le fichier n'est remplacé qu'après contrôle complet du résultat
    (``charger_configuration`` sur le nouveau texte) ; l'écriture est
    atomique (fichier temporaire à côté, puis remplacement). Commentaires,
    ordre et autres réglages sont conservés ; fins de ligne du fichier
    conservées (« \\r\\n » sous Windows).

    Paramètres :
        changements : {(section, clé): valeur} ; valeur ``None`` = réglage
                      retiré (ligne mise en commentaire, valeur par défaut).
        chemin      : fichier ; ``None`` = ``mogen.toml`` du dossier principal.
                      Absent : créé.

    Retour :
        La ``Configuration`` relue après écriture.

    Exceptions :
        ErreurConfiguration : réglage refusé (message de la relecture, par
        exemple dossier de diffusion dans la bibliothèque) ou écriture
        impossible. Le fichier reste alors inchangé.
    """
    chemin = Path(chemin) if chemin is not None else CHEMIN_CONFIGURATION
    nom = chemin.name
    try:
        brut = chemin.read_bytes() if chemin.is_file() else b""
    except OSError as erreur:
        raise ErreurConfiguration(_("lecture impossible : {erreur}").format(erreur=erreur), Position(nom)) from erreur
    bom = brut.startswith(b"\xef\xbb\xbf")
    try:
        texte = brut.decode("utf-8-sig")
    except UnicodeDecodeError as erreur:
        raise ErreurConfiguration(_("le fichier n'est pas encodé en UTF-8."),
                                  Position(nom)) from erreur
    fin_ligne = "\r\n" if "\r\n" in texte else "\n"
    texte = texte.replace("\r\n", "\n")
    for (section, cle), valeur in changements.items():
        if section not in CLES_AUTORISEES or cle not in CLES_AUTORISEES[section]:
            # Erreur de programmation (l'interface ne propose que des clés connues).
            raise ErreurConfiguration(_("réglage inconnu [{section}] {cle}.").format(
                                          section=section, cle=cle), Position(nom))
        texte = remplacer_reglage(texte, section, cle, valeur)

    # Contrôle avant écriture : même analyse qu'à la lecture, même dossier de
    # référence (chemins relatifs).
    configuration = _configuration_depuis_texte(texte, nom, chemin.parent, chemin)
    donnees = texte.replace("\n", fin_ligne).encode("utf-8")
    if bom:
        donnees = b"\xef\xbb\xbf" + donnees
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        descripteur, provisoire = tempfile.mkstemp(prefix=".~mogen-", suffix=".toml",
                                                   dir=chemin.parent)
        try:
            with os.fdopen(descripteur, "wb") as fichier:
                fichier.write(donnees)
            if chemin.is_file():
                # mkstemp crée un fichier lisible par son seul propriétaire :
                # le fichier remplacé garde ses droits d'accès.
                os.chmod(provisoire, chemin.stat().st_mode & 0o7777)
            os.replace(provisoire, chemin)
        finally:
            if os.path.exists(provisoire):
                os.remove(provisoire)
    except OSError as erreur:
        raise ErreurConfiguration(_("écriture impossible : {erreur} (fichier ouvert dans un "
                                    "autre programme, ou dossier en lecture seule ?)").format(
                                      erreur=erreur),
                                  Position(nom)) from erreur
    return configuration
