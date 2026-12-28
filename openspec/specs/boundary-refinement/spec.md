# boundary-refinement Specification

## Purpose
Recaler les frontières approximatives d'une tracklist (timestamps YouTube) sur les vraies
transitions de l'audio, en gardant l'original et en signalant les déplacements à vérifier
(option `--refine` de `plan`).

## Requirements
### Requirement: Recherche d'un creux d'énergie autour d'une frontière
Pour chaque frontière, le système SHALL chercher, à plus ou moins un rayon (30 s par défaut)
du timestamp, les creux d'énergie descendant d'au moins 12 dB sous le niveau médian de la zone
et suivis d'un retour du son. Un creux s'étend de la chute du son à son retour.

#### Scenario: Timestamp en avance
- **WHEN** l'audio a un creux de 100 à 106 s et le timestamp vaut 95 s
- **THEN** la frontière est déplacée vers 106 s avec la méthode « silence »

#### Scenario: Timestamp en retard
- **WHEN** l'audio a un creux de 100 à 106 s et le timestamp vaut 110 s
- **THEN** la frontière est déplacée vers 106 s

#### Scenario: Creux lointain dans le rayon par défaut
- **WHEN** le timestamp vaut 81 s, soit 25 s avant le creux
- **THEN** la frontière est déplacée vers 106 s

#### Scenario: Fondu lent
- **WHEN** le son décroît de -20 à -80 dBFS sur 10 s à partir de 50 s, reste bas 4 s, puis revient, avec un rayon de 12 s autour de 62 s
- **THEN** la frontière est placée au retour du son, vers 64 s

### Requirement: Choix entre plusieurs creux
Entre plusieurs creux, le système SHALL retenir celui de meilleur score : sa profondeur en dB
moins 0,5 dB par seconde de distance entre la coupe et le timestamp. Un creux lointain ne
l'emporte que s'il est nettement plus profond.

#### Scenario: Un creux proche bat un creux un peu plus profond et lointain
- **WHEN** un creux à -50 dBFS commence à 100 s, un autre à -60 dBFS à 125 s, et le timestamp vaut 98 s
- **THEN** la frontière est placée vers 103 s

#### Scenario: Un creux bien plus profond l'emporte
- **WHEN** un creux léger à -35 dBFS commence à 100 s, un creux franc à -90 dBFS à 120 s, et le timestamp vaut 98 s
- **THEN** la frontière est placée vers 123 s

### Requirement: Position de la coupe dans le creux
La coupe MUST être placée à `début du creux + position × (retour du son − début du creux)`,
la position allant de 0 (fin du morceau précédent) à 1 (arrivée du suivant, par défaut). Une
position hors de [0, 1] MUST être refusée.

#### Scenario: Positions 0 et 0,5
- **WHEN** le creux va de 100 à 106 s et la position vaut 0 puis 0,5
- **THEN** la coupe est vers 100 s puis vers 103 s

#### Scenario: Position invalide
- **WHEN** la position vaut 1,5
- **THEN** le recalage échoue avec un message « between 0 and 1 »

### Requirement: Replis sans creux
Sans creux exploitable, le système SHALL prendre le candidat de changement spectral le plus
proche dans le rayon (méthode « spectral »), si des candidats sont fournis, sinon garder le
timestamp (méthode « unchanged »).

#### Scenario: Repli spectral
- **WHEN** le son est constant et les candidats spectraux sont 60, 105 et 180 s autour de 100 s
- **THEN** la frontière vaut 105 s avec la méthode « spectral »

#### Scenario: Aucun candidat
- **WHEN** le son est constant et le seul candidat est hors du rayon
- **THEN** la frontière reste à 100 s avec la méthode « unchanged »

### Requirement: Recalage d'une tracklist
Le système SHALL recaler chaque frontière entre deux pistes, sans toucher au début de la
première piste ni à la fin de la dernière. Un déplacement qui laisserait une piste de moins
d'une seconde MUST être ignoré. Un trou laissé à la main entre deux pistes MUST être conservé.

#### Scenario: Pistes contiguës déplacées ensemble
- **WHEN** la piste 1 va de 0 à 95 s, la piste 2 de 95 à 200 s, et un creux finit à 106 s
- **THEN** la fin de la piste 1 et le début de la piste 2 valent environ 106 s, les extrémités 0 et 200 s ne bougent pas, et le décalage vaut environ +11 s

#### Scenario: Déplacement qui casserait l'ordre
- **WHEN** la piste 1 commence à 105,5 s et l'arrivée détectée est à 106 s
- **THEN** la frontière reste inchangée

#### Scenario: Trou conservé
- **WHEN** la piste 1 finit à 90 s et la piste 2 commence à 95 s
- **THEN** la piste 1 finit toujours à 90 s

### Requirement: Option --refine de plan
Avec `--refine`, `plan` SHALL télécharger l'audio, écrire la tracklist non recalée dans
`NOM.original.yaml`, recaler les frontières et afficher pour chacune l'ancien temps, le
nouveau, le décalage et la méthode. `--refine-radius` (au moins 0,5 s) et `--refine-position`
règlent le recalage.

#### Scenario: Recalage et original conservé
- **WHEN** des chapitres placent la piste 2 à 56 s et l'audio a un silence de 60 à 66 s
- **THEN** la piste 2 commence vers 66 s, `tracklist.original.yaml` garde 56 s, et la sortie contient « track 2: 56.0s -> »

#### Scenario: Rayon réduit
- **WHEN** la même vidéo est planifiée avec `--refine-radius 3`
- **THEN** la piste 2 reste à 56 s et la sortie contient « track 2: 56.0s -> 56.0s (+0.0s, unchanged) »

### Requirement: Signalement des frontières déplacées
Chaque frontière déplacée MUST recevoir, dans le YAML de sortie, le commentaire « to check by
ear: moved ±X.Xs from the original timestamp » sur la ligne `start` de la piste concernée, et
la sortie MUST indiquer le nombre de frontières ainsi marquées.

#### Scenario: Frontière marquée
- **WHEN** une seule frontière est déplacée
- **THEN** une seule ligne du YAML porte « to check by ear: moved + » et la sortie contient « 1 boundaries marked »

#### Scenario: Frontière non déplacée
- **WHEN** une frontière garde son temps d'origine
- **THEN** aucun commentaire n'est ajouté pour elle

### Requirement: Recalage spectral expérimental
Avec `--refine-spectral`, `plan --refine` SHALL calculer des candidats de changement spectral
et les utiliser comme repli quand aucun creux n'est trouvé. Sans cette option, aucun candidat
spectral n'est utilisé.

#### Scenario: Option absente
- **WHEN** `plan --refine` est lancé sans `--refine-spectral` sur un audio sans creux
- **THEN** les frontières restent inchangées

### Requirement: Candidats de changement spectral
Le système SHALL comparer le spectre moyen sur 3 s avant et après chaque instant, puis proposer
comme candidats les pics nets de cette courbe : chacun MUST être le maximum à ±8 s et dépasser
la médiane + 4 fois l'écart absolu médian. Un signal trop court pour la fenêtre MUST être refusé.

#### Scenario: Transition sans variation d'énergie
- **WHEN** une note à 500 Hz de 20 s est suivie d'une note à 2 000 Hz de même amplitude
- **THEN** le niveau varie de moins de 0,5 dB, et un seul candidat est proposé, vers 20 s

#### Scenario: Signal stable
- **WHEN** une seule note est tenue pendant 40 s
- **THEN** aucun candidat n'est proposé

#### Scenario: Fondu enchaîné
- **WHEN** une note passe à une autre par un fondu de 15 à 25 s
- **THEN** deux candidats sont proposés, vers 15 s et 25 s, encadrant le milieu du fondu

#### Scenario: Pics trop proches
- **WHEN** des pics existent à 10, 12 et 25 s avec un écart minimal de 5 s
- **THEN** seuls 12 s (le plus fort des deux voisins) et 25 s sont retenus

#### Scenario: Signal trop court
- **WHEN** le signal dure 2 s et la fenêtre de comparaison 3 s, ou que la fenêtre est nulle
- **THEN** le calcul est refusé

### Requirement: Recalage limité aux sources horodatées
Le recalage MUST s'appliquer seulement quand la tracklist vient de timestamps. Si `plan`
utilise le repli par silence, `--refine` n'a aucun effet et aucun fichier original n'est écrit.

#### Scenario: Repli par silence avec --refine
- **WHEN** `plan --refine` est lancé sur une vidéo sans timestamps
- **THEN** la tracklist vient des silences, aucun recalage n'est affiché et `NOM.original.yaml` n'est pas écrit
