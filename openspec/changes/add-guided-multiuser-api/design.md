# Design

## Context

Voir la motivation dans `proposal.md`. Le cœur expose une `Tracklist` validée, avec des temps fractionnaires ; l'interface Typer orchestre directement récupération, sélection, analyse, fichiers et export. `export_library` prépare les pistes avant publication et refuse les cibles existantes, mais ses déplacements successifs ne constituent pas une transaction complète en cas d'échec pendant la publication. La configuration `user-config` concerne la CLI ; aucune interface HTTP ou persistance de comptes n'est définie par le projet.

## Goals / Non-Goals

**Goals:**

- Partager les règles métier et l'orchestration sans analyser les messages console ni casser la CLI.
- Donner à un futur client un contrat structuré, des ressources privées et des opérations longues annulables.
- Garantir la traçabilité du nettoyage et la possibilité de reprendre sans écraser d'autres fichiers.

**Non-Goals:**

- Implémenter le front Vue, un lecteur, la navigation dans les bibliothèques ou la gestion des pistes par l'API.
- Définir un mode automatique sans validation, des paramètres avancés d'affinage ou une progression chiffrée.
- Choisir les certificats et la terminaison HTTPS, reportés au déploiement.

## Decisions

### Interfaces et couche de services

Créer une couche de services d'application appelable par l'API et la CLI, qui réutilise le cœur et les adaptateurs existants ; les contrôleurs HTTP valident et traduisent les données, erreurs et autorisations. FastAPI est l'option envisagée par le PRD ; choisir et verrouiller les dépendances nécessaires lors de l'implémentation. Une enveloppe de la CLI par sous-processus est écartée : sortie console, fichiers YAML et codes de sortie ne sont pas un contrat structuré stable.

Les contrats utilisent des identifiants opaques et des secondes numériques. Les chemins du serveur ne sont jamais acceptés du client ni renvoyés dans les réponses publiques. Les erreurs exposent un code et un message exploitables, sans secrets ni traces internes.

### Contrats HTTP candidats

Les noms restent ajustables avant implémentation ; les effets sont spécifiés dans les six deltas. Toutes les routes sont servies sous le préfixe `/api`, sur la même origine que le futur client.

| Méthode et route | Entrée | Réponse attendue |
|---|---|---|
| `POST /session` | `identifiant`, `mot_de_passe` | Utilisateur connecté et cookie ; 401 générique ou 429 |
| `GET /session` | Cookie | Identité, rôle et échéance de la session |
| `DELETE /session` | Cookie | Déconnexion de la session courante |
| `DELETE /sessions` | Cookie | Déconnexion de toutes les sessions du compte |
| `POST /utilisateurs` ; `GET /utilisateurs` | Identifiant, mot de passe, rôle pour la création | Compte sans mot de passe ; liste réservée à l'administrateur |
| `POST /utilisateurs/{id}/reinitialisation-mot-de-passe` | Nouveau mot de passe | Confirmation et invalidation des sessions du compte |
| `DELETE /utilisateurs/{id}` | Aucune | Opération de suppression asynchrone, suivie par l'administrateur |
| `GET /suppressions/{id}` | Aucune | Statut de suppression visible aux administrateurs actifs, sans accès aux données privées du compte visé |
| `POST /plans` | URL, artiste par défaut facultatif, booléen d'affinage | 202 et identifiant d'opération |
| `GET /plans/{id}` | Aucune | Révision, vidéo, source, pistes, avertissements, informations d'affinage et état d'écoute |
| `PUT /plans/{id}/pistes` | Révision de base et tracklist complète corrigée | Tracklist validée et nouvelle révision, erreur 422 ou conflit 409 avec la version courante ; la dernière version valide reste intacte |
| `POST /plans/{id}/audio` | Aucune | 202 et opération de préparation ou de nouvelle préparation |
| `GET /plans/{id}/audio` | Éventuel en-tête `Range` | Audio privé, réponse partielle 206 pour une plage valide |
| `POST /traitements` | Identifiant et révision du plan, album et format | 202, identifiants du traitement et de l'opération ; 409 si la révision est périmée |
| `GET /operations` ; `GET /operations/{id}` | Aucune | Historique personnel, statut, étape, résultat ou erreur |
| `POST /operations/{id}/annulation` | Aucune | 202 pendant l'arrêt et le nettoyage ; conflit si trop tard |
| `POST /traitements/{id}/relances` | Aucune | 202 et nouveaux identifiants ; refus si le nettoyage n'est pas terminé |
| `GET /traitements/{id}/fichiers` | Aucune | Liste descriptive et état de l'archive, sans téléchargement individuel |
| `GET /traitements/{id}/archive` | Aucune | ZIP privé ou 410 après expiration tant que l'historique existe |
| Changement personnel du mot de passe | Ancien et nouveau mots de passe | Confirmation puis invalidation de toutes les sessions ; route exacte à fixer |

Un identifiant de traitement existe dès l'acceptation, même en cas d'échec. Les données d'un autre compte reçoivent 404 ; une demande administrative interdite reçoit 403. Les opérations ne transmettent pas de pourcentage dans cette itération.

Exemple de corps de demande pour `POST /plans` et de réponse :

```json
{"url": "https://www.youtube.com/watch?v=EXEMPLE", "artiste_par_defaut": "Artiste inconnu", "affinage": true}
```

```json
{"operation_id": "op_123", "statut": "en_attente"}
```

`GET /plans/{id}` expose les pistes sous forme `{numero, debut_secondes, fin_secondes, titre, artiste}`. Les frontières d'origine et propositions d'affinage, leurs méthodes et avertissements sont distincts des bornes courantes ; l'état d'écoute comprend sa disponibilité et, le cas échéant, son expiration ou son erreur. Un échec de l'écoute n'annule pas un plan valide.

Exemple de plan consulté par son propriétaire :

```json
{
  "id": "plan_456",
  "revision": 3,
  "video": {"titre": "Ma compilation", "duree_secondes": 150.0},
  "source": "chapitres",
  "pistes": [
    {"numero": 1, "debut_secondes": 0.0, "fin_secondes": 65.123, "titre": "Premier", "artiste": "A"},
    {"numero": 2, "debut_secondes": 65.123, "fin_secondes": 150.0, "titre": "Second", "artiste": "B"}
  ],
  "frontieres_affinees": [
    {"avant_piste": 2, "origine_secondes": 60.0, "proposition_secondes": 65.123, "methode": "silence", "avertissement": "À vérifier à l'écoute."}
  ],
  "avertissements": [],
  "audio_ecoute": {"statut": "disponible", "expire_le": "2026-12-27T15:52:00Z"}
}
```

Le corps de `PUT /plans/{id}/pistes` contient `revision` (révision de base) et `pistes` avec tous les champs de chaque piste. Après une sauvegarde réussie qui a produit la révision 4, `POST /traitements` peut recevoir :

```json
{"plan_id": "plan_456", "revision": 4, "album": "Ma compilation", "format": "m4a"}
```

```json
{"traitement_id": "trait_123", "operation_id": "op_789", "statut": "en_attente"}
```

Le suivi `GET /operations/op_789` fournit l'identifiant, le type, le statut, l'étape connue, le résultat et l'erreur. Un échec inclut le traitement concerné et l'état de nettoyage, de façon à distinguer un échec relançable d'un nettoyage incomplet :

```json
{
  "id": "op_789", "type": "traitement", "statut": "echouee", "etape": null,
  "traitement_id": "trait_123", "resultat": null,
  "erreur": {"code": "TRAITEMENT_ECHOUE", "message": "Le traitement a échoué."},
  "nettoyage": "termine"
}
```

`GET /traitements/trait_123/fichiers` expose les pistes sous `pistes` avec numéro, nom, titre, artiste et taille à la création, ainsi que l'état et l'expiration de `archive`. Le téléchargement de l'archive renvoie `application/zip` ; l'audio d'écoute prend en charge les plages d'octets. Une erreur de validation renvoie 422 avec le champ et un message ; une ressource d'autrui, 404 ; une archive expirée, 410 ; une connexion bloquée, 429 avec le délai restant ; une révision périmée, 409 avec la version courante.

### Plans, corrections et futur client

Conserver pour chaque plan l'URL, la source, les métadonnées, les bornes initiales et affinées, les avertissements et la dernière tracklist valide. La validation reprend les modèles du cœur : numéros consécutifs, temps finis et ordonnés, pas de chevauchement, espaces libres permis. L'API refuse une modification du nombre ou de l'ordre des pistes et préserve les fractions non modifiées.

Le futur client enregistre automatiquement les modifications valides, signale les saisies non enregistrées et désactive le lancement tant qu'elles sont invalides. Il affiche à la seconde sans arrondir les bornes inchangées ; une frontière intermédiaire modifiée lie fin précédente et début suivant. Il pourra comparer et restaurer l'origine, sélectionner une frontière pour lancer la lecture cinq secondes avant, sans descendre avant zéro, et appliquer la position du lecteur. Si le navigateur refuse la lecture automatique, il l'indique et permet la lecture manuelle. Ces comportements sont des besoins du futur client, pas des tâches d'implémentation Vue de ce changement.

Les conflits entre appareils suivent un verrouillage optimiste : chaque plan porte une révision entière incrémentée à chaque sauvegarde valide. Une sauvegarde ou un lancement fondé sur une révision périmée reçoit 409 avec la version courante, sans rien modifier ni créer ; une sauvegarde invalide ne change pas la révision. La copie utilisée par un traitement est celle de la révision transmise, figée au lancement ; une relance utilise la copie du traitement initial, sans contrôle de révision.

### Opérations, publication et nettoyage

Une file et un exécuteur séparés des requêtes HTTP maintiennent des états `en_attente`, `en_cours`, `annulation_en_cours`, `annulee`, `terminee`, `echouee`, avec étape et erreur. Un seul traitement à la fois est une option initiale cohérente avec le PRD ; les requêtes ne doivent pas bloquer le serveur. L'annulation arrête réellement le travail et ses processus enfants avant le nettoyage.

Préparer les pistes et le ZIP dans des emplacements temporaires privés avant publication. Réserver les destinations et vérifier les conflits sans écrasement ; journaliser les fichiers réellement créés afin de pouvoir les retirer en cas d'échec ou d'annulation. Les fichiers préexistants, d'autres traitements ou d'autres utilisateurs ne doivent jamais être supprimés. Les volumes peuvent différer : ne pas supposer qu'un déplacement de plusieurs fichiers est atomique. Un nettoyage incomplet est persistant et visible ; il interdit les relances conflictuelles et nécessite une reprise ou intervention explicite. Prévoir la récupération après interruption du serveur.

Utiliser des liens physiques sur chaque volume, vérifiés au chargement de
la configuration. Copier d'abord les pistes sur le volume de la bibliothèque,
puis créer chaque lien final sans remplacer de fichier. Ce lien permet aussi
de comparer l'identité de la piste avec sa copie de préparation lors d'une
reprise. Les systèmes de fichiers sans liens physiques sont hors périmètre.

L'archive est une copie figée, même si les pistes sont modifiées extérieurement. L'audio d'écoute est indépendant et n'est pas réutilisé comme source de traitement dans cette itération. Un fichier expiré est inaccessible avant même sa suppression physique ; une suppression échouée est signalée.

### Comptes, sessions et stockage

Proposition de persistance locale transactionnelle pour comptes, plans, instantanés, opérations, échéances et journal de publication ; SQLite est une option adaptée à un premier serveur, à confirmer avec les besoins de déploiement. Les médias restent sur le système de fichiers. Le sous-dossier de bibliothèque porte le nom d'utilisateur, qui doit donc être un nom de dossier sûr et unique sans tenir compte de la casse ; la création d'un compte est refusée si ce dossier existe déjà. Les pistes d'un compte supprimé restent orphelines sur disque, ne sont jamais attribuées à un nouveau compte, et une commande serveur liste les dossiers sans compte pour une gestion manuelle.

Utiliser une bibliothèque reconnue de hachage de mots de passe, sans secrets dans les réponses ni journaux. Les mots de passe sont normalisés en NFKC ; un nouveau mot de passe compte de 24 à 128 caractères après normalisation, sans espace en début ni en fin et sans règle de composition. Les sessions sont invalidées au redémarrage, à la réinitialisation du mot de passe et, toutes, au changement personnel. Le dernier administrateur ne peut pas être supprimé ; un administrateur peut supprimer son propre compte s'il n'est pas le dernier.

Le cookie de session est `HttpOnly` et `SameSite=Strict` ; avec HTTPS, il est aussi `Secure` et préfixé `__Host-`. Toute requête modifiante doit présenter un en-tête `Origin` égal à l'origine du serveur et un jeton anti-CSRF (double cookie lisible par le client, recopié dans un en-tête). Les tentatives échouées sont comptées par adresse ; après cinq échecs, bloquer cinq minutes, puis remettre le compteur à zéro. `X-Forwarded-For` n'est lu que si la connexion provient d'une adresse de `TRUSTED_PROXIES`, liste vide par défaut.

L'accès se fait par le VPN du homelab. Tant que HTTPS n'est pas configuré, le serveur n'écoute en HTTP que sur 127.0.0.1 ou sur l'adresse VPN déclarée, jamais sur toutes les interfaces.

`.env` configure `LIBRARY_ROOT`, `ARCHIVE_ROOT`, `ARCHIVE_TTL_DAYS=7`, `SESSION_TTL_HOURS=168`, `TRUSTED_PROXIES` et l'adresse d'écoute ; une variable d'environnement l'emporte sur `.env`, qui l'emporte sur la valeur par défaut. Vérifier les racines et les valeurs au démarrage, sans modifier `user-config`. L'expiration d'un ZIP est recalculée après redémarrage à partir de sa date de création et de la durée active ; celle de l'écoute est fixée à 24 heures.

### Décisions prises et points reportés

Les décisions 1.1 à 1.4 (transport par VPN, même origine, cookies, protection intersites, proxys de confiance, verrouillage optimiste, règles des mots de passe, dernier administrateur, priorité de configuration, bibliothèques orphelines) sont consignées avec leurs compromis dans `docs/decisions.md` et reprises ci-dessus.

Restent reportés au déploiement : le choix des certificats et de la terminaison HTTPS, qui conditionne l'attribut `Secure` et le préfixe `__Host-` hors développement, et la vérification d'une éventuelle traduction d'adresses par le VPN, qui ferait partager le blocage des connexions entre appareils.

## Risks / Trade-offs

- [Réseau non chiffré] → Accès par VPN ; sans HTTPS, écoute limitée à 127.0.0.1 ou à l'adresse VPN pour qu'aucun client du réseau local hors VPN n'envoie d'identifiants en clair ; ne pas présenter une session seule comme protection du trafic.
- [Publication interrompue ou multi-volume] → Journaliser les cibles propres au traitement, vérifier les conflits et tester la reprise et le nettoyage après redémarrage.
- [Conflit entre appareils ou annulation tardive] → Décider explicitement la concurrence des plans et synchroniser les transitions d'opération et la publication.
- [Espace disque et données expirées] → Stockage distinct, échéances contrôlées avant lecture, nettoyage périodique signalant les erreurs et tests de reprise.
- [Proxy ou adresse partagée] → Limitation par adresse à configurer avec une chaîne de confiance explicite ; documenter le risque de blocage partagé.
- [URL et chemins fournis par un client] → Limiter les entrées aux URL YouTube attendues, vérifier les redirections et isoler les chemins du serveur ; tester les entrées et chemins détournés.
- [Fichiers audio et droits] → Utiliser uniquement des contenus autorisés ; isoler les tests des services réels et ne pas distribuer les médias.

## Migration Plan

1. Conserver les commandes et tests CLI existants ; extraire progressivement les services réutilisés.
2. Introduire persistance, configuration, racines et premier administrateur par commande interactive ; n'exposer l'API qu'en local ou sur l'adresse VPN, conformément à la décision 1.1.
3. Vérifier les scénarios API isolés, l'annulation, la reprise et les accès privés avant ouverture réseau.
4. En cas de retour arrière, arrêter l'API et conserver les bibliothèques existantes ; ne pas supprimer automatiquement les données ni toucher à la CLI.
