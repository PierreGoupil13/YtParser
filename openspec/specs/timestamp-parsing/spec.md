# timestamp-parsing Specification

## Purpose
Extraire des timestamps et leurs libellés d'un texte libre (description, commentaire,
chapitre) et séparer chaque libellé en artiste et titre quand c'est possible.

## Requirements
### Requirement: Extraction ligne par ligne
Le système SHALL extraire au plus un couple (temps en secondes, libellé) par ligne de texte,
dans l'ordre d'apparition, et ignorer les lignes sans timestamp valide. Les fins de ligne
Windows MUST être acceptées.

#### Scenario: Texte multiligne
- **WHEN** le texte contient un titre, une ligne vide, « Tracklist: », puis `0:00 First - Song`, `3:30 Second - Song`, `1:02:03 Third - Song` et « Subscribe! »
- **THEN** trois entrées sont extraites, à 0, 210 et 3 723 s, avec leurs libellés

#### Scenario: Fins de ligne Windows
- **WHEN** le texte vaut `0:00 A\r\n1:00 B\r\n`
- **THEN** deux entrées sont extraites, « A » à 0 s et « B » à 60 s

### Requirement: Formats de temps reconnus
Le système SHALL reconnaître les temps `m:ss`, `mm:ss`, `h:mm:ss` et `hh:mm:ss`, et SHALL
ignorer un temps dont les secondes, ou les minutes en présence d'heures, valent 60 ou plus,
ainsi qu'un nombre à plus de deux chiffres là où des minutes ou des secondes sont attendues.

#### Scenario: Temps valides
- **WHEN** une ligne commence par `1:23`, `01:23:45` ou `1:02:03`
- **THEN** le temps vaut 83, 5 025 ou 3 723 s

#### Scenario: Temps invalides ou faux positifs
- **WHEN** une ligne contient `1:75`, `1:70:00`, `1:234`, `123:45`, une URL avec un port ou une année
- **THEN** aucune entrée n'est extraite

### Requirement: Timestamp en tête de ligne
Le système SHALL accepter, avant le timestamp de tête, des espaces, une puce (`-`, `*`, `•`)
et une numérotation `N.` ou `NN)`, ainsi que des crochets ou parenthèses autour du temps. Le
libellé MUST être débarrassé des séparateurs de bord (espaces, tirets, `:`, `|`, `~`, `>`).

#### Scenario: Décorations reconnues
- **WHEN** la ligne vaut `[1:23] Artist - Title`, `1:23 | Artist - Title`, `1:23: Artist - Title`, `1. 1:23 Artist - Title` ou `• 1:23 Artist - Title`
- **THEN** l'entrée vaut 83 s avec le libellé « Artist - Title »

#### Scenario: Libellé vide
- **WHEN** la ligne vaut `1:23` ou `1:23 -`
- **THEN** l'entrée vaut 83 s avec un libellé vide

#### Scenario: Parenthèses dans le libellé
- **WHEN** la ligne vaut `0:00 Song (Remix)`
- **THEN** le libellé vaut « Song (Remix) »

### Requirement: Plages et timestamp en fin de ligne
Une plage `début - fin` en tête de ligne MUST donner le début et retirer la fin du libellé.
Sans timestamp en tête, le système SHALL accepter un timestamp en fin de ligne, le libellé
étant le texte qui le précède.

#### Scenario: Plage
- **WHEN** la ligne vaut `0:00 - 3:45 Artist - Title`
- **THEN** l'entrée vaut 0 s avec le libellé « Artist - Title »

#### Scenario: Deux temps sans tiret
- **WHEN** la ligne vaut `0:00 3:45 Title`
- **THEN** l'entrée vaut 0 s avec le libellé « 3:45 Title »

#### Scenario: Timestamp en fin de ligne
- **WHEN** la ligne vaut `Artist - Title 3:45` ou `Artist - Title - [3:45]`
- **THEN** l'entrée vaut 225 s avec le libellé « Artist - Title »

### Requirement: Séparation artiste et titre
Le système SHALL séparer un libellé au premier séparateur : un tiret entouré d'un espace sur
au moins un côté, ou un tiret demi-cadratin ou cadratin avec ou sans espaces. Les espaces
multiples MUST être réduits. Un tiret collé des deux côtés n'est pas un séparateur.

#### Scenario: Variantes de séparateur
- **WHEN** le libellé vaut « Daft Punk - One More Time », « Daft Punk–One More Time », « Daft Punk- One More Time » ou « Daft Punk -One More Time »
- **THEN** l'artiste vaut « Daft Punk » et le titre « One More Time »

#### Scenario: Tiret interne au nom
- **WHEN** le libellé vaut « Wu-Tang Clan - Triumph »
- **THEN** l'artiste vaut « Wu-Tang Clan » et le titre « Triumph »

#### Scenario: Plusieurs séparateurs
- **WHEN** le libellé vaut « Artist - Title - Live »
- **THEN** l'artiste vaut « Artist » et le titre « Title - Live »

### Requirement: Numérotation de tête retirée
Le système SHALL retirer une numérotation de tête (`1.`, `01)`, `01 -`, `#7`, `#7 -`, `(07)`,
`[07]`) avant la séparation, sans retirer un nom d'artiste numérique comme « 311 » ou
« 50 Cent ». Si le retrait laisse un libellé vide, le libellé brut MUST être conservé.

#### Scenario: Numérotations retirées
- **WHEN** le libellé vaut « 01 - Daft Punk - One More Time », « #7 Daft Punk - One More Time » ou « [07] Daft Punk - One More Time »
- **THEN** l'artiste vaut « Daft Punk » et le titre « One More Time »

#### Scenario: Artiste numérique conservé
- **WHEN** le libellé vaut « 311 - Down » ou « 50 Cent - In Da Club »
- **THEN** l'artiste vaut « 311 » ou « 50 Cent »

### Requirement: Repli sur le titre seul
Sans séparateur exploitable, le système SHALL renvoyer un artiste absent et le libellé nettoyé
comme titre. Un séparateur pendant en début ou en fin MUST être retiré.

#### Scenario: Pas d'artiste identifiable
- **WHEN** le libellé vaut « One More Time », « Jay-Z », « 1999 », « 01 » ou est vide
- **THEN** l'artiste est absent et le titre vaut le libellé

#### Scenario: Séparateur pendant
- **WHEN** le libellé vaut « Artist - » ou « - Title »
- **THEN** l'artiste est absent et le titre vaut « Artist » ou « Title »
