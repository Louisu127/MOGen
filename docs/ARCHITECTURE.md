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

**Version : 0.5.0** (règle D51). Dernière mise à jour : 2026-11-02 — état : étape 18 écrite
(lecture, validation, éditeur graphique à onglets, packs et sortie Word,
pack choisi par document, blocs en liste, chapitres réglés par le pack,
introduction de la partie opératoire, titres d'étape facultatifs, fichiers récents à l'accueil,
format de fichier `.mogen` (D41–D46), bibliothèque des documents et son
index (D47), références de document (D48), conversion PDF (D52), diffusion
des révisions (D49), bibliothèque sur la page d'accueil (D53),
références entre documents (D50), **préférences** (D55), **moteur PDF
Document Builder à l'essai** (D54), **mode sombre** (D56)).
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
| D6 | Mise en forme autorisée dans un bloc : **type de bloc**, **gras, italique, souligné, exposant, indice**, **référence à une autre étape**. Jamais de police, taille ou couleur. | La mise en forme est sémantique ; la charte garde le contrôle de l'apparence. Un jeu restreint protège aussi l'aller-retour GUI ↔ fichier. | 2026-10-27 |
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
| D48 | **Références de document** (étape 15), pour les documents **rangés dans la bibliothèque** : format **imposé** = **préfixe de 1 à 9 lettres majuscules** (A–Z) + **numéro sur 3 chiffres**, **sans séparateur** (`PRO012` ; zéros devant ; au-delà de 999 le numéro garde ses chiffres : `PRO1000` ; refusés : `PRO-012`, `PRO12`, `PRO0012`, `PRO000`). Hors format : **simple avertissement**, avec proposition évidente (`PRO-012` → `PRO012`). **Unicité** dans la bibliothèque (majuscules ignorées ; fiches dont le fichier existe) : référence déjà portée par un autre document = **erreur** des diagnostics et **enregistrement refusé**, le message **nommant le document** qui porte la référence (index relu juste avant ; le travail reste dans la copie de sécurité). « Nouveau document » refuse aussi un doublon. **Numérotation automatique** désactivée par défaut, réglée dans les **options de la bibliothèque** (volet Bibliothèque › Options…, ou `mogen.bat bibliotheque numerotation oui/non`), fichier `bibliotheque_mogen_options.json` à côté de l'index ; **un compteur par préfixe** ; à l'activation, dossier actualisé puis chaque compteur = **plus haut numéro enregistré** pour son préfixe ; numéro attribué = 1 + max(compteur, numéros de l'index) : jamais réutilisé. Dans « Nouveau document », un **préfixe seul** (`PRO`) reçoit le numéro suivant (`PRO013`, montré dans l'aperçu) ; une référence complète est gardée telle quelle et fait avancer le compteur si elle est plus haute. Un document rangé hors de la bibliothèque n'est pas contrôlé. | Choix de l'auteur (séparateur, 3 chiffres, compteur par préfixe, option dans la bibliothèque, avertissement, refus nommant le document). Options dans un fichier à part : l'index est recalculable (« Actualiser » le reconstruit), les options sont des réglages de l'utilisateur. Contrôle limité à la bibliothèque : l'unicité n'a de sens que dans un ensemble de documents, et les exemples ou documents de passage gardent leur référence sans bruit. | 2026-10-29 |
| D49 | **Révisions diffusées** (étape 16, option « C2 ») : Fichier › **Diffuser la révision…** (ou `mogen.bat diffuser FICHIER.mogen`) range dans `<dossier de diffusion>/<référence>/` la **copie figée** `<REF>_<rév>.mogen` et les documents officiels `<REF>_<rév>.docx` et `.pdf`, **en lecture seule**. Dossier de diffusion : **`mogen.toml`, `[diffusion] dossier`** (sans lui : diffusion refusée, message qui renvoie au réglage ; refusé s'il est dans la bibliothèque, dont l'index prendrait les copies figées pour des doublons). **Refusée** (tous les motifs listés) : document avec des erreurs, **vérificateur ou approbateur non renseigné** (cartouche complet obligatoire), référence ou révision vide, révision déjà diffusée. Confirmation demandée ; document enregistré d'abord s'il est modifié. Écriture sûre : fichiers produits dans un dossier provisoire `.en-cours-*`, placés ensuite, la copie figée **en dernier** (c'est elle qui marque la révision comme diffusée) ; un échec retire ce qui a été placé ; un Word ou PDF trouvé sans sa copie figée (diffusion interrompue) n'est jamais écrasé. **Après diffusion** : à la **première modification**, l'éditeur demande d'**ouvrir la révision suivante** (Oui : nouvelle ligne d'historique, indice suivant, date du jour, auteur du document ; la modification est appliquée ; un seul Ctrl+Z annule les deux — Annuler : rien ne change). Le bouton « Nouvelle révision » ne pose pas la question. Barre d'état : « révision diffusée ». | Choix de l'auteur (dossier dans mogen.toml, diffusion refusée sans visas, révision automatique à la modification). Pouvoir régénérer ou consulter une ancienne révision, que le `.mogen` courant ne contient plus (D41). Les visas ne sont pas obligatoires pour rédiger (D22), mais un document officiel diffusé doit avoir un cartouche complet. Proposer la révision suivante au moment de la modification évite d'altérer une révision diffusée sans bloquer le travail. Révision déjà diffusée **non remplaçable** depuis MOGen : un document officiel ne doit pas changer sous le même indice. | 2026-10-29 |
| D50 | **Références entre documents** (étape 17) : `[[doc:DOC012]]` vise un **document entier** — ni étape, ni indice de révision. Word : **la seule référence du document** (« DOC012 »), sans lien, avec le **style de caractère** du pack (`rendu.style_reference_document`, défaut `MOGen Référence`) ; style absent du modèle : avertissement, référence écrite sans ce style. Document cité **introuvable dans la bibliothèque** : **avertissement** (rattaché au bloc), génération non bloquée ; contrôle fait dès qu'une bibliothèque est configurée, que le document citant y soit rangé ou non (`Bibliotheque.controler_references_documents`). Éditeur : bouton **« → Document… »** de chaque bloc = recherche d'un document de la bibliothèque par **titre** (ou référence, ou dossier ; sans accents ni majuscules ; tous les mots), document courant écarté ; pastille « DOC012 · titre du document » (rouge « · introuvable »). Ancienne forme `[[doc:REF#x]]` (D8) : lue et réécrite telle quelle (D26), avertissement « partie #x ignorée », Word « REF ». | Choix de l'auteur (pas d'indice, pas d'étape, avertissement seulement, aide à la recherche par titre). Un lien vers un fichier se casse dès que les documents sont déplacés ou envoyés ; sans indice, la référence suit toujours la révision en vigueur du document cité, et une réorganisation de ses étapes ne casse rien. La mise en forme dans le modèle Word garde la charte à un seul endroit (principe du projet). | 2026-10-29 |
| D52 | **Conversion PDF** (`conversion_pdf.py`) : le PDF est toujours une **conversion du Word généré** (D2). Moteur réglé dans `mogen.toml`, `[conversion_pdf] moteur` : **`word`** (défaut) = Word piloté par **PowerShell** (`powershell.exe -NoProfile -NonInteractive -EncodedCommand …` : script COM qui ouvre une copie du .docx en lecture seule, met à jour **deux fois** champs et sommaires, exporte en PDF, ferme Word dans tous les cas) ; **`libreoffice`** = LibreOffice portable (`[conversion_pdf] libreoffice`, chemin de `soffice.exe`), lancé avec un **profil temporaire** (fonctionne même si LibreOffice est déjà ouvert). **Pas de repli automatique** d'un moteur à l'autre : un échec est signalé avec le message du moteur et le réglage à changer. Délai maximal `[conversion_pdf] delai` (300 s par défaut). La copie convertie n'a pas la demande de mise à jour des champs à l'ouverture (`updateFields`, D33) : Word piloté ne pose aucune question. PDF écrit de façon atomique (message clair s'il est ouvert dans un lecteur). Éditeur : Fichier › **Générer le PDF** (Ctrl+Maj+G : Word puis PDF, à côté du `.mogen`) ; ligne de commande : `generer --pdf`. *Troisième moteur à l'essai : D54.* | Choix de l'auteur (Word par PowerShell recommandé, LibreOffice en réglage de secours). PowerShell est présent sur tout Windows : pas de pywin32 à installer dans le Python portable, aucun droit administrateur. Script passé en base64 (`-EncodedCommand`) et chemins en variables d'environnement : aucun fichier de script à écrire, aucun problème d'apostrophes ou d'accents dans les chemins. Repli silencieux exclu : deux moteurs donnent des mises en page différentes, l'utilisateur doit savoir lequel a produit le document officiel. Deux mises à jour des champs : la première calcule le sommaire, qui décale les pages ; la seconde corrige ses numéros de page. | 2026-10-29 |
| D53 | **Bibliothèque sur la page d'accueil** : la page d'accueil (sans document ouvert) montre à droite la **liste de la bibliothèque** (même panneau que le volet : recherche, double-clic pour ouvrir, Actualiser, Options). Le bouton « Bibliothèque… » de l'accueil disparaît (le volet reste pour les moments où des documents sont ouverts : Fichier › Bibliothèque, Ctrl+Maj+B). **Filtre par préfixe** de référence (liste « Tous les préfixes (n) », « PRO (n) »…, « Hors format (n) » ; préfixe au sens de D48 : une référence hors format comme `PRO-012` est dans « Hors format »), combiné à la recherche, choix gardé quand la liste est relue ; tri de la colonne Référence sur **préfixe puis numéro** (`PRO999` avant `PRO1000`). Bouton **« Nouveau document… » de la bibliothèque** : dossier proposé = celui de la bibliothèque, un dossier choisi **hors** de la bibliothèque est **refusé** (boîte reproposée), puis la bibliothèque est **actualisée** (documents copiés dans l'Explorateur compris) et la liste rafraîchie. | Demande de l'auteur. « Tri par préfixe » compris comme un **filtre** (ne voir que les PRO) plus un tri numérique ; un simple tri alphabétique existait déjà. Préfixe strict (D48) : le même qui sert aux compteurs ; un préfixe « deviné » pour les références hors format mélangerait des documents que la numérotation ne reconnaît pas. Créer depuis la bibliothèque = le document doit y être : sinon il ne serait ni indexé ni contrôlé (D48). | 2026-10-29 |
| D51 | **Version du logiciel** : `mogen.__version__`, forme MAJEUR.MINEUR.CORRECTIF, affichée dans Aide › À propos. **0.x** tant que la chaîne complète n'est pas utilisable pour des documents officiels ; **MINEUR** augmenté à chaque palier de fonctionnalités, **CORRECTIF** pour une correction seule. **1.0.0** quand : conversion PDF faite, diffusion des révisions faite (étape 16, D49), série complète des tests passée sous Windows (le pack d'entreprise, autre condition prévue, est déjà fait). 0.1.0 : étapes 1 à 13 ; 0.2.0 : gestion documentaire, bibliothèque et références (étapes 14–15) ; 0.3.0 : conversion PDF, diffusion des révisions, bibliothèque sur la page d'accueil (étape 16) ; 0.4.0 : références entre documents (étape 17) ; **0.5.0 : préférences, Document Builder à l'essai, mode sombre (étape 18)**. Indépendante des numéros de format des fichiers (`FORMAT_ARCHIVE`, `FORMAT_INDEX`, `FORMAT_OPTIONS`), qui ne changent que si la forme des fichiers change. Chaque changement de version est noté dans le journal (`JOURNAL.md`). | Choix de l'auteur (option « 0.2.0 »). Un numéro qui dit la maturité, pas le nombre d'étapes ; 1.0 réservé au moment où un document officiel peut être produit et diffusé de bout en bout. Séparer version du logiciel et format des fichiers évite qu'un MOGen plus ancien refuse un document dont la forme n'a pas changé. | 2026-10-29 |
| D54 | **Troisième moteur PDF, à l'essai : ONLYOFFICE Document Builder** (`[conversion_pdf] moteur = "docbuilder"`, chemin `[conversion_pdf] docbuilder` de `docbuilder.exe`, archive zip extraite sans installation, par ex. `outils\Doc builder\`, hors Git). MOGen écrit un script `.docbuilder` dans un dossier temporaire (objet `builderJS` ; chemins en chaînes JavaScript par `json.dumps`, en « / ») : ouvrir la copie du Word, `UpdateAllTOC(false)` puis `UpdateAllTOC(true)` (sommaire puis numéros de page), enregistrer en PDF ; `docbuilder.exe script` lancé depuis le dossier de l'exécutable, sans console, avec le délai commun. La **présence du PDF** fait foi (pas le code de sortie). Pas de repli automatique (D52). **Limite connue et acceptée pour l'essai** : la **version gratuite ajoute un filigrane** à tous les documents produits (documentation d'ONLYOFFICE) ; une licence commerciale le retire ; compiler soi-même a été écarté (gros chantier, filigrane peut-être dans le code). | Demande de l'auteur : Document Builder téléchargé, à essayer comme remplaçant de LibreOffice. Il met à jour le sommaire (LibreOffice ne le fait pas) et rend le format Word nativement. `builderJS` plutôt que `builder` : ce dernier lit ses arguments ligne par ligne sans vrai analyseur (chemins Windows risqués). Le filigrane interdit, en l'état, d'en faire le moteur des documents officiels : à trancher après l'essai. | 2026-11-02 |
| D55 | **Préférences dans l'éditeur** : Fichier › **Préférences…** (Ctrl+,), boîte à trois onglets — **Conversion PDF** (moteur, PowerShell, `soffice.exe`, `docbuilder.exe` avec « Détecter », délai ; lignes affichées selon le moteur ; explication du moteur ; bouton **« Tester la conversion »** : Word d'essai avec un sommaire **non calculé** et trois titres, converti avec les réglages **affichés**, non enregistrés, PDF à ouvrir), **Documents** (pack par défaut, dossier de la bibliothèque, dossier de diffusion), **Apparence** (D56). **Un seul fichier de réglages : `mogen.toml`**, écrit par `config.modifier_configuration` : seules les lignes des réglages **modifiés** changent (ligne active remplacée ; sinon modèle `# clé = …` de la section activé à sa place ; sinon ajout en fin de section ; section ajoutée si absente ; champ vidé = ligne remise en commentaire) ; commentaires, ordre, BOM, fins de ligne et droits du fichier conservés ; texte **relu et contrôlé avant** remplacement atomique (réglage refusé = fichier intact, message, boîte reste ouverte). Chemin choisi dans le dossier de MOGen : écrit **relatif** (D16). Appliqués tout de suite : moteur, délai, dossier de diffusion (onglets ouverts compris), apparence ; **bibliothèque et pack par défaut : au prochain démarrage** (message). | Demande de l'auteur (« onglet préférences » pour le moteur, et réglages utiles). Un second fichier (JSON) aurait créé deux sources pour les mêmes réglages ; `tomllib` ne sait pas écrire et `tomlkit` aurait été une dépendance de plus pour quelques lignes : remplacement ligne à ligne, limité aux clés connues, puis contrôle complet. Pas de `QSettings` (registre Windows, D40). Changer de bibliothèque à chaud mélangerait deux index dans les onglets ouverts. | 2026-11-02 |
| D56 | **Mode sombre** : `mogen.toml`, section `[interface]` : `theme` = `systeme` (défaut, suit Windows), `clair` ou `sombre` ; `taille_texte` = 0 (taille du système) ou 7 à 20 points. Module `gui/apparence.py` : sombre = style **Fusion** + palette sombre (les styles natifs de Windows ignorent en partie la palette) ; clair = style d'origine ; Qt ≥ 6.8 : schéma de couleurs imposé aussi aux éléments du système (`styleHints().setColorScheme`). Appliqué au démarrage avant toute fenêtre, et en **aperçu immédiat** dans les préférences (Annuler rétablit). Les couleurs fixes de l'éditeur (pastilles, bandeaux des types de blocs, textes gris) restent les mêmes dans les deux thèmes ; rien de l'apparence ne va dans le Word. | Demande de l'auteur. Fusion donne le même rendu sur tous les postes ; les couleurs fixes posent fond et texte, ou sont des tons moyens, et restent lisibles sur fond sombre (à confirmer à l'usage, §11). | 2026-11-02 |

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
├── requirements.txt      # dépendances réellement utilisées à ce jour
├── mogen.toml            # réglages du poste : packs (D32), bibliothèque (D47), PDF (D52, D54),
│                         # diffusion (D49), apparence (D56) ; modifiable par Fichier › Préférences (D55)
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
│   ├── bibliotheque.py   # bibliothèque des documents, index (D47)
│   ├── edition.py        # opérations d'édition, sans Qt (D27)
│   ├── annulation.py     # annuler / rétablir par instantanés (D28)
│   ├── config.py         # lecture de mogen.toml ; écriture des préférences (D55)
│   ├── pack.py           # packs : structure.yaml, export / import (§6)
│   ├── rendu_docx.py     # document Word, vérification du modèle (D30–D34)
│   ├── conversion_pdf.py # Word → PDF : Word par PowerShell, LibreOffice, Document Builder (D52, D54)
│   ├── diffusion.py      # révisions diffusées : copie figée, Word et PDF officiels (D49)
│   ├── cli.py
│   └── gui/              # interface PySide6 (D19) — jamais importée par le cœur
│       ├── __init__.py
│       ├── __main__.py   # point d'entrée appelé par mogen_gui.bat
│       ├── application.py        # démarrage, apparence (D56), erreurs imprévues → dialogue
│       ├── fenetre_principale.py # fenêtre : accueil avec bibliothèque (D53), onglets, menus (D29), PDF, diffusion, préférences
│       ├── onglet_document.py    # un fichier ouvert : arbre | panneau, diagnostics, annulation
│       ├── panneau_bibliotheque.py # catalogue des documents de la bibliothèque (D47), filtre par préfixe (D53)
│       ├── recents.py            # derniers fichiers ouverts (page d'accueil), sans Qt
│       ├── panneaux.py           # panneaux éditables : métadonnées, historique, blocs, figure
│       ├── conversion_texte.py   # contenu de bloc ⇄ QTextDocument (D20)
│       ├── localisation.py       # diagnostic (ligne) → élément ; sans Qt
│       ├── dialogue_preferences.py # Fichier › Préférences : PDF, documents, apparence (D55)
│       └── apparence.py          # thème clair / sombre / système, taille du texte (D56)
├── packs/
│   └── exemple/          # pack neutre livré (utilisé aussi par les tests)
│       ├── modele.docx
│       └── structure.yaml
├── outils/
│   ├── creer_pack_exemple.py  # fabrique packs/exemple/modele.docx
│   └── Doc builder/      # ONLYOFFICE Document Builder extrait par l'auteur (D54), hors Git
├── exemples/             # documents d'exemple (utilisés aussi par les tests)
│   ├── PRO-012_demontage-carter.mogen   # correct, avec images/carter.jpg (image de substitution)
│   └── PRO-099_avec-erreurs.mogen       # fautif exprès
└── tests/
    ├── __init__.py
    ├── lancer_tests.py   # lanceur appelé par tests.bat (voir ci-dessous)
    ├── exemples_mogen.py # outils des tests : exemples extraits ou copiés, fenêtre de test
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
    ├── test_references.py   # références : format, unicité, numérotation automatique (D48)
    ├── test_references_documents.py # références entre documents : contrôle, Word, recherche (D50)
    ├── test_pdf_diffusion.py # PDF (D52), diffusion (D49), page d'accueil et bibliothèque (D53)
    ├── test_preferences.py  # préférences et écriture de mogen.toml (D55), Document Builder (D54), apparence (D56)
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
- tests du **cœur** (lecteur, validateur, écrivain, rendu) : `EXEMPLE_CORRECT`
  / `EXEMPLE_FAUTIF` = `document.yaml` des exemples, extraits une fois dans un
  dossier temporaire (lecture seule par convention) ; leurs diagnostics
  disent donc « document.yaml:19:32 » ;
- tests de la **ligne de commande** : les archives `ARCHIVE_CORRECTE` /
  `ARCHIVE_FAUTIVE` directement (jamais modifiées, D46) ;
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
| `modele.py` | ✅ | `Document`, `Metadonnees` (dictionnaire libre + propriétés `reference`, `titre`, `type_document`, `revision`), `Revision`, `Section` (D17), `Etape`, `Groupe` et `Noeud` (D37 : `Document.operatoire` en séquence, vues `etapes` / `groupes`, `arbre_operatoire`, `numeros`, `etendue_groupe`, `groupes_parents`), `Bloc`, `Figure`, `Segment` (texte + `frozenset[Style]`), `Reference`. Positions exclues des comparaisons d'égalité. Règle d'identifiant d'étape (`identifiant_etape_valide`, 32 car. max, voir §5.4). Aucune dépendance à YAML ni à Word. | `erreurs` |
| `balisage.py` | ✅ | `analyser(texte, origine)` → `ResultatBalisage(contenu, diagnostics)` ; `serialiser(contenu)` → texte ; `fusionner_segments`. Aller-retour testé sur 200 000 contenus aléatoires. Références : `[[etape:x]]` et `[[doc:REF]]` (D50 ; ancienne forme `[[doc:REF#x]]` lue et réécrite telle quelle). | `modele`, `erreurs` |
| `lecteur.py` | ✅ | `lire_fichier(chemin)` / `lire_texte(texte, nom)` → `ResultatLecture(document, diagnostics)`. Contrôles de forme uniquement (D18, §7.1). Erreurs bloquantes (YAML invalide, clé en double, fichier vide, introuvable, pas en UTF-8) → `ErreurSaisie` avec la ligne. ruamel.yaml en mode « rt » avec `preserve_quotes`. Conserve aussi l'arbre YAML lu (`SourceYaml` : arbre, nœuds numérotés, BOM, fin de ligne) pour la réécriture fidèle (D26). | `modele`, `balisage`, `ruamel.yaml` |
| `ecrivain.py` | ✅ | `ecrire_fichier(document, chemin, source)` (atomique), `texte_yaml(document, source)`, `nouvelle_source()` pour un document neuf. Met à jour l'arbre lu sur place (D26) ; nouvel élément inséré à sa place habituelle ; texte sur plusieurs lignes écrit en bloc littéral `\|-`. Limite : un fichier ré-indenté à la main est normalisé (2 espaces) aux endroits modifiés. | `modele`, `balisage`, `lecteur`, `ruamel.yaml` |
| `archive.py` | ✅ | Utilisé par l'éditeur et la ligne de commande. `nommer_diagnostics` (« document.yaml » → nom de l'archive, D46), `chemins_figures(document)` (D43), `extraire`, `ecrire_archive`, `creer_archive` (écriture atomique, images jpg/png/gif stockées sans recompression), `lire_document_archive`, `empreinte` (SHA-256, pour reconnaître son propre enregistrement), `fichiers_a_conserver` (D43), `nom_dans_archive` (refuse absolu, lecteur, « .. »), `convertir_dossier` → `RapportConversion` (D44, ne supprime rien), `Session` (`ouvrir` + verrou, `recuperable`, `preparer`, `marquer`, `enregistrer`, `recharger`, `document_archive`, `fermer`), `sessions_recuperables`, `nettoyer` (D45). Archive refusée (`ErreurSaisie`) : pas un zip, `document.yaml` absent, chemin dangereux, format plus récent, somme de contrôle fausse. Sans Qt ; la corbeille est l'affaire de l'appelant (`QFile.moveToTrash`). Branche Windows du verrou (`msvcrt`) non testée hors Windows. | `erreurs`, `zipfile` |
| `bibliotheque.py` | ✅ | Bibliothèque des documents (D47), sans Qt. `Bibliotheque(dossier)` : `charger` (index absent = vide ; illisible ou format plus récent = vide + `probleme`), `fiches` (triées par référence), `fiche_de`, `rechercher(texte)` (tous les mots, sans accents ni majuscules), `chemin_relatif` / `contient` (« .. » et casse Windows pris en compte), `chemin_absolu`, `existe`, `enregistrer(fichier, document=None)` (fiche d'un document ouvert ou enregistré ; hors bibliothèque → `None` ; index relu avant écriture ; pas d'écriture si rien n'a changé ; index illisible jamais écrasé), `retirer`, `actualiser` → `RapportActualisation` (`ajoutes`, `mis_a_jour`, `retires`, `illisibles`, `resume()`). `Fiche` (champs §4.1), `lire_fiche` (métadonnées lues dans l'archive sans l'extraire ; document illisible → fiche avec `probleme`), `fiche_du_document`, `texte_de_recherche`. Index `bibliotheque_mogen.json`, `FORMAT_INDEX = 1`, écriture atomique (`_ecrire_json`). **Références (D48)** : `analyser_reference`, `formater_reference`, `prefixe_valide`, `proposer_reference` ; `Bibliotheque.controler_reference` (diagnostics : format, doublon), `document_portant`, `reference_en_double` (relit l'index), `plus_hauts_numeros`, `prochaine_reference`, `noter_reference`, `activer_numerotation` ; `OptionsBibliotheque` (`options`, `probleme_options`), fichier `bibliotheque_mogen_options.json` (§4.1), `FORMAT_OPTIONS = 1`. **Références entre documents (D50)** : `controler_references_documents(document, fichier)` (document cité introuvable = avertissement rattaché au bloc). | `archive`, `lecteur`, `erreurs` |
| `edition.py` | ✅ | Opérations du modèle, sans Qt : identifiants (D27), `renommer_etape` (avec références), `nouvelle_etape`, `dupliquer_etape`, `nouvelle_section` (à sa place dans la structure), `deplacer`, `nouvelle_revision` / `indice_suivant` (Z → AA, 09 → 10), `creer_document`, `nom_dossier_document`, `importer_image` (copie dans `images/`, suffixe en cas d'homonyme, pas de doublon). | `modele`, `balisage`, `structure` |
| `annulation.py` | ✅ | `HistoriqueAnnulation` : `memoriser`, `annuler`, `retablir`, regroupement de la frappe (D28). | `modele` |
| `structure.py` | ✅ | `Structure` (métadonnées obligatoires/facultatives, types de blocs, `DefinitionSection`, `FormatRevision`), `STRUCTURE_PAR_DEFAUT` (D22–D25). | — |
| `validateur.py` | ✅ | `valider(document, structure)` → `Diagnostics` (règles §7.2, liste complète) ; `verifier_fichier(chemin, structure)` = lecture + validation, diagnostics triés par ligne — utilisé par la CLI et l'interface. `blocs_par_element(document)` : (clé de l'élément, blocs), partagé avec la bibliothèque. | `modele`, `structure`, (`lecteur`) |
| `pack.py` | ✅ | `charger_pack(dossier)` → `Pack(structure, rendu)` : lit `structure.yaml` (règles → `Structure`, mise en page → `ParametresRendu`, `StyleBloc`, `ParametresFigure`), tous les problèmes signalés avec leur ligne. `verifier_pack` (structure + modèle Word), `exporter_pack` (.zip, sans fichiers de verrou Word), `importer_pack` (extraction à part, refus des chemins dangereux, vérification avant installation). `CataloguePacks` (packs installés, pack d'un document, D35) et `verifier_fichier_avec_pack` (lecture + validation avec le pack du document ; pack introuvable = erreur). Noms français des styles prédéfinis traduits (« Titre 1 » → « Heading 1 »). `rendu.style_reference_document` : style de caractère des références entre documents (D50). | `structure`, `erreurs`, `ruamel.yaml` |
| `rendu_docx.py` | ✅ | `generer_fichier(source, pack, sortie)` et `generer_docx(document, pack, sortie)` (deux passes, D33) ; `verifier_modele(pack)` (D34) ; `chemin_sortie_par_defaut(document, dossier=None)` (dossier de l'archive pour un `.mogen`). Signets `_MOGen_<id>` sur les numéros d'étape, renvois REF, légendes SEQ Figure, disposition des figures `dessous` / `cote` (D31), écriture atomique (message clair si le .docx est ouvert dans Word). Référence à un autre document (D50) : la référence seule, style de caractère `rendu.style_reference_document` (`trouver_style_caractere` ; absent du modèle : avertissement de `verifier_modele`, texte sans style). | `modele`, `pack`, `validateur`, python-docx, docxtpl |
| `conversion_pdf.py` | 🟡 | D52, D54. Convertisseurs (même contrat `convertir(docx, pdf)`, attribut `nom`) : `ConvertisseurWord(powershell, delai)` (script `SCRIPT_WORD` passé par `-EncodedCommand`, chemins dans `MOGEN_DOCX` / `MOGEN_PDF` ; refus hors Windows), `ConvertisseurLibreOffice(soffice, delai)` (profil temporaire, PDF produit dans un dossier temporaire puis déplacé) et `ConvertisseurDocBuilder(docbuilder, delai)` (script `SCRIPT_DOCBUILDER` rempli par `script_docbuilder`, lancé depuis le dossier de l'exécutable ; PDF absent = échec avec la dernière ligne de la sortie). `MOTEURS`, `NOMS_MOTEURS`, `trouver_docbuilder(dossier)` (« Détecter » : exécutable le moins profond, 4 niveaux). `convertisseur_depuis_configuration(configuration)`, `convertir_en_pdf(docx, pdf=None, convertisseur)` (copie sans `updateFields`, écriture atomique), `generer_pdf(document, pack, docx, convertisseur)` → (Word, PDF). Programme introuvable → `ErreurConfiguration` (réglage à corriger nommé) ; échec ou délai dépassé → `ErreurMogen`. Pas de fenêtre de console (`CREATE_NO_WINDOW`). **🟡 : moteur Word non testé avec un vrai Word, moteur Document Builder jamais lancé pour de vrai** (Linux ici ; commandes et erreurs testées par simulation). | `erreurs`, (`rendu_docx`) |
| `diffusion.py` | ✅ | D49, sans Qt. `fichiers_revision(dossier, reference, revision)` → `Diffusion(dossier, mogen, docx, pdf)` (propriété `date` = date de la copie figée), `revision_diffusee(dossier, document)` (copie figée présente ?), `problemes_diffusion(document, dossier)` (motifs de refus, en clair), `diffuser(document, archive_mogen, pack, dossier, convertisseur, diagnostics=None)` (refus → `ErreurSaisie` listant tous les motifs ; écriture par dossier provisoire, copie figée en dernier, fichiers en lecture seule, rien d'incomplet laissé). `VISAS` : métadonnées exigées (`verificateur`, `approbateur`). | `conversion_pdf`, `rendu_docx`, `erreurs` |
| `config.py` | ✅ | `charger_configuration()` → `Configuration(dossier_packs, pack_defaut, chemin, dossier_bibliotheque, moteur_pdf, commande_powershell, chemin_libreoffice, delai_pdf, dossier_diffusion, chemin_docbuilder, theme, taille_texte)` depuis `mogen.toml` (valeurs par défaut si absent ; clé ou section inconnue = erreur ; `dossier_bibliotheque` = `None` sans `[bibliotheque] dossier` ; moteur inconnu, délai non entier positif, thème inconnu, taille hors 0 ou 7–20 = erreur ; dossier de diffusion dans la bibliothèque = erreur, `_est_dans` ; commande PowerShell : un nom seul est cherché dans le PATH, un chemin est résolu comme les autres, `_commande`). Analyse commune `_configuration_depuis_texte`. **Écriture (D55)** : `modifier_configuration({(section, clé): valeur}, chemin)` (contrôle avant remplacement, atomique, BOM / fins de ligne / droits conservés), `remplacer_reglage(texte, section, clé, valeur)` (règles de D55), `valeur_toml` (texte entre apostrophes, ou guillemets s'il contient une apostrophe), `chemin_pour_configuration` (relatif dans le dossier de MOGen). `MOTEURS_PDF`, `THEMES`, `TAILLE_TEXTE_MIN` / `MAX`. | `erreurs` |
| `gui/` | ✅ | **Éditeur** (D19–D21, D26–D29, D35 : chaque onglet utilise le pack de son document — choix du pack dans « Nouveau document » et liste « Pack » des métadonnées, pack de l'onglet affiché dans la barre d'état, pack introuvable signalé dans les diagnostics ; **Fichier › Générer le Word**, Ctrl+G : enregistre d'abord si besoin, refuse s'il reste des erreurs, propose d'ouvrir le document ou son dossier), **un onglet par fichier**, groupes de la partie opératoire dans l'arbre (« + Chapitre » devant la sélection, nom selon le pack ; panneau de groupe : titre et blocs ; ↑ ↓ et glisser-déposer pour étapes et groupes ; suppression d'un groupe seul ou avec son contenu ; barre d'outils de l'arbre sur deux rangées) (Ctrl+W fermer, Ctrl+Tab / Ctrl+Maj+Tab ou Ctrl+PgDown / PgUp pour changer ; « Ouvrir » accepte plusieurs fichiers) : nouveau document (fichier `REF_titre.mogen`), ouvrir (`.mogen` ; ancien `.mogen.yaml` ou dossier → conversion confirmée puis corbeille, D44, D46 ; menu « Convertir un ancien document… »), enregistrer (Ctrl+S : `document.yaml` du dossier de travail puis archive), recharger (F5 : réextraction de l'archive). **Fichiers `.mogen`** (D41–D45) : la fenêtre ouvre la `Session` (refus si le document est ouvert dans un autre MOGen ; récupération proposée : Récupérer / Abandonner / Plus tard) et la confie à l'onglet ; copie de sécurité dans le dossier de travail 2 s après chaque modification (`OngletDocument.copier_travail`) ; fermeture = dossier de travail supprimé ; au démarrage, `nettoyer` puis récupération proposée pour chaque travail laissé par un arrêt brutal (`FenetrePrincipale.recuperer_sessions`). Word généré à côté du `.mogen`. « Choisir une image » s'ouvre dans le dossier du `.mogen`, puis dans celui de la dernière image choisie (`editeur.dossier_images`). Arbre : ajouter (Ctrl+E), dupliquer (Ctrl+D), supprimer (avec confirmation et nombre de références cassées), réordonner les étapes (glisser-déposer, Alt+↑/↓) ; ajouter une section prévue par la structure. Panneau : métadonnées, historique (« Nouvelle révision »), titre et identifiant d'étape, cartes de blocs (type, G / I / S / exposant / indice, insertion de référence, ↑ ↓ ⧉ ✕, + Ajouter un bloc), figure (choix d'image copiée dans `images/`, titre, retrait). Pastilles insécables et copier-coller avec balisage. Diagnostics recalculés en direct, cliquables. Fichier modifié ailleurs : rechargé, ou question si modifications en cours ; propre enregistrement reconnu (empreinte de l'archive). **Bibliothèque** (D47) : volet `QDockWidget` « Bibliothèque » (`gui/panneau_bibliotheque.py`, masqué au départ, à gauche, détachable ; Fichier › Bibliothèque, Ctrl+Maj+B) et **même panneau sur la page d'accueil** (D53 : `PageAccueil(bibliotheque).panneau_bibliotheque`, relu à chaque affichage de l'accueil ; filtre `filtre_prefixe` / `choisir_prefixe`, bouton `bouton_nouveau` → signal `nouveauDemande` → `FenetrePrincipale.nouveau_document(dans_bibliotheque=True)` ; `_rafraichir_bibliotheques` relit les panneaux visibles) ; **PDF et diffusion** (D49, D52) : `FenetrePrincipale(…, configuration=…)` (moteur PDF, dossier de diffusion ; `application.charger_reglages`), `_document_pret` (préparation commune : pack, enregistrement, erreurs), `generer_pdf` (Ctrl+Maj+G), `diffuser_revision` (motifs de refus, confirmation, curseur d'attente), `_convertisseur`, `_proposer_ouverture(docx, pdf=…)` (ouvrir le PDF, le Word ou le dossier) ; l'onglet reçoit `dossier_diffusion` : `OngletDocument.modifier` demande la révision suivante sur une révision diffusée (`_accepter_revision_suivante`, `diffusion_courante`, « révision diffusée » dans `texte_etat`) ; `FenetrePrincipale._indexer(onglet)` à l'ouverture et sur le signal `OngletDocument.enregistre` (document **enregistré**, pas l'état à l'écran ; échec d'écriture de l'index = message dans la barre d'état) ; `_dossier_de_travail` (« Ouvrir », « Nouveau ») : document courant, sinon bibliothèque, sinon exemples ; `application.charger_bibliotheque` (sans message ; dossier introuvable expliqué dans le volet). **Références** (D48) : l'onglet reçoit la bibliothèque (`OngletDocument(…, bibliotheque=…)`) : `controler_reference` ajouté aux diagnostics à chaque validation, `_reference_refusee` avant chaque enregistrement (boîte « Enregistrement refusé » nommant le document, copie de sécurité écrite) ; `DialogueNouveauDocument(…, bibliotheque)` : `reference_finale` (préfixe seul → numéro suivant si la numérotation est active), doublon refusé, `noter_reference` après création ; volet : bouton « Options… » (`DialogueOptionsBibliotheque`, `PanneauBibliotheque.appliquer_numerotation`, bilan avec les prochaines références). **Références entre documents** (D50) : bouton « → Document… » de chaque bloc (`CarteBloc._choisir_document`, `DialogueReferenceDocument` : recherche par titre / référence / dossier via `Bibliotheque.rechercher`, document courant écarté ; grisé sans bibliothèque), `EditeurBloc.inserer_reference_document`, pastille « DOC012 · titre » ou « · introuvable » (`libelle_reference(…, bibliotheque)`, attribut facultatif `editeur.bibliotheque`), avertissements dans les diagnostics de l'onglet. **Préférences** (D55) : Fichier › Préférences… (Ctrl+,, `action_preferences`) → `FenetrePrincipale.ouvrir_preferences` (fichier = `configuration.chemin`, sinon `config.CHEMIN_CONFIGURATION`) → `gui/dialogue_preferences.DialoguePreferences(parent, configuration, packs, chemin)` : onglets Conversion PDF / Documents / Apparence, `ChampChemin` (Parcourir, `texte_configuration` relatif), `valeurs` / `changements` (seuls les réglages modifiés), `configuration_affichee`, `detecter_docbuilder` (automatique au choix du moteur si le champ est vide), `tester_conversion` (`creer_word_essai`, convertisseur des réglages affichés, PDF supprimé à la fermeture), `accept` (`modifier_configuration`, refus = message, boîte reste ouverte ; `nouvelle_configuration`, `redemarrage_necessaire`), `reject` (apparence rétablie) ; puis `FenetrePrincipale.appliquer_configuration` (configuration, dossier de diffusion de la fenêtre et des onglets, message). **Apparence** (D56) : `gui/apparence.py` — `appliquer_apparence(application, theme, taille_texte)` (style et police d'origine mémorisés au premier appel), `palette_sombre`, `theme_effectif`, `systeme_en_sombre` ; appelé par `application.main` avant la fenêtre et par l'aperçu des préférences. Contrat panneaux → onglet : `editeur.modifier(libelle, fonction, regroupement, reconstruire)` ; l'onglet signale ses changements à la fenêtre (`etatChange`, `message`, `enregistre`). | cœur, PySide6 |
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

Exemple complet et à jour : `document.yaml` de `exemples/PRO-012_demontage-carter.mogen`
(copie texte dans le projet Claude : `MOGen/exemples/PRO-012_demontage-carter.mogen/document.yaml`).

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
    figure:
      fichier: images/carter.jpg
      titre: Carter vu de face
```

Règles de forme (contrôlées par `lecteur.py`) :

| Niveau | Clés autorisées |
|--------|-----------------|
| racine | `pack` (nom du pack, D35), `options` (`titres_etapes_facultatifs`, D39), `metadonnees`, `historique`, `sections`, `introduction` (blocs du début de la partie opératoire, D38), `etapes` (étapes et groupes, D37) |
| groupe (élément d'`etapes` portant `groupe:`) | `groupe` (titre), `blocs`, `etapes` (étapes et sous-groupes ; 2 niveaux au plus) |
| `metadonnees` | libres (liste fixée par le pack) ; valeurs simples uniquement |
| ligne d'`historique` | `revision`, `date`, `auteur`, `objet` |
| section | `id`, `titre`, `blocs` |
| étape | `id`, `titre`, `blocs`, `figure` |
| bloc | `type`, `liste` (`puces` ou `numeros`, D36), `texte` |
| figure | `fichier`, `titre` |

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
| Caractère littéral | `\` devant le caractère (`\*`, `\^`…) |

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

---

## 6. Pack charte + structure (D11, D30–D34)

Un **pack** est un dossier qui définit l'apparence et les règles d'un type
de document ; les fichiers `.mogen` ne contiennent que le contenu.
Changer la charte = modifier `modele.docx` une fois ; il s'exporte en `.zip`
pour être partagé (`mogen.bat pack exporter / importer`).

```
packs/exemple/
├── modele.docx        # apparence : styles, en-tête, pied de page, page de garde, cartouche
├── structure.yaml     # règles + réglages de mise en page
└── (logo, etc.)
```

Pack d'un document (D35) : celui de sa clé `pack:`, sinon le pack par
défaut de `mogen.toml` ; en ligne de commande, `--pack DOSSIER` est
prioritaire. Les packs installés sont les sous-dossiers du dossier des packs
qui contiennent un `structure.yaml` (`pack.CataloguePacks`, qui garde les
packs lus en mémoire et les relit si `structure.yaml` change).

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
| `sections` | liste de `{id, titre, obligatoire}` (ordre du document) | aucune |
| `types_blocs` | `type: {style, prefixe}` — style de paragraphe Word, préfixe en gras | requis (≥ 1) |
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
internes), figure (mise à l'échelle dans le cadre maximal, proportions
gardées) et légende « Figure n – titre » (champ SEQ). Une référence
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
- **Références** : étape visée inexistante ; ancienne forme
  `[[doc:REF#x]]` (avertissement : partie « #x » ignorée, D50).
- **Figures** : titre absent ; fichier non indiqué ou introuvable ; format
  hors jpg, jpeg, png, gif, bmp, tif, tiff ; chemin absolu ou hors du dossier
  du document (avertissement, D16). Image corrompue : contrôle prévu avec le
  rendu (Pillow).

- **Référence du document** (D48, `bibliotheque.controler_reference`,
  seulement pour un document rangé dans la bibliothèque, éditeur et ligne de
  commande) : hors format (avertissement, avec proposition) ; déjà portée par
  un autre document de la bibliothèque (erreur ; enregistrement refusé dans
  l'éditeur).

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
```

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
```

Le `mogen.toml` livré contient ces sections avec leurs lignes en
commentaire (Word par défaut, pas de diffusion, thème du système) : ce sont
les **modèles** que Fichier › Préférences active à leur place. Fichier
absent : valeurs par défaut (sans bibliothèque, PDF par Word, pas de
diffusion, thème du système) ; Préférences le crée. Clé ou section inconnue,
moteur inconnu, délai qui n'est pas un nombre entier positif, thème inconnu,
taille du texte hors 0 ou 7–20, dossier de diffusion **dans** le dossier de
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
`docxtpl>=0.18` — ce dernier apporte Jinja2 ; python-docx apporte lxml) ;
chaque nouveau module y ajoute les siennes. Le format `.mogen` (D41) n'en
ajoute aucune (`zipfile`, bibliothèque standard ; corbeille par
`QFile.moveToTrash`, déjà dans PySide6), la bibliothèque (D47) non plus
(`json`, bibliothèque standard), la conversion PDF non plus (Word est
piloté par PowerShell, présent sur tout Windows : **pas de pywin32**, D52 ;
`subprocess`, bibliothèque standard), les préférences non plus (écriture de
`mogen.toml` sans `tomlkit`, D55 ; Word d'essai par python-docx, déjà
présent), le mode sombre non plus (style Fusion, fourni avec Qt).

Programme externe facultatif : **ONLYOFFICE Document Builder** (D54),
archive zip extraite dans `outils\Doc builder\` (hors Git), sans
installation ni droits administrateur ; version gratuite avec filigrane.

| Bibliothèque | Usage |
|--------------|-------|
| `ruamel.yaml` (D13) | Lecture et réécriture du source, avec numéros de ligne et conservation des commentaires |
| `python-docx` | Construction du corps du document, vérification des styles du modèle, Word d'essai des préférences |
| `docxtpl` (D30) | Remplissage des champs du modèle (page de garde, cartouche, historique, en-têtes) |
| `PySide6-Essentials` (D21) | Interface graphique (`mogen/gui`) |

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

---

## 11. Décisions ouvertes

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
  exemples livrés gardent `PRO-012` (hors bibliothèque, aucun message) ; pas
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

---

## 12. Journal

Sorti dans **`JOURNAL.md`** (demande de l'auteur, 2026-10-29) : ce fichier-ci
garde l'état et les décisions, le journal l'historique des étapes.
