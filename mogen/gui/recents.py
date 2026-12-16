"""
recents.py — Liste des derniers fichiers ouverts (page d'accueil de l'éditeur).

Rôle du module
--------------
Mémoriser les derniers documents ouverts ou créés, pour les proposer sur la
page d'accueil (D40). La liste est gardée dans un petit fichier JSON :

    {"version": 1, "fichiers": ["D:\\\\Docs\\\\PRO-012\\\\PRO-012.mogen.yaml", …]}

Place dans l'architecture
-------------------------
Partie de ``mogen.gui`` mais **sans Qt** (testable seule). Utilisé par
``fenetre_principale`` ; ``application`` lui donne l'emplacement du fichier.

Conventions
-----------
- Pas de ``QSettings`` : sous Windows, il écrit dans la base de registre,
  exclue sur le poste (pas de droits administrateur, logiciel portable).
  Le fichier est rangé dans le dossier principal de MOGen
  (``mogen_recents.json``) : il voyage avec le logiciel. Il est propre au
  poste : ``.gitignore`` l'exclut.
- Les chemins des documents sont enregistrés **absolus** : un document peut
  être n'importe où, et la liste doit rester juste quel que soit le dossier
  courant. (La règle des chemins relatifs, D16, concerne le logiciel et le
  contenu des documents, pas cet historique du poste.)
- C'est une commodité : un fichier absent, illisible ou impossible à écrire
  ne gêne jamais l'utilisation (liste vide, écriture ignorée).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

#: Nombre de fichiers proposés sur la page d'accueil.
NOMBRE_RECENTS = 4

#: Nom du fichier de stockage, dans le dossier principal de MOGen.
NOM_FICHIER = "mogen_recents.json"


def _cle(chemin: Path) -> str:
    """Clé de comparaison : même fichier malgré casse, « .. » ou séparateurs (Windows)."""
    try:
        absolu = Path(chemin).resolve()
    except OSError:
        absolu = Path(chemin).absolute()
    return os.path.normcase(str(absolu))


class FichiersRecents:
    """Derniers fichiers ouverts, du plus récent au plus ancien.

    Attributs :
        stockage : fichier JSON où la liste est enregistrée.
        nombre   : nombre de fichiers gardés.
    """

    def __init__(self, stockage: Path, nombre: int = NOMBRE_RECENTS) -> None:
        self.stockage = Path(stockage)
        self.nombre = nombre
        self._fichiers: list[Path] = self._lire()

    def _lire(self) -> list[Path]:
        """Liste enregistrée, ou liste vide si le fichier manque ou est illisible."""
        try:
            donnees = json.loads(self.stockage.read_text(encoding="utf-8"))
            fichiers = donnees.get("fichiers", [])
        except (OSError, ValueError, AttributeError):
            return []
        return [Path(f) for f in fichiers if isinstance(f, str) and f][: self.nombre]

    def _ecrire(self) -> None:
        """Enregistre la liste ; une écriture impossible est ignorée (commodité)."""
        texte = json.dumps({"version": 1, "fichiers": [str(f) for f in self._fichiers]},
                           ensure_ascii=False, indent=2)
        temporaire = self.stockage.with_name(self.stockage.name + ".tmp")
        try:
            temporaire.write_text(texte + "\n", encoding="utf-8")
            os.replace(temporaire, self.stockage)
        except OSError:
            try:
                temporaire.unlink()
            except OSError:
                pass

    def liste(self) -> list[Path]:
        """Fichiers récents, du plus récent au plus ancien (copie)."""
        return list(self._fichiers)

    def ajouter(self, chemin: Path) -> None:
        """Place un fichier en tête (en retirant son ancienne place) et enregistre."""
        absolu = Path(os.path.abspath(chemin))
        cle = _cle(absolu)
        self._fichiers = [absolu] + [f for f in self._fichiers if _cle(f) != cle]
        self._fichiers = self._fichiers[: self.nombre]
        self._ecrire()

    def retirer(self, chemin: Path) -> None:
        """Retire un fichier de la liste (introuvable, par exemple) et enregistre."""
        cle = _cle(chemin)
        self._fichiers = [f for f in self._fichiers if _cle(f) != cle]
        self._ecrire()
