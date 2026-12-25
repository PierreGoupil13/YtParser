# Mémo des commandes de développement

Ce document est un aide-mémoire à enrichir au fil du projet.
Les commandes ci-dessous s'exécutent dans **PowerShell, depuis la racine
du projet**. Les chemins de fichiers sont à adapter à la tâche en cours.

## Environnement Python

### Activer l'environnement virtuel

```powershell
.\.venv\Scripts\Activate.ps1
```

Le préfixe `(.venv)` apparaît dans le terminal. Pour désactiver l'environnement :

```powershell
deactivate
```

L'activation est facultative avec `uv run` : uv utilise directement
l'environnement du projet.

## Exécuter du Python

### Ouvrir une console interactive

```powershell
uv run python
```

Permet d'essayer des expressions et des imports. Pour quitter la console,
saisir `exit()`.

### Exécuter un module du projet

```powershell
uv run python -m ytparser.core.yamlwriter
```

`-m` exécute le module indiqué, notamment son éventuel bloc
`if __name__ == "__main__":`. Le nom du module ne contient ni `src` ni `.py`.

## Tests avec pytest

### Exécuter tous les tests

```powershell
uv run pytest
```

### Exécuter un fichier ou plusieurs fichiers ciblés

```powershell
uv run pytest tests\adapter\yaml\test_yaml_round_trip.py
uv run pytest tests\adapter\yaml\test_yaml_invalid_times.py tests\adapter\yaml\test_yaml_round_trip.py
```

Privilégier les tests ciblés pendant le développement, puis vérifier la suite
complète avant de terminer une tâche.

### Afficher les mesures imprimées par un test

```powershell
uv run pytest tests\adapter\ffmpeg\test_ffmpeg_precision.py -s -v
```

`-s` laisse passer les `print` des tests (pytest les masque par défaut) ;
`-v` affiche le nom et le résultat de chaque test. Utile pour les tests
qui mesurent la précision des découpes.

### Raccourcir les traces d'erreur

```powershell
uv run pytest tests\adapter\yaml\test_yaml_invalid_times.py --tb=short
```

`--tb=short` conserve les informations utiles sur les échecs avec des traces
plus courtes.

## Qualité du code avec Ruff

Ruff propose deux fonctions distinctes : un **formateur**, qui harmonise
la présentation du code, et un **linter**, qui signale des problèmes.

### Formater un fichier

```powershell
uv run ruff format src\ytparser\core\yamlwriter.py
```

**Modifie le fichier.** Ajuste notamment les espaces, les guillemets, les
retours à la ligne et les lignes vides, sans changer la logique du programme.

Exemple :

```python
# Avant
if minutes >= 60:
    raise ValueError("Minutes must be strictly less than 60")

# Après
if minutes >= 60:
    raise ValueError("Minutes must be strictly less than 60")
```

Le formateur ne corrige pas les annotations de types ni les règles métier.
Après formatage, relancer les tests concernés.

### Vérifier le formatage sans modifier les fichiers

```powershell
uv run ruff format --check src\ytparser\core\yamlwriter.py
uv run ruff format --check .
```

`--check` signale les fichiers qui seraient reformattés. `.` désigne tout
le projet, sous réserve des exclusions appliquées par Ruff.

### Vérifier le code avec le linter

```powershell
uv run ruff check src\ytparser\core\yamlwriter.py
uv run ruff check .
```

**Sans modification automatique.** Signale notamment les imports inutilisés
ou mal ordonnés et certaines erreurs de code. Un lint réussi ne remplace pas
les tests.

## Dépendances avec uv

### Ajouter une dépendance

```powershell
uv add pyyaml
```

Cet exemple ajoute PyYAML aux dépendances, met à jour `uv.lock` et synchronise
l'environnement. Ajouter une dépendance uniquement lorsqu'elle est nécessaire.
Ne pas modifier le verrou à la main.

### Restaurer l'environnement depuis le verrou

```powershell
uv sync --locked
```

Synchronise l'environnement avec les dépendances verrouillées, sans mettre
à jour le verrou. Échoue si le verrou doit être actualisé.

## Enrichir ce mémo

Pour chaque nouvelle commande, noter :

- son objectif ;
- un exemple exécutable depuis la racine du projet ;
- si elle modifie des fichiers, l'environnement ou seulement affiche un résultat ;
- les options utiles et les précautions éventuelles.
