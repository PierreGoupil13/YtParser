# Spec Delta

## Purpose

Configurer les racines serveur et les durées des ressources temporaires sans modifier la configuration audio de la CLI.

## ADDED Requirements

### Requirement: Configuration des racines
Le serveur SHALL lire dans son fichier `.env` les racines `LIBRARY_ROOT` et `ARCHIVE_ROOT`. Elles MUST être distinctes, exister et être accessibles en écriture au démarrage ; sinon le démarrage MUST échouer avec une erreur explicite.

#### Scenario: Racine de bibliothèque absente
- **WHEN** `LIBRARY_ROOT` désigne un dossier inexistant
- **THEN** le serveur refuse de démarrer et indique le problème

#### Scenario: Racine d'archives absente
- **WHEN** `ARCHIVE_ROOT` désigne un dossier inexistant
- **THEN** le serveur refuse de démarrer et indique le problème

### Requirement: Bibliothèques individuelles
Le serveur SHALL ranger les pistes publiées dans un sous-dossier stable par utilisateur sous `LIBRARY_ROOT`. Le client MUST NOT fournir de chemin arbitraire pour accéder aux fichiers du serveur.

#### Scenario: Deux utilisateurs
- **WHEN** deux utilisateurs exportent des pistes
- **THEN** les sorties sont placées dans deux sous-dossiers personnels distincts

### Requirement: Stockage de l'écoute
Les copies temporaires d'écoute SHALL être stockées dans un sous-dossier dédié de `ARCHIVE_ROOT`, séparément des ZIP.

#### Scenario: Audio et archive
- **WHEN** un plan dispose d'un audio d'écoute et d'un ZIP de résultat
- **THEN** les deux fichiers sont conservés dans les espaces respectifs prévus pour leur type

### Requirement: Durée configurable des ZIP
La durée de validité des ZIP SHALL être réglée par `ARCHIVE_TTL_DAYS` dans le `.env`, en jours entiers strictement positifs, avec sept jours par défaut. Une valeur invalide MUST empêcher le démarrage avec un message explicite.

#### Scenario: Durée invalide
- **WHEN** `ARCHIVE_TTL_DAYS` vaut zéro ou une valeur non entière
- **THEN** le serveur refuse de démarrer et identifie le réglage invalide

### Requirement: Recalcul après redémarrage
Le serveur SHALL lire la configuration au démarrage et recalculer l'expiration de chaque ZIP encore présent à partir de sa date de création et de la durée configurée.

#### Scenario: Durée raccourcie
- **WHEN** la durée configurée diminue et qu'un ZIP déjà présent dépasse la nouvelle durée au redémarrage
- **THEN** ce ZIP devient expiré et ne peut plus être téléchargé

#### Scenario: Durée prolongée
- **WHEN** la durée configurée augmente avant qu'un ZIP encore présent ne soit supprimé
- **THEN** sa nouvelle échéance est calculée avec la durée augmentée au redémarrage

### Requirement: Expiration sans régénération
Un ZIP expiré MUST devenir immédiatement inaccessible et être supprimé ; une erreur de suppression MUST être signalée sans rétablir son accès. Le serveur MUST NOT régénérer le ZIP. Tant que l'historique existe, son téléchargement MUST répondre 410.

#### Scenario: Téléchargement après expiration
- **WHEN** le propriétaire demande un ZIP expiré dont l'opération est encore dans son historique
- **THEN** l'API répond 410 et ne recrée pas l'archive

### Requirement: Configuration de session
La durée d'inactivité SHALL être configurable avec `SESSION_TTL_HOURS` dans le `.env`, en heures strictement positives, avec 168 heures par défaut. Une valeur invalide MUST empêcher le démarrage avec une erreur explicite.

#### Scenario: Durée de session absente
- **WHEN** `SESSION_TTL_HOURS` n'est pas renseigné
- **THEN** l'inactivité maximale d'une session vaut 168 heures

### Requirement: Réglages distincts de la CLI
La configuration serveur MUST rester distincte de la configuration audio utilisateur de la CLI ; les priorités et règles existantes de user-config MUST rester inchangées.

#### Scenario: Configuration serveur et CLI
- **WHEN** les réglages serveur sont définis dans `.env`
- **THEN** ils ne modifient pas les priorités existantes du format audio de la CLI
