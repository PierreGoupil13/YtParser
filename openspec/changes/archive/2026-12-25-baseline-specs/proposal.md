# Proposal

## Why

YtParser est développé jusqu'au Jalon 7 (355 tests), mais OpenSpec ne contient encore aucune
spec. Pour itérer par changes, il faut d'abord une base de référence qui décrit fidèlement le
comportement **réel** du code (arbre de travail actuel, modifications non commitées de
`--refine` comprises), écarts avec le PRD inclus.

## What Changes

- Création de 10 specs de référence décrivant le comportement existant, sans aucune
  modification du code.
- Chaque scénario est rattaché à un test existant ; un comportement non couvert par les tests
  est signalé dans `tasks.md` plutôt qu'inventé.
- Les écarts connus avec le PRD sont décrits tels quels dans les specs (ils ne sont pas
  corrigés ici) et feront l'objet de changes distincts :
  - la tracklist YAML ne contient que `tracks` (ni `source`, ni `album`, ni `album_artist`) ;
  - `auto` n'a ni `--album`, ni repli par silence, ni `--refine` ;
  - les temps recalés peuvent garder un bruit de virgule flottante dans le YAML ;
  - le profil Opus n'a pas été validé à l'écoute (T-5.3), la compatibilité iOS n'est pas
    renseignée.
- Les outils d'exploration (`plotadapter`, `spectrogramadapter`) et la commande `hello` ne
  sont pas spécifiés : ce ne sont pas des fonctionnalités utilisateur.

## Capabilities

### New Capabilities

- `tracklist` : modèle `Track` / `Tracklist`, règles de validation, format YAML (`hh:mm:ss`,
  décimales), commentaires de relecture, aller-retour lecture/écriture.
- `timestamp-parsing` : extraction des couples (temps, libellé) d'un texte brut et séparation
  « Artiste - Titre ».
- `source-selection` : récupération des métadonnées de la vidéo sans téléchargement, choix de
  la source des timestamps (chapitres, description, commentaires), seuil de 2 timestamps,
  classement et choix manuel des commentaires.
- `planning` : commande `plan` ; construction de la tracklist (fins, `Titre N`, artiste par
  défaut), repli par silence, protection contre l'écrasement.
- `boundary-refinement` : recalage des frontières sur les creux d'énergie (`--refine`),
  paramètres, repli spectral expérimental, original conservé et frontières signalées.
- `silence-detection` : énergie RMS en dBFS par fenêtre, détection des silences, points de
  coupe.
- `audio-download` : commande `download` ; flux source selon le format, repli, vérification du
  codec, messages d'erreur `yt-dlp`.
- `audio-cutting` : commande `cut` ; découpe d'un fichier local en copie de flux, noms `NN.ext`,
  contrôles préalables.
- `library-export` : commandes `export` et `auto` ; profils de sortie m4a/mp3/opus, tags,
  règle de l'artiste de l'album, arborescence `Artiste/Album/NN - Titre.ext` compatible Windows.
- `user-config` : fichier de configuration utilisateur, réglages connus, priorité option CLI >
  fichier > défaut.

### Modified Capabilities

Aucune (aucune spec n'existe encore).

## Impact

- Ajout de fichiers sous `openspec/` uniquement ; aucun code, test ni dépendance modifié.
- Après archivage, `openspec/specs/` devient la référence pour les prochains changes.
