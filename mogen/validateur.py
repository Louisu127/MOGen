"""
validateur.py — Contrôles métier d'un document MOGen.

Rôle du module
--------------
Vérifier qu'un document lu respecte les règles du métier et celles de sa
structure (pack), et produire la **liste complète** des problèmes, sans
s'arrêter au premier.

Place dans l'architecture
-------------------------
    fichier ──[lecteur]──► Document ──[validateur + Structure]──► Diagnostics
                (forme)                    (métier)

Partage des contrôles (décision D18) : le lecteur a déjà signalé les
problèmes de **forme** (YAML, clés inconnues, types, balisage, dates
illisibles). Ce module s'occupe de tout ce qui demande de voir le document
entier ou de connaître la structure. Il dépend de ``modele``, ``structure``
et ``erreurs`` ; ``verifier_fichier`` utilise en plus ``lecteur``.

Contrôles (ARCHITECTURE.md §7.2)
--------------------------------
- Métadonnées : obligatoires présentes et non vides ; champs non prévus
  (avertissement) ; « type » différent de la structure (avertissement) ;
  « date » au format AAAA-MM-JJ.
- Identifiants d'étape et de section : présents, bien formés, uniques.
- Sections : connues de la structure, non répétées, obligatoires présentes,
  non vides.
- Étapes : titre et au moins un bloc.
- Blocs : type présent et autorisé, texte non vide.
- Schémas blocs (D68) : au moins un élément ; identifiants uniques ;
  liaisons entre éléments existants et distincts ; texte libre non vide ;
  liaison en double (avertissement).
- Références : étape visée existante. Référence vers un autre document
  (D50) : son existence dépend de la bibliothèque, contrôlée par
  ``bibliotheque.Bibliotheque.controler_references_documents`` ; ici,
  seulement un avertissement pour l'ancienne forme ``[[doc:R#etape]]``
  (la partie étape est ignorée).
- Figures : fichier indiqué, existant, format accepté par Word, titre ;
  chemin absolu ou sortant du dossier du document : avertissement.
- Révisions : voir ``_controler_revisions``.

Conventions
-----------
- Gravité : ERREUR quand le document produit serait faux ou impossible à
  produire ; AVERTISSEMENT quand il serait produit mais mérite un coup d'œil.
- Les positions viennent du modèle. Un élément sans position fine (titre
  d'une étape absent, par exemple) est signalé à la ligne de l'élément.
- Une même cause peut produire un message du lecteur et un du validateur
  (« clé inconnue titr » puis « étape sans titre ») : c'est voulu, chaque
  message reste vrai et la correction de la cause fait disparaître les deux.
"""

from __future__ import annotations

import datetime
from pathlib import Path

from .erreurs import Cible, Diagnostics, Position
from .modele import (Bloc, Document, Etape, Figure, Groupe, Schema, Section, Segment,
                     TYPE_BLOC_SCHEMA, identifiant_etape_valide)
from .structure import STRUCTURE_PAR_DEFAUT, Structure
from .traduction import N_, _, ngettext

#: Extensions d'image acceptées dans un document Word (en minuscules).
#: Choix restreint aux formats que Word insère sans conversion et que
#: python-docx (rendu, à venir) sait placer.
EXTENSIONS_IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff")

#: Rappel de la forme d'un identifiant, utilisé dans plusieurs messages.
FORME_IDENTIFIANT = N_("minuscules sans accent, chiffres et tirets, commençant par une lettre, "
                        "32 caractères au plus (ex. « demontage-carter »)")


# ---------------------------------------------------------------------------
# Points d'entrée
# ---------------------------------------------------------------------------

def valider(document: Document, structure: Structure = STRUCTURE_PAR_DEFAUT) -> Diagnostics:
    """Applique toutes les règles métier à un document.

    Paramètres :
        document  : document lu par ``lecteur`` (ou construit par la GUI).
        structure : règles du type de document ; par défaut
                    ``STRUCTURE_PAR_DEFAUT``.

    Retour :
        Diagnostics trouvés, dans l'ordre des contrôles. ``verifier_fichier``
        les trie par ligne.
    """
    controleur = _Controleur(document, structure)
    controleur.tout_controler()
    return controleur.diagnostics


def verifier_fichier(chemin: Path | str, structure: Structure = STRUCTURE_PAR_DEFAUT):
    """Lit un fichier puis le valide : vérification complète en un appel.

    Utilisé par la ligne de commande et par l'interface, pour qu'elles
    signalent exactement les mêmes problèmes.

    Paramètres :
        chemin    : fichier ``*.mogen.yaml``.
        structure : règles à appliquer.

    Retour :
        ``ResultatLecture`` dont les diagnostics réunissent ceux du lecteur et
        ceux du validateur, triés par ligne.

    Exceptions :
        Celles de ``lecteur.lire_fichier`` (erreurs bloquantes).
    """
    from .lecteur import lire_fichier  # import local : le validateur seul n'en a pas besoin

    resultat = lire_fichier(chemin)
    tous = list(resultat.diagnostics) + list(valider(resultat.document, structure))
    # Tri stable par ligne : à ligne égale, l'ordre d'origine est conservé.
    tous.sort(key=lambda d: (d.position.ligne or 0, d.position.colonne or 0))
    resultat.diagnostics = Diagnostics(tous)
    return resultat


def blocs_par_element(document: Document) -> list[tuple[tuple, list[Bloc]]]:
    """Tous les blocs du document, avec la clé de l'élément qui les contient.

    Ordre : introduction (D38), sections, groupes (D37), étapes. Les clés
    sont celles de l'éditeur (``("etape", 2)``…) : un diagnostic qui porte
    une ``Cible(cle, indice_bloc)`` mène au bon bloc. Partagé avec la
    bibliothèque (contrôle des références entre documents, D50).

    Retour :
        Liste de (clé, liste des blocs de l'élément).
    """
    elements = ([(("section", i), s) for i, s in enumerate(document.sections)]
                + [(("groupe", i), g) for i, g in enumerate(document.groupes)]
                + [(("etape", i), e) for i, e in enumerate(document.etapes)])
    blocs = [(cle, element.blocs) for cle, element in elements]
    blocs.insert(0, (("introduction",), document.introduction))
    return blocs


def _ligne_vide(ligne: list) -> bool:
    """Vrai si une ligne de bloc ne contient ni texte visible ni référence."""
    return all(isinstance(e, Segment) and not e.texte.strip() for e in ligne)


# ---------------------------------------------------------------------------
# Contrôleur
# ---------------------------------------------------------------------------

class _Controleur:
    """Regroupe le document, la structure et les diagnostics en cours."""

    def __init__(self, document: Document, structure: Structure) -> None:
        self.document = document
        self.structure = structure
        self.diagnostics = Diagnostics()
        # Nom de fichier pour les éléments sans position propre.
        nom = document.chemin_source.name if document.chemin_source else None
        self.position_document = Position(nom)
        # Élément en cours de contrôle : chaque diagnostic émis le reçoit
        # comme cible (voir erreurs.Cible). Mis à jour par chaque contrôle.
        self.cible: Cible | None = None

    def _erreur(self, message: str, position: Position) -> None:
        """Ajoute une erreur visant l'élément en cours de contrôle."""
        self.diagnostics.erreur(message, position, self.cible)

    def _avertir(self, message: str, position: Position) -> None:
        """Ajoute un avertissement visant l'élément en cours de contrôle."""
        self.diagnostics.avertissement(message, position, self.cible)

    def tout_controler(self) -> None:
        """Lance tous les contrôles, dans l'ordre du document."""
        self._controler_metadonnees()
        self._controler_revisions()
        self._controler_sections()
        self._controler_introduction()
        self._controler_etapes()
        self._controler_groupes()
        self._controler_references()
        self._controler_listes_references()

    # --- métadonnées ----------------------------------------------------------

    def _controler_metadonnees(self) -> None:
        """Champs obligatoires, champs non prévus, type et date du document."""
        meta = self.document.metadonnees
        self.cible = Cible(("metadonnees",))
        for nom in self.structure.metadonnees_obligatoires:
            valeur = meta.valeurs.get(nom)
            if nom not in meta.valeurs:
                self._erreur(
                    _("métadonnée obligatoire absente : « {nom} ».").format(nom=nom), meta.position)
            elif valeur is None or str(valeur).strip() == "":
                self._erreur(
                    _("la métadonnée « {nom} » est vide.").format(nom=nom), meta.position_de(nom))

        prevues = self.structure.metadonnees_prevues
        for nom in meta.valeurs:
            if nom not in prevues:
                self._avertir(
                    _("métadonnée « {nom} » non prévue par la structure « {structure} » (faute de "
                      "frappe ?) ; champs prévus : {prevues}.").format(
                        nom=nom, structure=self.structure.nom, prevues=', '.join(prevues)),
                    meta.position_de(nom))

        # Type du document (métadonnée « type ») : il choisit la structure
        # dans un pack à plusieurs types (D57, pack.Pack.pour_document : type
        # inconnu = erreur, ce message vient alors en plus). Dans un pack à un
        # seul type, la structure est celle du pack quoi qu'il arrive : simple
        # avertissement, comme avant D57.
        type_document = meta.type_document
        if type_document and type_document != self.structure.nom:
            self._avertir(
                _("type de document « {type_document} » : le pack ne prévoit pas ce type, les "
                  "règles du type « {nom} » sont utilisées.").format(
                    type_document=type_document, nom=self.structure.nom),
                meta.position_de("type"))

        date = meta.valeurs.get("date")
        if date is not None and str(date).strip() and not isinstance(date, datetime.date):
            self._erreur(
                _("date du document illisible « {date} » : utilisez le format AAAA-MM-JJ (ex. "
                  "2026-10-27).").format(date=date),
                meta.position_de("date"))

    # --- révisions ------------------------------------------------------------

    def _controler_revisions(self) -> None:
        """Cohérence de l'historique et de la révision courante.

        Règles métier :
          1. chaque ligne a un indice au format du pack, une date, un auteur
             et un objet ;
          2. les indices sont uniques et croissants dans l'ordre du fichier ;
          3. les dates ne décroissent pas ;
          4. la révision courante (``metadonnees.revision``) est la dernière
             ligne de l'historique : c'est elle que décrit le document ;
          5. la date du document est celle de la dernière révision
             (avertissement seulement : une date de mise en application
             différente peut être voulue).
        """
        format_revision = self.structure.format_revision
        historique = self.document.historique
        meta = self.document.metadonnees

        rang_precedent: int | None = None
        date_precedente: datetime.date | None = None
        vus: dict[str, int] = {}  # indice → ligne de première apparition

        self.cible = Cible(("historique",))
        for revision in historique:
            position = revision.position
            indice = revision.indice.strip()

            if not indice:
                self._erreur(_("ligne d'historique sans indice de révision."), position)
            elif not format_revision.est_valide(indice):
                self._erreur(
                    _("indice de révision « {indice} » : format attendu {description}.").format(
                        indice=indice, description=format_revision.description), position)
            else:
                if indice in vus:
                    self._erreur(
                        _("révision « {indice} » en double dans l'historique (déjà présente "
                          "ligne {ligne}).").format(indice=indice, ligne=vus[indice]), position)
                else:
                    vus[indice] = position.ligne or 0
                    rang = format_revision.rang(indice)
                    if rang_precedent is not None and rang <= rang_precedent:
                        self._erreur(
                            _("révision « {indice} » hors ordre : l'historique doit aller de la "
                              "plus ancienne à la plus récente.").format(indice=indice), position)
                    rang_precedent = rang

            if revision.date is None:
                self._erreur(
                    _("révision « {indice} » sans date.").format(indice=indice or '?'), position)
            else:
                if date_precedente is not None and revision.date < date_precedente:
                    self._erreur(
                        _("révision « {indice} » datée du {date}, avant la révision précédente "
                          "({date_precedente}).").format(
                            indice=indice or '?', date=revision.date, date_precedente=date_precedente), position)
                date_precedente = revision.date

            # Un message entier par champ (D72 : pas de mot inséré dans la phrase).
            for valeur, message in ((revision.auteur, N_("révision « {indice} » sans auteur.")),
                                    (revision.objet, N_("révision « {indice} » sans objet."))):
                if not valeur.strip():
                    self._erreur(_(message).format(indice=indice or '?'), position)

        # Révision courante (règle 4). Absente des métadonnées : déjà signalé.
        self.cible = Cible(("metadonnees",))
        courante = meta.revision
        if courante is None or not courante.strip():
            return
        courante = courante.strip()
        position_courante = meta.position_de("revision")
        if not format_revision.est_valide(courante):
            self._erreur(
                _("révision courante « {courante} » : format attendu {description}.").format(
                    courante=courante, description=format_revision.description), position_courante)
        if not historique:
            self._erreur(
                _("historique vide : la révision courante doit y figurer avec sa date, son "
                  "auteur et son objet."), position_courante)
            return
        derniere = historique[-1]
        if courante not in (r.indice.strip() for r in historique):
            self._erreur(
                _("la révision courante « {courante} » ne figure pas dans l'historique.").format(
                    courante=courante),
                position_courante)
        elif derniere.indice.strip() != courante:
            self._erreur(
                _("la révision courante « {courante} » n'est pas la dernière de l'historique "
                  "(dernière : « {indice} »).").format(courante=courante, indice=derniere.indice), position_courante)

        # Règle 5.
        date = meta.valeurs.get("date")
        if isinstance(date, datetime.date) and derniere.date is not None and date != derniere.date:
            self._avertir(
                _("date du document ({date}) différente de celle de la dernière révision "
                  "({date_revision}).").format(date=date, date_revision=derniere.date), meta.position_de("date"))

    # --- sections ------------------------------------------------------------

    def _controler_listes_references(self) -> None:
        """Liste des documents de référence (D67) : avertit si elle n'est plus à
        jour (document cité ajouté ou retiré depuis la dernière mise à jour)."""
        from .liste_references import GENERE_REFERENCES, ecarts
        for rang_section, section in enumerate(self.document.sections):
            for rang_bloc, bloc in enumerate(section.blocs):
                if bloc.genere != GENERE_REFERENCES:
                    continue
                # Cible : le bloc de liste (diagnostic cliquable dans l'éditeur).
                self.cible = Cible(("section", rang_section), rang_bloc)
                manquants, en_trop = ecarts(self.document, bloc)
                if not (manquants or en_trop):
                    continue
                details = []
                if manquants:
                    details.append(_("à ajouter : {manquants}").format(
                                       manquants=', '.join(manquants)))
                if en_trop:
                    details.append(_("plus cités : {en_trop}").format(en_trop=', '.join(en_trop)))
                self._avertir(
                    _("la liste des documents de référence n'est plus à jour ({details}) — "
                      "bouton « Mettre à jour la liste des documents de référence » de la "
                      "section.").format(details=_(" ; ").join(details)), bloc.position)
        self.cible = None

    def _controler_sections(self) -> None:
        """Sections connues, uniques, non vides ; obligatoires présentes."""
        connues = [d.identifiant for d in self.structure.sections]
        vues: dict[str, int] = {}
        for indice, section in enumerate(self.document.sections):
            self.cible = Cible(("section", indice))
            identifiant = section.identifiant
            if self._controler_identifiant(identifiant, "section", section.position):
                if identifiant in vues:
                    self._erreur(
                        _("section « {identifiant} » en double (déjà présente ligne {ligne}).").format(
                            identifiant=identifiant, ligne=vues[identifiant]), section.position)
                else:
                    vues[identifiant] = section.position.ligne or 0
                if self.structure.section(identifiant) is None:
                    self._erreur(
                        _("section « {identifiant} » inconnue de la structure « {nom} » ; "
                          "sections possibles : {connues}.").format(
                            identifiant=identifiant, nom=self.structure.nom, connues=', '.join(connues) or '(aucune)'), section.position)
            if not section.blocs:
                self._erreur(
                    _("la section « {identifiant} » ne contient aucun bloc.").format(
                        identifiant=identifiant or '?'),
                    section.position)
            self._controler_blocs(section)

        self.cible = None
        for definition in self.structure.sections:
            if definition.obligatoire and definition.identifiant not in vues:
                self._erreur(
                    _("section obligatoire absente : « {identifiant} » ({titre_defaut}).").format(
                        identifiant=definition.identifiant, titre_defaut=definition.titre_defaut), self.position_document)

    # --- étapes ----------------------------------------------------------------

    def _controler_etapes(self) -> None:
        """Identifiants, titres, blocs et figures des étapes."""
        self.cible = None
        if not self.document.etapes:
            self._erreur(_("le document ne contient aucune étape."),
                                    self.position_document)
        vues: dict[str, int] = {}
        for numero, etape in enumerate(self.document.etapes, start=1):
            self.cible = Cible(("etape", numero - 1))
            nom = _("l'étape {numero}").format(numero=numero)
            identifiant = etape.identifiant
            if self._controler_identifiant(identifiant, "etape", etape.position):
                if identifiant in vues:
                    self._erreur(
                        _("identifiant « {identifiant} » en double ({nom} ; déjà utilisé ligne "
                          "{ligne}) : les références ne sauraient pas quelle étape viser.").format(
                            identifiant=identifiant, nom=nom, ligne=vues[identifiant]), etape.position)
                else:
                    vues[identifiant] = etape.position.ligne or 0
            # Titre obligatoire, sauf option du document (D39) : l'étape est
            # alors titrée « Étape n » au rendu.
            if not etape.titre.strip() and not self.document.titres_etapes_facultatifs:
                self._erreur(_("{nom} n'a pas de titre (ou cochez « Titres d'étape facultatifs » "
                               "dans les métadonnées).").format(nom=nom), etape.position)
            if not etape.blocs:
                self._erreur(_("{nom} ne contient aucun bloc.").format(nom=nom), etape.position)
            self._controler_blocs(etape)
            self._controler_figures(etape, nom)
            self._controler_rangement(etape, nom)

    def _controler_rangement(self, etape: Etape, nom: str) -> None:
        """Étape hors groupe alors que le pack l'interdit (D37).

        Avec des niveaux, « dans un groupe » veut dire dans un groupe du
        niveau le plus bas prévu (ex. un sous-chapitre si le pack en a).
        """
        niveaux = self.structure.niveaux
        if not niveaux or self.structure.etapes_hors_groupe:
            return
        parents = self.document.groupes_parents(etape)
        if not parents or parents[-1].niveau < len(niveaux):
            attendu = niveaux[-1].nom.lower()
            self._erreur(_("{nom} est hors {attendu} : le pack « {structure} » demande de ranger "
                           "chaque étape dans un {attendu}.").format(
                             nom=nom, attendu=attendu, structure=self.structure.nom), etape.position)

    # --- introduction de la partie opératoire (D38) ---------------------------------

    def _controler_introduction(self) -> None:
        """Blocs de l'introduction : mêmes règles que tout bloc."""
        cle = ("introduction",)
        for indice, bloc in enumerate(self.document.introduction):
            self.cible = Cible(cle, indice)
            self._controler_bloc(bloc)
        self.cible = None

    # --- groupes (chapitres…) -----------------------------------------------------

    def _controler_groupes(self) -> None:
        """Groupes de la partie opératoire : prévus par le pack, titrés, non vides (D37)."""
        structure = self.structure
        numeros = self.document.numeros(structure.numerotation)
        for indice, groupe in enumerate(self.document.groupes):
            self.cible = Cible(("groupe", indice))
            nom = f"{structure.nom_niveau(groupe.niveau)} {numeros.get(id(groupe), '?')}"
            if not structure.niveaux:
                self._erreur(_("le pack « {nom} » ne prévoit pas de groupes (chapitres…) : « "
                               "{titre} » ne peut pas être rendu ; supprimez le groupe ou "
                               "choisissez un pack qui en prévoit.").format(
                                 nom=structure.nom, titre=groupe.titre),
                             groupe.position)
                continue
            if groupe.niveau > len(structure.niveaux):
                nombre = len(structure.niveaux)
                self._erreur(ngettext("groupe de niveau {niveau} « {titre} » : le pack « {nom} » "
                                      "ne prévoit que {n} niveau.",
                                      "groupe de niveau {niveau} « {titre} » : le pack « {nom} » "
                                      "ne prévoit que {n} niveaux.", nombre).format(
                                 niveau=groupe.niveau, titre=groupe.titre, nom=structure.nom,
                                 n=nombre), groupe.position)
            elif groupe.niveau > 1 and not self.document.groupes_parents(groupe):
                self._erreur(_("{nom} n'est dans aucun {parent}.").format(
                                 nom=nom, parent=structure.nom_niveau(groupe.niveau - 1).lower()),
                             groupe.position)
            if not groupe.titre.strip():
                self._erreur(_("{nom} n'a pas de titre.").format(nom=nom), groupe.position)
            debut, fin = self.document.etendue_groupe(groupe)
            contenu = self.document.operatoire[debut + 1:fin]
            if not contenu and not groupe.blocs:
                self._avertir(_("{nom} « {titre} » est vide.").format(nom=nom, titre=groupe.titre), groupe.position)
            if structure.numerotation == "par_niveau":
                directes = [e for e in contenu if isinstance(e, Etape)
                            and self.document.groupes_parents(e)[-1] is groupe]
                if directes and any(isinstance(e, Groupe) for e in contenu):
                    self._avertir(
                        _("{nom} contient à la fois des étapes et des sous-groupes : en "
                          "numérotation « par_niveau », une étape et un sous-groupe peuvent "
                          "porter le même numéro (1.1) ; rangez les étapes dans les sous-groupes.").format(
                            nom=nom), groupe.position)
            self._controler_blocs(groupe)
        self.cible = None

    def _controler_identifiant(self, identifiant: str, nature: str,
                               position: Position) -> bool:
        """Contrôle la présence et la forme d'un identifiant ; vrai s'il est correct.

        ``nature`` : « etape » ou « section ». Un message complet par nature
        (D72) : l'accord et l'élision (« d'étape », « de section ») ne se
        traduisent pas par morceaux.
        """
        forme = _(FORME_IDENTIFIANT)
        if not identifiant:
            if nature == "section":
                message = _("section sans identifiant : ajoutez « id: … » ({forme}).")
            else:
                message = _("étape sans identifiant : ajoutez « id: … » ({forme}).")
            self._erreur(message.format(forme=forme), position)
            return False
        if not identifiant_etape_valide(identifiant):
            if nature == "section":
                message = _("identifiant de section « {identifiant} » mal formé : {forme}.")
            else:
                message = _("identifiant d'étape « {identifiant} » mal formé : {forme}.")
            self._erreur(message.format(identifiant=identifiant, forme=forme), position)
            return False
        return True

    # --- blocs ----------------------------------------------------------------

    def _controler_blocs(self, parent: Section | Etape | Groupe) -> None:
        """Type et contenu de chaque bloc d'une section ou d'une étape."""
        cle = self.cible.cle if self.cible is not None else None
        for indice, bloc in enumerate(parent.blocs):
            if cle is not None:
                self.cible = Cible(cle, indice)
            self._controler_bloc(bloc)
        if cle is not None:
            self.cible = Cible(cle)

    def _controler_bloc(self, bloc: Bloc) -> None:
        """Type présent et autorisé, texte non vide."""
        if bloc.schema is not None or bloc.type_bloc == TYPE_BLOC_SCHEMA:
            # Schéma bloc (D68) : type réservé, pas de texte.
            self._controler_schema(bloc.schema or Schema(), bloc)
            return
        if not bloc.type_bloc.strip():
            self._erreur(
                _("bloc sans type ; types possibles : {types_blocs}.").format(
                    types_blocs=', '.join(self.structure.types_blocs)),
                bloc.position)
        elif bloc.type_bloc not in self.structure.types_blocs:
            self._erreur(
                _("type de bloc « {type_bloc} » inconnu ; types possibles : {types_blocs}.").format(
                    type_bloc=bloc.type_bloc, types_blocs=', '.join(self.structure.types_blocs)), bloc.position)
        if bloc.est_vide:
            self._erreur(_("bloc vide : ajoutez un texte ou supprimez le bloc."),
                                    bloc.position)
        elif bloc.liste:
            # Une ligne vide dans une liste donnerait une puce (ou un numéro)
            # sans texte ; le rendu l'ignore, mais l'auteur doit le savoir.
            vides = sum(1 for ligne in bloc.lignes() if _ligne_vide(ligne))
            if vides:
                self._avertir(
                    ngettext("{n} ligne vide dans une liste : elle est ignorée dans le "
                             "document (une ligne = un élément de liste).",
                             "{n} lignes vides dans une liste : elles sont ignorées dans le "
                             "document (une ligne = un élément de liste).", vides).format(n=vides),
                    bloc.position)

    def _controler_schema(self, schema: Schema, bloc: Bloc) -> None:
        """Règles d'un schéma bloc (D68).

        Erreurs : schéma sans élément (rien à dessiner), identifiant en
        double (une liaison ne saurait pas quel élément viser), liaison vers
        un élément absent ou vers son propre départ, texte libre vide
        (élément invisible). Avertissement : deux liaisons identiques (la
        seconde est dessinée sur la première, sans effet visible).
        """
        if not schema.elements:
            self._erreur(_("schéma vide : ajoutez au moins un élément, ou supprimez le bloc."),
                         bloc.position)
            return
        vus: set[str] = set()
        for element in schema.elements:
            if element.identifiant in vus:
                self._erreur(_("schéma : identifiant d'élément « {identifiant} » en double.").format(
                                 identifiant=element.identifiant), element.position)
            vus.add(element.identifiant)
            if element.forme == "texte" and not element.texte.strip():
                self._erreur(_("schéma : texte libre vide (élément invisible) ; écrivez un texte "
                               "ou supprimez l'élément."), element.position)
        liaisons: set[tuple[str, str]] = set()
        for liaison in schema.liaisons:
            for bout in (liaison.de, liaison.vers):
                if bout not in vus:
                    self._erreur(_("schéma : la liaison vise l'élément « {bout} », absent du "
                                   "schéma.").format(bout=bout), liaison.position)
            if liaison.de == liaison.vers:
                self._erreur(_("schéma : la liaison relie l'élément « {de} » à lui-même.").format(
                                 de=liaison.de), liaison.position)
            if (liaison.de, liaison.vers) in liaisons:
                self._avertir(_("schéma : liaison « {de} » → « {vers} » en double.").format(
                                  de=liaison.de, vers=liaison.vers), liaison.position)
            liaisons.add((liaison.de, liaison.vers))

    # --- figures ----------------------------------------------------------------

    def _controler_figures(self, etape: Etape, nom: str) -> None:
        """Contrôle chaque figure d'une étape (D58).

        Désignation dans les messages : « la figure de l'étape x » quand
        l'étape n'en a qu'une (messages d'avant D58 inchangés), « la figure 2
        de l'étape x » sinon.
        """
        plusieurs = len(etape.figures) > 1
        for rang, figure in enumerate(etape.figures, start=1):
            designation = _("la figure {rang} de {nom}").format(rang=rang, nom=nom) if plusieurs else _("la figure de {nom}").format(
                                                                             nom=nom)
            self._controler_figure(figure, designation)

    def _controler_figure(self, figure: Figure, designation: str) -> None:
        """Fichier, format, emplacement et titre d'une figure.

        Paramètres :
            figure      : figure à contrôler.
            designation : « la figure de l'étape x » (ou « la figure 2 de… »),
                          début des messages.
        """
        position = figure.position
        if not figure.titre.strip():
            self._erreur(_("{designation} n'a pas de titre.").format(designation=designation), position)

        fichier = figure.fichier.strip()
        if not fichier:
            self._erreur(_("{designation} n'indique pas de fichier.").format(
                             designation=designation), position)
            return

        chemin_ecrit = Path(fichier)
        if chemin_ecrit.suffix.lower() not in EXTENSIONS_IMAGES:
            self._erreur(
                _("format d'image non accepté « {extension} » pour {designation} ; formats "
                  "acceptés : {formats}.").format(
                    extension=chemin_ecrit.suffix or _("(sans extension)"),
                    designation=designation, formats=", ".join(EXTENSIONS_IMAGES)), position)

        # Règle D16 : les images doivent rester dans le dossier du document,
        # sinon le dossier ne peut plus être déplacé ou versionné seul.
        if chemin_ecrit.is_absolute() or fichier.startswith(("\\", "/")) or ":" in fichier:
            self._avertir(
                _("{designation} utilise un chemin absolu : placez l'image dans le dossier du "
                  "document (ex. « images/… ») pour qu'il reste déplaçable.").format(
                    designation=designation),
                position)
        elif self.document.dossier is not None:
            dossier = self.document.dossier.resolve()
            cible = (dossier / chemin_ecrit).resolve()
            if not cible.is_relative_to(dossier):
                self._avertir(
                    _("l'image de {designation} est hors du dossier du document : copiez-la dans "
                      "son dossier « images » pour qu'il reste déplaçable.").format(
                        designation=designation),
                    position)

        # Existence : seulement si le dossier du document est connu (document
        # lu depuis un fichier) ; un document en mémoire n'a pas de dossier.
        if self.document.dossier is not None:
            chemin = self.document.chemin_figure(figure)
            if not chemin.is_file():
                self._erreur(
                    _("image introuvable pour {designation} : « {fichier} » (chemin relatif au "
                      "dossier du document).").format(designation=designation, fichier=fichier), position)

    # --- références ------------------------------------------------------------

    def _controler_references(self) -> None:
        """Toute référence interne vise une étape existante."""
        identifiants = {e.identifiant for e in self.document.etapes if e.identifiant}
        for cle, blocs in blocs_par_element(self.document):
            for indice_bloc, bloc in enumerate(blocs):
                self.cible = Cible(cle, indice_bloc)
                for reference in bloc.references:
                    if reference.est_externe:
                        # D50 : une référence vise un document entier. L'existence
                        # du document cité est contrôlée avec la bibliothèque
                        # (``Bibliotheque.controler_references_documents``).
                        if reference.etape:
                            self._avertir(
                                _("référence « {document}#{etape} » : une référence vise un "
                                  "document entier, la partie « #{etape} » est ignorée (seule la "
                                  "référence {document} est écrite dans le Word).").format(
                                    document=reference.document, etape=reference.etape),
                                reference.position)
                    elif reference.etape not in identifiants:
                        self._erreur(
                            _("référence vers l'étape « {etape} », qui n'existe pas dans ce "
                              "document.").format(etape=reference.etape), reference.position)
