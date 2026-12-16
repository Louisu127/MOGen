"""
rendu_docx.py — Construction du document Word (.docx) à partir d'un document MOGen.

Rôle du module
--------------
Produire le document officiel (D2) à partir :
- du **document** (modèle interne, ``modele.Document``) : le contenu ;
- du **pack** (``pack.Pack``) : le modèle Word (apparence) et les réglages
  de mise en page (``ParametresRendu``).

Le rendu se fait en **deux passes** (décision D33) :

1. **Champs** (bibliothèque docxtpl, moteur Jinja) : les repères écrits par
   l'utilisateur dans son modèle Word — ``{{ reference }}``, ``{{ titre }}``,
   boucle ``{%tr for r in historique %}``… — sont remplis, dans la page de
   garde, le cartouche, l'historique, les en-têtes et pieds de page (D30).
   Le repère ``{{ corps }}`` reçoit un marqueur provisoire.
2. **Corps** (bibliothèque python-docx) : à la place du paragraphe marqueur,
   MOGen écrit sections, étapes, blocs et figures, avec les **styles du
   modèle** (jamais de police ni de couleur dans le code, D6).

Ce que produit le corps
-----------------------
- Sections : titre (style ``style_titre_section``), puis leurs blocs.
- Titre « Mode opératoire » (réglable, peut être vide) avant les étapes,
  suivi des blocs d'introduction de la partie opératoire (D38).
- Groupe (chapitre…, D37) : titre au format et au style de son niveau
  (``ParametresRendu.niveaux``, ex. « 2. Dépose » en Titre 2), puis ses
  blocs d'introduction ; ses étapes suivent.
- Étape : titre « Étape 2 – Démonter le carter » (``format_titre_etape``) ;
  le **numéro** est placé dans un signet Word ``_MOGen_<id>``.
- Bloc : un paragraphe du style de son type ; préfixe en gras (« ATTENTION : ») ;
  gras, italique, souligné, exposant, indice ; retours à la ligne internes
  en sauts de ligne (le bloc reste un seul encadré).
- Bloc en liste (``liste: puces`` ou ``numeros``, D36) : un paragraphe par
  ligne non vide, dans le style du type de bloc (l'encadré est gardé), avec
  la numérotation Word du style de liste du pack (``style_liste_puces`` /
  ``style_liste_numeros``) ; chaque liste numérotée repart à 1 ; le préfixe
  (« ATTENTION : ») forme un paragraphe à part, avant la liste.
- Référence à une étape : « étape 2 » où « 2 » est un **renvoi Word** (champ
  REF vers le signet de l'étape, D7) ; référence à un autre document : sa
  seule référence (« DOC012 »), avec le style de caractère du pack
  (``rendu.style_reference_document``, D50).
- Figure : image mise à l'échelle (``ParametresFigure``) puis légende
  « Figure 3 – titre » où « 3 » est un champ SEQ Figure (numérotation Word) ;
  **une légende par figure**, même quand l'étape en a plusieurs (D58).
  Disposition (D31, D58) : celle de l'étape (``Etape.disposition_figures``)
  ou, à défaut, celle du pack :
  - **dessous** : une figure seule est centrée sous les blocs (comme avant
    D58) ; plusieurs figures sont rangées par ``par_rangee`` côte à côte,
    chaque rangée dans un tableau sans bordure centré, toutes les images
    d'une rangée à la **même hauteur** (légendes alignées) ;
  - **côté** : tableau sans bordure, blocs à gauche, figures empilées à
    droite.

Brouillon (D63) : un document dont la révision n'est pas diffusée porte un
**filigrane « BROUILLON »** diagonal, gris, sur toutes les pages (forme VML
placée dans les en-têtes, comme le filigrane de Word : Word et LibreOffice
l'affichent et le reportent dans le PDF). C'est l'appelant qui décide
(``generer_docx(…, brouillon=True)``) : l'éditeur et la ligne de commande
selon que la révision est diffusée ou non, la diffusion jamais.

Les champs (REF, SEQ) sont écrits **avec leur valeur déjà calculée** : le
document est juste même sans mise à jour. Seul le sommaire (champ TOC du
modèle) doit être calculé par Word : le document demande donc à Word de
mettre à jour les champs à l'ouverture (réglage ``updateFields``).

Place dans l'architecture
-------------------------
    lecteur → modele.Document ─┐
    pack.Pack ─────────────────┴─► rendu_docx.generer_docx ─► .docx
                                        (puis conversion PDF, à venir)

Seul module (avec la vérification du modèle, ici aussi) à dépendre de
python-docx et docxtpl, importées au niveau du module : importer
``rendu_docx`` suppose ces bibliothèques installées.

Conventions
-----------
- Le document est **validé** avant rendu : une erreur (référence cassée,
  image manquante…) bloque la génération ; les avertissements non.
- Fichier de sortie par défaut : ``<dossier du document>/<référence>_<révision>.docx``.
- Écriture atomique (fichier temporaire puis remplacement) : un document
  ouvert dans Word ne peut pas être remplacé ; le message le dit.
"""

from __future__ import annotations

import datetime
import io
import os
import re
import tempfile
from pathlib import Path

from docx import Document as ouvrir_docx
from docx.enum.style import WD_STYLE_TYPE
from docx.image.exceptions import UnrecognizedImageError
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.section import Section as SectionDocx
from docx.shared import Cm, Emu, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from docxtpl import DocxTemplate
from jinja2 import TemplateError

from . import images
from . import schema as geometrie_schema
from .erreurs import Diagnostics, ErreurConfiguration, ErreurMogen, ErreurSaisie, Position
from .traduction import _
from .modele import Bloc, Document, Etape, Figure, Groupe, Reference, Segment, Style
from .pack import (
    FICHIER_MODELE,
    DispositionFigure,
    Pack,
    ParametresRendu,
    RenduNiveau,
    decouper_format,
    nom_style_word,
    remplir_format,
)
from .validateur import valider, verifier_fichier

#: Texte provisoire donné au repère {{ corps }} en première passe, puis
#: remplacé par le corps. Sans caractère que Word ou Jinja transformerait.
MARQUEUR_CORPS = "@@MOGEN_CORPS@@"

#: Variables fournies au modèle en plus des métadonnées (voir ARCHITECTURE §6).
#: ``libelle_type`` : nom affiché du type de document (« Procédure », D57),
#: pour la page de garde d'un modèle partagé par plusieurs types.
VARIABLES_FIXES = ("corps", "historique", "date_generation", "libelle_type")

#: Préfixe des signets d'étape. Le « _ » initial les rend invisibles dans la
#: liste des signets de Word (comme ses propres signets de renvoi « _Ref… »).
PREFIXE_SIGNET = "_MOGen_"

#: Texte du filigrane d'un document non diffusé (D63).
TEXTE_BROUILLON = "BROUILLON"

#: Filigrane (D63) : forme VML « texte en arc » (type 136, celui des
#: filigranes de Word), centrée sur la page, tournée de 315° (diagonale du
#: bas gauche au haut droit), gris clair semi-transparent, derrière le texte
#: (z-index négatif). {police} et {texte} sont remplacés à l'insertion.
XML_FILIGRANE = (
    '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    ' xmlns:v="urn:schemas-microsoft-com:vml"'
    ' xmlns:o="urn:schemas-microsoft-com:office:office">'
    '<w:pict>'
    '<v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800"'
    ' path="m@7,l@8,m@5,21600l@6,21600e">'
    '<v:formulas>'
    '<v:f eqn="sum #0 0 10800"/><v:f eqn="prod #0 2 1"/><v:f eqn="sum 21600 0 @1"/>'
    '<v:f eqn="sum 0 0 @2"/><v:f eqn="sum 21600 0 @3"/><v:f eqn="if @0 @3 0"/>'
    '<v:f eqn="if @0 21600 @1"/><v:f eqn="if @0 0 @2"/><v:f eqn="if @0 @4 21600"/>'
    '<v:f eqn="mid @5 @6"/><v:f eqn="mid @8 @5"/><v:f eqn="mid @7 @8"/>'
    '<v:f eqn="mid @6 @7"/><v:f eqn="sum @6 0 @5"/>'
    '</v:formulas>'
    '<v:path textpathok="t" o:connecttype="custom"'
    ' o:connectlocs="@9,0;@10,10800;@11,21600;@12,10800"'
    ' o:connectangles="270,180,90,0"/>'
    '<v:textpath on="t" fitshape="t"/>'
    '<v:handles><v:h position="#0,bottomRight" xrange="6629,14971"/></v:handles>'
    '<o:lock v:ext="edit" text="t" shapetype="t"/>'
    '</v:shapetype>'
    '<v:shape id="MOGenFiligrane{numero}" o:spid="_x0000_s{spid}" type="#_x0000_t136"'
    ' style="position:absolute;margin-left:0;margin-top:0;width:460pt;height:115pt;'
    'rotation:315;z-index:-251654144;mso-position-horizontal:center;'
    'mso-position-horizontal-relative:margin;mso-position-vertical:center;'
    'mso-position-vertical-relative:margin" o:allowincell="f" fillcolor="#c0c0c0"'
    ' stroked="f">'
    '<v:fill opacity=".5"/>'
    '<v:textpath style="font-family:&quot;{police}&quot;;font-size:1pt" string="{texte}"/>'
    '</v:shape>'
    '</w:pict>'
    '</w:r>'
)

#: Identifiant de numérotation Word des légendes de figure (champ SEQ).
SEQUENCE_FIGURES = "Figure"

#: Retrait pris en compte dans une cellule de tableau (marges de cellule
#: par défaut de Word : 0,19 cm de chaque côté).
MARGE_CELLULE = Cm(0.4)

#: EMU (unité de Word) par millimètre : taille des schémas blocs (D68).
EMU_PAR_MM = 36_000

#: Éléments de settings.xml qui doivent suivre <w:updateFields> (ordre
#: imposé par le schéma OOXML ; Word refuse un fichier mal ordonné).
ELEMENTS_APRES_UPDATEFIELDS = (
    "hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids",
    "mathPr", "attachedSchema", "themeFontLang", "clrSchemeMapping",
    "doNotIncludeSubdocsInStats", "doNotAutoCompressPictures", "forceUpgrade",
    "captions", "readModeInkLockDown", "smartTagType", "schemaLibrary",
    "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol", "listSeparator",
)


# ---------------------------------------------------------------------------
# Points d'entrée
# ---------------------------------------------------------------------------

def chemin_sortie_par_defaut(document: Document, dossier: Path | None = None) -> Path:
    """``<dossier>/<référence>_<révision>.docx``.

    Les caractères interdits dans un nom de fichier Windows sont remplacés
    par « - ».

    Paramètres :
        document : document à générer (référence et révision).
        dossier  : dossier de sortie ; défaut : dossier du document. Pour un
                   fichier ``.mogen`` (D41), l'appelant passe le dossier de
                   l'archive : le Word est écrit **à côté** de l'archive,
                   jamais dans le dossier de travail ni dans l'archive.
    """
    reference = document.metadonnees.reference or "document"
    revision = document.metadonnees.revision
    nom = f"{reference}_{revision}" if revision else reference
    nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(nom)).strip(" .") or "document"
    dossier = dossier or document.dossier or Path.cwd()
    return Path(dossier) / f"{nom}.docx"


def generer_fichier(chemin_source: Path, pack: Pack,
                    chemin_sortie: Path | None = None) -> tuple[Path, Diagnostics]:
    """Lit, vérifie et rend un fichier .mogen.yaml.

    Paramètres :
        chemin_source : fichier source.
        pack          : pack à utiliser.
        chemin_sortie : .docx à écrire ; défaut : ``chemin_sortie_par_defaut``.

    Retour :
        (fichier écrit, avertissements de la vérification).

    Exceptions :
        ErreurSaisie        : le document contient des erreurs (toutes listées).
        ErreurConfiguration : le modèle Word du pack est inutilisable.
        ErreurMogen         : écriture impossible (fichier ouvert dans Word…).
    """
    resultat = verifier_fichier(chemin_source, pack.structure)
    if resultat.diagnostics.contient_erreurs:
        raise ErreurSaisie(resultat.diagnostics)
    sortie = Path(chemin_sortie) if chemin_sortie else chemin_sortie_par_defaut(resultat.document)
    generer_docx(resultat.document, pack, sortie)
    return sortie, resultat.diagnostics


def generer_docx(document: Document, pack: Pack, chemin_sortie: Path,
                 date_generation: datetime.date | None = None,
                 brouillon: bool = False) -> Diagnostics:
    """Construit le .docx d'un document déjà lu.

    Paramètres :
        document        : document à rendre (lu, éventuellement modifié dans
                          l'éditeur).
        pack            : pack (modèle Word + réglages).
        chemin_sortie   : fichier .docx à écrire.
        date_generation : date fournie au modèle (``{{ date_generation }}``) ;
                          défaut : aujourd'hui.
        brouillon       : vrai = filigrane « BROUILLON » sur toutes les pages
                          (D63 : révision non diffusée). Faux par défaut : la
                          diffusion produit les documents officiels sans
                          mention ; les autres appelants passent la valeur
                          explicitement (``diffusion.est_brouillon``).

    Retour :
        Avertissements de la validation (les erreurs bloquent).

    Exceptions :
        ErreurSaisie, ErreurConfiguration, ErreurMogen : voir ``generer_fichier``.
    """
    diagnostics = valider(document, pack.structure)
    if diagnostics.contient_erreurs:
        raise ErreurSaisie(diagnostics)
    controle_modele = verifier_modele(pack)
    if controle_modele.contient_erreurs:
        raise ErreurConfiguration(controle_modele)

    contexte = contexte_champs(document, pack, date_generation or datetime.date.today())
    docx = _rendre_champs(pack, contexte)
    _verifier_listes_utilisees(docx, document, pack)
    marqueur = _trouver_marqueur(docx, pack)
    # Images retouchées ou réduites (D59) : écrites dans un dossier
    # temporaire, copiées dans le Word par python-docx, supprimées ensuite.
    with tempfile.TemporaryDirectory(prefix="mogen-images-") as dossier_images:
        _Constructeur(docx, document, pack, marqueur, Path(dossier_images)).construire()
    if brouillon:
        ajouter_filigrane(docx, TEXTE_BROUILLON)
    _demander_mise_a_jour_des_champs(docx)
    _ecrire(docx, Path(chemin_sortie))
    return diagnostics


# ---------------------------------------------------------------------------
# Première passe : champs du modèle (docxtpl)
# ---------------------------------------------------------------------------

def _texte(valeur, format_date: str) -> str:
    """Valeur de métadonnée → texte du modèle (dates au format du pack)."""
    if valeur is None:
        return ""
    if isinstance(valeur, datetime.date):
        return valeur.strftime(format_date)
    return str(valeur)


def contexte_champs(document: Document, pack: Pack, date_generation: datetime.date) -> dict:
    """Valeurs données aux repères du modèle Word.

    - une variable par métadonnée (toutes celles prévues par la structure,
      vides si absentes, pour qu'un champ facultatif non rempli n'affiche
      rien) ;
    - ``historique`` : liste de révisions (``r.indice``, ``r.date``,
      ``r.auteur``, ``r.objet``) ;
    - ``date_generation`` : date du jour ;
    - ``libelle_type`` : nom affiché du type du document (« Procédure »,
      ``structure.libelle``, D57) ; la métadonnée ``type`` reste
      l'identifiant (« procedure ») ;
    - ``corps`` : marqueur remplacé en deuxième passe.
    """
    format_date = pack.rendu.format_date
    contexte = {nom: "" for nom in pack.structure.metadonnees_prevues}
    for nom, valeur in document.metadonnees.valeurs.items():
        contexte[nom] = _texte(valeur, format_date)
    contexte["historique"] = [
        {"indice": r.indice, "date": _texte(r.date, format_date),
         "auteur": r.auteur, "objet": r.objet}
        for r in document.historique
    ]
    contexte["date_generation"] = date_generation.strftime(format_date)
    contexte["libelle_type"] = pack.structure.libelle
    contexte["corps"] = MARQUEUR_CORPS
    return contexte


def _rendre_champs(pack: Pack, contexte: dict):
    """Remplit les champs du modèle ; retourne le document python-docx obtenu.

    Exceptions :
        ErreurConfiguration : modèle illisible ou balise Jinja mal écrite.
    """
    position = Position(f"{pack.nom}/{FICHIER_MODELE}")
    try:
        modele = DocxTemplate(str(pack.chemin_modele))
        modele.render(contexte, autoescape=True)  # « & », « < » des textes échappés
        tampon = io.BytesIO()
        modele.save(tampon)
    except TemplateError as erreur:
        raise ErreurConfiguration(
            _("champ mal écrit dans le modèle Word : {detail}. Vérifiez les {{{{ … }}}} et "
              "{{%tr … %}} (tapez chaque balise d'un seul trait : une balise corrigée lettre par "
              "lettre peut être découpée par Word).").format(
                detail=getattr(erreur, 'message', erreur)),
            position) from erreur
    tampon.seek(0)
    return ouvrir_docx(tampon)


def _texte_paragraphe(p_xml) -> str:
    """Texte brut d'un paragraphe XML (tous ses w:t, y compris dans les liens)."""
    return "".join(t.text or "" for t in p_xml.iter(qn("w:t")))


def _trouver_marqueur(docx, pack: Pack) -> Paragraph:
    """Paragraphe où insérer le corps (celui du repère {{ corps }}).

    Exceptions :
        ErreurConfiguration : repère absent, en double, pas seul dans son
        paragraphe, ou placé dans un tableau.
    """
    position = Position(f"{pack.nom}/{FICHIER_MODELE}")
    corps = docx.element.body
    trouves = [p for p in corps.iter(qn("w:p")) if MARQUEUR_CORPS in _texte_paragraphe(p)]
    if not trouves:
        raise ErreurConfiguration(
            _("repère {{ corps }} absent du corps du modèle Word (il ne doit pas être dans "
              "l'en-tête ou le pied de page) : c'est là que MOGen écrit les étapes."), position)
    if len(trouves) > 1:
        raise ErreurConfiguration(_("le repère {{ corps }} figure plusieurs fois dans le modèle "
                                    "Word ; il doit être unique."), position)
    p_xml = trouves[0]
    if _texte_paragraphe(p_xml).strip() != MARQUEUR_CORPS:
        raise ErreurConfiguration(_("le repère {{ corps }} doit être seul dans son paragraphe "
                                    "(aucun autre texte sur la même ligne)."), position)
    if p_xml.getparent() is not corps:
        raise ErreurConfiguration(_("le repère {{ corps }} doit être dans le texte principal, "
                                    "pas dans un tableau ni une zone de texte."), position)
    return Paragraph(p_xml, docx.element.body)


# ---------------------------------------------------------------------------
# Vérification du modèle Word d'un pack
# ---------------------------------------------------------------------------

def trouver_style(docx, nom: str):
    """Style de paragraphe d'un document Word, par son nom, ou ``None``.

    La comparaison ignore la casse ; « Titre 1 » est traduit en
    « Heading 1 » (``pack.nom_style_word``). python-docx affiche les styles
    prédéfinis sous leur nom anglais, quelle que soit la langue de Word.
    """
    cherche = nom_style_word(nom).lower()
    for style in docx.styles:
        if style.type == WD_STYLE_TYPE.PARAGRAPH and (style.name or "").lower() == cherche:
            return style
    return None


def trouver_style_caractere(docx, nom: str):
    """Style de **caractère** d'un document Word, par son nom, ou ``None``.

    Sert au style des références entre documents (D50,
    ``rendu.style_reference_document``). Comparaison sans tenir compte de la
    casse, comme ``trouver_style``.
    """
    cherche = nom_style_word(nom).lower()
    for style in docx.styles:
        if style.type == WD_STYLE_TYPE.CHARACTER and (style.name or "").lower() == cherche:
            return style
    return None


def verifier_modele(pack: Pack) -> Diagnostics:
    """Vérifie que le modèle Word d'un pack contient ce qu'attend MOGen.

    Contrôles :
    - modèle présent et lisible (un .dotx doit être enregistré en .docx) ;
    - balises Jinja correctes, repère {{ corps }} présent, seul dans son
      paragraphe, dans le texte principal (essai de rendu) ;
    - chaque style demandé par structure.yaml présent (styles de paragraphe) ;
    - style de caractère des références entre documents (D50) : s'il manque,
      simple avertissement (la référence est écrite sans ce style) ;
    - variables inconnues (ni métadonnée prévue ni variable fixe) :
      avertissement, elles resteraient vides.

    Retour :
        Diagnostics (vide si le modèle est utilisable).
    """
    diagnostics = Diagnostics()
    position = Position(f"{pack.nom}/{FICHIER_MODELE}")
    chemin = pack.chemin_modele
    if not chemin.is_file():
        diagnostics.erreur(_("fichier absent : le pack doit contenir {fichier}.").format(
                               fichier=FICHIER_MODELE), position)
        return diagnostics

    try:
        docx = ouvrir_docx(str(chemin))
    except Exception as erreur:  # noqa: BLE001 — python-docx lève des types variés
        message = str(erreur)
        if "template" in message.lower():
            message = _("c'est un modèle .dotx : ouvrez-le dans Word et enregistrez-le au "
                         "format « Document Word (.docx) »")
        diagnostics.erreur(_("modèle Word illisible : {message}.").format(message=message), position)
        return diagnostics

    for nom_style, usage in pack.rendu.styles_requis():
        if trouver_style(docx, nom_style) is None:
            diagnostics.erreur(
                _("style « {nom_style} » ({usage}) absent du modèle Word : créez ce style de "
                  "paragraphe dans Word. S'il s'agit d'un style prédéfini (Légende, Titre 2…), "
                  "appliquez-le une fois dans le modèle pour que Word l'y enregistre.").format(
                    nom_style=nom_style, usage=usage), position)

    for forme, nom_style in pack.rendu.styles_listes().items():
        probleme = _probleme_style_liste(docx, nom_style)
        if probleme:
            diagnostics.avertissement(
                _("{probleme} : les blocs en liste « {forme} » ne pourront pas être générés "
                  "(réglage rendu.style_liste_{forme} de structure.yaml).").format(
                    probleme=probleme, forme=forme), position)

    # Références entre documents (D50) : la mise en forme vient d'un style de
    # caractère du modèle. Il ne fait que l'apparence : son absence n'empêche
    # pas de produire un document juste, d'où un simple avertissement.
    nom_reference = pack.rendu.style_reference_document
    if trouver_style_caractere(docx, nom_reference) is None:
        diagnostics.avertissement(
            _("style de caractère « {nom_reference} » absent du modèle Word : les références à "
              "un autre document (DOC012…) seront écrites sans mise en forme particulière. Créez "
              "ce style dans Word (type « Caractère »), ou changez "
              "rendu.style_reference_document dans structure.yaml.").format(
                nom_reference=nom_reference), position)

    try:
        variables = DocxTemplate(str(chemin)).get_undeclared_template_variables()
    except TemplateError as erreur:
        diagnostics.erreur(_("champ mal écrit dans le modèle Word : {detail}.").format(
                               detail=getattr(erreur, 'message', erreur)), position)
        return diagnostics
    connues = set(pack.structure.metadonnees_prevues) | set(VARIABLES_FIXES)
    for variable in sorted(set(variables) - connues):
        diagnostics.avertissement(
            _("champ {{{{ {variable} }}}} du modèle Word inconnu : il restera vide (champs "
              "possibles : {connues}).").format(
                variable=variable, connues=', '.join(sorted(connues))), position)
    if "corps" not in variables:
        diagnostics.erreur(_("repère {{ corps }} absent du modèle Word : ajoutez un paragraphe "
                             "contenant seulement {{ corps }} là où doivent venir les étapes."),
                           position)
        return diagnostics

    # Essai de rendu avec des valeurs vides : contrôle la place du repère.
    contexte = {nom: "" for nom in connues}
    contexte.update(historique=[], corps=MARQUEUR_CORPS)
    try:
        _trouver_marqueur(_rendre_champs(pack, contexte), pack)
    except ErreurConfiguration as erreur:
        diagnostics.etendre(erreur.diagnostics)
    return diagnostics


# ---------------------------------------------------------------------------
# Deuxième passe : le corps
# ---------------------------------------------------------------------------

class _Constructeur:
    """Écrit le corps du document à la place du paragraphe marqueur.

    Attributs principaux :
        docx      : document python-docx (champs déjà remplis).
        document  : document MOGen à rendre.
        rendu     : réglages de mise en page du pack.
        structure : règles du pack (titres par défaut des sections).
        marqueur  : paragraphe {{ corps }} ; tout est inséré **avant** lui,
                    puis il est retiré.
    """

    def __init__(self, docx, document: Document, pack: Pack, marqueur: Paragraph,
                 dossier_images: Path | None = None) -> None:
        self.docx = docx
        #: Dossier temporaire des images retouchées ou réduites (D59) ;
        #: ``None`` : un dossier est créé à la demande (usage hors
        #: ``generer_docx``, tests) et laissé au système.
        self.dossier_images = dossier_images
        #: Police du texte des annotations (D60), fichier du pack, ou ``None``.
        self.police = pack.chemin_police() if hasattr(pack, "chemin_police") else None
        self.document = document
        self.rendu: ParametresRendu = pack.rendu
        self.structure = pack.structure
        self.marqueur = marqueur
        # Numéros affichés (« 3 » ou « 2.1 » selon le pack, D37) : le texte
        # placé dans le signet de l'étape est aussi celui qu'affiche un renvoi.
        self.numeros = document.numeros(pack.structure.numerotation)
        rendu = self.rendu
        self.numero_figure = 0
        # Identifiants de signets : uniques dans tout le document.
        existants = [int(e.get(qn("w:id"))) for e in docx.element.body.iter(qn("w:bookmarkStart"))
                     if (e.get(qn("w:id")) or "").isdigit()]
        self.prochain_signet = max(existants, default=0) + 1
        # Styles résolus une fois (leur présence est vérifiée avant).
        self.styles = {nom: trouver_style(docx, nom) for nom, _requis in rendu.styles_requis()}
        #: Style de caractère des références entre documents (D50), ou ``None``.
        self.style_reference = trouver_style_caractere(docx, rendu.style_reference_document)
        self.largeur_texte, self.hauteur_texte = self._dimensions_texte()

    # --- outils ---------------------------------------------------------------------

    def _dimensions_texte(self) -> tuple[int, int]:
        """Largeur et hauteur de la zone de texte (EMU) de la section du marqueur."""
        return dimensions_zone_texte(self.docx, self.marqueur._p)

    def _paragraphe(self, nom_style: str | None, cellule: _Cell | None = None) -> Paragraph:
        """Nouveau paragraphe, avant le marqueur ou à la fin d'une cellule.

        Une cellule neuve contient déjà un paragraphe vide : il est réutilisé
        pour le premier contenu, sinon la cellule commencerait par une ligne
        blanche.
        """
        style = self.styles.get(nom_style) if nom_style else None
        if style is None and nom_style:
            style = trouver_style(self.docx, nom_style)
        if cellule is not None:
            existants = cellule.paragraphs
            if len(existants) == 1 and not existants[0].text and not existants[0].runs \
                    and not getattr(cellule, "_mogen_utilisee", False):
                paragraphe = existants[0]
                cellule._mogen_utilisee = True
                if style is not None:
                    paragraphe.style = style
                return paragraphe
            return cellule.add_paragraph(style=style)
        paragraphe = self.docx.add_paragraph(style=style)
        self.marqueur._p.addprevious(paragraphe._p)
        return paragraphe

    @staticmethod
    def _appliquer_styles(run, styles: frozenset[Style], couleur: str | None = None) -> None:
        """Gras, italique… d'un morceau de texte, et sa couleur si elle est choisie
        (D66 ; jamais police ni taille, D6)."""
        if couleur:
            run.font.color.rgb = RGBColor.from_string(couleur.lstrip("#").upper())
        if Style.GRAS in styles:
            run.bold = True
        if Style.ITALIQUE in styles:
            run.italic = True
        if Style.SOULIGNE in styles:
            run.underline = True
        if Style.EXPOSANT in styles:
            run.font.superscript = True
        if Style.INDICE in styles:
            run.font.subscript = True

    def _texte(self, paragraphe: Paragraph, texte: str,
               styles: frozenset[Style] = frozenset(), couleur: str | None = None) -> None:
        """Ajoute du texte ; un « \\n » devient un saut de ligne (même paragraphe)."""
        lignes = texte.split("\n")
        for i, ligne in enumerate(lignes):
            if ligne:
                self._appliquer_styles(paragraphe.add_run(ligne), styles, couleur)
            if i < len(lignes) - 1:
                paragraphe.add_run().add_break()

    def _champ(self, paragraphe: Paragraph, instruction: str, valeur: str,
               styles: frozenset[Style] = frozenset()) -> None:
        """Champ Word complexe avec sa valeur déjà calculée.

        Structure : début, code (« REF … »), séparation, valeur affichée, fin.
        Les styles s'appliquent à la valeur affichée et sont conservés par
        Word à la mise à jour (option \\* MERGEFORMAT non nécessaire pour
        des numéros).
        """
        def balise(nom: str, **attributs) -> None:
            run = paragraphe.add_run()
            self._appliquer_styles(run, styles)
            element = OxmlElement(nom)
            for cle, val in attributs.items():
                element.set(qn(cle), val)
            run._r.append(element)
            return element

        balise("w:fldChar", **{"w:fldCharType": "begin"})
        code = balise("w:instrText", **{"xml:space": "preserve"})
        code.text = f" {instruction} "
        balise("w:fldChar", **{"w:fldCharType": "separate"})
        self._appliquer_styles(paragraphe.add_run(valeur), styles)
        balise("w:fldChar", **{"w:fldCharType": "end"})

    @staticmethod
    def nom_signet(identifiant: str) -> str:
        """Signet Word d'une étape : « _MOGen_demontage_carter ».

        Word limite les signets à 40 caractères (lettres, chiffres, « _ ») :
        identifiant ≤ 32 caractères (D27) + préfixe de 7 = 39.
        """
        return PREFIXE_SIGNET + identifiant.replace("-", "_")

    def _signet(self, paragraphe: Paragraph, nom: str, texte: str) -> None:
        """Ajoute ``texte`` entouré d'un signet ``nom``."""
        numero = str(self.prochain_signet)
        self.prochain_signet += 1
        debut = OxmlElement("w:bookmarkStart")
        debut.set(qn("w:id"), numero)
        debut.set(qn("w:name"), nom)
        paragraphe._p.append(debut)
        paragraphe.add_run(texte)
        fin = OxmlElement("w:bookmarkEnd")
        fin.set(qn("w:id"), numero)
        paragraphe._p.append(fin)

    # --- contenu ----------------------------------------------------------------------

    def construire(self) -> None:
        """Écrit tout le corps puis retire le marqueur."""
        for section in self.document.sections:
            self._section(section)
        partie = self.document.operatoire or self.document.introduction
        if partie and self.rendu.titre_partie_etapes:
            paragraphe = self._paragraphe(self.rendu.style_titre_partie_etapes)
            paragraphe.add_run(self.rendu.titre_partie_etapes)
        for bloc in self.document.introduction:
            self._bloc(bloc)
        for element in self.document.operatoire:
            if isinstance(element, Groupe):
                self._groupe(element)
            else:
                self._etape(self.numeros[id(element)], element)
        self._retirer_marqueur()

    def _groupe(self, groupe: Groupe) -> None:
        """Titre d'un groupe (format et style de son niveau), puis ses blocs."""
        rendu_niveau = (self.rendu.niveaux[groupe.niveau - 1]
                        if 1 <= groupe.niveau <= len(self.rendu.niveaux) else RenduNiveau())
        texte = remplir_format(rendu_niveau.format_titre, self.numeros[id(groupe)], groupe.titre)
        self._paragraphe(rendu_niveau.style_titre).add_run(texte)
        for bloc in groupe.blocs:
            self._bloc(bloc)

    def _retirer_marqueur(self) -> None:
        """Retire le paragraphe {{ corps }}.

        S'il porte une fin de section (``w:sectPr`` : le modèle change de mise
        en page après le corps), il est seulement vidé : le retirer
        supprimerait le saut de section.
        """
        p_xml = self.marqueur._p
        if p_xml.find(f"{qn('w:pPr')}/{qn('w:sectPr')}") is not None:
            for enfant in list(p_xml):
                if enfant.tag != qn("w:pPr"):
                    p_xml.remove(enfant)
        else:
            p_xml.getparent().remove(p_xml)

    def _section(self, section) -> None:
        """Titre de la section (le sien, sinon celui prévu par le pack) puis ses blocs."""
        definition = self.structure.section(section.identifiant)
        texte = section.titre or (definition.titre_defaut if definition else section.identifiant)
        self._paragraphe(self.rendu.style_titre_section).add_run(texte)
        for bloc in section.blocs:
            self._bloc(bloc)

    def _etape(self, numero: str, etape: Etape) -> None:
        # Étape sans titre (option du document, D39) : « Étape 3 ».
        modele = (self.rendu.format_titre_etape if etape.titre.strip()
                  else self.rendu.format_titre_etape_sans_titre)
        avant, apres = decouper_format(modele, etape.titre)
        titre = self._paragraphe(self.rendu.style_titre_etape)
        if avant:
            titre.add_run(avant)
        self._signet(titre, self.nom_signet(etape.identifiant), str(numero))
        if apres:
            titre.add_run(apres)

        figures = etape.figures
        if figures and self._disposition(etape) == DispositionFigure.COTE:
            self._etape_cote(etape)
            return
        for bloc in etape.blocs:
            self._bloc(bloc)
        if len(figures) == 1:
            # Figure seule : mise en page d'avant D58 (paragraphe centré).
            largeur = int(self.largeur_texte * self.rendu.figure.largeur_max)
            self._figure(figures[0], largeur)
        elif figures:
            self._figures_en_rangees(figures)

    def _disposition(self, etape: Etape) -> str:
        """Disposition des figures d'une étape : la sienne, sinon celle du pack (D58)."""
        return etape.disposition_figures or self.rendu.figure.disposition

    def _figures_en_rangees(self, figures: list[Figure]) -> None:
        """Disposition « dessous » à plusieurs figures (D58).

        ``par_rangee`` figures par rangée ; chaque rangée est un tableau sans
        bordure, centré, d'une ligne (non sécable : une image et sa légende ne
        sont jamais coupées par un saut de page). La dernière rangée,
        incomplète, est centrée elle aussi : c'est pourquoi chaque rangée a
        son propre tableau plutôt qu'une grille unique.

        Largeur d'une colonne : largeur de texte / ``par_rangee``, la même
        pour toutes les rangées (figures de même taille d'une rangée à
        l'autre) ; une image ne dépasse pas non plus la largeur d'une figure
        seule (``largeur_max``), ce qui compte pour ``par_rangee: 1``.
        """
        parametres = self.rendu.figure
        par_rangee = parametres.par_rangee
        largeur_colonne = self.largeur_texte // par_rangee
        largeur_image = min(int(largeur_colonne - MARGE_CELLULE),
                            int(self.largeur_texte * parametres.largeur_max))
        hauteur_max = int(self.hauteur_texte * parametres.hauteur_max)
        for debut in range(0, len(figures), par_rangee):
            rangee = figures[debut:debut + par_rangee]
            if debut:
                # Paragraphe vide entre deux tableaux : Word fusionne deux
                # tableaux qui se suivent sans rien entre eux.
                self._paragraphe(parametres.style)
            # Même hauteur pour les images de la rangée : celle de la plus
            # basse une fois mise à l'échelle (légendes sur une même ligne).
            hauteur_rangee = min(self._taille(self._image(f)[1], largeur_image, hauteur_max)[1]
                                 for f in rangee)
            tableau = self.docx.add_table(rows=1, cols=len(rangee))
            self.marqueur._p.addprevious(tableau._tbl)
            tableau.autofit = False
            _sans_bordure(tableau)
            _centrer_tableau(tableau)
            _ligne_non_secable(tableau.rows[0])
            for indice, figure in enumerate(rangee):
                tableau.columns[indice].width = Emu(largeur_colonne)
                cellule = tableau.cell(0, indice)
                cellule.width = Emu(largeur_colonne)
                self._figure(figure, largeur_image, cellule, hauteur_max=hauteur_rangee)

    def _etape_cote(self, etape: Etape) -> None:
        """Disposition « côté » : tableau sans bordure, blocs | figure."""
        parametres = self.rendu.figure
        largeur_figure = int(self.largeur_texte * parametres.largeur_colonne)
        largeur_blocs = self.largeur_texte - largeur_figure

        tableau = self.docx.add_table(rows=1, cols=2)
        self.marqueur._p.addprevious(tableau._tbl)
        tableau.autofit = False
        _sans_bordure(tableau)
        for indice, largeur in enumerate((largeur_blocs, largeur_figure)):
            tableau.columns[indice].width = Emu(largeur)
            tableau.cell(0, indice).width = Emu(largeur)
        cellule_blocs, cellule_figure = tableau.cell(0, 0), tableau.cell(0, 1)
        for bloc in etape.blocs:
            self._bloc(bloc, cellule_blocs)
        largeur_image = int((largeur_figure - MARGE_CELLULE) * parametres.largeur_max)
        for figure in etape.figures:  # plusieurs figures : empilées (D58)
            self._figure(figure, largeur_image, cellule_figure)
        # Un tableau suivi directement d'un autre élément se colle à lui ;
        # le titre d'étape suivant a son propre espacement avant : rien à ajouter.

    def _bloc(self, bloc: Bloc, cellule: _Cell | None = None) -> None:
        if bloc.schema is not None:  # schéma bloc (D68) : une image
            self._schema(bloc, cellule)
            return
        style_bloc = self.rendu.styles_blocs.get(bloc.type_bloc)
        nom_style = style_bloc.style if style_bloc else None
        if bloc.liste and bloc.genere == "references" and cellule is None:
            # Liste des documents de référence (D67) : sur deux colonnes.
            self._bloc_deux_colonnes(bloc, nom_style, style_bloc.prefixe if style_bloc else "")
            return
        if bloc.liste:
            self._bloc_liste(bloc, nom_style, style_bloc.prefixe if style_bloc else "", cellule)
            return
        paragraphe = self._paragraphe(nom_style, cellule)
        if style_bloc is not None and style_bloc.prefixe:
            paragraphe.add_run(style_bloc.prefixe).bold = True
        self._contenu(paragraphe, bloc.contenu)

    def _contenu(self, paragraphe: Paragraph, contenu: list) -> None:
        """Écrit segments et références dans un paragraphe."""
        for element in contenu:
            if isinstance(element, Reference):
                self._reference(paragraphe, element)
            elif isinstance(element, Segment):
                self._texte(paragraphe, element.texte, element.styles, element.couleur)

    def _bloc_deux_colonnes(self, bloc: Bloc, nom_style: str | None, prefixe: str) -> None:
        """Liste des documents de référence (D67) sur deux colonnes.

        Tableau sans bordure d'une ligne et deux colonnes de même largeur : la
        première moitié des lignes à gauche, la seconde à droite (ordre de
        lecture : colonne de gauche de haut en bas, puis celle de droite).
        Un tableau plutôt qu'une mise en colonnes Word : celle-ci demande des
        sauts de section, qui touchent aux en-têtes, au filigrane et à la
        pagination du modèle. Le préfixe éventuel du type de bloc
        (« ATTENTION : ») n'est écrit qu'en tête de la colonne de gauche.
        """
        lignes = [ligne for ligne in bloc.lignes()
                  if not all(isinstance(e, Segment) and not e.texte.strip() for e in ligne)]
        moitie = (len(lignes) + 1) // 2
        colonnes = (lignes[:moitie], lignes[moitie:])
        tableau = self.docx.add_table(rows=1, cols=2)
        self.marqueur._p.addprevious(tableau._tbl)
        tableau.autofit = False
        _sans_bordure(tableau)
        largeur = self.largeur_texte // 2
        for indice, contenu_colonne in enumerate(colonnes):
            tableau.columns[indice].width = Emu(largeur)
            cellule = tableau.cell(0, indice)
            cellule.width = Emu(largeur)
            if not contenu_colonne:
                continue
            contenu: list = []
            for rang, ligne in enumerate(contenu_colonne):
                if rang:
                    contenu.append(Segment("\n"))
                contenu.extend(ligne)
            sous_bloc = Bloc(bloc.type_bloc, contenu, liste=bloc.liste)
            self._bloc_liste(sous_bloc, nom_style, prefixe if indice == 0 else "", cellule)

    def _bloc_liste(self, bloc: Bloc, nom_style: str | None, prefixe: str,
                    cellule: _Cell | None) -> None:
        """Bloc en liste (D36) : un paragraphe numéroté par ligne non vide.

        Les paragraphes gardent le style du type de bloc : des paragraphes
        consécutifs de même bordure forment un seul encadré dans Word. La
        puce ou le numéro vient de la numérotation du style de liste du pack.
        """
        style_liste = trouver_style(self.docx, self.rendu.styles_listes()[bloc.liste])
        style_bloc = trouver_style(self.docx, nom_style) if nom_style else None
        retraits = _retraits_liste(self.docx, style_bloc, style_liste)
        serre = _espacement_contextuel(style_liste)
        if prefixe.strip():
            paragraphe = self._paragraphe(nom_style, cellule)
            _appliquer_retraits(paragraphe, retraits, serre)
            paragraphe.add_run(prefixe.strip()).bold = True
        numero = self._numerotation(bloc.liste)
        for ligne in bloc.lignes():
            if all(isinstance(e, Segment) and not e.texte.strip() for e in ligne):
                continue  # ligne vide : ignorée (avertissement du validateur)
            paragraphe = self._paragraphe(nom_style, cellule)
            numeros = paragraphe._p.get_or_add_pPr().get_or_add_numPr()
            numeros.get_or_add_ilvl().val = 0
            numeros.get_or_add_numId().val = numero
            _appliquer_retraits(paragraphe, retraits, serre)
            self._contenu(paragraphe, ligne)

    def _numerotation(self, forme: str) -> int:
        """Identifiant de numérotation Word (numId) pour une nouvelle liste.

        Puces : celui du style de liste, partagé. Numéros : une numérotation
        neuve, fondée sur la même définition, qui **repart à 1** (sinon
        toutes les listes numérotées du document se suivraient : 1, 2, 3,
        puis 4, 5…).
        """
        style = trouver_style(self.docx, self.rendu.styles_listes()[forme])
        numero = _numero_de_style(style)
        if forme != "numeros":
            return numero
        numerotation = self.docx.part.numbering_part.element
        definition = numerotation.xpath(f'w:num[@w:numId="{numero}"]/w:abstractNumId/@w:val')
        nouvelle = numerotation.add_num(int(definition[0]))
        nouvelle.add_lvlOverride(ilvl=0).add_startOverride(1)
        return nouvelle.numId

    def _reference(self, paragraphe: Paragraph, reference: Reference) -> None:
        if reference.est_externe:
            # Référence à un autre document (D50) : la seule référence du
            # document cité (« DOC012 »), sans lien ni révision, avec le style
            # de caractère du pack s'il existe dans le modèle (sinon texte
            # simple, signalé par ``verifier_modele``). La partie « #étape »
            # d'une ancienne référence est ignorée (avertissement du validateur).
            run = paragraphe.add_run(reference.document)
            if self.style_reference is not None:
                run.style = self.style_reference
            self._appliquer_styles(run, reference.styles)
            return
        cible = self.document.etape_par_identifiant(reference.etape)
        numero = self.numeros.get(id(cible)) if cible is not None else None
        avant, apres = decouper_format(self.rendu.format_reference)
        if avant:
            self._texte(paragraphe, avant, reference.styles)
        if numero is None:  # impossible après validation ; garde-fou lisible
            self._texte(paragraphe, "?", reference.styles)
        else:
            self._champ(paragraphe, f"REF {self.nom_signet(reference.etape)} \\h",
                        str(numero), reference.styles)
        if apres:
            self._texte(paragraphe, apres, reference.styles)

    def _image(self, figure: Figure) -> tuple[Path, tuple[int, int]]:
        """Chemin de l'image d'une figure et sa taille en pixels **après**
        rotation et recadrage (D59), qui donne les proportions à respecter.

        Exceptions :
            ErreurSaisie si l'image ne peut pas être lue (fichier abîmé,
            format non reconnu), rattachée à la figure.
        """
        chemin = self.document.chemin_figure(figure)
        try:
            return chemin, images.dimensions(chemin, figure.rotation, figure.recadrage)
        except images.ImageIllisible as erreur:
            raise ErreurSaisie(_("image illisible « {fichier} » : {erreur}").format(
                                   fichier=figure.fichier, erreur=erreur),
                               figure.position) from erreur

    @staticmethod
    def _taille(taille_px: tuple[int, int], largeur_max: int,
                hauteur_max: int) -> tuple[int, int]:
        """Taille (EMU) d'une image mise à l'échelle dans un cadre, proportions gardées."""
        largeur_px, hauteur_px = taille_px
        echelle = min(largeur_max / largeur_px, hauteur_max / hauteur_px)
        return int(largeur_px * echelle), int(hauteur_px * echelle)

    def _figure(self, figure: Figure, largeur_max: int, cellule: _Cell | None = None,
                hauteur_max: int | None = None) -> None:
        """Image mise à l'échelle puis légende numérotée.

        Paramètres :
            figure      : figure à écrire.
            largeur_max : largeur maximale de l'image (EMU).
            cellule     : cellule de tableau qui reçoit l'image (``None`` :
                          corps du document, avant le marqueur).
            hauteur_max : hauteur maximale (EMU) ; ``None`` = celle du pack
                          (``hauteur_max`` × hauteur de texte). Les rangées de
                          figures (D58) en donnent une plus petite, commune.
        """
        parametres = self.rendu.figure
        chemin, taille_px = self._image(figure)
        if hauteur_max is None:
            hauteur_max = int(self.hauteur_texte * parametres.hauteur_max)
        # Mise à l'échelle dans le cadre largeur × hauteur maximales, en
        # gardant les proportions : toutes les figures ont la même largeur
        # (sauf les images très hautes, limitées par la hauteur).
        largeur, hauteur = self._taille(taille_px, largeur_max, hauteur_max)

        # Image réellement insérée : l'originale, ou une copie tournée,
        # recadrée et réduite à la résolution du pack (D59).
        if self.dossier_images is None:
            self.dossier_images = Path(tempfile.mkdtemp(prefix="mogen-images-"))
        try:
            fichier_word = images.preparer_pour_word(
                chemin, figure.rotation, figure.recadrage, largeur, parametres.resolution,
                self.dossier_images, figure.annotations, self.police)
        except images.ImageIllisible as erreur:
            raise ErreurSaisie(_("image illisible « {fichier} » : {erreur}").format(
                                   fichier=figure.fichier, erreur=erreur),
                               figure.position) from erreur
        except images.PoliceManquante as erreur:
            raise ErreurSaisie(_("annotations de la figure « {titre} » : {erreur}").format(
                                   titre=figure.titre or figure.fichier, erreur=erreur), figure.position) from erreur
        paragraphe = self._paragraphe(parametres.style, cellule)
        try:
            paragraphe.add_run().add_picture(str(fichier_word), width=Emu(largeur),
                                             height=Emu(hauteur))
        except (OSError, UnrecognizedImageError) as erreur:  # lue par Pillow, refusée par python-docx
            raise ErreurSaisie(_("image illisible « {fichier} » : {erreur}").format(
                                   fichier=figure.fichier, erreur=erreur),
                               figure.position) from erreur

        self._legende(figure.titre, cellule)

    def _legende(self, titre: str, cellule: _Cell | None = None) -> None:
        """Légende numérotée « Figure n – titre » (format et style du pack,
        champ SEQ) ; commune aux figures et aux schémas blocs (D68), qui
        partagent la même suite de numéros."""
        parametres = self.rendu.figure
        self.numero_figure += 1
        avant, apres = decouper_format(parametres.format_legende, titre)
        legende = self._paragraphe(parametres.style_legende, cellule)
        if avant:
            legende.add_run(avant)
        self._champ(legende, f"SEQ {SEQUENCE_FIGURES} \\* ARABIC", str(self.numero_figure))
        if apres:
            legende.add_run(apres)

    def _schema(self, bloc: Bloc, cellule: _Cell | None = None) -> None:
        """Schéma bloc (D68) : image PNG haute résolution centrée (style des
        figures), puis légende numérotée si le schéma a un titre.

        Taille : l'image couvre **toute la largeur de la zone de texte**
        (``schema.cadre_page``) et la hauteur du contenu, à la taille
        imprimée ; elle n'est réduite que si elle dépasse la largeur
        disponible (colonne des blocs en disposition « côté », contenu qui
        déborde de la page) ou la hauteur maximale des figures du pack.

        Exceptions :
            ErreurSaisie : texte dans le schéma sans police dans le pack,
            rattachée au bloc.
        """
        parametres = self.rendu.figure
        schema_bloc = bloc.schema
        if cellule is not None and cellule.width:
            largeur_max = int(cellule.width) - MARGE_CELLULE
        else:
            largeur_max = self.largeur_texte
        hauteur_max = int(self.hauteur_texte * parametres.hauteur_max)
        mesurer = images.mesureur(self.police) if self.police is not None else None
        # Cadre sur toute la largeur de la page (ajustement 1.4.1) : la place
        # des éléments dans l'éditeur est leur place sur la page.
        largeur_page = self.largeur_texte / EMU_PAR_MM
        largeur_mm, hauteur_mm = geometrie_schema.taille_naturelle(schema_bloc, mesurer,
                                                                   largeur_page)
        reduction = min(1.0, largeur_max / (largeur_mm * EMU_PAR_MM),
                        hauteur_max / (hauteur_mm * EMU_PAR_MM))
        if self.dossier_images is None:
            self.dossier_images = Path(tempfile.mkdtemp(prefix="mogen-images-"))
        try:
            fichier = images.preparer_schema_pour_word(schema_bloc, largeur_mm * reduction,
                                                       self.police, self.dossier_images,
                                                       largeur_page)
        except images.PoliceManquante as erreur:
            raise ErreurSaisie(_("schéma bloc : {erreur}").format(erreur=erreur), bloc.position) from erreur
        paragraphe = self._paragraphe(parametres.style, cellule)
        paragraphe.add_run().add_picture(
            str(fichier), width=Emu(int(largeur_mm * reduction * EMU_PAR_MM)),
            height=Emu(int(hauteur_mm * reduction * EMU_PAR_MM)))
        if schema_bloc.titre:
            self._legende(schema_bloc.titre, cellule)


def dimensions_zone_texte(docx, p_xml) -> tuple[int, int]:
    """Largeur et hauteur de la zone de texte (EMU) de la section d'un paragraphe.

    La section d'un paragraphe est décrite par le premier ``w:sectPr``
    rencontré à partir de ce paragraphe (dans un paragraphe qui termine une
    section, ou à la fin du corps). Valeurs de secours : A4, marges de 2 cm.
    """
    sect_pr = None
    element = p_xml
    while element is not None and sect_pr is None:
        if element.tag == qn("w:p"):
            sect_pr = element.find(f"{qn('w:pPr')}/{qn('w:sectPr')}")
        element = element.getnext()
    if sect_pr is None:
        sect_pr = docx.element.body.find(qn("w:sectPr"))
    largeur, hauteur = Cm(17), Cm(25)
    if sect_pr is not None:
        section = SectionDocx(sect_pr, docx.part)
        try:
            largeur = section.page_width - section.left_margin - section.right_margin
            hauteur = section.page_height - section.top_margin - section.bottom_margin
        except TypeError:  # dimension absente du modèle
            pass
    return int(largeur), int(hauteur)


def largeur_texte_mm(pack: Pack) -> float | None:
    """Largeur de la zone de texte du corps (mm) d'après le modèle Word du pack.

    Sert à l'éditeur de schéma (D68), qui montre la largeur de la page :
    au-delà, le schéma sera réduit dans le Word. ``None`` si le modèle ne
    peut pas être lu (l'éditeur se passe alors du repère).
    """
    try:
        docx = ouvrir_docx(str(pack.chemin_modele))
        for paragraphe in docx.paragraphs:
            if "corps" in paragraphe.text and "{{" in paragraphe.text:
                return dimensions_zone_texte(docx, paragraphe._p)[0] / EMU_PAR_MM
        return dimensions_zone_texte(docx, docx.element.body)[0] / EMU_PAR_MM
    except Exception:  # noqa: BLE001 - simple repère d'affichage, jamais bloquant
        return None


def _numero_de_style(style) -> int | None:
    """numId de la numérotation d'un style (en suivant « basé sur »), ou ``None``."""
    while style is not None:
        ppr = style.element.pPr
        num_pr = ppr.numPr if ppr is not None else None
        if num_pr is not None and num_pr.numId is not None:
            return num_pr.numId.val
        style = style.base_style
    return None


def _propriete_style(style, balise: str):
    """Élément ``balise`` (ex. « w:ind ») des propriétés de paragraphe d'un style.

    Suit la chaîne « basé sur » : un style hérite des propriétés qu'il ne
    redéfinit pas. Retour : l'élément XML, ou ``None``.
    """
    while style is not None:
        proprietes = style.element.find(qn("w:pPr"))
        if proprietes is not None:
            trouve = proprietes.find(qn(balise))
            if trouve is not None:
                return trouve
        style = style.base_style
    return None


def _retraits_liste(docx, style_bloc, style_liste) -> tuple[int, int]:
    """Retrait gauche et suspendu (en vingtièmes de point) des éléments d'une liste.

    Le retrait suspendu (place de la puce ou du numéro) vient du niveau 1 de
    la numérotation du style de liste (défaut 360 = 0,63 cm). Le retrait
    gauche dépend du style du bloc :
    - **encadré** (bordure) : la puce se place au bord intérieur de l'encadré
      (retrait du style du bloc), pour que l'encadré d'une liste ait le même
      bord que celui d'un texte du même type ;
    - **sans bordure** : retrait du style du bloc + retrait prévu par la
      numérotation (présentation habituelle d'une liste dans le modèle).
    Le préfixe éventuel (« DANGER : ») reçoit les mêmes retraits : Word ne
    réunit en un seul encadré que des paragraphes de retraits identiques.
    """
    gauche_liste, suspendu = 720, 360
    numero = _numero_de_style(style_liste)
    numerotation = docx.part.numbering_part.element
    definition = numerotation.xpath(f'w:num[@w:numId="{numero}"]/w:abstractNumId/@w:val')
    if definition:
        retrait = numerotation.xpath(f'w:abstractNum[@w:abstractNumId="{definition[0]}"]'
                                     '/w:lvl[@w:ilvl="0"]/w:pPr/w:ind')
        if retrait:
            ind = retrait[0]
            gauche_liste = int(ind.get(qn("w:left")) or ind.get(qn("w:start")) or gauche_liste)
            suspendu = int(ind.get(qn("w:hanging")) or suspendu)
    gauche_bloc = 0
    ind_bloc = _propriete_style(style_bloc, "w:ind") if style_bloc is not None else None
    if ind_bloc is not None:
        gauche_bloc = int(ind_bloc.get(qn("w:left")) or ind_bloc.get(qn("w:start")) or 0)
    encadre = style_bloc is not None and _propriete_style(style_bloc, "w:pBdr") is not None
    gauche = gauche_bloc + (suspendu if encadre else gauche_liste)
    return gauche, suspendu


def _espacement_contextuel(style_liste) -> bool:
    """Vrai si le style de liste supprime l'espace entre ses paragraphes (« contextualSpacing »)."""
    return _propriete_style(style_liste, "w:contextualSpacing") is not None


def _appliquer_retraits(paragraphe: Paragraph, retraits: tuple[int, int], serre: bool) -> None:
    """Retraits d'un élément de liste (mise en forme directe, valeurs issues du modèle)."""
    ppr = paragraphe._p.get_or_add_pPr()
    ancien = ppr.find(qn("w:ind"))
    if ancien is not None:
        ppr.remove(ancien)
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), str(retraits[0]))
    ind.set(qn("w:hanging"), str(retraits[1]))
    # Place imposée par le schéma OOXML : w:ind vient après w:spacing,
    # w:numPr, w:pBdr, w:shd… ; python-docx sait l'insérer au bon endroit.
    ppr.insert_element_before(ind, *_APRES_IND)
    if serre and ppr.find(qn("w:contextualSpacing")) is None:
        contexte = OxmlElement("w:contextualSpacing")
        ppr.insert_element_before(contexte, *_APRES_CONTEXTUAL)


#: Éléments de w:pPr placés après w:ind / w:contextualSpacing (schéma OOXML).
_APRES_IND = ("w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap", "w:jc",
              "w:textDirection", "w:textAlignment", "w:textboxTightWrap",
              "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange")
_APRES_CONTEXTUAL = _APRES_IND[1:]


def _probleme_style_liste(docx, nom_style: str) -> str | None:
    """Pourquoi un style ne peut pas servir aux listes, ou ``None`` s'il convient.

    Il doit exister, être associé à une numérotation (puces ou numéros, réglée
    dans Word : Modifier le style › Format › Numérotation), et cette
    numérotation doit exister dans le document.
    """
    style = trouver_style(docx, nom_style)
    if style is None:
        return _("style de liste « {nom_style} » absent du modèle Word (appliquez-le une fois "
                  "dans le modèle pour que Word l'y enregistre)").format(nom_style=nom_style)
    numero = _numero_de_style(style)
    if numero is None:
        return _("le style « {nom_style} » n'a pas de puce ni de numérotation (Word : Modifier "
                  "le style › Format › Numérotation)").format(nom_style=nom_style)
    try:
        numerotation = docx.part.numbering_part.element
    except (KeyError, NotImplementedError):
        numerotation = None
    if numerotation is None or not numerotation.xpath(
            f'w:num[@w:numId="{numero}"]/w:abstractNumId'):
        return _("la numérotation du style « {nom_style} » est introuvable dans le modèle Word").format(
                   nom_style=nom_style)
    return None


def _verifier_listes_utilisees(docx, document: Document, pack: Pack) -> None:
    """Refuse la génération si le document a des blocs en liste que le modèle ne sait pas rendre.

    Exceptions :
        ErreurConfiguration : style de liste absent ou sans numérotation.
    """
    blocs = [b for e in (*document.sections, *document.operatoire) for b in e.blocs]
    blocs += document.introduction
    formes = {b.liste for b in blocs if b.liste}
    diagnostics = Diagnostics()
    for forme in sorted(formes):
        probleme = _probleme_style_liste(docx, pack.rendu.styles_listes()[forme])
        if probleme:
            diagnostics.erreur(_("{probleme} : le document contient des blocs en liste « {forme} "
                                 "».").format(probleme=probleme, forme=forme), Position(f"{pack.nom}/{FICHIER_MODELE}"))
    if diagnostics:
        raise ErreurConfiguration(diagnostics)


def _sans_bordure(tableau) -> None:
    """Retire toutes les bordures d'un tableau (le style de tableau par défaut
    d'un modèle d'entreprise peut en avoir)."""
    tbl_pr = tableau._tbl.tblPr
    existant = tbl_pr.find(qn("w:tblBorders"))
    if existant is not None:
        tbl_pr.remove(existant)
    bordures = OxmlElement("w:tblBorders")
    for cote in ("top", "left", "bottom", "right", "insideH", "insideV"):
        trait = OxmlElement(f"w:{cote}")
        trait.set(qn("w:val"), "nil")
        bordures.append(trait)
    tbl_pr.append(bordures)


def _centrer_tableau(tableau) -> None:
    """Centre un tableau dans la largeur de texte (rangées de figures, D58)."""
    tbl_pr = tableau._tbl.tblPr
    existant = tbl_pr.find(qn("w:jc"))
    if existant is not None:
        tbl_pr.remove(existant)
    alignement = OxmlElement("w:jc")
    alignement.set(qn("w:val"), "center")
    tbl_pr.append(alignement)


def _ligne_non_secable(ligne) -> None:
    """Interdit à Word de couper une ligne de tableau entre deux pages
    (une image resterait sans sa légende)."""
    tr_pr = ligne._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def ajouter_filigrane(docx, texte: str) -> int:
    """Ajoute un filigrane diagonal à toutes les pages (D63).

    Le filigrane est placé dans chaque en-tête **défini** du document :
    en-tête courant de chaque section (sauf s'il reprend celui de la section
    précédente), en-tête de première page si la section en a un distinct
    (page de garde), en-tête des pages paires si le document les distingue.
    La forme est ancrée sur la page : le paragraphe d'en-tête qui la porte
    ne change pas de hauteur.

    Paramètres :
        docx  : document python-docx.
        texte : texte du filigrane (« BROUILLON »).

    Retour :
        Nombre d'en-têtes qui ont reçu le filigrane.
    """
    from lxml import etree
    from xml.sax.saxutils import escape

    try:
        police = docx.styles["Normal"].font.name or "Calibri"
    except KeyError:
        police = "Calibri"
    pages_paires = docx.settings.odd_and_even_pages_header_footer
    en_tetes = []
    for rang, section in enumerate(docx.sections):
        if rang == 0 or not section.header.is_linked_to_previous:
            en_tetes.append(section.header)
        if section.different_first_page_header_footer and (
                rang == 0 or not section.first_page_header.is_linked_to_previous):
            en_tetes.append(section.first_page_header)
        if pages_paires and (rang == 0 or not section.even_page_header.is_linked_to_previous):
            en_tetes.append(section.even_page_header)
    for numero, en_tete in enumerate(en_tetes, start=1):
        paragraphes = en_tete.paragraphs
        paragraphe = paragraphes[0] if paragraphes else en_tete.add_paragraph()
        xml = XML_FILIGRANE.format(numero=numero, spid=2048 + numero,
                                   police=escape(police, {'"': "&quot;"}),
                                   texte=escape(texte, {'"': "&quot;"}))
        paragraphe._p.append(etree.fromstring(xml))
    return len(en_tetes)


def _demander_mise_a_jour_des_champs(docx) -> None:
    """Demande à Word de recalculer les champs à l'ouverture (sommaire).

    Word affiche alors une question à l'ouverture ; la conversion PDF (à
    venir) fera cette mise à jour sans question.
    """
    reglages = docx.settings.element
    if reglages.find(qn("w:updateFields")) is not None:
        return
    element = OxmlElement("w:updateFields")
    element.set(qn("w:val"), "true")
    for nom in ELEMENTS_APRES_UPDATEFIELDS:
        suivant = reglages.find(qn(f"w:{nom}"))
        if suivant is not None:
            suivant.addprevious(element)
            return
    reglages.append(element)


def _ecrire(docx, chemin: Path) -> None:
    """Écriture atomique : fichier temporaire dans le même dossier, puis remplacement.

    Exceptions :
        ErreurMogen : dossier non inscriptible, ou document ouvert dans Word
        (Windows interdit alors son remplacement).
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    descripteur, temporaire = tempfile.mkstemp(prefix=".~mogen-", suffix=".docx",
                                               dir=chemin.parent)
    os.close(descripteur)
    try:
        docx.save(temporaire)
        os.replace(temporaire, chemin)
    except PermissionError as erreur:
        raise ErreurMogen(_("impossible de remplacer {fichier} : le document est probablement "
                            "ouvert dans Word ; fermez-le puis relancez la génération.").format(
                              fichier=chemin.name), Position(str(chemin))) from erreur
    except OSError as erreur:
        raise ErreurMogen(_("écriture impossible de {chemin} : {erreur}").format(
                              chemin=chemin, erreur=erreur)) from erreur
    finally:
        if os.path.exists(temporaire):
            os.remove(temporaire)
