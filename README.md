# YtParser

Outil Python pour transformer des compilations musicales YouTube en pistes
individuelles, nommées et taguées pour Jellyfin.

**État actuel :** la CLI propose `cut`, `plan`, `download`, `export` et `auto`.
`cut` découpe un fichier audio local selon une tracklist YAML validée, par
copie de flux (sans réencodage). `plan` génère une tracklist éditable depuis
les timestamps YouTube, et `download` récupère le flux audio. `export` et
`auto` découpent, taguent et rangent les pistes en M4A, MP3 ou Opus.
La lecture Opus sur un lecteur de bureau et la compatibilité iOS restent à
vérifier ; les limites connues sont détaillées plus bas.
Le périmètre est défini dans [PRD.md](PRD.md), la progression dans
[TASKS.md](TASKS.md).

## Démarrage rapide (PowerShell)

Prérequis : Git, [uv](https://docs.astral.sh/uv/) et FFmpeg (avec `ffprobe`).
Python 3.12 est choisi pour le développement ; le paquet exige Python 3.12+.
uv peut installer Python et crée l'environnement isolé `.venv`.

```powershell
winget install --id astral-sh.uv --exact --source winget --scope user
winget install --id Gyan.FFmpeg --exact --source winget --scope user
```

Ouvrir un **nouveau terminal** après l'installation pour actualiser le PATH.
Depuis le dossier du projet :

```powershell
uv sync --locked
uv run python --version
uv run yt-dlp --version
ffmpeg -version
ffprobe -version
uv run ytparser hello
uv run ytparser --help
```

Python et les dépendances sont isolés du reste du PC. `yt-dlp` est une
dépendance Python du projet, utilisable aussi comme bibliothèque, pas une
installation globale. Il n'est pas nécessaire d'activer `.venv` pour `uv run`.
Dans VS Code, sélectionner `.venv\Scripts\python.exe` comme interpréteur.

## Découper un fichier audio local

```powershell
uv run ytparser cut tracklist.yaml --audio compilation.mp3 --output pistes
```

- La tracklist suit le format YAML de [PRD.md](PRD.md) (`tracks` : numéro,
  début, fin, titre, artiste ; temps `hh:mm:ss` avec décimales possibles).
- Chaque piste est copiée sans réencodage et garde le format de la source :
  `01.mp3`, `02.mp3`… La commande affiche la correspondance numéro → titre.
- `--output` (`-o`) vaut `output` par défaut ; le dossier est créé au besoin.
- Rien n'est écrasé : si un fichier de destination existe déjà, la commande
  s'arrête avant toute découpe.
- La commande refuse une tracklist qui dépasse la durée du fichier audio
  de plus d'une seconde (tolérance pour les durées arrondies à la seconde).

La copie de flux est rapide et n'ajoute pas de perte, mais ses limites suivent
les trames du codec (environ 26 ms en MP3 à 44,1 kHz). En MP3, le début de
chaque extrait peut aussi perdre quelques dizaines de millisecondes de son
(réservoir de bits ; jusqu'à 67 ms mesurées sur UC1). Les mesures sont dans
la [comparaison UC1](docs/uc1-comparaison.md). Les noms `Artiste/Album/NN - Titre.ext`
et les tags arrivent au Jalon 4.

## Générer une tracklist depuis YouTube

```powershell
uv run ytparser plan "https://www.youtube.com/watch?v=..." --artist "Nom" -o tracklist.yaml
```

- Seules les métadonnées sont lues (pas de téléchargement de la vidéo).
- Source des timestamps, par ordre de fiabilité : chapitres, description,
  puis meilleur commentaire. Il faut au moins 2 timestamps pour qu'une source
  soit retenue.
- Parmi les commentaires (les 200 premiers, triés « Top » par YouTube), les
  candidats sont classés par nombre de timestamps puis par likes. La commande
  les liste ; `--comment N` (`-c`) choisit le N-ième et force cette source.
- Un libellé `Artiste - Titre` est séparé automatiquement. Sinon, l'artiste
  vient de `--artist` (à défaut `Artiste inconnu`) et un titre vide devient
  `Titre N`. La fin de chaque piste est le début de la suivante, la dernière
  finit à la durée de la vidéo.
- Un fichier existant n'est pas écrasé sans `--force`. Le fichier est destiné
  à être relu et corrigé à la main avant `cut`.
- **`--refine`** : télécharge l'audio et déplace chaque timestamp sur le creux
  de volume le plus net et le plus proche (±30 s, réglable par `--refine-radius`),
  vers l'arrivée du morceau suivant
  (`--refine-position 1`, ou 0,5 pour le milieu du creux). Si les timestamps
  sont déjà bons (chapitres fiables), un petit rayon (`--refine-radius 3`) évite de
  sauter sur une pause interne à un morceau ; l'élargir ensuite si besoin. Sans creux, le
  timestamp est conservé (sans commentaire). Chaque frontière déplacée
  reçoit un commentaire `# to check by ear: moved +X.Xs …` dans le YAML de sortie, après
  l'heure `start` de la piste concernée (ignoré par `cut` et `export`). L'original
  reste dans `NAME.original.yaml`.
  `--refine-spectral` ajoute un repli sur le changement spectral (expérimental).
  Justesse sur UC1 (21 frontières mesurées à l'oreille) : écart médian aux vraies frontières
  19,0 s pour les timestamps YouTube, 0,9 s après `--refine` ; 12 frontières sur 21 à ±1 s.
  Quatre frontières dérivent de plus de 80 s côté YouTube et restent hors de portée du rayon.
  Détail : `docs/decisions.md` (Jalon 7, T-7.4) ; voir [guide audio](docs/audio.md) § 9.
- **Repli par silence** : si aucune source ne contient de timestamps, `plan`
  télécharge l'audio (M4A, dossier temporaire) et propose des pistes aux
  silences détectés (seuil −50 dBFS, 1 s minimum, pistes de 20 s au moins,
  titres `Titre N`). Un avertissement s'affiche. Le résultat est approximatif
  et à vérifier. `--comment N` ne déclenche pas ce repli, `auto` non plus.
  Mesure sur UC1 (référence YouTube, 21 frontières) : 3 à 10 retrouvées à
  moins de 10 s, écart typique ~1 s, nombreux faux points ; la méthode
  convient aux compilations avec de vrais silences. Détails et limites :
  [guide audio](docs/audio.md) § 8.

## Télécharger l'audio

```powershell
uv run ytparser download "https://www.youtube.com/watch?v=..." --format m4a -o output
```

- Sur YouTube, l'audio est un flux séparé de la vidéo : seul ce flux est
  téléchargé, sans réencodage. L'extension est celle du flux (`.m4a`, `.webm`).
- `--format` (`-f`) choisit le flux source : `m4a` → AAC, `opus` → Opus (WebM),
  `mp3` → meilleur flux disponible (réencodé plus tard). Sans option, le
  format vient du [fichier de configuration](#formats-de-sortie-et-configuration),
  puis `m4a`. Si le flux souhaité
  n'existe pas, repli sur le meilleur flux et avertissement.
- Le codec réel est lu avec `ffprobe` et affiché.
- Vidéo indisponible ou échec de `yt-dlp` : message clair ; en cas d'échec
  d'extraction, mettre à jour avec `uv lock --upgrade-package yt-dlp`
  puis `uv sync`.

## Formats de sortie et configuration

`export` (fichier local) et `auto` (depuis une URL) produisent des pistes
taguées rangées en `Artiste/Album/NN - Titre.ext`. Le format se choisit avec
`--format` (`-f`) :

```powershell
uv run ytparser export tracklist.yaml --audio compilation.m4a --album "Mon album" --format mp3
uv run ytparser auto "https://www.youtube.com/watch?v=..." --format opus
```

| Format | Découpe | Tags | Source requise |
|---|---|---|---|
| `m4a` (défaut) | copie de flux AAC | atomes MP4 | flux AAC |
| `mp3` | **réencodage** `libmp3lame` (192 kbit/s par défaut) | ID3v2.3 | n'importe quelle source |
| `opus` | remuxage du flux Opus en `.opus` (Ogg), sans réencodage | commentaires Vorbis | flux Opus (WebM) |

Une copie de flux exige le bon codec : `export --format opus` sur un fichier
AAC s'arrête avec un message clair. Pour le MP3, FFmpeg décode une seconde avant
chaque piste puis l'écarte, afin d'éviter la perte de début mesurée au Jalon 1.

**Priorité** : option `--format` > fichier de configuration > `m4a`.
Le fichier YAML est lu dans `%APPDATA%\ytparser\config.yaml` (ou `config.yml`,
sous Windows) ou `~/.config/ytparser/config.yaml`. Il est facultatif.
`--config chemin\vers\config.yaml` (sur `export`, `auto` et `download`) lit un
autre fichier à la place, par exemple un `config.yaml` à la racine d'un projet ;
`--format` l'emporte toujours :

```yaml
format: mp3        # m4a, mp3 ou opus
mp3_bitrate: 256k  # débit du réencodage MP3 (défaut : 192k)
```

Un réglage inconnu ou invalide arrête la commande avec un message qui cite
le fichier. La commande `cut` n'est pas concernée : elle garde le format de
la source.

## Vérification

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Les tests d'initialisation sont locaux et ne téléchargent aucun contenu.
`uv.lock` est versionné pour rendre les installations reproductibles.
Les tests FFmpeg (`tests/adapter/ffmpeg/`) et ceux de la commande `cut`
génèrent un son synthétique dans un dossier temporaire, puis vérifient de
vraies découpes. Ils nécessitent `ffmpeg` (avec l'encodeur `libmp3lame`)
et `ffprobe` dans le PATH. `tests/test_cut_whole_tracklist.py` utilise les
médias locaux UC1, non versionnés : il est ignoré (*skipped*) s'ils manquent.

Le [mémo des commandes de développement](COMMANDES.md) explique les commandes
Python, pytest, Ruff et uv ; il est enrichi au fil du projet.
Le [guide audio](docs/audio.md) explique les échantillons, les trames, la
copie de flux, le réencodage et FFmpeg ; il est enrichi au fil des sujets audio.

## Architecture

- `src/ytparser/core/` : logique pure, sans réseau ni disque, avec tests unitaires.
- `src/ytparser/adapters/` : intégration de yt-dlp, FFmpeg, fichiers et tags.
- `src/ytparser/cli.py` : commandes Typer ; aucune logique métier.
- `tests/` : tests pytest.
- `.github/copilot-instructions.md` : démarrage rapide et règles pour les agents.

Le tagging utilise Mutagen et l'analyse du signal NumPy. FFmpeg et ffprobe
restent des outils externes à installer séparément ; `yt-dlp` est fourni comme
dépendance Python du projet.

## Mise à jour de yt-dlp

YouTube évolue régulièrement. Pour actualiser la dépendance et le verrou :

```powershell
uv lock --upgrade-package yt-dlp
uv sync --locked
uv run yt-dlp --version
uv run pytest
```

Relire puis versionner les changements de `uv.lock`. Ne pas utiliser
`yt-dlp -U` pour cette installation gérée par uv.

## Git sur un PC avec plusieurs comptes

Ce dossier possède son **propre dépôt Git**, indépendant du dépôt parent.
L'identité d'auteur (`user.name`, `user.email`) et les préférences HTTPS
sont configurées **localement** : ne pas modifier la configuration globale
pour travailler sur ce projet.

```powershell
git rev-parse --show-toplevel
git config --show-origin --get user.name
git config --show-origin --get user.email
git config --local --get credential.https://github.com.username
git remote -v
git var GIT_AUTHOR_IDENT
git ls-remote origin
```

L'auteur des commits n'est pas le compte d'authentification. Ici, HTTPS
utilise Git Credential Manager, avec un nom de compte GitHub ciblé et
`credential.https://github.com.useHttpPath=true` dans la configuration locale.
Si une connexion est nécessaire, remplacer `MON_COMPTE` par le compte voulu :

```powershell
git credential-manager github login --username MON_COMPTE --device
```

Vérifier dans le navigateur le compte qui autorise la connexion.
Ne jamais partager de jeton, code de connexion ni fichier d'identifiants.
GitHub CLI possède sa propre session : `gh auth status --hostname github.com`
permet de la vérifier, mais ne prouve pas à lui seul l'accès Git HTTPS.
Un `git ls-remote origin` réussi vérifie cet accès sans publier de fichiers ;
sur un dépôt vide, aucune sortie est normale.

Un agent doit demander l'accord avant chaque commit, push ou changement
de compte/remote. Ne jamais ajouter `.venv`, des secrets ou des fichiers
audio à Git.

## Formats prévus et usage

La v1 vise M4A (défaut), MP3 et Opus, sélectionnables avec `--format` (voir
[Formats de sortie et configuration](#formats-de-sortie-et-configuration)).
`cut` conserve le format du fichier source.

Compatibilité de lecture dans l'appli iOS de Jellyfin (**à renseigner** : test
manuel pas encore fait, aucune compatibilité réelle n'est certifiée). La
lecture Opus sur un lecteur de bureau, critère T-5.3, reste également à vérifier :

| Format | Lecture directe | Transcodage | Remarques |
|---|---|---|---|
| M4A | à tester | à tester | |
| MP3 | à tester | à tester | |
| Opus | à tester | à tester | lecture Opus sur iOS à vérifier |

Utiliser uniquement des contenus pour lesquels le téléchargement et le
traitement sont autorisés, dans le respect des droits et des conditions
applicables. Les fichiers audio produits ne sont pas destinés à être
redistribués et sont exclus de Git.