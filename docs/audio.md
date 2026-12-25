# Guide audio — comprendre et expérimenter

Ce document est enrichi au fil des questions et des tâches du projet.
Il explique les concepts ; les commandes d'exploration ne sont pas des
fonctionnalités déjà implémentées dans YtParser.

## 1. Du son aux échantillons

Un signal audio numérique est une suite de valeurs appelées **échantillons**.
Chaque valeur décrit l'amplitude du signal à un instant donné, pour un canal.
En stéréo, chaque instant possède une valeur pour le canal gauche et une
autre pour le canal droit.

À une fréquence d'échantillonnage de 48 000 Hz, on dispose de 48 000
échantillons par seconde et par canal. Deux instants successifs sont séparés
de `1 / 48 000` seconde, soit environ **20,8 microsecondes**.

Le **PCM** représente ces échantillons sans compression perceptuelle.
Un fichier WAV contient souvent du PCM, mais WAV est un conteneur et peut
aussi contenir d'autres encodages.

## 2. Codec et conteneur

- Un **codec** définit comment encoder et décoder l'audio : AAC, MP3, Opus…
- Un **conteneur** organise les flux, leurs horodatages et les métadonnées :
  MP4/M4A, WebM, Ogg…

Exemples usuels :

| Fichier | Conteneur | Codec audio |
|---|---|---|
| `.m4a` | MP4 | souvent AAC |
| `.webm` | WebM | souvent Opus ou Vorbis |
| `.opus` | Ogg | Opus |

L'extension seule ne suffit pas à identifier le codec : utiliser `ffprobe`.
Changer une extension ne convertit ni le codec ni le conteneur.
Le **remuxage** change le conteneur sans réencoder les flux, à condition que
le conteneur cible accepte le codec.

## 3. Qu'est-ce qu'une trame audio ?

### Image simple : des boîtes de son

Imagine que le MP3 range le son dans une suite de petites boîtes.
Chaque boîte est une trame compressée. Pour le MP3 MPEG-1 Layer III
à 44 100 Hz de notre essai, une boîte représente 1 152 échantillons par
canal, soit environ 26,1 ms de son.

Copier sans réencoder revient à conserver des boîtes de données
compressées, plutôt qu'à les ouvrir pour sélectionner les échantillons.
Si une limite demandée tombe à l'intérieur d'une boîte, on ne peut pas
simplement couper les octets de cette boîte au même endroit.
Cette analogie illustre la contrainte ; les métadonnées du conteneur et
les dépendances entre trames rendent le comportement réel plus complexe.

Dans le test, `3 * 1152 / sample_rate` signifie « accepter un écart de durée
égal au temps représenté par trois boîtes ». Cela ne demande pas à FFmpeg
d'ajouter trois trames et ne prouve pas que l'écart réel provient de trois
trames. C'est un seuil de test choisi, pas une règle universelle ni un seuil
d'inaudibilité.

Un codec compressé ne stocke généralement pas chaque échantillon de façon
indépendante. Il traite des blocs d'échantillons et produit des **trames
compressées** contenant les informations nécessaires à leur décodage.

Pour lire l'audio, le lecteur :

1. extrait les paquets du conteneur ;
2. transmet les données compressées au décodeur ;
3. obtient des échantillons PCM ;
4. les envoie au périphérique audio.

Une trame AAC-LC usuelle représente 1 024 échantillons par canal. À 48 000 Hz,
cela représente `1 024 / 48 000`, soit environ **21,3 ms**.
Cette taille n'est pas universelle : elle dépend du codec et de sa variante.

```text
Temps :       0 ms        21,3 ms       42,7 ms        64 ms
Trames :      [    A    ][    B    ][    C    ]
Coupe voulue :                 ^
                             30 ms
```

La coupe demandée est au milieu de B. En copie de flux, on conserve les
données compressées : on ne peut pas simplement supprimer les premiers
8,7 ms de B comme si chaque instant correspondait à des octets indépendants.
Tronquer les octets d'une trame peut la rendre invalide ; ce n'est pas une
découpe temporelle.

Certains codecs comportent aussi des dépendances entre trames ou un état
de décodage. Par exemple, le réservoir de bits du MP3 peut faire référence
à des données présentes dans des trames précédentes.

### Trame et paquet : une distinction utile

Un **paquet** est une unité de données compressées manipulée par le
conteneur et FFmpeg, avec des informations comme son horodatage.
Une **trame** désigne ici une unité du codec. Un paquet et une trame ne sont
pas systématiquement équivalents : un paquet peut contenir plusieurs trames.
Les découpes en copie sont donc contraintes par les unités disponibles
et les règles du format, pas par une grille universelle de 21,3 ms.

### Peut-on quand même annoncer une coupe au milieu d'une trame ?

Certains formats et lecteurs permettent de conserver une trame entière,
tout en indiquant que certains échantillons ne doivent pas être joués
(informations de saut d'échantillons, listes d'édition, etc.).

Il faut donc distinguer :

- les données réellement présentes dans le fichier ;
- les horodatages et instructions du conteneur ;
- le son effectivement décodé et joué.

La copie de flux n'interdit pas toute coupe audible précise, mais sa
précision dépend du codec, du conteneur, de FFmpeg et du lecteur.
Elle ne garantit pas une coupe arbitraire à l'échantillon près.

## 4. Pourquoi le réencodage permet-il une coupe plus fine ?

En réencodage, on revient aux échantillons avant de produire le nouveau flux :

```text
Source compressée
    → décodage en PCM
    → sélection des échantillons de la portion voulue
    → encodage de cette portion
    → écriture du conteneur
```

À 48 000 Hz, une coupe à `1,234 s` correspond à l'indice
`1,234 × 48 000 = 59 232`. On peut commencer la sélection à cet échantillon,
même s'il se trouvait au milieu d'une trame compressée de la source.
Pour un instant qui ne correspond pas à un échantillon, la résolution
reste limitée par la fréquence d'échantillonnage.

L'encodeur regroupe ensuite la portion sélectionnée dans de **nouvelles**
trames. Les frontières des trames originales ne limitent plus la sélection.

Compromis :

| Copie de flux | Réencodage |
|---|---|
| Pas de décodage/réencodage du flux | Décodage puis nouvel encodage |
| Rapide et peu coûteuse en calcul | Plus coûteux en calcul |
| Pas de nouvelle perte due à la compression | Nouvelle perte si le codec cible est avec perte |
| Coupe contrainte par le flux et le conteneur | Sélection possible au niveau des échantillons |

**Attention : réencoder ne rend pas automatiquement le fichier parfait.**
Un encodeur peut introduire un délai initial (*encoder delay*) et des
échantillons de remplissage en fin de flux (*padding*). Le conteneur et le
lecteur doivent les gérer correctement. Le placement des options de coupe
compte aussi. Pour isoler une expérience de découpe, une sortie PCM/WAV
évite les effets d'un nouvel encodeur avec perte.

### Réencoder : perte supplémentaire ou simple changement de représentation ?

MP3 est un codec avec perte. Décoder un MP3 puis le réencoder en MP3
applique une nouvelle compression perceptuelle : cela peut introduire une
dégradation supplémentaire, même avec un débit plus élevé que la source.
Ce risque est inhérent à ce traitement, mais une différence n'est pas
nécessairement audible. Augmenter le débit ne restaure pas les informations
perdues lors du premier encodage.

WAV est un **conteneur**, pas un codec. Une sortie WAV contenant du PCM
peut conserver les échantillons décodés sans nouvelle compression avec
perte, à condition de choisir une représentation qui ne réduit pas leur
précision. Une conversion vers une profondeur de bits plus faible peut
introduire une quantification ; un changement de fréquence implique aussi
un traitement. « Sortie WAV » ne suffit donc pas à garantir l'absence de
modification du signal.

FLAC est un exemple de codec sans perte : il conserve exactement les
échantillons PCM qui lui sont fournis, tout en les compressant.
Cela ne garantit pas que les étapes précédentes de conversion vers ces
échantillons n'ont rien modifié.

```text
MP3 → nouveau MP3 : nouvelle compression avec perte.
MP3 → PCM/WAV adapté : pas de nouvelle compression avec perte.
MP3 → FLAC : conservation sans perte des échantillons fournis.
```

Aucune de ces conversions ne retrouve le signal original avant le premier
encodage MP3. Un fichier plus gros n'est pas automatiquement de meilleure
qualité : on peut représenter le même son décodé avec beaucoup plus d'octets.

### Le débit audio (*bitrate*)

Le débit est la quantité de données utilisée pour représenter une seconde
de son compressé. Il se mesure en bits par seconde, souvent en kbit/s.
Un octet contient huit bits.

Dans FFmpeg, `-b:a 192k` demande à l'encodeur audio un débit de
192 000 bits/s, soit environ 24 000 octets/s. Une minute représente donc
environ 1,44 Mo de données audio, hors en-têtes et métadonnées.
Pour libmp3lame, cette commande correspond au réglage à débit constant
utilisé dans notre expérience.

À codec et réglages comparables, un débit supérieur donne généralement
plus de place à l'encodeur pour préserver les détails, au prix d'un fichier
plus gros. Ce n'est pas une garantie de qualité : le contenu, le codec,
l'encodeur et la source comptent aussi. Réencoder un MP3 à un débit
supérieur ne restaure pas les détails déjà perdus.

Le débit n'est pas la fréquence d'échantillonnage :

- **44 100 Hz** : 44 100 échantillons par seconde et par canal.
- **192 kbit/s** : quantité de données compressées par seconde pour le flux
  audio ; on ne la multiplie pas automatiquement par le nombre de canaux.

Un débit peut être constant (**CBR**) ou varier selon la complexité du son
(**VBR**). Une même valeur de débit ne donne pas une qualité identique
avec des codecs différents. Le réglage 192 kbit/s est un choix pour
l'expérience, pas encore une décision sur le débit par défaut de YtParser.

## 5. FFmpeg : outil ou bibliothèque ?

Le projet FFmpeg fournit **les deux** :

- `ffmpeg` : programme en ligne de commande pour transformer les médias ;
- `ffprobe` : programme pour inspecter les flux et les conteneurs ;
- des bibliothèques, notamment `libavcodec` (codecs), `libavformat`
  (conteneurs) et `libavfilter` (filtres).

Dans YtParser, nous utilisons les **programmes externes** `ffmpeg` et
`ffprobe`, installés sur le système et accessibles dans le `PATH`.
L'adaptateur Python les lance avec `subprocess.run`.
Ce n'est pas une dépendance Python à ajouter avec `uv`.

Une bibliothèque Python d'intégration serait une autre approche, mais
elle n'est pas nécessaire pour cette tâche.

Lancer le processus avec une liste d'arguments, sans `shell=True`, permet
de passer correctement les chemins contenant des espaces. Avec
`check=True`, un code de sortie non nul produit une erreur Python :
un échec FFmpeg ne doit pas être présenté comme une découpe réussie.

## 6. Commandes d'exploration sous PowerShell

Adapter les chemins ; utiliser des contenus locaux dont le traitement est
autorisé. Ces commandes refusent d'écraser un fichier existant (`-n`) et
ne lisent pas l'entrée standard (`-nostdin`).

### Inspecter un fichier

```powershell
ffprobe -v error -show_streams -show_format -of json "source.mp3"
```

Repérer le codec, la fréquence d'échantillonnage, le nombre de canaux,
la durée et les éventuels temps de départ.

### Comprendre la sélection des flux : `-map 0:a:0`

Un fichier peut contenir plusieurs **flux** : une vidéo, une bande-son
française, une bande-son anglaise, des sous-titres, etc. Un flux audio est
une suite de données audio sur la durée du fichier, pas un morceau de la
tracklist. Il peut contenir plusieurs canaux : gauche et droite en stéréo
appartiennent généralement au même flux.

`-map` indique quels flux de l'entrée seront présents dans la sortie.
Dans `0:a:0` :

- le premier `0` désigne le premier fichier d'entrée donné avec `-i` ;
- `a` restreint la sélection aux flux audio ;
- le dernier `0` désigne le premier flux parmi les flux audio de cette entrée.

Les indices commencent à zéro. Le dernier `0` n'est pas nécessairement
l'indice global du flux dans le fichier : la vidéo peut être le flux global
0 et le premier audio le flux global 1.

```text
Premier fichier d'entrée
├── vidéo
├── audio français  ← sélectionné par 0:a:0
├── audio anglais   ← sélectionné par 0:a:1
└── sous-titres
```

Pour une source MP3 contenant un seul flux audio, `-map 0:a:0` sélectionne
simplement ce flux. La consigne est explicite et évite d'embarquer une vidéo
ou une pochette représentée comme un flux vidéo. Si le flux demandé
n'existe pas, FFmpeg signale une erreur.

Il faut distinguer trois questions :

- **Quoi garder ?** `-map 0:a:0` : le premier flux audio.
- **Quelle portion temporelle ?** `-ss` et `-t` : début et durée.
- **Comment traiter le son ?** `-c:a copy` : copier sans réencoder.

`-c copy` s'applique à tous les flux sélectionnés ; `-c:a copy` seulement
aux flux audio. Avec un unique flux audio sélectionné, les deux ont ici
le même effet, mais la seconde forme exprime mieux notre intention.

### Copier une portion de 2,5 secondes à partir de 1,234 seconde

```powershell
ffmpeg -nostdin -n -ss 1.234 -i "source.mp3" -t 2.5 -map 0:a:0 -c:a copy "copie.mp3"
```

- `-ss` avant `-i` demande une recherche dans la source.
- `-t` donne la durée demandée, pas l'instant absolu de fin.
- `-map 0:a:0` sélectionne le premier flux audio de la première entrée.
- `-c:a copy` copie ce flux sans le réencoder.

En copie de flux, la portion entre le point de recherche effectif et
l'instant demandé peut être conservée. Le résultat dépend du format.
Déplacer `-ss` après `-i` est une variation à expérimenter, pas une garantie
universelle de précision.

### Comparer avec un réencodage MP3

```powershell
ffmpeg -nostdin -n -ss 1.234 -i "source.mp3" -t 2.5 -map 0:a:0 -c:a libmp3lame -b:a 192k "reencode.mp3"
```

`libmp3lame` doit être disponible dans la distribution de FFmpeg.
Avec le réencodage et la recherche précise activée par défaut, FFmpeg
décode et écarte normalement la portion avant le début demandé.
Il reste nécessaire de mesurer les effets du codec de sortie.

## 7. Comment vérifier la précision pour T-1.3 ?

L'existence du fichier ne prouve pas la précision de coupe.
Une durée correcte ne prouve pas non plus que le début est correct :
un extrait décalé peut avoir exactement la bonne durée.

Pour une expérience reproductible :

1. Préparer un signal synthétique contenant des repères temporels connus,
   par exemple des changements de fréquence.
2. Identifier ces repères dans le signal source décodé, en tenant compte
   des effets de son encodage initial.
3. Découper aux mêmes instants en copie et en réencodage.
4. Décoder les sorties en PCM et mesurer la position des repères.
5. Comparer cette position à celle attendue après la coupe.
6. Consigner les écarts, les commandes, la version de FFmpeg, le codec,
   la fréquence d'échantillonnage et la méthode de mesure.

Les horodatages de paquets observés avec `ffprobe` sont utiles, mais ne
suffisent pas à prouver la position exacte du son décodé.
Choisir une tolérance justifiée par le signal et la méthode de mesure ;
ne pas supposer une tolérance identique pour tous les codecs.

### Observation sur UC1 : fins audibles et débordements

Lors de l'essai manuel, des glitches en fin d'extrait et, pour certaines
pistes, 3 à 5 secondes du morceau suivant ont été signalés. Ce sont des
observations d'écoute, pas encore des mesures ni un diagnostic.

`ffprobe` indique un flux MP3 à 44 100 Hz, avec un temps de départ d'environ
25 ms. Une trame MPEG-1 Layer III représente ici environ
`1 152 / 44 100 = 26,1 ms`. Ni cet ordre de grandeur ni le temps de départ
ne suffisent à expliquer seuls plusieurs secondes de débordement.

Pour isoler le problème sur une transition :

1. Écouter la source autour du timestamp : le morceau suivant commence-t-il
   déjà avant la limite notée dans le YAML ?
2. Mesurer la durée du fichier découpé avec `ffprobe` et la comparer à
   `end - start`. Une durée correcte n'exclut pas un décalage de tout l'extrait.
3. Comparer la même portion en copie et en sortie PCM/WAV, pour éviter
   d'ajouter les effets d'un nouvel encodage avec perte.
4. Décoder la sortie et rechercher les erreurs ; comparer aussi dans un
   autre lecteur si le glitch n'apparaît qu'à la lecture.

Les causes possibles restent à départager : timestamps approximatifs ou
fondus entre morceaux, recherche dans le fichier compressé, données source
endommagées, effets aux frontières de découpe ou comportement du lecteur.
Ne pas soustraire arbitrairement plusieurs secondes aux fins de piste :
cela masquerait le problème et pourrait retirer du son valide.

Après écoute de la source, les débordements sur « a little bit of hope »
et « Still Dreaming » ont été attribués aux timestamps approximatifs de
la référence YouTube, transcrits dans le YAML. Cela ne mesure pas la précision
de FFmpeg et n'explique pas encore les glitches signalés en fin de piste.

Il faut distinguer deux erreurs :

- **Erreur de référence** : la limite demandée ne correspond pas à la
  transition musicale réelle.
- **Erreur de découpe** : la limite effectivement produite diffère de la
  limite demandée.

Réencoder peut améliorer la seconde, mais ne corrige pas la première.
UC1.yaml reste une transcription des timestamps fournis, pas une référence
de transitions vérifiées à l'échantillon près. Pour corriger une frontière
commune, modifier la fin de la piste précédente et le début de la suivante
avec le même instant vérifié.

### Résultats du 2026-11-20 et réservoir de bits

Le protocole ci-dessus a été appliqué : voir la [comparaison UC1](uc1-comparaison.md)
et le test `tests/adapter/ffmpeg/test_ffmpeg_precision.py`. En résumé, le
réencodage place les bornes à l'échantillon près ; la copie les aligne sur
les trames. Aucune anomalie propre à la copie n'a été trouvée en fin
d'extrait : l'hypothèse principale pour les glitches, à confirmer à
l'écoute, est l'arrêt brutal d'un son continu.

Surprise : dans les deux modes, le début d'un extrait peut perdre jusqu'à
67 ms de son. En MP3, l'encodeur peut ranger une partie des données d'une
trame dans la place laissée libre par les trames précédentes : c'est le
**réservoir de bits**. Le champ `main_data_begin` indique de combien
d'octets il faut remonter, 511 au maximum.

```text
Source :   [  trame 99  ][  trame 100 ][  trame 101 ] ...
                  ↑ les données de la trame 101 commencent ici,
                    environ 480 octets avant elle
Extrait :                              [  trame 101 ] ...
                                         ces octets ne sont plus là
```

Sur UC1, les trames font environ 313 octets et renvoient en médiane
484 octets en arrière. Un décodeur qui commence au point de coupe ne peut
pas reconstruire la première trame, ni parfois les suivantes : il produit
un quasi-silence.

- En copie, les octets manquants ne sont pas dans le fichier. Les inclure
  obligerait à copier des trames situées avant la coupe, donc à commencer
  plus tôt que demandé, sauf si le lecteur sait ignorer ces échantillons.
- En réencodage avec `-ss` avant `-i`, FFmpeg commence lui aussi à décoder
  au point de coupe. Décoder une seconde plus tôt puis l'écarter
  (`-ss <début - 1> -i source -ss 1`) a supprimé la perte sur UC1.

Des bornes exactes ne garantissent donc pas un début complet : il faut
aussi vérifier le son décodé.

## 8. Analyse du signal (Jalon 6 — détection de silence)

Cette section suit les tâches T-6.x. Les parties marquées « à venir »
seront complétées à la fin de chaque tâche.

### T-6.1 — Charger l'audio dans un tableau `numpy` (terminée)

**Pourquoi décoder ?** Un MP3 ou un M4A contient des paquets compressés :
on ne peut pas y lire directement une amplitude ni calculer une énergie.
Il faut d'abord obtenir le **PCM**, c'est-à-dire la suite d'échantillons
(section 1), puis la ranger dans un tableau `numpy`.

**Fréquence d'échantillonnage et Nyquist.** Avec `fs` échantillons par
seconde, on ne représente que les fréquences inférieures à `fs / 2`
(théorème de Nyquist). Une fréquence plus haute n'est pas simplement perdue :
elle est « repliée » vers une fréquence plus basse et déforme le signal
(*aliasing*). FFmpeg applique donc un filtre passe-bas avant de réduire
la fréquence d'échantillonnage.

YtParser décode à **16 000 Hz** (fréquences jusqu'à 8 kHz) : c'est
suffisant pour mesurer un volume, et trois fois plus léger que 44 100 Hz.
La FFT du jalon 7 pourra demander une fréquence plus élevée.

**Profondeur de bits.** Chaque échantillon est un entier signé sur 16 bits
(−32 768 à +32 767), soit 65 536 niveaux et environ 96 dB de dynamique.
On le divise par 32 768 pour obtenir un `float32` dans [−1,0 ; +1,0].
La valeur 1,0 est le maximum représentable : c'est la référence du **dBFS**
(*decibels relative to Full Scale*) utilisé en T-6.2.

**Chaîne de décodage** (`adapters/signaladapter.py`) :

| Option FFmpeg | Rôle |
|---|---|
| `-map 0:a:0` | premier flux audio uniquement |
| `-ac 1` | mélange en mono (suffisant pour détecter un silence) |
| `-ar 16000` | rééchantillonnage |
| `-c:a pcm_s16le` | PCM 16 bits *little-endian*, sans compression |
| `-f wav pipe:1` | WAV sur la sortie standard, sans fichier temporaire |

Le module `wave` lit l'en-tête WAV et fournit les octets bruts.
`np.frombuffer(..., dtype="<i2")` les interprète comme des entiers 16 bits
sans les copier ; `astype(float32) / 32768` normalise.
La logique pure (`AudioSignal`, `pcm16_to_signal`) est dans `core/signal.py` ;
seul l'adaptateur lance FFmpeg.

**Durée.** `durée = nombre d'échantillons / fréquence`. Vérification sur
UC3 : 62 017 341 échantillons à 16 000 Hz = 3 876,08 s, identique à la durée
donnée par `ffprobe`. Le décodage prend environ 6 s.

**Compromis.**
- Mémoire : UC3 occupe environ 248 Mo en `float32` (≈ 740 Mo pour 3 h).
  `int16` diviserait par deux ; une lecture par blocs serait la solution
  pour de très longs fichiers.
- Le WAV transite en mémoire (deux copies brièvement).
- Le mono perd l'information stéréo, sans conséquence pour le silence.

### T-6.2 — Énergie RMS en dBFS et premier graphique (terminée)

**Pourquoi pas les échantillons seuls ?** Un échantillon oscille entre positif
et négatif et passe par zéro plusieurs centaines de fois par seconde, même
pour un son fort. Il faut résumer un petit paquet d'échantillons par une
valeur qui mesure l'énergie.

**RMS (*root mean square*).** Pour une fenêtre de `N` échantillons `x` :
`RMS = sqrt(moyenne(x²))`. On élève au carré (le signe disparaît), on
moyenne (énergie moyenne), puis on prend la racine (retour à l'unité
d'amplitude). Un sinus d'amplitude `A` a un RMS de `A / √2`.

**Décibels et dBFS.** `dBFS = 20 · log10(RMS)`. Le logarithme convient à
l'oreille, qui perçoit les rapports de niveau plutôt que les différences :
- diviser l'amplitude par 2 retire environ 6 dB ;
- 0 dBFS est la référence (RMS = 1,0) ; un sinus pleine échelle vaut
  −3 dBFS ; plus on descend, plus c'est faible ;
- le silence numérique (RMS = 0) donnerait −∞ : le code le ramène à
  −120 dBFS (`SILENCE_FLOOR_DBFS`).

**Taille de fenêtre** (50 ms par défaut, `core/loudness.py`). Fenêtres
consécutives, sans recouvrement ; à 16 kHz, 50 ms = 800 échantillons.
- Trop courte (quelques ms) : la courbe suit les oscillations d'une
  note, elle devient bruitée.
- Trop longue (plusieurs secondes) : elle lisse tout et un silence bref
  disparaît.
- 50 ms est un compromis : assez fin pour situer une coupe à l'ordre de
  la dizaine de millisecondes, assez large pour lisser les oscillations.
  Il se règle (`rms_dbfs(signal, window_seconds)`) et sera exploré en T-6.3.
- Une fenêtre finale incomplète est ignorée.

**Calcul.** `reshape(count, window)` range le signal en une ligne par
fenêtre ; `np.mean(frames**2, axis=1)` calcule tout d'un coup, sans boucle
Python. Le calcul se fait en `float64` pour éviter les pertes de précision.

**Graphique** (`adapters/plotadapter.py`, outil d'exploration, pas une
commande de `ytparser`) :

```powershell
uv run python -m ytparser.adapters.plotadapter tests\fixtures\UC3.mp3 output\analyse\UC3-rms.png
```

En haut, la forme d'onde (enveloppe des pics par paquet) ; en bas, la
courbe RMS en dBFS.

**Lecture sur UC3 (3 876 s).** On voit une trentaine de « creux » qui
plongent sous −60 dBFS, répartis régulièrement ; entre eux, la musique se
tient entre −30 et −5 dBFS. Chaque creux est une frontière probable entre
deux morceaux. Les creux ont des profondeurs variables (de −60 à plus de
−90 dBFS) et des largeurs variables : c'est ce qui rendra le choix du
seuil en T-6.3 délicat. Le début et la fin du fichier sont aussi silencieux.

**Variante avec la tracklist** : un quatrième argument (`TRACKLIST.yaml`)
trace en vert le début de chaque piste (sauf la première), pour comparer
la courbe aux frontières attendues :

```powershell
uv run python -m ytparser.adapters.plotadapter tests\fixtures\UC1.mp3 output\analyse\UC1-rms-pistes.png 0.05 tests\fixtures\UC1.yaml
```

Sur UC1, certaines frontières tombent sur un creux net (113, 217, 738, 858,
1 085, 2 350 s...), d'autres sont décalées de quelques secondes par rapport
au creux, et beaucoup (383, 581, 970, 1 365 s...) n'en montrent aucun.

### T-6.3 — Détection de silence (terminée)

**Principe** (`core/silence.py`, fonction pure). On part de la courbe RMS
(T-6.2) et on cherche les séquences de fenêtres dont le niveau reste
**strictement sous un seuil** pendant au moins une **durée minimale**.
Chaque séquence est un `Silence(start, end)` ; le point de coupe proposé est
son **milieu** (`cut_points`), car la vraie frontière se trouve quelque part
dans l'intervalle de calme.

**Algorithme.** `quiet = dbfs < seuil` donne un tableau de booléens. On
l'entoure de zéros et on calcule `np.diff` : +1 marque le début d'une
séquence silencieuse, −1 sa fin. On apparie ces repères sans boucle sur les
échantillons, puis on écarte les séquences plus courtes que la durée minimale.

**Deux paramètres, deux rôles.**
- Le **seuil** dit « à partir de quel niveau c'est du silence » (−50 dBFS par
  défaut). Trop haut : des passages calmes sont pris pour des silences.
  Trop bas : de vrais silences, imparfaits (bruit de fond, queue de
  réverbération), ne descendent jamais jusque-là.
- La **durée minimale** (1 s par défaut) écarte les creux brefs à l'intérieur
  d'un morceau (respiration, pause d'une mesure). Trop longue : on rate les
  enchaînements courts.

**Pourquoi un seuil fixe échoue parfois.** Le silence entre deux morceaux
n'a pas toujours le même niveau : il dépend du mastering, du bruit de fond
de chaque source et de la façon dont l'auteur de la compilation a enchaîné.
Un morceau très calme peut aussi rester sous le seuil sans être un silence.
Un seuil unique ne peut donc pas convenir à tous les fichiers.

**Expériences** (fenêtre 50 ms ; UC1 : 21 frontières dans `UC1.yaml`,
« retrouvée » = point détecté à moins de 5 s) :

| Seuil | Durée min. | UC1 : points | UC1 : retrouvées | UC3 : points |
|---|---|---|---|---|
| −70 | 0,3 s | 4 | 1/21 | 17 |
| −60 | 1,0 s | 4 | 1/21 | 23 |
| −50 | 0,3 s | 37 | 4/21 | 36 |
| −50 | 1,0 s | 17 | 2/21 | 26 |
| −50 | 2,0 s | 7 | 1/21 | 23 |
| −40 | 1,0 s | 59 | 8/21 | 34 |
| −40 | 2,0 s | 25 | 5/21 | 32 |

**Lecture.**
- **UC3** : avec −50 dBFS et 1 s, on trouve 26 silences, dont ceux du début
  et de la fin du fichier. Après le filtre de T-6.4 (voir ci-dessous), cela
  donne 22 pistes. **Correction** : j'avais d'abord rapproché ce compte des
  27 pistes du dossier `output/Lofi Japan/`, mais ce dossier vient d'une
  autre vidéo (32 fichiers, environ 10 950 s). La comparaison n'avait donc
  aucune valeur. Il n'existe pas de tracklist de référence pour UC3 : ses
  positions ne sont pas vérifiées.
- **UC1** : la détection est très mauvaise. Abaisser le seuil trouve peu
  de points ; le monter en trouve beaucoup mais la plupart sont faux
  (−40 dBFS, 1 s : 59 points pour 21 frontières). Les enchaînements sans
  silence et les passages calmes à l'intérieur des morceaux, vus sur le
  graphique de T-6.2, l'expliquent. Même quand une frontière est retrouvée,
  l'écart moyen est de 0,8 à 3,6 s.
- Conclusion : la détection par silence convient à des compilations avec de
  vrais silences, pas à des mixes continus (UC1). C'est précisément ce
  que l'affinage du jalon 7 (changement spectral) devra compenser.

### T-6.4 — Repli dans `plan` (terminée)

**Quand ?** `plan` essaie d'abord chapitres, description, puis commentaires
(`select_source`). Si aucun ne fournit au moins 2 timestamps, `select_source`
lève `NoTimestampsError` (sous-classe de `ValueError`, pour ne pas casser le
code existant). La CLI l'attrape et bascule sur le silence. Un choix manuel
`--comment N` ne déclenche pas le repli : l'utilisateur a demandé une source
précise.

**Que fait le repli ?**
1. Avertissement (stderr, jaune) : le résultat est approximatif.
2. Téléchargement de l'audio en M4A dans un dossier temporaire (le repli est
   le seul cas où `plan` télécharge ; il est supprimé ensuite).
3. `load_signal` → `rms_dbfs` (50 ms) → `detect_silences` (−50 dBFS, 1 s)
   → `cut_points` (milieux).
4. `build_tracklist_from_cut_points` (`core/plan.py`, pur) : première piste à 0,
   un point de coupe devient un début de piste, titres `Titre N`, artiste
   `--artist` ou `Artiste inconnu`. La durée utilisée est celle du fichier
   décodé, pas celle annoncée par YouTube.

**Filtre de pistes trop courtes.** Un point à moins de 20 s du début de la
piste précédente ou de la fin est ignoré (`MIN_TRACK_SECONDS`) : c'est
presque toujours un creux interne ou un silence final, pas un morceau. Ce
seuil est un choix arbitraire, ajustable.

**Résultat sur UC3** (par les fonctions du cœur, sans réseau) : 22 pistes de
136 à 226 s. Plausible pour des morceaux de musique, mais les positions n'ont
pas pu être comparées à une référence. Les durées se répètent
(147, 170, 183, 196, 160, 226, 186, 164, 136, … puis 160, 226, 186, 164,
136 …) : à vérifier à l'écoute, il se peut que le contenu boucle.
Le test CLI du repli utilise un signal synthétique ; le parcours complet avec
téléchargement YouTube n'a pas été exécuté ici.

**Limites.** `auto` n'a pas ce repli : il échoue toujours sans timestamps.
Le fichier produit est à relire avant `cut`, comme toute tracklist de `plan`.

### T-6.5 — Précision (terminée)

**Protocole.** UC1 est le seul fichier avec une référence (`UC1.yaml`,
21 frontières). Cette référence vient des timestamps YouTube, eux-mêmes
approximatifs : l'écart mesuré mélange l'erreur du détecteur et celle de la
référence. Une frontière est « retrouvée » si un point de coupe se trouve à
moins de 10 s ; l'écart est la distance au point le plus proche.

| Seuil | Durée min. | Points | Retrouvées | Écart moyen | Médian | Max | Points à > 10 s |
|---|---|---|---|---|---|---|---|
| −50 | 1,0 s | 17 | 3/21 | 3,3 s | 1,6 s | 8,0 s | 13 |
| −40 | 1,0 s | 59 | 9/21 | 1,8 s | 1,1 s | 9,0 s | 42 |
| −40 | 0,5 s | 128 | 10/21 | 1,6 s | 1,1 s | 9,0 s | 96 |

**Lecture.**
- Quand une frontière est retrouvée, l'écart typique est d'environ 1 s,
  compatible avec l'imprécision des timestamps.
- Mais seulement 3 à 10 frontières sur 21 sont retrouvées, et les points
  faux sont nombreux : 13 sur 17 à −50 dBFS, 42 sur 59 à −40 dBFS. Monter la
  sensibilité fait gagner du rappel mais coûte beaucoup de précision.
- Frontières retrouvées à −40 dBFS : vers 113, 217, 383, 581, 738, 858, 969,
  1 363 et 2 776 s.

**Limites observées.**
- **Musique continue / enchaînements** : pas de creux d'énergie, donc rien à
  détecter (UC1).
- **Passages calmes** à l'intérieur d'un morceau : faux positifs.
- **Fondus** : l'énergie baisse lentement, le seuil est franchi tard et le
  milieu du silence est décalé par rapport à la vraie frontière.
- **Seuil fixe** : voir T-6.3.
- Sur UC3, aucune mesure de précision possible faute de référence.

Ces limites motivent le jalon 7 : recaler des timestamps existants sur un
creux ou un changement spectral proche, plutôt que de chercher les
frontières seul.

## 9. Analyse spectrale (Jalon 7 — affinage hybride)

### T-7.1 — FFT et spectrogramme (terminée)

**Du temps aux fréquences.** Un échantillon donne l'amplitude à un instant ;
il ne dit pas *quelles notes* sonnent. La **transformée de Fourier** exprime
un morceau de signal comme une somme de sinusoïdes de fréquences différentes
et indique l'intensité de chacune. La **FFT** est son algorithme rapide.
Appliquée à un petit paquet d'échantillons (une **trame**), elle donne un
**spectre** : une intensité par fréquence.

**STFT (*short-time Fourier transform*).** Un spectre unique sur tout le
fichier perdrait le temps. On découpe donc le signal en trames qui se
chevauchent et on calcule un spectre par trame (`core/spectrum.py`, `stft`).
Le résultat est le **spectrogramme** : temps en horizontal, fréquence en
vertical, intensité en couleur.

**Paramètres (à 16 kHz).**
- `n_fft = 1024` : 1 024 échantillons par trame, soit 64 ms.
  Résolution en fréquence = `fs / n_fft` = 15,6 Hz par case.
- `hop = 256` : une trame toutes les 16 ms (recouvrement de 75 %).
- Compromis **temps / fréquence** : une trame longue sépare mieux les notes
  voisines mais étale les attaques dans le temps ; une trame courte fait
  l'inverse. On ne peut pas avoir les deux (principe d'incertitude).
- Axe des fréquences de 0 à 8 kHz (Nyquist, voir T-6.1), 513 cases.

**Fenêtrage.** On multiplie chaque trame par une fenêtre de Hann, qui tend
vers 0 aux bords. Sans elle, couper brutalement le signal crée de fausses
fréquences réparties partout (**fuite spectrale**). `np.fft.rfft` suit, avec
`rfft` car le signal est réel : on ne garde que les fréquences positives.
`sliding_window_view` fournit les trames sans copie mémoire.

**Échelle.** Magnitude convertie en dB relatifs au maximum de l'extrait, avec
un plancher à −120 dB. Sans échelle logarithmique, seules les composantes
les plus fortes seraient visibles.

**Outil d'exploration** (`adapters/spectrogramadapter.py`) :

```powershell
uv run python -m ytparser.adapters.spectrogramadapter tests\fixtures\UC1.mp3 output\analyse\UC1-spectro-383.png 353 413 tests\fixtures\UC1.yaml
```

Il trace le spectrogramme, la courbe RMS alignée dessous, et les frontières
du YAML en vert.

**Comment lire l'image.** Les lignes horizontales brillantes sont des notes
tenues (une note donne un fondamental et ses harmoniques, empilés à des
multiples de sa fréquence). Les traits verticaux sont des attaques
(percussions, notes pincées) : large bande, très brèves. Un fondu apparaît
comme une zone qui s'éteint progressivement.

**Observations sur UC1.**
- **Frontière à 383 s** (sans silence : la courbe RMS ne descend qu'à −55 dBFS,
  non détectée comme silence). Sur le spectrogramme, la texture change net
  à 383 s : avant, un son large bande avec beaucoup d'attaques ; après, des
  notes tenues propres, concentrées sous 2 kHz. Le YAML tombe à environ 0,2 s
  de ce changement. **L'énergie ne voit presque rien ; le spectre, si.**
- **Frontière à 738 s** : le YAML indique 738 s, mais l'ancien morceau
  s'éteint par un long fondu (de 718 à 738 s), suivi d'un passage presque
  silencieux jusqu'à 743 s, où la nouvelle musique démarre franchement
  (attaque large bande, énergie qui remonte). Le début audible du morceau
  semble donc plutôt vers 743 s, soit environ 5 s après le timestamp.
  C'est exactement le décalage que l'affinage doit corriger. Lecture à
  confirmer à l'oreille.

**Réponse de Pedro (2026-11-25).** À l'écoute, la nouvelle musique démarre
vers **12:27 (747 s)**, pas à 743 s ni à 738 s. La première note discrète
(~743 s) précède donc l'installation du morceau (747-756 s), où apparaissent
les harmoniques aiguës et la texture dense. Le spectrogramme situe bien le
changement, mais ce qu'on perçoit comme « début » dépend de la définition
retenue : voir `docs/decisions.md`.

**Question restante.** Autres frontières à zoomer pour préparer le fichier de
référence d'UC1 ?

### T-7.2 — Flux spectral et candidats de coupe (terminée, avec réserves)

**Flux spectral** (`core/spectralchange.py`, `spectral_flux`). On regroupe
le spectre de chaque trame en 64 bandes de fréquences, en dB. Le flux est la
différence absolue moyenne entre deux trames successives : il mesure « de
combien le spectre vient de changer ». C'est la définition classique, utile
pour détecter des **attaques de notes**.

**Problème : trop de pics.** Dans un même morceau, chaque note produit un pic
de flux (courbe grise sur les graphiques). Les vrais changements de morceau
sont noyés parmi eux. Le flux image par image ne convient donc pas tel quel
pour trouver une frontière.

**Courbe de changement** (`spectral_change`). Pour chaque instant `t`, on
compare le **spectre moyen des 3 s qui précèdent** à celui des **3 s qui
suivent**. Dans un morceau, les deux côtés se ressemblent ; au passage de l'un
à l'autre, ils diffèrent. La moyenne lisse les notes individuelles. Les
moyennes sont calculées par sommes cumulées (deux soustractions par instant).
Les instants à moins de 3 s des bords ne sont pas évalués.

**Candidats** (`find_candidates`). Pics de la courbe de changement qui sont
(1) le maximum local sur ±8 s (`min_separation`) et (2) au-dessus de
`médiane + sensibilité × MAD`. La MAD (écart absolu médian) est une mesure de
dispersion peu sensible aux valeurs extrêmes : le seuil s'adapte à chaque
fichier, contrairement au seuil fixe en dBFS du silence.

**Affichage.** Le spectrogramme comporte un troisième panneau : flux (gris),
changement (bleu), candidats (orange pointillé) :

```powershell
uv run python -m ytparser.adapters.spectrogramadapter tests\fixtures\UC1.mp3 output\analyse\UC1-change-383.png 353 413 tests\fixtures\UC1.yaml
```

**Ce qui marche (cas simulés, `tests/core/test_spectralchange.py`).**
- Deux notes de même amplitude (500 Hz puis 2 000 Hz) : l'énergie est
  constante (écart < 0,5 dB), la courbe de changement pique exactement à la
  transition. C'est une transition **sans silence** détectée.
- Un signal stable : aucun candidat.
- Le flux image par image bondit à la trame du changement.

**Fondu enchaîné simulé (10 s).** On obtient **deux candidats, aux bords
du fondu** (15 s et 25 s), et non un au milieu. Raison : l'échelle est en dB,
donc une note encore très faible compte déjà beaucoup (−40 dB suffisent à
déplacer le niveau d'une bande de plusieurs dB). Le changement est maximal
quand la nouvelle note apparaît et quand l'ancienne disparaît. Le milieu du
fondu se situe entre les deux candidats. Ce comportement est inscrit dans le
test.

**Ce qui ne marche pas encore (UC1, vraie musique).**
- **Frontière à 383 s** : la courbe ne montre pas de pic net à cet endroit,
  alors que le spectrogramme change visiblement. Les pics les plus proches
  sont avant la frontière (vers 357 s et 380 s).
- **Frontière à 738 s** : le pic principal est à **719 s** (l'ancien morceau
  perd ses attaques larges bande), pas à 743 s (remontée d'énergie) ni à
  747 s (début perçu par Pedro). La courbe réagit à la **disparition** de
  l'ancien morceau plus qu'à l'**arrivée** du nouveau.
- **Comparaison avec le hasard.** Avec `sens = 3` et une fenêtre de 3 s, on
  obtient 121 candidats sur 3 230 s, dont 13 des 21 frontières ont un candidat
  à moins de 10 s. Mais 121 points tirés au hasard en retrouveraient en
  moyenne **11,1 sur 21** (intervalle 7-15). Pour les autres réglages :
  83 candidats → 10 frontières (hasard : 8,5), 54 candidats → 6 (hasard : 5,9).
  **Le détecteur seul ne fait pas mieux que le hasard sur UC1.** Les 24
  réglages testés (bandes 64 ou 256, plancher −80 ou −60 dB, fenêtre 2/3/5 s,
  sensibilité 3 ou 5) n'y changent rien d'essentiel.

**Interprétation (hypothèses à vérifier).**
- Moyennée sur 3 s, la musique varie beaucoup d'un passage à l'autre à
  l'intérieur d'un même morceau (UC1 est un mix « lofi » aux textures
  changeantes) : les vrais changements de morceau ne dépassent pas ces
  variations internes.
- Le regroupement en bandes de 125 Hz efface la structure fine (lignes
  harmoniques) qui distingue visuellement les deux textures à 383 s ;
  passer à 256 bandes n'a toutefois pas amélioré les chiffres.
- Un détecteur isolé n'est pas le bon outil. Le rôle prévu (T-7.3) est de
  **chercher dans une fenêtre autour d'un timestamp existant**, où la question
  devient « où est le changement le plus net dans ±10 s ? ». Cette évaluation
  locale est à faire avec la référence d'UC1 (T-7.4) ; le tableau ci-dessus ne
  la remplace pas.

**Critère « Terminé quand »** : une transition sans silence est détectée sur
cas simulé (même amplitude, fondu). Sur de la vraie musique (UC1), la
détection autonome n'est pas démontrée.

### T-7.3 — Recaler les timestamps (terminée, évaluation en T-7.4)

**Décision de Pedro : viser le début du morceau suivant.** Mieux vaut qu'une
piste commence un peu trop tôt (quelques secondes de quasi-silence en tête)
que de couper la fin du morceau précédent. D'où le paramètre `position`.

**Principe** (`core/refine.py`, fonction pure). Pour chaque frontière du YAML,
on cherche dans une zone de ±30 s (`DEFAULT_RADIUS` ; sur UC1, mesurés à
l'oreille, les timestamps s'écartent de l'audio jusqu'à 28 s) :
1. **Le meilleur creux d'énergie** (volume lissé sur 0,2 s). Un creux compte
   s'il descend d'au moins 12 dB sous le niveau médian de la zone. Le
   « creux » est la zone contiguë à moins de 3 dB de son minimum : il commence
   quand le son de l'ancien morceau s'éteint (`gap_start`) et finit quand le
   son revient (`arrival`). **Score = profondeur (dB) − 0,5 dB × distance (s)
   entre la coupe et le timestamp** (`DISTANCE_PENALTY_DB_PER_SECOND`) : un
   creux lointain l'emporte seulement s'il est nettement plus profond. Prendre
   le plus profond de la zone, sans pénalité, déplaçait la piste 6 d'UC1 de
   27 s à partir d'un rayon de 40 s.
   `coupe = gap_start + position × (arrival − gap_start)` :
   - `position = 1` (défaut) : arrivée du nouveau morceau, ne coupe jamais
     l'ancien ;
   - `position = 0,5` : milieu du creux (la « moyenne » proposée) ;
   - `position = 0` : dès que l'ancien s'éteint.
2. À défaut de creux, **si demandé** (`--refine-spectral`), le candidat de
   changement spectral le plus proche (T-7.2).
3. À défaut, le timestamp est **conservé** : on ne déplace pas sans preuve.

Un creux qui touche le bord de la zone (le son ne revient pas dans les 30 s)
est ignoré : l'arrivée est hors de portée. Un déplacement qui laisserait
moins d'une seconde à une piste est refusé. Début de la première piste et fin
de la dernière ne bougent pas. `plan --refine` écrit un commentaire
`# to check by ear: …` dans le YAML, après le `start` de chaque frontière
déplacée (même de peu) ; une frontière conservée n'en reçoit pas.

**Pourquoi 1 par défaut plutôt que la moyenne.** Une coupe au milieu d'un
creux franc coupe aussi peu l'ancien morceau, mais dans un fondu l'ancien
morceau s'éteint progressivement : tôt dans le creux, on peut encore entendre
sa queue. L'arrivée est le choix le plus sûr pour l'ancien morceau ; son
coût est de garder en tête de piste le silence du creux. Réglable par
`--refine-position`.

**Spectral désactivé par défaut.** T-7.2 a montré que le détecteur spectral
seul ne fait pas mieux que le hasard sur UC1. Sur UC1, il déplacerait
7 frontières sur 22 sans qu'on sache si c'est juste (par exemple 2 010 s →
2 020,8 s, +10,8 s). Il reste disponible mais opt-in, à évaluer en T-7.4.

**Interface** (`plan`) :

```powershell
uv run ytparser plan "URL" --refine [--refine-position 0.5] [--refine-radius 3] [--refine-spectral] -o tracklist.yaml
```

`--refine-radius` (défaut 30 s) borne la distance entre un timestamp et la
transition retenue. Avec des chapitres déjà justes, un rayon de quelques
secondes empêche de recaler sur une pause interne à un morceau.

`--refine` télécharge l'audio (M4A, dossier temporaire), recale, écrit le YAML
recalé dans `-o`, et conserve la tracklist **d'origine** dans
`tracklist.original.yaml` (même dossier). Un tableau des déplacements est
affiché. Sans `--force`, aucun des deux fichiers n'est écrasé. Le recalage
ne s'applique pas au repli par silence (les points y sont déjà issus de
l'audio). Il ne réencode rien : la découpe reste une copie de flux ;
si la précision à l'échantillon près est un jour exigée, c'est une autre
décision (réencodage), non prise ici.

**Résultat sur UC1** (par le cœur, position 1, sans spectral ; référence YAML
YouTube, **pas** la vérité) : 8 frontières déplacées par creux d'énergie,
les 14 autres inchangées. Déplacements : piste 2 +0,9 s, 3 +2,3 s, 4 +1,5 s,
5 +3,0 s, 6 +3,9 s (738 → 741,9 s ; Pedro entend 747 s, le creux se termine
vers 743 s), 7 −7,2 s, 11 −2,8 s, 22 +5,8 s. Le sens et l'ordre de grandeur
sont plausibles (le YAML est en avance), mais **la justesse n'est pas
mesurée** : c'est T-7.4. À noter : à 738 s, le recalage reste ~5 s avant ce que
Pedro perçoit comme début ; selon la définition retenue, c'est une erreur ou
une première note discrète.

**À reprendre.** Décision du 2026-11-26 : on s'en tient à ce recalage ; le
sujet sera rouvert après extension des tests (référence UC1 à l'oreille,
plusieurs frontières), notamment pour viser le début perçu (747 s sur 738 s).

**Limites.** Aucun creux, pas de recalage : les enchaînements sans silence
(6 des 22 frontières d'UC1) restent à l'identique. Un creux interne à un
morceau proche d'une frontière peut attirer la coupe à tort. Les tests
couvrent des signaux simulés (creux franc, fondu long, timestamp en avance ou
en retard, ordre des pistes, trou laissé à la main).

### T-7.4 — Évaluation avant/après (à venir)

## 10. Pour approfondir

- [Présentation officielle de FFmpeg](https://ffmpeg.org/about.html).
- [Documentation de ffmpeg](https://ffmpeg.org/ffmpeg.html) :
  chercher « Streamcopy », « Transcoding », `-ss` et `-accurate_seek`.
- [Documentation de ffprobe](https://ffmpeg.org/ffprobe.html) :
  inspection des flux, des paquets et des trames.
- [Bibliothèques FFmpeg](https://ffmpeg.org/documentation.html) :
  documentation de `libavcodec`, `libavformat` et des autres composants.
- [subprocess.run dans Python](https://docs.python.org/3/library/subprocess.html#subprocess.run).

### Questions pour vérifier sa compréhension

- Pourquoi couper des octets dans une trame compressée n'est-il pas
  équivalent à retirer des échantillons PCM ?
- Pourquoi un réencodage peut-il sélectionner un début situé au milieu
  d'une trame de la source ?
- Pourquoi faut-il distinguer durée du conteneur et contenu sonore ?
- Pourquoi un extrait aux bornes exactes peut-il commencer par un quasi-silence ?
- Quel composant de YtParser doit lancer le programme FFmpeg ?
