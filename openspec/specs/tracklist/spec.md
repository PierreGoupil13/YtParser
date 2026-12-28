# tracklist Specification

## Purpose
Définir la tracklist, structure centrale et éditable à la main qui décrit les pistes d'une
compilation entre la planification et la découpe, ainsi que son format YAML.

## Requirements
### Requirement: Validation d'une piste
Le système SHALL refuser une piste dont le numéro n'est pas un entier strictement positif, dont
le début ou la fin n'est pas un nombre de secondes fini et positif ou nul, dont le début n'est
pas strictement antérieur à la fin, ou dont le titre ou l'artiste n'est pas une chaîne.

#### Scenario: Piste valide
- **WHEN** une piste n° 1 va de 0 s à 12,5 s avec un titre et un artiste
- **THEN** elle est acceptée avec ces bornes

#### Scenario: Bornes invalides
- **WHEN** une piste a un numéro 0, un début négatif, un début égal ou postérieur à la fin, ou une fin infinie ou NaN
- **THEN** elle est refusée avec une erreur de valeur

### Requirement: Validation d'une tracklist
Le système SHALL refuser une tracklist vide, une tracklist dont les numéros ne sont pas
consécutifs à partir de 1, et une tracklist dont les pistes se chevauchent ou ne sont pas
triées par début. Un intervalle libre entre deux pistes MUST rester accepté.

#### Scenario: Pistes adjacentes
- **WHEN** la piste 1 va de 0 à 10 s et la piste 2 de 10 à 20 s
- **THEN** la tracklist est acceptée

#### Scenario: Numérotation incohérente
- **WHEN** la numérotation commence à 2, saute un numéro ou répète un numéro
- **THEN** la tracklist est refusée avec un message qui mentionne les numéros

#### Scenario: Chevauchement ou désordre
- **WHEN** la piste 1 finit après le début de la piste 2, ou la piste 2 commence avant la piste 1
- **THEN** la tracklist est refusée avec un message qui mentionne le chevauchement

#### Scenario: Trou entre deux pistes
- **WHEN** la piste 1 finit à 10 s et la piste 2 commence à 12 s
- **THEN** la tracklist est acceptée et le trou est conservé

### Requirement: Format YAML de la tracklist
Le fichier de tracklist MUST être un document YAML dont la clé `tracks` est une liste de
pistes, chacune avec `number`, `start`, `end`, `title` et `artist`. Les temps MUST être des
chaînes `h:mm:ss`, les secondes pouvant porter des décimales. Les autres clés de premier niveau
sont ignorées à la lecture et ne sont pas écrites.

#### Scenario: Lecture d'un document valide
- **WHEN** le document contient une piste `start: "00:00:00"`, `end: "00:01:05.123"`, `title: "Été"`, `artist: "Artiste A"`
- **THEN** la tracklist lue contient une piste de 0 s à 65,123 s avec ces titre et artiste

#### Scenario: Document qui n'est pas un dictionnaire
- **WHEN** le document est vide, ne contient qu'un commentaire, ou vaut `null`, un nombre, une chaîne ou une liste
- **THEN** la lecture échoue avec un message qui mentionne le document

#### Scenario: Clé tracks absente ou mal typée
- **WHEN** `tracks` est absente ou n'est pas une liste
- **THEN** la lecture échoue avec un message qui mentionne `tracks`

#### Scenario: Champ de piste manquant ou mal typé
- **WHEN** une entrée n'est pas un dictionnaire, qu'un des cinq champs manque, ou que `start` ou `end` n'est pas une chaîne
- **THEN** la lecture échoue avec un message qui nomme le champ ou la piste

#### Scenario: Syntaxe YAML invalide
- **WHEN** le texte n'est pas du YAML valide
- **THEN** la lecture échoue avec une erreur YAML

### Requirement: Conversion des temps
Le système SHALL écrire les secondes en `hh:mm:ss` (heures sur au moins deux chiffres, sans
plafond à 24 h, décimales seulement si non nulles) et SHALL refuser à la lecture un temps sans
exactement trois composantes, avec une composante vide, négative ou non numérique, des minutes
ou secondes supérieures ou égales à 60, ou des secondes non finies.

#### Scenario: Conversion dans les deux sens
- **WHEN** on convertit 3,5 s, 3 723,486 s ou 360 000 s
- **THEN** on obtient `00:00:03.5`, `01:02:03.486` ou `100:00:00`, et la relecture redonne la même valeur

#### Scenario: Temps invalides
- **WHEN** on lit `00:60:00`, `00:00:60.001`, `-01:00:00`, `00:01`, `00:01:02:03`, `00::03`, `00:00:abc` ou `00:00:NaN`
- **THEN** la conversion échoue avec une erreur de valeur

### Requirement: Aller-retour fidèle
L'écriture puis la relecture d'une tracklist MUST redonner une tracklist identique, accents
et secondes fractionnaires compris. Le fichier MUST être lu et écrit en UTF-8.

#### Scenario: Aller-retour sur fichier
- **WHEN** une tracklist avec un titre accentué et des bornes à 65,123 s et 3 723,486 s est écrite dans un fichier puis relue
- **THEN** la tracklist relue est égale à l'originale

### Requirement: Commentaires de relecture
À l'écriture, le système SHALL pouvoir ajouter une note en commentaire YAML à la fin de la
ligne `start` d'une piste donnée. Ces commentaires MUST être ignorés à la lecture.

#### Scenario: Note sur une piste
- **WHEN** la tracklist est écrite avec la note « to check by ear: test » pour la piste 2
- **THEN** seule la ligne `start` de la piste 2 porte `# to check by ear: test`, et la relecture redonne la tracklist d'origine
