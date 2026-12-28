# library-export Specification

## Purpose
Produire une bibliothèque prête pour Jellyfin : pistes découpées dans le format de sortie
choisi (m4a, mp3 ou opus), taguées et rangées en `Artiste/Album/NN - Titre.ext` (commandes
`export` et `auto`).

## Requirements
### Requirement: Profils de sortie
Le système SHALL proposer trois formats : `m4a` (défaut) copie le flux AAC en `.m4a`, `opus`
recopie le flux Opus sans réencodage dans un conteneur Ogg `.opus`, et `mp3` réencode en
`.mp3` au débit configuré (192k par défaut). Un débit hors de la forme `NNk` à `NNNk` (10 à 999)
MUST être refusé.

#### Scenario: Profil par format
- **WHEN** le profil de chaque format est demandé
- **THEN** son format, son extension et son flux source correspondent, et `m4a` est le profil par défaut

#### Scenario: Débit MP3
- **WHEN** le profil `mp3` est demandé avec le débit `128k` ou `256k`
- **THEN** le réencodage utilise ce débit

#### Scenario: Débit invalide
- **WHEN** le débit vaut une chaîne vide, `192`, `k`, `fast`, `0k` ou `1000k`
- **THEN** il est refusé avec un message qui mentionne le débit

### Requirement: Codec source compatible avec une copie de flux
Pour un format en copie de flux (`m4a`, `opus`), le système MUST refuser, avant toute découpe,
une source dont le codec n'est pas celui du format (AAC ou Opus), avec un message qui cite les
deux codecs. Le format `mp3` MUST accepter toute source.

#### Scenario: Opus demandé sur une source AAC
- **WHEN** une source AAC est exportée en `opus`
- **THEN** l'export échoue avec un message citant « aac codec » et « opus », sans créer le dossier de sortie

#### Scenario: MP3 depuis une source AAC
- **WHEN** une source AAC est exportée en `mp3` à 128k
- **THEN** les pistes sont des `.mp3` réencodés et tagués

### Requirement: Réencodage MP3 sans perte de début
En `mp3`, chaque piste MUST être décodée à partir d'une seconde avant son début (ou du début du
fichier), cette seconde étant ensuite écartée, afin de ne pas perdre le son du début de piste.

#### Scenario: Pré-décodage
- **WHEN** une piste commençant après 1 s est réencodée en MP3
- **THEN** le décodage commence 1 s avant la piste et la sortie commence exactement au début de la piste

### Requirement: Tags par format
Le système SHALL écrire titre, artiste, album, artiste de l'album et numéro de piste avec le
total : atomes MP4 pour `m4a`, ID3v2.3 pour `mp3` (numéro `N/total`), commentaires Vorbis pour
`opus` (`tracknumber` et `tracktotal`). Un format sans tagueur MUST être refusé.

#### Scenario: Tags M4A
- **WHEN** un `.m4a` est tagué « Song », « Art », « Alb », « Various Artists », piste 2 sur 5
- **THEN** les atomes titre, artiste, album, artiste de l'album et `trkn` = (2, 5) portent ces valeurs

#### Scenario: Tags MP3
- **WHEN** un `.mp3` est tagué avec le titre « Été », piste 2 sur 5
- **THEN** l'en-tête est en ID3v2.3, le titre vaut « Été » et le numéro « 2/5 »

#### Scenario: Tags Opus
- **WHEN** un `.opus` est tagué piste 2 sur 5
- **THEN** les commentaires contiennent `albumartist`, `tracknumber` = 2 et `tracktotal` = 5

### Requirement: Artiste de l'album
L'artiste de l'album MUST être l'artiste unique de la compilation (espaces de bord ignorés), ou
« Various Artists » si les pistes ont des artistes différents.

#### Scenario: Artiste unique
- **WHEN** les artistes sont « A », « A » et « A » avec des espaces autour
- **THEN** l'artiste de l'album vaut « A »

#### Scenario: Artistes multiples
- **WHEN** les artistes sont « A » et « B »
- **THEN** l'artiste de l'album vaut « Various Artists »

### Requirement: Arborescence et noms compatibles Windows
Chaque piste MUST être rangée en `ArtisteDeLAlbum/Album/NN - Titre.ext`, NN complété de zéros
sur au moins deux chiffres. Chaque composant MUST remplacer `< > : " / \ | ? *` et les caractères
de contrôle par `_`, réduire les espaces, retirer points et espaces finaux, préfixer un nom
réservé Windows par `_` et se limiter à 150 caractères.

#### Scenario: Caractères interdits
- **WHEN** l'artiste vaut « AC/DC » et l'album « Best: "Of"? »
- **THEN** le chemin vaut `AC_DC/Best_ _Of__/01 - T1.m4a`

#### Scenario: Nettoyage d'un composant
- **WHEN** les noms sont « Trailing...  », « CON », une chaîne vide et « ??? »
- **THEN** ils deviennent « Trailing », « _CON », « Unknown » et « ___ »

### Requirement: Export tout ou rien sans écrasement
Le système SHALL découper et taguer dans un dossier temporaire, puis déplacer les fichiers.
Rien n'arrive dans le dossier de sortie si la découpe ou le tagging échoue. L'export MUST
échouer si un fichier cible existe déjà ou si deux pistes auraient le même nom.

#### Scenario: Export M4A
- **WHEN** une source AAC avec les pistes « One? » (artiste A) et « Two » (artiste B) est exportée avec l'album « My: Album »
- **THEN** les fichiers sont `Various Artists/My_ Album/01 - One_.m4a` et `02 - Two.m4a`, la piste 2 étant d'artiste « B »

#### Scenario: Export répété
- **WHEN** le même export est relancé vers le même dossier
- **THEN** il échoue avec une erreur de fichier existant

#### Scenario: Export Opus depuis WebM
- **WHEN** une source Opus en WebM est exportée en `opus`
- **THEN** les pistes sont des `.opus` tagués, la première durant environ 3 s

### Requirement: Commande export
La commande `export TRACKLIST --audio FICHIER --album TITRE` SHALL exporter la tracklist dans
`--output` (par défaut `output`) avec le format résolu (`--format`, sinon configuration, sinon
`m4a`) et le débit MP3 configuré, puis afficher chaque chemin relatif et le nombre de pistes.

#### Scenario: Format et débit transmis
- **WHEN** `export` est lancé avec `-f mp3` et une configuration `mp3_bitrate: 128k`
- **THEN** l'export utilise le profil `mp3` à 128k

### Requirement: Commande auto
La commande `auto URL` SHALL enchaîner métadonnées, choix de la source (`--comment` possible),
tracklist (`--artist` possible), téléchargement dans un dossier temporaire et export, l'album
étant le titre de la vidéo. Elle MUST échouer sans timestamps, sans repli par silence ni recalage.

#### Scenario: Vidéo sans timestamps
- **WHEN** `auto` est lancé sur une vidéo sans chapitres, description ni commentaire horodatés
- **THEN** la commande échoue avec « No usable timestamps found » et ne télécharge rien
