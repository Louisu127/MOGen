# MOGen — Journal des étapes

> Historique du projet, étape par étape : ce qui a été fait, les corrections,
> les tests lancés. Sorti d'`ARCHITECTURE.md` (§12) le 2026-10-29 ; les
> décisions (D1…) et l'état courant restent dans `ARCHITECTURE.md`.
> Une entrée par étape ou par changement notable, la plus récente en bas.

- **2026-10-27** — Cadrage : choix du langage, du Word pivot, du format de
  stockage YAML, du balisage, du mécanisme de références, du découpage en
  modules. Aucun code écrit.
- **2026-10-27** — Choix de `ruamel.yaml` (D13). Étape 1 : `erreurs.py`,
  `modele.py`, `balisage.py` et leurs tests (64 tests `unittest`, dont
  5 000 allers-retours aléatoires ; 200 000 vérifiés hors suite).
  Prochaine étape : `lecteur.py` (YAML → modèle, avec lignes).
- **2026-10-27** — Python portable dans `MOGen/python/` (D15), chemins
  relatifs partout (D16). Ajout de `tests.bat` et `tests/lancer_tests.py`.
- **2026-10-27** — Ajout de `requirements.txt` (ruamel.yaml) et
  `installer_dependances.bat` (installation dans le Python portable).
- **2026-10-27** — Étape 2 : sections génériques (D17, classe `Section`),
  partage lecteur/validateur (D18), `lecteur.py`, `cli.py` (commande
  `verifier`), `mogen/__main__.py`, `mogen.bat`, dossier `exemples/`.
  90 tests. Prochaine étape : `validateur.py`.
- **2026-10-27** — Étape 3 : interface graphique avancée avant le
  validateur (D19), en visualiseur. WYSIWYG restreint avec pastilles (D20),
  PySide6-Essentials (D21). `mogen/gui/`, `mogen_gui.bat`, image d'exemple,
  tests `test_localisation` et `test_gui`.
- **2026-10-27** — Étape 4 : `structure.py` et `validateur.py` (D22–D25),
  branchés sur `mogen.bat verifier` et l'interface (`verifier_fichier`).
  Exemple PRO-099 complété par des erreurs métier. 150 tests.
- **2026-10-27** — Étape 5 : éditeur, livré d'un bloc. Réécriture fidèle
  (D26, `ecrivain.py`), identifiants automatiques (D27, `edition.py`),
  annulation globale par instantanés (D28, `annulation.py`) ; diagnostics
  du validateur rattachés à un élément (`erreurs.Cible`) pour rester
  valables pendant l'édition ; `gui/` passe de visualiseur à éditeur.
  186 tests. Prochaine étape envisagée : rendu Word (`pack.py`,
  `rendu_docx.py`) à partir du modèle d'entreprise.
- **2026-10-27** — Onglets (D29) : la logique d'un document passe de
  `fenetre_principale.py` à `onglet_document.py` ; la fenêtre gère les
  onglets. Tests de l'interface adaptés, tests des onglets ajoutés.
  191 tests.
- **2026-10-27** — Étape 6 : sortie Word et packs (D30–D34). `config.py`
  (`mogen.toml`), `pack.py` (`structure.yaml`, export / import),
  `rendu_docx.py` (deux passes docxtpl + python-docx, vérification du
  modèle), pack `packs/exemple/` et son générateur `outils/creer_pack_exemple.py`,
  commandes `generer` et `pack …`, Ctrl+G dans l'éditeur. 234 tests.
  Prochaine étape : conversion PDF (Word COM, LibreOffice en secours) et
  adaptation du modèle d'entreprise.
- **2026-10-27** — Étape 7 : pack choisi par document (D35, complète D32).
  Clé `pack:` (modèle, lecteur, écrivain), `CataloguePacks` et
  `verifier_fichier_avec_pack` (`pack.py`), CLI (pack du document, `--pack`
  prioritaire), éditeur (pack par onglet, choix à la création, liste
  « Pack » des métadonnées, barre d'état). 254 tests. Prochaine étape :
  conversion PDF.
- **2026-10-27** — Étape 8 : blocs en liste (D36) — clé `liste:` (modèle,
  lecteur, écrivain, validateur), rendu Word (numérotation du style de
  liste, renumérotation, encadré unique), boutons « • » / « 1. » dans
  l'éditeur. Corrigé au passage : les boutons à bascule de la carte (G, I,
  S, x², x₂) recevaient l'état coché de Qt à la place de leur style (un
  clic sur « I » appliquait l'indice). 266 tests.
- **2026-10-28** — Étape 9 : découpage de la partie opératoire par le pack
  (D37). `Groupe` et séquence `Document.operatoire` (modèle), groupes
  imbriqués `groupe:` (lecteur, écrivain), `operatoire` dans
  `structure.yaml` (niveaux, étapes hors groupe, numérotation), règles du
  validateur, opérations d'édition sur la séquence (`nouveau_groupe`,
  `decaler_etape`, `decaler_groupe`, `deplacer_element`,
  `supprimer_groupe`), titres de groupes et numéros 1.1 dans le Word,
  chapitres dans l'éditeur. Les tests existants n'utilisent plus
  `Document(etapes=…)` mais `Document(operatoire=…)`. 289 tests.
- **2026-10-28** — Correction : lancé par un `mogen.exe` (convertisseur
  .bat → .exe), l'éditeur ouvrait un onglet « mogen.exe » en erreur ; les
  arguments de lanceurs (.exe, .bat, .cmd, .com, .lnk) et les dossiers sont
  désormais écartés au démarrage (`gui.application.fichiers_a_ouvrir`).
  290 tests.
- **2026-10-28** — Étape 10 : introduction de la partie opératoire (D38),
  clé `introduction:` (modèle, lecteur, écrivain, validateur, références,
  rendu, éditeur). Corrigé : après la suppression d'un chapitre, le calcul
  des actions possibles (↑ ↓) visait le chapitre disparu et levait une
  exception (boîte « erreur interne » dans le logiciel). `lancer_tests.py`
  fait désormais échouer la série si une exception est levée dans un
  événement Qt (elles n'étaient qu'affichées). 294 tests.
- **2026-10-28** — Étape 11 : titres d'étape facultatifs (D39), option du
  document (`options:`), format `format_titre_etape_sans_titre` du pack,
  case à cocher dans les métadonnées. Une pastille vers une étape sans
  titre affiche « étape n » (et non plus l'identifiant). 300 tests.
- **2026-10-28** — Étape 12 : page d'accueil avec les 4 fichiers récents
  (D40), `gui/recents.py`, `PageAccueil` (fenêtre principale),
  `mogen_recents.json` ajouté à `.gitignore`. 308 tests.
- **2026-10-28** — Décision (pas de code) : format de fichier `.mogen`
  en archive zip (D41–D45) : un document = un fichier, Word jamais stocké
  dedans, cœur inchangé autour d'un dossier de travail, images inutilisées
  écartées, conversion unique des anciens dossiers (vérification puis
  corbeille), récupération après plantage. Git abandonné pour les
  documents. Prochaine étape : écrire l'étape 13.
- **2026-10-28** — Étape 13a : `archive.py` et `tests/test_archive.py`
  (29 tests, bibliothèque standard seulement), vérifié aussi entre deux
  processus réels (ouverture refusée pendant que l'autre tourne, travail
  récupéré après arrêt brutal). D44 et D45 précisées (tous les fichiers
  repris à la conversion, Word/PDF déplacés ; verrou de fichier du système).
  `travail/` ajouté à `.gitignore`. Pas encore branché. Prochaine étape
  (13b) : éditeur (ouvrir / nouveau / enregistrer / générer, travail
  écrit après chaque modification, récupération au démarrage, conversion à
  l'ouverture d'un dossier ou d'un `.mogen.yaml`, corbeille), ligne de
  commande (`verifier` / `generer` sur un `.mogen` : extraction dans un
  dossier temporaire, messages au nom de l'archive, Word à côté), exemples
  livrés en `.mogen`, tests existants adaptés. Le dossier `tests/` n'était
  pas dans le projet : nécessaire pour 13b.
- **2026-10-28** — Étape 13b : `.mogen` branché (D46). Éditeur : l'onglet
  reçoit une `archive.Session` (`OngletDocument(session, …)`, au lieu d'un
  chemin), copie de sécurité différée (`copier_travail`, 2 s), enregistrement
  via `Session.enregistrer` (images inutilisées écartées), surveillance par
  empreinte d'archive, `fermer()` ; fenêtre : ouverture avec session et
  récupération (Récupérer / Abandonner / Plus tard), conversion confirmée +
  corbeille (`QFile.moveToTrash`, avertissement si impossible), menu
  « Convertir un ancien document… », nouveau document `REF_titre.mogen`,
  Word à côté de l'archive, `racine_travail` (défaut `MOGen/travail`) ;
  démarrage : `nettoyer` puis `recuperer_sessions` ; `fichiers_a_ouvrir`
  accepte un dossier d'ancien document. Ligne de commande : `.mogen` extrait
  dans un dossier temporaire, `.mogen.yaml` en lecture seule. `archive.py` :
  `nommer_diagnostics`, `chemins_figures`, droits d'accès de l'archive
  conservés à l'enregistrement (`mkstemp` donnait un fichier lisible par son
  seul propriétaire). `rendu_docx.chemin_sortie_par_defaut(document,
  dossier)`. Exemples convertis en `.mogen` ; `carter.jpg` remplacé par une
  image de substitution (l'original n'était pas dans le projet). Nouveaux
  tests : `test_cli_archive.py` (8), `test_gui_archive.py` (21) ; avec
  `test_archive.py` : 58 tests, tous passés (Linux, Qt offscreen).
  **Limites** : les autres fichiers de `tests/` n'étaient pas disponibles
  (pas dans le projet) ; ceux qui ouvrent les exemples `.mogen.yaml` ou
  construisent `OngletDocument(chemin, …)` (notamment `test_gui.py`,
  `test_cli.py`) sont à adapter. `lancer_tests.py` a été réécrit
  (découverte `unittest`) : garder celui de l'utilisateur s'il est plus
  complet (il fait échouer la série sur une exception dans un événement Qt).
  Verrou Windows (`msvcrt`) et corbeille Windows non testés ici.
- **2026-10-28** — Anciens tests adaptés au format `.mogen` (aucun
  changement du logiciel). Nouveau `tests/exemples_mogen.py` (voir §4,
  conventions des tests) ; `test_lecteur`, `test_ecrivain`,
  `test_validateur`, `test_localisation`, `test_rendu_docx` lisent le
  `document.yaml` extrait des exemples ; `test_cli` et `test_catalogue`
  (ligne de commande) passent par les archives ; `test_gui`, `test_groupes`,
  `test_listes`, `test_recents`, `test_titres_facultatifs` ouvrent des copies
  des archives avec `ContexteFenetre`. `lancer_tests.py` fusionné (version
  de l'étape 13b + échec sur exception dans un événement Qt) et complété par
  le filet « aucune boîte modale » : la série restait figée sur
  `test_gui.TestFenetre.test_exemple_correct` (boîte « Convertir ? »
  invisible). 366 tests, tous passés (Linux, Qt offscreen) ; exemples, packs
  et code du logiciel vérifiés inchangés après la série. Sous Windows :
  un seul échec, corrigé (`texte_archive` ramène les fins de ligne à « \n » :
  un nouveau document est écrit en « \r\n » sous Windows, D26) ; vérifié ici
  en simulant les fins de ligne de Windows.
- **2026-10-28** — Gestion documentaire : décisions de l'auteur (D47–D50) :
  bibliothèque = dossier + index tenu par MOGen, pas de partage réseau ;
  références au format imposé (préfixe 1–9 majuscules + numéro),
  incrémentation automatique en option ; révisions diffusées figées ;
  références entre documents rendues par la seule référence du document.
  Découpage : 14 bibliothèque, 15 références, 16 diffusion, 17 références
  entre documents.
- **2026-10-28** — Étape 14 : bibliothèque des documents (D47). Nouveaux
  modules `bibliotheque.py` (index, actualisation, recherche) et
  `gui/panneau_bibliotheque.py` (volet « Bibliothèque ») ; `config.py`
  (`[bibliotheque] dossier`, `Configuration.dossier_bibliotheque`,
  `_texte(…, nom_section)`) ; `cli.py` (`bibliotheque lister / actualiser`) ;
  `gui/application.py` (`charger_bibliotheque`) ; `gui/fenetre_principale.py`
  (volet, action Ctrl+Maj+B, bouton de l'accueil, `_indexer` à l'ouverture
  et à l'enregistrement, dossier proposé par « Ouvrir » et « Nouveau ») ;
  `gui/onglet_document.py` (signal `enregistre`) ; `mogen.toml` (section
  `[bibliotheque]` en commentaire). Nouveaux tests : `test_bibliotheque.py`
  (30), `test_gui_bibliotheque.py` (16). **Limite** : faute des autres
  fichiers de tests dans cette session, seuls ces 46 tests et
  `test_gui_archive.py` ont été lancés ici (Linux, Qt offscreen), tous
  passés ; série complète à lancer sous Windows (412 tests attendus).
- **2026-10-29** — Étape 15 : références de document (D48), détails choisis
  par l'auteur : pas de séparateur, 3 chiffres (zéros devant), compteur par
  préfixe, option dans la bibliothèque, hors format = avertissement, doublon =
  enregistrement refusé en nommant le document. `bibliotheque.py` (format,
  `controler_reference`, `reference_en_double`, options et numérotation,
  `_ecrire_json` commun à l'index et aux options) ; `gui/onglet_document.py`
  (paramètre `bibliotheque`, diagnostics, refus d'enregistrer) ;
  `gui/fenetre_principale.py` (bibliothèque passée aux onglets, « Nouveau
  document » : préfixe seul numéroté, doublon refusé) ;
  `gui/panneau_bibliotheque.py` (bouton « Options… »,
  `DialogueOptionsBibliotheque`) ; `cli.py` (contrôle dans `verifier` /
  `generer`, `bibliotheque numerotation`). Nouveau test :
  `test_references.py` (29). Lancés ici (Linux, Qt offscreen) :
  `test_references`, `test_bibliotheque`, `test_gui_bibliotheque`,
  `test_gui_archive`, `test_recents` — 103 tests, tous passés ; série complète
  à lancer sous Windows (441 tests attendus).
- **2026-10-29** — **Version 0.2.0** (D51 : règle de numérotation, conditions
  du passage en 1.0.0) ; `mogen/__init__.py` : numéro et en-tête mis à jour
  (l'en-tête décrivait encore l'étape 1). Informations de l'auteur : l'étape 14
  a été testée sous Windows ; le pack de l'entreprise (modèle Word et
  structure) est terminé — il n'est pas dans le projet Claude.
- **2026-10-29** — Étape 16 : **conversion PDF** (D52), **diffusion des
  révisions** (D49 précisée), **bibliothèque sur la page d'accueil** (D53).
  Choix de l'auteur : Word par PowerShell (LibreOffice en réglage), dossier de
  diffusion dans `mogen.toml`, diffusion refusée sans visas, révision
  suivante proposée à la première modification. Nouveaux modules
  `conversion_pdf.py` et `diffusion.py` ; `config.py` (sections
  `[conversion_pdf]`, `[diffusion]`) ; `mogen.toml` (sections en commentaire) ;
  `cli.py` (`generer --pdf`, `diffuser`) ; `gui/fenetre_principale.py`
  (accueil avec la bibliothèque, Générer le PDF, Diffuser la révision,
  « Nouveau document… » de la bibliothèque, préparation commune
  `_document_pret`) ; `gui/panneau_bibliotheque.py` (filtre par préfixe, tri
  numérique des références, bouton « Nouveau document… ») ;
  `gui/onglet_document.py` (révision diffusée → révision suivante) ;
  `gui/application.py` (`charger_reglages`). Tests : nouveau
  `test_pdf_diffusion.py` (41) ; `test_gui_bibliotheque.py` (le bouton
  « Bibliothèque… » de l'accueil n'existe plus : Fichier › Bibliothèque) ;
  `test_references.py` et `test_gui_bibliotheque.py` : `exec` des boîtes
  remplacé par une fonction simple (`autospec=True` ne transmet plus la
  boîte avec PySide6 6.12). **Version 0.3.0** (D51). Lancés ici (Linux, Qt
  offscreen, LibreOffice réel) : `test_pdf_diffusion`, `test_references`,
  `test_bibliotheque`, `test_gui_bibliotheque`, `test_gui_archive`,
  `test_recents` — 144 tests, tous passés ; série complète à lancer sous
  Windows (482 tests attendus ; le test LibreOffice réel est ignoré si
  `soffice` n'est pas dans le PATH). **Le moteur Word n'a pas pu être
  essayé** : premier essai réel à faire par l'auteur (§11).
- **2026-10-29** — Journal sorti d'`ARCHITECTURE.md` dans ce fichier.
  Étape 16 testée par l'auteur sous Windows : série complète passée.
- **2026-10-29** — Étape 17 : **références entre documents** (D50 précisée).
  Choix de l'auteur : la référence vise le document entier (`[[doc:DOC012]]`,
  ni étape ni indice), mise en forme propre aux références, document cité
  introuvable = avertissement, aide à la recherche d'un document par son
  titre. `balisage.py` (`[[doc:REF]]`, ancienne forme `#x` lue et réécrite) ;
  `modele.py` (docstring de `Reference`) ; `validateur.py`
  (`blocs_par_element`, avertissement pour l'ancienne forme) ;
  `bibliotheque.py` (`controler_references_documents`) ; `pack.py`
  (`rendu.style_reference_document`) ; `rendu_docx.py`
  (`trouver_style_caractere`, référence écrite seule avec le style,
  avertissement de `verifier_modele` si le style manque) ;
  `gui/panneaux.py` (bouton « → Document… », `DialogueReferenceDocument`,
  `inserer_reference_document`, libellé des pastilles avec le titre) ;
  `gui/conversion_texte.py` (infobulle) ; `gui/onglet_document.py`
  (diagnostics) ; `cli.py` (contrôle dans `verifier` / `generer`, aperçu
  `--detail`) ; pack exemple : style de caractère `MOGen Référence`
  (`outils/creer_pack_exemple.py`, `modele.docx` régénéré — seul
  `styles.xml` change) et clé dans `structure.yaml`. Tests : nouveau
  `test_references_documents.py` (14) ; `test_balisage`, `test_validateur`,
  `test_gui` adaptés (3 tests de l'ancien comportement, 2 tests ajoutés pour
  l'ancienne forme). **Version 0.4.0** (D51). Travail fait sur la copie
  complète envoyée par l'auteur : série complète lancée ici (Linux, Qt
  offscreen) — 498 tests, tous passés.
- **2026-10-29 → 2026-11-02** — Discussion (pas de code) : OnlyOffice à la
  place de LibreOffice. L'éditeur OnlyOffice n'a pas de conversion en ligne
  de commande documentée ; **Document Builder** le permet, mais sa **version
  gratuite ajoute un filigrane** (documentation d'ONLYOFFICE, page
  « Installing ») ; compiler soi-même le code AGPL écarté (gros chantier,
  version 2019 trop ancienne, filigrane peut-être dans le code). L'auteur a
  quand même téléchargé Document Builder (`MOGen\outils\Doc builder`) pour
  l'essayer. Piste gardée en réserve : sommaire recalculé par LibreOffice
  piloté par son API (UNO).
- **2026-11-02** — Étape 18 : **préférences** (D55), **moteur PDF Document
  Builder à l'essai** (D54), **mode sombre** (D56), demandés par l'auteur
  (« onglet préférences » pour choisir le moteur, réglages utiles, mode
  sombre). Choix faits par Claude, à valider par l'auteur : un seul fichier de
  réglages (`mogen.toml`, écrit ligne à ligne, sans `tomlkit`), boîte
  Fichier › Préférences… (Ctrl+,) à trois onglets plutôt qu'un onglet du
  document, réglages proposés = ceux de `mogen.toml` (moteur, programmes,
  délai, pack par défaut, bibliothèque, diffusion) + thème et taille du
  texte, bouton « Tester la conversion ». `config.py` (clé `docbuilder`,
  section `[interface]`, `modifier_configuration`, `remplacer_reglage`,
  `valeur_toml`, `chemin_pour_configuration`, analyse commune
  `_configuration_depuis_texte`) ; `conversion_pdf.py`
  (`ConvertisseurDocBuilder`, `SCRIPT_DOCBUILDER`, `script_docbuilder`,
  `trouver_docbuilder`, `NOMS_MOTEURS`, `_lancer(…, dossier_courant)`) ;
  nouveaux `gui/dialogue_preferences.py` et `gui/apparence.py` ;
  `gui/fenetre_principale.py` (action et menu Préférences,
  `ouvrir_preferences`, `appliquer_configuration`, À propos) ;
  `gui/application.py` (apparence appliquée avant la fenêtre) ;
  `mogen.toml` (modèles `docbuilder`, `[interface]`, mention des
  préférences) ; `.gitignore` (`outils/Doc builder/`) ; `mogen/__init__.py`
  et `gui/__init__.py` (en-têtes). Nouveau test : `test_preferences.py` (35,
  dont 1 qui nécessite tout l'éditeur). **Version 0.5.0** (D51). Lancés ici
  (Linux, Qt offscreen, copie partielle de MOGen : seuls les modules
  touchés) : `test_preferences` — 34 tests passés, le test de la fenêtre
  ignoré faute des autres modules ; Word d'essai converti par un vrai
  LibreOffice (sommaire non recalculé, comme attendu) ; boîte des
  préférences vérifiée à l'écran en thème sombre. **Non essayé** :
  Document Builder réel (simulé), série complète (à lancer sous Windows :
  533 tests attendus), mode sombre dans l'éditeur.
- **2026-11-02** — Étape 19, partie 1 (cœur) : **types de document d'un
  pack** (D57), demandés par l'auteur pour ajouter « procédure » et « plan de
  contrôle » à son pack `standard_entreprise`. Choix de l'auteur : option « A » (une
  charte, plusieurs structures), fichiers **complets** à la racine du pack
  (`structure-<nom>.yaml`), tâche de procédure = titre + texte, plan de
  contrôle = contrôles en chapitres comme un mode opératoire, élément
  nommé « Contrôle ». `structure.py` (`libelle`, `nom_element`) ; `pack.py`
  (`fichiers_structure`, `TypeDocument`, `TypeInconnu`, `Pack.types` et
  `pour_document`, clés `libelle` et `operatoire.element`, cache du
  catalogue sur tous les fichiers de structure, `verifier_pack` par type) ;
  `rendu_docx.py` (champ `{{ libelle_type }}`) ; `validateur.py`
  (avertissement de type reformulé : il ne concerne plus que les packs à un
  seul type) ; `gui/onglet_document.py` (type inconnu : erreur, règles du
  type par défaut ; changement de pack : type gardé s'il est prévu) ;
  `cli.py` (`pack verifier` liste les types d'un pack qui en a plusieurs).
  Nouveau test : `test_types_documents.py` (32). Série complète lancée ici
  (Linux, Qt offscreen, archive 0.5.0 complète) : **565 tests passés**.
  Pack de l'auteur préparé à part (non versionné ici) : `libelle` et
  `element` ajoutés à `structure.yaml`, `structure-procedure.yaml`,
  `structure-plan-controle.yaml`, « MODE OPÉRATOIRE » de la page de garde
  remplacé par `{{ libelle_type }}` ; `pack verifier` sans problème ; un
  document d'essai de chaque type généré et converti en PDF (LibreOffice)
  pour contrôle visuel. Reste : éditeur (listes « Type », nom des
  éléments), sommaire du plan de contrôle (décision attendue). Version
  inchangée (0.5.0) jusqu'à la fin de l'étape.
- **2026-11-03** — Étape 20, partie 1 : **figures** (D58), demandée par
  l'auteur (« améliorer la partie figure »). Choix de l'auteur : plusieurs figures
  par étape, disposition « dessous » par défaut **modifiable pour chaque
  étape**, **une légende par image**, coller / glisser des images ;
  découpage en 3 parties (1 : plusieurs figures + coller / glisser ; 2 :
  rotation et recadrage ; 3 : annotations — cercle, rectangle, traits,
  flèches, texte, couleur et épaisseur) ; retouches et annotations **non
  destructives** (option A : image d'origine intacte, description dans le
  YAML, rendu par Pillow), **couleur libre avec palette pré-enregistrée**,
  **police des annotations dans le pack**. Partie 1 : `modele.py`
  (`Etape.figures`, `Etape.disposition_figures`, `Figure.source`,
  `DISPOSITIONS_FIGURES`) ; `lecteur.py` (`figures:`, ancienne `figure:`,
  `disposition_figures:`) ; `ecrivain.py` (`figure:` gardée tant qu'il n'y a
  que cette figure, passage à `figures:` sinon) ; `validateur.py`
  (`_controler_figures`, messages « la figure 2 de… ») ; `pack.py`
  (`rendu.figure.par_rangee`, `_entier`, `DispositionFigure` repris de
  `modele`) ; `rendu_docx.py` (rangées centrées, même hauteur, colonne de
  droite empilée, disposition de l'étape) ; `edition.py`
  (`enregistrer_image_collee`, `ajouter_figures`, `changer_image_figure`,
  `retirer_figure` ; `definir_figure` retirée) ; `archive.py`
  (`chemins_figures`) ; `cli.py` (`--detail`) ; `gui/localisation.py` ;
  `gui/panneaux.py` (`PanneauFigures`, `CarteFigure` à la place de
  `PanneauFigure`) ; `gui/onglet_document.py` (`focaliser_derniere_figure`) ;
  `packs/exemple/structure.yaml` (`par_rangee: 2`, commentaires). Tests :
  nouveau `test_figures.py` (29) ; `test_lecteur`, `test_ecrivain`,
  `test_gui_archive` adaptés (attribut `figure` → `figures`). **Version
  0.6.0** (D51). Série complète lancée ici (Linux, Qt offscreen, archive
  0.6.0 de l'auteur) : **594 tests passés**. Contrôle visuel : Word converti en
  PDF par LibreOffice (rangée de deux figures à même hauteur, troisième
  centrée seule, étape en disposition « côté » à deux figures empilées,
  légendes 1 à 6) ; capture du panneau « Figures » de l'éditeur. Non essayé
  ici : glisser-déposer réel depuis l'Explorateur Windows et collage d'une
  capture Windows (testés par simulation du presse-papiers) ; pack de
  l'entreprise (ajouter `par_rangee` est facultatif, défaut 2).
- **2026-11-03** — Correctif des tests, **version 0.6.1** (numéro demandé
  par l'auteur : son archive s'appelait déjà 0.6.0, la livraison précédente
  aurait dû prendre le numéro au-dessus). Série lancée par l'auteur sous
  Windows sur la 0.6.0 : **11 échecs, aucun lié aux figures**. 10 venaient
  des tests de la ligne de commande (`test_cli`, `test_cli_archive`) et de
  `test_pack.test_fichier_livre`, qui lisaient le vrai `mogen.toml` : chez
  l'auteur, il désigne son pack `standard_entreprise` (sections Objet et Documents de
  référence obligatoires, chapitres obligatoires), pour lequel les exemples
  ne sont pas écrits. 1 venait de `test_preferences.test_chemins_echappes`,
  qui attendait un chemin Linux (« /tmp/… », devenu « D:/tmp/… » sous
  Windows ; le code était juste). Corrections, tests seulement :
  `exemples_mogen.configuration_de_test` et `lancer_cli` (pack `exemple`
  par défaut, sauf remplacement fait par le test lui-même) utilisés par
  `test_cli.executer` et `test_cli_archive.lancer` ; `test_fichier_livre`
  remplacé par `test_fichier_du_poste` (mogen.toml valide, pack par défaut
  installé, quel qu'il soit) ; chemin attendu calculé par `Path.resolve()`.
  Vérifié ici : copie de MOGen avec un pack par défaut plus exigeant
  (section obligatoire ajoutée) désigné dans `mogen.toml` : anciens tests
  9 échecs, nouveaux tests **594 passés**. Livraison sans `mogen.toml` ni
  `mogen_recents.json` (réglages du poste, à ne pas écraser).
- **2026-11-03** — Étape 20, partie 2 : **rotation et recadrage des
  figures** (D59), **version 0.6.2**. Choix de l'auteur : quarts de tour,
  orientation EXIF ignorée, recadrage libre ou à proportions imposées
  (4:3, 3:4, 16:9, carré), réduction des photos lourdes au rendu (200 dpi à
  la taille imprimée, original intact). `modele.py` (`Figure.rotation`,
  `Figure.recadrage`, `ROTATIONS_FIGURE`) ; `lecteur.py`
  (`_lire_rotation`, `_lire_recadrage`) ; `ecrivain.py` (clés écrites si
  utiles, recadrage sur une ligne à 4 décimales, valeur refusée conservée) ;
  `edition.py` (`tourner_recadrage`, `tourner_figure` ; `changer_image_figure`
  remet les retouches à zéro) ; nouveau `images.py` (Pillow : `dimensions`,
  `preparer_pour_word`, `ImageIllisible`) ; `rendu_docx.py` (dimensions et
  image insérée par `images`, dossier temporaire des images ; lecture des
  dimensions par Pillow au lieu de python-docx) ; `pack.py`
  (`rendu.figure.resolution`) ; nouveau `gui/retouche.py`
  (`DialogueRetouche`, `ZoneRecadrage`, `charger_image`, `image_retouchee`) ;
  `gui/panneaux.py` (bouton « Retoucher… », miniature retouchée) ;
  `requirements.txt` (`Pillow>=10.0`) ; `packs/exemple/structure.yaml`
  (`resolution: 200`). Nouveau test : `test_retouche.py` (23). Série
  complète lancée ici (Linux, Qt offscreen) : **617 tests passés**.
  Contrôle visuel de la fenêtre de retouche (photo tournée, rectangle et
  poignées). À faire par l'auteur : relancer `installer_dependances.bat`
  (Pillow), puis `tests.bat`.
- **2026-11-03** — Étape 20, partie 3 : **annotations des figures** (D60),
  et **liste « Type » des métadonnées** (D61), **version 0.6.3** ; étape 20
  terminée. Choix de l'auteur : palette dans le pack (couleur libre en plus),
  épaisseurs et tailles relatives à l'image (« l'image que je vois dans
  MOGen doit être celle du Word et du PDF »), annotations qui suivent les
  retouches, même fenêtre que la retouche. Liste « Type » : demandée par
  l'auteur, elle existait dans une version de travail mais pas dans l'archive
  0.6.0 reçue. `modele.py` (`Annotation`, `POINTS_PAR_FORME`, valeurs par
  défaut, `MOTIF_COULEUR`, `Figure.annotations`) ; `lecteur.py`
  (`_lire_annotations`, `_annotation`) ; `ecrivain.py` (`_annotations`,
  `_annotation`, annotations non lues conservées) ; nouveau `annotation.py`
  (géométrie commune) ; `images.py` (`dessiner_annotations` suréchantillonné,
  `charger_police`, `PoliceManquante`, agrandissement d'une image annotée trop
  petite) ; `rendu_docx.py` (annotations et police transmises) ; `pack.py`
  (`palette`, `police`, `PALETTE_PAR_DEFAUT`, `chemin_police`, police vérifiée
  au chargement) ; `edition.py` (copie et changement d'image) ;
  `gui/retouche.py` (`ZoneFigure`, outils, `dessiner_primitives`,
  `famille_police` avec graisse et style du fichier, fenêtre « Retoucher et
  annoter ») ; `gui/panneaux.py` (miniature annotée, palette et police du
  pack transmises, liste « Type ») ; `gui/onglet_document.py`
  (`types_document`, `types_de`) ; `gui/fenetre_principale.py` (« Nouveau
  document » : liste « Type ») ; pack exemple (`palette`, `police`,
  `polices/DejaVuSans-Bold.ttf` et sa licence). Tests : nouveau
  `test_annotations.py` (27, dont la comparaison pixel à pixel aperçu Qt /
  image du Word) ; `test_types_documents.py` (+3, listes « Type ») ;
  `test_retouche.py`, `test_pack.py`, `test_cli.py` adaptés (résultat de la
  fenêtre à trois éléments ; pack exemple avec dossier `polices/`). Deux
  défauts trouvés par les tests et corrigés avant livraison : dernière
  position de la souris ignorée au relâchement ; texte de l'aperçu en
  graisse normale (Qt prenait la famille, pas le fichier gras). Série
  complète ici : **647 tests passés**. À faire par l'auteur : ajouter
  `police:` (et la police) au pack de l'entreprise pour le texte des
  annotations ; `tests.bat`.
- **2026-11-03** — **Fond des textes d'annotation** et **nom des éléments
  selon le type** (D62), **version 0.6.4**, demandés par l'auteur. Fond :
  `modele.Annotation.fond`, `FOND_TEXTE_ANNOTATION` (blanc) ; lecteur et
  écrivain (clé `fond`) ; `annotation.primitives(…, mesurer)` (primitive
  « fond ») ; `images.mesureur`, fond dessiné par Pillow ;
  `gui/retouche.py` (`mesureur_police`, case « Fond » et couleur, fond du
  texte choisi). Noms d'éléments : `structure.py` (`element_pluriel`,
  `element_minuscule`) ; `pack.py` (formats par défaut selon l'élément ;
  **défaut corrigé** : nom de l'élément écrasé pour un type à chapitres) ;
  `gui/onglet_document.py` (arbre, suppression, barre d'état,
  `titre_nouvel_element`) ; `gui/localisation.py` ; `gui/panneaux.py`
  (panneau, pastilles, menu « → Tâche ») ; `gui/fenetre_principale.py`
  (« + Tâche »). Tests : `test_annotations.py` (+3), `test_types_documents.py`
  (+2) ; `test_gui.py`, `test_groupes.py` adaptés (arbre « Étape 1.1 ·
  Titre »). Série complète ici : **652 tests passés** ; comparaison aperçu /
  Word avec fond : identiques.
- **2026-11-03** — **Filigrane « BROUILLON »** (D63), **version 0.6.5**,
  demandé par l'auteur avant le passage en 1.0.0 (qui attend la série complète
  et un essai réel sous Windows). Choix de l'auteur : filigrane seul ; pas de
  mention pour une révision déjà diffusée. `rendu_docx.py`
  (`ajouter_filigrane`, `XML_FILIGRANE`, `TEXTE_BROUILLON`,
  `generer_docx(…, brouillon)`) ; `diffusion.py` (`est_brouillon` ;
  diffusion sans filigrane) ; `conversion_pdf.generer_pdf(…, brouillon)` ;
  `gui/fenetre_principale.py` (Générer le Word / le PDF, barre d'état) ;
  `cli.py` (`_est_brouillon`, message). Nouveau test : `test_brouillon.py`
  (7). Contrôle visuel : Word du pack exemple converti en PDF par
  LibreOffice, filigrane sur les trois pages (page de garde comprise). Série
  complète ici : **659 tests passés**.
- **2026-11-03** — **1.0.0** : archive validée par l'auteur sous Windows (numéro
  donné par lui ; le code affichait encore 0.6.5).
- **2026-11-03** — **Étape 21, partie 1 : documents existants hors MOGen**
  (D65) et **nouveau format de référence** (D64), **version 1.1.0**. Choix de
  l'auteur : outil qui palpe un ou des dossiers (poste ou serveur) réglés dans
  les préférences (`mogen.toml`) ; référence et titre lus dans le nom
  `Titre - REF.ext` / `Titre -REF.ext` ; fiche « épouvantail » dans la
  bibliothèque (référence, titre, indice facultatif à la main) ; rien pour une
  référence déjà dans MOGen ; indice et titre corrigé gardés au réimport ;
  origine disparue = fiche gardée avec avertissement ; épouvantail supprimé
  au remplacement par un `.mogen` (partie 2). Format de référence fixé :
  2 à 4 majuscules + 2 ou 3 chiffres ; PRO12 =
  PRO012 ; numérotation automatique toujours sur 3 chiffres, 999 au plus.
  Nouveau module `existants.py` ; `bibliotheque.py` (format, `cle_reference`,
  `numeros_epuises`, `Fiche.nature` / `avertissement`, `.mogenref` indexés,
  `relire`, `decrire_fiche`) ; `config.py` (`dossiers_existants`, valeurs en
  liste, liste sur plusieurs lignes remplacée en entier) ; `cli.py`
  (`bibliotheque importer`, `[existant]` dans `lister`, préfixe épuisé) ;
  `gui/panneau_bibliotheque.py` (« Importer… », lignes en italique,
  double-clic = fichier d'origine, menu du clic droit,
  `DialogueFicheExistant`) ; `gui/dialogue_preferences.py` (`ListeDossiers`) ;
  `gui/fenetre_principale.py` (dossiers appliqués tout de suite, préfixe
  épuisé, message de doublon) ; `gui/onglet_document.py`
  (`TEXTE_DOUBLON_EXISTANT`) ; `gui/application.py` ; `mogen.toml` (modèle
  en commentaire). Tests : nouveaux `test_existants.py` (25) et
  `test_gui_existants.py` (10) ; `test_references.py` (format D64, +3) ;
  `test_pdf_diffusion.py` (tri PRO99 / PRO100). Série complète ici : **698
  tests passés**. Contrôle visuel du volet et des préférences (captures Qt
  sans affichage). À faire : partie 2 (remplacement de l'épouvantail à la
  création du document MOGen) ; essai réel par l'auteur sur un vrai dossier du
  serveur.
- **2026-11-04** — **Couleur du texte des blocs** et **palette commune
  élargie** (D66), **version 1.2.0**, demandées par l'auteur (mettre en
  évidence des éléments, identité de couleur dans tout le document, même
  palette que les images). Choix de l'auteur : code #RRGGBB dans le document,
  palette du pack + couleur libre, couleur du texte seule (pas de
  surlignage). `modele.Segment.couleur` ; `balisage.py` (règle 8,
  `{#RRGGBB}…{/}`, « { » échappable, réécriture et fusion avec la couleur) ;
  `rendu_docx.py` (couleur du run) ; `pack.py` (`rendu.palette`,
  `ParametresRendu.palette`, `PALETTE_PAR_DEFAUT` à 22 couleurs,
  `TAILLE_MAX_PALETTE` = 32, ancienne place lue) ; `gui/conversion_texte.py`
  (`couleur_du_format`, couleur dans les formats) ; `gui/panneaux.py`
  (bouton « A », `EditeurBloc.appliquer_couleur`, collage interne) ;
  `cli.py` (`--detail`) ; pack exemple (palette commentée au niveau
  `rendu:`). Tests : nouveau `test_couleurs.py` (14, dont aller-retour
  aléatoire du balisage avec couleurs) ; `test_gui.py` (couleur gardée à
  la lecture) et `test_annotations.py` (palette déplacée) adaptés. Travail fait dans un autre fil sur la base 0.6.5, puis reporté sur la
  1.1.0 de l'auteur par différence de fichiers (aucun conflit ; seul `cli.py`
  touché des deux côtés, à des endroits différents). Série complète sur la
  fusion : **712 tests passés**. Contrôle visuel : éditeur, menu de
  la palette, Word converti en PDF.
- **2026-11-04** — **Version 1.2.0** confirmée avec l'auteur : sa 1.1.0
  (fil de discussion parallèle : 1.0.0, étape 21 partie 1 — documents
  existants D65, format de référence D64) + la couleur du texte des blocs
  faite dans ce fil sur la base 0.6.5 (renumérotée **D66**, le numéro D64
  étant pris par le format de référence). Fusion par différence de fichiers
  depuis l'état 0.6.5 commun ; aucun conflit. Règle notée dans D51 :
  toujours repartir de la dernière archive de l'auteur.
- **2026-11-04** — **Liste des documents de référence** (D67), **version
  1.3.0**, demandée par l'auteur. Choix de l'auteur : bouton qui insère /
  actualise le bloc, ligne « référence — titre », deux colonnes dans le
  Word, clé de section dans le pack (`references: true`). Nouveau module
  `liste_references.py` ; `structure.py` (`DefinitionSection.references`,
  section `documents-reference` dans `STRUCTURE_PAR_DEFAUT`) ; `pack.py`
  (clé `references`) ; `modele.py` (`Bloc.genere`, `BLOCS_GENERES`) ;
  `lecteur.py` / `ecrivain.py` (clé `genere`) ; `validateur.py`
  (`_controler_listes_references`) ; `rendu_docx.py` (`_bloc_deux_colonnes`) ;
  `gui/panneaux.py` (bouton de la section, repère sur la carte) ; pack
  exemple (section marquée). Tests : nouveau `test_liste_references.py`
  (11) ; `test_edition.py`, `test_structure.py` (section par défaut en
  plus). Série complète ici : **723 tests passés**. Contrôle visuel :
  éditeur (bouton, bloc) et Word converti en PDF (deux colonnes).
- **2026-11-04** — **Schémas blocs, partie 1** (D68), **version 1.4.0**,
  demandés par l'auteur. Choix de l'auteur : éditeur graphique propre à MOGen ;
  le schéma est un **bloc** (étape, introduction de la partie opératoire,
  introduction d'un chapitre) ; rectangle, rectangle arrondi, losange,
  cercle, texte libre, flèches accrochées ; PNG haute résolution ; schéma
  propre au document, bibliothèque de schémas prévue plus tard. Nouveaux
  modules `schema.py` (géométrie commune : bords des formes par
  dichotomie, flèches, coupure du texte à échelle fixe, cadre, primitives)
  et `gui/schema_bloc.py` (fenêtre de dessin, annuler / rétablir propres à
  la fenêtre) ; `modele.py` (`Schema`, `ElementSchema`, `LiaisonSchema`,
  `Bloc.schema`, `TYPE_BLOC_SCHEMA`) ; `lecteur.py` / `ecrivain.py` (clé
  `schema:`, éléments non lus conservés, couleur par défaut non écrite) ;
  `validateur.py` (`_controler_schema`) ; `pack.py` (type « schema »
  réservé) ; `edition.py` (`nouveau_bloc_schema`, copie détachée) ;
  `annotation.py` (`Primitive.rayon`) ; `images.py` (dessin Pillow commun
  `dessiner_primitives`, sorti de `dessiner_annotations` sans changement de
  comportement ; `image_schema`, `preparer_schema_pour_word`) ;
  `rendu_docx.py` (`_schema`, légende commune `_legende`,
  `dimensions_zone_texte` sortie de la classe, `largeur_texte_mm`) ;
  `gui/retouche.py` (nouvelles formes dans `dessiner_primitives`) ;
  `gui/panneaux.py` (`CarteSchema`, bouton « + Schéma ») ; `cli.py`
  (`--detail`). Fichier `mogen/cli.py.orig` (copie de travail oubliée dans
  l'archive 1.3.0) retiré. Tests : nouveau `test_schemas.py` (37, dont
  aperçu de l'éditeur = image du Word, écart moyen < 4/255). Série complète
  ici : **760 tests passés**. Contrôle visuel : fenêtre de dessin, carte du
  bloc, Word converti en PDF (filigrane visible à travers le schéma).
- **2026-11-04** — **Schémas blocs : éditeur à la largeur de la page**
  (ajustement de D68), **version 1.4.1**, demandé par l'auteur (cadrage
  difficile à visualiser ; ne dérouler que de haut en bas, largeur de page
  indiquée et fixe, pour centrer ou placer les éléments sur la page).
  `schema.py` (`cadre_page`, `taille_naturelle(…, largeur_page)`) ;
  `images.py` (`image_schema` et `preparer_schema_pour_word` reçoivent la
  largeur de page) ; `rendu_docx.py` (`_schema` : image sur toute la largeur
  de la zone de texte) ; `gui/schema_bloc.py` (bande de la page, axe
  central, échelle ajustée à la largeur de la fenêtre, zoom retiré,
  défilement vertical seul, éléments bornés à la page, « Centrer » et
  « Centrer le schéma », outils sur deux rangées, `image_schema_qt(…,
  largeur_page)`) ; `gui/panneaux.py` (aperçu de la carte sur la largeur de
  la page, mention de débordement). Tests : `test_schemas.py` (+4 : cadre
  sur la page, largeur de la zone, éléments bornés, centrage ; taille de
  l'image du Word adaptée). Série complète ici : **764 tests passés**.
  Contrôle visuel : fenêtre à 900 px, Word converti en PDF.
- **2026-11-04** — **Refonte des exemples livrés** (D69), **version 1.4.2**,
  demandée par l'auteur (« deux documents qui donnent un aperçu de toutes les
  fonctionnalités », références EXP001, EXP002, EXP099 vitrine du validateur,
  tests gardés mais déplacés, pack exemple modifiable, image `carter.jpg`
  gardée). Nouveaux exemples : `EXP001_remplacement-du-joint-de-carter.mogen`
  (mode opératoire), `EXP002_consignation-des-machines.mogen` (procédure),
  `EXP099_vitrine-du-validateur.mogen` (50 erreurs, 9 avertissements, une
  faute par contrôle, chacune commentée). Pack `exemple` : chapitres dans
  `structure.yaml` (étapes hors chapitre permises, numérotation continue,
  étapes en Titre 3), nouveau `structure-procedure.yaml`, modèle Word
  régénéré (`{{ libelle_type }}` en capitales sur la page de garde, style
  Titre 3 ; `outils/creer_pack_exemple.py`). Tests : anciens exemples
  `PRO-012` / `PRO-099` et copie figée de l'ancien pack déplacés dans
  `tests/donnees/` (`exemples_mogen.DOSSIER_PACKS_TEST`, constantes
  redirigées dans 21 fichiers de tests, aucun test modifié sur le fond) ;
  nouveau `test_exemples.py` (14). **Deux défauts trouvés en écrivant les
  exemples, corrigés** : (1) `modele.Bloc.lignes` perdait la couleur (D66)
  des textes d'un bloc en liste : couleur absente du Word
  (`test_couleurs.test_couleur_dans_une_liste`) ; (2) une date de forme
  AAAA-MM-JJ inexistante (« 2026-13-45 ») faisait planter la lecture
  (`ValueError` brute de ruamel.yaml, traceback / « erreur interne ») :
  `lecteur._ConstructeurTolerant` la lit comme texte (`DateInexistante`,
  réécrite sans guillemets, D26), signalée « date illisible »
  (`test_lecteur`, +2). Deux libellés corrigés : « identifiant d'étape »
  (au lieu de « de étape »), « l'élément 1 du schéma du bloc 2 » (au lieu de
  « de le bloc », `lecteur._complement`). Série complète ici : **781 tests
  passés**. Contrôle visuel : Word des deux vitrines converti en PDF
  (LibreOffice), éditeur avec EXP001 ouvert.
- **2026-11-05** — **Identité visuelle de l'éditeur, partie 1** (D70),
  **version 1.5.0**, demandée par l'auteur (« embellir le logiciel »). Pistes
  proposées : base visuelle, icônes, accueil, arbre, panneau proche du Word,
  diagnostics ; l'auteur retient tout sauf le panneau proche du Word (« le
  panneau d'édition doit rester clair et structuré ») et demande une
  identité de couleur propre à MOGen (la charte d'origine était celle de
  son entreprise). Prototype jetable appliqué à sa 1.4.2 (captures en clair
  et en sombre de trois couleurs) : l'auteur choisit la **sarcelle #0E7C86**,
  **Fusion dans les deux thèmes**, icônes **Lucide**. Fait : `apparence.py`
  réécrit autour de `Teintes` (palette et feuille de style déduites,
  `style_de_base`, `marquer_principal`, `image_pour_style` pour la croix des
  onglets) ; nouveau `gui/icones.py` (moteur d'icône qui suit le thème) et
  dossier `gui/icones/` (54 SVG Lucide, licence, logo `mogen.svg` et
  `mogen.ico`) ; `application.py` (logo, entrée propre dans la barre des
  tâches de Windows) ; icônes posées dans `fenetre_principale.py` (actions,
  menus, accueil : logo, titre sarcelle, bouton principal, fichiers récents),
  `onglet_document.py` (barres de l'arbre, `ICONES_ARBRE`, diagnostics),
  `panneaux.py` (`_bouton_outil(…, icone)`, cartes, ajouts sans « + »,
  figures, historique), `panneau_bibliotheque.py`, `schema_bloc.py` et
  `retouche.py` (outils). **Tests** : nouveau `test_identite_visuelle.py`
  (21) ; `test_preferences.py` : Fusion attendu aussi en clair, nom du style
  lu par `style_de_base` (D70 change la règle de D56) ; `test_liste_references`
  : texte du bouton sans « + » (devenu icône). **Durée de la série** : les
  modules qui changent de thème libèrent d'abord les fenêtres laissées par
  les modules précédents (`exemples_mogen.liberer_fenetres_restantes`) ;
  sans cela, la feuille de style faisait passer la série de 94 s à plus de
  6 min ; avec, 38 s. Mesures dans l'éditeur (une fenêtre, trois documents) :
  environ 25 ms de plus par changement d'élément, 0,5 s par changement de
  thème. Série complète ici : **802 tests passés**. Contrôle visuel : accueil,
  étape, introduction avec schéma, document à erreurs, menu Fichier,
  éditeur de schéma, en clair et en sombre.
- **2026-11-05** — **Identité visuelle, partie 2** (D71), **version 1.5.1** ;
  identité visuelle terminée. L'auteur valide la 1.5.0 (« ça me plaît ») et
  choisit : accueil avec la **bibliothèque à gauche sur 1/3** et les
  **fichiers récents en cartes à droite sur 2/3** (disposition donnée par
  lui, différente des deux proposées) ; état « Diffusée / Brouillon » dans la
  bibliothèque, sur les cartes et dans la barre d'état ; diagnostics :
  compteurs dans la barre d'état, liste repliée sans problème, repères dans
  l'arbre (filtre erreurs / avertissements non retenu). Fait :
  `diffusion.py` (`etat_revision`, `ETATS_REVISION`) ; `apparence.py`
  (teintes `succes` / `neutre`, règles `CarteRecent`, `titreSection`,
  compteurs, titre des diagnostics) ; `icones.py` (`pastille`, marque de
  diagnostic sur une icône, chevrons) ; `panneau_bibliotheque.py` (colonne
  « État », présentation compacte, `dossier_diffusion`) ;
  `fenetre_principale.py` (`PageAccueil` refaite, `CarteRecent`,
  `TexteElide`, pastilles de la barre d'état, dossier de diffusion transmis
  aux panneaux et appliqué depuis les préférences) ; `onglet_document.py`
  (titre des diagnostics cliquable, repli automatique, `_marquer_arbre`,
  `bilan_diagnostics`, `etat_revision`, texte d'état allégé). Deux défauts
  vus au contrôle visuel, corrigés avant livraison : une règle de style
  « carte désactivée » grisait aussi les titres des cartes actives en thème
  sombre ; la liste repliée laissait un vide sous son titre (place
  désormais rendue au panneau). **Tests** : nouveau `test_accueil_diagnostics.py` (15) ;
  `test_pdf_diffusion.test_diffuser_puis_revision_suivante` lit l'état dans
  la pastille au lieu du texte de la barre d'état. Série complète ici :
  **817 tests passés**. Contrôle visuel : accueil avec bibliothèque et une
  révision diffusée simulée (clair et sombre), document à erreurs (repères,
  compteurs, liste dépliée), document sans problème (liste repliée).
- **2026-11-05** — **Palette de la fenêtre de retouche repliée** (ajustement
  de D60), **version 1.5.2**, demandé par l'auteur (« la palette est géniale
  mais je préférerais qu'elle soit repliée dans un seul icône, comme celle
  de l'éditeur de schéma bloc »). `gui/retouche.py` : les cases de couleur
  et le bouton « Autre… » de la rangée des réglages remplacés par un bouton
  « Couleur » à menu (`menu_palette` : grille de la palette du pack, 8 par
  rangée, puis « Autre couleur… »), icône = témoin de la couleur en cours
  (`_montrer_couleur`) ; `icone_couleur` déplacée de `gui/schema_bloc.py`
  vers `gui/retouche.py` (`schema_bloc` l'importe ; l'inverse ferait une
  boucle d'imports), sans changement de dessin. Fond des textes inchangé
  (bouton à boîte de couleur). Tests : `test_annotations.py` (+1 :
  palette dans le menu, clic sur une case, témoin). Série complète ici :
  **818 tests passés**. Contrôle visuel : rangée des réglages et menu ouvert.
- **2026-11-06** — **Changement de langue, partie 1 : mécanisme** (D72),
  **version 1.6.0**, choix de l'auteur : français et anglais ; réglage
  automatique = français si Windows est en français, anglais sinon ;
  changement au prochain démarrage ; français langue source ; outils Qt pour
  l'interface, **gettext** pour le cœur (option A parmi gettext / fichiers Qt
  pour tout / dictionnaire maison). Nouveau : `mogen/traduction.py` (choix
  de la langue, `_`, `N_`, `ngettext`, sans dépendance), `mogen/gui/langue.py`
  (traducteurs Qt de MOGen et `qtbase_fr.qm`, cœur suivi), dossier
  `mogen/traductions/` (`mogen.pot`, `en/interface.ts|qm`,
  `en/LC_MESSAGES/mogen.po|mo`), `outils/traductions.py` et `traductions.bat`
  (extraire, editer, compiler, verifier, ajouter). Modifié : `config.py`
  (clé `[interface] langue`, `reglage_langue`), `mogen/__main__.py` et
  `gui/application.py` (langue installée en premier, aux seuls points
  d'entrée), Préférences › Apparence › Langue (redémarrage annoncé),
  message de la barre d'état des préférences, `requirements.txt` (Babel,
  outil de traduction seulement ; mention périmée de pywin32 retirée, D52)
  et vérification de `installer_dependances.bat`. Textes déjà traduits :
  messages de `application.py`, ligne Langue des Préférences, message de
  redémarrage, message de langue inconnue (cœur) — le reste de l'interface
  et du cœur reste en français jusqu'aux parties 2 et 3. Vu en cours de
  route : `lupdate` prend les commentaires `#:` du code pour des notes au
  traducteur (retirées du `.ts` par l'outil) ; `self.tr` d'une sous-classe
  reste traduit avec PySide6 6.12 (vérifié). En français, les boutons
  standard de Qt (Annuler, Oui, Non…) sont désormais traduits (avant :
  anglais d'origine de Qt). **Tests** : nouveau `test_traductions.py` (33 :
  choix de la langue, gettext, réglage et Préférences, Qt, fichiers livrés
  complets et à jour par rapport au code, `_` jamais masqué, pas de texte
  variable dans une fonction de traduction). Série complète ici : **851
  tests passés**. Contrôle visuel : onglet Apparence des Préférences en
  français et en anglais.
- **2026-11-09** — **Version 1.6.1**, tests seulement (aucun changement du
  logiciel). Série lancée par l'auteur sous Windows sur la 1.6.0 : 851 tests,
  **1 erreur et 1 échec**. (1) `test_traductions.test_langues_disponibles_
  d_apres_les_dossiers` créait les dossiers « en » puis « EN » : sous
  Windows, les noms de dossier ignorent la casse (« EN » existait déjà) ;
  « ES » remplace « EN » (un code en majuscules reste refusé). (2)
  `test_existants.test_fichier_livre_valide` exigeait la ligne
  `# dossiers_existants = ` **en commentaire** dans le `mogen.toml` du poste,
  or l'auteur l'a activée : le test accepte désormais la ligne en commentaire ou
  active (règle des tests : aucun ne dépend des réglages du poste ; défaut
  présent depuis la 1.1.0, révélé par le premier réglage réel). Vérifié ici
  avec la ligne active et en commentaire. Série complète ici : **851 tests
  passés**.
- **2026-11-09** — **Changement de langue, partie 2 : interface traduite**
  (D72), **version 1.7.0**. Tous les textes de `mogen/gui` marqués pour la
  traduction et traduits en anglais : **595 textes d'interface**
  (549 distincts, `interface.ts`, 33 contextes) et **14 textes du cœur** affichés par
  l'interface (`mogen.po`). Méthode : inventaire des textes candidats (environ
  1 050, dont feuilles de style, raccourcis et noms internes écartés à la
  relecture), transformation du code par un outil qui garde la mise en forme
  (libcst, non livré : `self.tr` dans les classes Qt,
  `QCoreApplication.translate` ailleurs, f-strings changées en textes à
  champs nommés + `.format`, textes longs coupés sur plusieurs lignes), puis
  reprises à la main : constantes de module et de classe
  (`QT_TRANSLATE_NOOP` + traduction à l'affichage : colonnes de la
  bibliothèque et de l'historique, libellés des métadonnées, dispositions et
  filtres de fichiers, outils et aides de la retouche et du schéma, thèmes,
  explications des moteurs PDF), valeurs par défaut d'arguments
  (`libelle_reference(element=None)`, `PanneauFigures.ajouter(libelle=None)`,
  `_proposer_ouverture(titre=None)`), proportions de la retouche passées aux
  données de ligne (le texte affiché servait de clé), pluriels en deux textes
  (introduction, documents trouvés), noms de champs rendus parlants pour le
  traducteur (`{fichier}`, `{niveau}`, `{elements}`… au lieu de `{name}`,
  `{lower}`, `{nombre2}`), lettres des boutons G / I / S traduites en
  B / I / U ; deux morceaux de phrase restés hors traduction (« du {date} »
  des cartes de l'accueil, « le {date} » de la question de révision
  diffusée) intégrés à leur phrase. `gui/localisation.py` (sans Qt) traduit par gettext ;
  l'extraction gettext de `outils/traductions.py` lit donc tout le package.
  Cœur touché pour l'interface : `diffusion.ETATS_REVISION` (`N_`, nouvelle
  `libelle_etat`), `conversion_pdf.NOMS_MOTEURS` (`N_`). Nouvelles fonctions :
  `onglet_document.texte_doublon_existant` (remplace l'import de la
  constante dans `fenetre_principale`), `panneau_bibliotheque.libelle_etat`
  (remplace `ETATS_AFFICHES`), `_traduire` de `panneaux` et
  `dialogue_preferences`. **Contrôle** : relevé automatique, fenêtre ouverte
  en anglais sur EXP001 et chaque élément de l'arbre parcouru : ne restent en
  français que les textes venant du pack (« Étape », titres de sections,
  types de blocs) et le contenu du document ; captures de l'accueil, d'une
  étape avec figures et des Préférences. **Tests** : `test_traductions.py`
  (+3, `TestEditeurEnAnglais` : menus, boutons B / I / U, Préférences et nom
  du moteur) ; aucun autre test modifié (les tests restent en français).
  Série complète ici : **854 tests passés**.
- **2026-11-09** — **1.8.0 : changement de langue, partie 3 — cœur traduit**
  (D72). Tous les textes du cœur marqués `_` / `ngettext` / `N_` (lecteur,
  validateur, balisage, pack, rendu Word, configuration, archive,
  bibliothèque, documents existants, conversion PDF, diffusion, images,
  erreurs, ligne de commande et son aide) et traduits en anglais : 443 textes
  du cœur. Pluriels par `ngettext` (plus de « (s) ») ; phrases entières à la
  place des mots insérés (visas, auteur / objet, date de diffusion,
  proposition de référence, désignation d'une fiche, ligne / colonne) ;
  séparateur des diagnostics traduit (« fichier:34: » en anglais) ; « ou » et
  « ; » des listes traduits ; champs nommés pour le traducteur. Variables
  jetables `_` renommées (`pack`, `images`, `archive`, `rendu_docx`). Deux
  messages français changent : « 1 ligne vide dans une liste : elle est
  ignorée… » (avant « 1 ligne(s) vide(s)… ») et « … ne prévoit que 1 niveau. »
  (tests ajustés). Nouveau test `TestCoeurEnAnglais` : l'exemple vitrine
  vérifié par la ligne de commande en anglais, puis retour au français.
  Vérifié à la main : `mogen verifier` et `mogen --help` en anglais, volet
  des diagnostics de l'éditeur en anglais. Changement de langue terminé.
  856 tests passés ici.
