# Spec Delta

## Purpose

Permettre à un administrateur de gérer des comptes individuels tout en protégeant les données privées de leurs propriétaires.

## ADDED Requirements

### Requirement: Initialisation du premier administrateur
Le premier compte administrateur SHALL être créé par une commande interactive exécutée sur le serveur, sans inscrire le mot de passe dans le fichier de configuration.

#### Scenario: Initialisation
- **WHEN** la commande d'initialisation crée le premier administrateur
- **THEN** le mot de passe est demandé de façon interactive et n'est pas enregistré en clair dans le fichier de configuration

### Requirement: Création et liste des comptes
Un administrateur SHALL pouvoir créer et lister les comptes au moyen de l'API. Les inscriptions libres MUST NOT être proposées et les mots de passe MUST NOT apparaître dans les réponses.

#### Scenario: Création interdite à un utilisateur
- **WHEN** un utilisateur sans rôle administrateur demande la création d'un compte
- **THEN** l'API refuse l'opération avec 403

#### Scenario: Identifiant déjà utilisé
- **WHEN** un administrateur crée un compte avec un identifiant déjà utilisé
- **THEN** l'API refuse la création avec une erreur explicite

### Requirement: Stockage des mots de passe
Les mots de passe MUST être stockés sous forme de hachages adaptés aux mots de passe et MUST NOT être stockés en clair. Tout nouveau mot de passe MUST contenir au moins 24 caractères.

#### Scenario: Mot de passe trop court
- **WHEN** un administrateur crée un compte avec un mot de passe de moins de 24 caractères
- **THEN** l'API refuse la création et indique la règle de longueur

### Requirement: Réinitialisation par l'administrateur
Un administrateur SHALL pouvoir définir directement un nouveau mot de passe définitif pour un compte. Une réinitialisation réussie MUST invalider toutes les sessions de ce compte.

#### Scenario: Réinitialisation réussie
- **WHEN** un administrateur définit un nouveau mot de passe valide pour un utilisateur connecté sur deux appareils
- **THEN** les deux sessions sont invalidées et le nouveau mot de passe permet la connexion

### Requirement: Confidentialité des données personnelles
Le rôle administrateur MUST NOT donner automatiquement accès aux plans, opérations, audios ou archives privés des autres utilisateurs.

#### Scenario: Consultation d'une opération privée
- **WHEN** un administrateur consulte l'identifiant d'une opération appartenant à un autre compte
- **THEN** l'API répond 404 sans révéler son existence

### Requirement: Suppression d'un compte
Un administrateur SHALL pouvoir demander la suppression définitive d'un compte. L'API MUST annuler et nettoyer ses opérations en cours, supprimer ses plans, son historique et ses fichiers temporaires privés, puis confirmer la suppression.

#### Scenario: Suppression avec traitement en cours
- **WHEN** un administrateur supprime un compte ayant un traitement en cours
- **THEN** le traitement est annulé et nettoyé avant confirmation de la suppression du compte et de ses données privées

#### Scenario: Échec de l'annulation ou du nettoyage
- **WHEN** l'annulation ou le nettoyage requis échoue pendant une suppression
- **THEN** l'API signale explicitement l'échec et ne confirme pas une suppression complète

### Requirement: Conservation des pistes exportées
La suppression d'un compte MUST conserver les pistes déjà publiées dans sa bibliothèque personnelle, même si les ZIP et autres fichiers temporaires privés sont supprimés.

#### Scenario: Compte avec pistes publiées
- **WHEN** un compte possédant des pistes publiées est supprimé
- **THEN** les pistes restent sur le serveur et les ZIP privés du compte sont supprimés

### Requirement: Périmètre administratif
Cette itération MUST NOT exposer l'inscription libre, la modification de rôle ni la désactivation ou réactivation d'un compte.

#### Scenario: Fonctionnalités prévues
- **WHEN** un administrateur gère les comptes
- **THEN** les opérations prévues sont la liste, la création, la réinitialisation de mot de passe et la suppression définitive
