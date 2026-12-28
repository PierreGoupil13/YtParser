# Tasks

Chaque vérification consiste à relire la spec en regard des tests cités, à confirmer que chaque
scénario décrit bien le comportement testé (corriger la spec sinon, jamais le code), puis à
lancer la commande indiquée.

## 1. Vérifier les specs par capability

- [x] 1.1 `tracklist` : confronter aux tests `tests/core/test_tracklist.py` et `tests/adapter/yaml/`, puis vérifier que `uv run pytest tests/core/test_tracklist.py tests/adapter/yaml` passe
- [x] 1.2 `timestamp-parsing` : confronter aux tests `tests/core/test_timestamps.py` et `tests/core/test_tracklabel.py`, puis vérifier qu'ils passent
- [x] 1.3 `source-selection` : confronter aux tests `tests/core/test_sources.py` et `tests/adapter/ytdlp/test_ytdlp_adapter.py`, puis vérifier qu'ils passent
- [x] 1.4 `planning` : confronter aux tests `tests/core/test_plan.py` et `tests/test_plan_cli.py` (hors `--refine`), puis vérifier qu'ils passent
- [x] 1.5 `boundary-refinement` : confronter aux tests `tests/core/test_refine.py`, `tests/core/test_spectralchange.py` et aux tests `--refine` de `tests/test_plan_cli.py`, puis vérifier qu'ils passent
- [x] 1.6 `silence-detection` : confronter aux tests `tests/core/test_silence.py`, `test_loudness.py`, `test_signal.py` et `tests/adapter/ffmpeg/test_signal_adapter.py`, puis vérifier qu'ils passent
- [x] 1.7 `audio-download` : confronter aux tests `tests/core/test_download.py` et `tests/test_download_cli.py`, puis vérifier qu'ils passent
- [x] 1.8 `audio-cutting` : confronter aux tests `tests/test_cli.py`, `tests/core/test_cutplan.py` et `tests/adapter/ffmpeg/`, puis vérifier qu'ils passent
- [x] 1.9 `library-export` : confronter aux tests `tests/core/test_profiles.py`, `test_naming.py`, `tests/adapter/test_tags_library.py` et à l'export de `tests/test_format_cli.py`, puis vérifier qu'ils passent
- [x] 1.10 `user-config` : confronter aux tests `tests/core/test_config.py`, `tests/adapter/test_config_adapter.py` et `tests/test_format_cli.py`, puis vérifier qu'ils passent

## 2. Trancher les scénarios sans test

Ces scénarios sont décrits d'après le code, sans test qui les vérifie. Pour chacun, relire le
code cité pour confirmer la spec, puis noter la décision ici : test à ajouter dans un change
ultérieur, ou couverture jugée inutile.

- [x] 2.1 `source-selection` : limite de 200 commentaires « Top » sans réponses (`ytdlpadapter.fetch_video_info`) ; décision notée : comportement déterministe à conserver comme contrainte baseline, test optionnel dans un change futur
- [x] 2.2 `boundary-refinement` : `--refine` sans `--refine-spectral`, et `--refine` sans effet avec le repli par silence (`cli.plan`) ; décision notée : comportement confirmé dans le code ; aucune modification pour ce baseline
- [x] 2.3 `silence-detection` : message quand FFmpeg manque au décodage, fréquence de 16 kHz par défaut (`signaladapter.load_signal`) ; décision notée : les deux comportements sont conservés, avec test FFmpeg manquant à ajouter ultérieurement
- [x] 2.4 `audio-download` : téléchargement sans playlist, ffprobe absent ou fichier illisible dans `download` (`ytdlpadapter`, `cli.download`) ; décision notée : ce sont des garanties baseline ; couvrir les branches ffprobe/fichier dans un change de tests futur
- [x] 2.5 `library-export` : commande `auto` entière, sortie de `export`, deux pistes du même nom, limite de 150 caractères (`cli.auto`, `cli.export`, `libraryadapter`, `naming`) ; décision notée : conserver ces comportements, et traiter notamment les tests `auto` comme lacune avant un change correctif
- [x] 2.6 `user-config` : `--config` sur `export` et `auto` (seul `download` est testé) ; décision notée : la forme CLI existe, mais les deux parcours doivent être testés dans un futur change

## 3. Contrôle d'ensemble

- [x] 3.1 Vérifier que `openspec validate baseline-specs --strict` réussit et que `uv run pytest` passe intégralement sur l'arbre de travail décrit par les specs

## Workflow follow-up

- Committer les modifications en cours de `--refine` (ou confirmer leur conservation) avant d'archiver, pour que la baseline décrive un état publié.
- Archiver le change, puis vérifier avec `openspec list --specs` que les 10 specs existent dans `openspec/specs/`.
- Ajouter la règle de langue (français, structure et `SHALL`/`MUST` en anglais) au `context` de `openspec/config.yaml`.
- Ouvrir les premiers changes d'écart : métadonnées `source`/`album`/`album_artist` dans le YAML, bruit flottant des temps recalés, `auto` complet (`--album`, repli, `--refine`), mise à jour de `.github/copilot-instructions.md`.
