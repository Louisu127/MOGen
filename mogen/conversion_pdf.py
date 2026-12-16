"""
conversion_pdf.py — Conversion du document Word (.docx) en PDF.

Rôle du module
--------------
Produire le PDF d'un document Word généré par ``rendu_docx`` (D2 : le PDF
est une **conversion du Word**, document officiel ; les deux sont identiques
par construction). Trois moteurs, au choix dans ``mogen.toml`` ou dans
Fichier › Préférences (D4, D52, D54) :

- ``word`` (défaut) : **Microsoft Word** installé sur le poste, piloté par
  **PowerShell** (objet COM « Word.Application »). Aucune bibliothèque Python
  à installer, aucun droit administrateur : PowerShell et Word sont déjà sur
  le poste. Avant l'export, Word **recalcule les champs** (sommaire, renvois,
  numéros de page) : le PDF a un sommaire juste sans ouvrir le Word.
- ``libreoffice`` : **LibreOffice portable** (``soffice --headless``), chemin
  de ``soffice.exe`` dans ``mogen.toml``. Moteur de secours (poste sans Word,
  ou Word bloqué par la politique informatique). **Limite** : LibreOffice ne
  recalcule pas le sommaire Word ; le PDF garde le texte provisoire du
  sommaire du modèle. Le rendu peut aussi différer un peu de Word (polices).
- ``docbuilder`` (D54, **à l'essai**) : **ONLYOFFICE Document Builder**
  (``docbuilder.exe``, archive zip extraite, sans installation), chemin dans
  ``mogen.toml``. MOGen écrit un petit script qui ouvre le Word, **met à jour
  le sommaire** (deux passes : contenu, puis numéros de page) et l'enregistre
  en PDF. **Limite connue** : la version gratuite de Document Builder ajoute
  un **filigrane** sur tous les documents produits (documentation
  d'ONLYOFFICE) ; une licence commerciale le retire. À réserver aux essais
  tant que ce point n'est pas réglé.

Pas de bascule silencieuse d'un moteur à l'autre : un PDF produit par un
autre moteur que celui choisi pourrait différer du Word officiel sans que
l'utilisateur le sache. En cas d'échec, le message dit quoi régler.

Place dans l'architecture
-------------------------
    rendu_docx.generer_docx ─► .docx ─► conversion_pdf.convertir_en_pdf ─► .pdf
                                              ├─ ConvertisseurWord (PowerShell + COM)
                                              ├─ ConvertisseurLibreOffice (soffice)
                                              └─ ConvertisseurDocBuilder (docbuilder.exe)

Utilisé par l'éditeur (Fichier › Générer le PDF, bouton « Tester » des
préférences), la ligne de commande (``generer --pdf``) et la diffusion
(``diffusion.diffuser``). Dépend de ``config`` (réglages), ``erreurs`` ;
``rendu_docx`` seulement dans ``generer_pdf`` (import local : python-docx
n'est pas nécessaire pour convertir un Word existant).

Conventions
-----------
- Le Word d'entrée n'est **jamais modifié** : la conversion travaille sur une
  copie dont le réglage ``updateFields`` (« mettre à jour les champs à
  l'ouverture ? », posé par ``rendu_docx``) est retiré, car Word piloté par
  programme ne doit afficher aucune question.
- PDF écrit de façon **atomique** : fichier temporaire à côté, puis
  remplacement. Un PDF ouvert dans un lecteur (Windows interdit alors de le
  remplacer) donne un message clair, l'ancien PDF reste intact.
- Word : les chemins sont passés à PowerShell par des **variables
  d'environnement** (``MOGEN_DOCX``, ``MOGEN_PDF``) et le script par
  ``-EncodedCommand`` : aucun problème de guillemets, d'espaces ou
  d'accents dans les chemins. Un script passé ainsi n'est pas un fichier
  ``.ps1`` : la stratégie d'exécution de PowerShell ne s'y applique pas.
- Doc Builder : le script est un fichier ``.docbuilder`` écrit dans un
  dossier temporaire ; les chemins y sont écrits comme **chaînes JavaScript**
  (``json.dumps`` : guillemets, « \\ » et accents échappés) avec l'objet
  ``builderJS``, qui accepte des valeurs JavaScript (l'objet ``builder``, lui,
  lit ses arguments ligne par ligne sans vrai analyseur). Chemins en « / » :
  acceptés par Windows et sans échappement à interpréter.
- Délai maximal (``[conversion_pdf] delai``, 300 s par défaut) : au-delà, la
  conversion est abandonnée (Word bloqué par une boîte invisible, par
  exemple).
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .erreurs import ErreurConfiguration, ErreurMogen, Position
from .traduction import N_, _

#: Moteurs possibles (``[conversion_pdf] moteur``).
MOTEURS = ("word", "libreoffice", "docbuilder")

#: Nom affiché de chaque moteur (préférences, messages).
NOMS_MOTEURS = {
    "word": N_("Microsoft Word (piloté par PowerShell)"),
    "libreoffice": N_("LibreOffice portable"),
    "docbuilder": N_("ONLYOFFICE Document Builder (essai)"),
}
# Libellés marqués N_ (D72) : traduits à l'affichage par ``_()``.

#: Délai maximal d'une conversion, en secondes, si mogen.toml n'en donne pas.
DELAI_PAR_DEFAUT = 300

#: Noms possibles de l'exécutable de Document Builder (Windows, Linux).
NOMS_DOCBUILDER = ("docbuilder.exe", "docbuilder", "documentbuilder")

#: Script PowerShell de conversion par Word. Lit les chemins dans les
#: variables d'environnement MOGEN_DOCX / MOGEN_PDF ; écrit l'erreur sur la
#: sortie d'erreur et rend le code 1 en cas d'échec. Word est toujours fermé
#: (bloc finally), sans enregistrer le document, ouvert en lecture seule.
SCRIPT_WORD = r"""
$ErrorActionPreference = 'Stop'
$entree = $env:MOGEN_DOCX
$sortie = $env:MOGEN_PDF
$word = $null
$doc = $null
$code = 0
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0                      # wdAlertsNone : aucune question
    # Open(FileName, ConfirmConversions, ReadOnly, AddToRecentFiles)
    $doc = $word.Documents.Open($entree, $false, $true, $false)
    # Deux passes : les numéros de page du sommaire dépendent du sommaire lui-même.
    foreach ($passe in 1..2) {
        foreach ($table in $doc.TablesOfContents) { [void]$table.Update() }
        foreach ($partie in $doc.StoryRanges) {
            $zone = $partie
            while ($zone -ne $null) {
                [void]$zone.Fields.Update()
                $zone = $zone.NextStoryRange
            }
        }
    }
    $doc.ExportAsFixedFormat($sortie, 17)        # 17 = wdExportFormatPDF
}
catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    $code = 1
}
finally {
    if ($doc -ne $null) { try { $doc.Close(0) } catch {} }      # 0 = sans enregistrer
    if ($word -ne $null) {
        try { $word.Quit(0) } catch {}
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    }
}
exit $code
"""

#: Script Document Builder (D54). Repères remplacés par des chaînes
#: JavaScript (``json.dumps``) : dossier temporaire, Word d'entrée, PDF de
#: sortie. Règles des fichiers .docbuilder (documentation d'ONLYOFFICE) : une
#: commande ``builder``/``builderJS`` par ligne ; le code JavaScript se place
#: entre l'ouverture et l'enregistrement du fichier ; « // » commente.
#: Sommaire : ``UpdateAllTOC(false)`` recalcule les entrées, puis
#: ``UpdateAllTOC(true)`` seulement les numéros de page, qui ont pu bouger
#: quand le sommaire a changé de longueur (même raison que les deux passes de
#: Word).
SCRIPT_DOCBUILDER = """\
// Script écrit par MOGen : conversion d'un Word en PDF (ne pas modifier).
builderJS.SetTmpFolder({temporaire});
builderJS.OpenFile({entree});
var documentMogen = Api.GetDocument();
documentMogen.UpdateAllTOC(false);
documentMogen.UpdateAllTOC(true);
builderJS.SaveFile("pdf", {sortie});
builderJS.CloseFile();
"""


# ---------------------------------------------------------------------------
# Convertisseurs
# ---------------------------------------------------------------------------

@dataclass
class ConvertisseurWord:
    """Conversion par Microsoft Word, piloté par PowerShell (moteur « word »).

    Attributs :
        powershell : commande ou chemin de PowerShell (``[conversion_pdf]
                     powershell``, défaut « powershell.exe », trouvé dans le
                     PATH de Windows).
        delai      : délai maximal en secondes.
    """

    powershell: str = "powershell.exe"
    delai: int = DELAI_PAR_DEFAUT
    nom: str = "Word"

    def convertir(self, docx: Path, pdf: Path) -> None:
        """Convertit ``docx`` en ``pdf`` (chemins absolus).

        Exceptions :
            ErreurConfiguration : pas sous Windows, ou PowerShell introuvable.
            ErreurMogen         : Word n'a pas pu convertir (message de Word),
                                  ou délai dépassé.
        """
        if sys.platform != "win32":
            raise ErreurConfiguration(
                _("la conversion PDF par Word n'est possible que sous Windows ; réglez "
                  "[conversion_pdf] moteur = \"libreoffice\" dans mogen.toml."))
        # -EncodedCommand attend le script en UTF-16 petit-boutiste, en base64.
        script = base64.b64encode(SCRIPT_WORD.encode("utf-16-le")).decode("ascii")
        environnement = dict(os.environ, MOGEN_DOCX=str(docx), MOGEN_PDF=str(pdf))
        commande = [self.powershell, "-NoProfile", "-NonInteractive", "-EncodedCommand", script]
        resultat = _lancer(commande, environnement, self.delai, "PowerShell",
                           "[conversion_pdf] powershell")
        if resultat.returncode != 0 or not pdf.is_file():
            detail = _derniere_ligne(resultat.stderr) or _("aucun message")
            raise ErreurMogen(
                _("Word n'a pas pu convertir {fichier} en PDF : {detail}. Vérifiez que Word est "
                  "installé et qu'il s'ouvre normalement ; sinon, réglez [conversion_pdf] moteur "
                  "= \"libreoffice\" dans mogen.toml.").format(fichier=docx.name, detail=detail))


@dataclass
class ConvertisseurLibreOffice:
    """Conversion par LibreOffice portable (moteur « libreoffice »).

    Attributs :
        soffice : chemin de ``soffice.exe`` (``[conversion_pdf] libreoffice``).
        delai   : délai maximal en secondes.

    Un **profil temporaire** est utilisé (``-env:UserInstallation``) : la
    conversion fonctionne même si LibreOffice est déjà ouvert par
    l'utilisateur (sinon soffice confierait le travail à l'instance ouverte
    et rendrait la main sans rien produire).
    """

    soffice: Path
    delai: int = DELAI_PAR_DEFAUT
    nom: str = "LibreOffice"

    def convertir(self, docx: Path, pdf: Path) -> None:
        """Convertit ``docx`` en ``pdf``.

        Exceptions :
            ErreurConfiguration : soffice introuvable.
            ErreurMogen         : conversion échouée ou délai dépassé.
        """
        with tempfile.TemporaryDirectory(prefix="mogen-lo-") as temporaire:
            dossier = Path(temporaire)
            profil = (dossier / "profil").as_uri()
            sortie = dossier / "sortie"
            commande = [str(self.soffice), f"-env:UserInstallation={profil}", "--headless",
                        "--norestore", "--convert-to", "pdf", "--outdir", str(sortie), str(docx)]
            resultat = _lancer(commande, None, self.delai, "LibreOffice",
                               "[conversion_pdf] libreoffice")
            produit = sortie / f"{docx.stem}.pdf"
            if resultat.returncode != 0 or not produit.is_file():
                detail = _derniere_ligne(resultat.stderr or resultat.stdout) or _("aucun message")
                raise ErreurMogen(_("LibreOffice n'a pas pu convertir {fichier} en PDF : {detail}.").format(
                                      fichier=docx.name, detail=detail))
            shutil.move(str(produit), str(pdf))


@dataclass
class ConvertisseurDocBuilder:
    """Conversion par ONLYOFFICE Document Builder (moteur « docbuilder », D54).

    Attributs :
        docbuilder : chemin de ``docbuilder.exe`` (``[conversion_pdf]
                     docbuilder``).
        delai      : délai maximal en secondes. Le premier lancement peut être
                     long : Document Builder recense alors les polices du poste.

    Fonctionnement : un script ``conversion.docbuilder`` est écrit dans un
    dossier temporaire (avec le dossier de travail de Document Builder), puis
    ``docbuilder.exe conversion.docbuilder`` est lancé depuis le dossier de
    l'exécutable (ses bibliothèques et ses fichiers ``sdkjs`` sont à côté).
    Le code de sortie de Document Builder ne suffit pas à dire si le PDF a
    été produit : c'est la présence du PDF qui fait foi.
    """

    docbuilder: Path
    delai: int = DELAI_PAR_DEFAUT
    nom: str = "Document Builder"

    def convertir(self, docx: Path, pdf: Path) -> None:
        """Convertit ``docx`` en ``pdf``.

        Exceptions :
            ErreurConfiguration : docbuilder.exe introuvable.
            ErreurMogen         : conversion échouée ou délai dépassé.
        """
        executable = Path(self.docbuilder)
        if not executable.is_file():
            raise ErreurConfiguration(
                _("Document Builder introuvable ({executable}) : vérifiez [conversion_pdf] "
                  "docbuilder dans mogen.toml (ou Fichier › Préférences › Conversion PDF).").format(
                    executable=executable))
        with tempfile.TemporaryDirectory(prefix="mogen-db-") as temporaire:
            dossier = Path(temporaire)
            travail = dossier / "travail"
            travail.mkdir()
            produit = dossier / "sortie.pdf"
            script = dossier / "conversion.docbuilder"
            script.write_text(script_docbuilder(docx, produit, travail), encoding="utf-8")
            resultat = _lancer([str(executable), str(script)], None, self.delai,
                               "Document Builder", "[conversion_pdf] docbuilder",
                               dossier_courant=executable.parent)
            if not produit.is_file():
                detail = (_derniere_ligne(resultat.stderr) or _derniere_ligne(resultat.stdout)
                          or _("code de sortie {code}").format(
                                 code=resultat.returncode))
                raise ErreurMogen(
                    _("Document Builder n'a pas pu convertir {fichier} en PDF : {detail}. Vérifiez "
                      "que l'archive de Document Builder a été entièrement extraite "
                      "(docbuilder.exe et ses fichiers à côté).").format(
                        fichier=docx.name, detail=detail))
            shutil.move(str(produit), str(pdf))


def script_docbuilder(docx: Path, pdf: Path, travail: Path) -> str:
    """Texte du script Document Builder qui convertit ``docx`` en ``pdf``.

    Paramètres :
        docx    : Word à lire.
        pdf     : PDF à écrire.
        travail : dossier temporaire de Document Builder (``SetTmpFolder``).

    Les chemins sont écrits en chaînes JavaScript sûres (voir l'en-tête).
    """
    def chaine(chemin: Path) -> str:
        return json.dumps(Path(chemin).resolve().as_posix(), ensure_ascii=False)

    return SCRIPT_DOCBUILDER.format(temporaire=chaine(travail), entree=chaine(docx),
                                    sortie=chaine(pdf))


def trouver_docbuilder(dossier: Path, profondeur: int = 4) -> Path | None:
    """Cherche ``docbuilder.exe`` dans un dossier et ses sous-dossiers.

    Sert au bouton « Détecter » des préférences : une archive zip extraite
    place souvent l'exécutable dans un sous-dossier (« Doc builder\\
    DocumentBuilder-x64\\docbuilder.exe »).

    Paramètres :
        dossier    : dossier de départ (ex. ``MOGen/outils``).
        profondeur : nombre de niveaux de sous-dossiers parcourus au plus.

    Retour :
        Le fichier trouvé le moins profond (ordre alphabétique à égalité), ou
        ``None``.
    """
    dossier = Path(dossier)
    if not dossier.is_dir():
        return None
    trouves: list[Path] = []
    noms = {nom.lower() for nom in NOMS_DOCBUILDER}
    for racine, sous_dossiers, fichiers in os.walk(dossier):
        niveau = len(Path(racine).relative_to(dossier).parts)
        if niveau >= profondeur:
            sous_dossiers[:] = []   # ne pas descendre plus bas
        sous_dossiers.sort()
        for fichier in sorted(fichiers):
            if fichier.lower() in noms:
                trouves.append(Path(racine) / fichier)
    if not trouves:
        return None
    return min(trouves, key=lambda chemin: (len(chemin.parts), str(chemin).lower()))


def _lancer(commande: list[str], environnement, delai: int, nom: str,
            reglage: str, dossier_courant: Path | None = None) -> subprocess.CompletedProcess:
    """Lance un programme externe et attend sa fin.

    Paramètres :
        nom             : nom du programme pour les messages.
        reglage         : clé de mogen.toml à corriger s'il est introuvable.
        dossier_courant : dossier de lancement (``None`` : celui de MOGen).

    Exceptions :
        ErreurConfiguration : programme introuvable.
        ErreurMogen         : délai dépassé.
    """
    options = {}
    if sys.platform == "win32":
        # Pas de fenêtre de console qui clignote quand l'éditeur convertit.
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    if dossier_courant is not None:
        options["cwd"] = str(dossier_courant)
    try:
        return subprocess.run(commande, env=environnement, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=delai,
                              stdin=subprocess.DEVNULL, **options)
    except FileNotFoundError as erreur:
        raise ErreurConfiguration(_("{nom} introuvable ({commande}) : vérifiez {reglage} dans "
                                    "mogen.toml.").format(
                                      nom=nom, commande=commande[0], reglage=reglage)) from erreur
    except subprocess.TimeoutExpired as erreur:
        raise ErreurMogen(_("{nom} n'a pas terminé la conversion en {delai} s : abandon. Si "
                            "{nom} est resté ouvert (gestionnaire des tâches), fermez-le, puis "
                            "réessayez ; le délai se règle dans mogen.toml ([conversion_pdf] "
                            "delai).").format(nom=nom, delai=delai)) from erreur


def _derniere_ligne(texte: str | None) -> str:
    """Dernière ligne non vide d'un message (le plus utile), sans point final."""
    lignes = [ligne.strip() for ligne in (texte or "").splitlines() if ligne.strip()]
    return lignes[-1].rstrip(".") if lignes else ""


def convertisseur_depuis_configuration(configuration):
    """Convertisseur réglé dans ``mogen.toml`` (``config.Configuration``).

    Exceptions :
        ErreurConfiguration : moteur « libreoffice » sans chemin de soffice, ou
                              « docbuilder » sans chemin de docbuilder.exe.
    """
    if configuration.moteur_pdf == "libreoffice":
        if configuration.chemin_libreoffice is None:
            raise ErreurConfiguration(
                _("conversion PDF par LibreOffice : indiquez le chemin de soffice.exe dans "
                  "mogen.toml ([conversion_pdf] libreoffice = '…\\program\\soffice.exe')."))
        return ConvertisseurLibreOffice(configuration.chemin_libreoffice, configuration.delai_pdf)
    if configuration.moteur_pdf == "docbuilder":
        chemin = getattr(configuration, "chemin_docbuilder", None)
        if chemin is None:
            raise ErreurConfiguration(
                _("conversion PDF par Document Builder : indiquez le chemin de docbuilder.exe "
                  "dans Fichier › Préférences › Conversion PDF (ou dans mogen.toml : "
                  "[conversion_pdf] docbuilder = 'outils\\Doc builder\\docbuilder.exe')."))
        return ConvertisseurDocBuilder(chemin, configuration.delai_pdf)
    return ConvertisseurWord(configuration.commande_powershell, configuration.delai_pdf)


# ---------------------------------------------------------------------------
# Conversion d'un fichier
# ---------------------------------------------------------------------------

def _copie_sans_question(docx: Path, copie: Path) -> None:
    """Copie du .docx sans le réglage ``updateFields`` (question à l'ouverture).

    ``rendu_docx`` demande à Word de mettre à jour les champs à l'ouverture
    (pour l'utilisateur qui ouvre le Word) ; piloté par programme, Word ne
    doit poser aucune question : la mise à jour est faite par le script.
    """
    with zipfile.ZipFile(docx) as entree, zipfile.ZipFile(copie, "w",
                                                          zipfile.ZIP_DEFLATED) as sortie:
        for element in entree.infolist():
            octets = entree.read(element.filename)
            if element.filename == "word/settings.xml":
                octets = re.sub(rb"<w:updateFields\b[^>]*/>", b"", octets)
            sortie.writestr(element, octets)


def convertir_en_pdf(docx: Path, pdf: Path | None, convertisseur) -> Path:
    """Convertit un document Word en PDF (écriture atomique).

    Paramètres :
        docx          : document Word existant (non modifié).
        pdf           : PDF à écrire ; ``None`` = même nom que le Word, en .pdf.
        convertisseur : ``ConvertisseurWord``, ``ConvertisseurLibreOffice`` ou
                        ``ConvertisseurDocBuilder``
                        (``convertisseur_depuis_configuration``).

    Retour :
        Le PDF écrit.

    Exceptions :
        ErreurConfiguration : moteur mal réglé ou introuvable.
        ErreurMogen         : conversion échouée, ou PDF ouvert ailleurs.
    """
    docx = Path(docx).resolve()
    pdf = (Path(pdf) if pdf is not None else docx.with_suffix(".pdf")).resolve()
    if not docx.is_file():
        raise ErreurMogen(_("document Word introuvable : {docx}").format(docx=docx))
    pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mogen-pdf-") as temporaire:
        dossier = Path(temporaire)
        # Copie au même nom (LibreOffice nomme le PDF d'après le Word).
        copie = dossier / docx.name
        _copie_sans_question(docx, copie)
        produit = dossier / f"{docx.stem}.pdf"
        convertisseur.convertir(copie, produit)
        descripteur, provisoire = tempfile.mkstemp(prefix=".~mogen-", suffix=".pdf",
                                                   dir=pdf.parent)
        os.close(descripteur)
        try:
            shutil.copyfile(produit, provisoire)
            os.replace(provisoire, pdf)
        except PermissionError as erreur:
            raise ErreurMogen(_("impossible de remplacer {fichier} : le PDF est probablement ouvert "
                                "dans un lecteur ; fermez-le puis recommencez.").format(
                                  fichier=pdf.name),
                              Position(str(pdf))) from erreur
        finally:
            if os.path.exists(provisoire):
                os.remove(provisoire)
    return pdf


def generer_pdf(document, pack, docx: Path, convertisseur,
                brouillon: bool = False) -> tuple[Path, Path]:
    """Génère le Word d'un document puis son PDF, à côté l'un de l'autre.

    Paramètres :
        document      : document lu (``modele.Document``), sans erreur.
        pack          : pack du document.
        docx          : Word à écrire (le PDF a le même nom, en .pdf).
        convertisseur : moteur de conversion.
        brouillon     : filigrane « BROUILLON » (D63), repris par le PDF.

    Retour :
        (Word, PDF).

    Exceptions :
        Celles de ``rendu_docx.generer_docx`` et de ``convertir_en_pdf``.
    """
    from . import rendu_docx  # import local : python-docx seulement si on génère

    rendu_docx.generer_docx(document, pack, docx, brouillon=brouillon)
    return Path(docx), convertir_en_pdf(docx, None, convertisseur)
