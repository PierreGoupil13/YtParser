# audio-download Specification

## Purpose
Télécharger uniquement le flux audio d'une vidéo YouTube, sans réencodage, en choisissant le
flux source adapté au format de sortie visé, et vérifier le codec réellement obtenu.

## Requirements
### Requirement: Flux source selon le format visé
Le système SHALL choisir le flux audio selon le format visé : AAC pour `m4a`, Opus pour `opus`,
le meilleur flux disponible pour `mp3`. Chaque choix MUST se replier sur le meilleur flux audio
disponible si le flux préféré n'existe pas.

#### Scenario: Premier choix par format
- **WHEN** le format visé est `m4a`, `opus` ou `mp3`
- **THEN** le flux demandé en premier est respectivement un flux AAC, un flux Opus ou le meilleur flux audio

#### Scenario: Repli générique
- **WHEN** le flux préféré d'un format n'existe pas
- **THEN** le meilleur flux audio disponible est téléchargé

### Requirement: Téléchargement audio seul et sans conversion
Le système SHALL télécharger le seul flux audio, sans vidéo, sans playlist et sans
post-traitement, sous le nom `<identifiant>.<extension réelle du flux>` dans le dossier
demandé. Un fichier annoncé mais absent MUST être une erreur de téléchargement.

#### Scenario: Téléchargement réussi
- **WHEN** l'audio d'une vidéo est téléchargé pour un des trois formats
- **THEN** le chemin du fichier obtenu est renvoyé et aucun post-traitement n'est demandé

#### Scenario: Fichier absent
- **WHEN** l'outil de téléchargement annonce un fichier qui n'existe pas
- **THEN** une erreur de téléchargement est levée

### Requirement: Messages d'erreur de téléchargement
Une vidéo indisponible (privée, supprimée ou restreinte) MUST produire un message
« unavailable » sans conseil de mise à jour. Tout autre échec, y compris une détection de
robot, MUST produire le message d'origine suivi du conseil de mettre à jour `yt-dlp`.

#### Scenario: Vidéo indisponible
- **WHEN** l'échec contient « This video is unavailable »
- **THEN** le message indique que la vidéo est indisponible, sans conseil de mise à jour

#### Scenario: Échec d'extraction
- **WHEN** l'échec contient « unable to extract player response »
- **THEN** le message reprend l'erreur et conseille de mettre à jour `yt-dlp`

#### Scenario: Détection de robot
- **WHEN** l'échec contient « Sign in to confirm you're not a bot »
- **THEN** le message conseille de mettre à jour `yt-dlp` et ne parle pas d'indisponibilité

### Requirement: Commande download
La commande `download URL` SHALL télécharger le flux du format résolu (`--format`, sinon
configuration, sinon `m4a`) dans `--output` (par défaut `output`), lire le codec réel du
fichier et afficher le chemin et ce codec.

#### Scenario: Codec affiché
- **WHEN** `download` produit un fichier dont le codec est `opus`
- **THEN** la sortie contient « codec: opus »

### Requirement: Avertissement de repli
Quand le codec obtenu n'est pas le codec préféré du format, `download` MUST afficher un
avertissement de repli sur la sortie d'erreur, sans échouer. Le format `mp3` n'a pas de codec
préféré.

#### Scenario: Flux AAC indisponible
- **WHEN** `download --format m4a` obtient un flux `opus`
- **THEN** la commande réussit et affiche un avertissement contenant « fell back »

### Requirement: Échecs de la commande download
Un échec de téléchargement MUST sortir avec le code 1 et le message de l'erreur. ffprobe
absent, ou un fichier illisible, MUST aussi sortir avec le code 1 et un message explicite.

#### Scenario: Échec du téléchargement
- **WHEN** le téléchargement échoue avec « The video is unavailable »
- **THEN** la commande sort avec le code 1 et affiche « unavailable »
