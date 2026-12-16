"""
__main__.py — Lancement de l'interface graphique de MOGen.

Rôle du module
--------------
Permet de lancer l'interface de deux façons :
  - ``pythonw mogen\\gui\\__main__.py [fichier]`` (utilisé par mogen_gui.bat) ;
  - ``python -m mogen.gui [fichier]``.

Comme ``mogen/__main__.py``, il ajoute lui-même le dossier principal de
MOGen à ``sys.path`` (Python « embeddable », chemins relatifs D16).
"""

import sys
from pathlib import Path

#: Dossier principal de MOGen (parent du package ``mogen``).
DOSSIER_PRINCIPAL = Path(__file__).resolve().parent.parent.parent

if str(DOSSIER_PRINCIPAL) not in sys.path:
    sys.path.insert(0, str(DOSSIER_PRINCIPAL))

from mogen.gui.application import main  # noqa: E402  (après la mise à jour de sys.path)

if __name__ == "__main__":
    sys.exit(main())
