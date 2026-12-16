"""
mogen.gui — Interface graphique de MOGen (PySide6).

Rôle du package
---------------
Éditer un document MOGen (ARCHITECTURE.md, décisions D19–D21, D26–D29).
L'interface ne contient pas de logique métier : les opérations sont dans
``mogen.edition``, l'enregistrement dans ``mogen.ecrivain``, l'annulation
dans ``mogen.annulation``, les contrôles dans ``mogen.validateur``.

Modules
-------
- ``application``        : démarrage, gestion des erreurs imprévues.
- ``fenetre_principale`` : fenêtre : un onglet par fichier ouvert (D29),
                           menus, raccourcis, barre d'état.
- ``onglet_document``    : un fichier ouvert : arbre, panneau, annulation,
                           enregistrement, diagnostics, surveillance.
- ``panneaux``           : panneaux éditables de l'élément sélectionné
                           (métadonnées, historique, blocs, figure).
- ``conversion_texte``   : contenu d'un bloc ⇄ texte mis en forme Qt.
- ``localisation``       : diagnostic → élément du document (sans Qt).
- ``panneau_bibliotheque`` : catalogue des documents de la bibliothèque.
- ``recents``            : derniers fichiers ouverts (sans Qt).
- ``dialogue_preferences`` : Fichier › Préférences (D55) : moteur PDF,
                           dossiers, apparence ; écrit ``mogen.toml``.
- ``apparence``          : thème clair / sombre / système et taille du
                           texte (D56).

Lancement : ``mogen_gui.bat [document.mogen]`` depuis le dossier
principal. Un ancien document (dossier avec ``*.mogen.yaml``) est converti
en ``.mogen`` à l'ouverture (D44).

Règle de dépendance
-------------------
Le cœur (``mogen.*`` hors ``gui``) n'importe jamais ce package : il doit
fonctionner sans PySide6 (ligne de commande, tests).
"""
