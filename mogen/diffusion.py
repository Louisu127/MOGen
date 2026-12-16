"""
diffusion.py — Diffusion d'une révision : copie figée du document et documents officiels.

Rôle du module
--------------
« Diffuser la révision » (D49, option « C2 » de l'auteur) range, dans le
**dossier de diffusion** de ``mogen.toml`` (``[diffusion] dossier``), une
copie figée de la révision courante d'un document :

    D:\\Diffusion\\                    ← dossier de diffusion (mogen.toml)
    └── PRO012\\                       ← un sous-dossier par référence
        ├── PRO012_A.mogen            ← source de la révision, figé
        ├── PRO012_A.docx             ← Word officiel de la révision
        ├── PRO012_A.pdf              ← PDF officiel (conversion du Word)
        ├── PRO012_B.mogen
        ├── PRO012_B.docx
        └── PRO012_B.pdf

Le ``.mogen`` courant ne garde que la dernière version (D41) : ces copies
permettent de consulter ou de régénérer une ancienne révision.

Règles (décisions de l'auteur, D49)
--------------------------------
Une diffusion est **refusée** (message qui dit pourquoi) si :
- aucun dossier de diffusion n'est réglé ;
- le document a des erreurs (diagnostics) : un document officiel est juste ;
- le **vérificateur** ou l'**approbateur** n'est pas renseigné : le cartouche
  d'un document officiel doit être complet ;
- la référence ou la révision est vide ;
- cette révision a **déjà été diffusée** : une révision diffusée ne change
  plus ; toute modification passe par la révision suivante.

Après la diffusion de B, la **première modification** du document dans
l'éditeur propose d'ouvrir la révision C (``revision_diffusee`` dit si la
révision courante est diffusée ; l'éditeur pose la question).

Place dans l'architecture
-------------------------
Cœur, sans Qt. Dépend de ``rendu_docx`` (Word), ``conversion_pdf`` (PDF),
``erreurs``. Utilisé par l'éditeur (Fichier › Diffuser la révision…) et la
ligne de commande (``mogen.bat diffuser``).

Conventions
-----------
- Le **marqueur** d'une révision diffusée est son ``.mogen`` figé
  (``<REF>/<REF>_<rév>.mogen``) : pas de registre à part, qui pourrait se
  désaccorder des fichiers. Il est écrit **en dernier** : une diffusion
  interrompue (conversion échouée…) ne laisse pas une révision marquée
  diffusée sans ses documents officiels.
- Les fichiers produits passent d'abord par un dossier provisoire caché
  (``.en-cours-…``) dans le sous-dossier de la référence, puis sont mis à
  leur place ; en cas d'échec, rien d'incomplet ne reste.
- Les fichiers diffusés sont mis en **lecture seule** (attribut du système ;
  aucun droit administrateur) : protection contre une modification par
  erreur, pas contre une suppression volontaire.
- Noms de dossier et de fichier : caractères interdits sous Windows
  remplacés par « - » (comme ``rendu_docx.chemin_sortie_par_defaut``).
"""

from __future__ import annotations

import datetime
import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .erreurs import Diagnostics, ErreurConfiguration, ErreurMogen, ErreurSaisie
from .traduction import N_, _, ngettext

#: Métadonnées qui doivent être renseignées pour diffuser (visas du cartouche).
#: Chaque visa a son message entier (D72 : pas de mot inséré dans une phrase,
#: l'article et l'accord dépendent de la langue) ; marqué ``N_``, traduit et
#: rempli ({cle}) à l'emploi.
VISAS = (
    ("verificateur", N_("le vérificateur n'est pas renseigné (métadonnée « {cle} ») : le "
                        "cartouche d'un document diffusé doit être complet.")),
    ("approbateur", N_("l'approbateur n'est pas renseigné (métadonnée « {cle} ») : le "
                       "cartouche d'un document diffusé doit être complet.")),
)


def _nom_fichier(texte: str) -> str:
    """Texte utilisable comme nom de fichier ou de dossier Windows."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(texte)).strip(" .") or "document"


@dataclass(frozen=True)
class Diffusion:
    """Fichiers d'une révision diffusée (existants ou à écrire).

    Attributs :
        dossier : sous-dossier de la référence dans le dossier de diffusion.
        mogen   : copie figée du document (marqueur de la diffusion).
        docx    : Word officiel.
        pdf     : PDF officiel.
    """

    dossier: Path
    mogen: Path
    docx: Path
    pdf: Path

    @property
    def date(self) -> datetime.date | None:
        """Date de la diffusion (date du ``.mogen`` figé), ou ``None`` s'il n'existe pas."""
        try:
            return datetime.date.fromtimestamp(self.mogen.stat().st_mtime)
        except OSError:
            return None


def fichiers_revision(dossier_diffusion: Path, reference: str, revision: str) -> Diffusion:
    """Emplacement des fichiers diffusés d'une révision (sans rien vérifier).

    Exemple : (« D:\\Diffusion », « PRO012 », « B ») →
    D:\\Diffusion\\PRO012\\PRO012_B.{mogen,docx,pdf}.
    """
    dossier = Path(dossier_diffusion) / _nom_fichier(reference)
    base = _nom_fichier(f"{reference}_{revision}")
    return Diffusion(dossier=dossier, mogen=dossier / f"{base}.mogen",
                     docx=dossier / f"{base}.docx", pdf=dossier / f"{base}.pdf")


#: États d'une révision affichés dans l'éditeur (D71) : valeur → libellé.
ETATS_REVISION = {"diffusee": N_("Diffusée"), "brouillon": N_("Brouillon")}


def libelle_etat(etat: str) -> str:
    """Libellé traduit d'un état de ``ETATS_REVISION`` (D72), vide s'il est inconnu."""
    return _(ETATS_REVISION[etat]) if etat in ETATS_REVISION else ""


def etat_revision(dossier_diffusion: Path | None, reference: str, revision: str) -> str:
    """État d'une révision, d'après le dossier de diffusion (D71) : « diffusee » ou « brouillon ».

    Même règle que ``revision_diffusee`` (la copie figée fait foi, D49), mais
    à partir de la seule référence et de l'indice : sert aux fiches de la
    bibliothèque et aux fichiers récents, sans ouvrir le document.

    Paramètres :
        dossier_diffusion : dossier de diffusion de ``mogen.toml`` ; ``None``
                            (non réglé) = toujours « brouillon ».
        reference, revision : métadonnées du document ; l'une vide =
                            « brouillon » (rien ne peut avoir été diffusé).
    """
    if dossier_diffusion is None or not reference.strip() or not revision.strip():
        return "brouillon"
    copie = fichiers_revision(dossier_diffusion, reference.strip(), revision.strip()).mogen
    return "diffusee" if copie.is_file() else "brouillon"


def est_brouillon(dossier_diffusion: Path | None, document) -> bool:
    """Le Word d'un document généré hors diffusion est-il un brouillon (D63) ?

    Oui tant que la révision courante n'est pas diffusée (pas de dossier de
    diffusion réglé : jamais diffusée, donc toujours brouillon). Une révision
    déjà diffusée, régénérée, n'a pas de mention : son contenu est celui de la
    révision officielle (choix de l'auteur).
    """
    return revision_diffusee(dossier_diffusion, document) is None


def revision_diffusee(dossier_diffusion: Path | None, document) -> Diffusion | None:
    """La révision courante du document est-elle déjà diffusée ?

    Paramètres :
        dossier_diffusion : dossier de diffusion (``None`` : pas de diffusion
                            réglée, donc jamais diffusée).
        document          : ``modele.Document``.

    Retour :
        Les fichiers de la diffusion si le ``.mogen`` figé existe, sinon ``None``.
    """
    if dossier_diffusion is None or document is None:
        return None
    reference = (document.metadonnees.reference or "").strip()
    revision = (document.metadonnees.revision or "").strip()
    if not reference or not revision:
        return None
    fichiers = fichiers_revision(dossier_diffusion, reference, revision)
    return fichiers if fichiers.mogen.is_file() else None


def problemes_diffusion(document, dossier_diffusion: Path | None) -> list[str]:
    """Raisons de refuser la diffusion (liste vide : la diffusion est possible).

    Contrôle les règles indépendantes du rendu : dossier réglé, référence et
    révision présentes, visas renseignés, révision pas encore diffusée. Les
    erreurs du document sont contrôlées par l'appelant (diagnostics de
    l'éditeur) et de nouveau au rendu Word.
    """
    problemes = []
    if dossier_diffusion is None:
        problemes.append(_("aucun dossier de diffusion n'est réglé : indiquez-le dans mogen.toml "
                           "([diffusion] dossier = 'D:\\Diffusion')."))
    meta = document.metadonnees
    reference = (meta.reference or "").strip()
    revision = (meta.revision or "").strip()
    if not reference:
        problemes.append(_("le document n'a pas de référence."))
    if not revision:
        problemes.append(_("le document n'a pas de révision."))
    for cle, message in VISAS:
        if not str(meta.valeurs.get(cle) or "").strip():
            problemes.append(_(message).format(cle=cle))
    if dossier_diffusion is not None and reference and revision:
        deja = revision_diffusee(dossier_diffusion, document)
        if deja is not None:
            # Deux phrases entières, avec ou sans date (D72 : pas de fragment).
            if deja.date:
                message = _("la révision {revision} de {reference} a déjà été diffusée le "
                            "{date} ({dossier}) ; pour modifier le document, ouvrez la "
                            "révision suivante (historique › Nouvelle révision).")
            else:
                message = _("la révision {revision} de {reference} a déjà été diffusée "
                            "({dossier}) ; pour modifier le document, ouvrez la révision "
                            "suivante (historique › Nouvelle révision).")
            problemes.append(message.format(
                revision=revision, reference=reference, dossier=deja.dossier,
                date=f"{deja.date:%d/%m/%Y}" if deja.date else ""))
    return problemes


def _lecture_seule(chemin: Path) -> None:
    """Met un fichier en lecture seule (attribut « lecture seule » sous Windows)."""
    os.chmod(chemin, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


def diffuser(document, archive_mogen: Path, pack, dossier_diffusion: Path | None,
             convertisseur, diagnostics: Diagnostics | None = None) -> Diffusion:
    """Diffuse la révision courante : copie figée du .mogen, Word et PDF officiels.

    Paramètres :
        document          : document **tel qu'enregistré** dans ``archive_mogen``
                            (l'éditeur enregistre avant de diffuser).
        archive_mogen     : fichier ``.mogen`` du document (copié tel quel).
        pack              : pack du document (rendu Word).
        dossier_diffusion : dossier de diffusion (``mogen.toml``).
        convertisseur     : moteur PDF (``conversion_pdf``).
        diagnostics       : diagnostics déjà connus du document (éditeur :
                            validateur + bibliothèque) ; une erreur bloque.

    Retour :
        Les fichiers écrits (``Diffusion``).

    Exceptions :
        ErreurSaisie        : diffusion refusée (règles ci-dessus, erreurs du
                              document) ; tous les motifs sont listés.
        ErreurConfiguration : dossier, modèle Word ou moteur PDF mal réglé.
        ErreurMogen         : génération, conversion ou écriture impossible.
    """
    from . import conversion_pdf, rendu_docx  # import local : python-docx au besoin

    refus = Diagnostics()
    for probleme in problemes_diffusion(document, dossier_diffusion):
        refus.erreur(_("diffusion refusée : {probleme}").format(probleme=probleme))
    if diagnostics is not None and diagnostics.contient_erreurs:
        nombre = len(diagnostics.erreurs)
        refus.erreur(ngettext("diffusion refusée : le document contient {n} erreur ; "
                              "corrigez-la d'abord.",
                              "diffusion refusée : le document contient {n} erreurs ; "
                              "corrigez-les d'abord.", nombre).format(n=nombre))
    if refus:
        raise ErreurSaisie(refus)

    meta = document.metadonnees
    cible = fichiers_revision(dossier_diffusion, meta.reference.strip(), meta.revision.strip())
    try:
        cible.dossier.mkdir(parents=True, exist_ok=True)
    except OSError as erreur:
        raise ErreurConfiguration(_("dossier de diffusion inaccessible ({dossier}) : {erreur}").format(
                                      dossier=cible.dossier, erreur=erreur)) from erreur
    for chemin in (cible.docx, cible.pdf):
        if chemin.exists():
            # Restes d'une diffusion interrompue sans son .mogen : on ne les
            # écrase pas sans que l'utilisateur les ait regardés.
            raise ErreurSaisie(_("diffusion refusée : {chemin} existe déjà sans copie figée du "
                                 "document (diffusion interrompue ?). Supprimez ou déplacez ce "
                                 "fichier après vérification, puis recommencez.").format(
                                   chemin=chemin))

    provisoire = Path(tempfile.mkdtemp(prefix=".en-cours-", dir=cible.dossier))
    places: list[Path] = []
    try:
        try:
            docx = provisoire / cible.docx.name
            # Documents officiels : jamais de filigrane « BROUILLON » (D63).
            rendu_docx.generer_docx(document, pack, docx, brouillon=False)
            conversion_pdf.convertir_en_pdf(docx, provisoire / cible.pdf.name, convertisseur)
            # copyfile (pas copy2) : la date du fichier figé est celle de la diffusion.
            shutil.copyfile(archive_mogen, provisoire / cible.mogen.name)
            # Le .mogen (marqueur de la diffusion) est placé en dernier.
            for final in (cible.docx, cible.pdf, cible.mogen):
                os.replace(provisoire / final.name, final)
                places.append(final)
                _lecture_seule(final)
        except OSError as erreur:
            raise ErreurMogen(_("diffusion impossible : {erreur}").format(erreur=erreur)) from erreur
    except BaseException:
        # Rien d'incomplet ne doit rester : les fichiers déjà placés sont retirés.
        for final in places:
            try:
                os.chmod(final, stat.S_IWRITE | stat.S_IREAD)
                final.unlink()
            except OSError:
                pass
        raise
    finally:
        shutil.rmtree(provisoire, ignore_errors=True)
    return cible
