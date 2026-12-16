# MOGen — générateur de modes opératoires et de procédures

MOGen produit des modes opératoires et des procédures techniques mis en forme
à partir d'un document source structuré (fichier `.mogen` : YAML + images
dans une archive). Le rédacteur ne s'occupe que du texte et du choix des
images ; la mise en page (page de garde, cartouche de visas, historique des
révisions, sommaire, étapes numérotées avec figures, encadrés ATTENTION /
DANGER / NOTE) vient entièrement du **pack** : un modèle Word et un ou
plusieurs fichiers `structure*.yaml`.

Version actuelle : voir `mogen/__init__.py` (`__version__`).

## Principes

- Séparation stricte entre le contenu (documents `.mogen`) et la forme (packs).
- Document officiel au format Word (.docx) ; le PDF en est une conversion
  (Word, LibreOffice ou ONLYOFFICE Document Builder, au choix).
- Vérification du document avant génération (image manquante, métadonnée
  obligatoire absente, étape vide, révision incohérente…), avec le fichier et
  la ligne concernés.
- Éditeur graphique (PySide6), bibliothèque de documents, références entre
  documents, diffusion des révisions, interface en français et en anglais.
- Fonctionne sous Windows **sans droits administrateur** : Python portable,
  dépendances installées par `pip`, chemins des programmes externes réglés
  dans `mogen.toml` ou dans Fichier › Préférences.

## Installation (Windows, sans droits administrateur)

1. Placer un Python 3 portable dans le sous-dossier `python\` (à côté de
   `mogen\` et `tests\`). Ce dossier n'est pas versionné.
2. Lancer `installer_dependances.bat` (ajouter `--proxy http://adresse:port`
   derrière un proxy).
3. Régler au besoin `mogen.toml` (bibliothèque, diffusion, moteur PDF), ou
   le faire depuis l'éditeur : Fichier › Préférences.

## Utilisation

- Éditeur graphique : `mogen_gui.bat`
- Ligne de commande : `mogen.bat verifier FICHIER.mogen`,
  `mogen.bat generer FICHIER.mogen`
- Tests : `tests.bat`
- Traductions : `traductions.bat`

## Organisation

| Dossier / fichier | Rôle |
|---|---|
| `mogen/` | Cœur : lecture, validation, rendu Word, conversion PDF, bibliothèque, diffusion |
| `mogen/gui/` | Éditeur graphique PySide6 (icônes Lucide dans `gui/icones/`) |
| `mogen/traductions/` | Traductions (gettext pour le cœur, Qt pour l'interface) |
| `packs/exemple/` | Pack de démonstration (charte neutre) |
| `exemples/` | Documents d'exemple (« vitrines ») |
| `tests/` | Tests unitaires (`unittest`) et leurs données (`tests/donnees/`) |
| `outils/` | Scripts annexes (pack exemple, traductions) |
| `mogen.toml` | Réglages (packs, bibliothèque, conversion PDF, interface) |
| `ARCHITECTURE.md` | Architecture, format source, décisions et justifications |
| `JOURNAL.md` | Journal des étapes de développement |

## Confidentialité

Les packs propres à une entreprise (modèle Word, structure, logo) ne sont
**jamais** versionnés : `.gitignore` exclut tout le dossier `packs/` sauf
`packs/exemple/`, ainsi que les fichiers `.docx` et `.pdf` (sauf les deux
modèles neutres du pack exemple). Les réglages de `mogen.toml` propres à un
poste (dossiers de bibliothèque, de diffusion, documents existants) restent
en commentaire dans le dépôt.
