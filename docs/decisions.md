# Journal des décisions et relectures

Document vivant, rempli à chaque tâche ou relecture, à finaliser avant de
boucler le projet. Une entrée = un choix, son pourquoi, ses compromis.

## Jalon 3 — Téléchargement (relecture du 2026-11-24)

### Choix retenus

| Sujet | Décision | Pourquoi | Compromis |
|---|---|---|---|
| Table format → flux | `SOURCE_PLANS` dans `core/download.py` | Donnée pure, testable sans réseau, réutilisable au Jalon 5 | Le cœur connaît un peu la syntaxe de sélection de `yt-dlp` |
| Repli | Alternatives `/` dans le sélecteur `yt-dlp` | `yt-dlp` choisit la première disponible | On ne sait pas laquelle a gagné sans `ffprobe` |
| Source de vérité du codec | `ffprobe` sur le fichier téléchargé | Plus fiable que l'extension | `ffprobe` requis dès le téléchargement |
| Réencodage | Aucun au Jalon 3 | Pas de perte ; le MP3 est produit au T-5.2 | `--format mp3` donne pour l'instant un `.webm` Opus |
| Flux absent | Avertissement (pas d'erreur) | Un fichier exploitable vaut mieux qu'un échec | À confirmer par Pedro |

### Corrections issues de la relecture

- Test du sélecteur renforcé : compare au sélecteur exact de la table
  (il vérifiait seulement la présence de `bestaudio`).
- « Sign in to confirm » n'est plus classé « vidéo indisponible » (détection de
  robot : mise à jour de `yt-dlp` suggérée) ; test ajouté.
- `noprogress` vérifié en réel : plus de barre de progression parasite.
- Variable `plan_` renommée `source` dans `download`.

### Points restant ouverts

- [ ] Fichier déjà présent : `yt-dlp` le saute ; comportement non testé.
- [ ] Playlist / direct : `noplaylist` activé, direct non testé.
- [ ] `FakeYoutubeDL` avec état de classe : à remplacer par une fabrique par test.
- [ ] `UPDATE_HINT` contient des commandes `uv` dans le cœur.
- [ ] Ligne `ERROR` de `yt-dlp` encore affichée sur `stderr` avant notre message.
- [ ] Avertissement ou erreur si le flux préféré est absent ? (décision Pedro)

### Observation en conditions réelles (2026-11-24)

- Les chapitres YouTube sont eux-mêmes légèrement décalés par rapport à la
  musique réelle, même sur une vidéo à chapitres précis. `plan` et `cut` les
  reproduisent fidèlement ; la copie de flux n'ajoute qu'environ une trame.
  Cela confirme le besoin du recalage (T-7.3, après la détection de silence
  du Jalon 6). En attendant, corriger `start`/`end` à la main dans le YAML.

## Jalon 6 — Détection de silence (2026-11-25)

### Ce qui a été fait

- T-6.1 à T-6.5 terminées ; explications détaillées dans `docs/audio.md` § 8.
- Le repli de `plan` télécharge l'audio en M4A (dossier temporaire) quand aucune
  source de timestamps n'existe. `--comment N` et `auto` ne l'utilisent pas.
- Détecteur par seuil fixe (−50 dBFS, 1 s) : sur UC1, 3 à 10 frontières sur 21
  retrouvées à moins de 10 s, beaucoup de faux points.

### Erreur corrigée

- J'avais rapproché le compte de silences d'UC3 (26) des 27 pistes de
  `output/Lofi Japan/`. Ce dossier vient d'une autre vidéo : comparaison sans
  valeur, retirée de `docs/audio.md`. UC3 n'a pas de référence.
- Un test de `plan` déclenchait un vrai téléchargement une fois le repli ajouté :
  remplacé par un test avec téléchargement simulé.

### Points restant ouverts

- [ ] Parcours complet `plan` + repli avec un vrai téléchargement YouTube non exécuté.
- [ ] Positions du repli sur UC3 non vérifiées (pas de référence). Durées de pistes
      qui se répètent (147, 170, 183, 196, 160, 226, 186, 164, 136…) : à écouter.
- [ ] `MIN_TRACK_SECONDS` = 20 s et seuil −50 dBFS : valeurs arbitraires.
- [ ] `auto` sans repli par silence ?

## Jalon 7 — Affinage hybride (2026-11-25)

### Décision : évaluation sur UC1 seulement

- UC2 et UC3 n'ont pas de tracklist de référence. T-7.4 est évaluée sur UC1
  plus des cas simulés (fichiers assemblés avec positions connues, timestamps
  décalés volontairement).
- Les timestamps de `UC1.yaml` viennent de YouTube : ils ne sont pas la vérité,
  puisque l'affinage doit justement s'en écarter. Vérité terrain = fichier
  fourni par Pedro, mesuré à l'oreille sur `UC1.mp3`.
- Format convenu pour ce fichier (`tests/fixtures/UC1-reference.yaml`) :
  instant de début audible du morceau suivant, au dixième de seconde,
  `track` = numéro de la piste qui commence, `note` facultatif (fondu, doute),
  incertitude estimée si connue. Une frontière floue est signalée, pas forcée.
- Garder 3 ou 4 frontières en réserve pour ne pas sur-ajuster les paramètres.
- Développement en parallèle : T-7.1, T-7.2 et T-7.3 (cas simulés) ne dépendent
  pas du fichier ; T-7.4 l'attend.

### T-7.1 (spectrogramme)

- `core/spectrum.py` (STFT, Hann, 1024/256 à 16 kHz) et outil
  `adapters/spectrogramadapter.py`. Détails dans `docs/audio.md` § 9.
- Défaut corrigé : la barre de couleurs désalignait les axes temps des deux
  panneaux (frontières du YAML au mauvais endroit) ; elle couvre maintenant
  les deux panneaux.
- Observations UC1 : à 383 s le spectre change net, l'énergie quasi pas ;
  à 738 s, fondu puis quasi-silence, début audible plutôt vers 743 s
  (à confirmer à l'oreille).

### Écoute de la frontière 738 s (2026-11-25, Pedro)

- YAML : 738 s (12:18). Estimation par spectrogramme : 743 s (12:23).
  **Écoute : la nouvelle musique s'entend vers 747 s (12:27)**, soit 9 s après
  le YAML et 4 s après l'estimation.
- Explication probable : première note discrète vers 743 s, puis la musique
  s'installe (harmoniques aiguës, texture dense) vers 747-756 s. Le spectrogramme
  ne remplace donc pas l'écoute pour situer un « début ».
- Conséquence : « début audible » est ambigu (première note / musique installée).
  Proposition, **à confirmer par Pedro** : retenir la première note audible, car
  c'est ce qu'un détecteur peut mesurer, et ajouter une `note` quand
  l'intro est lente. Piste 6 : première note ~12:23, installation ~12:27.
- Cela signifie qu'un bon affinage peut s'écarter de 5 à 9 s du timestamp
  YouTube : la fenêtre de recherche de T-7.3 doit être au moins de cet ordre.

### T-7.2 (flux spectral)

- `core/spectralchange.py` : flux image par image, courbe de changement
  (spectre moyen avant / après, 3 s) et candidats (pics, seuil médiane + k×MAD).
- Cas simulés : transition sans silence détectée ; fondu enchaîné = deux
  candidats à ses bords (conséquence de l'échelle en dB), pas un au milieu.
- UC1 : le détecteur seul ne fait pas mieux que le hasard (13/21 contre
  11,1/21 attendus au hasard, 121 candidats). Pic à 719 s pour la frontière de
  738/747 s : il réagit à la disparition de l'ancien morceau. Choix retenu :
  l'utiliser seulement comme **recaleur local** autour des timestamps (T-7.3),
  pas comme détecteur autonome ; à évaluer avec la référence (T-7.4).
- `stft` calcule maintenant par lots de 4 096 trames (mémoire bornée sur un
  fichier d'une heure). Détails : `docs/audio.md` § 9.

### T-7.3 (recalage, 2026-11-25)

- Décision de Pedro : viser **le début du morceau suivant** pour ne pas couper
  la fin du précédent. `position` entre début du creux (0) et arrivée du
  suivant (1) ; défaut 1, la moyenne (0,5) reste possible (`--refine-position`).
- Interface retenue : option de `plan` (`--refine`), qui garde l'original dans
  `NAME.original.yaml`. Pas de réencodage : copie de flux conservée.
- Le recalage spectral est opt-in (`--refine-spectral`) : non démontré (T-7.2).
- Sur UC1 : 8 frontières déplacées sur 22, justesse à mesurer en T-7.4.
  738 s → 741,9 s, contre 747 s perçu par Pedro.

### Décision de Pedro (2026-11-26) : on s'appuie sur le recalage applicatif

- Pour l'instant, la référence est le recalage par creux d'énergie de `plan --refine`
  (T-7.3) ; le YAML reste relu et corrigé à la main. Pas de nouvelle heuristique
  tant que les tests ne sont pas étendus.
- Constat : un « début de morceau » n'est pas un instant unique (fin du creux,
  remontée d'énergie, début perçu). Sur 738 s : recalage 741,9 s, perçu 747 s.
- Pistes notées pour plus tard, **à reprendre avec des tests étendus** :
  1. chercher le début perçu après le creux (remontée stable de l'énergie,
     apparition des harmoniques aiguës) ;
  2. n'accepter un candidat spectral que s'il est proche d'un creux d'énergie ;
  3. accepter la limite et laisser la relecture humaine finir le travail.

### T-7.4 — Évaluation avant/après (2026-12-08)

Vérité terrain : `tests/fixtures/UC1-reference.yaml`, 21 frontières mesurées à l'oreille par
Pedro (dont 4 en réserve : pistes 5, 10, 15, 20). Chaque instant mesuré tombe sur un creux
net de l'audio (profondeur 16 à 36 dB), donc les mesures sont cohérentes. Réglages évalués :
rayon 30 s, pénalité 0,5 dB/s, marge du creux 3 dB, lissage 0,2 s, `position = 1`, sans spectral.
Écart = valeur absolue entre l'instant obtenu et l'instant mesuré.

| UC1, 21 frontières | Moyenne | Médiane | ≤ 1 s | ≤ 3 s | ≤ 5 s |
|---|---|---|---|---|---|
| Timestamps YouTube (YAML) | 29,6 s | 19,0 s | 4/21 | 6/21 | 7/21 |
| Après `--refine` | 20,4 s | 0,9 s | 12/21 | 13/21 | 15/21 |

- **Médiane 19,0 s → 0,9 s** : la majorité des frontières est recalée à moins d'une seconde.
  La moyenne reste haute à cause de 4 frontières (voir ci-dessous).
- **Sur les 17 frontières à portée** : moyenne 1,8 s, médiane 0,7 s, 12/17 à ±1 s. Toutes les
  coupes sont en retard ou à l'heure (médiane signée +0,2 s), conformément à `position = 1`.
- **Réserve (pistes 5, 10, 15, 20)** : +0,6 s, +0,3 s, +3,2 s, et −118 s pour la piste 20.
  La marge et le lissage ont été réglés avec les pistes 5 et 10 incluses : la validation
  indépendante ne repose donc que sur les pistes 15 et 20.
- **4 échecs hors de portée : pistes 12, 13, 16 et 20.** Les timestamps YouTube y dérivent de
  80 à 119 s (−91, −80, −84, −119 s), bien au-delà du rayon de 30 s. Le recalage prend un autre
  creux (une des frontières empire : −80 → −98 s). Élargir le rayon à 90–130 s en corrige une
  partie (hors réserve, frontières à > 5 s : 5 → 1 à 3 selon la pénalité) mais pas la piste 20,
  et expose à de fausses frontières ; défauts inchangés. Piste de fond non étudiée : alignement
  global des creux de tout le fichier (voir « Points restant ouverts »).
- **Autres écarts > 5 s** : piste 8 (+4,9 s, note de piano forte sans vrai creux), piste 21
  (−7,4 s, creux à 34 s du timestamp) et piste 22 (+7,7 s, deux creux de 18 et 20 dB à 7 s l'un
  de l'autre).

**Cas simulés** (10 compilations de 20 pistes, frontières connues, timestamps décalés au hasard
de ±25 s ; creux = fondu 0,5 à 3 s puis silence 1 à 4 s ; passages calmes à l'intérieur des
morceaux) :

| Cas | Rayon | Avant (médiane, ≤ 3 s) | Après (médiane, ≤ 3 s, > 5 s) |
|---|---|---|---|
| Creux nets, avec passages calmes | 12 s | 13,2 s, 12 % | 3,6 s, 48 %, 49 % |
| Creux nets, avec passages calmes | 30 s | 13,2 s, 12 % | 0,05 s, 100 %, 0 % |
| 30 % de coupures franches (pas de creux) | 12 s | 13,2 s, 12 % | 12,7 s, 37 %, 59 % |
| 30 % de coupures franches (pas de creux) | 30 s | 13,2 s, 12 % | 0,05 s, 76 %, 23 % |

- Les cas simulés sont plus faciles que UC1 (creux propres, un seul type de transition) : ils
  valident la mécanique, pas la précision réelle. Le rayon de 30 s est nécessaire pour un décalage
  allant jusqu'à ±25 s ; 12 s ne suffit pas.
- Sans creux (coupure franche), le recalage laisse le timestamp ou prend un autre creux : c'est le
  cas du détecteur de début de note, non réalisé.
- Les scripts d'évaluation n'ont pas été conservés : `UC1.mp3` n'est pas versionné
  (`tests/fixtures/` est ignoré), donc aucun test automatique ne repose sur lui.

### Points restant ouverts

- [x] Rayon de recherche (2026-12-07, Pedro a mesuré les pistes 2 à 11 et 22 de UC1 à l'oreille) :
      les timestamps YouTube s'écartent jusqu'à 28 s (pistes 9, 10, 11), au-delà des
      12 s de recherche. Rayon porté à 30 s avec un score creux = profondeur −
      0,5 dB/s de distance (réglé sur les frontières hors réserve ; stable de 30 à 60 s).
      Erreur moyenne : 7,3 s → 2,2 s sur ces 11 frontières. Restent à expliquer : piste 8
      (+5 s) et piste 22 (+9 s). `plan --refine` commente dans le YAML toute frontière
      déplacée. À revalider sur les pistes en réserve 15 et 20 une fois mesurées.
- [x] Précision fine (2026-12-07) : sur les 11 mesures (pistes 2 à 11, 22), toutes les coupes
      étaient en retard (médiane +1,05 s). Marge du creux 6 → 3 dB et lissage 0,5 → 0,2 s :
      erreur moyenne 2,24 → 1,60 s, 9 pistes sur 11 à ±1 s, aucune coupe en avance.
      Réglé sur toutes les mesures, réserves 5 et 10 comprises : à revalider avec les pistes 15 et 20.
      Piste 8 (+5 s) : début sur une note de piano forte, sans vrai creux (baisse de 8 dB seulement,
      sous le seuil de 12 dB) : un détecteur de début de note serait nécessaire.
- [ ] **Question ouverte (2026-12-08, Pedro y réfléchira) : timestamps très décalés.** Sur UC1,
      4 frontières sur 21 (pistes 12, 13, 16, 20) ont des timestamps YouTube décalés de 80 à
      119 s (vidéo confirmée par Pedro : ce ne sont pas des mesures erronées). Le recalage par
      creux, local à ±30 s, ne peut pas les corriger. Objectif de Pedro : une appli la plus
      automatique possible, donc éviter que la relecture humaine soit le seul filet de sécurité.
      Pistes à étudier, non testées : (1) alignement global des creux de tout le fichier avec
      les timestamps, dans l'ordre et avec des durées de pistes plausibles ; (2) rayon adaptatif
      quand aucun creux franc n'est trouvé ; (3) un critère de confiance (profondeur du creux,
      cohérence des durées) plutôt qu'un simple signalement de tout déplacement. À évaluer sur
      les 21 mesures de `UC1-reference.yaml` (pistes 15 et 20 en validation).
- [ ] **À reprendre** : étendre les tests (fichier de référence UC1 mesuré à l'oreille,
      plusieurs frontières, cas simulés) puis revoir le recalage, le spectral et
      la définition du « début » (T-7.4 et phase de tests).
- [x] Confirmation à l'oreille de la frontière 738 s (Pedro) : ~12:27.
- [ ] Choix de la définition de référence : première note ou musique installée.
- [ ] Interface de T-7.3 (option de `plan` ou commande séparée) et politique de
      réencodage : à trancher avant de coder T-7.3.

## API guidée multi-utilisateur (change `add-guided-multiuser-api`)

### Décision 1.1 — Transport et protections réseau (2026-12-28, Pedro)

| Sujet | Décision | Pourquoi | Compromis |
|---|---|---|---|
| Transport | Accès uniquement par le VPN du homelab | Tous les services sont déjà servis sur le réseau local et atteints par VPN ; surface d'attaque minimale | Chaque appareil doit être connecté au VPN |
| HTTP avant certificats | HTTP autorisé sur l'adresse du VPN (risque accepté) | Le tunnel VPN chiffre le trafic entre l'appareil et le serveur | Un client du réseau local hors VPN enverrait mots de passe et cookies en clair : l'API doit écouter sur l'adresse de l'interface VPN (ou 127.0.0.1), jamais sur toutes les interfaces |
| Certificats / HTTPS | Reportés au déploiement | Sans effet sur le code de l'API | Tant qu'ils manquent, l'attribut `Secure` du cookie ne peut pas être imposé hors 127.0.0.1 |
| Mode développement | HTTP sur 127.0.0.1 avec cookie non `Secure` | Développer et tester sans certificat | Ce mode n'est pas une configuration de déploiement |
| Origine du client | Même origine : client Vue et API sur le même hôte, API sous `/api`, sans CORS | Cookie envoyé naturellement, aucune origine tierce à autoriser | Le front devra être servi par le même hôte que l'API |
| Cookie de session | `HttpOnly`, `Secure` dès que HTTPS est en place, `SameSite=Strict`, préfixe `__Host-` en HTTPS | Protection maximale contre le vol par script et l'envoi intersites | Après un lien externe, l'utilisateur apparaît déconnecté au premier chargement ; le préfixe `__Host-` exige HTTPS |
| Protection intersites | `SameSite` + vérification de l'en-tête `Origin` sur toute requête modifiante + jeton anti-CSRF (double cookie recopié dans un en-tête) | Défense en profondeur | Le client doit lire le jeton et le renvoyer dans un en-tête à chaque requête modifiante |
| Proxy de confiance | Liste explicite d'adresses de proxy, vide par défaut : `X-Forwarded-For` ignoré, adresse directe utilisée | Aucun proxy aujourd'hui ; un proxy futur s'ajoute par configuration sans modifier le code | Un proxy ajouté sans être déclaré ferait partager une même adresse à tous les clients |

Vérification de la protection des identifiants : mots de passe et cookies ne
circulent en clair que dans le tunnel VPN ou en local. La condition à respecter
est d'écouter sur l'adresse VPN ou 127.0.0.1, jamais sur `0.0.0.0` ni sur
l'adresse du réseau local, tant que HTTPS n'est pas configuré.

Validation automatisée, sans ouverture réseau : écoute locale par défaut,
refus des adresses non locales sans `VPN_HOST`, en-têtes d'origine et CSRF
contrôlés, `X-Forwarded-For` ignoré pour les connexions directes non approuvées,
et cookies `Secure` préfixés `__Host-` dans une simulation HTTPS.
La présence effective d'une IP sur l'interface VPN, le filtrage par
pare-feu, le NAT et la chaîne TLS ne sont pas vérifiables avec les tests
locaux. Les contrôler sur le serveur cible avant de l'exposer.

### Points restant ouverts

- [ ] Choisir les certificats et la terminaison HTTPS au déploiement, puis activer
      `Secure` et `__Host-` hors développement.
- [ ] Vérifier si le VPN masque les adresses (NAT) : tous les appareils partageraient
      alors une IP et le blocage après cinq échecs s'appliquerait à tous.
- [ ] **À approfondir avec Pedro** : fonctionnement des cookies (`HttpOnly`, `Secure`,
      `SameSite`, préfixe `__Host-`) et du jeton anti-CSRF, avant la tâche 4.8.

### Décision 1.2 — Modifications simultanées d'un plan (2026-12-28, Pedro)

| Sujet | Décision | Pourquoi | Compromis |
|---|---|---|---|
| Sauvegardes concurrentes | Verrouillage optimiste : chaque plan porte une `revision` entière incrémentée à chaque sauvegarde valide ; `PUT /plans/{id}/pistes` transmet la révision de base. Si elle n'est pas la révision courante : 409 avec la version actuelle, sans rien modifier | Aucune correction n'est perdue en silence entre deux appareils | Le client doit gérer le 409 (recharger, signaler « modifié ailleurs ») |
| Lancement | `POST /traitements` transmet la révision affichée ; si elle est périmée : 409, aucun traitement créé. La copie figée est celle de cette révision | On traite exactement ce que l'utilisateur a vu en lançant | Un clic de plus dans le cas rare d'une édition sur deux appareils |

Cas attendus :

1. Sauvegarde avec la révision courante N : acceptée, le plan passe en N+1.
2. Deux appareils partent de N : la première sauvegarde passe en N+1, la seconde reçoit 409 avec la version N+1 ; la version N+1 reste intacte.
3. Sauvegarde invalide (422) : la révision ne change pas.
4. Lancement avec la révision courante : accepté et copie figée de cette révision ; les sauvegardes ultérieures ne modifient pas le traitement.
5. Lancement avec une révision périmée : 409, aucun traitement ni opération créés.
6. Relance d'un traitement : elle utilise la copie figée initiale, sans contrôle de révision.

### Décision 1.3 — Règles des mots de passe (2026-12-28, Pedro)

| Sujet | Décision | Pourquoi | Compromis |
|---|---|---|---|
| Composition | Aucune règle de classes (majuscule, chiffre, symbole) | Recommandation NIST SP 800-63B : la longueur fait la robustesse ; les classes poussent vers des motifs prévisibles | Aucun |
| Caractères | Tout Unicode, normalisé en NFKC avant validation et hachage | Phrases de passe avec accents ; un même mot de passe saisi sur iPhone ou PC donne le même hachage | Les rares caractères de compatibilité (`²`, ligatures) sont ramenés à leur forme simple |
| Longueur | De 24 à 128 caractères, comptés après normalisation | Le maximum borne le coût du hachage (déni de service) | Phrases de plus de 128 caractères refusées |
| Espaces | Refuser un mot de passe commençant ou finissant par un espace | Évite les erreurs de copier-coller invisibles | Écart assumé avec le NIST, qui conserve les espaces |
| Identifiant | Pas de contrôle de présence de l'identifiant | Peu utile avec 24 caractères minimum | Aucun |

Ces règles valent à la création, à la réinitialisation administrative et au
changement personnel. À la connexion, le mot de passe saisi est normalisé en NFKC
avant vérification, sans les contrôles de longueur, pour garder une erreur 401 générique.

### Décision 1.4 — Administrateurs, configuration et bibliothèques orphelines (2026-12-28, Pedro)

| Sujet | Décision | Pourquoi | Compromis |
|---|---|---|---|
| Dernier administrateur | Sa suppression est refusée (409) | Il reste toujours quelqu'un pour administrer les comptes | Il faut créer un autre administrateur avant de supprimer le dernier |
| Auto-suppression | Un administrateur peut supprimer son propre compte s'il n'est pas le dernier | Simplicité | Ses sessions disparaissent avec le compte |
| Priorité de configuration | Variables d'environnement > `.env` > valeurs par défaut | Convention courante (pydantic-settings, 12-factor) ; surcharge ponctuelle sans éditer le fichier | Une variable oubliée dans l'environnement masque le `.env` |
| Sous-dossier par utilisateur | Nom d'utilisateur ; création refusée si `LIBRARY_ROOT/<nom>` existe déjà, y compris le dossier d'un compte supprimé | Dossiers lisibles dans Jellyfin, sans réattribution d'anciennes pistes | Un nom supprimé n'est pas réutilisable tant que son dossier existe ; l'identifiant doit être un nom de dossier sûr |
| Bibliothèques orphelines | Laissées en place ; une commande serveur liste les dossiers sans compte | L'administrateur décide manuellement de leur devenir | Nettoyage manuel |

Compatibilité avec les specs : aucune contradiction. Ces décisions ajoutent
des précisions à reporter dans les deltas : refus du dernier administrateur
(user-administration), priorité de l'environnement (server-configuration),
contraintes de l'identifiant et refus d'un dossier existant (user-administration),
commande de liste des orphelins (nouvelle tâche).

## Jalons suivants

À compléter (Jalon 4 : tagging et organisation, etc.).
