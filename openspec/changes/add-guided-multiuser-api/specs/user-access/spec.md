# Spec Delta

## Purpose

Protéger l'accès à l'API par des comptes individuels et des sessions adaptées à plusieurs appareils.

## ADDED Requirements

### Requirement: Connexion par compte
L'API SHALL authentifier un identifiant et un mot de passe puis établir une session par cookie. Une erreur d'identifiant ou de mot de passe MUST avoir une réponse identique et MUST NOT révéler l'existence d'un compte.

#### Scenario: Identifiants incorrects
- **WHEN** la connexion échoue pour un compte inexistant ou un mot de passe incorrect
- **THEN** la réponse ne permet pas de distinguer les deux cas

### Requirement: Session protégée
L'accès aux plans, opérations, audios et archives MUST exiger une session authentifiée et respecter leur propriété. Les mots de passe et les secrets de session MUST NOT être renvoyés dans le corps des réponses ni écrits dans les journaux.

#### Scenario: Accès sans session
- **WHEN** une requête protégée est faite sans session valide
- **THEN** l'API répond 401 et ne renvoie aucune donnée privée

### Requirement: Sessions multiples
Un utilisateur SHALL pouvoir ouvrir des sessions simultanées sur plusieurs appareils. Il SHALL pouvoir fermer sa session courante ou toutes ses sessions, y compris celle de l'appareil courant.

#### Scenario: Déconnexion générale
- **WHEN** l'utilisateur demande la déconnexion de tous ses appareils
- **THEN** toutes ses sessions deviennent invalides, y compris la session courante

### Requirement: Expiration par inactivité
La durée d'inactivité d'une session SHALL être configurable, avec un défaut de 168 heures. Toute requête authentifiée, y compris le suivi automatique, MUST prolonger l'échéance. Aucune durée maximale absolue n'est imposée.

#### Scenario: Suivi automatique
- **WHEN** une session valide effectue une requête authentifiée de suivi
- **THEN** son échéance d'inactivité est prolongée

#### Scenario: Session inactive
- **WHEN** aucune requête authentifiée ne survient pendant la durée configurée
- **THEN** la session expire et les requêtes protégées suivantes sont refusées

### Requirement: Redémarrage et sessions
Au redémarrage du serveur, toutes les sessions MUST être invalidées, sans supprimer les comptes ni l'historique des opérations.

#### Scenario: Session avant redémarrage
- **WHEN** un utilisateur présente après redémarrage un cookie émis avant celui-ci
- **THEN** la session est refusée et l'utilisateur doit se reconnecter

### Requirement: Cookie de session
Le cookie de session MUST être `HttpOnly` et `SameSite=Strict`. Lorsque le serveur est servi en HTTPS, il MUST aussi être `Secure` et porter le préfixe `__Host-`. Le mode HTTP sans `Secure` est réservé à l'écoute locale ou sur l'adresse VPN définie par server-configuration.

#### Scenario: Attributs du cookie
- **WHEN** une connexion réussit
- **THEN** le cookie émis n'est pas lisible par le JavaScript et n'est pas envoyé par un autre site

### Requirement: Protection intersites
Toute requête modifiante (POST, PUT, DELETE) MUST présenter un en-tête `Origin` égal à l'origine du serveur et un jeton anti-CSRF identique au cookie de jeton émis à la connexion ; sinon l'API MUST la refuser avec 403 sans effet. La connexion elle-même MUST vérifier `Origin`.

#### Scenario: Origine étrangère
- **WHEN** une requête modifiante présente une origine différente de celle du serveur
- **THEN** l'API la refuse avec 403 et ne modifie rien

#### Scenario: Jeton absent
- **WHEN** une requête modifiante authentifiée ne transmet pas le jeton anti-CSRF attendu
- **THEN** l'API la refuse avec 403 et ne modifie rien

### Requirement: Adresse du client
L'adresse utilisée pour le blocage des connexions MUST être l'adresse de connexion directe, sauf si celle-ci figure dans la liste des proxys de confiance ; dans ce cas seulement, l'adresse transmise par `X-Forwarded-For` SHALL être utilisée.

#### Scenario: En-tête falsifié
- **WHEN** un client non déclaré comme proxy envoie un `X-Forwarded-For` différent à chaque tentative
- **THEN** ses échecs sont comptés sur son adresse directe et il est bloqué après cinq échecs

### Requirement: Blocage des connexions échouées
Après cinq échecs de connexion depuis une même adresse réseau, l'API MUST bloquer les tentatives de connexion de cette adresse pendant cinq minutes, quels que soient les comptes visés, et indiquer le délai d'attente.

#### Scenario: Cinquième échec
- **WHEN** une adresse enregistre cinq connexions échouées
- **THEN** les tentatives de connexion de cette adresse sont temporairement bloquées pour cinq minutes

### Requirement: Réinitialisation du compteur
Une connexion réussie depuis une adresse ou la fin de son blocage MUST remettre son compteur d'échecs à zéro. Un redémarrage du serveur MUST effacer les blocages en cours.

#### Scenario: Redémarrage pendant un blocage
- **WHEN** le serveur redémarre avant la fin d'un blocage
- **THEN** cette adresse n'est plus bloquée par ce blocage

### Requirement: Modification personnelle du mot de passe
Un utilisateur SHALL pouvoir remplacer son mot de passe en fournissant l'actuel et un nouveau respectant les règles de stockage des mots de passe de user-administration. Le changement réussi MUST invalider toutes ses sessions, y compris la session courante. À la connexion, le mot de passe saisi MUST être normalisé en NFKC avant vérification.

#### Scenario: Mot de passe modifié
- **WHEN** l'utilisateur fournit son mot de passe actuel et un nouveau mot de passe valide
- **THEN** le mot de passe change et tous ses appareils doivent se reconnecter

#### Scenario: Mot de passe actuel incorrect
- **WHEN** l'utilisateur fournit un mot de passe actuel incorrect
- **THEN** le mot de passe enregistré ne change pas
