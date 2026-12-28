# source-selection Specification

## Purpose
Récupérer les métadonnées d'une vidéo YouTube sans la télécharger et choisir la source de
timestamps la plus fiable parmi les chapitres, la description et les commentaires.

## Requirements
### Requirement: Récupération des métadonnées sans téléchargement
Le système SHALL lire le titre, la durée, la description, les chapitres et les commentaires
d'une vidéo sans télécharger son contenu. Les commentaires lus MUST être au plus 200
commentaires de premier niveau, dans l'ordre « Top » de YouTube, sans les réponses.

#### Scenario: Lecture sans téléchargement
- **WHEN** les métadonnées d'une URL valide sont demandées
- **THEN** aucun média n'est téléchargé et le titre de la vidéo est renvoyé

#### Scenario: Conversion complète
- **WHEN** la vidéo a un titre, une durée de 3 600 s, une description, un chapitre sans titre et un commentaire au texte vide
- **THEN** le chapitre sans titre garde un titre vide et le commentaire vide est écarté

#### Scenario: Champs facultatifs absents
- **WHEN** la description, les chapitres et les commentaires sont absents
- **THEN** ils valent respectivement une chaîne vide, aucun chapitre et aucun commentaire

### Requirement: Erreurs de récupération
Le système MUST échouer avec une erreur de récupération quand l'outil d'extraction échoue, ne
renvoie rien, ou que la vidéo n'a pas de durée connue et strictement positive (direct, par
exemple). Le message de l'outil MUST être conservé.

#### Scenario: Vidéo indisponible
- **WHEN** l'extraction échoue avec « Video unavailable »
- **THEN** une erreur de récupération contenant « Video unavailable » est levée

#### Scenario: Durée inconnue
- **WHEN** l'extraction ne renvoie rien ou une durée absente
- **THEN** une erreur de récupération est levée

### Requirement: Ordre de fiabilité des sources
Le système SHALL retenir, dans cet ordre, les chapitres, puis les timestamps de la description,
puis les commentaires. Une source MUST contenir au moins 2 timestamps pour être retenue.

#### Scenario: Chapitres prioritaires
- **WHEN** la vidéo a deux chapitres, une description horodatée et un commentaire horodaté
- **THEN** la source retenue est « chapters », avec les débuts et titres des chapitres

#### Scenario: Description sans chapitres
- **WHEN** la vidéo n'a pas de chapitres mais une description avec deux timestamps
- **THEN** la source retenue est « description »

#### Scenario: Commentaires en dernier
- **WHEN** ni chapitres ni description exploitables, mais un commentaire avec deux timestamps
- **THEN** la source retenue est « comment »

#### Scenario: Un seul timestamp ne suffit pas
- **WHEN** la vidéo a un seul chapitre et une description avec un seul timestamp, et un commentaire avec deux timestamps
- **THEN** la source retenue est « comment »

#### Scenario: Aucune source exploitable
- **WHEN** aucune source ne contient au moins 2 timestamps
- **THEN** la sélection échoue avec « No usable timestamps found in chapters, description or comments. »

### Requirement: Classement des commentaires candidats
Les commentaires contenant au moins 2 timestamps SHALL être classés par nombre de timestamps
décroissant, puis par nombre de likes décroissant, les ex æquo gardant l'ordre de YouTube.
Sans choix manuel, le premier candidat MUST être retenu.

#### Scenario: Classement
- **WHEN** les commentaires ont respectivement 2 timestamps et 5 likes, 3 timestamps et 1 like, 3 timestamps et 50 likes, et 1 timestamp
- **THEN** l'ordre est : 3 timestamps et 50 likes, 3 timestamps et 1 like, 2 timestamps ; le commentaire à 1 timestamp est écarté

### Requirement: Choix manuel d'un commentaire
Un choix manuel N (numéroté à partir de 1 dans la liste classée) SHALL forcer la source
« comment », même si des chapitres ou une description sont disponibles. Un numéro hors de la
liste MUST être refusé avec un message donnant les bornes.

#### Scenario: Choix d'un autre candidat
- **WHEN** la vidéo a des chapitres et trois commentaires candidats, et que le troisième est demandé
- **THEN** la source est « comment », le troisième candidat est retenu et les trois candidats restent listés

#### Scenario: Choix hors limites
- **WHEN** un seul candidat existe et un numéro autre que 1 est demandé
- **THEN** la sélection échoue avec un message « between 1 and 1 »
