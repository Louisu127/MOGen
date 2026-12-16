# MOGen — générateur de modes opératoires et de procédures

MOGen produit des modes opératoires et des procédures techniques mis en forme
à partir d'un source structuré (YAML) : page de garde, cartouche, historique
des révisions, sommaire, étapes numérotées avec figures, encadrés
ATTENTION / DANGER / NOTE. Le rédacteur ne s'occupe que du texte et du choix
des images ; la mise en page vient entièrement du **pack** (modèle Word +
`structure.yaml`).

## Principes

- Séparation stricte entre le contenu (fichiers `.mogen`) et la forme (packs).
- Document officiel au format Word (.docx) ; le PDF en est une conversion.
- Vérification du source avant génération (image manquante, métadonnée
  obligatoire absente, étape vide, révision incohérente…), avec fichier et
  ligne concernés.
- Fonctionne sous Windows **sans droits administrateur** : Python portable,
  dépendances installées par `pip`, chemins des programmes externes réglés
  dans `mogen.toml`.

## Installation (Windows, sans droits administrateur)

1. Placer un Python 3 portable dans le sous-dossier `python\` (à côté de
   `mogen\` et `tests\`). Ce dossier n'est pas versionné.
2. Lancer `installer_dependances.bat` (ajouter `--proxy http://adresse:port`
   derrière un proxy).
3. Créer le modèle Word du pack exemple :
   `python\python.exe outils\creer_pack_exemple.py`.

## Utilisation

- Éditeur graphique (PySide6) : `mogen_gui.bat`
- Ligne de commande : `mogen.bat verifier FICHIER.mogen`,
  `mogen.bat generer FICHIER.mogen`
- Tests : `tests.bat`

## Organisation

| Dossier / fichier | Rôle |
|---|---|
| `mogen/` | Cœur : lecture, validation, rendu Word, conversion PDF, bibliothèque, diffusion |
| `mogen/gui/` | Éditeur graphique PySide6 |
| `packs/exemple/` | Pack de démonstration (charte neutre) |
| `exemples/` | Documents d'exemple (dont un volontairement fautif) |
| `tests/` | Tests unitaires (`unittest`) |
| `outils/` | Scripts annexes |
| `mogen.toml` | Réglages (packs, bibliothèque, conversion PDF, interface) |
| `docs/ARCHITECTURE.md` | Architecture, format source, décisions et justifications |
| `docs/JOURNAL.md` | Journal des étapes de développement |

## Confidentialité

Les packs propres à une entreprise (modèle Word, structure) ne sont **jamais**
versionnés : `.gitignore` exclut tout le dossier `packs/` sauf
`packs/exemple/`, ainsi que tous les fichiers `.docx` et `.pdf`.
