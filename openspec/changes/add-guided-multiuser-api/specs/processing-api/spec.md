# Spec Delta

## Purpose

Permettre à chaque utilisateur de traiter un plan validé, suivre ses opérations et récupérer ses résultats privés.

## ADDED Requirements

### Requirement: Lancement d'un traitement
L'API SHALL accepter un plan personnel sauvegardé avec la révision affichée, un album et un format de sortie, valider la demande et créer immédiatement un identifiant de traitement et un identifiant d'opération. Le traitement MUST utiliser une copie figée de la tracklist de cette révision et des paramètres. Une révision périmée MUST être refusée avec 409, sans créer de traitement ni d'opération.

#### Scenario: Correction après lancement
- **WHEN** l'utilisateur lance un traitement puis modifie le plan
- **THEN** le traitement utilise les pistes et paramètres figés au lancement

#### Scenario: Lancement depuis une révision périmée
- **WHEN** l'utilisateur lance un traitement avec une révision qui n'est plus la révision courante du plan
- **THEN** l'API répond 409 et aucun traitement n'est créé

### Requirement: Export personnel sans écrasement
Le traitement SHALL produire les pistes dans la bibliothèque personnelle du propriétaire en appliquant les règles de library-export. Il MUST refuser tout conflit avec un fichier existant sans l'écraser.

#### Scenario: Fichier cible déjà présent
- **WHEN** une piste cible existe déjà dans la bibliothèque personnelle
- **THEN** le traitement échoue sans modifier ce fichier existant

### Requirement: Source distincte de l'écoute
Dans cette itération, le traitement MUST préparer sa propre source audio sans dépendre de la copie temporaire d'écoute du plan.

#### Scenario: Audio d'écoute expiré
- **WHEN** un traitement est lancé après expiration de l'audio d'écoute
- **THEN** il peut préparer sa propre source sans recréer l'audio d'écoute

### Requirement: Suivi privé des opérations
L'API SHALL permettre au propriétaire de lister et consulter ses opérations de préparation et de traitement, avec leur statut, leur étape lorsque connue, leur résultat ou une erreur structurée. Les états MUST inclure attente, exécution, annulation en cours, annulée, terminée et échouée.

#### Scenario: Suivi d'un traitement
- **WHEN** un utilisateur consulte son opération de traitement en cours
- **THEN** il reçoit son statut et l'étape connue, sans pourcentage obligatoire

#### Scenario: Opération d'un autre utilisateur
- **WHEN** un utilisateur consulte une opération privée d'un autre utilisateur
- **THEN** l'API répond 404 sans révéler son existence

### Requirement: Annulation des opérations
Le propriétaire SHALL pouvoir demander l'annulation d'une préparation ou d'un traitement en cours. L'API MUST signaler l'annulation en cours et ne déclarer l'opération annulée qu'après arrêt et nettoyage réussis.

#### Scenario: Traitement annulé
- **WHEN** l'arrêt et le nettoyage du traitement demandé réussissent
- **THEN** le suivi indique que l'opération est annulée et ses fichiers partiels sont supprimés

#### Scenario: Annulation trop tardive
- **WHEN** l'utilisateur demande l'annulation d'une opération déjà terminée
- **THEN** l'API refuse la demande avec un conflit explicite

### Requirement: Nettoyage après échec ou annulation
Un traitement échoué ou annulé MUST supprimer ses pistes, son ZIP et ses fichiers temporaires créés par lui, sans toucher aux fichiers préexistants ou d'autres traitements. Un nettoyage incomplet MUST être signalé et empêcher toute relance susceptible de provoquer un conflit.

#### Scenario: Échec de création du ZIP
- **WHEN** les pistes ont été préparées mais que la création du ZIP échoue
- **THEN** le traitement échoue et les fichiers créés par ce traitement sont nettoyés

#### Scenario: Nettoyage impossible
- **WHEN** un fichier créé par le traitement ne peut pas être supprimé
- **THEN** l'erreur identifie le nettoyage incomplet et une relance conflictuelle est refusée

### Requirement: Relance d'un traitement échoué
Le propriétaire SHALL pouvoir relancer un traitement échoué dont le nettoyage est terminé. La relance MUST créer un nouveau traitement avec l'URL, les paramètres et la tracklist figés du traitement initial ; l'échec initial reste dans l'historique.

#### Scenario: Plan modifié depuis l'échec
- **WHEN** l'utilisateur modifie son plan après l'échec puis relance le traitement initial
- **THEN** le nouveau traitement utilise la copie initiale et possède un nouvel identifiant

### Requirement: Consultation du résultat
Après réussite, le propriétaire SHALL pouvoir consulter la liste des pistes produites et l'état de son archive sans divulguer les chemins absolus du serveur.

#### Scenario: Résultat disponible
- **WHEN** le propriétaire consulte un traitement terminé
- **THEN** l'API expose les informations des pistes et l'état du ZIP sans exposer de chemin absolu

### Requirement: Téléchargement du ZIP
Le propriétaire SHALL pouvoir télécharger un ZIP contenant les pistes produites. L'archive MUST rester une copie figée jusqu'à son expiration, même si les pistes de la bibliothèque sont modifiées ou supprimées extérieurement.

#### Scenario: Piste supprimée extérieurement
- **WHEN** une piste de la bibliothèque est supprimée après la création du ZIP encore valide
- **THEN** le ZIP reste téléchargeable et son contenu demeure inchangé

### Requirement: Historique conservé
Les opérations et résultats SHALL rester consultables par leur propriétaire jusqu'à la suppression de son compte, indépendamment de l'expiration du ZIP.

#### Scenario: Archive expirée
- **WHEN** le ZIP d'un traitement a expiré mais que le compte existe encore
- **THEN** l'utilisateur peut consulter le résultat et l'API indique que le ZIP a expiré

### Requirement: Périmètre des résultats
L'API de cette itération MUST limiter la consultation des pistes aux résultats des traitements du propriétaire et MUST NOT proposer la suppression des pistes de bibliothèque ni leur téléchargement individuel.

#### Scenario: Téléchargement du résultat
- **WHEN** le propriétaire souhaite récupérer les pistes d'un traitement
- **THEN** l'API propose l'archive ZIP plutôt qu'un téléchargement individuel
