# Spec Delta

## Purpose

Permettre l'écoute privée et temporaire de l'audio complet lié à un plan, pour vérifier ses frontières avant traitement.

## ADDED Requirements

### Requirement: Préparation automatique de l'écoute
La préparation d'un plan SHALL tenter de préparer une copie temporaire de l'audio complet de l'URL avant de rendre le plan consultable pour correction.

#### Scenario: Audio prêt
- **WHEN** la tracklist et la copie audio sont préparées avec succès
- **THEN** le plan indique que l'audio d'écoute est disponible

### Requirement: Échec non bloquant de l'écoute
Un échec de préparation de l'audio d'écoute MUST laisser le plan valide consultable et modifiable, avec un état indisponible et une erreur explicite. Les fichiers partiels MUST être nettoyés ; un échec de nettoyage MUST être signalé.

#### Scenario: Audio inaccessible
- **WHEN** la tracklist est prête mais que la récupération de l'audio échoue
- **THEN** le plan reste utilisable et indique que l'écoute est indisponible avec le motif de l'échec

### Requirement: Nouvelle préparation de l'écoute
Le propriétaire SHALL pouvoir demander une nouvelle préparation après un échec ou une expiration, sans recréer son plan ni perdre ses corrections. La demande MUST être suivie comme opération et signaler toute erreur de récupération.

#### Scenario: Audio expiré
- **WHEN** le propriétaire demande à nouveau l'audio expiré d'un plan
- **THEN** une opération récupère une nouvelle copie depuis l'URL d'origine sans modifier la tracklist

### Requirement: Lecture et recherche temporelle
Le propriétaire SHALL pouvoir lire l'audio disponible par HTTP avec prise en charge des requêtes partielles afin de permettre les déplacements dans un lecteur. Le contenu d'un autre utilisateur MUST être inaccessible.

#### Scenario: Lecture partielle
- **WHEN** le propriétaire demande une plage d'octets valide de son audio disponible
- **THEN** l'API renvoie cette plage avec une réponse HTTP partielle conforme

#### Scenario: Accès non autorisé
- **WHEN** un autre utilisateur demande l'audio privé d'un plan
- **THEN** l'API répond 404 sans révéler l'existence du plan

### Requirement: Durée de l'audio d'écoute
Chaque copie d'écoute SHALL expirer 24 heures après sa préparation, puis être supprimée. Le plan et ses corrections MUST rester disponibles. La suppression physique en échec MUST être signalée et l'audio expiré MUST rester inaccessible.

#### Scenario: Expiration
- **WHEN** 24 heures se sont écoulées depuis la préparation de la copie
- **THEN** l'audio n'est plus lisible et le plan corrigé reste consultable
