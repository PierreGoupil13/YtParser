# planning Specification

## Purpose
Produire, à partir d'une URL YouTube, une tracklist YAML éditable que l'utilisateur relit et
corrige avant la découpe (commande `plan`).

## Requirements
### Requirement: Construction de la tracklist depuis des timestamps
Le système SHALL trier les timestamps par temps, écarter ceux qui commencent à la durée de la
vidéo ou après, ne garder que le premier de ceux qui partagent un même début, puis faire finir
chaque piste au début de la suivante et la dernière à la durée de la vidéo.

#### Scenario: Pistes contiguës
- **WHEN** les timestamps sont 0, 60 et 150 s pour une vidéo de 300 s
- **THEN** les pistes vont de 0 à 60, de 60 à 150 et de 150 à 300 s, numérotées de 1 à 3

#### Scenario: Tri et doublons
- **WHEN** les timestamps sont « B » à 60 s, « A » à 0 s et « Dup » à 60 s pour une vidéo de 120 s
- **THEN** la tracklist contient « A » de 0 à 60 s et « B » de 60 à 120 s

#### Scenario: Timestamp hors de la vidéo
- **WHEN** un timestamp vaut 100 s pour une vidéo de 100 s
- **THEN** il est écarté et la piste précédente finit à 100 s

#### Scenario: Aucun timestamp dans la vidéo
- **WHEN** tous les timestamps sont postérieurs à la durée
- **THEN** la construction échoue avec un message « inside the video duration »

### Requirement: Artiste et titre par défaut
Le système SHALL prendre l'artiste et le titre dans le libellé du timestamp. À défaut
d'artiste, l'artiste fourni par l'utilisateur MUST être utilisé, ou « Artiste inconnu » s'il
est absent ou blanc. Un titre vide MUST devenir « Titre N », N étant le numéro de piste.

#### Scenario: Libellés sans nom
- **WHEN** deux timestamps ont un libellé vide et l'artiste fourni est « Daft Punk »
- **THEN** les pistes s'appellent « Titre 1 » et « Titre 2 », d'artiste « Daft Punk »

#### Scenario: L'artiste du libellé l'emporte
- **WHEN** les libellés sont « Other - Song » et « Song 2 » et l'artiste fourni est « Me »
- **THEN** les artistes sont « Other » puis « Me »

#### Scenario: Aucun artiste
- **WHEN** le libellé ne nomme pas d'artiste et l'artiste fourni ne contient que des espaces
- **THEN** l'artiste vaut « Artiste inconnu »

### Requirement: Construction depuis des points de coupe
À partir de points de coupe détectés dans l'audio, le système SHALL commencer la première piste
à 0 et ignorer tout point situé à moins de 20 s du début retenu précédent ou de la fin. Les
pistes MUST s'appeler « Titre N » et suivre la règle d'artiste par défaut.

#### Scenario: Points de coupe retenus
- **WHEN** les points de coupe sont 100 et 250,5 s pour une durée de 400 s
- **THEN** les pistes « Titre 1 » à « Titre 3 » vont de 0 à 100, de 100 à 250,5 et de 250,5 à 400 s, d'artiste « Artiste inconnu »

#### Scenario: Points trop proches
- **WHEN** les points sont 5, 100, 110 et 392 s pour une durée de 400 s
- **THEN** seuls les débuts 0 et 100 s sont retenus

#### Scenario: Aucun point
- **WHEN** aucun point de coupe n'est fourni et l'artiste vaut « Me »
- **THEN** la tracklist contient une seule piste d'artiste « Me »

### Requirement: Commande plan
La commande `plan URL` SHALL lire les métadonnées sans télécharger la vidéo, choisir la source,
écrire la tracklist (par défaut `tracklist.yaml`, option `--output`) et afficher le titre de la
vidéo, le nombre de pistes et la source. `--artist` fournit l'artiste par défaut.

#### Scenario: Plan depuis les chapitres
- **WHEN** la vidéo de 300 s a les chapitres « A - One » à 0 s et « Two » à 100 s, avec `--artist Me`
- **THEN** la sortie indique « 2 tracks from chapters » et le fichier contient « A / One » de 0 à 100 s et « Me / Two » de 100 à 300 s

### Requirement: Affichage des commentaires candidats
Quand la source est un commentaire, `plan` SHALL lister les candidats classés avec leur nombre
de timestamps, leurs likes et le début de leur première ligne, marquer le candidat retenu et,
s'il y en a plusieurs, indiquer l'option `--comment N`.

#### Scenario: Liste puis choix manuel
- **WHEN** deux commentaires candidats existent (3 puis 2 timestamps), puis `plan` est relancé avec `--comment 2 --force`
- **THEN** la première sortie liste « 1. 3 timestamps » et « 2. 2 timestamps » avec `--comment N`, et la seconde tracklist contient les titres du deuxième commentaire

### Requirement: Protection contre l'écrasement
Sans `--force`, `plan` MUST refuser d'écraser un fichier de sortie existant (et, avec
`--refine`, le fichier `NOM.original.yaml`) et s'arrêter avant toute récupération.

#### Scenario: Fichier existant
- **WHEN** le fichier de sortie existe déjà et `--force` est absent
- **THEN** la commande échoue avec « already exists » et le fichier est inchangé

### Requirement: Repli par détection de silence
Quand aucune source ne contient de timestamps et qu'aucun commentaire n'est imposé, `plan`
SHALL télécharger l'audio dans un dossier temporaire, afficher un avertissement indiquant un
résultat approximatif, puis construire la tracklist depuis les silences détectés, la durée
mesurée dans l'audio faisant foi.

#### Scenario: Repli réussi
- **WHEN** la vidéo n'a aucun timestamp et son audio contient 40 s de son, 3 s de silence, puis 40 s de son
- **THEN** la sortie contient « No timestamps found » et « 2 tracks from silence », la piste 1 finit vers 41,5 s, et les titres sont « Titre 1 » et « Titre 2 »

#### Scenario: Choix manuel sans repli
- **WHEN** aucun commentaire n'existe et `--comment 1` est demandé
- **THEN** la commande échoue sans lancer le repli par silence

#### Scenario: Échec du téléchargement du repli
- **WHEN** le téléchargement de l'audio du repli échoue
- **THEN** la commande échoue avec le message de l'erreur et aucun fichier n'est écrit

### Requirement: Erreurs sans trace d'exécution
Les erreurs de récupération, de téléchargement, de fichier, de valeur ou d'outil externe MUST
être affichées sous la forme « Error: <message> » avec le code de sortie 1, sans trace
d'exécution Python, et sans écrire la tracklist.

#### Scenario: Vidéo indisponible
- **WHEN** la récupération des métadonnées échoue avec « Video unavailable »
- **THEN** la commande sort avec le code 1, affiche ce message et n'écrit aucun fichier
