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
  disposition **dessous** (sous les blocs) ou **côté** (tableau sans bordure,
  blocs à gauche, figure à droite), au choix du pack (D31).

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
from docx.image.image import Image as ImageDocx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.section import Section as SectionDocx
from docx.shared import Cm, Emu
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from docxtpl import DocxTemplate
from jinja2 import TemplateError

from .erreurs import Diagnostics, ErreurConfiguration, ErreurMogen, ErreurSaisie, Position
from .modele import Bloc, Document, Etape, Groupe, Reference, Segment, Style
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
VARIABLES_FIXES = ("corps", "historique", "date_generation")

#: Préfixe des signets d'étape. Le « _ » initial les rend invisibles dans la
#: liste des signets de Word (comme ses propres signets de renvoi « _Ref… »).
PREFIXE_SIGNET = "_MOGen_"

#: Identifiant de numérotation Word des légendes de figure (champ SEQ).
SEQUENCE_FIGURES = "Figure"

#: Retrait pris en compte dans une cellule de tableau (marges de cellule
#: par défaut de Word : 0,19 cm de chaque côté).
MARGE_CELLULE = Cm(0.4)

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
                 date_generation: datetime.date | None = None) -> Diagnostics:
    """Construit le .docx d'un document déjà lu.

    Paramètres :
        document        : document à rendre (lu, éventuellement modifié dans
                          l'éditeur).
        pack            : pack (modèle Word + réglages).
        chemin_sortie   : fichier .docx à écrire.
        date_generation : date fournie au modèle (``{{ date_generation }}``) ;
                          défaut : aujourd'hui.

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
    _Constructeur(docx, document, pack, marqueur).construire()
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
            f"champ mal écrit dans le modèle Word : {getattr(erreur, 'message', erreur)}. "
            "Vérifiez les {{ … }} et {%tr … %} (tapez chaque balise d'un seul trait : "
            "une balise corrigée lettre par lettre peut être découpée par Word).",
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
            "repère {{ corps }} absent du corps du modèle Word (il ne doit pas être dans "
            "l'en-tête ou le pied de page) : c'est là que MOGen écrit les étapes.", position)
    if len(trouves) > 1:
        raise ErreurConfiguration("le repère {{ corps }} figure plusieurs fois dans le "
                                  "modèle Word ; il doit être unique.", position)
    p_xml = trouves[0]
    if _texte_paragraphe(p_xml).strip() != MARQUEUR_CORPS:
        raise ErreurConfiguration("le repère {{ corps }} doit être seul dans son paragraphe "
                                  "(aucun autre texte sur la même ligne).", position)
    if p_xml.getparent() is not corps:
        raise ErreurConfiguration("le repère {{ corps }} doit être dans le texte principal, "
                                  "pas dans un tableau ni une zone de texte.", position)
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
        diagnostics.erreur(f"fichier absent : le pack doit contenir {FICHIER_MODELE}.", position)
        return diagnostics

    try:
        docx = ouvrir_docx(str(chemin))
    except Exception as erreur:  # noqa: BLE001 — python-docx lève des types variés
        message = str(erreur)
        if "template" in message.lower():
            message = ("c'est un modèle .dotx : ouvrez-le dans Word et enregistrez-le au "
                       "format « Document Word (.docx) »")
        diagnostics.erreur(f"modèle Word illisible : {message}.", position)
        return diagnostics

    for nom_style, usage in pack.rendu.styles_requis():
        if trouver_style(docx, nom_style) is None:
            diagnostics.erreur(
                f"style « {nom_style} » ({usage}) absent du modèle Word : créez ce style de "
                "paragraphe dans Word. S'il s'agit d'un style prédéfini (Légende, Titre 2…), "
                "appliquez-le une fois dans le modèle pour que Word l'y enregistre.", position)

    for forme, nom_style in pack.rendu.styles_listes().items():
        probleme = _probleme_style_liste(docx, nom_style)
        if probleme:
            diagnostics.avertissement(
                f"{probleme} : les blocs en liste « {forme} » ne pourront pas être générés "
                f"(réglage rendu.style_liste_{forme} de structure.yaml).", position)

    # Références entre documents (D50) : la mise en forme vient d'un style de
    # caractère du modèle. Il ne fait que l'apparence : son absence n'empêche
    # pas de produire un document juste, d'où un simple avertissement.
    nom_reference = pack.rendu.style_reference_document
    if trouver_style_caractere(docx, nom_reference) is None:
        diagnostics.avertissement(
            f"style de caractère « {nom_reference} » absent du modèle Word : les références "
            "à un autre document (DOC012…) seront écrites sans mise en forme particulière. "
            "Créez ce style dans Word (type « Caractère »), ou changez "
            "rendu.style_reference_document dans structure.yaml.", position)

    try:
        variables = DocxTemplate(str(chemin)).get_undeclared_template_variables()
    except TemplateError as erreur:
        diagnostics.erreur(f"champ mal écrit dans le modèle Word : "
                           f"{getattr(erreur, 'message', erreur)}.", position)
        return diagnostics
    connues = set(pack.structure.metadonnees_prevues) | set(VARIABLES_FIXES)
    for variable in sorted(set(variables) - connues):
        diagnostics.avertissement(
            f"champ {{{{ {variable} }}}} du modèle Word inconnu : il restera vide (champs "
            f"possibles : {', '.join(sorted(connues))}).", position)
    if "corps" not in variables:
        diagnostics.erreur("repère {{ corps }} absent du modèle Word : ajoutez un paragraphe "
                           "contenant seulement {{ corps }} là où doivent venir les étapes.",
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

    def __init__(self, docx, document: Document, pack: Pack, marqueur: Paragraph) -> None:
        self.docx = docx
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
        self.styles = {nom: trouver_style(docx, nom) for nom, _ in rendu.styles_requis()}
        #: Style de caractère des références entre documents (D50), ou ``None``.
        self.style_reference = trouver_style_caractere(docx, rendu.style_reference_document)
        self.largeur_texte, self.hauteur_texte = self._dimensions_texte()

    # --- outils ---------------------------------------------------------------------

    def _dimensions_texte(self) -> tuple[int, int]:
        """Largeur et hauteur de la zone de texte (EMU) de la section du marqueur.

        La section d'un paragraphe est décrite par le premier ``w:sectPr``
        rencontré à partir de ce paragraphe (dans un paragraphe qui termine
        une section, ou à la fin du corps).
        """
        p_xml = self.marqueur._p
        sect_pr = None
        element = p_xml
        while element is not None and sect_pr is None:
            if element.tag == qn("w:p"):
                sect_pr = element.find(f"{qn('w:pPr')}/{qn('w:sectPr')}")
            element = element.getnext()
        if sect_pr is None:
            sect_pr = self.docx.element.body.find(qn("w:sectPr"))
        largeur, hauteur = Cm(17), Cm(25)  # A4, marges de 2 cm : valeurs de secours
        if sect_pr is not None:
            section = SectionDocx(sect_pr, self.docx.part)
            try:
                largeur = section.page_width - section.left_margin - section.right_margin
                hauteur = section.page_height - section.top_margin - section.bottom_margin
            except TypeError:  # dimension absente du modèle
                pass
        return int(largeur), int(hauteur)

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
    def _appliquer_styles(run, styles: frozenset[Style]) -> None:
        """Gras, italique… d'un morceau de texte (jamais police ni couleur, D6)."""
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
               styles: frozenset[Style] = frozenset()) -> None:
        """Ajoute du texte ; un « \\n » devient un saut de ligne (même paragraphe)."""
        lignes = texte.split("\n")
        for i, ligne in enumerate(lignes):
            if ligne:
                self._appliquer_styles(paragraphe.add_run(ligne), styles)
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

        figure = etape.figure
        if figure is not None and self.rendu.figure.disposition == DispositionFigure.COTE:
            self._etape_cote(etape)
            return
        for bloc in etape.blocs:
            self._bloc(bloc)
        if figure is not None:
            largeur = int(self.largeur_texte * self.rendu.figure.largeur_max)
            self._figure(etape, largeur)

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
        self._figure(etape, largeur_image, cellule_figure)
        # Un tableau suivi directement d'un autre élément se colle à lui ;
        # le titre d'étape suivant a son propre espacement avant : rien à ajouter.

    def _bloc(self, bloc: Bloc, cellule: _Cell | None = None) -> None:
        style_bloc = self.rendu.styles_blocs.get(bloc.type_bloc)
        nom_style = style_bloc.style if style_bloc else None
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
                self._texte(paragraphe, element.texte, element.styles)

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

    def _figure(self, etape: Etape, largeur_max: int, cellule: _Cell | None = None) -> None:
        """Image mise à l'échelle puis légende numérotée."""
        figure = etape.figure
        parametres = self.rendu.figure
        chemin = self.document.chemin_figure(figure)
        try:
            image = ImageDocx.from_file(str(chemin))
        except (OSError, UnrecognizedImageError) as erreur:
            raise ErreurSaisie(f"image illisible « {figure.fichier} » : {erreur}",
                               figure.position) from erreur
        hauteur_max = int(self.hauteur_texte * parametres.hauteur_max)
        # Mise à l'échelle dans le cadre largeur × hauteur maximales, en
        # gardant les proportions : toutes les figures ont la même largeur
        # (sauf les images très hautes, limitées par la hauteur).
        echelle = min(largeur_max / image.width, hauteur_max / image.height)
        largeur, hauteur = int(image.width * echelle), int(image.height * echelle)

        paragraphe = self._paragraphe(parametres.style, cellule)
        paragraphe.add_run().add_picture(str(chemin), width=Emu(largeur), height=Emu(hauteur))

        self.numero_figure += 1
        avant, apres = decouper_format(parametres.format_legende, figure.titre)
        legende = self._paragraphe(parametres.style_legende, cellule)
        if avant:
            legende.add_run(avant)
        self._champ(legende, f"SEQ {SEQUENCE_FIGURES} \\* ARABIC", str(self.numero_figure))
        if apres:
            legende.add_run(apres)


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
        return (f"style de liste « {nom_style} » absent du modèle Word (appliquez-le une "
                "fois dans le modèle pour que Word l'y enregistre)")
    numero = _numero_de_style(style)
    if numero is None:
        return (f"le style « {nom_style} » n'a pas de puce ni de numérotation (Word : "
                "Modifier le style › Format › Numérotation)")
    try:
        numerotation = docx.part.numbering_part.element
    except (KeyError, NotImplementedError):
        numerotation = None
    if numerotation is None or not numerotation.xpath(
            f'w:num[@w:numId="{numero}"]/w:abstractNumId'):
        return f"la numérotation du style « {nom_style} » est introuvable dans le modèle Word"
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
            diagnostics.erreur(f"{probleme} : le document contient des blocs en liste "
                               f"« {forme} ».", Position(f"{pack.nom}/{FICHIER_MODELE}"))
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
        raise ErreurMogen(f"impossible de remplacer {chemin.name} : le document est "
                          "probablement ouvert dans Word ; fermez-le puis relancez la "
                          "génération.", Position(str(chemin))) from erreur
    except OSError as erreur:
        raise ErreurMogen(f"écriture impossible de {chemin} : {erreur}") from erreur
    finally:
        if os.path.exists(temporaire):
            os.remove(temporaire)
