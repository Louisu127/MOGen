"""
annulation.py — Annuler / rétablir dans l'éditeur, par instantanés.

Rôle du module
--------------
Mémoriser l'état du document avant chaque modification, pour pouvoir
revenir en arrière (Ctrl+Z) puis rétablir (Ctrl+Y), sur tout le document
(décision D28).

Place dans l'architecture
-------------------------
Partie du cœur, sans Qt ; utilisé par ``mogen.gui``. Dépend uniquement du
modèle (copie profonde d'un ``Document``).

Principe : instantanés
----------------------
Avant chaque action, l'éditeur appelle ``memoriser(document, libelle)``,
qui garde une **copie complète** du document. Annuler remet la dernière
copie en place. C'est plus simple et plus sûr qu'enregistrer l'inverse de
chaque action, et c'est rapide : un mode opératoire pèse quelques dizaines
de Ko en mémoire. Les nœuds YAML ne sont pas copiés (le modèle n'en garde
que des numéros, voir ``modele``).

Regroupement de la frappe
-------------------------
Sans précaution, chaque lettre tapée serait une action à annuler. Une
action peut donc porter une **clé de regroupement** (ex. « texte du bloc 2
de l'étape 3 ») : tant que les actions successives ont la même clé et
arrivent à moins de ``DELAI_REGROUPEMENT`` secondes d'intervalle, un seul
instantané est gardé. Une pause, ou une action d'une autre nature, ouvre un
nouveau pas d'annulation.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Callable, Hashable

from .modele import Document

#: Pause (secondes) au-delà de laquelle la frappe ouvre un nouveau pas.
DELAI_REGROUPEMENT = 1.5

#: Nombre maximal de pas d'annulation conservés.
LIMITE_PAS = 300


@dataclass
class _Pas:
    """Un pas d'annulation : l'état d'avant et le nom de l'action."""

    document: Document
    libelle: str


class HistoriqueAnnulation:
    """Piles d'annulation et de rétablissement d'un document."""

    def __init__(self, horloge: Callable[[], float] = time.monotonic) -> None:
        """Paramètres : horloge — source de temps (remplaçable dans les tests)."""
        self._horloge = horloge
        self._annuler: list[_Pas] = []
        self._retablir: list[_Pas] = []
        self._derniere_cle: Hashable | None = None
        self._dernier_instant = 0.0

    def vider(self) -> None:
        """Oublie tout (ouverture d'un autre document)."""
        self._annuler.clear()
        self._retablir.clear()
        self._derniere_cle = None

    def memoriser(self, document: Document, libelle: str,
                  regroupement: Hashable | None = None) -> None:
        """À appeler **avant** de modifier le document.

        Paramètres :
            document     : document dans son état actuel (copié).
            libelle      : nom de l'action, affiché dans le menu Édition.
            regroupement : clé de regroupement (voir l'en-tête), ou ``None``
                           pour une action toujours isolée.
        """
        maintenant = self._horloge()
        meme_suite = (regroupement is not None and regroupement == self._derniere_cle
                      and maintenant - self._dernier_instant < DELAI_REGROUPEMENT)
        self._derniere_cle = regroupement
        self._dernier_instant = maintenant
        if meme_suite:
            return
        self._annuler.append(_Pas(copy.deepcopy(document), libelle))
        if len(self._annuler) > LIMITE_PAS:
            del self._annuler[0]
        self._retablir.clear()

    def couper_regroupement(self) -> None:
        """Force la prochaine action à ouvrir un nouveau pas (ex. changement de bloc)."""
        self._derniere_cle = None

    def annuler(self, document: Document) -> Document | None:
        """Retourne l'état précédent (ou ``None`` s'il n'y en a pas).

        Paramètres :
            document : état actuel, gardé pour « rétablir ».
        """
        if not self._annuler:
            return None
        pas = self._annuler.pop()
        self._retablir.append(_Pas(copy.deepcopy(document), pas.libelle))
        self._derniere_cle = None
        return pas.document

    def retablir(self, document: Document) -> Document | None:
        """Retourne l'état annulé en dernier (ou ``None``)."""
        if not self._retablir:
            return None
        pas = self._retablir.pop()
        self._annuler.append(_Pas(copy.deepcopy(document), pas.libelle))
        self._derniere_cle = None
        return pas.document

    @property
    def libelle_annuler(self) -> str | None:
        """Nom de l'action qu'« annuler » déferait, ou ``None``."""
        return self._annuler[-1].libelle if self._annuler else None

    @property
    def libelle_retablir(self) -> str | None:
        """Nom de l'action qu'« rétablir » referait, ou ``None``."""
        return self._retablir[-1].libelle if self._retablir else None
