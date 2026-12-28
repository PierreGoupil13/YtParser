# Proposal

## Why

Un futur client Vue doit pouvoir accompagner plusieurs utilisateurs depuis une URL YouTube jusqu'à des pistes corrigées, exportées et récupérables, sans dépendre des sorties texte de la CLI. Une API structurée est nécessaire pour gérer les opérations longues, la confidentialité et la correction humaine.

## What Changes

- Ajouter une API pour préparer un plan, enregistrer automatiquement ses corrections valides et lancer un traitement à partir d'une copie figée.
- Prévoir l'écoute privée d'un audio temporaire, la sélection automatique de la source et l'affinage facultatif.
- Suivre, annuler et relancer les opérations ; nettoyer les productions en cas d'échec ou d'annulation et signaler explicitement tout échec du nettoyage.
- Fournir une bibliothèque individuelle par utilisateur, un ZIP privé temporaire et un historique des opérations.
- Ajouter des comptes administrés, des sessions privées, la limitation des tentatives de connexion et une configuration serveur dédiée.
- Décrire les interactions nécessaires au futur front sans implémenter ce front dans ce changement.

## Capabilities

### New Capabilities

- `guided-planning-api`: préparation privée de plans et correction persistante des tracklists.
- `audio-preview`: préparation, lecture partielle, expiration et nouvelle préparation de l'audio d'écoute.
- `processing-api`: lancement, suivi, annulation et relance des traitements, export personnel et ZIP.
- `user-access`: authentification, sessions et protection contre les tentatives de connexion.
- `user-administration`: création et administration des comptes et suppression de leurs données privées.
- `server-configuration`: configuration serveur des racines et durées, vérification au démarrage et expiration des archives.

### Modified Capabilities

Aucune : les exigences des capacités CLI existantes restent inchangées. L'API réutilise leurs règles métier sans remplacer les commandes.

## Impact

- Nouvelles interfaces HTTP et orchestration partagée avec les adaptateurs et le cœur existants ; les sorties console ne constituent pas le contrat API.
- Persistance des comptes, plans et opérations ; stockage temporaire privé et bibliothèque par utilisateur.
- Nouvelles dépendances à choisir et verrouiller pour le serveur, la persistance et l'authentification ; FFmpeg et yt-dlp restent isolés derrière leurs adaptateurs.
- Les choix HTTPS, certificat et origine du front restent ouverts et bloquent la validation d'un déploiement réseau sécurisé. La gestion des corrections simultanées et les règles de composition des mots de passe restent également à décider.
- Hors périmètre : développement du front Vue, exploration de bibliothèque, suppression des pistes depuis l'API, ajout ou suppression de pistes dans l'éditeur et mode de traitement automatique sans validation.
