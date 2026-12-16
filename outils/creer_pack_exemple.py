"""
creer_pack_exemple.py — Fabrique le modèle Word du pack « exemple ».

Rôle du script
--------------
Produire ``packs/exemple/modele.docx``, un modèle neutre qui montre tout ce
qu'un modèle MOGen doit contenir (ARCHITECTURE §6) :

- page de garde avec cartouche : champs ``{{ libelle_type }}`` (nom du type
  de document, D57 : « Mode opératoire », « Procédure » ; écrit en capitales
  par la mise en forme du paragraphe), ``{{ titre }}``, ``{{ reference }}``,
  ``{{ revision }}``, ``{{ date }}``, ``{{ auteur }}``, ``{{ verificateur }}``,
  ``{{ approbateur }}`` ;
- historique des révisions : tableau dont une ligne est répétée pour chaque
  révision (balises docxtpl ``{%tr for r in historique %}`` … ``{%tr endfor %}``) ;
- sommaire (champ Word TOC, mis à jour par Word) ;
- en-tête et pied de page (référence, révision, « Page X / Y ») ;
- le repère ``{{ corps }}``, seul dans son paragraphe : MOGen y insère les
  sections et les étapes ;
- les styles attendus par ``structure.yaml`` et ``structure-procedure.yaml`` :
  MOGen Explication, MOGen Remarque, MOGen Attention, MOGen Danger, MOGen
  Figure, Titre 1, Titre 2 (chapitres), Titre 3 (étapes et tâches), Légende, et le style de **caractère** MOGen Référence (références à un
  autre document, D50).

Les tests utilisent leur propre copie figée de ce modèle
(``tests/donnees/packs/exemple``, 1.4.2). Le modèle d'une entreprise se prépare de la
même façon, **dans Word**, sans programmation : ce script n'est qu'un moyen
reproductible de fabriquer l'exemple.

Usage (depuis le dossier principal) :
    python\\python.exe outils\\creer_pack_exemple.py
Nécessite python-docx (installer_dependances.bat).
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

#: Dossier principal de MOGen (parent de outils/), chemins relatifs (D16).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent
SORTIE = DOSSIER_PRINCIPAL / "packs" / "exemple" / "modele.docx"

BLEU = RGBColor(0x1F, 0x3A, 0x5F)
GRIS = RGBColor(0x55, 0x5F, 0x6B)


# ---------------------------------------------------------------------------
# Petits outils XML (bordures, trame, champs) absents de python-docx
# ---------------------------------------------------------------------------

def bordure_paragraphe(style, couleur: str, cotes=("top", "left", "bottom", "right"),
                       epaisseur: int = 12) -> None:
    """Ajoute une bordure à un style de paragraphe (épaisseur en 1/8 pt)."""
    ppr = style.element.get_or_add_pPr()
    bordures = OxmlElement("w:pBdr")
    for cote in cotes:
        trait = OxmlElement(f"w:{cote}")
        trait.set(qn("w:val"), "single")
        trait.set(qn("w:sz"), str(epaisseur))
        trait.set(qn("w:space"), "4")
        trait.set(qn("w:color"), couleur)
        bordures.append(trait)
    ppr.append(bordures)


def trame_paragraphe(style, couleur: str) -> None:
    """Fond coloré d'un style de paragraphe."""
    ppr = style.element.get_or_add_pPr()
    trame = OxmlElement("w:shd")
    trame.set(qn("w:val"), "clear")
    trame.set(qn("w:color"), "auto")
    trame.set(qn("w:fill"), couleur)
    ppr.append(trame)


def trame_cellule(cellule, couleur: str) -> None:
    """Fond coloré d'une cellule de tableau."""
    tcpr = cellule._tc.get_or_add_tcPr()
    trame = OxmlElement("w:shd")
    trame.set(qn("w:val"), "clear")
    trame.set(qn("w:color"), "auto")
    trame.set(qn("w:fill"), couleur)
    tcpr.append(trame)


def champ(paragraphe, instruction: str, texte_provisoire: str = "") -> None:
    """Insère un champ Word (PAGE, NUMPAGES, TOC…) à la fin d'un paragraphe."""
    def run_avec(element):
        run = paragraphe.add_run()
        run._r.append(element)
        return run

    debut = OxmlElement("w:fldChar")
    debut.set(qn("w:fldCharType"), "begin")
    run_avec(debut)
    code = OxmlElement("w:instrText")
    code.set(qn("xml:space"), "preserve")
    code.text = f" {instruction} "
    run_avec(code)
    separation = OxmlElement("w:fldChar")
    separation.set(qn("w:fldCharType"), "separate")
    run_avec(separation)
    paragraphe.add_run(texte_provisoire)
    fin = OxmlElement("w:fldChar")
    fin.set(qn("w:fldCharType"), "end")
    run_avec(fin)


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------

def creer_styles(document) -> None:
    """Styles de base et styles MOGen."""
    styles = document.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)

    # Titre 1 : sections et partie opératoire ; Titre 2 : chapitres ;
    # Titre 3 : étapes (ou tâches), sous les chapitres (D37).
    for nom, taille, avant in (("Heading 1", 15, 18), ("Heading 2", 12.5, 12),
                               ("Heading 3", 11.5, 10)):
        titre = styles[nom]
        titre.font.name = "Calibri"
        titre.font.size = Pt(taille)
        titre.font.bold = True
        titre.font.color.rgb = BLEU
        titre.paragraph_format.space_before = Pt(avant)
        titre.paragraph_format.space_after = Pt(6)
        titre.paragraph_format.keep_with_next = True

    legende = styles["Caption"]
    legende.font.size = Pt(9)
    legende.font.italic = True
    legende.font.bold = False
    legende.font.color.rgb = GRIS
    legende.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    legende.paragraph_format.space_after = Pt(12)

    def style_bloc(nom: str):
        style = styles.add_style(nom, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = normal
        style.quick_style = True
        return style

    style_bloc("MOGen Explication")

    remarque = style_bloc("MOGen Remarque")
    remarque.font.italic = True
    remarque.font.color.rgb = GRIS
    remarque.paragraph_format.left_indent = Cm(0.6)
    bordure_paragraphe(remarque, "2F6FB3", cotes=("left",), epaisseur=18)

    attention = style_bloc("MOGen Attention")
    attention.paragraph_format.left_indent = Cm(0.3)
    attention.paragraph_format.right_indent = Cm(0.3)
    attention.paragraph_format.space_before = Pt(6)
    attention.paragraph_format.space_after = Pt(10)
    bordure_paragraphe(attention, "D9822B")
    trame_paragraphe(attention, "FDF1E3")

    danger = style_bloc("MOGen Danger")
    danger.paragraph_format.left_indent = Cm(0.3)
    danger.paragraph_format.right_indent = Cm(0.3)
    danger.paragraph_format.space_before = Pt(6)
    danger.paragraph_format.space_after = Pt(10)
    bordure_paragraphe(danger, "C0392B", epaisseur=18)
    trame_paragraphe(danger, "FBE6E4")

    figure = style_bloc("MOGen Figure")
    figure.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    figure.paragraph_format.keep_with_next = True  # image et légende sur la même page
    figure.paragraph_format.space_before = Pt(6)
    figure.paragraph_format.space_after = Pt(2)

    # Références à un autre document (D50, « DOC012 ») : style de caractère,
    # pour que la référence se distingue du texte autour. Seule l'apparence
    # vient du modèle ; MOGen n'écrit que la référence elle-même.
    reference = styles.add_style("MOGen Référence", WD_STYLE_TYPE.CHARACTER)
    reference.font.bold = True
    reference.font.color.rgb = BLEU


# ---------------------------------------------------------------------------
# Contenu du modèle
# ---------------------------------------------------------------------------

def remplir_tableau(tableau, lignes, largeurs_cm) -> None:
    """Écrit un tableau (liste de lignes de textes) avec largeurs de colonnes."""
    for i, ligne in enumerate(lignes):
        for j, texte in enumerate(ligne):
            cellule = tableau.cell(i, j)
            cellule.width = Cm(largeurs_cm[j])
            cellule.paragraphs[0].text = texte
            cellule.paragraphs[0].paragraph_format.space_after = Pt(0)


def creer_modele(chemin: Path) -> None:
    """Fabrique le modèle et l'enregistre."""
    document = Document()
    creer_styles(document)

    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    for marge in ("left_margin", "right_margin"):
        setattr(section, marge, Cm(2))
    section.top_margin, section.bottom_margin = Cm(2.5), Cm(2)

    # --- en-tête et pied de page --------------------------------------------------
    # En-tête : tableau sans bordure à deux cellules (texte à gauche, révision
    # à droite) ; plus sûr qu'une tabulation, dont la position dépend des
    # tabulations par défaut du style « En-tête ».
    entete = section.header.add_table(rows=1, cols=2, width=Cm(17))
    for cellule, texte, largeur, alignement in (
            (entete.cell(0, 0), "{{ reference }} – {{ titre }}", 13, WD_ALIGN_PARAGRAPH.LEFT),
            (entete.cell(0, 1), "Rév. {{ revision }}", 4, WD_ALIGN_PARAGRAPH.RIGHT)):
        cellule.width = Cm(largeur)
        paragraphe = cellule.paragraphs[0]
        paragraphe.alignment = alignement
        run = paragraphe.add_run(texte)
        run.font.size = Pt(8.5)
        run.font.color.rgb = GRIS
    pied = section.footer.paragraphs[0]
    pied.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pied.add_run("Page ")
    champ(pied, "PAGE", "1")
    pied.add_run(" / ")
    champ(pied, "NUMPAGES", "1")
    for run in pied.runs:
        run.font.size = Pt(8.5)
        run.font.color.rgb = GRIS

    # --- page de garde ------------------------------------------------------------
    for _ in range(5):
        document.add_paragraph()
    # Type du document (D57) : un même modèle sert à plusieurs types ; le
    # champ donne « Mode opératoire » ou « Procédure », mis en capitales par la
    # police (le texte reste celui du pack).
    type_doc = document.add_paragraph("{{ libelle_type }}")
    type_doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    type_doc.runs[0].font.size = Pt(12)
    type_doc.runs[0].font.all_caps = True
    type_doc.runs[0].font.color.rgb = GRIS
    titre = document.add_paragraph("{{ titre }}")
    titre.alignment = WD_ALIGN_PARAGRAPH.CENTER
    titre.runs[0].font.size = Pt(24)
    titre.runs[0].font.bold = True
    titre.runs[0].font.color.rgb = BLEU
    reference = document.add_paragraph("{{ reference }} – révision {{ revision }}")
    reference.alignment = WD_ALIGN_PARAGRAPH.CENTER
    reference.runs[0].font.size = Pt(13)
    for _ in range(8):
        document.add_paragraph()

    # Cartouche : rédaction / vérification / approbation.
    cartouche = document.add_table(rows=3, cols=4)
    cartouche.style = "Table Grid"
    cartouche.alignment = WD_TABLE_ALIGNMENT.CENTER
    remplir_tableau(cartouche, [
        ["", "Rédigé par", "Vérifié par", "Approuvé par"],
        ["Nom", "{{ auteur }}", "{{ verificateur }}", "{{ approbateur }}"],
        ["Référence", "{{ reference }}", "Révision {{ revision }}", "{{ date }}"],
    ], [3, 4.5, 4.5, 4.5])
    for cellule in cartouche.rows[0].cells:
        trame_cellule(cellule, "E8EDF3")
        for run in cellule.paragraphs[0].runs:
            run.font.bold = True

    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # --- historique des révisions ----------------------------------------------------
    intitule = document.add_paragraph("Historique des révisions")
    intitule.runs[0].font.bold = True
    intitule.runs[0].font.size = Pt(13)
    intitule.runs[0].font.color.rgb = BLEU
    historique = document.add_table(rows=4, cols=4)
    historique.style = "Table Grid"
    remplir_tableau(historique, [
        ["Révision", "Date", "Auteur", "Objet de la modification"],
        # Ligne de balise : docxtpl la remplace par une ligne par révision.
        ["{%tr for r in historique %}", "", "", ""],
        ["{{ r.indice }}", "{{ r.date }}", "{{ r.auteur }}", "{{ r.objet }}"],
        ["{%tr endfor %}", "", "", ""],
    ], [2.2, 2.6, 3.6, 8.6])
    for cellule in historique.rows[0].cells:
        trame_cellule(cellule, "E8EDF3")
        for run in cellule.paragraphs[0].runs:
            run.font.bold = True

    # --- sommaire ----------------------------------------------------------------------
    document.add_paragraph()
    intitule = document.add_paragraph("Sommaire")
    intitule.runs[0].font.bold = True
    intitule.runs[0].font.size = Pt(13)
    intitule.runs[0].font.color.rgb = BLEU
    sommaire = document.add_paragraph()
    champ(sommaire, 'TOC \\o "1-2" \\h \\z \\u',
          "Le sommaire est calculé par Word (mise à jour des champs).")
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # --- corps -------------------------------------------------------------------------
    # Repère seul dans son paragraphe : MOGen le remplace par les sections et
    # les étapes du document.
    document.add_paragraph("{{ corps }}")

    chemin.parent.mkdir(parents=True, exist_ok=True)
    document.save(chemin)


if __name__ == "__main__":
    creer_modele(SORTIE)
    print(f"Modèle écrit : {SORTIE}")
    sys.exit(0)
