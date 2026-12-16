"""
__main__.py — Lancement de la ligne de commande de MOGen.

Rôle du module
--------------
Permet de lancer MOGen de deux façons :
  - ``python mogen\\__main__.py verifier fichier.mogen.yaml`` (utilisé par
    ``mogen.bat``) ;
  - ``python -m mogen verifier …`` (si le dossier principal est dans sys.path).

Pourquoi ce détour (voir aussi tests/lancer_tests.py)
-----------------------------------------------------
Le Python portable peut être une distribution « embeddable », qui ignore le
dossier courant et PYTHONPATH. On ajoute donc ici le dossier principal de
MOGen (parent de ``mogen/``) à ``sys.path``, calculé depuis l'emplacement de
ce fichier : aucun chemin absolu, le dossier MOGen reste déplaçable (D16).
"""

import sys
from pathlib import Path

#: Dossier principal de MOGen (celui qui contient le package ``mogen/``).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent

if str(DOSSIER_PRINCIPAL) not in sys.path:
    sys.path.insert(0, str(DOSSIER_PRINCIPAL))

# Langue des messages (D72), fixée avant d'importer la ligne de commande :
# rien ne doit s'afficher avant. Elle n'est réglée qu'ici, au vrai lancement,
# et jamais dans ``cli.main`` : les tests appellent ``cli.main`` directement
# et doivent toujours voir les messages en français, quel que soit le poste.
# Imports absolus (et non relatifs) : ce fichier peut être exécuté
# directement, hors de son package.
from mogen import traduction  # noqa: E402  (import après la mise à jour de sys.path)
from mogen.config import reglage_langue  # noqa: E402

traduction.installer(traduction.resoudre_langue(reglage_langue()))

from mogen.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
