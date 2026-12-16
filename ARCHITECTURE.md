# MOGen — Architecture et décisions

> Document de référence du projet. Il doit permettre à un humain ou à une IA
> de reprendre le travail sans autre contexte. À mettre à jour à chaque
> décision structurante ou ajout de module.
>
> **Ce document prévaut sur les instructions initiales du projet** lorsqu'elles
> divergent (notamment : format source et rôle de Pandoc, voir §2 ; Git non
> utilisé pour les documents, voir D41).
>
> L'historique des étapes (ce qui a été fait, quand, avec quels tests) est
> dans **`JOURNAL.md`**, à côté de ce fichier.

**Version : 1.8.0** (règle D51). Dernière mise à jour : 2026-11-09 — **changement de langue, partie 3 : cœur traduit** (D72, 1.8.0 : diagnostics, erreurs, bilans, aide et messages de la ligne de commande marqués et traduits en anglais, 443 textes du cœur ; pluriels par `ngettext` ; séparateur « fichier:ligne: » à l'anglaise ; changement de langue terminé) — 856 tests passés ici ; **changement de langue, partie 2** (D72, 1.7.0 : tous les textes de l'interface marqués et traduits en anglais, soit 595 textes d'interface (549 distincts) et 14 textes du cœur affichés par l'interface ; il reste la partie 3, les textes du cœur, §11) — 854 tests passés ici ; **1.6.1** : deux tests corrigés après la série de l'auteur sous Windows (aucun changement du logiciel) ; **changement de langue, partie 1 : mécanisme** (D72, 1.6.0 : réglage « langue » automatique / français / anglais dans les Préférences, gettext pour le cœur, outils Qt pour l'interface, boutons standard de Qt traduits, `traductions.bat`, test de complétude des traductions ; parties 2 (textes de l'interface) et 3 (textes du cœur) à faire, §11) — 851 tests passés ici ; **palette de la fenêtre de retouche repliée dans un bouton** (1.5.2, ajustement de D60 demandé par l'auteur : bouton « Couleur » à menu, comme l'éditeur de schéma) — 818 tests passés ici ; **identité visuelle de l'éditeur, partie 2** (D71, 1.5.1 : page d'accueil bibliothèque 1/3 à gauche et cartes des récents 2/3 à droite, état « Diffusée / Brouillon » dans la bibliothèque, les cartes et la barre d'état, diagnostics repliés sans problème, pastilles de diagnostic dans l'arbre, compteurs dans la barre d'état ; identité visuelle terminée) — 817 tests passés ici ; **identité visuelle de l'éditeur, partie 1** (D70, 1.5.0 : couleur d'identité sarcelle #0E7C86 propre à MOGen, style Fusion dans les deux thèmes, feuille de style commune, icônes Lucide dans les menus, barres, cartes, arbre et diagnostics, logo et icône Windows ; partie 2 à faire : page d'accueil et diagnostics, §11) — 802 tests passés ici ; **refonte des exemples livrés** (D69, 1.4.2 : `EXP001` mode opératoire et `EXP002` procédure, vitrines des fonctionnalités ; `EXP099` vitrine du validateur ; pack « exemple » à deux types et à chapitres ; anciens exemples et copie figée du pack déplacés dans `tests/donnees/` ; deux défauts trouvés par les exemples et corrigés : couleur perdue dans les blocs en liste, date inexistante qui faisait planter la lecture) — 781 tests passés ici ; **1.0.0 validée par l'auteur sous Windows** ; **schémas blocs, partie 1** (D68, 1.4.0 : éditeur graphique, blocs, flèches droites accrochées, texte, rendu Word ; 1.4.1 : éditeur à la largeur de la page, image du Word sur toute la largeur de la zone de texte ; parties 2 et 3 à faire, §11) — 764 tests passés ici ; **liste des documents de référence** (D67, 1.3.0) ; **couleur du texte des blocs et palette commune élargie** (D66, 1.2.0 : report sur 1.1.0 du travail fait dans un autre fil sur la base 0.6.5) ; **étape 21 en cours : documents existants hors MOGen** (D65 ; partie 1 écrite et testée ici : nouveau format de référence D64, réglage des dossiers, import et fiches « épouvantails », catalogue ; partie 2 à faire : remplacement de l'épouvantail à la création du document MOGen) — 723 tests passés ici (1.3.0). État antérieur : étape 18 écrite
(lecture, validation, éditeur graphique à onglets, packs et sortie Word,
pack choisi par document, blocs en liste, chapitres réglés par le pack,
introduction de la partie opératoire, titres d'étape facultatifs, fichiers récents à l'accueil,
format de fichier `.mogen` (D41–D46), bibliothèque des documents et son
index (D47), références de document (D48), conversion PDF (D52), diffusion
des révisions (D49), bibliothèque sur la page d'accueil (D53),
références entre documents (D50), **préférences** (D55), **moteur PDF
Document Builder à l'essai** (D54), **mode sombre** (D56)) ; **étape 19 en
cours : types de document d'un pack** (D57 ; partie 1, cœur, écrite et testée
ici) ; **étape 20 en cours : figures** (D58 ; partie 1 écrite et testée ici :
plusieurs figures par étape, disposition par étape, coller / glisser des
images ; partie 2 : rotation par quarts de tour, recadrage, réduction des
photos au rendu (D59) ; partie 3 écrite et testée ici : annotations (D60),
avec la liste « Type » des métadonnées (D61) ; puis fond des textes
d'annotation et nom des éléments selon le type (D62) ; **étape 20
terminée**) ; filigrane « BROUILLON » des documents non diffusés (D63) — 659
tests passés ici (passage en 1.0.0 fait depuis).
**Gestion documentaire terminée** (décisions D47–D50, D52, D53 ; étapes 14 à
17). Étapes 16 et 17 testées sous Windows. Étape 18 : testée ici (Linux) sur
les modules modifiés seulement ; **Document Builder jamais lancé pour de
vrai** (simulé) : premier essai par l'auteur avec le bouton « Tester la
conversion » des préférences. Le **pack de l'entreprise** (modèle Word et
`structure.yaml`) est **terminé** (fait par l'auteur ; il n'est pas dans le
projet Claude, qui ne contient que le pack `exemple`) : il lui faut le style
de caractère des références entre documents (§6.2), sinon simple
avertissement. Passage en 1.0.0 : voir D51.

---

## 1. Objet du logiciel

MOGen produit des modes opératoires et procédures techniques. L'utilisateur
ne fournit que :

- le **texte**, découpé en blocs typés (explication, remarque, attention…) ;
- le **choix des figures** et leur **titre** ;
- les **métadonnées** du document (référence, révision, auteur…).

Le logiciel se charge de la structure, de la mise en page et de la
présentation, d'après une **charte graphique** et une **structure de
document** sélectionnées. Il produit un fichier **Word (.docx)**, document
officiel, et un **PDF** obtenu par conversion de ce Word.

Fonctions en cours de construction (ne pas les compliquer par les choix actuels) :

- **gestion documentaire** : bibliothèque et catalogue (faits, D47),
  références de document (faites, D48), révisions diffusées (faites, D49),
  références entre documents (faites, D50).

---

## 2. Décisions prises

| # | Décision | Justification | Date |
|---|----------|---------------|------|
| D1 | Langage : **Python 3.13** | Disponible sur le poste en portable ; bibliothèques Word/YAML matures ; installation sans admin (pip du Python portable, D15). | 2026-10-27 |
| D2 | **Word (.docx) est le document officiel et le format pivot.** Le PDF est une conversion du .docx. | Word et PDF identiques par construction ; une seule charte ; un modèle Word d'entreprise est réutilisable. | 2026-10-27 |
| D3 | **Pandoc et LaTeX ne sont pas utilisés.** | Pandoc ne transporte pas une charte LaTeX vers Word (il n'extrait que le contenu) et produit le PDF par une autre voie que le Word : deux chartes à maintenir, deux rendus différents. Le besoin de numéros de ligne pour les erreurs est aussi mieux servi par un lecteur Python. | 2026-10-27 |
| D4 | Conversion PDF par **Word (pilotage COM)** sur le poste actuel, derrière une **interface de convertisseur interchangeable** permettant de basculer vers **LibreOffice portable** (`soffice --headless`). *Précisée par D52 (COM piloté par PowerShell, sans pywin32) ; troisième moteur à l'essai : D54.* | Word est installé : fidélité parfaite. Le basculement vers LibreOffice doit rester possible pour une version autonome du logiciel. | 2026-10-27 |
| D5 | Format de stockage : **YAML structuré** (format « B »), texte des blocs en **balisage léger** propre à MOGen. *Stockage dans une archive `.mogen` : D41.* | La GUI sera le moyen principal de saisie : une structure explicite (étapes, blocs, types, figures) se relit et se réécrit de façon fiable. Le fichier reste lisible, éditable à la main et versionnable avec Git. | 2026-10-27 |
| D6 | Mise en forme autorisée dans un bloc : **type de bloc**, **gras, italique, souligné, exposant, indice**, **référence à une autre étape**. Jamais de police, taille ou couleur. *Couleur du texte permise depuis D66.* | La mise en forme est sémantique ; la charte garde le contrôle de l'apparence. Un jeu restreint protège aussi l'aller-retour GUI ↔ fichier. | 2026-10-27 |
| D7 | Les références visent un **identifiant d'étape**, jamais un numéro ; elles deviennent des **renvois Word** (signet + champ REF). | Insérer ou déplacer une étape ne casse aucune référence ; le Word reste cohérent même retouché à la main. | 2026-10-27 |
| D8 | Syntaxe des références réservée dès maintenant pour les **références inter-documents** : `[[doc:REF#id-etape]]`. *Remplacée par D50 : `[[doc:REF]]`, sans étape.* | Ajout prévu avec la gestion documentaire, sans changer le format. | 2026-10-27 |
| D9 | Le **modèle de document** (classes Python) est le pivot interne, indépendant du format de stockage et du rendu. | Permet d'ajouter la GUI, un autre rendu ou la gestion documentaire sans toucher au reste. | 2026-10-27 |
| D10 | Ordre de construction : **cœur + ligne de commande d'abord**, GUI ensuite. Le format est néanmoins conçu pour la GUI. *Révisée par D19.* | Le cœur se teste bien plus facilement en ligne de commande. | 2026-10-27 |
| D11 | Charte de départ : **modèle Word de l'entreprise**, adapté aux besoins du logiciel (styles nommés et champs requis, voir §6). | Modèle existant ; il devra contenir les styles et champs attendus par MOGen. | 2026-10-27 |
| D12 | Chemins des exécutables externes (Word, LibreOffice) dans un **fichier de configuration**, jamais codés en dur. *Fichier modifiable aussi depuis l'éditeur : D55.* | Contrainte du poste portable sans admin. | 2026-10-27 |
| D13 | Bibliothèque YAML : **`ruamel.yaml`**. | Conserve commentaires et ordre des champs à la réécriture (GUI qui enregistre un fichier aussi annoté à la main, diffs Git propres) ; donne les numéros de ligne. | 2026-10-27 |
| D14 | Tests avec **`unittest`** (bibliothèque standard). | Aucune dépendance à installer pour tester. | 2026-10-27 |
| D15 | **Python portable** dans le sous-dossier `python/` du dossier principal ; Python n'est pas dans le PATH. Chaque usage (tests, puis ligne de commande) a son **fichier .bat** de lancement dans le dossier principal. | Poste sans droits administrateur ; MOGen doit fonctionner tel quel après copie du dossier. | 2026-10-27 |
| D16 | **Chemins relatifs partout** : code (calculés depuis `__file__`), .bat (`%~dp0`), configuration (relatifs au dossier de `mogen.toml`), images (relatives au dossier du document). Aucun chemin absolu codé en dur. | Le dossier MOGen et les dossiers de documents restent déplaçables et versionnables. | 2026-10-27 |
| D17 | **Sections hors étapes** (matériel, outillage, EPI, prérequis…) sous **forme générique** : `id` + `titre` facultatif + `blocs`, comme une étape sans numéro ni figure. Leur liste, leur ordre et leur titre par défaut viendront de la structure du pack. | Ces sections existent dans les modes opératoires actuels ; une forme unique évite de coder chaque section en dur et laisse chaque entreprise définir les siennes. | 2026-10-27 |
| D18 | **Partage des contrôles** : le lecteur ne contrôle que la **forme** (syntaxe YAML, types, clés inconnues, dates, balisage) ; le validateur fait les **règles métier** (champs obligatoires, doublons, références, images…). Un champ absent est laissé vide par le lecteur, sans diagnostic. | Le validateur voit le document entier et la structure du pack ; le lecteur reste simple et réutilisable par la GUI. | 2026-10-27 |
| D19 | **Interface graphique avancée** avant le validateur, en commençant par un **visualiseur** (lecture seule) ; l'éditeur vient ensuite. Package `mogen/gui/`, que le cœur n'importe jamais. | Visualiser les exemples et valider la conception de l'interface tôt. Risque faible : l'interface ne passe que par le modèle et le lecteur. | 2026-10-27 |
| D20 | Saisie des blocs en **WYSIWYG restreint** : gras, italique, souligné, exposant, indice ; références affichées en **pastilles** (« étape 2 · Démonter le carter »). La conversion Qt ⇄ modèle ne retient que ces mises en forme ; un bloc = un paragraphe Qt, retours à la ligne en U+2028. | L'utilisateur ne doit pas connaître le balisage ; seul le jeu D6 peut entrer dans le fichier, même par copier-coller depuis Word. | 2026-10-27 |
| D21 | Qt : **PySide6-Essentials** (≥ 6.8), pas le paquet PySide6 complet. | Contient tout le nécessaire (fenêtres, texte riche, images) ; les modules annexes (web, 3D…) alourdiraient `python\` sans utilité. | 2026-10-27 |
| D22 | Métadonnées de la structure par défaut : **obligatoires** `reference`, `titre`, `type`, `revision`, `auteur`, `date` ; **facultatives** `verificateur`, `approbateur`. Tout autre champ : avertissement (faute de frappe probable). | Vérification et approbation peuvent intervenir après la rédaction ; un document ne doit pas être bloqué pour autant. | 2026-10-27 |
| D23 | Format de l'indice de révision **fixé par le pack** : lettres (A, B… Z, AA…) ou nombres (01, 02…). Défaut : lettres. Règles : indices au bon format, uniques, croissants ; dates non décroissantes ; révision courante = dernière ligne de l'historique ; date du document ≠ date de la dernière révision → avertissement. | Les entreprises n'ont pas toutes la même convention ; la cohérence avec l'historique évite un cartouche faux. | 2026-10-27 |
| D24 | Sections de la structure par défaut : `materiel`, `outillage`, `epi`, `prerequis`, **toutes facultatives**, avec un titre par défaut chacune. | Couvre les modes opératoires actuels ; un pack d'entreprise pourra en rendre obligatoires ou en ajouter. | 2026-10-27 |
| D25 | Les règles d'un type de document sont un objet **`Structure`** (`structure.py`) ; `STRUCTURE_PAR_DEFAUT` sert tant que `pack.py` n'existe pas, qui produira ensuite le même objet depuis `structure.yaml`. | Le validateur et le futur rendu ne dépendent pas du format des packs. | 2026-10-27 |
| D26 | Enregistrement par **réécriture fidèle** (`ecrivain.py`) : le lecteur numérote les nœuds YAML de chaque élément (champ `source`, hors égalité) ; à l'enregistrement, l'arbre ruamel lu est mis à jour sur place, seules les valeurs modifiées sont réécrites. Fichier non modifié → octets identiques ; BOM et fins de ligne conservés ; écriture atomique (fichier temporaire puis remplacement). Ce que le lecteur n'a pas compris (clé inconnue, date illisible) est conservé tel quel. | Le fichier reste lisible et modifiable à la main, avec des différences Git minimales ; un enregistrement ne peut pas détruire un commentaire ni une saisie non comprise. | 2026-10-27 |
| D27 | **Identifiant d'étape automatique** depuis le titre (`edition.identifiant_depuis_titre`) : minuscules sans accent, tirets, « etape- » ajouté si le titre ne commence pas par une lettre, coupé à un tiret pour tenir avec un suffixe « -2 », « -3 »… en cas de doublon. Il suit le titre tant que l'étape n'a jamais été enregistrée ni référencée ; ensuite il ne change que si l'utilisateur le modifie, et les références du document sont alors mises à jour. | L'utilisateur n'a pas à inventer d'identifiants ; une référence existante n'est jamais cassée par un changement de titre. | 2026-10-27 |
| D28 | **Annulation globale par instantanés** (`annulation.py`) : avant chaque modification, copie complète du document ; Ctrl+Z / Ctrl+Y sur tout le document, y compris dans les champs de saisie. La frappe continue dans un même champ est regroupée (pause > 1,5 s = nouveau pas) ; 300 pas au plus. | Simple et sûr : toute opération, même complexe (renommage avec références), s'annule d'un coup ; la taille d'un document rend les copies négligeables. | 2026-10-27 |
| D29 | **Un onglet par fichier ouvert.** Chaque onglet (`gui/onglet_document.py`) a son arbre, son panneau, ses diagnostics, son annulation et sa surveillance de fichier ; la fenêtre (`gui/fenetre_principale.py`) ne porte que les onglets, les menus, les raccourcis et la barre d'état, qui agissent sur l'onglet courant. Un fichier déjà ouvert n'est pas rouvert (son onglet est affiché). Fermer un onglet ou la fenêtre propose d'enregistrer chaque document modifié. Pas de restauration des onglets au démarrage (à ajouter si besoin). | Passer facilement d'un mode opératoire à un autre ; une annulation par document évite d'annuler par erreur dans un autre fichier. | 2026-10-27 |
| D30 | Page de garde, cartouche, historique, en-têtes et pieds de page : **champs écrits dans le modèle Word** (`{{ reference }}`, boucle `{%tr for r in historique %}`…), remplis par **docxtpl**. | La mise en page reste celle de l'entreprise et se modifie dans Word, sans toucher au code. | 2026-10-27 |
| D31 | Place des figures **réglable dans le pack** : `dessous` (sous les blocs) ou `cote` (tableau sans bordure : blocs à gauche, figure à droite) ; tailles maximales en fraction de la zone de texte. | Choix de l'utilisateur ; les deux présentations existent dans les modes opératoires. | 2026-10-27 |
| D32 | **Un pack par défaut**, désigné dans `mogen.toml` (`[packs] defaut`) ; option `--pack` en ligne de commande. *Complétée par D35 (pack choisi par document).* | Pas de fonctionnalité spéculative tant qu'un seul pack existait. | 2026-10-27 |
| D33 | Rendu Word en **deux passes** : (1) docxtpl remplit les champs du modèle, `{{ corps }}` reçoit un marqueur ; (2) python-docx écrit sections, étapes, blocs et figures à la place du paragraphe marqueur, avec les styles du modèle. Renvois (REF) et numéros de figure (SEQ) écrits **avec leur valeur calculée** ; le document demande à Word la mise à jour des champs à l'ouverture (sommaire). | Chaque bibliothèque fait ce qu'elle sait faire ; les images et styles restent natifs du document (pas de sous-document à fusionner). Le document est juste même sans mise à jour des champs, sauf le sommaire. | 2026-10-27 |
| D34 | Le modèle Word est **vérifié avant chaque génération** (`rendu_docx.verifier_modele`) : style absent, `{{ corps }}` absent ou mal placé, balise mal écrite → erreur et génération refusée ; champ inconnu → avertissement. Un document contenant des erreurs n'est jamais généré. | Un modèle incomplet donnerait un document faux sans le dire ; le message guide l'adaptation du modèle d'entreprise. | 2026-10-27 |
| D35 | **Pack choisi par document** : clé `pack: <nom>` en tête du `.mogen.yaml` (hors métadonnées : n'apparaît pas dans le Word), nom = dossier du pack dans le dossier des packs. Sans clé : pack par défaut de `mogen.toml` (documents existants inchangés). Choix dans « Nouveau document » (toujours écrit, même pour le pack par défaut, pour qu'un changement de défaut ne touche pas les documents existants) et liste « Pack » du panneau Métadonnées (annulable ; la métadonnée `type` suit si elle valait le type de l'ancien pack). Pack introuvable sur le poste : **erreur** du document (ligne de la clé), validation avec le pack par défaut, génération impossible. `--pack` reste prioritaire en ligne de commande. | Plusieurs packs coexistent ; chaque document doit garder le sien, de façon lisible dans le fichier et versionnée avec lui. | 2026-10-27 |
| D36 | **Blocs en liste** : clé `liste: puces` ou `liste: numeros` sur un bloc ; chaque ligne du texte est un élément (un seul niveau ; pas de mélange texte + liste dans un bloc). Éditeur : boutons « • » et « 1. » de la carte du bloc. Word : un paragraphe par ligne non vide, **style du type de bloc** (encadré conservé) + numérotation du style de liste du pack (`style_liste_puces` / `style_liste_numeros`, défaut List Bullet / List Number) ; chaque liste numérotée repart à 1 ; préfixe et éléments ont les mêmes retraits (un seul encadré). Ligne vide dans une liste : avertissement, ignorée au rendu. | Approche la plus simple qui couvre les listes de matériel et les sous-opérations, y compris dans les encadrés ; le texte reste lisible dans le fichier (une ligne par élément, sans tiret à écrire). | 2026-10-27 |
| D37 | **Découpage de la partie opératoire réglé par le pack** : jusqu'à 2 niveaux de groupes au-dessus des étapes (ex. Chapitre, ou Partie › Chapitre), définis dans `structure.yaml` (`operatoire.niveaux` : nom, format et style du titre ; `etapes_hors_groupe` ; `numerotation` `continue` 1, 2, 3 ou `par_niveau` 1.1, 1.2…). Fichier : groupes **imbriqués** sous une clé neutre `groupe: <titre>` (+ `blocs` d'introduction facultatifs, + `etapes`), le nom « Chapitre » venant du pack. Modèle : `Document.operatoire` est une **séquence** d'étapes et d'en-têtes `Groupe(niveau, titre, blocs)`, comme les titres de Word ; arbre et numéros en sont déduits ; `Document.etapes` devient une vue (tuple) des seules étapes. Monter une étape au-dessus d'un en-tête la fait changer de groupe. | Le découpage varie d'une entreprise ou d'un type de document à l'autre ; il doit se régler sans code. La séquence rend simples et sûres les opérations d'édition (déplacer, insérer un chapitre devant une étape pour ranger un ancien document) et garde la réécriture fidèle. | 2026-10-28 |
| D38 | **Introduction de la partie opératoire** : clé racine `introduction:` (liste de blocs, avant `etapes:`), rendue juste après le titre « Mode opératoire » et avant le premier groupe ou la première étape. Éditeur : ligne « Introduction » toujours présente en tête de « Étapes » (panneau de blocs sans titre) ; « + Chapitre » ou une étape déposée sur elle se placent en tête de la partie opératoire. | Consignes générales à placer avant les chapitres ; une clé à part (plutôt qu'un bloc libre dans la séquence) suffit au besoin exprimé et reste simple à lire dans le fichier. | 2026-10-28 |
| D39 | **Titres d'étape facultatifs**, option **du document** : clé racine `options:` → `titres_etapes_facultatifs: true` (pas une métadonnée : absente du Word), case à cocher du panneau Métadonnées. Une étape sans titre est rendue avec `rendu.format_titre_etape_sans_titre` du pack (défaut « Étape {numero} »), numéro de la numérotation du pack ; le validateur n'exige plus de titre. Dans l'éditeur, une nouvelle étape naît alors sans titre et l'arbre affiche « Étape n ». | Certains documents n'ont pas de titres d'étape ; c'est un choix par document, pas par type de document. | 2026-10-28 |
| D40 | **Fichiers récents sur la page d'accueil** : les 4 derniers documents ouverts ou créés (plus récent en tête ; fichier absent grisé « introuvable »), avec les boutons « Nouveau » et « Ouvrir ». Liste gardée dans `mogen_recents.json` (dossier principal, exclu de Git), chemins absolus des documents ; module `gui/recents.py` (sans Qt). Pas de `QSettings`. | Accès rapide aux documents en cours. `QSettings` écrirait dans la base de registre Windows, exclue sur le poste ; un fichier à côté du logiciel reste portable. | 2026-10-28 |
| D41 | **Un document = un fichier `.mogen`** : archive zip contenant `document.yaml` (nom fixe, contenu décrit au §5), `images/` et `mogen.txt` (version du format d'archive). Le **Word généré n'y est jamais stocké** : il est écrit à côté du `.mogen` (`<référence>_<révision>.docx`). Nom d'un nouveau document : `REF_titre.mogen` (`edition.nom_dossier_document`). **Git n'est pas utilisé pour les documents** : l'historique des révisions de MOGen suffit. Le YAML n'est plus prévu pour être modifié à la main. | Échange et rangement : un seul fichier à envoyer ou classer, aucune image oubliée. Le source est toujours l'image de la dernière version ; le Word est un produit, qu'on ne stocke pas avec sa source (il pourrait ne plus lui correspondre). Sans Git, l'avantage du dossier en texte disparaît. | 2026-10-28 |
| D42 | **Le cœur reste fondé sur un dossier** ; module `archive.py` autour : ouvrir = extraire le `.mogen` dans un **dossier de travail** ; enregistrer = réécrire `document.yaml` dans le dossier de travail (réécriture fidèle, D26), puis reconstruire l'archive dans un fichier temporaire à côté du `.mogen` et remplacer l'ancien (atomique). YAML compressé, images **stockées sans recompression** (jpg/png déjà compressés). Lecteur, validateur, rendu, ligne de commande travaillent sur le dossier de travail. | Le lecteur, le validateur, le rendu et l'écrivain sont écrits et testés pour un dossier ; les garder intacts limite le risque. Un plantage pendant l'enregistrement ne peut pas abîmer le `.mogen` existant. Enregistrement rapide malgré les photos. | 2026-10-28 |
| D43 | **Images inutilisées supprimées à l'enregistrement** : seules les images visées par une figure du document entrent dans l'archive. | Le source est l'image de la dernière version ; pas d'accumulation de photos remplacées. Une figure retirée par erreur se récupère par Ctrl+Z tant que l'onglet est ouvert (l'image reste dans le dossier de travail jusqu'à la fermeture). | 2026-10-28 |
| D44 | **Conversion unique des documents en dossier** : ouvrir un ancien dossier de document (ou son `.mogen.yaml`) crée `<nom du dossier>.mogen` à côté du dossier. L'archive reprend **tous** les fichiers du dossier (rien n'est perdu ; les images inutilisées partent au premier enregistrement, D43), sauf fichiers temporaires (`~$…`, `.tmp`, `Thumbs.db`…) ; les **Word / PDF** à la racine sont **déplacés à côté** du `.mogen`. L'archive est **relue et comparée** à l'original (liste, taille et CRC-32 de chaque fichier) ; puis le dossier part à la **corbeille Windows** (par l'interface, pas de suppression définitive) et le `.mogen` s'ouvre. Refus, sans rien toucher : plusieurs `.mogen.yaml` dans le dossier (il partirait entier à la corbeille), `.mogen` ou Word homonyme déjà présent à côté. Ensuite, l'éditeur n'ouvre plus que des `.mogen`. | Un seul format à maintenir. La vérification et la corbeille protègent contre une perte. | 2026-10-28 |
| D45 | **Récupération après plantage** : dossiers de travail dans `MOGen/travail/<nom>-<empreinte du chemin>/` (dossier principal, hors Git ; pas `%TEMP%`, que Windows peut vider) : `session.json` (archive, travail modifié ou non, date), `session.lock`, `contenu/` (document.yaml + images). Le **verrou** est un verrou de fichier du système (`msvcrt.locking` / `fcntl.flock`), tenu tant que le document est ouvert et libéré par le système à l'arrêt du processus, même brutal : verrou tenu = document ouvert dans un autre MOGen (ouverture refusée) ; verrou libre sur un dossier existant = arrêt brutal. Après chaque modification (regroupée, ~2 s), l'éditeur écrit le document dans le dossier de travail et marque la session « modifiée ». Fermeture normale : dossier de travail supprimé. Au démarrage et à l'ouverture d'un `.mogen` : dossier orphelin marqué modifié → « Récupérer » (travail repris, document marqué modifié, comparé à la version de l'archive) ou « Abandonner » (repart de l'archive) ; orphelin non modifié : supprimé sans question. | Comportement attendu d'un logiciel professionnel ; un plantage ne fait perdre que les dernières secondes de saisie. Un numéro de processus ne suffirait pas (Windows les réutilise). Le dossier dans le dossier principal reste portable (D16, D40). | 2026-10-28 |
| D46 | **Ligne de commande et `.mogen`** : `verifier` / `generer` acceptent un `.mogen`, extrait dans un **dossier temporaire** supprimé à la fin de la commande ; l'archive n'est jamais modifiée ; Word écrit **à côté** de l'archive. Un ancien `.mogen.yaml` reste accepté **en lecture seule** : seul l'éditeur convertit (D44). Partout (ligne de commande, éditeur), les diagnostics nomment l'archive : `PRO-012_demontage-carter.mogen:34 : …`, la ligne étant celle de `document.yaml` dans l'archive (`archive.nommer_diagnostics`). Éditeur : la conversion d'un ancien dossier est **confirmée** (nombre de fichiers repris affiché, le dossier entier partant à la corbeille) ; menu **Fichier › Convertir un ancien document…** pour choisir un dossier ; la récupération propose aussi **« Plus tard »** (document non ouvert, travail conservé). | Pas de conversion silencieuse depuis un script ; les scripts et tests existants sur `.mogen.yaml` restent utilisables. L'utilisateur ne connaît que son `.mogen` : un message au nom de `document.yaml` serait incompréhensible. La confirmation protège contre l'envoi à la corbeille d'un dossier de rangement choisi par erreur. | 2026-10-28 |
| D47 | **Bibliothèque des documents = un dossier + un index tenu par MOGen** (option « A2 »). Dossier désigné dans `mogen.toml` (`[bibliotheque] dossier`, facultatif) ; sous-dossiers libres. Index `bibliotheque_mogen.json` à la racine du dossier : une fiche par `.mogen` (chemin **relatif**, référence, titre, type, révision, date, pack, taille et date du fichier, problème éventuel). Mis à jour par l'éditeur à l'**ouverture**, la **création**, la **conversion** et chaque **enregistrement** d'un document rangé dans la bibliothèque ; documents rangés ailleurs : non indexés. Le dossier n'est **pas** parcouru à l'affichage ; **« Actualiser »** (ou `mogen.bat bibliotheque actualiser`) le reparcourt (fiche reprise sans relecture si taille et date inchangées). Index relu avant chaque écriture, écriture atomique ; index illisible ou d'un format plus récent : jamais écrasé sans « Actualiser ». Éditeur : volet **« Bibliothèque »** (Fichier › Bibliothèque, Ctrl+Maj+B, bouton de l'accueil) : liste triable, recherche sans accents ni majuscules, double-clic pour ouvrir, fiche dont le fichier a disparu grisée « introuvable », document illisible en rouge. « Nouveau » et « Ouvrir » proposent le dossier de la bibliothèque. **Pas de partage réseau** (un seul poste ; pas de verrou d'index). | Choix de l'auteur. Liste immédiate même avec beaucoup de documents ; l'index servira à l'unicité des références (D48), aux références entre documents (D50) et aux révisions diffusées (D49). Le parcours à la demande corrige les déplacements faits dans l'Explorateur. Chemins relatifs : le dossier de la bibliothèque reste déplaçable (D16). Ctrl+B est déjà le gras dans les blocs. | 2026-10-28 |
| D48 | **Références de document** (étape 15), pour les documents **rangés dans la bibliothèque** (**format remplacé par D64** ; le reste de D48 tient toujours) : format **imposé** = **préfixe de 1 à 9 lettres majuscules** (A–Z) + **numéro sur 3 chiffres**, **sans séparateur** (`PRO012` ; zéros devant ; au-delà de 999 le numéro garde ses chiffres : `PRO1000` ; refusés : `PRO-012`, `PRO12`, `PRO0012`, `PRO000`). Hors format : **simple avertissement**, avec proposition évidente (`PRO-012` → `PRO012`). **Unicité** dans la bibliothèque (majuscules ignorées ; fiches dont le fichier existe) : référence déjà portée par un autre document = **erreur** des diagnostics et **enregistrement refusé**, le message **nommant le document** qui porte la référence (index relu juste avant ; le travail reste dans la copie de sécurité). « Nouveau document » refuse aussi un doublon. **Numérotation automatique** désactivée par défaut, réglée dans les **options de la bibliothèque** (volet Bibliothèque › Options…, ou `mogen.bat bibliotheque numerotation oui/non`), fichier `bibliotheque_mogen_options.json` à côté de l'index ; **un compteur par préfixe** ; à l'activation, dossier actualisé puis chaque compteur = **plus haut numéro enregistré** pour son préfixe ; numéro attribué = 1 + max(compteur, numéros de l'index) : jamais réutilisé. Dans « Nouveau document », un **préfixe seul** (`PRO`) reçoit le numéro suivant (`PRO013`, montré dans l'aperçu) ; une référence complète est gardée telle quelle et fait avancer le compteur si elle est plus haute. Un document rangé hors de la bibliothèque n'est pas contrôlé. | Choix de l'auteur (séparateur, 3 chiffres, compteur par préfixe, option dans la bibliothèque, avertissement, refus nommant le document). Options dans un fichier à part : l'index est recalculable (« Actualiser » le reconstruit), les options sont des réglages de l'utilisateur. Contrôle limité à la bibliothèque : l'unicité n'a de sens que dans un ensemble de documents, et les exemples ou documents de passage gardent leur référence sans bruit. | 2026-10-29 |
| D49 | **Révisions diffusées** (étape 16, option « C2 ») : Fichier › **Diffuser la révision…** (ou `mogen.bat diffuser FICHIER.mogen`) range dans `<dossier de diffusion>/<référence>/` la **copie figée** `<REF>_<rév>.mogen` et les documents officiels `<REF>_<rév>.docx` et `.pdf`, **en lecture seule**. Dossier de diffusion : **`mogen.toml`, `[diffusion] dossier`** (sans lui : diffusion refusée, message qui renvoie au réglage ; refusé s'il est dans la bibliothèque, dont l'index prendrait les copies figées pour des doublons). **Refusée** (tous les motifs listés) : document avec des erreurs, **vérificateur ou approbateur non renseigné** (cartouche complet obligatoire), référence ou révision vide, révision déjà diffusée. Confirmation demandée ; document enregistré d'abord s'il est modifié. Écriture sûre : fichiers produits dans un dossier provisoire `.en-cours-*`, placés ensuite, la copie figée **en dernier** (c'est elle qui marque la révision comme diffusée) ; un échec retire ce qui a été placé ; un Word ou PDF trouvé sans sa copie figée (diffusion interrompue) n'est jamais écrasé. **Après diffusion** : à la **première modification**, l'éditeur demande d'**ouvrir la révision suivante** (Oui : nouvelle ligne d'historique, indice suivant, date du jour, auteur du document ; la modification est appliquée ; un seul Ctrl+Z annule les deux — Annuler : rien ne change). Le bouton « Nouvelle révision » ne pose pas la question. Barre d'état : « révision diffusée ». | Choix de l'auteur (dossier dans mogen.toml, diffusion refusée sans visas, révision automatique à la modification). Pouvoir régénérer ou consulter une ancienne révision, que le `.mogen` courant ne contient plus (D41). Les visas ne sont pas obligatoires pour rédiger (D22), mais un document officiel diffusé doit avoir un cartouche complet. Proposer la révision suivante au moment de la modification évite d'altérer une révision diffusée sans bloquer le travail. Révision déjà diffusée **non remplaçable** depuis MOGen : un document officiel ne doit pas changer sous le même indice. | 2026-10-29 |
| D50 | **Références entre documents** (étape 17) : `[[doc:DOC012]]` vise un **document entier** — ni étape, ni indice de révision. Word : **la seule référence du document** (« DOC012 »), sans lien, avec le **style de caractère** du pack (`rendu.style_reference_document`, défaut `MOGen Référence`) ; style absent du modèle : avertissement, référence écrite sans ce style. Document cité **introuvable dans la bibliothèque** : **avertissement** (rattaché au bloc), génération non bloquée ; contrôle fait dès qu'une bibliothèque est configurée, que le document citant y soit rangé ou non (`Bibliotheque.controler_references_documents`). Éditeur : bouton **« → Document… »** de chaque bloc = recherche d'un document de la bibliothèque par **titre** (ou référence, ou dossier ; sans accents ni majuscules ; tous les mots), document courant écarté ; pastille « DOC012 · titre du document » (rouge « · introuvable »). Ancienne forme `[[doc:REF#x]]` (D8) : lue et réécrite telle quelle (D26), avertissement « partie #x ignorée », Word « REF ». | Choix de l'auteur (pas d'indice, pas d'étape, avertissement seulement, aide à la recherche par titre). Un lien vers un fichier se casse dès que les documents sont déplacés ou envoyés ; sans indice, la référence suit toujours la révision en vigueur du document cité, et une réorganisation de ses étapes ne casse rien. La mise en forme dans le modèle Word garde la charte à un seul endroit (principe du projet). | 2026-10-29 |
| D52 | **Conversion PDF** (`conversion_pdf.py`) : le PDF est toujours une **conversion du Word généré** (D2). Moteur réglé dans `mogen.toml`, `[conversion_pdf] moteur` : **`word`** (défaut) = Word piloté par **PowerShell** (`powershell.exe -NoProfile -NonInteractive -EncodedCommand …` : script COM qui ouvre une copie du .docx en lecture seule, met à jour **deux fois** champs et sommaires, exporte en PDF, ferme Word dans tous les cas) ; **`libreoffice`** = LibreOffice portable (`[conversion_pdf] libreoffice`, chemin de `soffice.exe`), lancé avec un **profil temporaire** (fonctionne même si LibreOffice est déjà ouvert). **Pas de repli automatique** d'un moteur à l'autre : un échec est signalé avec le message du moteur et le réglage à changer. Délai maximal `[conversion_pdf] delai` (300 s par défaut). La copie convertie n'a pas la demande de mise à jour des champs à l'ouverture (`updateFields`, D33) : Word piloté ne pose aucune question. PDF écrit de façon atomique (message clair s'il est ouvert dans un lecteur). Éditeur : Fichier › **Générer le PDF** (Ctrl+Maj+G : Word puis PDF, à côté du `.mogen`) ; ligne de commande : `generer --pdf`. *Troisième moteur à l'essai : D54.* | Choix de l'auteur (Word par PowerShell recommandé, LibreOffice en réglage de secours). PowerShell est présent sur tout Windows : pas de pywin32 à installer dans le Python portable, aucun droit administrateur. Script passé en base64 (`-EncodedCommand`) et chemins en variables d'environnement : aucun fichier de script à écrire, aucun problème d'apostrophes ou d'accents dans les chemins. Repli silencieux exclu : deux moteurs donnent des mises en page différentes, l'utilisateur doit savoir lequel a produit le document officiel. Deux mises à jour des champs : la première calcule le sommaire, qui décale les pages ; la seconde corrige ses numéros de page. | 2026-10-29 |
| D53 | **Bibliothèque sur la page d'accueil** : la page d'accueil (sans document ouvert) montre à droite la **liste de la bibliothèque** (même panneau que le volet : recherche, double-clic pour ouvrir, Actualiser, Options). Le bouton « Bibliothèque… » de l'accueil disparaît (le volet reste pour les moments où des documents sont ouverts : Fichier › Bibliothèque, Ctrl+Maj+B). **Filtre par préfixe** de référence (liste « Tous les préfixes (n) », « PRO (n) »…, « Hors format (n) » ; préfixe au sens de D48 : une référence hors format comme `PRO-012` est dans « Hors format »), combiné à la recherche, choix gardé quand la liste est relue ; tri de la colonne Référence sur **préfixe puis numéro** (`PRO999` avant `PRO1000`). Bouton **« Nouveau document… » de la bibliothèque** : dossier proposé = celui de la bibliothèque, un dossier choisi **hors** de la bibliothèque est **refusé** (boîte reproposée), puis la bibliothèque est **actualisée** (documents copiés dans l'Explorateur compris) et la liste rafraîchie. | Demande de l'auteur. « Tri par préfixe » compris comme un **filtre** (ne voir que les PRO) plus un tri numérique ; un simple tri alphabétique existait déjà. Préfixe strict (D48) : le même qui sert aux compteurs ; un préfixe « deviné » pour les références hors format mélangerait des documents que la numérotation ne reconnaît pas. Créer depuis la bibliothèque = le document doit y être : sinon il ne serait ni indexé ni contrôlé (D48). | 2026-10-29 |
| D51 | **Version du logiciel** : `mogen.__version__`, forme MAJEUR.MINEUR.CORRECTIF, affichée dans Aide › À propos. **0.x** tant que la chaîne complète n'est pas utilisable pour des documents officiels ; **MINEUR** augmenté à chaque palier de fonctionnalités, **CORRECTIF** pour une correction seule. **1.0.0** quand : conversion PDF faite, diffusion des révisions faite (étape 16, D49), série complète des tests passée sous Windows (le pack d'entreprise, autre condition prévue, est déjà fait). 0.1.0 : étapes 1 à 13 ; 0.2.0 : gestion documentaire, bibliothèque et références (étapes 14–15) ; 0.3.0 : conversion PDF, diffusion des révisions, bibliothèque sur la page d'accueil (étape 16) ; 0.4.0 : références entre documents (étape 17) ; 0.5.0 : préférences, Document Builder à l'essai, mode sombre (étape 18) ; 0.6.0 : types de document d'un pack (étape 19, partie 1 ; numéro donné par l'auteur à son archive) ; 0.6.1 : plusieurs figures par étape (étape 20, partie 1) et tests indépendants du poste (numéro choisi par l'auteur : le palier suivant d'une version déjà nommée par lui prend le numéro au-dessus, jamais le même) ; 0.6.2 : rotation et recadrage des figures (étape 20, partie 2) ; 0.6.3 : annotations des figures (étape 20, partie 3) et liste « Type » des métadonnées ; 0.6.4 : fond des textes d'annotation, nom des éléments selon le type (D62) ; 0.6.5 : filigrane « BROUILLON » (D63) ; 1.0.0 : numéro donné par l'auteur à son archive après ses essais sous Windows ; 1.1.0 : nouveau format de référence (D64), documents existants hors MOGen (D65, étape 21 partie 1) ; 1.2.0 : couleur du texte des blocs, palette commune élargie (D66) ; 1.3.0 : liste des documents de référence (D67) ; 1.4.0 : schémas blocs, partie 1 (D68) ; 1.4.1 : éditeur de schéma à la largeur de la page (D68, ajustement) ; 1.4.2 : refonte des exemples livrés (D69) et deux corrections (couleur dans les listes, date inexistante) ; 1.5.0 : identité visuelle de l'éditeur, partie 1 (D70) ; 1.5.1 : identité visuelle, partie 2 (D71) ; 1.5.2 : palette de la retouche repliée dans un bouton (ajustement de D60) ; 1.6.0 : changement de langue, partie 1 — réglage, mécanismes de traduction, outil, test (D72) ; 1.6.1 : deux tests corrigés (casse des noms de dossier sous Windows, mogen.toml du poste) ; 1.7.0 : changement de langue, partie 2 — interface traduite (D72) ; **1.8.0 : changement de langue, partie 3 — cœur traduit (D72)**. Dans l'étape 20, chaque partie livrée augmente le CORRECTIF, dans la suite du 0.6.1 proposé par l'auteur (à confirmer par lui). Indépendante des numéros de format des fichiers (`FORMAT_ARCHIVE`, `FORMAT_INDEX`, `FORMAT_OPTIONS`), qui ne changent que si la forme des fichiers change. Chaque changement de version est noté dans le journal (`JOURNAL.md`). **Travail sur plusieurs fils de discussion** : toujours repartir de la **dernière archive envoyée par l'auteur** (numéro dans `mogen/__init__.py` et en tête de ce fichier) ; un travail fait sur une base plus ancienne est reporté par différence de fichiers avant toute suite (cas de la 1.2.0). | Choix de l'auteur (option « 0.2.0 »). Un numéro qui dit la maturité, pas le nombre d'étapes ; 1.0 réservé au moment où un document officiel peut être produit et diffusé de bout en bout. Séparer version du logiciel et format des fichiers évite qu'un MOGen plus ancien refuse un document dont la forme n'a pas changé. | 2026-10-29 |
| D54 | **Troisième moteur PDF, à l'essai : ONLYOFFICE Document Builder** (`[conversion_pdf] moteur = "docbuilder"`, chemin `[conversion_pdf] docbuilder` de `docbuilder.exe`, archive zip extraite sans installation, par ex. `outils\Doc builder\`, hors Git). MOGen écrit un script `.docbuilder` dans un dossier temporaire (objet `builderJS` ; chemins en chaînes JavaScript par `json.dumps`, en « / ») : ouvrir la copie du Word, `UpdateAllTOC(false)` puis `UpdateAllTOC(true)` (sommaire puis numéros de page), enregistrer en PDF ; `docbuilder.exe script` lancé depuis le dossier de l'exécutable, sans console, avec le délai commun. La **présence du PDF** fait foi (pas le code de sortie). Pas de repli automatique (D52). **Limite connue et acceptée pour l'essai** : la **version gratuite ajoute un filigrane** à tous les documents produits (documentation d'ONLYOFFICE) ; une licence commerciale le retire ; compiler soi-même a été écarté (gros chantier, filigrane peut-être dans le code). | Demande de l'auteur : Document Builder téléchargé, à essayer comme remplaçant de LibreOffice. Il met à jour le sommaire (LibreOffice ne le fait pas) et rend le format Word nativement. `builderJS` plutôt que `builder` : ce dernier lit ses arguments ligne par ligne sans vrai analyseur (chemins Windows risqués). Le filigrane interdit, en l'état, d'en faire le moteur des documents officiels : à trancher après l'essai. | 2026-11-02 |
| D55 | **Préférences dans l'éditeur** : Fichier › **Préférences…** (Ctrl+,), boîte à trois onglets — **Conversion PDF** (moteur, PowerShell, `soffice.exe`, `docbuilder.exe` avec « Détecter », délai ; lignes affichées selon le moteur ; explication du moteur ; bouton **« Tester la conversion »** : Word d'essai avec un sommaire **non calculé** et trois titres, converti avec les réglages **affichés**, non enregistrés, PDF à ouvrir), **Documents** (pack par défaut, dossier de la bibliothèque, dossier de diffusion), **Apparence** (D56). **Un seul fichier de réglages : `mogen.toml`**, écrit par `config.modifier_configuration` : seules les lignes des réglages **modifiés** changent (ligne active remplacée ; sinon modèle `# clé = …` de la section activé à sa place ; sinon ajout en fin de section ; section ajoutée si absente ; champ vidé = ligne remise en commentaire) ; commentaires, ordre, BOM, fins de ligne et droits du fichier conservés ; texte **relu et contrôlé avant** remplacement atomique (réglage refusé = fichier intact, message, boîte reste ouverte). Chemin choisi dans le dossier de MOGen : écrit **relatif** (D16). Appliqués tout de suite : moteur, délai, dossier de diffusion (onglets ouverts compris), apparence ; **bibliothèque et pack par défaut : au prochain démarrage** (message). | Demande de l'auteur (« onglet préférences » pour le moteur, et réglages utiles). Un second fichier (JSON) aurait créé deux sources pour les mêmes réglages ; `tomllib` ne sait pas écrire et `tomlkit` aurait été une dépendance de plus pour quelques lignes : remplacement ligne à ligne, limité aux clés connues, puis contrôle complet. Pas de `QSettings` (registre Windows, D40). Changer de bibliothèque à chaud mélangerait deux index dans les onglets ouverts. | 2026-11-02 |
| D57 | **Plusieurs types de document par pack** (option « A », fichiers complets) : `structure.yaml` décrit le type **par défaut** ; chaque type supplémentaire a son fichier **complet** `structure-<nom>.yaml` à la **racine** du pack (pas de sous-dossier, rien d'hérité d'un autre fichier), avec `nom: <nom>` (sinon erreur : fichier copié puis oublié). **Un seul `modele.docx`** pour tous les types. Nouvelles clés : `libelle` (nom affiché, ex. « Procédure » ; obligatoire dans un fichier de type, défaut « Mode opératoire » dans `structure.yaml`) et `operatoire.element` (nom de l'élément de la partie opératoire : « Tâche », « Contrôle » ; défaut « Étape » ; affichage seulement, le fichier garde `etapes:`). Le **type d'un document = sa métadonnée `type`** : `Pack.pour_document` donne le pack vu avec ce type (`structure`, `rendu`), le reste du logiciel est inchangé. Type absent ou vide : type par défaut. **Type inconnu d'un pack à plusieurs types : erreur** du document (`TypeInconnu`, ligne de `type:`, types possibles), validation avec le type par défaut, génération impossible. **Pack à un seul type** : ce type quoi qu'il arrive, avertissement du validateur si la métadonnée diffère (comportement d'avant D57). Changement de pack dans l'éditeur : type gardé si le nouveau pack le prévoit, sinon type par défaut du nouveau pack. Champ Word **`{{ libelle_type }}`** (page de garde). `pack verifier` contrôle le modèle Word pour chaque type et liste les types. | Demande de l'auteur : types « procédure » (liste de tâches, titre + texte, qui citent les modes opératoires) et « plan de contrôle » (contrôles en chapitres, sections Moyens de mesure et Éléments à contrôler). Ils diffèrent surtout par les sections et les titres : une seule charte suffit, et la modifier à un seul endroit reste le principe du projet. Fichiers complets (choix de l'auteur) : chacun se lit seul, sans règle de fusion à connaître. La métadonnée `type` existait déjà et figure dans le Word : pas de nouvelle clé dans le fichier du document. Packs à un seul type inchangés : aucun document existant ne change de comportement. | 2026-11-02 |
| D58 | **Figures (étape 20, partie 1)** : une étape a **zéro, une ou plusieurs figures** (`Etape.figures`, liste ; l'attribut unique `figure` disparaît du modèle). Fichier : liste **`figures:`** (`- fichier:` / `titre:` par figure) ; l'ancienne forme **`figure:`** reste lue (une figure) et **reste écrite telle quelle** tant que l'étape garde exactement cette figure (réécriture fidèle D26) ; une deuxième figure fait passer l'étape à `figures:`, le nœud de l'ancienne figure y étant repris avec ses commentaires ; les deux clés à la fois : erreur, aucune figure perdue. **Une légende numérotée par figure** (« Figure 4 – … », champ SEQ). **Disposition par étape** : clé facultative `disposition_figures: dessous` ou `cote` (`modele.DISPOSITIONS_FIGURES`) ; absente = disposition du pack (`rendu.figure.disposition`). Rendu : figure seule = mise en page d'avant ; `dessous` à plusieurs figures = rangées de `rendu.figure.par_rangee` figures (1 à 4, défaut 2), une rangée = un tableau sans bordure **centré**, ligne **non sécable**, colonnes de largeur texte / `par_rangee` (image ≤ `largeur_max` d'une figure seule), images d'une rangée à la **même hauteur** (légendes alignées), paragraphe vide entre deux rangées ; `cote` = blocs à gauche, figures **empilées** à droite. Éditeur : panneau **« Figures »** (liste « Disposition » : « Selon le pack (…) », « Sous le texte », « À côté du texte » ; une carte par figure : miniature de taille fixe, titre, ↑ ↓, « Changer l'image… », « Retirer ») ; ajout par **« + Ajouter des images… »** (plusieurs fichiers), **« Coller une image »** ou **Ctrl+V** dans la zone des figures (capture d'écran ou image copiée → `images/capture-AAAAMMJJ-HHMMSS.png`, même image recollée = fichier réutilisé ; fichiers copiés dans l'Explorateur acceptés), **glisser-déposer** de fichiers ou d'une image ; un ajout = un pas d'annulation, curseur placé dans le titre (obligatoire) de la nouvelle figure ; fichiers de format non accepté : ignorés avec message. Pas de nouvelle dépendance. Un MOGen 0.5 qui ouvre un document à `figures:` signale une clé inconnue (rien n'est perdu en silence) ; `FORMAT_ARCHIVE` inchangé (la forme de l'archive ne change pas). | Choix de l'auteur : plusieurs figures par étape, disposition « dessous » par défaut modifiable étape par étape, une légende par image, coller / glisser. Garder `figure:` pour une figure évite de réécrire les documents existants sans raison. Un tableau par rangée permet de centrer la dernière rangée incomplète ; la même hauteur dans une rangée aligne les légendes. Parties suivantes décidées (options retenues par l'auteur) : retouches et annotations **non destructives** (image d'origine intacte, description dans le YAML, image calculée au rendu par Pillow), couleur libre avec palette pré-enregistrée, police du texte des annotations fournie **dans le pack** (§11). | 2026-11-03 |
| D59 | **Retouche des figures (étape 20, partie 2)**, non destructive : le fichier image n'est jamais modifié. Par figure : `rotation:` (0, 90, 180, 270 degrés, **sens horaire** ; quarts de tour seulement) et `recadrage: [gauche, haut, droite, bas]` (fractions de l'image **tournée**, 4 décimales, liste sur une ligne) ; clés écrites seulement si elles servent ; valeur refusée = erreur du lecteur, valeur conservée. Tourner une figure fait suivre le recadrage (`edition.tourner_recadrage`) ; changer d'image remet rotation et recadrage à zéro. **Orientation EXIF ignorée** partout (pixels tels qu'enregistrés) : une image qui porte une orientation EXIF est réécrite sans elle pour le Word (sinon Word ou LibreOffice pourraient l'appliquer et différer de l'aperçu). **Réduction au rendu** : image ramenée à `rendu.figure.resolution` dpi (défaut 200 ; 0 = jamais ; 72 à 600) à sa taille imprimée, si elle dépasse de plus de 15 % la taille utile ; JPEG réécrit en JPEG qualité 90, autres formats en PNG ; image sans retouche ni réduction : fichier d'origine inséré tel quel. Module `images.py` (Pillow, seule nouvelle dépendance) ; images calculées dans un dossier temporaire supprimé après la génération. Éditeur : bouton **« Retoucher… »** de chaque carte → fenêtre `gui/retouche.DialogueRetouche` (↺ 90° / ↻ 90°, rectangle tracé, déplacé ou redimensionné à la souris par 8 poignées, **proportions** Libre / 4:3 / 3:4 / 16:9 / Carré, « Image entière », taille gardée en pixels) ; miniature de la carte = image retouchée ; mention « tournée de 90°, recadrée » ; une retouche = un pas d'annulation. Les proportions sont une aide au tracé, non enregistrée ; un rectangle couvrant (presque) toute l'image vaut « pas de recadrage ». | Choix de l'auteur : quarts de tour (pas d'angle libre : pas de fond à inventer), EXIF ignoré, recadrage libre ou à proportions, réduction des photos au rendu. Fractions plutôt que pixels : le recadrage reste juste si la photo est remplacée par la même à une autre résolution. Réduire seulement l'image du Word garde l'original pour une autre mise en page (disposition « côté », autre pack). | 2026-11-03 |
| D60 | **Annotations des figures (étape 20, partie 3)** : cercle (ellipse inscrite dans un cadre), rectangle, trait, flèche, texte d'une ligne, **non destructives**. Fichier : liste `annotations:` de la figure, chaque annotation `forme`, `points` (fractions de l'image **d'origine** : 2 points — coins du cadre, ou début et fin — ou 1 pour le texte, coin haut gauche ; listes sur une ligne, 4 décimales), `couleur` (« #RRGGBB »), `epaisseur` (formes) ou `texte` + `taille` (texte) ; épaisseur et taille en **fractions de la diagonale de l'image retouchée** (5 décimales). Annotation mal formée : erreur du lecteur, non lue, **conservée** dans le fichier. Points dans le repère de la photo d'origine : les annotations **suivent** toute rotation ou tout recadrage ultérieur ; une annotation sortie du recadrage reste enregistrée, non dessinée. Changer d'image retire les annotations (avec rotation et recadrage). **Géométrie commune** (`annotation.py`, sans dépendance : repères, `primitives` en pixels — ellipse, rectangle, ligne, polygone de la pointe, texte) dessinée par Pillow pour le Word (`images.dessiner_annotations` : calque transparent suréchantillonné ×3 puis réduit, pour des bords lissés ; ellipses et rectangles élargis d'une demi-épaisseur pour un trait centré comme Qt) et par Qt pour l'éditeur (`retouche.dessiner_primitives`) : **l'image de l'éditeur est celle du Word et du PDF** (testé pixel à pixel, écart moyen < 4/255). Image annotée plus petite que sa taille utile : agrandie à `resolution` avant dessin. Pack : `rendu.figure.palette` (1 à 16 couleurs, la première par défaut ; défaut : sarcelle, rouge, anthracite, blanc, jaune, bleu) et `rendu.figure.police` (fichier .ttf / .otf / .ttc **dans le dossier du pack**, chemin relatif ; vérifié au chargement ; sans police : outil Texte grisé, génération refusée pour un texte d'annotation). Qt reprend **famille, graisse et style du fichier** de police (`QRawFont`) : sinon il prendrait la version normale de la famille. Pack exemple : `polices/DejaVuSans-Bold.ttf` (licence libre jointe). Éditeur : la fenêtre « Retoucher… » devient **« Retoucher et annoter »** : outils Recadrer, Sélection, Cercle, Rectangle, Trait, Flèche, Texte ; palette du pack + « Autre… » (couleur libre) ; épaisseur et taille du texte de 1 à 20 (pas de 0,002 et 0,005 de la diagonale) ; sélection, déplacement, points de contrôle, double-clic pour modifier un texte, Suppr ; image recadrée affichée pendant l'annotation ; miniature de la carte annotée ; OK = un pas d'annulation, Annuler = rien ne change. *Couleur des annotations : un seul bouton « Couleur » à menu (palette du pack en grille, « Autre couleur… »), icône témoin de la couleur en cours, comme l'éditeur de schéma (1.5.2, demande de l'auteur ; avant : palette étalée dans la rangée des réglages). `retouche.menu_palette`, `retouche.icone_couleur` (commune avec `schema_bloc`).* | Choix de l'auteur : palette dans le pack, couleur libre en plus, unités relatives à l'image (ce que montre MOGen est ce que donnent le Word et le PDF), annotations qui suivent les retouches, même fenêtre que la retouche, police fournie par le pack. Un seul calcul géométrique pour deux moteurs de dessin : seul moyen sûr d'avoir la même image. | 2026-11-03 |
| D61 | **Liste « Type » des métadonnées** (suite de D57) : le champ « Type » du panneau Métadonnées est une **liste déroulante des types du pack** du document (`OngletDocument.types_document`, libellé et nom : « Procédure (procedure) ») ; une valeur inconnue du pack ou vide est montrée en tête (« fiche (inconnu du pack) ») ; choisir un type = un pas d'annulation, arbre et panneaux refaits (sections, nom des éléments). « Nouveau document » : liste « Type » d'après le pack choisi, **masquée** si le pack n'a qu'un type ; le document naît avec les règles du type choisi. | Demande de l'auteur : la liste existait dans une version de travail et s'était perdue (l'archive 0.6.0 ne l'avait pas). Choisir dans une liste évite les fautes de frappe sur un nom de type. | 2026-11-03 |
| D62 | **Fond des textes d'annotation** et **nom des éléments selon le type**. (1) Annotation de texte : clé `fond: "#RRGGBB"` (absente = sans fond) ; rectangle plein derrière le texte, marge de 0,2 × la taille du texte ; un nouveau texte a un **fond blanc** par défaut ; fenêtre : case « Fond » et bouton de couleur (boîte de couleur, palette du pack proposée). Le cadre du fond est mesuré **par Pillow avec la police du pack** (`images.mesureur`) dans le Word **et** dans l'éditeur (`retouche.mesureur_police`, paramètre `mesurer` de `annotation.primitives`) : même taille des deux côtés (testé pixel à pixel). (2) Éditeur : le nom de l'élément du type (`operatoire.element` : Étape, Tâche, Contrôle…) remplace « Étape » partout : arbre (« Tâche 2.1 · Titre », comme « Chapitre 2 · Titre » ; racine « Tâches (n) »), panneau (« Tâche 2.1 »), bouton « + Tâche » et infobulles, pastilles de référence (« tâche 1 · … »), menu « → Tâche », question de suppression, barre d'état ; titre provisoire « Nouvelle étape » ou « Tâche à titrer ». `Structure.element_pluriel` (« s » ajouté sauf après s, x, z) et `element_minuscule`. (3) Word : formats **absents** du fichier de structure déduits de l'élément : `format_titre_etape` « Tâche {numero} – {titre} », `format_titre_etape_sans_titre` « Tâche {numero} », `format_reference` « tâche {numero} » (inchangés pour « Étape »). (4) **Défaut corrigé** dans `pack._lire_operatoire` : pour un type à niveaux de groupes, le nom de l'élément était écrasé par la définition du dernier niveau (même nom de variable dans la boucle). Les messages du validateur disent encore « l'étape n » (accord en genre à prévoir). | Demandes de l'auteur : le fond est important pour la lisibilité du texte sur une photo ; titres « Tâche x.x, Contrôle x.x ou Étape x.x » selon le type. | 2026-11-03 |
| D63 | **Filigrane « BROUILLON »** : un Word (et donc son PDF) généré pour une révision **non diffusée** porte un filigrane diagonal gris clair « BROUILLON » sur toutes les pages (`rendu_docx.ajouter_filigrane` : forme VML « texte en arc » de type 136, comme le filigrane de Word, placée dans chaque en-tête défini — courant, première page distincte, pages paires —, centrée sur la page, tournée de 315°, derrière le contenu, police du style Normal du modèle). Décision : `diffusion.est_brouillon(dossier_diffusion, document)` = la révision courante n'a pas de copie figée dans le dossier de diffusion (sans dossier réglé : toujours brouillon). Appliquée par l'éditeur (Générer le Word, Générer le PDF ; mention dans la barre d'état) et par la ligne de commande (`generer`, mention dans le message) ; la **diffusion** produit toujours les documents officiels **sans** filigrane ; une révision déjà diffusée, régénérée, n'en a pas. `generer_docx(…, brouillon=False)` par défaut : chaque appelant passe la valeur explicitement. Pas de champ dans le modèle Word, pas de réglage dans le pack. | Demande de l'auteur : mention « brouillon » visible sur tout document non diffusé ; choix : filigrane seul, pas de mention pour une révision déjà diffusée. Une forme ancrée sur la page ne change pas la mise en page du modèle. Limite : une photo pleine largeur cache le filigrane à son emplacement (il est derrière le contenu, comme dans Word). | 2026-11-03 |
| D64 | **Nouveau format de référence** (remplace le format de D48) : **2 à 4 lettres majuscules** (A–Z) puis **2 ou 3 chiffres**, sans séparateur (`PRO12`, `PRO012`, `MO07`, `ABCD999` ; refusés : `PRO-012`, `pro012`, `A001`, `ABCDE001`, `PRO1`, `PRO0012`, `PRO1000`, `PRO00`). **`PRO12` et `PRO012` sont le même document** : comparaison sur le préfixe et la **valeur** du numéro, majuscules ignorées (`bibliotheque.cle_reference`, utilisée pour les doublons, les documents cités `[[doc:…]]` et le regroupement de l'import). Numérotation automatique : numéro **toujours écrit sur 3 chiffres** (`PRO013` même après `PRO12`) ; **999 au plus** par préfixe : au-delà, `prochaine_reference` rend `None`, `numeros_epuises(prefixe)` ; « Nouveau document » refuse avec un message, les options et `mogen.bat bibliotheque numerotation` affichent « épuisé ». Proposition de correction : chiffres tapés gardés s'ils sont 2 ou 3 (`pro-12` → `PRO12`), sinon forme sur 3 chiffres (`MO_5` → `MO005`, `PRO0012` → `PRO012`). Hors format : toujours un simple avertissement ; les références des anciens documents de 5 lettres ou plus, ou de 4 chiffres, passent hors format. `formater_reference` lève `ValueError` hors de 1 à 999. | Choix de l'auteur : se fixer sur le format des références de son entreprise, celui des documents existants à importer (D65). Comparer la valeur du numéro évite qu'un simple zéro devant crée deux fiches pour un même document. | 2026-11-03 |
| D65 | **Documents existants hors MOGen** (étape 21, partie 1 ; module `existants.py`) : rendre **citables, comptés pour les doublons, et ouvrables** les modes opératoires Word / PDF déjà écrits, **sans les refaire ni les modifier**. Réglage du poste : `mogen.toml`, `[bibliotheque] dossiers_existants = ['\\serveur\MO', 'D:\Anciens']` (liste ; local écrit relatif s'il est dans le dossier de MOGen, serveur absolu ; Préférences › Documents : liste « Documents existants », Ajouter… / double-clic pour taper un chemin / Retirer ; appliqué tout de suite à la bibliothèque de la fenêtre, `Bibliotheque.dossiers_existants`). **Import** (volet Bibliothèque › « Importer… », ou `mogen.bat bibliotheque importer`) : bibliothèque actualisée, dossiers palpés avec leurs sous-dossiers (`.pdf`, `.docx`, `.doc` ; `~$…` et fichiers cachés ignorés), **référence et titre lus dans le nom** `Titre - REF.ext` ou `Titre -REF.ext` (coupé au **dernier** tiret ; référence au format D64 exigée ; contenu des fichiers jamais lu) ; une **fiche « épouvantail »** par référence : `<bibliothèque>/Documents existants/PRO020.mogenref` (nom sur 3 chiffres ; YAML commenté : `reference` telle qu'écrite, `titre`, `titre_lu`, `indice` à saisir à la main, facultatif, `fichiers` = chemins d'origine, relatifs à la bibliothèque s'ils y sont, sinon absolus) ; Word et PDF d'une même référence (ou PRO12 / PRO012) = **une seule fiche**. **Règles** : référence déjà portée par un document MOGen → rien créé (« déjà dans MOGen ») ; réimport : titre et fichiers relus, **indice et titre corrigé gardés** (titre corrigé = différent de `titre_lu`) ; fichier d'origine disparu → fiche **gardée**, avertissement « fichier d'origine introuvable » (`Fiche.avertissement`) ; dossier inaccessible → signalé, ses fiches intactes ; noms non reconnus, titres différents pour une même référence (titre du fichier le plus récent), doublon MOGen + épouvantail → listés au bilan (`RapportImport.resume`, `details`). **Index** : `Fiche.nature = "existant"` (`est_existant`), `revision` = indice ; `actualiser` indexe aussi les `.mogenref` ; `Bibliotheque.relire(fichiers)` (une écriture pour tout l'import) ; un épouvantail compte pour l'unicité (message « document existant … hors MOGen », `decrire_fiche`), la numérotation automatique, `[[doc:…]]` et la recherche. **Catalogue** : lignes en italique, indice dans « Rév. », grisées si l'origine a disparu ; **double-clic = fichier d'origine ouvert dans son application** (Word de préférence, sinon PDF ; `ouvrir_fichier_systeme`, `QDesktopServices`) ; clic droit : ouvrir le Word / le PDF / le dossier, **« Modifier la fiche… »** (`DialogueFicheExistant` : titre — vide = titre lu —, indice ; commentaires du fichier gardés, `existants.modifier_existant`). Créer ou enregistrer un document MOGen à la référence d'un épouvantail : **refusé** (doublon) avec un message qui explique de supprimer d'abord la fiche — **partie 2** : proposer le remplacement (nouvelle version exigée, indice suivant proposé, objet « Reprise dans MOGen de PRO012 indice B », épouvantail supprimé). | Choix de l'auteur : outil qui palpe des dossiers réglés dans les préférences (`mogen.toml`, car une lettre de lecteur réseau dépend du poste), fiche épouvantail dans la bibliothèque avec référence, titre et indice facultatif saisi à la main ; mise à jour d'un document existant en remplaçant simplement son fichier ; épouvantail supprimé au remplacement par un `.mogen`. Lire le nom plutôt que le contenu : fiable et rapide (les propriétés internes des Word et des PDF sont rarement remplies). Pas de création pour une référence déjà dans MOGen : sinon le vieux Word resté sur le serveur ferait revenir l'épouvantail à chaque import. Chemins absolus pour un serveur : seule exception à D16, réparée par chaque import. Format de l'index inchangé (`FORMAT_INDEX = 1`) : un MOGen plus ancien ignore les clés nouvelles et retire les épouvantails à son « Actualiser ». | 2026-11-03 |
| D66 | **Couleur du texte des blocs** et **palette commune élargie**. Balisage `{#RRGGBB}texte{/}` (règle 8 de `balisage.py` : seules ces deux formes exactes sont du balisage ; pas d'imbrication, une nouvelle couleur remplace la précédente ; indépendante des styles ; une référence ne prend pas la couleur ; couleur non fermée = erreur ; `\{` échappe une accolade) ; `Segment.couleur` (« #RRGGBB » majuscules, ``None`` = couleur du style Word du bloc) ; le **code exact** est enregistré dans le document (choix de l'auteur : changer la palette du pack ne modifie pas les documents existants). Word : couleur du run. Éditeur : bouton **« A »** de chaque bloc → grille de la **palette du pack**, « Autre couleur… » (couleur libre), « Couleur du style » ; les pastilles ne sont pas colorées ; la couleur est gardée au copier-coller entre blocs. **Palette commune** : clé `rendu.palette` (1 à 32 couleurs), la **même** pour le texte des blocs et les annotations des figures ; l'ancienne place `rendu.figure.palette` (D60) reste lue (les deux à la fois : erreur). **Palette par défaut élargie** (22 couleurs) : sarcelle #0E7C86 (couleur d'identité de MOGen) et anthracite #263238, gris, blanc, puis des couleurs vives de tout le cercle des teintes (rouge, cramoisi, rose, magenta, violet, indigo, bleu, ciel, cyan, turquoise, vert, vert vif, anis, olive, jaune, ambre, orange vif, brun) ; même liste, commentée, dans le pack exemple. Pas de surlignage. | Demande de l'auteur : mettre en évidence des éléments et leur donner une identité de couleur dans tout le document, avec la palette des images ; choix : code #RRGGBB dans le document, palette + couleur libre, couleur du texte seule. Une palette unique garde texte et figures cohérents ; les couleurs vives couvrent toutes les teintes pour distinguer plusieurs éléments. Limite : du jaune ou du blanc sur fond blanc est peu lisible (au rédacteur de choisir). | 2026-11-04 |
| D67 | **Liste des documents de référence** : une section du pack peut porter `references: true` (`DefinitionSection.references`) ; dans cette section, l'éditeur propose le bouton **« + Liste des documents de référence »** (puis « Mettre à jour la liste… » une fois le bloc présent). Le bouton insère, ou met à jour, un bloc **liste à puces** marqué `genere: references` (`Bloc.genere`, `modele.BLOCS_GENERES`) : une ligne par document cité par `[[doc:…]]` dans tout le document, hors bloc de liste lui-même, sans doublon (PRO12 = PRO012, D64), triés par préfixe puis numéro ; chaque ligne = la référence (vraie référence `[[doc:…]]`, style des renvois dans le Word) + « — titre » lu dans la **bibliothèque** (documents MOGen et documents existants D65 ; inconnu : référence seule). Le bloc garde son type et son nœud à la mise à jour ; il reste **modifiable** à la main (remplacé à la mise à jour suivante ; repère « liste des documents de référence » sur sa carte). Le validateur **avertit** si la liste n'est plus à jour (documents à ajouter, documents plus cités). Word : liste sur **deux colonnes** (tableau sans bordure à deux colonnes égales, première moitié à gauche, seconde à droite ; préfixe du type de bloc à gauche seulement) — pas de colonnes Word, qui demanderaient des sauts de section (en-têtes, filigrane, pagination). Module `liste_references.py` (sans Qt) : `references_citees`, `contenu_liste`, `mettre_a_jour`, `ecarts`, `bloc_liste`. Pack exemple et `STRUCTURE_PAR_DEFAUT` : section `documents-reference` « Documents de référence » marquée. | Demande de l'auteur : bouton qui insère / actualise, référence + titre, deux colonnes pour ne pas prendre trop de place, clé de section dans le pack. Liste faite de vraies références : contrôlées (introuvable signalé) et mises en forme comme les autres. Limite : dans l'éditeur, la pastille affiche déjà le titre, qui apparaît donc deux fois sur la ligne (une seule fois dans le Word). | 2026-11-04 |
| D68 | **Schémas blocs** (partie 1 : blocs, flèches droites accrochées, texte, rendu Word). Un schéma est un **bloc** (`type: schema` + clé `schema:` ; `modele.TYPE_BLOC_SCHEMA`, nom **réservé** : un pack ne peut pas définir un type de bloc « schema ») placé dans une **étape**, l'**introduction de la partie opératoire** ou l'**introduction d'un chapitre** (bouton « + Schéma » de ces panneaux ; pas dans les sections, mais un schéma écrit à la main dans une section est lu et rendu). Modèle autonome `Schema(elements, liaisons, titre)` — sans lien au bloc ni au document, pour une future **bibliothèque de schémas** — ; `ElementSchema(identifiant, forme, x, y, largeur, hauteur, texte, couleur, fond)` en **millimètres à la taille imprimée**, formes `rectangle`, `arrondi` (bouts en demi-cercle : début / fin), `losange` (décision), `cercle` (ellipse du cadre), `texte` (libre, sans contour) ; `LiaisonSchema(de, vers, couleur)` **sans coordonnées** : la flèche va du bord du départ au bord de l'arrivée sur la droite des centres, recalculée à chaque dessin (elle suit les éléments). Texte simple (pas de balisage), centré, retours à la ligne gardés, lignes trop longues coupées aux espaces. Couleur absente = anthracite (`#263238`, non écrite) ; fond absent = sans fond ; nouvel élément : fond blanc. **Géométrie commune** `schema.py` (comme D60) : bords exacts par dichotomie sur un test « point dans la forme », coupure du texte faite à une **échelle de référence fixe** (mêmes lignes à tout zoom et dans le Word), mesure par Pillow avec la police du pack des deux côtés, cadre = éléments + textes + flèches + marge ; dessin Pillow (`images.dessiner_primitives`, commun avec les annotations) et Qt (`retouche.dessiner_primitives`) : **l'aperçu de l'éditeur est l'image du Word** (testé pixel à pixel). Charte fixe en mm (texte 10 pt, trait 0,35 mm, pointe 2,6 mm), police = `rendu.figure.police` du pack (sans police : éditeur utilisable avec une mesure approchée, génération refusée si un élément a du texte). Ordre de dessin : formes fermées, flèches, puis textes libres (un libellé à fond blanc posé sur une flèche la masque). Word : **PNG 300 dpi à fond transparent** (le filigrane D63 reste visible), style de paragraphe des figures, à la **taille naturelle**, réduit seulement s'il dépasse la largeur disponible (zone de texte, ou colonne des blocs en disposition `cote`) ou la hauteur maximale des figures ; **légende facultative** (`schema.titre`) numérotée « Figure n – … » dans la même suite que les figures. Éditeur : carte `CarteSchema` (aperçu = image du Word, taille en mm, « plus large que la page » signalé, légende, ↑ ↓ ⧉ ✕, « Modifier le schéma… », double-clic sur l'aperçu) ; fenêtre `gui/schema_bloc.DialogueSchema` : outils Sélection, Rectangle, Arrondi, Losange, Cercle, Texte, Flèche ; poser d'un clic (taille par défaut) ou en glissant ; texte demandé à la pose, double-clic / Entrée / F2 pour le modifier ; déplacer ; redimensionner par les 4 coins ; flèche en glissant d'un élément à un autre (double ou vers soi refusée) ; choix d'une flèche au clic ; Suppr (un élément part avec ses flèches) ; couleurs du trait et du fond (palette du pack, « Autre couleur… », « Sans fond ») appliquées à la sélection et aux éléments suivants ; zoom ; **positions et tailles arrondies au millimètre** et gardées positives ; repère de la **largeur de la page** (lue dans `modele.docx`, `rendu_docx.largeur_texte_mm`) ; **Ctrl+Z / Ctrl+Y propres à la fenêtre** ; OK = un seul pas d'annulation du document, Annuler = rien ne change ; « + Schéma » n'ajoute le bloc qu'après OK avec au moins un élément. Validateur : schéma vide, identifiant en double, liaison vers un élément absent ou vers lui-même, texte libre vide (erreurs) ; liaison en double (avertissement). Lecteur : élément ou liaison mal formés signalés, non lus, **conservés** dans le fichier (comme D60). Pas de nouvelle dépendance ; `FORMAT_ARCHIVE` inchangé. **Ajustement 1.4.1** (demande de l'auteur : « mal à visualiser le cadrage ») : la zone de dessin **a la largeur de la page** (largeur de la zone de texte du modèle Word ; 170 mm si le modèle est illisible), bande blanche avec bords et **axe central** en pointillé, marges grises ; l'échelle suit la largeur de la fenêtre : **défilement vertical seulement**, plus de zoom ; éléments gardés dans la page à la souris (pose, déplacement, redimensionnement) ; boutons **« Centrer »** (élément choisi sur l'axe) et **« Centrer le schéma »** (ensemble, positions relatives gardées) ; outils sur deux rangées (fenêtre utilisable à 700 px de large). L'image du Word et l'aperçu de la carte sont cadrés par `schema.cadre_page` : **toute la largeur de la zone de texte** (x de 0 à la largeur de la page) et la **hauteur du contenu** — la place d'un élément dans l'éditeur est sa place sur la page ; contenu qui déborde de la page (au-delà de la marge du cadre) : cadre élargi, image réduite pour tenir, mention sur la carte ; en disposition `cote`, l'image (largeur de page) est réduite à la colonne des blocs. | Choix de l'auteur : éditeur graphique maison, schéma considéré comme un bloc, formes et flèches accrochées, PNG haute résolution, schéma propre au document avec bibliothèque prévue. Millimètres plutôt que fractions : le schéma n'a pas d'image de référence, et la taille saisie est celle imprimée (texte lisible, pas d'agrandissement). Flèches sans coordonnées : déplacer un bloc ne casse rien. Fond transparent : rien de la page n'est masqué hors des formes. Parties suivantes (§11) : flèches à angles droits, libellés de flèche, grille magnétique, alignement ; puis copier-coller, sélection multiple, styles d'éléments du pack. | 2026-11-04 |
| D69 | **Exemples livrés = vitrine ; données des tests séparées** (1.4.2). `exemples/` contient trois documents : **`EXP001`** (mode opératoire : toutes les fonctionnalités d'un document — sections, listes, encadrés, mise en forme, couleurs, références à une étape et à un document, liste des documents de référence, introduction avec schéma bloc, étape hors chapitre, chapitres, plusieurs figures, disposition par étape, rotation, recadrage, annotations des cinq formes, visas complets), **`EXP002`** (procédure : second type du pack, tâches, chapitres numérotés par niveau, indice en nombres, tâche sans titre, schémas dans un chapitre et dans une tâche, approbateur vide), **`EXP099`** (vitrine du validateur : une faute par contrôle du lecteur et du validateur, chacune annoncée par un commentaire « erreur : » / « avertissement : » ; aucune erreur bloquante, qui masquerait les autres). EXP001 et EXP002 se citent l'un l'autre. Image de substitution unique `carter.jpg` (choix de l'auteur). Pack `exemple` enrichi pour la démonstration : chapitres dans le mode opératoire (`etapes_hors_groupe: true`, numérotation continue, étapes en Titre 3), type **`procedure`** (`structure-procedure.yaml` : Objet obligatoire, « Tâche », chapitres obligatoires, `par_niveau`, indices en nombres, figures à côté), page de garde `{{ libelle_type }}`. Les **tests** n'utilisent plus `exemples/` ni `packs/exemple` : anciens exemples `PRO-012` / `PRO-099` et **copie figée** du pack d'avant la refonte dans **`tests/donnees/`** (`exemples_mogen.DOSSIER_PACKS_TEST`) ; les exemples livrés ont leurs propres tests (`test_exemples.py` : aucun diagnostic pour EXP001 / EXP002, chaque fonctionnalité annoncée présente, Word générable, chaque famille de contrôle présente dans EXP099, ouverture dans l'éditeur). | Demande de l'auteur : deux documents qui donnent un aperçu de toutes les fonctionnalités, références EXP001, EXP002 et EXP099. Séparer vitrine et données des tests laisse les exemples évoluer avec le logiciel sans casser des centaines d'assertions (lignes des diagnostics, règles du pack) ; `test_exemples.py` garantit en retour que la vitrine reste juste. | 2026-11-04 |
| D70 | **Identité visuelle de l'éditeur** (1.5.0, partie 1). **Couleur d'identité sarcelle `#0E7C86`** propre à MOGen (la charte du pack de l'entreprise ne concerne que le Word). Toutes les couleurs de l'interface dans `gui/apparence.py` : deux objets `Teintes` (`TEINTES_CLAIR`, `TEINTES_SOMBRE` : fond, base, bord, textes, icône, accent, accent vif, sélection, survol, erreur, avertissement) d'où sont déduites la palette Qt et la **feuille de style de l'application** (`feuille_de_style` : boutons arrondis, bouton principal en aplat sarcelle via la propriété `principal` / `marquer_principal`, onglets à filet sarcelle, arbre et listes à sélection claire, en-têtes de tableaux, barres de défilement fines, croix des onglets ; aucune taille de police ; listes déroulantes et compteurs non habillés, sinon leur flèche disparaît). **Style Fusion dans les deux thèmes** (`STYLE_INTERFACE`) ; `style_de_base` donne son nom malgré la feuille de style. **Icônes Lucide** (licence ISC, fichier `gui/icones/LICENCE-lucide.txt`) : seules les icônes utilisées sont copiées dans `gui/icones/` ; `gui/icones.py` : `icone(nom, role)` avec des **noms MOGen** (`FICHIERS` : « nouveau », « chapitre »…), rôles « normal », « accent », « blanc », « erreur », « avertissement » ; couleur décidée **au dessin** (`QIconEngine`) : un changement de thème recolore les icônes déjà posées ; élément désactivé atténué ; image nette à toute échelle d'écran ; icône inconnue = icône vide. Icônes posées : actions et menus, barre au-dessus de l'arbre (ajouts : icône « + » et nom, propriété `mogen_ajout` ; ⧉ ✕ ↑ ↓ en icône seule), cartes de blocs (↑ ↓ ⧉ ✕, listes • et 1. en icône seule, texte gardé pour les lecteurs d'écran et les tests), boutons d'ajout (le « + » des textes devient l'icône : « Ajouter un bloc », « Schéma », « Ajouter des images… », « Liste des documents de référence »), figures, historique, bibliothèque (loupe du champ de recherche), outils des éditeurs de schéma et de retouche (symboles ▭ ◇ ○ remplacés par des icônes), lignes de l'arbre (chapitres et titres de groupe en sarcelle), diagnostics. **Logo** `gui/icones/mogen.svg` (feuille à étapes numérotées sur fond sarcelle, dessin propre au projet) : fenêtres et À propos ; `mogen.ico` fourni pour un raccourci ou un lanceur `.exe` ; `application.declarer_application_windows` donne à MOGen sa propre entrée dans la barre des tâches (sans registre ni droits). **Le panneau d'édition garde sa présentation structurée** (cartes, bandeaux de type) : pas de rendu imitant le Word (choix de l'auteur, la clarté de l'éditeur prime). | Demande de l'auteur (« embellir le logiciel »). Couleur choisie par l'auteur sur captures d'un prototype appliqué à sa 1.4.2, parmi sarcelle, bleu acier et indigo : la sarcelle se distingue du bleu des références et du rouge / orange des blocs de sécurité. Fusion partout : seule façon d'obtenir sous Windows le rendu des captures (les styles natifs ignorent la palette et une partie de la feuille de style). Lucide : trait fin homogène, recolorable, rien à installer (QtSvg est inclus dans PySide6-Essentials). Couleurs réunies en un seul endroit : un changement de teinte ne touche qu'un fichier. Coût mesuré de la feuille de style : environ 25 ms de plus par changement d'élément dans l'arbre, environ 0,5 s pour un changement de thème avec trois documents ouverts. | 2026-11-05 |
| D71 | **Identité visuelle, partie 2** (1.5.1) : page d'accueil, état des révisions, diagnostics. **Accueil** (disposition choisie par l'auteur) : en-tête (logo, nom, « Nouveau document… » principal, « Ouvrir… ») ; **bibliothèque à gauche sur un tiers** de la largeur (`PanneauBibliotheque(…, compact=True)` : recherche seule sur sa ligne, colonnes Date et Dossier masquées et reprises dans l'infobulle) ; **fichiers récents à droite sur deux tiers**, en **cartes** (`CarteRecent`, deux par rangée : référence et « Rév. X du JJ/MM/AAAA », titre sur deux lignes au plus, état, dossier ; lues dans le `.mogen` sans l'extraire ; fichier absent grisé « introuvable » ; clic, Espace ou Entrée rouvrent ; message sans fichier récent). **État d'une révision** (`diffusion.etat_revision(dossier, référence, indice)` : « diffusee » si la copie figée existe dans le dossier de diffusion, D49 ; sinon « brouillon », aussi sans dossier réglé) affiché en **pastille + texte** (vert « Diffusée », gris « Brouillon » ; `icones.pastille`) dans la **colonne « État »** de la bibliothèque (dernière colonne ; « Existant » pour une fiche hors MOGen), sur les **cartes** et dans la **barre d'état** d'un document ouvert (« Rév. B · Brouillon »). **Diagnostics** : titre cliquable (chevron) qui replie / déplie la liste ; **repliée d'office sans problème** (la place va au panneau), **dépliée d'office au premier problème**, choix de l'utilisateur gardé entre les deux ; **pastille rouge (erreur) ou orange (avertissement)** dans le coin de l'icône des lignes de l'arbre concernées (`icone(nom, role, marque)`, `OngletDocument.gravites_par_element`, infobulle) ; **compteurs** « ✕ n » et « ⚠ n » dans la barre d'état (grisés à zéro, clic = liste dépliée, `montrer_diagnostics`). Le texte de la barre d'état ne répète plus le bilan ni « révision diffusée ». | Choix de l'auteur parmi les pistes proposées (accueil, état, diagnostics) ; il a choisi lui-même la disposition de l'accueil (bibliothèque 1/3, récents 2/3) et les trois emplacements de l'état. La couleur ne porte jamais seule le sens (texte à côté de chaque pastille). État calculé par un simple test de fichier : aucune lecture de document, liste immédiate. | 2026-11-05 |
| D72 | **Changement de langue** (partie 1 : mécanisme ; choix de l'auteur). **Français et anglais** pour l'instant. Réglage `langue` de `mogen.toml`, section `[interface]`, valable aussi pour la ligne de commande : `auto` (défaut), `fr`, `en`. **`auto` = langue de l'interface de Windows si MOGen la connaît, sinon anglais** (`traduction.resoudre_langue` ; Windows : `GetUserDefaultUILanguage`, ailleurs `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`). Choix dans **Préférences › Apparence › Langue** (noms des langues jamais traduits : « English », « Français ») ; pris en compte **au prochain démarrage** (annoncé dans la barre d'état). **Français = langue source** : textes écrits en français dans le code, aucun fichier pour le français, un texte sans traduction s'affiche en français. **Deux mécanismes** : *interface* = outils de Qt fournis avec PySide6 (`self.tr`, `QCoreApplication.translate("Contexte", …)`, `QT_TRANSLATE_NOOP` pour les constantes ; `interface.ts` rempli dans Qt Linguist → `interface.qm` ; boutons standard de Qt traduits par `qtbase_fr.qm` de PySide6, en anglais d'origine) ; *cœur* = **gettext** de la bibliothèque standard (`traduction._`, `N_` pour les constantes, `ngettext` ; `mogen.po` → `mogen.mo`), car le cœur ne dépend pas de Qt ; **Babel** (pip) seulement pour extraire et compiler. Un dossier par langue, `mogen/traductions/<code>/` ; une langue est **disponible dès que son dossier existe** (en ajouter une : `traductions.bat ajouter de`, sans code). Outil `outils/traductions.py` (`traductions.bat extraire / editer / compiler / verifier / ajouter`) ; les commentaires `#:` du code, que lupdate prendrait pour des notes au traducteur, sont retirés du `.ts`. Langue installée **seulement aux vrais points d'entrée** (`mogen/__main__.py`, `gui/application.py` via `gui/langue.py`), jamais dans `cli.main` : les tests voient toujours le français. `tests/test_traductions.py` : chaque texte du code est dans les fichiers de chaque langue et traduit, fichiers compilés à jour, pas de `_` masqué ni de texte variable (f-string) donné à une fonction de traduction. **Ne se traduisent pas** : noms des commandes et options de la ligne de commande, clés des fichiers YAML et TOML, textes venant d'un pack, documents Word (leur langue est celle du pack). Formats régionaux (dates, nombres) inchangés. *Partie 2 (1.7.0) : tous les textes de `mogen/gui` marqués (outil de transformation du code qui garde la mise en forme, puis relecture) et traduits en anglais ; constantes de module et de classe marquées `QT_TRANSLATE_NOOP` et traduites à l'usage (`_traduire` dans `panneaux` et `dialogue_preferences`, `texte_doublon_existant`, `libelle_etat`…) ; valeurs par défaut d'arguments remplacées par `None` puis traduites dans le corps ; listes dont le texte servait de clé (proportions de la retouche) passées aux données de ligne ; pluriels en deux textes (« 1 document » / « {nombre} documents ») et non par `%n` de Qt (le français, langue source sans fichier, afficherait « 2 document(s) ») ; modules de l'interface écrits sans Qt (`gui/localisation.py`) traduits par gettext comme le cœur, d'où l'extraction gettext sur tout le package ; textes du cœur affichés par l'interface traduits dès la partie 2 (`diffusion.ETATS_REVISION`, `conversion_pdf.NOMS_MOTEURS`) ; lettres des boutons de mise en forme G / I / S → B / I / U (2ᵉ argument de `tr` pour le traducteur). Restent en français, par principe : textes venant du pack (nom de l'élément « Étape », titres de sections, types de blocs), contenu des documents.* *Partie 3 (1.8.0) : tous les textes du cœur marqués `_` (diagnostics du lecteur, du validateur, du balisage, des packs, du rendu Word ; erreurs de configuration, d'archive, de bibliothèque, de conversion PDF, de diffusion, d'import des documents existants ; aide `argparse` et messages de la ligne de commande) et traduits en anglais. **Pluriels du cœur par `ngettext`** avec le nombre en champ `{n}` (« 1 erreur » / « 2 erreurs » ; fini les « (s) » : `cli._pluriel`, bilans `RapportActualisation.resume` et `RapportImport.resume`, « {n} ligne(s) vide(s) », « {n} point(s) », « {n} niveau(x) », refus de diffusion). **Phrases entières** là où un mot ou un morceau était inséré : visas de diffusion (« le vérificateur » / « l'approbateur »), révision « sans auteur » / « sans objet », date facultative de diffusion, proposition de référence, `bibliotheque.decrire_fiche` (quatre fins de phrase), « ligne 34, colonne 5 ». Constantes du cœur `N_` traduites à l'emploi : `existants.AVERTISSEMENT_ORIGINE_ABSENTE`, `bibliotheque.TEXTE_FORMAT_REFERENCE`, `balisage._NOM_PASSAGE`, `diffusion.VISAS`. Séparateurs traduits : « : » d'un diagnostic (`Diagnostic.__str__` : « fichier:34 : » en français, « fichier:34: » en anglais ; rien ne relit ce texte), « ou » et « ; » des listes de valeurs. Champs nommés pour le traducteur (`{fichier}`, `{possibles}`, `{maximum}`… et non `{name}`, `{NOM_INDEX}`). Restent en français, comme pour l'interface : noms par défaut d'un pack (`structure.py` : « Étape », « Mode opératoire », titres de sections), contenu créé dans un document (« Nouvelle étape », « Création »), clés et valeurs des fichiers (« dessous ou cote » devient « dessous or cote »). Les problèmes rangés dans l'index de la bibliothèque (`Fiche.probleme`, `Fiche.avertissement`) sont écrits dans la langue de l'indexation ; « Actualiser » les réécrit.* | Demande de l'auteur (pouvoir changer de langue ; ajouter une langue ensuite doit être simple). Outils Qt : voie normale de PySide6, rien à installer. gettext : garde le cœur sans Qt (B, fichiers Qt pour tout, aurait rendu le cœur et la ligne de commande dépendants de Qt ; C, dictionnaire maison, un outil de plus à maintenir). Redémarrage plutôt que changement à chaud : l'interface est construite dynamiquement depuis le pack, tout reconstruire serait lourd et fragile. Français source : aucun texte à réécrire. | 2026-11-06 |
| D56 | **Mode sombre** : `mogen.toml`, section `[interface]` : `theme` = `systeme` (défaut, suit Windows), `clair` ou `sombre` ; `taille_texte` = 0 (taille du système) ou 7 à 20 points. Module `gui/apparence.py` : sombre = style **Fusion** + palette sombre (les styles natifs de Windows ignorent en partie la palette) ; clair = style d'origine ; Qt ≥ 6.8 : schéma de couleurs imposé aussi aux éléments du système (`styleHints().setColorScheme`). Appliqué au démarrage avant toute fenêtre, et en **aperçu immédiat** dans les préférences (Annuler rétablit). **Depuis D70 : Fusion aussi en clair**, couleurs et feuille de style de l'identité visuelle. Les couleurs fixes de l'éditeur (pastilles, bandeaux des types de blocs, textes gris) restent les mêmes dans les deux thèmes ; rien de l'apparence ne va dans le Word. | Demande de l'auteur. Fusion donne le même rendu sur tous les postes ; les couleurs fixes posent fond et texte, ou sont des tons moyens, et restent lisibles sur fond sombre (à confirmer à l'usage, §11). | 2026-11-02 |

---

## 3. Vue d'ensemble

```
          éditeur MOGen (GUI)            ligne de commande
                 │                              │
                 ▼                              ▼
   ┌─────────────────────────────────────────────────┐
   │   fichier utilisateur  (*.mogen = zip, D41)      │   ← échange, rangement
   └─────────────────────────────────────────────────┘
          │  [archive]  extraction / reconstruction (D42)     [bibliotheque] ← index des
          ▼                                                    .mogen du dossier de la
   ┌─────────────────────────────────────┐                     bibliothèque (D47)
   │ dossier de travail : document.yaml  │   ← + session.json (D45)
   │                      images/        │
   └─────────────────────────────────────┘
          │  [lecteur]  + [balisage]          ▲ [ecrivain]
          ▼                                   │
   ┌─────────────────────────────────────┐
   │   modèle de document (classes)      │   ← PIVOT interne (D9)
   └─────────────────────────────────────┘
          │  [validateur]  ──► erreurs « fichier:ligne : message »
          │
          │  [pack] charte (modele.docx) + structure (structure.yaml)
          ▼
   [rendu_docx] ──► REF_rev.docx (à côté du .mogen) ──► [conversion_pdf] ──► .pdf (D52)
                                        ├─ ConvertisseurWord (PowerShell + COM)
                                        ├─ ConvertisseurLibreOffice
                                        └─ ConvertisseurDocBuilder (à l'essai, D54)
          │
          ▼
   [diffusion] ──► <dossier de diffusion>/<REF>/<REF>_<rév>.mogen/.docx/.pdf (D49)

   [config] ⇄ mogen.toml (réglages du poste ; écrit par Fichier › Préférences, D55)

   [existants] dossiers de Word / PDF existants (D65) ──► <bibliothèque>/Documents existants/
               *.mogenref (fiches « épouvantails », indexées par [bibliotheque])
```

---

## 4. Modules

Package Python `mogen/`. Colonne « État » : ✅ écrit et testé, 🟡 partiel,
— prévu.

```
MOGen/                    # dossier principal, déplaçable (D16)
├── ARCHITECTURE.md
├── JOURNAL.md            # historique des étapes (sorti d'ARCHITECTURE.md)
├── mogen.bat             # ligne de commande (D15)
├── mogen_gui.bat         # interface graphique, sans console (D19)
├── tests.bat             # lance les tests (D15)
├── installer_dependances.bat  # installe requirements.txt dans python\ (D15)
├── traductions.bat       # fichiers de traduction : extraire, editer, compiler, verifier, ajouter (D72)
├── requirements.txt      # dépendances réellement utilisées à ce jour
├── mogen.toml            # réglages du poste : packs (D32), bibliothèque (D47), PDF (D52, D54),
│                         # diffusion (D49), apparence (D56), langue (D72) ; modifiable par Fichier › Préférences (D55)
│                         # (dans le dossier de la bibliothèque : bibliotheque_mogen.json, index,
│                         #  et bibliotheque_mogen_options.json, options, D48)
├── mogen_recents.json    # derniers fichiers ouverts (créé à l'usage, hors Git, D40)
├── travail/              # dossiers de travail des .mogen ouverts (créé à l'usage, hors Git, D45)
├── python/               # Python 3.13 portable (python\python.exe), hors Git
├── mogen/                # package
│   ├── __init__.py
│   ├── __main__.py       # point d'entrée appelé par mogen.bat
│   ├── erreurs.py
│   ├── modele.py
│   ├── balisage.py
│   ├── lecteur.py
│   ├── structure.py      # règles d'un type de document (D25)
│   ├── validateur.py     # règles métier
│   ├── ecrivain.py       # modèle → fichier, réécriture fidèle (D26)
│   ├── archive.py        # .mogen ⇄ dossier de travail, conversion, sessions (D41–D45)
│   ├── bibliotheque.py   # bibliothèque des documents, index (D47), références (D48, D64)
│   ├── existants.py      # documents existants hors MOGen : import, fiches .mogenref (D65)
│   ├── edition.py        # opérations d'édition, sans Qt (D27)
│   ├── annulation.py     # annuler / rétablir par instantanés (D28)
│   ├── config.py         # lecture de mogen.toml ; écriture des préférences (D55)
│   ├── traduction.py     # langue d'affichage (D72) : choix, gettext du cœur (_, N_, ngettext) ; sans dépendance
│   ├── traductions/      # un dossier par langue (D72) ; le français (source) n'en a pas
│   │   ├── mogen.pot     # modèle des textes du cœur (généré par traductions.bat extraire)
│   │   └── en/
│   │       ├── interface.ts / interface.qm   # textes de l'interface (Qt Linguist / compilé)
│   │       └── LC_MESSAGES/mogen.po / mogen.mo  # textes du cœur (gettext / compilé)
│   ├── pack.py           # packs : structure.yaml, export / import (§6)
│   ├── rendu_docx.py     # document Word, vérification du modèle (D30–D34)
│   ├── images.py         # images des figures pour le Word : rotation, recadrage, réduction, annotations (D59, D60, Pillow)
│   ├── annotation.py     # géométrie des annotations, commune à l'éditeur et au Word (D60)
│   ├── schema.py         # géométrie des schémas blocs, commune à l'éditeur et au Word (D68)
│   ├── conversion_pdf.py # Word → PDF : Word par PowerShell, LibreOffice, Document Builder (D52, D54)
│   ├── diffusion.py      # révisions diffusées : copie figée, Word et PDF officiels (D49)
│   ├── liste_references.py # liste des documents de référence d'un document (D67)
│   ├── cli.py
│   └── gui/              # interface PySide6 (D19) — jamais importée par le cœur
│       ├── __init__.py
│       ├── __main__.py   # point d'entrée appelé par mogen_gui.bat
│       ├── application.py        # démarrage, langue (D72), apparence (D56), logo et barre des tâches (D70), erreurs imprévues → dialogue
│       ├── langue.py             # traductions de l'interface (D72) : interface.qm de MOGen, qtbase_fr.qm de Qt, cœur
│       ├── fenetre_principale.py # fenêtre : accueil avec bibliothèque (D53), onglets, menus (D29), PDF, diffusion, préférences
│       ├── onglet_document.py    # un fichier ouvert : arbre | panneau, diagnostics, annulation
│       ├── panneau_bibliotheque.py # catalogue des documents de la bibliothèque (D47), filtre par préfixe (D53)
│       ├── recents.py            # derniers fichiers ouverts (page d'accueil), sans Qt
│       ├── panneaux.py           # panneaux éditables : métadonnées, historique, blocs, figures (D58)
│       ├── retouche.py           # fenêtre « Retoucher et annoter » : rotation, recadrage, annotations (D59, D60)
│       ├── schema_bloc.py        # fenêtre « Schéma bloc » : éditeur graphique des schémas (D68)
│       ├── conversion_texte.py   # contenu de bloc ⇄ QTextDocument (D20)
│       ├── localisation.py       # diagnostic (ligne) → élément ; sans Qt
│       ├── dialogue_preferences.py # Fichier › Préférences : PDF, documents, apparence et langue (D55, D72)
│       ├── apparence.py          # identité visuelle (D70) : teintes, palette, feuille de style ; thème, taille du texte (D56)
│       ├── icones.py             # icônes Lucide par nom MOGen, couleur selon le thème ; logo (D70)
│       └── icones/               # SVG Lucide utilisés, LICENCE-lucide.txt, mogen.svg / mogen.ico (logo) (D70)
├── packs/
│   └── exemple/          # pack de démonstration livré (D69 ; les tests ont leur copie figée)
│       ├── modele.docx
│       ├── structure.yaml             # type « mode-operatoire » (par défaut), chapitres
│       ├── structure-procedure.yaml   # type « procedure » (D57, D69)
│       └── polices/      # DejaVuSans-Bold.ttf + LICENCE-DejaVu.txt (texte des annotations, D60)
├── outils/
│   ├── creer_pack_exemple.py  # fabrique packs/exemple/modele.docx
│   ├── traductions.py    # outil des traductions, lancé par traductions.bat (D72 ; lupdate, lrelease, Babel)
│   └── Doc builder/      # ONLYOFFICE Document Builder extrait par l'auteur (D54), hors Git
├── exemples/             # vitrine des fonctionnalités (D69), non utilisée par les autres tests
│   ├── EXP001_remplacement-du-joint-de-carter.mogen   # mode opératoire complet
│   ├── EXP002_consignation-des-machines.mogen         # procédure (second type du pack)
│   └── EXP099_vitrine-du-validateur.mogen             # fautif exprès, une faute par contrôle
└── tests/
    ├── __init__.py
    ├── lancer_tests.py   # lanceur appelé par tests.bat (voir ci-dessous)
    ├── exemples_mogen.py # outils des tests : exemples extraits ou copiés, fenêtre de test
    ├── donnees/          # données figées des tests (D69)
    │   ├── exemples/     # PRO-012_demontage-carter.mogen (correct), PRO-099_avec-erreurs.mogen (fautif)
    │   └── packs/exemple/  # copie du pack « exemple » d'avant la refonte des exemples
    ├── test_exemples.py  # exemples livrés EXP001 / EXP002 / EXP099 et pack livré (D69)
    ├── test_erreurs.py
    ├── test_modele.py
    ├── test_balisage.py
    ├── test_lecteur.py   # ignorés si ruamel.yaml absent
    ├── test_cli.py
    ├── test_structure.py
    ├── test_validateur.py
    ├── test_ecrivain.py  # ignorés si ruamel.yaml absent
    ├── test_edition.py   # edition.py et annulation.py
    ├── test_pack.py      # pack.py et config.py
    ├── test_catalogue.py # clé pack:, catalogue des packs (D35)
    ├── test_listes.py    # blocs en liste (D36)
    ├── test_groupes.py   # chapitres, découpage de la partie opératoire (D37)
    ├── test_titres_facultatifs.py  # option titres d'étape facultatifs (D39)
    ├── test_recents.py   # fichiers récents, page d'accueil (D40)
    ├── test_archive.py   # fichier .mogen, conversion, sessions (D41–D45)
    ├── test_cli_archive.py  # verifier / generer sur un .mogen (D46)
    ├── test_gui_archive.py  # éditeur et .mogen : session, copie de sécurité, récupération, conversion
    ├── test_bibliotheque.py     # bibliothèque, index, [bibliotheque] de mogen.toml, commandes (D47)
    ├── test_gui_bibliotheque.py # volet Bibliothèque, index tenu par l'éditeur (D47)
    ├── test_references.py   # références : format, unicité, numérotation automatique (D48, D64)
    ├── test_existants.py    # documents existants : nom, import, règles, réglage, commande (D65)
    ├── test_gui_existants.py # documents existants dans l'éditeur : import, ouverture, fiche (D65)
    ├── test_references_documents.py # références entre documents : contrôle, Word, recherche (D50)
    ├── test_pdf_diffusion.py # PDF (D52), diffusion (D49), page d'accueil et bibliothèque (D53)
    ├── test_preferences.py  # préférences et écriture de mogen.toml (D55), Document Builder (D54), apparence (D56)
    ├── test_identite_visuelle.py # couleurs, feuille de style, icônes, logo, icônes posées dans la fenêtre (D70)
    ├── test_accueil_diagnostics.py # accueil, état des révisions, diagnostics repliables, repères, barre d'état (D71)
    ├── test_traductions.py # langue : choix, gettext, réglage, Qt ; fichiers livrés complets et à jour (D72)
    ├── test_types_documents.py  # types de document d'un pack (D57) : lecture, choix du type, Word, éditeur
    ├── test_figures.py   # plusieurs figures par étape, disposition par étape, coller / glisser (D58)
    ├── test_retouche.py  # rotation, recadrage, réduction, EXIF ignoré, fenêtre de retouche (D59)
    ├── test_annotations.py  # annotations : géométrie, fichier, pack, Pillow, Word, aperçu = Word, fenêtre (D60)
    ├── test_brouillon.py # filigrane « BROUILLON » des révisions non diffusées (D63)
    ├── test_couleurs.py  # couleur du texte des blocs, palette commune (D66)
    ├── test_liste_references.py  # liste des documents de référence (D67)
    ├── test_schemas.py   # schémas blocs : géométrie, fichier, validateur, Word, aperçu = Word, fenêtre, éditeur (D68)
    ├── test_rendu_docx.py  # ignorés si python-docx / docxtpl absents
    ├── test_localisation.py
    └── test_gui.py       # ignorés si PySide6 absent ; Qt en mode offscreen
```

Ligne de commande (`mogen.bat …`) :

- `verifier FICHIER [--detail] [--pack DOSSIER]` — `--detail` affiche le
  document tel que MOGen l'a compris (structure, segments, styles, références) ;
- `generer FICHIER [--pack DOSSIER] [--sortie FICHIER.docx] [--pdf]` — document Word,
  refusé si le document contient des erreurs ; sortie par défaut
  `<dossier du fichier>/<référence>_<révision>.docx` (à côté du `.mogen`) ;
  `--pdf` : PDF en plus, à côté du Word (moteur de `mogen.toml`, D52, D54) ;
- `diffuser FICHIER.mogen` — diffuse la révision courante (D49) dans le
  dossier de diffusion de `mogen.toml` ; refusé avec des erreurs, sans visas,
  sans dossier réglé ou pour une révision déjà diffusée ;
- `pack verifier [DOSSIER]`, `pack exporter DOSSIER ARCHIVE.zip`,
  `pack importer ARCHIVE.zip [--nom NOM] [--remplacer]` ;
- `bibliotheque lister [MOTS…]` — documents de l'index (filtrés par les mots :
  référence, titre, dossier ; « [introuvable] », « [illisible] » signalés) ;
  `bibliotheque actualiser` — reparcourt le dossier et met l'index à jour (D47) ;
  `bibliotheque numerotation [oui|non]` — état, activation ou désactivation de
  la numérotation automatique, prochaines références (D48).
  Pour un `.mogen` rangé dans la bibliothèque, `verifier` et `generer`
  contrôlent aussi la référence (D48 ; doublon = erreur, génération refusée).

`FICHIER` : un `.mogen` (extrait dans un dossier temporaire), ou un ancien
`.mogen.yaml` (lecture seule, pas de conversion) — D46.

Codes de sortie : 0 correct, 1 erreurs dans le document, 2 problème
d'utilisation, d'installation ou de configuration (pack, mogen.toml,
bibliothèque non configurée ou introuvable).

Lancement des tests : double-clic sur `tests.bat`, ou `tests.bat test_balisage`
(un ou plusieurs fichiers : `tests.bat test_gui test_archive`).
`lancer_tests.py` ajoute lui-même le dossier principal à `sys.path`, car un
Python « embeddable » ignore PYTHONPATH et le dossier courant (fichier
`._pth`). Il lance Qt sans affichage (« offscreen »), fait échouer la série
sur une exception levée dans un événement Qt, et remplace toutes les boîtes
modales de Qt par une erreur explicite (« boîte modale non interceptée… ») :
sans affichage, une boîte attendrait un clic et figerait la série sans
message.

Conventions des tests (`tests/exemples_mogen.py`) :

- **jamais** d'écriture dans `exemples/`, `packs/`, `travail/`,
  `mogen_recents.json` ni `mogen.toml` : tout se passe dans des dossiers
  temporaires (la boîte des préférences reçoit le chemin d'un `mogen.toml`
  temporaire) ;
- données des tests dans **`tests/donnees/`** (D69) : anciens exemples PRO-012 /
  PRO-099 et copie figée du pack « exemple » (`DOSSIER_PACKS_TEST`) ; les
  exemples et le pack **livrés** ne servent qu'à `test_exemples.py` ;
- tests du **cœur** (lecteur, validateur, écrivain, rendu) : `EXEMPLE_CORRECT`
  / `EXEMPLE_FAUTIF` = `document.yaml` des exemples des tests, extraits une fois dans un
  dossier temporaire (lecture seule par convention) ; leurs diagnostics
  disent donc « document.yaml:19:32 » ;
- tests de la **ligne de commande** : les archives `ARCHIVE_CORRECTE` /
  `ARCHIVE_FAUTIVE` directement (jamais modifiées, D46) ; commandes lancées
  par `lancer_cli`, avec `configuration_de_test()` (packs livrés, pack
  `exemple` par défaut, sans bibliothèque) : **aucun test ne dépend du
  `mogen.toml` du poste**, dont le pack par défaut est celui de
  l'utilisateur (un test qui remplace lui-même la configuration garde la
  sienne) ; seul `test_fichier_du_poste` lit le vrai `mogen.toml` (valide,
  pack par défaut installé) ;
- **chemins** attendus calculés comme le code (`Path.resolve()`), jamais
  écrits en dur à la manière de Linux (« /tmp/… » devient « D:/tmp/… » sous
  Windows) ;
- tests de l'**éditeur** : `ContexteFenetre(self)` dans `setUp` — fenêtres
  avec dossiers de travail temporaires, copies des archives (`copie`),
  messages et questions interceptés (`messages`, `questions`, `repondre`),
  onglets fermés à la fin. Un même `.mogen` ne s'ouvre que dans une fenêtre à
  la fois (verrou, D45) : deux fenêtres = deux copies ;
- `creer_archive_depuis_texte`, `remplacer_document` (modification par un
  autre programme), `texte_archive` (version enregistrée) ;
- tests de la **bibliothèque** : bibliothèque dans un dossier temporaire
  (copies des exemples en sous-dossiers) ; la ligne de commande reçoit sa
  configuration par `mock.patch.object(cli, "charger_configuration", …)` ;
- tests du **PDF et de la diffusion** : `FauxConvertisseur` (écrit un petit
  PDF, ou échoue sur demande) à la place de Word ; le moteur Word et le
  moteur Document Builder sont testés avec `subprocess.run` simulé
  (commande, script, variables, erreurs) ; LibreOffice réel seulement s'il
  est dans le PATH (sinon test ignoré) ; les fichiers diffusés (lecture
  seule) sont rendus inscriptibles avant le nettoyage ;
- tests de l'**apparence** : thème remis à « systeme » à la fin de chaque
  test (le style et la palette sont communs à toute l'application) ;
- boîte remplacée dans un test (`exec` d'un `QDialog`) : par une **fonction
  simple** (`mock.patch.object(Dialogue, "exec", fonction)`), qui reçoit la
  boîte ; pas `autospec=True`, qui ne la transmet plus avec PySide6 6.12.

| Module | État | Rôle | Dépend de |
|--------|------|------|-----------|
| `erreurs.py` | ✅ | `Position`, `Gravite`, `Diagnostic`, collection `Diagnostics`, exceptions `ErreurMogen` / `ErreurSaisie` / `ErreurConfiguration`. Format d'affichage `fichier:ligne : message` (avertissements préfixés « avertissement : »). Lignes et colonnes comptées à partir de 1. | — |
| `modele.py` | ✅ | `DISPOSITIONS_FIGURES` (D58), `Document`, `Metadonnees` (dictionnaire libre + propriétés `reference`, `titre`, `type_document`, `revision`), `Revision`, `Section` (D17), `Etape`, `Groupe` et `Noeud` (D37 : `Document.operatoire` en séquence, vues `etapes` / `groupes`, `arbre_operatoire`, `numeros`, `etendue_groupe`, `groupes_parents`), `Bloc`, `Figure` (avec `source`, D58), `Segment` (texte + `frozenset[Style]`), `Reference`. `Etape.figures` (liste) et `Etape.disposition_figures` (D58). Schémas blocs (D68) : `Schema`, `ElementSchema`, `LiaisonSchema`, `Bloc.schema` / `est_schema`, `TYPE_BLOC_SCHEMA`, `FORMES_SCHEMA`, `COULEUR_SCHEMA`, `FOND_SCHEMA`, `MOTIF_IDENTIFIANT_SCHEMA`. Positions exclues des comparaisons d'égalité. Règle d'identifiant d'étape (`identifiant_etape_valide`, 32 car. max, voir §5.4). Aucune dépendance à YAML ni à Word. | `erreurs` |
| `balisage.py` | ✅ | `analyser(texte, origine)` → `ResultatBalisage(contenu, diagnostics)` ; `serialiser(contenu)` → texte ; `fusionner_segments`. Aller-retour testé sur 200 000 contenus aléatoires. Références : `[[etape:x]]` et `[[doc:REF]]` (D50 ; ancienne forme `[[doc:REF#x]]` lue et réécrite telle quelle). | `modele`, `erreurs` |
| `lecteur.py` | ✅ | `lire_fichier(chemin)` / `lire_texte(texte, nom)` → `ResultatLecture(document, diagnostics)`. Contrôles de forme uniquement (D18, §7.1). Erreurs bloquantes (YAML invalide, clé en double, fichier vide, introuvable, pas en UTF-8) → `ErreurSaisie` avec la ligne. ruamel.yaml en mode « rt » avec `preserve_quotes`. Conserve aussi l'arbre YAML lu (`SourceYaml` : arbre, nœuds numérotés, BOM, fin de ligne) pour la réécriture fidèle (D26). Date de forme AAAA-MM-JJ qui n'existe pas (« 2026-13-45 ») : lue comme texte (`_ConstructeurTolerant`, `DateInexistante`, réécrite sans guillemets), signalée « date illisible » au lieu d'une exception brute (1.4.2). | `modele`, `balisage`, `ruamel.yaml` |
| `ecrivain.py` | ✅ | `ecrire_fichier(document, chemin, source)` (atomique), `texte_yaml(document, source)`, `nouvelle_source()` pour un document neuf. Met à jour l'arbre lu sur place (D26) ; nouvel élément inséré à sa place habituelle ; texte sur plusieurs lignes écrit en bloc littéral `\|-`. Limite : un fichier ré-indenté à la main est normalisé (2 espaces) aux endroits modifiés. | `modele`, `balisage`, `lecteur`, `ruamel.yaml` |
| `archive.py` | ✅ | Utilisé par l'éditeur et la ligne de commande. `nommer_diagnostics` (« document.yaml » → nom de l'archive, D46), `chemins_figures(document)` (D43), `extraire`, `ecrire_archive`, `creer_archive` (écriture atomique, images jpg/png/gif stockées sans recompression), `lire_document_archive`, `empreinte` (SHA-256, pour reconnaître son propre enregistrement), `fichiers_a_conserver` (D43), `nom_dans_archive` (refuse absolu, lecteur, « .. »), `convertir_dossier` → `RapportConversion` (D44, ne supprime rien), `Session` (`ouvrir` + verrou, `recuperable`, `preparer`, `marquer`, `enregistrer`, `recharger`, `document_archive`, `fermer`), `sessions_recuperables`, `nettoyer` (D45). Archive refusée (`ErreurSaisie`) : pas un zip, `document.yaml` absent, chemin dangereux, format plus récent, somme de contrôle fausse. Sans Qt ; la corbeille est l'affaire de l'appelant (`QFile.moveToTrash`). Branche Windows du verrou (`msvcrt`) non testée hors Windows. | `erreurs`, `zipfile` |
| `bibliotheque.py` | ✅ | Bibliothèque des documents (D47), sans Qt. `Bibliotheque(dossier)` : `charger` (index absent = vide ; illisible ou format plus récent = vide + `probleme`), `fiches` (triées par référence), `fiche_de`, `rechercher(texte)` (tous les mots, sans accents ni majuscules), `chemin_relatif` / `contient` (« .. » et casse Windows pris en compte), `chemin_absolu`, `existe`, `enregistrer(fichier, document=None)` (fiche d'un document ouvert ou enregistré ; hors bibliothèque → `None` ; index relu avant écriture ; pas d'écriture si rien n'a changé ; index illisible jamais écrasé), `retirer`, `actualiser` → `RapportActualisation` (`ajoutes`, `mis_a_jour`, `retires`, `illisibles`, `resume()`). `Fiche` (champs §4.1), `lire_fiche` (métadonnées lues dans l'archive sans l'extraire ; document illisible → fiche avec `probleme`), `fiche_du_document`, `texte_de_recherche`. Index `bibliotheque_mogen.json`, `FORMAT_INDEX = 1`, écriture atomique (`_ecrire_json`). **Références (D48, D64)** : `analyser_reference`, `formater_reference`, `prefixe_valide`, `proposer_reference`, `cle_reference` (PRO12 = PRO012), `NUMERO_MAXIMAL`, `numeros_epuises` ; **documents existants (D65)** : `Fiche.nature` / `est_existant` / `avertissement`, `EXTENSION_EXISTANT`, `lire_fiche(…, dossier)` (un `.mogenref` est lu par `existants.fiche_existant`), `actualiser` indexe aussi les `.mogenref`, `relire(fichiers)`, `decrire_fiche`, attribut `dossiers_existants` ; `Bibliotheque.controler_reference` (diagnostics : format, doublon), `document_portant`, `reference_en_double` (relit l'index), `plus_hauts_numeros`, `prochaine_reference`, `noter_reference`, `activer_numerotation` ; `OptionsBibliotheque` (`options`, `probleme_options`), fichier `bibliotheque_mogen_options.json` (§4.1), `FORMAT_OPTIONS = 1`. **Références entre documents (D50)** : `controler_references_documents(document, fichier)` (document cité introuvable = avertissement rattaché au bloc). | `archive`, `lecteur`, `erreurs` |
| `existants.py` | ✅ | D65, sans Qt. `analyser_nom(nom)` → (titre, référence) ou `None` ; `est_fichier_origine` ; `texte_origine` / `chemin_origine` (relatif à la bibliothèque ou absolu) ; `DocumentExistant` (`reference`, `titre`, `titre_lu`, `indice`, `fichiers`, `titre_corrige`) ; `lire_existant` (→ `ErreurSaisie` si illisible), `ecrire_existant` (atomique, commentaires gardés, `ruamel.yaml` aller-retour), `modifier_existant(chemin, titre, indice)`, `fichiers_presents` (Word d'abord) ; `fiche_existant` (fiche d'index, appelée par `bibliotheque.lire_fiche`) ; `importer(bibliotheque, dossiers)` → `RapportImport` (`fichiers_lus`, `crees`, `mis_a_jour`, `inchanges`, `deja_repris`, `doublons_mogen`, `hors_regle`, `titres_differents`, `origines_absentes`, `inaccessibles`, `resume()`, `details()`). Constantes : `EXTENSION_EXISTANT` (définie dans `bibliotheque`), `SOUS_DOSSIER_EXISTANTS`, `NATURE_EXISTANT`, `EXTENSIONS_ORIGINE`, `FORMAT_EXISTANT = 1`. | `bibliotheque`, `erreurs`, `ruamel.yaml` |
| `edition.py` | ✅ | Opérations du modèle, sans Qt : identifiants (D27), `renommer_etape` (avec références), `nouvelle_etape`, `dupliquer_etape`, `nouvelle_section` (à sa place dans la structure), `deplacer`, `nouvelle_revision` / `indice_suivant` (Z → AA, 09 → 10), `creer_document`, `nom_dossier_document`, `importer_image` (copie dans `images/`, suffixe en cas d'homonyme, pas de doublon), `enregistrer_image_collee` (image du presse-papiers → `images/capture-…png`, D58), `ajouter_figures`, `changer_image_figure`, `retirer_figure` (D58). | `modele`, `balisage`, `structure` |
| `annulation.py` | ✅ | `HistoriqueAnnulation` : `memoriser`, `annuler`, `retablir`, regroupement de la frappe (D28). | `modele` |
| `structure.py` | ✅ | `Structure` (métadonnées obligatoires/facultatives, types de blocs, `DefinitionSection`, `FormatRevision`, `libelle` et `nom_element` D57), `STRUCTURE_PAR_DEFAUT` (D22–D25). | — |
| `validateur.py` | ✅ | `valider(document, structure)` → `Diagnostics` (règles §7.2, liste complète) ; `verifier_fichier(chemin, structure)` = lecture + validation, diagnostics triés par ligne — utilisé par la CLI et l'interface. `blocs_par_element(document)` : (clé de l'élément, blocs), partagé avec la bibliothèque. | `modele`, `structure`, (`lecteur`) |
| `pack.py` | ✅ | **Types de document (D57)** : `fichiers_structure(dossier)` (`structure.yaml` puis `structure-*.yaml`), `TypeDocument(structure, rendu, fichier)`, `Pack.types` / `tous_les_types` / `type_defaut` / `noms_types` / `type_nomme` / `pour_type(nom)` / `pour_document(document)` (pack vu avec le type du document), `TypeInconnu(ErreurConfiguration)` avec `pack_secours` ; `CataloguePacks.pack_pour` donne le pack vu avec le type ; `verifier_pack` contrôle le modèle pour chaque type. `charger_pack(dossier)` → `Pack(structure, rendu, types)` : lit les fichiers de structure (règles → `Structure`, mise en page → `ParametresRendu`, `StyleBloc`, `ParametresFigure`), tous les problèmes signalés avec leur ligne. `verifier_pack` (structure + modèle Word), `exporter_pack` (.zip, sans fichiers de verrou Word), `importer_pack` (extraction à part, refus des chemins dangereux, vérification avant installation). `CataloguePacks` (packs installés, pack d'un document, D35) et `verifier_fichier_avec_pack` (lecture + validation avec le pack du document ; pack introuvable = erreur). Noms français des styles prédéfinis traduits (« Titre 1 » → « Heading 1 »). `rendu.style_reference_document` : style de caractère des références entre documents (D50). | `structure`, `erreurs`, `ruamel.yaml` |
| `rendu_docx.py` | ✅ | `generer_fichier(source, pack, sortie)` et `generer_docx(document, pack, sortie)` (deux passes, D33) ; `verifier_modele(pack)` (D34) ; `chemin_sortie_par_defaut(document, dossier=None)` (dossier de l'archive pour un `.mogen`). Signets `_MOGen_<id>` sur les numéros d'étape, renvois REF, légendes SEQ Figure, disposition des figures `dessous` / `cote` (D31) choisie par l'étape ou le pack, rangées de figures (`_figures_en_rangees`, `_centrer_tableau`, `_ligne_non_secable`, D58), écriture atomique (message clair si le .docx est ouvert dans Word). Référence à un autre document (D50) : la référence seule, style de caractère `rendu.style_reference_document` (`trouver_style_caractere` ; absent du modèle : avertissement de `verifier_modele`, texte sans style). Schéma bloc (D68) : `_schema` (taille naturelle, réduite à la largeur disponible), `_legende` (commune aux figures et aux schémas), `dimensions_zone_texte`, `largeur_texte_mm(pack)` (repère de l'éditeur), `EMU_PAR_MM`. | `modele`, `pack`, `validateur`, python-docx, docxtpl |
| `schema.py` | ✅ | D68, sans dépendance. `cadre_page(schema, largeur_page)` (1.4.1 : largeur de la page, hauteur du contenu ; `taille_naturelle(…, largeur_page)`). Charte en mm (`TAILLE_TEXTE_PT`, `EPAISSEUR_MM`, `MARGE_TEXTE_MM`, `POINTE_LONGUEUR_MM`, `MARGE_CADRE_MM`), `RESOLUTION_DPI` (300), `TAILLES_PAR_DEFAUT`, `ECHELLE_REFERENCE` (mise en page du texte). `rayon_arrondi`, `zone_texte`, `contient`, `point_de_bord` (dichotomie), `couper_lignes`, `mise_en_page` → `LigneTexte`, `geometrie_liaison` → `GeometrieLiaison` (ou `None` : élément absent, chevauchement), `distance_segment`, `cadre`, `taille_naturelle`, `primitives(schema, echelle, mesurer, origine)` (réutilise `annotation.Primitive` ; natures en plus : `ellipse_pleine`, `arrondi`, `arrondi_plein`, `contour`), `taille_pixels`, `mesure_approchee`. | `annotation` |
| `annotation.py` | ✅ | D60, sans dépendance. `tourner_point` / `detourner_point`, `vers_retouchee` / `depuis_retouchee` (image d'origine ⇄ image tournée et recadrée), `pointe_fleche`, `primitives(annotations, rotation, recadrage, largeur, hauteur)` → `Primitive(nature, points, couleur, epaisseur, texte, taille)` en pixels, `couleur_rvb`. Constantes de la pointe de flèche. | — |
| `images.py` | ✅ | D59, D60 : `preparer_pour_word(…, annotations, police)`, `dessiner_annotations`, `charger_police`, `PoliceManquante`. D68 : `dessiner_primitives` (dessin Pillow commun aux annotations et aux schémas), `image_schema` (RGBA, fond transparent, suréchantillonné ×2), `preparer_schema_pour_word`. D59. `dimensions(chemin, rotation, recadrage)` (pixels après retouche : proportions pour le rendu), `preparer_pour_word(chemin, rotation, recadrage, largeur_emu, resolution, dossier_sortie)` (fichier d'origine si rien à faire, sinon image tournée, recadrée, réduite, sans orientation EXIF, écrite dans le dossier temporaire), `ImageIllisible`. Pillow manquant : `ErreurConfiguration` (« lancez installer_dependances.bat »). Constantes `QUALITE_JPEG` (90), `MARGE_REDUCTION` (1,15). | `erreurs`, Pillow |
| `conversion_pdf.py` | 🟡 | D52, D54. Convertisseurs (même contrat `convertir(docx, pdf)`, attribut `nom`) : `ConvertisseurWord(powershell, delai)` (script `SCRIPT_WORD` passé par `-EncodedCommand`, chemins dans `MOGEN_DOCX` / `MOGEN_PDF` ; refus hors Windows), `ConvertisseurLibreOffice(soffice, delai)` (profil temporaire, PDF produit dans un dossier temporaire puis déplacé) et `ConvertisseurDocBuilder(docbuilder, delai)` (script `SCRIPT_DOCBUILDER` rempli par `script_docbuilder`, lancé depuis le dossier de l'exécutable ; PDF absent = échec avec la dernière ligne de la sortie). `MOTEURS`, `NOMS_MOTEURS`, `trouver_docbuilder(dossier)` (« Détecter » : exécutable le moins profond, 4 niveaux). `convertisseur_depuis_configuration(configuration)`, `convertir_en_pdf(docx, pdf=None, convertisseur)` (copie sans `updateFields`, écriture atomique), `generer_pdf(document, pack, docx, convertisseur)` → (Word, PDF). Programme introuvable → `ErreurConfiguration` (réglage à corriger nommé) ; échec ou délai dépassé → `ErreurMogen`. Pas de fenêtre de console (`CREATE_NO_WINDOW`). **🟡 : moteur Word non testé avec un vrai Word, moteur Document Builder jamais lancé pour de vrai** (Linux ici ; commandes et erreurs testées par simulation). | `erreurs`, (`rendu_docx`) |
| `diffusion.py` | ✅ | D49, sans Qt. `fichiers_revision(dossier, reference, revision)` → `Diffusion(dossier, mogen, docx, pdf)` (propriété `date` = date de la copie figée), `revision_diffusee(dossier, document)` (copie figée présente ?), `problemes_diffusion(document, dossier)` (motifs de refus, en clair), `diffuser(document, archive_mogen, pack, dossier, convertisseur, diagnostics=None)` (refus → `ErreurSaisie` listant tous les motifs ; écriture par dossier provisoire, copie figée en dernier, fichiers en lecture seule, rien d'incomplet laissé). `VISAS` : métadonnées exigées (`verificateur`, `approbateur`). | `conversion_pdf`, `rendu_docx`, `erreurs` |
| `config.py` | ✅ | `charger_configuration()` → `Configuration(dossier_packs, pack_defaut, chemin, dossier_bibliotheque, moteur_pdf, commande_powershell, chemin_libreoffice, delai_pdf, dossier_diffusion, chemin_docbuilder, theme, taille_texte, dossiers_existants, langue)` depuis `mogen.toml` (D72 : `langue` « auto » ou langue disponible, `reglage_langue()` lu au démarrage sans exception ; valeurs par défaut si absent ; clé ou section inconnue = erreur ; `dossier_bibliotheque` = `None` sans `[bibliotheque] dossier` ; moteur inconnu, délai non entier positif, thème inconnu, taille hors 0 ou 7–20 = erreur ; dossier de diffusion dans la bibliothèque = erreur, `_est_dans` ; commande PowerShell : un nom seul est cherché dans le PATH, un chemin est résolu comme les autres, `_commande`). Analyse commune `_configuration_depuis_texte`. **Écriture (D55)** : `modifier_configuration({(section, clé): valeur}, chemin)` (contrôle avant remplacement, atomique, BOM / fins de ligne / droits conservés), `remplacer_reglage(texte, section, clé, valeur)` (règles de D55), `valeur_toml` (texte entre apostrophes, ou guillemets s'il contient une apostrophe), `chemin_pour_configuration` (relatif dans le dossier de MOGen). `MOTEURS_PDF`, `THEMES`, `TAILLE_TEXTE_MIN` / `MAX`. | `erreurs` |
| `traduction.py` | ✅ | D72, **sans aucune dépendance** (ni Qt, ni autre module de `mogen`). `langues_disponibles()` (français + dossiers de `traductions/`), `reglages_langue()` (« auto » + langues), `nom_langue(code)`, `langue_systeme()`, `resoudre_langue(reglage, systeme, disponibles)` (règle D72), `installer(langue)`, `langue_active()` ; textes du cœur : `_(texte)`, `ngettext(singulier, pluriel, n)` (0 et 1 au singulier en français), `N_(texte)` (constantes, traduites à l'usage). Partie 1 : seul le message de langue inconnue de `config` est marqué ; partie 3 (1.8.0) : tous les textes du cœur marqués et traduits. Interface : `gui/langue.installer_langue(application, langue)`. Outil : `outils/traductions.py`. | — |
| `gui/` | ✅ | **Éditeur** (D19–D21, D26–D29, D35 : chaque onglet utilise le pack de son document — choix du pack dans « Nouveau document » et liste « Pack » des métadonnées, pack de l'onglet affiché dans la barre d'état, pack introuvable signalé dans les diagnostics ; **Fichier › Générer le Word**, Ctrl+G : enregistre d'abord si besoin, refuse s'il reste des erreurs, propose d'ouvrir le document ou son dossier), **un onglet par fichier**, groupes de la partie opératoire dans l'arbre (« + Chapitre » devant la sélection, nom selon le pack ; panneau de groupe : titre et blocs ; ↑ ↓ et glisser-déposer pour étapes et groupes ; suppression d'un groupe seul ou avec son contenu ; barre d'outils de l'arbre sur deux rangées) (Ctrl+W fermer, Ctrl+Tab / Ctrl+Maj+Tab ou Ctrl+PgDown / PgUp pour changer ; « Ouvrir » accepte plusieurs fichiers) : nouveau document (fichier `REF_titre.mogen`), ouvrir (`.mogen` ; ancien `.mogen.yaml` ou dossier → conversion confirmée puis corbeille, D44, D46 ; menu « Convertir un ancien document… »), enregistrer (Ctrl+S : `document.yaml` du dossier de travail puis archive), recharger (F5 : réextraction de l'archive). **Fichiers `.mogen`** (D41–D45) : la fenêtre ouvre la `Session` (refus si le document est ouvert dans un autre MOGen ; récupération proposée : Récupérer / Abandonner / Plus tard) et la confie à l'onglet ; copie de sécurité dans le dossier de travail 2 s après chaque modification (`OngletDocument.copier_travail`) ; fermeture = dossier de travail supprimé ; au démarrage, `nettoyer` puis récupération proposée pour chaque travail laissé par un arrêt brutal (`FenetrePrincipale.recuperer_sessions`). Word généré à côté du `.mogen`. « Choisir une image » s'ouvre dans le dossier du `.mogen`, puis dans celui de la dernière image choisie (`editeur.dossier_images`). Arbre : ajouter (Ctrl+E), dupliquer (Ctrl+D), supprimer (avec confirmation et nombre de références cassées), réordonner les étapes (glisser-déposer, Alt+↑/↓) ; ajouter une section prévue par la structure. Panneau : métadonnées, historique (« Nouvelle révision »), titre et identifiant d'étape, cartes de blocs (type, G / I / S / exposant / indice, insertion de référence, ↑ ↓ ⧉ ✕, + Ajouter un bloc), **figures** (D58 : `PanneauFigures` — liste « Disposition », cartes `CarteFigure` (miniature, titre, ↑ ↓, changer, retirer), « + Ajouter des images… », « Coller une image » / Ctrl+V dans la zone, glisser-déposer (`images_du_presse_papiers`, `octets_png`, `ajouter_depuis_mime`) ; `OngletDocument.focaliser_derniere_figure` place le curseur dans le titre de la figure ajoutée). Pastilles insécables et copier-coller avec balisage. Diagnostics recalculés en direct, cliquables. Fichier modifié ailleurs : rechargé, ou question si modifications en cours ; propre enregistrement reconnu (empreinte de l'archive). **Bibliothèque** (D47) : volet `QDockWidget` « Bibliothèque » (`gui/panneau_bibliotheque.py`, masqué au départ, à gauche, détachable ; Fichier › Bibliothèque, Ctrl+Maj+B) et **même panneau sur la page d'accueil** (D53 : `PageAccueil(bibliotheque).panneau_bibliotheque`, relu à chaque affichage de l'accueil ; filtre `filtre_prefixe` / `choisir_prefixe`, bouton `bouton_nouveau` → signal `nouveauDemande` → `FenetrePrincipale.nouveau_document(dans_bibliotheque=True)` ; `_rafraichir_bibliotheques` relit les panneaux visibles) ; **PDF et diffusion** (D49, D52) : `FenetrePrincipale(…, configuration=…)` (moteur PDF, dossier de diffusion ; `application.charger_reglages`), `_document_pret` (préparation commune : pack, enregistrement, erreurs), `generer_pdf` (Ctrl+Maj+G), `diffuser_revision` (motifs de refus, confirmation, curseur d'attente), `_convertisseur`, `_proposer_ouverture(docx, pdf=…)` (ouvrir le PDF, le Word ou le dossier) ; l'onglet reçoit `dossier_diffusion` : `OngletDocument.modifier` demande la révision suivante sur une révision diffusée (`_accepter_revision_suivante`, `diffusion_courante`, « révision diffusée » dans `texte_etat`) ; `FenetrePrincipale._indexer(onglet)` à l'ouverture et sur le signal `OngletDocument.enregistre` (document **enregistré**, pas l'état à l'écran ; échec d'écriture de l'index = message dans la barre d'état) ; `_dossier_de_travail` (« Ouvrir », « Nouveau ») : document courant, sinon bibliothèque, sinon exemples ; `application.charger_bibliotheque` (sans message ; dossier introuvable expliqué dans le volet). **Références** (D48) : l'onglet reçoit la bibliothèque (`OngletDocument(…, bibliotheque=…)`) : `controler_reference` ajouté aux diagnostics à chaque validation, `_reference_refusee` avant chaque enregistrement (boîte « Enregistrement refusé » nommant le document, copie de sécurité écrite) ; `DialogueNouveauDocument(…, bibliotheque)` : `reference_finale` (préfixe seul → numéro suivant si la numérotation est active), doublon refusé, `noter_reference` après création ; volet : bouton « Options… » (`DialogueOptionsBibliotheque`, `PanneauBibliotheque.appliquer_numerotation`, bilan avec les prochaines références). **Références entre documents** (D50) : bouton « → Document… » de chaque bloc (`CarteBloc._choisir_document`, `DialogueReferenceDocument` : recherche par titre / référence / dossier via `Bibliotheque.rechercher`, document courant écarté ; grisé sans bibliothèque), `EditeurBloc.inserer_reference_document`, pastille « DOC012 · titre » ou « · introuvable » (`libelle_reference(…, bibliotheque)`, attribut facultatif `editeur.bibliotheque`), avertissements dans les diagnostics de l'onglet. **Préférences** (D55) : Fichier › Préférences… (Ctrl+,, `action_preferences`) → `FenetrePrincipale.ouvrir_preferences` (fichier = `configuration.chemin`, sinon `config.CHEMIN_CONFIGURATION`) → `gui/dialogue_preferences.DialoguePreferences(parent, configuration, packs, chemin)` : onglets Conversion PDF / Documents / Apparence, `ChampChemin` (Parcourir, `texte_configuration` relatif), `valeurs` / `changements` (seuls les réglages modifiés), `configuration_affichee`, `detecter_docbuilder` (automatique au choix du moteur si le champ est vide), `tester_conversion` (`creer_word_essai`, convertisseur des réglages affichés, PDF supprimé à la fermeture), `accept` (`modifier_configuration`, refus = message, boîte reste ouverte ; `nouvelle_configuration`, `redemarrage_necessaire`), `reject` (apparence rétablie) ; puis `FenetrePrincipale.appliquer_configuration` (configuration, dossier de diffusion de la fenêtre et des onglets, message). **Apparence** (D56) : `gui/apparence.py` — `appliquer_apparence(application, theme, taille_texte)` (style et police d'origine mémorisés au premier appel), `palette_sombre`, `theme_effectif`, `systeme_en_sombre` ; appelé par `application.main` avant la fenêtre et par l'aperçu des préférences. **Identité visuelle** (D70) : `apparence.Teintes`, `TEINTES_CLAIR` / `TEINTES_SOMBRE`, `teintes_courantes`, `feuille_de_style`, `marquer_principal`, `style_de_base`, `image_pour_style` (copie colorée d'une icône dans le dossier temporaire, pour `url(…)` d'une feuille de style) ; `gui/icones.py` — `icone(nom, role)`, `poser(bouton, nom, role, taille, icone_seule)`, `logo()`, `FICHIERS` (nom MOGen → fichier Lucide) ; `onglet_document.ICONES_ARBRE` ; `panneaux._bouton_outil(…, icone=…)`. **Accueil et diagnostics** (D71) : `fenetre_principale.PageAccueil` (en-tête, bibliothèque compacte, grille `_grille_recents`, `aucun_recent`, `dossier_diffusion`), `CarteRecent` (`text()` = nom du fichier, `description()`, `etat`, `titre`), `TexteElide` ; barre d'état : `compteur_erreurs`, `compteur_avertissements`, `etat_revision` ; `PanneauBibliotheque(…, compact)`, `COLONNE_ETAT`, `dossier_diffusion` ; `OngletDocument.replier_diagnostics`, `diagnostics_replies`, `montrer_diagnostics`, `bilan_diagnostics`, `gravites_par_element`, `_marquer_arbre`, `etat_revision` ; `icones.pastille`, `icone(…, marque)` ; `diffusion.etat_revision`, `ETATS_REVISION`. **Schémas blocs** (D68) : `panneaux.CarteSchema` (aperçu `schema_bloc.image_schema_qt`, légende, « Modifier le schéma… »), bouton « + Schéma » de `PanneauElement` (étape, introduction, chapitre), `ouvrir_editeur_schema`, `largeur_page_du_pack` ; fenêtre `gui/schema_bloc.py` (`ZoneSchema` : `poser`, `relier`, `modifier_texte`, `supprimer_selection`, `appliquer_couleur`, `annuler` / `retablir`, `demander_texte` remplacée dans les tests ; `DialogueSchema`). Contrat panneaux → onglet : `editeur.modifier(libelle, fonction, regroupement, reconstruire)` ; l'onglet signale ses changements à la fenêtre (`etatChange`, `message`, `enregistre`). | cœur, PySide6 |
| `cli.py` | ✅ | Ligne de commande : `verifier`, `generer` (`--pdf`), `diffuser`, `pack verifier / exporter / importer`, `bibliotheque lister / actualiser / numerotation` (voir ci-dessus) ; contrôle de la référence d'un document de la bibliothèque (`_controler_dans_bibliotheque`, D48) et des documents cités par `[[doc:…]]` (D50, avertissement, avec une bibliothèque configurée). `.mogen` extrait dans un dossier temporaire (`_ouvrir_source`, `SourceCli`), messages au nom de l'archive (D46). Convertit les erreurs en messages lisibles, sans traceback. | tous |

### 4.1 Index de la bibliothèque (D47)

`<dossier de la bibliothèque>/bibliotheque_mogen.json`, écrit par MOGen
(ne pas le modifier à la main) :

```json
{
 "format": 1,
 "outil": "MOGen — index de la bibliothèque, tenu automatiquement ; ne pas modifier à la main.",
 "documents": [
  {
   "chemin": "Presses/PRO-012_demontage-carter.mogen",
   "reference": "PRO-012",
   "titre": "Démontage du carter de transmission",
   "type_document": "mode-operatoire",
   "revision": "B",
   "date": "2026-10-27",
   "pack": "",
   "taille": 1875,
   "modifie_ns": 1761665505123456789,
   "probleme": ""
  }
 ]
}
```

Depuis D65, deux clés de plus : `nature` ("" pour un `.mogen`, "existant" pour une fiche
épouvantail `.mogenref`) et `avertissement` (« fichier d'origine introuvable »).

`chemin` : relatif au dossier de la bibliothèque, séparateur « / ».
`taille` + `modifie_ns` : état du fichier lors de la lecture (« Actualiser »
ne relit pas un fichier inchangé). `probleme` : message si le `.mogen` est
illisible. Clés inconnues ignorées à la lecture ; `format` plus grand que
`FORMAT_INDEX` : index ignoré (signalé), reconstruit par « Actualiser ».

Options (D48) : `<dossier de la bibliothèque>/bibliotheque_mogen_options.json`,
écrit par MOGen quand l'utilisateur change les options (et à chaque numéro
attribué) ; jamais reconstruit par « Actualiser » :

```json
{
 "format": 1,
 "outil": "MOGen — options de la bibliothèque (Bibliothèque › Options).",
 "numerotation_automatique": true,
 "compteurs": {"MO": 4, "PRO": 13}
}
```

`compteurs` : dernier numéro attribué ou relevé à l'activation, par préfixe.
Fichier absent : numérotation désactivée. Illisible ou d'un format plus
récent : numérotation désactivée, problème signalé dans le volet, fichier
réécrit seulement si l'utilisateur change les options.

### 4.2 Fiche « épouvantail » d'un document existant (D65)

`<bibliothèque>/Documents existants/PRO020.mogenref`, créée par l'import ;
modifiable à la main (indice, titre) ou par « Modifier la fiche… » :

```yaml
# Document existant hors MOGen (fiche « épouvantail »).
# (… en-tête explicatif écrit par MOGen …)
format: 1
reference: PRO20                  # telle qu'écrite dans le nom d'origine
titre: Réglage de la broche       # corrigeable ; gardé aux imports suivants
titre_lu: Réglage de la broche    # tenu par MOGen (dernier titre lu dans le nom)
indice: B                         # facultatif, saisi à la main
fichiers:                         # relatifs à la bibliothèque, ou absolus
- \\serveur\MO\Atelier\Réglage de la broche - PRO20.docx
- \\serveur\MO\Atelier\Réglage de la broche - PRO20.pdf
```

Nom du fichier : la référence sur 3 chiffres (une seule fiche par document).
L'utilisateur peut déplacer la fiche ailleurs dans la bibliothèque : l'import
la retrouve par sa référence. Le fichier d'origine n'est jamais modifié.

---

## 5. Format source (D5, D41)

**Depuis D41**, le fichier de l'utilisateur est une archive `.mogen` (zip) :

```
PRO-012_demontage-carter.mogen   (zip)
├── document.yaml      # contenu décrit ci-dessous
├── images/
│   └── carter.jpg     # seules les images utilisées par une figure (D43)
└── mogen.txt          # version du format d'archive
```

Le Word généré est écrit **à côté** du `.mogen`, jamais dedans. À
l'ouverture, l'archive est extraite dans un dossier de travail
(`MOGen/travail/…`, D42, D45) qui a la même forme que l'ancien dossier de
document : tout ce qui suit (YAML, chemins d'images relatifs au dossier du
document) reste valable.

Avant D41, un document était un dossier (`PRO-012_demontage-carter/` avec
`PRO-012.mogen.yaml` et `images/`) ; ces dossiers sont convertis à
l'ouverture (D44).

### 5.1 Exemple

Exemples complets et à jour (D69) : `document.yaml` de
`exemples/EXP001_remplacement-du-joint-de-carter.mogen` (mode opératoire) et de
`exemples/EXP002_consignation-des-machines.mogen` (procédure) ; chaque
fonctionnalité y est repérée par un commentaire « Vitrine : ». Contrôles :
`exemples/EXP099_vitrine-du-validateur.mogen`. L'extrait ci-dessous montre la
forme générale.

```yaml
pack: exemple                    # facultatif : pack du document (D35) ; absent = pack par défaut
metadonnees:
  reference: PRO-012
  titre: Démontage du carter de transmission
  type: mode-operatoire          # désigne la structure utilisée (pack)
  revision: B
  auteur: L. Exemple
  verificateur: ...
  approbateur: ...
  date: 2026-10-27

historique:
  - revision: A
    date: 2026-03-02
    auteur: L. Exemple
    objet: Création
  - revision: B
    date: 2026-10-27
    auteur: L. Exemple
    objet: Ajout de la consignation

sections:                        # hors étapes, forme générique (D17)
  - id: materiel
    titre: Matériel nécessaire
    blocs:
      - type: explication
        texte: Clé dynamométrique 10–60 N·m, douille de 13.
  - id: epi                      # sans titre : titre par défaut du pack
    blocs:
      - type: attention
        texte: Gants **anti-coupure** obligatoires.

etapes:
  - id: consignation
    titre: Consigner la machine
    blocs:
      - type: danger
        texte: Couper **et consigner** l'alimentation avant toute intervention.

  - id: demontage-carter
    titre: Démonter le carter
    blocs:
      - type: explication
        texte: Desserrer les **4 vis M8** (couple 25 N·m), voir [[etape:consignation]].
      - type: remarque
        texte: |                 # « | » : texte sur plusieurs lignes
          Surface d'appui de 120 mm^2^.
          Jeu ~ 0,5 mm.
    figure:                      # ancienne forme (une figure), toujours lue et gardée
      fichier: images/carter.jpg
      titre: Carter vu de face

  - id: remontage                # plusieurs figures (D58)
    titre: Remonter le carter
    blocs:
      - type: explication
        texte: Reposer le joint puis le carter.
    disposition_figures: cote    # facultatif : déroge à la disposition du pack
    figures:
      - fichier: images/joint.jpg
        titre: Joint en place
      - fichier: images/capture-20261103-142530.png   # image collée dans l'éditeur
        titre: Ordre de serrage
```

Règles de forme (contrôlées par `lecteur.py`) :

| Niveau | Clés autorisées |
|--------|-----------------|
| racine | `pack` (nom du pack, D35), `options` (`titres_etapes_facultatifs`, D39), `metadonnees`, `historique`, `sections`, `introduction` (blocs du début de la partie opératoire, D38), `etapes` (étapes et groupes, D37) |
| groupe (élément d'`etapes` portant `groupe:`) | `groupe` (titre), `blocs`, `etapes` (étapes et sous-groupes ; 2 niveaux au plus) |
| `metadonnees` | libres (liste fixée par le pack) ; valeurs simples uniquement |
| ligne d'`historique` | `revision`, `date`, `auteur`, `objet` |
| section | `id`, `titre`, `blocs` |
| étape | `id`, `titre`, `blocs`, `disposition_figures` (`dessous` / `cote`, D58), `figures` (liste de figures, D58) ; ancienne forme `figure` (une figure) toujours lue |
| bloc | `type`, `liste` (`puces` ou `numeros`, D36), `genere` (`references` : liste des documents de référence, D67), `texte`, `schema` (schéma bloc, avec `type: schema`, D68) |
| schéma (`schema:` d'un bloc, D68) | `titre` (légende facultative), `elements`, `liaisons` |
| élément de schéma | `id`, `forme` (rectangle, arrondi, losange, cercle, texte), `position` ([x, y] mm, coin haut gauche), `taille` ([largeur, hauteur] mm), `texte`, `couleur` (absente = #263238), `fond` (absent = sans fond) |
| liaison de schéma | `de`, `vers` (identifiants des éléments), `couleur` (absente = #263238) |
| figure | `fichier`, `titre`, `rotation` (0 / 90 / 180 / 270, D59), `recadrage` ([gauche, haut, droite, bas], D59), `annotations` (liste, D60) |
| annotation | `forme` (cercle, rectangle, trait, fleche, texte), `points`, `couleur`, `epaisseur`, `texte`, `taille` (D60), `fond` (texte, D62) |

- Toute autre clé est une **erreur** (une faute de frappe ferait sinon
  disparaître du contenu).
- Dates au format **AAAA-MM-JJ** ; tout autre format est une erreur.
- Indice de révision : à écrire **entre guillemets** s'il est numérique
  (`revision: "02"`) ; sinon YAML lit un nombre (02 → 2) et un
  avertissement est émis.
- Texte d'un bloc : simple, entre guillemets, ou bloc littéral `|`. Les
  espaces et retours à la ligne de fin sont retirés.
- Fichier en **UTF-8** (avec ou sans BOM).
- Précision des positions dans un texte : ligne et colonne exactes pour un
  texte sur une ligne (guillemets compris) ; ligne exacte sans colonne dans
  un bloc `|` ; approximative pour un texte replié sur plusieurs lignes sans
  `|`.

### 5.2 Balisage léger dans le texte des blocs (D6)

| Effet | Syntaxe |
|-------|---------|
| Gras | `**texte**` |
| Italique | `*texte*` |
| Souligné | `__texte__` |
| Exposant | `^texte^` |
| Indice | `~texte~` |
| Référence à une étape | `[[etape:id]]` |
| Référence à un autre document (D50 ; le document entier) | `[[doc:DOC012]]` |
| Texte en couleur (D66) | `{#E53935}texte{/}` |
| Caractère littéral | `\` devant le caractère (`\*`, `\^`, `\{`…) |

Ce balisage est **propre à MOGen** (analysé par `balisage.py`) : ce n'est pas
du Markdown complet, même si gras et italique en reprennent la syntaxe.
`__texte__` signifie souligné, et non gras comme en Markdown.

Règles de lecture retenues (détail et justification dans l'en-tête de
`balisage.py`) :

1. **Bascule** : un délimiteur active son style s'il est inactif, le
   désactive sinon. Les chevauchements (`**a *b** c*`) sont acceptés.
2. **Règle des espaces** : un délimiteur n'ouvre que s'il est suivi d'un
   caractère non blanc, et ne ferme que s'il est précédé d'un caractère non
   blanc. « ~ 5 mm », « 2 * 3 », « a ^ b » restent donc du texte sans
   échappement.
3. Délimiteurs doubles prioritaires (`**` avant `*`) ; un `_` isolé est du
   texte (« nom_fichier »).
4. `\` n'échappe que `\ * _ ^ ~ [ ]` ; ailleurs il reste tel quel, pour les
   chemins Windows (« D:\Dossier »).
5. Une référence prend le style actif ; son contenu n'est pas analysé.
6. Exposant + indice sur le même texte : erreur (impossible dans Word).
7. L'analyse ne s'arrête jamais : chaque problème devient un diagnostic et le
   texte fautif est conservé.

Réécriture (`serialiser`, utilisée par la future GUI) : n'échappe que le
strict nécessaire ; les espaces au bord d'un passage mis en forme sont placés
à l'extérieur du balisage (`**a **` → `**a** `). Garantie testée :
`analyser(serialiser(x)) == x` pour tout contenu sans espace au bord d'un
passage stylé.

### 5.3 Identifiants d'étape et de section

Les identifiants de section suivent la même forme (contrôle au validateur).

Forme : minuscules sans accent, chiffres et tirets simples, commençant par
une lettre (`consignation`, `demontage-carter`), **32 caractères maximum**.
Raison : chaque étape devient un signet Word (renvois, D7), dont le nom est
limité à 40 caractères et n'accepte que lettres, chiffres et `_` ; le rendu
ajoutera un préfixe et convertira `-` en `_`.
`balisage.py` accepte toute référence de forme `[[etape:X]]` (X sans espace,
`#` ni crochet) ; la forme et l'existence de X sont contrôlées par le
validateur.

### 5.4 Types de blocs

Liste fixée par la **structure** du pack. Valeurs prévues par défaut :
`explication`, `remarque`, `attention`, `danger`. Chaque type correspond à un
style du modèle Word.

Type **réservé** `schema` (D68) : bloc qui porte un schéma (une image, pas
de style de paragraphe). Exemple :

```yaml
      - type: schema
        schema:
          titre: Logique de consignation      # facultatif : légende « Figure n – … »
          elements:
            - id: b1
              forme: arrondi
              position: [0, 0]                # mm, coin haut gauche
              taille: [30, 12]                # mm
              texte: Début
              fond: '#FFFFFF'
            - id: b2
              forme: losange
              position: [-2, 22]
              taille: [34, 18]
              texte: Machine arrêtée ?
              fond: '#FFFFFF'
          liaisons:
            - de: b1
              vers: b2
```

---

## 6. Pack charte + structure (D11, D30–D34)

Un **pack** est un dossier qui définit l'apparence et les règles d'un ou
plusieurs types de document (D57) ; les fichiers `.mogen` ne contiennent que
le contenu.
Changer la charte = modifier `modele.docx` une fois ; il s'exporte en `.zip`
pour être partagé (`mogen.bat pack exporter / importer`).

```
packs/exemple/
├── modele.docx        # apparence : styles, en-tête, pied de page, page de garde, cartouche
├── structure.yaml     # règles + réglages de mise en page du type par défaut
├── structure-<nom>.yaml  # facultatif (D57) : un fichier complet par type supplémentaire
└── (logo, etc.)
```

Types de document (D57) : `structure.yaml` = type par défaut ; chaque
`structure-<nom>.yaml` (racine du pack) = type `<nom>`, fichier **complet**
de même forme (§6.1), clé `nom: <nom>` et clé `libelle` obligatoires. Le
type d'un document est sa métadonnée `type` ; voir D57 pour les règles (type
vide, inconnu, pack à un seul type). Exemples : pack `exemple` livré (mode
opératoire à chapitres, `structure-procedure.yaml`, D69) ; pack `standard_entreprise`
de l'auteur (mode opératoire, `structure-procedure.yaml`,
`structure-plan-controle.yaml`).

Pack d'un document (D35) : celui de sa clé `pack:`, sinon le pack par
défaut de `mogen.toml` ; en ligne de commande, `--pack DOSSIER` est
prioritaire. Les packs installés sont les sous-dossiers du dossier des packs
qui contiennent un `structure.yaml` (`pack.CataloguePacks`, qui garde les
packs lus en mémoire et les relit si l'un de leurs fichiers `structure*.yaml`
change, apparaît ou disparaît).

### 6.1 `structure.yaml`

Découpage de la partie opératoire (D37), facultatif :

```yaml
operatoire:
  niveaux:                       # 0 à 2, du plus haut au plus bas
    - nom: Chapitre
      format_titre: "{numero}. {titre}"
      style_titre: Titre 2       # défaut : Titre (n + 1) ; penser à style_titre_etape
  etapes_hors_groupe: false      # défaut : false s'il y a des niveaux
  numerotation: par_niveau       # continue (1, 2, 3…, défaut) ou par_niveau (1.1, 1.2, 2.1…)
```

Groupes : niveau 1 numérotés 1, 2… ; niveau 2 « 1.1 »… Étapes en
`par_niveau` : numéro du groupe qui les contient directement + rang. Le
validateur signale : groupes dans un pack sans niveaux, niveau non prévu,
sous-groupe hors groupe, titre vide, groupe vide (avertissement), étape hors
groupe du niveau le plus bas si `etapes_hors_groupe: false`, et en
`par_niveau` un groupe mêlant étapes et sous-groupes (numéros ambigus).


Exemple complet et commenté : `packs/exemple/structure.yaml`. Clés :

| Clé | Contenu | Défaut |
|-----|---------|--------|
| `nom` | nom du type, comparé à la métadonnée `type` | obligatoire |
| `metadonnees.obligatoires` / `.facultatives` | listes de noms | obligatoires : requis |
| `revision` | `lettres` ou `nombres` (D23) | `lettres` |
| `sections` | liste de `{id, titre, obligatoire, references}` (ordre du document) ; `references: true` = section des documents de référence (D67) | aucune |
| `types_blocs` | `type: {style, prefixe}` — style de paragraphe Word, préfixe en gras | requis (≥ 1) |
| `libelle` | nom affiché du type (D57) : champ `{{ libelle_type }}`, éditeur | `Mode opératoire` ; **obligatoire** dans un `structure-<nom>.yaml` |
| `operatoire.element` | nom d'un élément de la partie opératoire (D57) : « Tâche », « Contrôle » | `Étape` |
| `rendu.titre_partie_etapes` | titre avant la 1re étape (`""` : aucun) | `Mode opératoire` |
| `rendu.style_titre_section` / `style_titre_partie_etapes` / `style_titre_etape` | styles des titres | `Heading 1` / `Heading 1` / `Heading 2` |
| `rendu.format_titre_etape` | repères `{numero}` (1 fois), `{titre}` | `Étape {numero} – {titre}` |
| `rendu.format_titre_etape_sans_titre` | titre d'une étape sans titre (D39) ; repère `{numero}` | `Étape {numero}` |
| `rendu.format_reference` | repère `{numero}` (devient un renvoi Word) | `étape {numero}` |
| `rendu.style_reference_document` | **style de caractère** des références à un autre document (D50) ; absent du modèle : avertissement | `MOGen Référence` |
| `rendu.format_date` | codes `strftime` | `%d/%m/%Y` |
| `rendu.style_liste_puces` / `style_liste_numeros` | styles Word dont la numérotation sert aux blocs en liste (D36) ; absents : avertissement, génération refusée seulement si le document a des listes | `List Bullet` / `List Number` |
| `rendu.figure.disposition` | `dessous` ou `cote` (D31) | `dessous` |
| `rendu.figure.largeur_max` / `hauteur_max` | fraction de la largeur (ou de la colonne) / hauteur de texte | 0.8 / 0.45 |
| `rendu.figure.largeur_colonne` | disposition `cote` : part de la largeur pour la figure | 0.45 |
| `rendu.figure.par_rangee` | disposition `dessous`, étape à plusieurs figures : figures côte à côte par rangée, 1 à 4 (D58) | 2 |
| `rendu.figure.resolution` | dpi des images dans le Word à leur taille imprimée ; plus fines : réduites au rendu ; 0 = jamais ; 72 à 600 (D59) | 200 |
| `rendu.palette` | palette commune du texte des blocs et des annotations, « #RRGGBB » entre guillemets, 1 à 32, la première = couleur par défaut des annotations (D60, D66) ; ancienne place `rendu.figure.palette` encore lue | 22 couleurs : charte, neutres, teintes vives |
| `rendu.figure.police` | police du texte des annotations et des schémas blocs, fichier .ttf / .otf / .ttc relatif au dossier du pack (D60, D68) | aucune (pas de texte) |
| `rendu.figure.style` / `style_legende` / `format_legende` | styles et texte de la légende | `MOGen Figure` / `Caption` / `Figure {numero} – {titre}` |

Styles prédéfinis de Word : nom anglais ou français usuel (« Titre 1 »,
« Légende ») ; Word les enregistre sous leur nom anglais. Clé inconnue,
valeur invalide : erreur avec la ligne.

### 6.2 Préparer `modele.docx` (dans Word, sans programmation)

1. **Champs** (D30), tapés d'un seul trait (une balise retouchée lettre par
   lettre peut être découpée par Word et devenir illisible) :
   - une variable par métadonnée prévue : `{{ reference }}`, `{{ titre }}`,
     `{{ type }}`, `{{ revision }}`, `{{ auteur }}`, `{{ date }}`,
     `{{ verificateur }}`, `{{ approbateur }}` (vides si non renseignées ;
     dates au `format_date`) ;
   - `{{ date_generation }}` : date du jour ;
   - `{{ libelle_type }}` : nom affiché du type du document (clé `libelle`,
     D57), ex. « Procédure » ; à placer sur la page de garde d'un modèle
     partagé par plusieurs types (`{{ type }}` donne l'identifiant
     « procedure ») ;
   - historique : dans un tableau, une ligne contenant `{%tr for r in historique %}`,
     une ligne `{{ r.indice }}` | `{{ r.date }}` | `{{ r.auteur }}` | `{{ r.objet }}`,
     une ligne `{%tr endfor %}` (les lignes de balises disparaissent) ;
   - utilisables aussi dans l'en-tête et le pied de page.
2. **`{{ corps }}`** seul dans un paragraphe du texte principal (pas dans un
   tableau, ni dans l'en-tête) : MOGen y écrit sections et étapes.
3. **Styles de paragraphe** nommés dans `structure.yaml` (pack exemple :
   `MOGen Explication`, `MOGen Remarque`, `MOGen Attention`, `MOGen Danger`,
   `MOGen Figure`, `Titre 1`, `Titre 2`, `Légende`), et pour les blocs en
   liste les styles `Liste à puces` et `Liste numérotée` (avec leur puce et
   leur numérotation : seules celles-ci et leurs retraits sont repris). L'apparence des encadrés
   (bordure, trame, retrait) est réglée dans ces styles. Un style prédéfini
   jamais utilisé n'est pas enregistré par Word : l'appliquer une fois.
   Références à un autre document (D50) : un **style de caractère** (Word :
   Nouveau style, type « Caractère ») au nom de
   `rendu.style_reference_document` (pack exemple : `MOGen Référence`, gras
   bleu). Sans lui, avertissement et référence en texte simple.
4. **Sommaire** : insérer une table des matières Word (niveaux 1–2) ; Word
   la calcule à l'ouverture (« mettre à jour les champs ? » → Oui).
5. Enregistrer en **.docx** (pas .dotx).

`mogen.bat pack verifier` liste ce qui manque. Le modèle d'exemple est
fabriqué par `outils/creer_pack_exemple.py` (reproductible, et montre
comment chaque élément est construit).

### 6.3 Ce que produit le corps (D33)

Sections (titre du document ou titre par défaut du pack, puis blocs) ;
titre `titre_partie_etapes` ; pour chaque étape : titre (numéro dans le
signet `_MOGen_<id>`), blocs (style du type, préfixe en gras, sauts de ligne
internes), figures (mise à l'échelle dans le cadre maximal, proportions
gardées ; rangées ou colonne de droite selon la disposition, D58), chacune
avec sa légende « Figure n – titre » (champ SEQ). Une référence
`[[etape:x]]` devient « étape » + champ REF vers le signet ; une référence
`[[doc:DOC012]]` devient « DOC012 », la seule référence du document cité,
au style de caractère du pack (D50).
Introduction (D38) : ses blocs, juste après le titre « Mode opératoire ».
Groupe (D37) : titre au format et au style de son niveau, puis ses blocs
d'introduction ; le numéro d'une étape (signet, renvois) suit la
numérotation du pack.
Bloc en liste (D36) : préfixe éventuel en paragraphe à part, puis un
paragraphe numéroté par ligne non vide (style du type de bloc, numérotation
du style de liste, retraits calculés pour garder un seul encadré).

---

## 7. Contrôles (D18)

### 7.1 Faits par le lecteur (écrits)

- Syntaxe YAML, clé en double, fichier vide, encodage (bloquants).
- `disposition_figures` hors `dessous` / `cote` ; `figure:` et `figures:`
  dans la même étape (D58).
- `rotation` hors 0 / 90 / 180 / 270 ; `recadrage` qui n'est pas quatre
  nombres de 0 à 1 avec gauche < droite et haut < bas (D59).
- Annotation : forme inconnue, nombre de points faux, couleur hors
  « #RRGGBB », épaisseur ou taille hors ]0 ; 0,5], texte vide (D60).
- Schéma bloc (D68) : type autre que `schema` avec une clé `schema:` ;
  `texte`, `liste` ou `genere` sur un schéma ; élément sans `id` valide, de
  forme inconnue, `position` / `taille` qui ne sont pas deux nombres (taille
  positive, 1000 mm au plus), couleur hors « #RRGGBB » ; liaison sans `de`
  ou `vers` (élément ou liaison non lus, conservés dans le fichier).
- Type des éléments (liste, groupe de champs, texte attendus).
- Clés inconnues.
- Dates illisibles dans l'historique.
- Indice de révision lu comme un nombre (avertissement).
- Balisage : passage non fermé, référence mal formée ou non fermée,
  exposant + indice combinés.

### 7.2 Faits par le validateur (écrits)

Règles de la structure par défaut (D22–D24) ; erreurs sauf mention.

- **Métadonnées** : obligatoire absente ou vide ; champ non prévu
  (avertissement) ; `type` différent du nom de la structure (avertissement,
  en attendant les packs) ; `date` hors format AAAA-MM-JJ.
- **Révisions** (D23) : indice absent, au mauvais format, en double, hors
  ordre ; date absente ou antérieure à la précédente ; auteur ou objet
  absent ; historique vide ; révision courante absente de l'historique ou
  qui n'en est pas la dernière ligne ; date du document différente de celle
  de la dernière révision (avertissement).
- **Sections** : identifiant absent ou mal formé, inconnu de la structure,
  en double ; section sans bloc ; section obligatoire absente.
- **Étapes** : aucune étape ; identifiant absent, mal formé ou en double ;
  sans titre ; sans bloc.
- **Blocs** : type absent ou inconnu ; bloc vide.
- **Schémas blocs** (D68) : schéma vide ; identifiant d'élément en double ;
  liaison vers un élément absent ou vers lui-même ; texte libre vide ;
  liaison en double (avertissement).
- **Références** : étape visée inexistante ; ancienne forme
  `[[doc:REF#x]]` (avertissement : partie « #x » ignorée, D50).
- **Figures** (chacune, « la figure 2 de l'étape x » quand l'étape en a
  plusieurs, D58) : titre absent ; fichier non indiqué ou introuvable ; format
  hors jpg, jpeg, png, gif, bmp, tif, tiff ; chemin absolu ou hors du dossier
  du document (avertissement, D16). Image corrompue : contrôle prévu avec le
  rendu (Pillow).

- **Référence du document** (D48, D64, `bibliotheque.controler_reference`,
  seulement pour un document rangé dans la bibliothèque, éditeur et ligne de
  commande) : hors format (avertissement, avec proposition) ; déjà portée par
  un autre document de la bibliothèque, **document existant hors MOGen
  compris** (D65), PRO12 = PRO012 (erreur ; enregistrement refusé dans
  l'éditeur, message qui dit s'il s'agit d'un document existant).

- **Documents cités** (D50, `bibliotheque.controler_references_documents`,
  avec une bibliothèque configurée, éditeur et ligne de commande) : document
  cité par `[[doc:…]]` introuvable dans la bibliothèque (avertissement, une
  fois par document et par bloc).

Une même cause peut donner un message du lecteur et un du validateur
(« clé inconnue titr » puis « étape sans titre ») : chaque message reste vrai
et corriger la cause fait disparaître les deux.

Format des messages : `PRO-012_demontage-carter.mogen:34 : la figure de l'étape « demontage-carter » n'a pas de titre.`
(ligne de `document.yaml` dans l'archive, D46 ; pour un ancien `.mogen.yaml` lu en ligne de commande : nom de ce fichier).

---

## 8. Configuration (D12)

Fichier `mogen.toml`, dans le dossier principal (lu avec `tomllib`, inclus
dans Python 3.11+). Les chemins **relatifs** sont résolus par rapport au
dossier de `mogen.toml` (D16) ; un chemin absolu reste accepté pour un outil
installé ailleurs. **Modifiable à la main ou par Fichier › Préférences
(Ctrl+,, D55)** : l'éditeur ne change que les lignes des réglages modifiés
(voir D55 pour les règles exactes) et refuse d'écrire un fichier invalide.

Écrit (`config.py`) :

```toml
[packs]
dossier = "packs"      # dossier contenant un sous-dossier par pack
defaut = "exemple"     # pack utilisé par défaut (D32)

[bibliotheque]                         # facultatif (D47)
dossier = 'D:\ModesOperatoires'        # dossier où sont rangés les .mogen
dossiers_existants = ['\\serveur\MO', 'D:\Anciens MO']   # D65 : Word / PDF existants
                                       # à importer (liste ; facultatif)
```

`dossiers_existants` : liste de chemins (texte non vide), sinon erreur ;
leur existence n'est pas vérifiée à la lecture (un serveur peut être éteint) :
l'import le signale. Les Préférences l'écrivent sur une ligne ; une liste
écrite à la main sur plusieurs lignes est remplacée en entier.

Chemin Windows **entre apostrophes** (chaîne littérale TOML) : les `\`
s'écrivent tels quels ; entre guillemets, il faudrait les doubler. Le
`mogen.toml` livré contient la section `[bibliotheque]` avec la ligne
`dossier` en commentaire (section sans `dossier` = pas de bibliothèque).

Conversion PDF (D52, D54), diffusion (D49) et apparence (D56), toutes les
clés facultatives :

```toml
[conversion_pdf]
moteur = "word"                # "word" (défaut : Word par PowerShell), "libreoffice" ou "docbuilder"
# powershell = "powershell.exe"   # commande ou chemin de PowerShell (défaut : PATH)
# libreoffice = 'D:\PortableApps\LibreOfficePortable\App\libreoffice\program\soffice.exe'
# docbuilder = 'outils\Doc builder\docbuilder.exe'   # Document Builder (D54, à l'essai)
# delai = 300                     # secondes au plus par conversion

[diffusion]
dossier = 'D:\Diffusion'       # un sous-dossier par référence y est créé

[interface]
# theme = "systeme"              # "systeme" (défaut), "clair" ou "sombre"
# taille_texte = 0               # points (7 à 20) ; 0 = taille du système
# langue = "auto"                # D72 : "auto" (défaut), "fr" ou "en" ; aussi pour la ligne de commande
```

`langue` (D72) : « auto » = langue de l'interface de Windows si MOGen la
connaît, sinon anglais ; toute langue dont le dossier existe dans
`mogen/traductions/` est acceptée, une autre valeur est refusée. Lu au
démarrage par `config.reglage_langue` (fichier invalide : « auto », sans
message ; l'erreur est signalée ensuite par la lecture normale). Le
`mogen.toml` livré gagne la ligne `# langue = "auto"` dans `[interface]`
(sinon les Préférences l'ajoutent à la fin de la section).

Le `mogen.toml` livré contient ces sections avec leurs lignes en
commentaire (Word par défaut, pas de diffusion, thème du système) : ce sont
les **modèles** que Fichier › Préférences active à leur place. Fichier
absent : valeurs par défaut (sans bibliothèque, PDF par Word, pas de
diffusion, thème du système) ; Préférences le crée. Clé ou section inconnue,
moteur inconnu, délai qui n'est pas un nombre entier positif, thème inconnu,
taille du texte hors 0 ou 7–20, langue non disponible, dossier de diffusion **dans** le dossier de
la bibliothèque (les copies figées y deviendraient des doublons de
référence) : erreur.

---

## 9. Dépendances

Installées **dans le Python portable** (`python\Lib\site-packages`) par
`installer_dependances.bat`, qui lit `requirements.txt`. Pas de `--user` (les
bibliothèques partiraient dans `%APPDATA%` et MOGen ne serait plus
autonome) ; pas de droits administrateur nécessaires. Le .bat transmet ses
arguments à pip (ex. `--proxy http://adresse:port`).

`requirements.txt` ne contient que les bibliothèques des modules déjà écrits
(aujourd'hui : `ruamel.yaml>=0.18`, `PySide6-Essentials>=6.8`, `python-docx>=1.1`,
`docxtpl>=0.18` — ce dernier apporte Jinja2 ; python-docx apporte lxml —,
`Pillow>=10.0`, D59 ; `Babel>=2.12`, D72, **outil de traduction seulement** :
le logiciel n'en a pas besoin pour fonctionner) ;
chaque nouveau module y ajoute les siennes. Le format `.mogen` (D41) n'en
ajoute aucune (`zipfile`, bibliothèque standard ; corbeille par
`QFile.moveToTrash`, déjà dans PySide6), la bibliothèque (D47) non plus
(`json`, bibliothèque standard), la conversion PDF non plus (Word est
piloté par PowerShell, présent sur tout Windows : **pas de pywin32**, D52 ;
`subprocess`, bibliothèque standard), les préférences non plus (écriture de
`mogen.toml` sans `tomlkit`, D55 ; Word d'essai par python-docx, déjà
présent), le mode sombre non plus (style Fusion, fourni avec Qt), l'identité
visuelle non plus (D70 : icônes Lucide copiées en SVG dans `mogen/gui/icones`,
lues par QtSvg, inclus dans PySide6-Essentials ; pour ajouter une icône,
copier son SVG depuis le paquet `lucide-static`, dossier `icons`, et la
nommer dans `icones.FICHIERS`).

Programme externe facultatif : **ONLYOFFICE Document Builder** (D54),
archive zip extraite dans `outils\Doc builder\` (hors Git), sans
installation ni droits administrateur ; version gratuite avec filigrane.

| Bibliothèque | Usage |
|--------------|-------|
| `ruamel.yaml` (D13) | Lecture et réécriture du source, avec numéros de ligne et conservation des commentaires |
| `Pillow` (D59) | Images des figures pour le Word : rotation, recadrage, réduction (`images.py`) ; lecture des dimensions |
| `python-docx` | Construction du corps du document, vérification des styles du modèle, Word d'essai des préférences |
| `docxtpl` (D30) | Remplissage des champs du modèle (page de garde, cartouche, historique, en-têtes) |
| `PySide6-Essentials` (D21) | Interface graphique (`mogen/gui`) ; ses programmes `lupdate`, `lrelease`, `linguist` et ses fichiers `qtbase_<langue>.qm` servent aux traductions (D72) |
| `Babel` (D72) | Outil des traductions du cœur (`outils/traductions.py`) : extraction des `_("…")`, mise à jour de `mogen.po`, compilation en `mogen.mo`. La lecture des `.mo` par MOGen se fait avec `gettext`, de la bibliothèque standard |

---

## 10. Conventions de code

- Chaque module commence par un en-tête : rôle, place dans l'architecture,
  conventions.
- Docstrings sur toutes les fonctions et classes (paramètres, retour,
  exceptions).
- Commentaires sur les choix non évidents et les règles métier.
- Noms explicites ; commentaires et messages utilisateur en français.
- Aucune erreur de saisie ne produit de traceback : elle devient un
  diagnostic `fichier:ligne : message`.
- Petites étapes testables ; chaque étape indique comment la tester.
- **Textes visibles traduisibles** (D72 ; détail : en-têtes de
  `traduction.py` et `gui/langue.py`) : écrits en français ; interface :
  `self.tr("…")` dans une classe Qt, `QCoreApplication.translate("Contexte",
  "…")` ailleurs, `QT_TRANSLATE_NOOP` pour une constante de module ; cœur :
  `_("…")`, `ngettext`, `N_` pour une constante. **Phrase complète avec
  champs nommés** remplis après traduction (`.format(nom=…)`), jamais de
  f-string ni de phrase construite par morceaux ; pas de variable `_` dans
  un module qui importe `_` ; précision pour le traducteur de l'interface :
  2ᵉ argument de `tr`, pas un commentaire. Après un ajout de texte :
  `traductions.bat extraire`, traduire, `traductions.bat compiler` (sinon
  `test_traductions` échoue). **Constante de module ou de classe** : marquée
  `QT_TRANSLATE_NOOP("contexte", …)` (interface) ou `N_(…)` (cœur), traduite à
  l'affichage ; jamais de texte traduit en **valeur par défaut** d'argument
  (évaluée une fois, à l'import : `None` puis traduction dans le corps) ; jamais
  de **logique sur un texte affiché** (`currentText() == …`) : donnée de la ligne.
  **Pluriel** : cœur, `ngettext("{n} erreur", "{n} erreurs", n).format(n=n)` ;
  interface, deux textes choisis par le code (`1 bloc` / `{nombre} blocs`) ;
  pas de `%n` de Qt ni de forme « (s) ». **Pas de mot inséré dans une phrase**
  (article, accord) : une phrase entière par cas. Avec `self.tr`, le contexte du `.ts` est le
  **nom de la classe où le texte est écrit** ; une sous-classe qui hérite de
  la méthode reste traduite (vérifié avec PySide6 6.12).

---

## 11. Décisions ouvertes

- **Changement de langue** (D72) : **terminé** — partie 1 (mécanisme,
  réglage, outil, test) en 1.6.0 ; partie 2 (interface) en 1.7.0 ; partie 3
  (cœur) en 1.8.0. Ajouter une langue : `traductions.bat ajouter <code>`,
  traduire `interface.ts` (Qt Linguist) et `mogen.po`, `traductions.bat
  compiler`. Reste ouvert, si le besoin vient : textes par défaut des packs
  et contenu créé par MOGen (« Nouvelle étape ») dans la langue de
  l'interface plutôt qu'en français.
  Hors périmètre : langue des documents Word (pack) ; textes venant du pack
  (titres de sections, noms des niveaux et des éléments, types de blocs) ;
  formats régionaux des dates et nombres (le format de la date de la boîte de
  récupération est donné par la traduction).

- **Identité visuelle** (D70, D71) : terminée. Point écarté par l'auteur :
  rendu du panneau d'édition proche du Word (la présentation structurée
  reste). Écart de quelques pixels entre icône et texte des boutons : imposé
  par Fusion, laissé tel quel. Repères de l'arbre : sur l'élément concerné
  seulement (pas sur le chapitre qui le contient) ; les diagnostics sans
  élément identifiable n'y figurent pas.

- **Images** : compression automatique des photos lourdes (aujourd'hui
  l'image est insérée telle quelle, seule sa taille d'affichage est
  calculée ; une image illisible bloque la génération avec un message).
- **Listes à plusieurs niveaux**, ou mélange texte + liste dans un bloc :
  non prévus (D36) ; à rediscuter si le besoin apparaît.
- **Ouvrir le YAML d'un `.mogen` dans un éditeur de texte** : plus possible
  directement (D41). Si le besoin revient (dépannage), prévoir une commande
  « extraire / réintégrer » plutôt que de rouvrir l'accès au dossier de travail.
- **Références (D48), limites connues** : numéro au-delà de 999 accepté
  avec ses chiffres (`PRO1000`), choix fait sans demande explicite ; un
  document **copié ou déplacé dans l'Explorateur** n'est pris en compte pour
  l'unicité qu'après son ouverture dans MOGen ou « Actualiser » ; les
  exemples des tests gardent `PRO-012` (hors bibliothèque, aucun message ; les
  exemples livrés suivent le format : EXP001, D69) ; pas
  de commande pour renommer en masse les anciennes références (à faire si
  le besoin apparaît).
- **Conversion PDF par Word (D52), à vérifier sous Windows** (impossible à
  tester ici) : un PowerShell restreint par l'entreprise (mode « langage
  contraint », AppLocker) peut refuser le pilotage de Word — repli : moteur
  `libreoffice` ; après un **délai dépassé**, un `WINWORD.EXE` invisible peut
  rester ouvert (le fermer dans le gestionnaire des tâches) ; une boîte de
  Word inattendue (compléments, document protégé) bloquerait jusqu'au délai.
  **LibreOffice** ne recalcule pas toujours le sommaire comme Word : à
  contrôler sur le pack de l'entreprise. Pendant la conversion, **l'éditeur
  est figé** (curseur d'attente, plusieurs secondes avec Word) : passer la
  conversion en tâche de fond si cela gêne.
- **Document Builder (D54), à l'essai** : jamais lancé pour de vrai ici
  (simulé). À vérifier par l'auteur avec Préférences › Conversion PDF ›
  « Tester la conversion » : le programme se lance-t-il sans droits
  administrateur et sans installation (dossier extrait copié tel quel) ?
  `builderJS.SetTmpFolder` / `OpenFile` / `SaveFile("pdf", …)` et
  `UpdateAllTOC` acceptés par la version téléchargée ? Sommaire juste (trois
  titres, pages 1, 2, 2) ? Filigrane présent (annoncé par ONLYOFFICE pour la
  version gratuite) ? Rendu du pack de l'entreprise fidèle à Word ? Durée du
  premier lancement (recensement des polices) ? Si le filigrane est
  confirmé, Document Builder ne peut pas produire les documents officiels
  sans licence : décision à prendre (licence, retour à LibreOffice, ou
  amélioration du moteur LibreOffice par son API UNO pour le sommaire).
- **Figures (D58–D62), limites connues** : annotations — texte d'une seule
  ligne (fond réglable, D62), pas d'annulation à l'intérieur de la fenêtre
  (Annuler la referme sans rien changer ; Ctrl+Z annule ensuite toute la
  retouche), pas de redimensionnement d'un texte à la souris (réglage
  « Texte »), outil Texte grisé si le pack n'a pas de police. Le pack de
  l'entreprise doit recevoir `rendu.figure.police` (et sa police) pour
  permettre le texte. Limites de la partie 2 : pas d'angle libre ; une photo recadrée très
  petite puis agrandie dans le Word paraît floue (pas d'avertissement) ;
  aperçu de l'éditeur calculé par Qt, Word par Pillow (mêmes règles
  d'arrondi, `retouche.boite_pixels` = `images._boite`). Limite de la partie 1 :
  dans une rangée, une image très allongée (panorama) réduit la hauteur de
  ses voisines (même hauteur imposée) ; une étape à disposition `cote` et à
  beaucoup de figures donne une longue colonne de droite (le texte reste en
  haut à gauche).
- **Types de document (D57), suite prévue** : (1) éditeur — listes
  « Type » (D61) et noms d'éléments (D62) faits ; reste les messages du
  validateur qui disent « l'étape n » (accord en genre : « la tâche »,
  « le contrôle » — à prévoir dans le pack, ex. `operatoire.article`) ;
  messages du validateur qui disent encore « étape » ; (2) section
  « Éléments à contrôler » du plan de contrôle : rédigée à la main ou
  **remplie automatiquement** depuis les contrôles (proposé par Claude,
  décision de l'auteur attendue) ; (3) bibliothèque : filtre par type si le
  besoin apparaît.
- **Mode sombre (D56)** : vérifié ici sur la boîte des préférences
  seulement. À confirmer à l'usage dans l'éditeur : bordure claire des cartes
  de blocs (`#d5d9e0`), textes gris (`#6b7280`), pastilles claires sur fond
  sombre. À ajuster si l'un d'eux gêne (couleurs à faire dépendre du thème).
- **Préférences (D55), limites** : bibliothèque et pack par défaut
  appliqués au prochain démarrage seulement ; une ligne de `mogen.toml`
  écrite à la main sur plusieurs lignes (tableau TOML, chaîne `'''…'''`) n'est
  pas prévue (aucune clé de MOGen n'en a besoin) ; écrire un réglage remplace
  son éventuel commentaire de fin de ligne.
- **Diffusion (D49), limites connues** : les visas exigés sont les
  métadonnées nommées `verificateur` et `approbateur` (noms de D22) ; un pack
  qui en utiliserait d'autres demanderait un réglage. Pas de
  **« retirer une diffusion »** dans MOGen (fichiers en lecture seule à
  retirer dans l'Explorateur, copie figée en dernier). Le dossier de
  diffusion doit être **hors** du dossier de la bibliothèque (`mogen.toml`
  refusé sinon : les copies figées seraient indexées comme doublons de
  référence). Pas de consultation des révisions diffusées depuis l'éditeur
  (ouvrir le dossier dans l'Explorateur).
- **Références entre documents (D50), limites connues** : la pastille et
  le contrôle utilisent l'index tel qu'il est en mémoire (un document rangé
  depuis peu par l'Explorateur n'est vu qu'après « Actualiser ») ; un
  document cité **renommé** (nouvelle référence) n'est pas suivi : ses
  citations deviennent « introuvables » et sont à corriger à la main (pas de
  renommage en masse) ; pas de liste « documents qui citent celui-ci ».
  Référence hors format D48 (« PRO-012 ») acceptée telle quelle si un
  document la porte.
- **Bibliothèque** : un document enregistré **hors** de la bibliothèque n'est
  pas indexé, sans message. À revoir si cela gêne (proposer de le ranger
  dans la bibliothèque ?).
- **Schémas blocs (D68), suite prévue** (découpage proposé à l'auteur) :
  **partie 2** — flèches à angles droits, libellés de flèche (en attendant :
  texte libre à fond blanc posé sur la flèche), grille magnétique réglable
  (aujourd'hui : arrondi au millimètre, points de grille affichés tous les
  5 mm), alignement ; **partie 3** — copier-coller, sélection multiple,
  styles d'éléments du pack (taille du texte, épaisseur : aujourd'hui fixes
  dans `schema.py`). **Bibliothèque de schémas** réutilisables : prévue
  (modèle `Schema` autonome), pas commencée. Limites connues de la
  partie 1 : texte trop long pour sa forme non signalé (il déborde ; agrandir
  la forme) ; en disposition `cote`, le schéma (dessiné sur la largeur de
  la page) est réduit à la colonne des blocs : ses textes y deviennent
  petits (une largeur de dessin propre à la colonne serait à prévoir si le
  besoin apparaît) ; la flèche vise le centre de l'élément (pas de point
  d'accroche choisi) ; deux flèches opposées entre deux mêmes éléments se
  superposent ; pas de « + Schéma » dans les sections (choix de l'auteur : étape,
  introduction, chapitre) ; le pack de l'entreprise doit avoir
  `rendu.figure.police` pour le texte des schémas (comme pour les
  annotations).

---

## 12. Journal

Sorti dans **`JOURNAL.md`** (demande de l'auteur, 2026-10-29) : ce fichier-ci
garde l'état et les décisions, le journal l'historique des étapes.
