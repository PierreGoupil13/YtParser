# Tasks

## 1. Décisions préalables

- [ ] 1.1 Faire choisir le transport réseau, les certificats, les origines, les cookies, la protection intersites et le proxy de confiance ; consigner la décision et vérifier qu'elle permet de protéger les identifiants avant toute exposition réseau.
- [ ] 1.2 Faire choisir le comportement des modifications simultanées d'un plan et du lancement depuis une version périmée ; consigner les cas attendus avant d'implémenter la concurrence.
- [ ] 1.3 Faire préciser les éventuelles règles de composition des mots de passe au-delà des 24 caractères ; consigner les règles ou leur absence avant d'implémenter la validation définitive.
- [ ] 1.4 Faire préciser la suppression du dernier administrateur, la priorité `.env`/environnement et le devenir opérationnel des bibliothèques orphelines ; vérifier que les décisions ne contredisent pas les specs.

## 2. Socle et configuration

- [ ] 2.1 Choisir les dépendances serveur, persistance et hachage, les ajouter avec uv et vérifier la cohérence du manifeste et du verrou.
- [ ] 2.2 Créer la configuration serveur distincte de `user-config` et tester les racines absentes, non accessibles, identiques et les durées invalides.
- [ ] 2.3 Gérer `ARCHIVE_TTL_DAYS=7` et `SESSION_TTL_HOURS=168` par défaut, puis tester le chargement, le redémarrage et la priorité décidée en 1.4.
- [ ] 2.4 Documenter un exemple de `.env` sans secret et les prérequis serveur ; vérifier les valeurs et erreurs avec des répertoires temporaires.
- [ ] 2.5 Créer la persistance des comptes, plans, instantanés et opérations avec des identifiants stables ; tester la conservation après redémarrage sans données personnelles de test réelles.

## 3. Services métier partagés

- [ ] 3.1 Extraire les étapes de préparation utilisables par l'API sans dépendance aux sorties Typer ; vérifier les tests existants de sélection de source, de repli et d'affinage.
- [ ] 3.2 Exposer des résultats structurés de source, avertissements et frontières d'origine/affinées ; tester leur conservation après correction.
- [ ] 3.3 Extraire le service de traitement et ses paramètres sans casser les adaptateurs existants ; vérifier les tests CLI et les règles de profils et d'export concernées.

## 4. Comptes et authentification

- [ ] 4.1 Créer la commande interactive d'initialisation du premier administrateur ; tester les entrées masquées et l'absence de mot de passe dans la configuration et les journaux.
- [ ] 4.2 Implémenter les comptes et le stockage par hachage adapté après décision 1.3 ; tester le minimum de 24 caractères, les doublons et l'absence de secret dans les réponses.
- [ ] 4.3 Implémenter la création et la liste réservées aux administrateurs ; tester les réponses 403 et l'interdiction d'inscription libre.
- [ ] 4.4 Implémenter connexion, consultation de session et déconnexion courante ou globale ; tester plusieurs appareils, 401 générique et invalidation au redémarrage.
- [ ] 4.5 Implémenter l'expiration glissante configurable ; tester que chaque requête authentifiée, y compris le suivi automatique, prolonge la session et que l'inactivité l'expire.
- [ ] 4.6 Implémenter le blocage par adresse après cinq échecs pendant cinq minutes ; tester remise à zéro après succès ou expiration et effacement au redémarrage.
- [ ] 4.7 Implémenter le changement personnel et la réinitialisation administrative des mots de passe ; tester la vérification de l'ancien mot de passe et l'invalidation de toutes les sessions concernées.
- [ ] 4.8 Appliquer la décision 1.1 aux cookies, origines, protection intersites et adresses de proxy ; tester les accès refusés et documenter les conditions de déploiement sécurisé.

## 5. Plans et corrections

- [ ] 5.1 Implémenter la demande asynchrone depuis une URL YouTube et ses erreurs structurées ; tester validation, adresses et redirections non autorisées, source automatique et repli par silence sans réseau réel.
- [ ] 5.2 Exposer les détails d'un plan personnel et refuser l'accès d'un autre compte avec 404 ; tester métadonnées, avertissements et affinage demandé ou ignoré.
- [ ] 5.3 Sauvegarder les tracklists corrigées valides et refuser chevauchement, numérotation invalide ou changement du nombre de pistes ; tester que la dernière version valide subsiste.
- [ ] 5.4 Préserver les temps fractionnaires inchangés et les informations d'origine ; tester modification de titre, correction d'une frontière et restauration proposée.
- [ ] 5.5 Appliquer la décision 1.2 aux sauvegardes et au lancement concurrent ; vérifier les scénarios sur deux clients et documenter le contrat retenu.
- [ ] 5.6 Documenter les données nécessaires au futur client pour la sauvegarde automatique, les frontières liées, la lecture cinq secondes avant et la saisie à la seconde ; vérifier les exemples de requêtes et réponses.

## 6. Audio d'écoute

- [ ] 6.1 Préparer automatiquement l'audio d'écoute privé lors de la préparation du plan ; tester la réussite et l'échec non bloquant avec fichiers temporaires nettoyés.
- [ ] 6.2 Ajouter la lecture privée et les requêtes HTTP partielles ; tester les plages valides et invalides, l'accès d'un autre utilisateur et la reprise de lecture.
- [ ] 6.3 Ajouter les nouvelles préparations après échec ou expiration ; tester les opérations associées sans modifier les corrections enregistrées.
- [ ] 6.4 Expirer l'audio après 24 heures sous `ARCHIVE_ROOT` ; tester le refus de lecture, la conservation du plan et le signalement d'un nettoyage impossible.
- [ ] 6.5 Documenter les états d'écoute, les erreurs et le contrat de lecture partielle ; vérifier les exemples contre les réponses des tests API.

## 7. Opérations et traitements

- [ ] 7.1 Implémenter la file et le suivi privé avec identifiants dès l'acceptation et états sans pourcentage ; tester la consultation et les 404 intercomptes.
- [ ] 7.2 Figer plan, URL et paramètres au lancement et utiliser une source audio distincte de l'écoute ; tester une modification du plan après lancement.
- [ ] 7.3 Implémenter l'annulation des préparations et traitements, y compris les processus enfants ; tester les transitions et le refus d'une annulation trop tardive.
- [ ] 7.4 Préparer et publier les pistes sans écrasement dans la bibliothèque personnelle ; tester les conflits, la séparation entre utilisateurs et les fichiers préexistants.
- [ ] 7.5 Construire le ZIP privé et nettoyer les fichiers du seul traitement en échec ou annulé ; injecter des échecs de découpe, de ZIP et de publication et vérifier les fichiers restants.
- [ ] 7.6 Journaliser les fichiers publiés et récupérer les travaux interrompus ; tester une interruption pendant une publication multivolume et préserver les fichiers étrangers.
- [ ] 7.7 Signaler un nettoyage incomplet et bloquer une relance conflictuelle ; tester l'échec de suppression et sa résolution.
- [ ] 7.8 Relancer un traitement échoué nettoyé avec sa copie figée et de nouveaux identifiants ; tester la conservation de l'échec initial et les corrections ultérieures du plan.
- [ ] 7.9 Documenter états, annulation, erreurs, relance et limites de nettoyage ; vérifier les exemples d'API sur des tests reproductibles.

## 8. Résultats, expiration et suppression de comptes

- [ ] 8.1 Exposer la liste descriptive des pistes du résultat et le téléchargement ZIP privé sans chemin absolu ; tester 404 intercompte et copie ZIP figée après modification externe.
- [ ] 8.2 Expirer les ZIP selon leur date de création et la durée active ; tester le statut 410, le non-renouvellement et l'historique conservé.
- [ ] 8.3 Recalculer les expirations au redémarrage après changement de durée et signaler les erreurs de suppression ; tester raccourcissement, prolongation et fichier déjà supprimé.
- [ ] 8.4 Implémenter la suppression administrative asynchrone après décision 1.4 ; tester annulation des opérations, suppression des données privées et conservation des pistes publiées.
- [ ] 8.5 Tester l'échec d'annulation ou de nettoyage pendant la suppression d'un compte et vérifier qu'aucune suppression complète n'est confirmée.
- [ ] 8.6 Documenter les bibliothèques personnelles, les archives, leur expiration et les conséquences de la suppression d'un compte ; vérifier les exemples sans exposer de chemins propres à une machine.

## 9. Intégration

- [ ] 9.1 Tester de bout en bout avec dépendances externes simulées : connexion, préparation, correction, écoute partielle, traitement, ZIP et isolation de deux utilisateurs.
- [ ] 9.2 Exécuter les tests ciblés puis `uv run pytest`, `uv run ruff check .` et `uv run ruff format --check .` ; signaler toute vérification impossible.
- [ ] 9.3 Vérifier les contrats et la protection du transport retenu en 1.1 avant toute ouverture réseau ; documenter les risques et les conditions non vérifiées.
