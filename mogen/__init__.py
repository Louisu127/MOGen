"""
MOGen — générateur de modes opératoires et procédures techniques.

Rôle du package
---------------
Transformer un document (fichier ``.mogen`` : archive contenant le source
YAML et ses images, D41) en un document Word (.docx, document officiel),
puis en PDF (conversion du Word, D52), selon une charte graphique et une
structure de document choisies (« pack »). Les documents sont rangés dans
une bibliothèque (index, références uniques, D47–D48) et peuvent se citer
(``[[doc:DOC012]]``, D50) ; une révision
terminée est diffusée (copie figée, Word et PDF officiels, D49).

Organisation (détail et état de chaque module : ARCHITECTURE.md §4)
-------------------------------------------------------------------
Cœur, sans interface graphique :

- ``erreurs``      : diagnostics « fichier:ligne : message » et exceptions.
- ``modele``       : classes du modèle de document, pivot interne du logiciel.
- ``balisage``     : analyse / réécriture du balisage léger des textes de blocs.
- ``lecteur``      : YAML → modèle (contrôles de forme, positions).
- ``ecrivain``     : modèle → YAML (réécriture fidèle).
- ``structure``    : règles d'un type de document.
- ``validateur``   : règles métier.
- ``edition``, ``annulation`` : opérations d'édition, annuler / rétablir.
- ``archive``      : fichier ``.mogen`` ⇄ dossier de travail, récupération.
- ``bibliotheque`` : index des documents, références, numérotation.
- ``config``       : lecture et écriture (préférences) de ``mogen.toml``.
- ``traduction``   : langue d'affichage et traduction des messages du cœur
  (gettext, D72) ; fichiers dans ``mogen/traductions/``.
- ``pack``         : packs (``structure.yaml``, export / import).
- ``rendu_docx``   : document Word.
- ``images``       : images des figures pour le Word (rotation, recadrage,
  réduction, annotations ; Pillow).
- ``annotation``   : géométrie des annotations, commune à l'éditeur et au Word.
- ``schema``       : géométrie des schémas blocs (D68), commune à l'éditeur et
  au Word.
- ``conversion_pdf`` : Word → PDF (Word par PowerShell, LibreOffice, ou
  Document Builder à l'essai).
- ``diffusion``    : révisions diffusées (copie figée, Word et PDF officiels).
- ``liste_references`` : liste des documents de référence d'un document (D67).
- ``cli``          : ligne de commande (``mogen.bat``).

Interface : ``gui`` (PySide6, ``mogen_gui.bat``), que le cœur n'importe jamais.

Version du logiciel (règle D51, ARCHITECTURE.md)
------------------------------------------------
``__version__`` suit la forme MAJEUR.MINEUR.CORRECTIF :

- 0.x tant que la chaîne complète n'est pas utilisable pour des documents
  officiels ; 1.0.0 quand elle l'est (conversion PDF et diffusion des
  révisions faites, série complète des tests passée sous Windows) ;
- MINEUR augmenté à chaque palier de fonctionnalités (0.2 : gestion
  documentaire — bibliothèque et références ; 0.3 : PDF et diffusion des
  révisions, bibliothèque sur la page d'accueil ; 0.4 : références entre
  documents ; 0.5 : préférences, moteur Document Builder à l'essai, mode
  sombre ; 0.6 : types de document d'un pack, puis 0.6.1 : plusieurs figures
  par étape, 0.6.2 : rotation et recadrage des figures, 0.6.3 : annotations
  des figures et liste « Type » des métadonnées, 0.6.4 : fond des textes
  d'annotation, nom des éléments selon le type, 0.6.5 : filigrane
  « BROUILLON » ; 1.0.0 : chaîne complète validée sous Windows par l'auteur ;
  1.1.0 : nouveau format de référence et documents existants hors MOGen,
  étape 21 partie 1 ; 1.2.0 : couleur du texte des blocs, palette commune
  élargie ; 1.3.0 : liste des documents de référence ; 1.4.0 : schémas
  blocs, partie 1 ; 1.4.1 : éditeur de schéma à la largeur de la page ;
  1.4.2 : refonte des exemples livrés et du pack « exemple », couleur gardée
  dans les blocs en liste, date inexistante lue sans plantage ; 1.5.0 :
  identité visuelle, partie 1 ; 1.5.1 : partie 2 (accueil, diagnostics) ;
  1.5.2 : palette de la retouche repliée ; 1.6.0 : changement de langue,
  partie 1 — réglage, mécanismes de traduction, outil, test ; 1.6.1 : deux
  tests corrigés pour Windows et pour un mogen.toml rempli ; 1.7.0 :
  changement de langue, partie 2 — interface entièrement traduite en anglais) ;
- CORRECTIF augmenté pour une correction sans nouvelle fonctionnalité.

Ce numéro est **indépendant** des numéros de format des fichiers
(``archive.FORMAT_ARCHIVE``, ``bibliotheque.FORMAT_INDEX`` et
``FORMAT_OPTIONS``) : ceux-ci ne changent que si la forme des fichiers
change, sinon un MOGen plus ancien refuserait les documents sans raison.
Le numéro est affiché dans Aide › À propos.
"""

__version__ = "1.8.0"
