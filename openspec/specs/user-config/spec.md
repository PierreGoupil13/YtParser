# user-config Specification

## Purpose
Permettre à l'utilisateur de fixer ses réglages par défaut (format de sortie, débit MP3) dans un
fichier YAML facultatif, avec une priorité claire entre option CLI, fichier et valeur par défaut.

## Requirements
### Requirement: Emplacement du fichier de configuration
Le fichier de configuration par défaut SHALL être `config.yaml`, ou à défaut `config.yml`, dans
`%APPDATA%\ytparser` quand `APPDATA` est défini, sinon dans `~/.config/ytparser`. L'option
`--config FICHIER` de `download`, `export` et `auto` MUST lire ce fichier à la place, et le
fichier indiqué MUST exister.

#### Scenario: Dossier APPDATA
- **WHEN** `APPDATA` est défini et aucun fichier n'existe
- **THEN** le chemin par défaut est `<APPDATA>/ytparser/config.yaml`

#### Scenario: Extension yml
- **WHEN** seul `<APPDATA>/ytparser/config.yml` existe et contient `format: opus`
- **THEN** ce fichier est utilisé et le format lu vaut `opus`

#### Scenario: --config remplace le fichier utilisateur
- **WHEN** le fichier utilisateur indique `opus` et `--config projet.yaml` indique `mp3`
- **THEN** le format `mp3` est utilisé

#### Scenario: --config vers un fichier absent
- **WHEN** `--config` désigne un fichier inexistant
- **THEN** la commande échoue sans rien télécharger

### Requirement: Fichier facultatif
Un fichier absent, vide ou ne contenant que des commentaires MUST donner les réglages par
défaut : aucun format imposé et un débit MP3 de `192k`.

#### Scenario: Fichier absent ou vide
- **WHEN** le fichier n'existe pas, ou ne contient que `# rien`
- **THEN** les réglages par défaut s'appliquent

### Requirement: Réglages reconnus et validés
Le fichier SHALL accepter seulement `format` (`m4a`, `mp3` ou `opus`) et `mp3_bitrate` (chaîne
comme `192k`). Une clé inconnue, une valeur invalide, un débit numérique, un YAML invalide ou
un contenu qui n'est pas un dictionnaire MUST être refusé avec un message qui cite le fichier.

#### Scenario: Fichier valide
- **WHEN** le fichier contient `format: mp3` et `mp3_bitrate: 320k`
- **THEN** le format vaut `mp3` et le débit `320k`

#### Scenario: Valeurs invalides
- **WHEN** le fichier contient `format: wav`, `mp3_bitrate: fast`, `mp3_bitrate: 192` ou la clé `formt`
- **THEN** la lecture est refusée, avec le nom du fichier et la valeur fautive pour `format: wav`

#### Scenario: Structure invalide
- **WHEN** le fichier n'est pas du YAML valide, ou contient une liste au premier niveau
- **THEN** la lecture est refusée avec le nom du fichier, ou un message « top level »

#### Scenario: Erreur dans une commande
- **WHEN** `download` est lancé avec une configuration `format: wav`
- **THEN** la commande sort avec le code 1, cite « wav » et ne télécharge rien

### Requirement: Priorité du format
Le format SHALL être résolu dans cet ordre : option `--format`, puis fichier de configuration
(utilisateur ou `--config`), puis `m4a`. La commande `cut` n'utilise pas la configuration et
garde le format de la source.

#### Scenario: Défaut
- **WHEN** ni option ni fichier n'indiquent de format
- **THEN** le format vaut `m4a`

#### Scenario: Fichier plutôt que défaut
- **WHEN** le fichier indique `opus` sans option
- **THEN** le format vaut `opus`

#### Scenario: Option plutôt que fichier
- **WHEN** le fichier indique `opus` et l'option vaut `mp3`, ou `m4a`
- **THEN** le format vaut celui de l'option

#### Scenario: Option plutôt que --config
- **WHEN** `--config` indique `mp3` et `--format opus` est donné
- **THEN** le format vaut `opus`
