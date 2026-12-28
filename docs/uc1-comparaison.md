# UC1 — comparaison copie et réencodage

## Protocole — 2026-10-10

- Source locale : `tests/fixtures/UC1.mp3`, MP3 à 44 100 Hz.
- Bornes : les 22 pistes de [UC1.yaml](../tests/fixtures/UC1.yaml).
- FFmpeg : 9.0.2, distribution Windows Gyan.
- Copie : `-c:a copy` ; réencodage : `-c:a libmp3lame -b:a 192k`.
- Mêmes options temporelles : `-ss` avant `-i`, puis `-t` pour la durée.
- Mesure : durée du conteneur annoncée par ffprobe moins `end - start`.
- Tolérance : `3 * 1152 / 44100`, soit ±78,37 ms.

```powershell
uv run pytest tests\test_cut_whole_tracklist.py -s -v
```

## Résultats

**Deux tests réussis en 37,64 s ; 44 fichiers produits.** Une inspection
complémentaire des 44 sorties confirme leur codec MP3 et fournit les
statistiques ci-dessous, calculées sur les durées ffprobe non arrondies
par l'affichage des tests.

| Mode | Pistes | Écart minimal | Écart maximal | Écart absolu moyen |
|---|---:|---:|---:|---:|
| Copie | 22 | +6,530 ms | +46,531 ms | 24,935 ms |
| Réencodage MP3 | 22 | 0 ms | 0 ms | 0 ms |

En copie, l'écart maximal concerne « until next year ». Toutes les durées
respectent la tolérance. En réencodage, les durées annoncées correspondent
aux durées demandées à la précision des valeurs retournées par ffprobe.

## Son décodé — 2026-11-20

Objectif : mesurer où commence et où finit le **son décodé** de chaque
extrait, et plus seulement la durée annoncée, puis chercher l'origine des
glitches de fin signalés à l'écoute des copies de UC1.

### Protocole sur un signal à repères

- FFmpeg 9.0.2 (Gyan) avec libmp3lame. Découpes par les deux fonctions de
  l'adaptateur : `-ss` avant `-i` puis `-t`, en copie (`-c:a copy`) et en
  réencodage (`-c:a libmp3lame -b:a 192k`).
- Source synthétique de 6 s, générée dans un dossier temporaire : salves
  de 40 ms d'une sinusoïde à 1 kHz toutes les 0,5 s à partir de 0,25 s,
  sur un silence numérique ; MP3 à 44 100 Hz, stéréo, 128 kbit/s constant.
- Quatre coupes aux bornes non alignées sur les trames : 0,9871–2,2222 s ;
  1,234–3,456 s, qui commence 16 ms avant une salve ; 2,7612–4,8765 s et
  4,4–5,27 s, dont une borne tombe dans une salve.
- Source et extraits sont décodés par FFmpeg en PCM 16 bits mono, lu avec
  le module standard `array`. La **source décodée sert de référence** :
  elle porte les mêmes effets d'encodage que les extraits (compensation
  du délai d'encodeur, pré-écho).
- Chaque extrait est placé dans la source grâce à une salve éloignée de
  ses bords, puis ajusté à l'échantillon près par moindres carrés.
- **Erreur de début** : position dans la source du premier échantillon
  décodé de l'extrait, moins le début demandé. **Erreur de fin** :
  position juste après son dernier échantillon, moins la fin demandée.
  Positive : plus tard que demandé. 1 ms = 44,1 échantillons.
- **Son manquant** : blocs de 64 échantillons où la source dépasse la
  moitié de l'amplitude des salves alors que l'extrait reste sous le
  quart de la source.

```powershell
uv run pytest tests\adapter\ffmpeg\test_ffmpeg_precision.py -s -v
```

Commandes lancées par le test en plus de celles de l'adaptateur ; la
seconde écrit le PCM brut sur la sortie standard, lue par le test :

```powershell
ffmpeg -nostdin -n -v error -f lavfi -i "aevalsrc=exprs='0.5*sin(2*PI*1000*t)*lt(mod(t+0.25,0.5),0.04)':sample_rate=44100:duration=6" -ac 2 -c:a libmp3lame -b:a 128k source.mp3
ffmpeg -nostdin -v error -i extrait.mp3 -map 0:a:0 -f s16le -ac 1 -
```

### Résultats sur le signal à repères

**Deux tests réussis en moins de 4 s.** Valeurs affichées par le test,
en échantillons / millisecondes :

| Coupe demandée (s) | Mode | Début (éch. / ms) | Fin (éch. / ms) | Durée (éch. / ms) | Son manquant |
|---|---|---:|---:|---:|---:|
| 0,9871–2,2222 | Copie | −331,1 / −7,508 | +1 120,0 / +25,396 | +1 451,1 / +32,905 | 0 ms |
| | Réencodage | −0,1 / −0,002 | −0,0 / −0,000 | +0,1 / +0,002 | 0 ms |
| 1,234–3,456 | Copie | +300,6 / +6,816 | +853,4 / +19,351 | +552,8 / +12,535 | 40,6 ms |
| | Réencodage | −0,4 / −0,009 | −0,6 / −0,014 | −0,2 / −0,005 | 40,6 ms |
| 2,7612–4,8765 | Copie | −232,9 / −5,282 | +417,4 / +9,464 | +650,3 / +14,745 | 34,8 ms |
| | Réencodage | +0,1 / +0,002 | +0,4 / +0,008 | +0,3 / +0,006 | 29,0 ms |
| 4,4–5,27 | Copie | +72,0 / +1,633 | +344,0 / +7,800 | +272,0 / +6,168 | 0 ms |
| | Réencodage | −0,0 / −0,000 | +0,0 / +0,000 | +0,0 / +0,000 | 0 ms |

- **Réencodage** : bornes à moins d'un échantillon (0,023 ms) de la
  demande ; l'écart restant vient de l'arrondi des instants demandés,
  qui tombent entre deux échantillons.
- **Copie** : l'extrait commence par la trame dont le son contient
  l'instant de début et finit par celle qui contient l'instant de fin.
  Son en-tête n'annonce pas le délai d'encodeur de la source
  (576 échantillons) : le décodeur ne retire que son propre délai de
  529 échantillons. L'erreur de début reste donc entre −14,1 et +12,0 ms,
  l'erreur de fin entre 0 et +26,1 ms, selon la position des instants
  dans leur trame. Les quatre coupes et les pistes 2 à 21 de UC1 suivent
  exactement ce calcul.
- Après ses premières trames, chaque copie est **identique, échantillon
  par échantillon, à la source décodée, jusqu'à son dernier échantillon** :
  dès 0 ; 57,9 ; 43,8 et 0 ms pour les quatre coupes.
- **Inattendu, dans les deux modes** : les coupes qui commencent juste
  avant ou dans une salve perdent 29 à 41 ms de son au début ; la salve
  y est remplacée par un quasi-silence. Une trame MP3 peut placer ses
  données dans les octets libres des trames précédentes (**réservoir de
  bits**, jusqu'à 511 octets en arrière). Un décodeur qui démarre au point
  de coupe ne dispose pas de ces octets : en copie, ils sont absents du
  fichier ; en réencodage, FFmpeg décode lui aussi à partir de ce point.

Bornes vérifiées par le test :

- copie : erreurs de début et de fin d'au plus une trame plus le délai du
  décodeur, soit 1 681 échantillons (38,1 ms). La marge par rapport au
  calcul ci-dessus tolère une autre gestion du délai par d'autres versions
  de FFmpeg ;
- réencodage : au plus 2 échantillons (0,045 ms) ;
- son manquant, et différences d'une copie avec la source, limités aux
  quatre premières trames (104,5 ms) : à 128 kbit/s, 511 octets
  représentent moins de deux trames.

### Diagnostic des glitches de fin sur UC1

Analyse ponctuelle, hors dépôt : scripts non versionnés, extraits produits
dans un dossier temporaire puis supprimés.

- Les 22 pistes de [UC1.yaml](../tests/fixtures/UC1.yaml) découpées par les
  deux fonctions de l'adaptateur ; source et 44 extraits décodés en PCM
  16 bits mono.
- Copies retrouvées dans la source décodée par correspondance exacte d'une
  seconde prise en leur milieu ; réencodages placés à l'échantillon près
  par moindres carrés (±60 échantillons), avec le même résultat en deux
  points de chaque fichier.
- Erreurs du décodeur : `ffmpeg -v warning -i extrait.mp3 -map 0:a:0 -f null -`.
- En-têtes : délai et remplissage annoncés ; paquets et échantillons à
  ignorer avec `ffprobe -show_entries packet=pts:packet_side_data` ; champ
  `main_data_begin` des trames de la source, qui indique combien d'octets
  en arrière commencent leurs données dans le réservoir.
- Son manquant : blocs de 64 échantillons dont la crête dépasse 1 000 dans
  la source, environ −30 dBFS, alors que l'extrait reste sous le quart.
- Niveaux : RMS des 5 dernières ms de chaque extrait ; niveau de la source
  par blocs de 20 ms sur ±2 s autour de chaque frontière.

#### Faits mesurés

| Mesure | Copie | Réencodage |
|---|---|---|
| Erreur de début | −13,9 à +9,8 ms (−612 à +432 éch.) | 0 éch. (22 pistes) |
| Erreur de fin | 0 à +23,9 ms (0 à +1 055 éch.) | 0 éch. (22 pistes) |
| Erreur de durée du son décodé | −3,0 à +34,5 ms, moyenne +13,5 ms | 0 éch. |
| Avertissements ou erreurs au décodage | aucun | aucun |
| Identique à la source décodée | pistes 2 à 22 : à partir de 35 à 116 ms (médiane 63 ms) et jusqu'au dernier échantillon ; piste 1 : entièrement | sans objet : nouvel encodage |
| Son manquant au début | 15 pistes : 5,8 à 65,3 ms (médiane 43,5 ms) | les mêmes 15 pistes : 4,4 à 66,8 ms (médiane 37,7 ms) |
| RMS des 5 dernières ms, pistes 1 à 21 | −64,6 à −14,6 dBFS, médiane −28,5 ; 15 pistes au-dessus de −40 dBFS | −66,9 à −10,2 dBFS, médiane −33,1 ; 14 pistes au-dessus de −40 dBFS |
| Délai / remplissage annoncés | 0 / 0 éch. ; piste 1 : 576 / 0 ; piste 22 : 0 / 1 600 | 576 / 612 à 1 656 éch. |

- **Durée annoncée et son décodé** : pour les copies des pistes 1 à 21, la
  durée annoncée par ffprobe dépasse de 529 échantillons (12,0 ms) la durée
  du son décodé ; elles sont égales pour la piste 22, qui finit avec la
  source. Les écarts de +6,530 à +46,531 ms du 2026-10-10 correspondent à
  −3,0 à +34,5 ms de son décodé. En réencodage, les deux coïncident.
- **Chevauchement des copies** : chaque copie contient, octet pour octet,
  les trames de la source de celle du début à celle de la fin ; sa
  dernière trame est la première de la copie suivante. Aux 21 jonctions,
  la fin d'un extrait et le début du suivant reprennent les mêmes
  623 échantillons (14,1 ms), qui tombent dans la zone altérée du début
  de l'extrait suivant.
- **Fin des copies** : aucune différence avec la source décodée sur les
  dernières trames des 22 copies, aucune erreur de décodage. Rien
  n'indique une trame tronquée ou des données altérées en fin d'extrait.
- **Début des extraits, dans les deux modes** : 15 extraits perdent du son
  au début. Les 7 autres commencent avec la source (piste 1) ou dans un
  passage calme, de −41,5 à −64,7 dBFS sur les 100 premières ms, où le
  critère ne peut rien détecter ; les copies y diffèrent quand même de la
  source sur leurs premières trames.
- **Cause des pertes au début** : toutes les trames de UC1 sauf la première
  utilisent le réservoir de bits (`main_data_begin` médian de 484 octets,
  maximum 511, pour des trames de 313 octets en médiane). Aux 21 points de
  coupe, la première trame conservée renvoie 459 à 510 octets en arrière :
  elle et, selon les cas, jusqu'à trois trames suivantes dépendent
  d'octets situés avant la coupe.
- **Contre-essai** : un réencodage précédé d'une seconde de décodage
  (`-ss <début - 1> -i UC1.mp3 -ss 1 -t <durée>`) ne perd plus de son sur
  les pistes 4, 12, 16 et 17, avec des erreurs de début et de fin nulles.
  L'adaptateur n'a pas été modifié.
- **Frontières dans le son** : pour 14 des 21 frontières, aucun bloc de
  20 ms ne descend sous −50 dBFS dans les 2 s qui l'entourent ; le son ne
  s'y interrompt pas. Les 0 à 24 ms ajoutés en fin de copie ont un niveau
  proche des 100 ms qui précèdent la frontière (−7,0 à +3,8 dB) : pas de
  fragment systématiquement plus fort.

#### Hypothèses non prouvées

1. **Arrêt brutal d'un son continu**, hypothèse principale : 15 copies sur
   21 finissent au-dessus de −40 dBFS (RMS des 5 dernières ms), jusqu'à
   −14,6 dBFS. Le son s'arrête net, ce qui peut produire un clic. Cela vaut
   aussi pour le réencodage (14 sur 21). En copie, l'extrait contient en
   plus 0 à 24 ms situés après la fin demandée.
2. **Début altéré de l'extrait suivant** : en écoute enchaînée, la fin d'un
   extrait est suivie de jusqu'à 67 ms de quasi-silence, puis d'une attaque
   brusque, dans les deux modes. Cela peut être perçu comme un glitch de fin.
3. **Comportement du lecteur** : une copie annonce un délai et un
   remplissage nuls et une durée supérieure de 12 ms à son son décodé ;
   un lecteur peut les traiter autrement que FFmpeg. Non testé.

Écarté par la mesure, pour un décodage par FFmpeg : erreur de décodage,
dernière trame tronquée, fin de copie différente de la source.

#### À vérifier à l'écoute

- Fin de la piste 16 « Breathing », frontière à −11,8 dBFS, en copie puis
  en réencodage ; fin de la piste 5 « Night Lights and Empty Skies »,
  frontière à −64,6 dBFS. Un glitch dans les deux modes sur la piste 16 et
  aucun sur la piste 5 soutiendraient l'hypothèse 1.
- Début de la piste 12 « Introspect » : 52 ms manquantes en copie, 46 ms
  en réencodage.
- Une même jonction écoutée en deux fichiers séparés, puis enchaînés, et
  dans un autre lecteur : hypothèses 2 et 3.

## Conclusion et limites

Sur l'essai du 2026-10-10, le réencodage respectait mieux la **durée
annoncée**, sans que le son décodé soit mesuré. Les mesures du 2026-11-20
portent sur ce **son décodé** :

- **Réencodage** : bornes exactes à l'échantillon près, sur le signal à
  repères comme sur les 22 pistes de UC1.
- **Copie** : bornes alignées sur les trames, avec un début de −14,1 à
  +12,0 ms et une fin de 0 à +26,1 ms par rapport à la demande ; deux
  extraits consécutifs partagent 14,1 ms. Après les premières trames, le
  son est identique à celui de la source.
- **Dans les deux modes**, avec `-ss` avant `-i`, les premières trames
  peuvent perdre leur son, jusqu'à 67 ms sur UC1, à cause du réservoir de
  bits. Des bornes exactes ne garantissent donc pas un début complet.
  Un décodage préalable a supprimé cette perte en réencodage sur quatre
  pistes ; en copie, les données manquent dans le fichier. Le choix d'une
  correction relève d'une tâche ultérieure.
- **Glitches de fin** : hormis le dépassement de 0 à 24 ms dû aux trames,
  aucune anomalie propre à la copie n'a été trouvée en fin d'extrait.
  L'hypothèse principale est l'arrêt brutal d'un son continu, dans les
  deux modes. Seule l'écoute peut confirmer l'origine des glitches
  signalés.

Les débordements sur « a little bit of hope » et « Still Dreaming » ont
été attribués par écoute de la source aux timestamps approximatifs.
Réencoder ne corrige pas ces bornes.

Limites : une seule compilation réelle et un signal synthétique ; FFmpeg
9.0.2 seulement ; mesures sur un mélange mono en 16 bits ; le son manquant
est détecté par seuil, donc pas dans les passages calmes ; les niveaux en
dBFS ne mesurent pas la gêne perçue. Ces mesures ne prouvent pas de
supériorité audible d'un mode, et aucune écoute n'a été faite pendant
leur exécution.

Les écarts de précision de T-1.3 sont désormais notés par écrit, ce qui
remplit son critère de fin. L'origine des glitches reste à confirmer à
l'écoute (voir « À vérifier à l'écoute »). Voir le [guide audio](audio.md).
