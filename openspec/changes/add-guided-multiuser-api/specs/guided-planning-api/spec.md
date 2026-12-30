# Spec Delta

## Purpose

Permettre à un client authentifié de préparer et corriger durablement une tracklist personnelle avant de lancer un traitement.

## ADDED Requirements

### Requirement: Préparation d'un plan par URL
L'API SHALL accepter une URL YouTube, un artiste par défaut facultatif et un indicateur d'affinage facultatif. Elle MUST répondre par un identifiant d'opération de préparation, sans exiger d'audio local.

#### Scenario: Préparation acceptée
- **WHEN** un utilisateur authentifié soumet une URL valide et demande l'affinage
- **THEN** l'API accepte la demande et renvoie un identifiant permettant de suivre la préparation

### Requirement: Sélection automatique de la source
La préparation SHALL appliquer la priorité chapitres, description puis commentaires et le repli par silence définis par les capacités existantes. L'API MUST signaler la source retenue et tout résultat approximatif.

#### Scenario: Repli par silence
- **WHEN** aucune source horodatée n'est exploitable et que le repli par silence réussit
- **THEN** le plan indique la source silence et avertit que la proposition doit être vérifiée

#### Scenario: Sélection manuelle non exposée
- **WHEN** un client prépare un plan
- **THEN** aucune sélection manuelle de commentaire ou de source n'est requise ni proposée par ce contrat

### Requirement: Affinage facultatif
L'API SHALL permettre d'activer l'affinage avec les paramètres par défaut de la capacité boundary-refinement, sans exposer de réglages avancés ni de mode spectral dans cette itération. Si la source est le silence, elle MUST indiquer que l'affinage n'a pas été appliqué.

#### Scenario: Affinage et silence
- **WHEN** l'affinage est demandé mais que le plan utilise le repli par silence
- **THEN** le résultat conserve la proposition issue du silence et indique que l'affinage n'a pas été appliqué

### Requirement: Résultat structuré du plan
Le plan SHALL exposer son identifiant, le titre et la durée de la vidéo, la source, les pistes, les avertissements et l'état de l'audio d'écoute. Les temps des pistes MUST être exprimés en secondes numériques.

#### Scenario: Consultation d'un plan terminé
- **WHEN** son propriétaire consulte un plan préparé
- **THEN** il reçoit les pistes avec numéro, début, fin, titre et artiste ainsi que les informations de source et les avertissements

### Requirement: Détails des frontières affinées
Pour chaque frontière issue d'un affinage, le plan SHALL exposer la valeur d'origine, la valeur proposée, la méthode et les avertissements, indépendamment de la valeur courante corrigée.

#### Scenario: Frontière modifiée après affinage
- **WHEN** l'utilisateur corrige une frontière préalablement affinée
- **THEN** la valeur courante change et les valeurs d'origine et proposée restent consultables

### Requirement: Sauvegarde des corrections valides
L'API SHALL permettre d'enregistrer et de relire la tracklist corrigée d'un plan. Elle MUST appliquer les règles de validation de la capacité tracklist et refuser une sauvegarde invalide sans remplacer la dernière version valide.

#### Scenario: Chevauchement refusé
- **WHEN** une sauvegarde contient deux pistes qui se chevauchent
- **THEN** l'API renvoie une erreur de validation et la dernière tracklist valide reste inchangée

#### Scenario: Intervalle libre
- **WHEN** une sauvegarde respecte les autres règles et comporte un espace entre deux pistes
- **THEN** l'API accepte cet intervalle conformément à la capacité tracklist

### Requirement: Corrections autorisées
Une sauvegarde SHALL permettre de modifier titres, artistes et bornes, y compris les extrémités, sans ajouter, supprimer ni réordonner les pistes. Elle MUST conserver le nombre et l'ordre des pistes du plan.

#### Scenario: Nombre de pistes modifié
- **WHEN** une sauvegarde contient une piste de plus ou de moins que le plan
- **THEN** l'API refuse cette sauvegarde sans modifier la version enregistrée

### Requirement: Précision préservée
L'API MUST conserver les secondes fractionnaires des bornes non modifiées et les transmettre sans les arrondir. La précision de saisie à la seconde du futur client MUST NOT arrondir silencieusement les autres bornes.

#### Scenario: Modification d'un titre
- **WHEN** une piste commençant à 65,123 secondes reçoit seulement un nouveau titre
- **THEN** son début enregistré reste 65,123 secondes

### Requirement: Révision et conflits
Chaque plan SHALL porter une révision entière, exposée à la consultation et incrémentée à chaque sauvegarde valide. Une sauvegarde MUST transmettre la révision sur laquelle elle s'appuie ; si elle n'est pas la révision courante, l'API MUST répondre 409 avec la version courante sans rien modifier. Une sauvegarde invalide MUST NOT changer la révision.

#### Scenario: Deux appareils
- **WHEN** deux appareils sauvegardent successivement des corrections fondées sur la même révision
- **THEN** la première est acceptée et la seconde reçoit 409 avec la version enregistrée par la première

#### Scenario: Sauvegarde invalide
- **WHEN** une sauvegarde fondée sur la révision courante est refusée pour validation
- **THEN** la révision et la tracklist enregistrées restent inchangées

### Requirement: Plan personnel consultable
Un utilisateur SHALL pouvoir relire et modifier ses plans, y compris pendant un traitement fondé sur une copie antérieure. Un utilisateur différent MUST recevoir une réponse qui ne révèle pas l'existence du plan.

#### Scenario: Accès au plan d'un autre utilisateur
- **WHEN** un utilisateur demande le plan privé d'un autre utilisateur
- **THEN** l'API répond 404 sans révéler son existence
