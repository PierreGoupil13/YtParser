# audio-cutting Specification

## Purpose
Découper un fichier audio local en un fichier par piste d'une tracklist, par copie de flux sans
réencodage, en vérifiant tout avant d'écrire (commande `cut`).

## Requirements
### Requirement: Commande cut
La commande `cut TRACKLIST --audio FICHIER` SHALL produire un fichier par piste dans `--output`
(par défaut `output`, créé au besoin), nommé par son numéro complété de zéros sur au moins deux
chiffres et gardant l'extension de la source, puis afficher chaque fichier avec « artiste -
titre » et le nombre de pistes écrites.

#### Scenario: Découpe d'un MP3
- **WHEN** une tracklist de 3 pistes décrit un MP3 de 4 s
- **THEN** le dossier contient `01.mp3`, `02.mp3` et `03.mp3` non vides, la sortie contient « 02.mp3  Artiste B - Été » et « 3 tracks written »

#### Scenario: Ordre et dossier créé
- **WHEN** une tracklist de 2 pistes est découpée vers un dossier inexistant
- **THEN** le dossier est créé et les pistes sont découpées dans l'ordre vers `01.mp3` puis `02.mp3`

### Requirement: Copie de flux sans réencodage
`cut` MUST copier le flux audio sans réencodage, seulement le premier flux audio de la source,
chaque piste étant extraite de son début pendant sa durée. Les bornes obtenues MUST être exactes
à une trame près, plus le délai du décodeur.

#### Scenario: Précision de la copie
- **WHEN** des coupes hors de la grille des trames sont faites dans un MP3 à 44,1 kHz
- **THEN** le début et la fin de chaque extrait décodé s'écartent de la cible d'au plus 1 152 + 529 échantillons

### Requirement: Contrôle de la durée
`cut` MUST refuser, avant toute découpe, une tracklist dont la dernière piste commence à la fin
de l'audio ou après, ou finit plus d'une seconde après elle. La tolérance d'une seconde couvre
les durées YouTube arrondies.

#### Scenario: Tracklist trop longue
- **WHEN** la dernière piste finit à 9 s pour un audio de 4 s
- **THEN** la commande échoue avec un message citant « Track 3 », sans créer de fichier

### Requirement: Aucun écrasement
`cut` MUST vérifier avant la première découpe qu'aucun fichier de destination n'existe, et
sinon échouer en nommant le premier conflit, sans toucher aux fichiers existants.

#### Scenario: Piste déjà présente
- **WHEN** `02.mp3` existe déjà dans le dossier de sortie
- **THEN** la commande échoue avec « already exists », et le dossier ne contient que l'ancien `02.mp3` inchangé

### Requirement: Erreurs de cut
`cut` MUST afficher sur la sortie d'erreur « Error: <message> » et sortir avec le code 1 pour
une tracklist invalide (YAML ou règles), un audio illisible, ou FFmpeg et ffprobe absents du
PATH, avec un message demandant de les installer.

#### Scenario: YAML invalide
- **WHEN** la tracklist n'est pas du YAML valide
- **THEN** la sortie d'erreur commence par « Error: » et aucun fichier n'est créé

#### Scenario: Audio illisible
- **WHEN** le fichier audio est un fichier texte
- **THEN** la sortie d'erreur commence par « Error: ffprobe failed »

#### Scenario: Outils absents
- **WHEN** ni ffmpeg ni ffprobe ne sont dans le PATH
- **THEN** la sortie d'erreur commence par « Error: ffmpeg and ffprobe not found » et mentionne le PATH

### Requirement: Sortie console robuste
Toutes les commandes MUST remplacer les caractères impossibles à encoder dans la console par
« ? » au lieu d'échouer, par exemple quand la sortie est redirigée en cp1252 sous Windows.

#### Scenario: Titre japonais redirigé en cp1252
- **WHEN** « 01.mp3  Önigirisu - 日本 » est affiché sur une sortie cp1252
- **THEN** la sortie vaut « 01.mp3  Önigirisu - ?? » sans erreur
