# silence-detection Specification

## Purpose
Mesurer l'énergie d'un fichier audio dans le temps et y repérer les silences, pour proposer des
points de coupe quand aucun timestamp n'existe et pour servir de base au recalage.

## Requirements
### Requirement: Décodage en signal mono
Le système SHALL décoder un fichier audio en signal mono PCM 16 bits, rééchantillonné à
16 kHz par défaut, normalisé dans [-1, 1]. Le nombre d'échantillons MUST correspondre à la
durée du fichier. FFmpeg absent MUST produire un message demandant de l'installer.

#### Scenario: Fichier stéréo
- **WHEN** un MP3 stéréo de 3 s à 44,1 kHz est décodé à 8 ou 16 kHz
- **THEN** le signal est mono, à la fréquence demandée, dure environ 3 s, et ses valeurs sont non nulles et dans [-1, 1]

#### Scenario: Normalisation PCM
- **WHEN** les échantillons 16 bits 0, 16 384, -16 384 et -32 768 sont convertis
- **THEN** ils valent 0, 0,5, -0,5 et -1

#### Scenario: Données invalides
- **WHEN** les données PCM ont un nombre impair d'octets, ou le signal n'est pas mono
- **THEN** la conversion est refusée

### Requirement: Énergie RMS en dBFS
Le système SHALL calculer le niveau RMS de fenêtres consécutives sans recouvrement (50 ms par
défaut), en dBFS, chaque fenêtre datée par son début. Un silence numérique MUST valoir
-120 dBFS ; une fenêtre finale incomplète MUST être ignorée.

#### Scenario: Références de niveau
- **WHEN** on mesure un sinus pleine échelle, puis deux sinus d'amplitudes 0,8 et 0,4
- **THEN** le premier vaut environ -3 dBFS et l'écart entre les deux autres vaut environ 6 dB

#### Scenario: Silence numérique
- **WHEN** le signal ne contient que des zéros
- **THEN** toutes les fenêtres valent -120 dBFS

#### Scenario: Fenêtres et temps
- **WHEN** un signal de 2 s (1 s de son puis 1 s de silence) est mesuré par fenêtres de 0,5 s
- **THEN** on obtient 4 fenêtres datées 0, 0,5, 1 et 1,5 s, la dernière à -120 dBFS

#### Scenario: Fenêtre trop courte
- **WHEN** la fenêtre est plus courte qu'un échantillon
- **THEN** la mesure est refusée

### Requirement: Détection des silences
Le système SHALL renvoyer les plages où le niveau reste strictement sous un seuil (-50 dBFS par
défaut) pendant au moins une durée minimale (1 s par défaut), silences en début et en fin de
fichier compris. Une durée minimale négative MUST être refusée.

#### Scenario: Silence entre deux sons
- **WHEN** le signal enchaîne 2 s de son, 2 s de silence et 2 s de son
- **THEN** un silence de 2 à 4 s est détecté

#### Scenario: Creux trop court
- **WHEN** un creux dure 1 s et la durée minimale vaut 1,5 s
- **THEN** aucun silence n'est détecté ; avec une durée minimale d'1 s, il est détecté

#### Scenario: Seuil strict
- **WHEN** deux creux sont à -45 et -80 dBFS et le seuil vaut -45 dBFS
- **THEN** seul le creux à -80 dBFS est détecté

#### Scenario: Silences aux extrémités
- **WHEN** le fichier commence et finit par un silence d'1 s
- **THEN** les deux silences sont détectés

#### Scenario: Aucun ou que du silence
- **WHEN** le niveau reste au-dessus du seuil, puis dans un autre cas reste en dessous
- **THEN** aucun silence n'est détecté, puis un seul silence couvre tout le fichier

### Requirement: Points de coupe
Le point de coupe proposé pour chaque silence MUST être son milieu.

#### Scenario: Milieu du silence
- **WHEN** un silence va de 2 à 4 s
- **THEN** le point de coupe vaut 3 s
