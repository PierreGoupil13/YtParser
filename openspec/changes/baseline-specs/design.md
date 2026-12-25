# Design

## Context

Voir `proposal.md` (Why). OpenSpec est vide : ce change ne crée que des specs. La source de
vérité est l'arbre de travail actuel, modifications non commitées de `--refine` comprises,
dont les 355 tests passent (`uv run pytest`).

## Goals / Non-Goals

**Goals:**

- Décrire le comportement observable tel qu'il est, scénario par scénario, chaque scénario
  étant vérifiable par un test existant ou explicitement signalé comme non couvert.
- Fournir une base stable que les prochains changes modifieront par deltas (MODIFIED/ADDED).

**Non-Goals:**

- Corriger le code ou les écarts avec le PRD.
- Spécifier les outils d'exploration (graphiques RMS et spectrogramme), la commande `hello`, ni
  les primitives de calcul internes (STFT) qui n'ont pas d'effet visible isolément.
- Ajouter des tests : les manques sont seulement relevés.

## Decisions

- **Comportement réel plutôt qu'intention du PRD.** Une spec d'intention serait fausse dès
  l'archivage. Les écarts deviennent des changes distincts. *Alternative écartée* : noter les
  écarts comme exigences « à venir », ce qui brouille la frontière entre fait et projet.
- **10 capabilities alignées sur les domaines du cœur.** Un futur change touche en général une
  ou deux specs. *Alternative écartée* : 6 specs regroupées, plus lisibles mais plus longues,
  avec des changes plus diffus.
- **Rangements notables.** La récupération des métadonnées vit dans `source-selection` (elle
  n'existe que pour alimenter ce choix). Les candidats spectraux vivent dans
  `boundary-refinement` (seul usage). La sortie console robuste vit dans `audio-cutting`, où
  elle est testée, bien qu'elle concerne toutes les commandes.
- **Langue.** Texte en français ; titres de structure OpenSpec, `WHEN`/`THEN` et `SHALL`/`MUST`
  en anglais, exigés par le validateur.
- **Niveau de détail.** Les paramètres visibles par l'utilisateur ou dans ses résultats (rayon
  30 s, profondeur 12 dB, pénalité 0,5 dB/s, seuil -50 dBFS, pistes de 20 s, tolérance 1 s)
  sont dans les specs. Les réglages internes (lissage, marge du creux, tailles de lot) n'y sont
  pas.
- **Passage par un change puis archivage**, plutôt qu'une écriture directe dans
  `openspec/specs/` : le format est validé et la baseline garde une trace de son origine.

## Risks / Trade-offs

- [Une spec fige un défaut, par exemple `auto` sans repli] → Il est décrit tel quel et listé
  comme écart dans `proposal.md` ; le change correctif le passera en MODIFIED.
- [Scénarios non couverts par un test : décrits d'après le code, donc moins sûrs] → Ils sont
  listés dans `tasks.md` (section 2) pour décider s'il faut un test.
- [Arbre de travail non commité : la baseline peut décrire un état jamais publié] → Archiver
  après le commit des modifications de `--refine`, ou vérifier qu'elles sont conservées.
- [Paramètres chiffrés dans les specs : tout réglage futur devient un changement de spec] →
  Accepté : ces valeurs changent les résultats visibles et méritent une trace.
