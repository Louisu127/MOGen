"""
erreurs.py — Diagnostics et exceptions de MOGen.

Rôle du module
--------------
Fournir un moyen unique de signaler un problème à l'utilisateur, sous la
forme « fichier:ligne : message », sans jamais afficher de traceback Python
pour une erreur de saisie.

Place dans l'architecture
-------------------------
Module de base, sans aucune dépendance interne. Tous les autres modules
(balisage, lecteur, validateur, pack, rendu…) produisent des ``Diagnostic``
et les rassemblent dans un objet ``Diagnostics``. La ligne de commande
(``cli.py``, à venir) se charge de les afficher.

Conventions
-----------
- Deux niveaux de gravité seulement :
    * ERREUR        : le document ne peut pas être généré correctement ;
    * AVERTISSEMENT : la génération est possible, mais quelque chose mérite
                      l'attention de l'utilisateur.
- Les numéros de ligne et de colonne sont comptés **à partir de 1**, comme
  dans un éditeur de texte (et non à partir de 0 comme en Python).
- Les messages sont rédigés en français, en phrases complètes, et disent si
  possible comment corriger le problème.
- Une erreur de saisie n'interrompt pas l'analyse : on accumule les
  diagnostics pour tout signaler en une seule passe. Les exceptions
  (``ErreurMogen``) sont réservées aux cas où l'on ne peut pas continuer
  (fichier illisible, YAML invalide…) ; elles transportent elles aussi des
  diagnostics, pour que l'affichage reste le même.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Iterator

from .traduction import _


# ---------------------------------------------------------------------------
# Position dans un fichier source
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Position:
    """Emplacement d'un élément dans un fichier source.

    Tous les champs sont facultatifs : un élément créé par la GUI ou par un
    test n'a pas forcément de fichier ni de ligne. L'affichage s'adapte à ce
    qui est connu.

    Attributs :
        fichier : chemin ou nom du fichier source (texte libre, affiché tel quel).
        ligne   : numéro de ligne, compté à partir de 1.
        colonne : numéro de colonne, compté à partir de 1.
    """

    fichier: str | None = None
    ligne: int | None = None
    colonne: int | None = None

    def __str__(self) -> str:
        """Retourne la position au format « fichier:ligne:colonne ».

        Les parties inconnues sont omises. Exemples :
        ``PRO-012.mogen.yaml:34:12``, ``PRO-012.mogen.yaml:34``,
        ``PRO-012.mogen.yaml``, ``ligne 3``, ou chaîne vide si rien n'est connu.
        """
        if self.fichier is None:
            # Sans fichier, « :34 » serait illisible : on écrit « ligne 34 ».
            if self.ligne is None:
                return ""
            if self.colonne is not None:
                return _("ligne {ligne}, colonne {colonne}").format(ligne=self.ligne,
                                                                     colonne=self.colonne)
            return _("ligne {ligne}").format(ligne=self.ligne)

        texte = self.fichier
        if self.ligne is not None:
            texte += f":{self.ligne}"
            # Une colonne n'a de sens que si la ligne est connue.
            if self.colonne is not None:
                texte += f":{self.colonne}"
        return texte


# ---------------------------------------------------------------------------
# Cible : élément du document concerné
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Cible:
    """Élément du document concerné par un diagnostic (indépendant des lignes).

    Pourquoi en plus de la position : dans l'éditeur, le document en mémoire
    change sans que le fichier soit réécrit ; les numéros de ligne ne
    correspondent alors plus à rien. La cible désigne l'élément lui-même.

    Attributs :
        cle  : clé de l'élément, convention partagée avec l'interface :
                 ("metadonnees",)  ("historique",)  ("section", i)  ("etape", i)
               (i compté à partir de 0, dans l'ordre du document).
        bloc : indice du bloc dans cet élément (à partir de 0), ou ``None``
               (titre, figure, élément entier).
    """

    cle: tuple
    bloc: int | None = None


# ---------------------------------------------------------------------------
# Diagnostic
# ---------------------------------------------------------------------------

class Gravite(Enum):
    """Gravité d'un diagnostic.

    La valeur texte est celle affichée à l'utilisateur.
    """

    ERREUR = "erreur"
    AVERTISSEMENT = "avertissement"


@dataclass(frozen=True)
class Diagnostic:
    """Un problème signalé à l'utilisateur.

    Attributs :
        gravite  : ERREUR ou AVERTISSEMENT.
        message  : phrase en français, sans la position (ajoutée à l'affichage).
        position : emplacement concerné ; ``Position()`` si inconnu.
        cible    : élément du document concerné, si connu (fourni par le
                   validateur ; utilisé par l'interface).
    """

    gravite: Gravite
    message: str
    position: Position = Position()
    cible: Cible | None = None

    @property
    def est_erreur(self) -> bool:
        """Vrai si ce diagnostic empêche une génération correcte."""
        return self.gravite is Gravite.ERREUR

    def __str__(self) -> str:
        """Retourne le diagnostic au format affiché à l'utilisateur.

        Format retenu (ARCHITECTURE.md §7) :
            ``PRO-012.mogen.yaml:34 : message``                (erreur)
            ``PRO-012.mogen.yaml:34 : avertissement : message`` (avertissement)

        Les erreurs ne portent pas de préfixe : c'est le cas courant, et le
        format reste ainsi identique à celui annoncé dans l'architecture.
        """
        # Le séparateur « : » suit la typographie de la langue (« fichier:34 : »
        # en français, « fichier:34: » en anglais) : il fait partie du texte
        # traduit (D72). Rien ne relit ce texte, il est seulement affiché.
        prefixe_gravite = "" if self.est_erreur else _("avertissement : ")
        position = str(self.position)
        if position:
            # Traducteurs : {position} = « fichier:ligne », {message} = le
            # diagnostic (précédé de « avertissement : » s'il y a lieu).
            return _("{position} : {message}").format(position=position,
                                                      message=prefixe_gravite + self.message)
        return f"{prefixe_gravite}{self.message}"


# ---------------------------------------------------------------------------
# Collection de diagnostics
# ---------------------------------------------------------------------------

class Diagnostics:
    """Liste ordonnée de diagnostics, accumulée pendant une analyse.

    Les modules d'analyse reçoivent ou créent un objet ``Diagnostics`` et y
    ajoutent leurs remarques au fil de l'eau, au lieu de lever une exception
    au premier problème. L'appelant décide ensuite s'il peut continuer
    (``contient_erreurs``).

    Exemple :
        >>> diags = Diagnostics()
        >>> diags.erreur("Étape sans titre.", Position("a.yaml", 12))
        >>> diags.contient_erreurs
        True
        >>> print(diags)
        a.yaml:12 : Étape sans titre.
    """

    def __init__(self, diagnostics: Iterable[Diagnostic] = ()) -> None:
        """Crée la collection, éventuellement à partir de diagnostics existants.

        Paramètres :
            diagnostics : diagnostics initiaux (facultatif).
        """
        self._liste: list[Diagnostic] = list(diagnostics)

    # --- ajout --------------------------------------------------------------

    def ajouter(self, diagnostic: Diagnostic) -> None:
        """Ajoute un diagnostic déjà construit."""
        self._liste.append(diagnostic)

    def erreur(self, message: str, position: Position | None = None,
               cible: Cible | None = None) -> None:
        """Ajoute une erreur.

        Paramètres :
            message  : texte en français, sans la position.
            position : emplacement concerné (facultatif).
            cible    : élément du document concerné (facultatif).
        """
        self._liste.append(Diagnostic(Gravite.ERREUR, message, position or Position(), cible))

    def avertissement(self, message: str, position: Position | None = None,
                      cible: Cible | None = None) -> None:
        """Ajoute un avertissement (mêmes paramètres que ``erreur``)."""
        self._liste.append(
            Diagnostic(Gravite.AVERTISSEMENT, message, position or Position(), cible)
        )

    def etendre(self, autres: Iterable[Diagnostic]) -> None:
        """Ajoute tous les diagnostics d'une autre collection ou liste."""
        self._liste.extend(autres)

    # --- consultation -------------------------------------------------------

    @property
    def contient_erreurs(self) -> bool:
        """Vrai si au moins un diagnostic est de gravité ERREUR."""
        return any(d.est_erreur for d in self._liste)

    @property
    def erreurs(self) -> list[Diagnostic]:
        """Liste des seules erreurs, dans l'ordre d'ajout."""
        return [d for d in self._liste if d.est_erreur]

    @property
    def avertissements(self) -> list[Diagnostic]:
        """Liste des seuls avertissements, dans l'ordre d'ajout."""
        return [d for d in self._liste if not d.est_erreur]

    def __iter__(self) -> Iterator[Diagnostic]:
        return iter(self._liste)

    def __len__(self) -> int:
        return len(self._liste)

    def __bool__(self) -> bool:
        # Une collection vide est « fausse » : ``if diags:`` signifie
        # « y a-t-il quelque chose à signaler ? ».
        return bool(self._liste)

    def __str__(self) -> str:
        """Un diagnostic par ligne, prêt à être affiché."""
        return "\n".join(str(d) for d in self._liste)

    def __repr__(self) -> str:
        return f"Diagnostics({self._liste!r})"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ErreurMogen(Exception):
    """Exception de base de MOGen : un problème qui empêche de continuer.

    Elle transporte une collection de diagnostics, pour que la ligne de
    commande affiche les problèmes au même format qu'une analyse normale,
    sans traceback.

    Attributs :
        diagnostics : problèmes à l'origine de l'arrêt (au moins un).
    """

    def __init__(self, diagnostics: Diagnostics | Diagnostic | str,
                 position: Position | None = None) -> None:
        """Crée l'exception.

        Paramètres :
            diagnostics : collection de diagnostics, diagnostic unique, ou
                          simple message (converti en erreur).
            position    : utilisé seulement si ``diagnostics`` est un message.
        """
        if isinstance(diagnostics, str):
            collection = Diagnostics()
            collection.erreur(diagnostics, position)
        elif isinstance(diagnostics, Diagnostic):
            collection = Diagnostics([diagnostics])
        else:
            collection = diagnostics
        self.diagnostics: Diagnostics = collection
        super().__init__(str(collection))


class ErreurSaisie(ErreurMogen):
    """Le contenu fourni par l'utilisateur est invalide et bloque la suite.

    Exemple : fichier YAML syntaxiquement incorrect, impossible à lire.
    """


class ErreurConfiguration(ErreurMogen):
    """La configuration (mogen.toml, pack, chemins d'exécutables) est invalide."""
