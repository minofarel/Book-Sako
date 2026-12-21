# Sako — Teasers vidéo de lancement

Teasers vidéo MP4 pour le lancement de la carte **Sako** (fintech pour la
diaspora africaine — comptes, transferts, carte Visa Platinum). Tout est
généré **image par image en Python** (Pillow + numpy), streamé en frames
brutes vers **ffmpeg**, avec une **bande-son originale synthétisée** en numpy.
Aucun logiciel de montage, aucun navigateur, aucune musique préexistante.

## Livrables (`out/`)

| Fichier | Format | Durée | Description |
|---|---|---|---|
| `sako_teaser_9x16.mp4` | 1080×1920 | 29 s | Teaser principal (vertical) |
| `sako_teaser_16x9.mp4` | 1920×1080 | 29 s | Même montage, layouts recalculés (paysage) |
| `sako_teaser_pole_1x1.mp4` | 1080×1080 | 22 s | Déclinaison « pole position » (F1) |
| `sako_music.wav` / `sako_pole_music.wav` | 44.1 kHz stéréo | — | Bandes-son originales |
| `frames_*.jpg` | — | — | Grilles de validation extraites des MP4 livrés |

## Storyboard du teaser principal

1. **0–4 s · Gravure laser** — macro perspective de la carte, métal sombre, un
   stylet lumineux descend le motif (croix d'Agadez), les arêtes scintillent,
   une traînée persiste ; recul sur la carte entière, bande de lumière diagonale.
2. **4–9 s · Révélation par la lumière** — carte dressée dans le noir, une large
   bande diagonale monte et embrase le wordmark « Sako » ; puis macro rasante
   extrême sur les lettres avec glint vertical.
3. **9–19 s · La carte & l'app** — la carte flotte (reflet au sol), titre
   « La carte Sako / VISA PLATINUM », sweep spéculaire, puis elle **se givre**
   derrière la pastille « Bientôt disponible » ; « Connectée à votre app. » avec
   iPhone reconstitué en PIL, 3 écrans (solde 2 480,50 €, liste d'attente,
   transfert Cotonou −200,00 €).
4. **19–29 s · Final** — 5 flashs macro accélérés, « Elle arrive. », logo Sako
   révélé, « BIENTÔT DISPONIBLE · Rejoignez la liste d'attente · sako.app ».

## Bande-son (originale, libre de droits)

Instrumental **desert blues touareg** (~102 BPM, la mineur pentatonique) :
guitare Karplus-Strong, percussions synthétisées (calebasse, djembé, shaker
swingué, claps, basse), et SFX (whoosh, boom, ding cristallin, ticks, laser,
riser). Arc dramaturgique calé sur l'image : mystère → pulsation → groove →
breaks sur les flashs → silence → accord de guitare conclusif.

## Identité respectée

- Palette strictement noir / blanc / gris + un seul accent chaud « champagne »
  (additif, très discret).
- Typographie **Sora** uniquement (titres Bold/ExtraBold, labels capitales
  espacées, tracking manuel caractère par caractère).
- Grain argentique (σ≈6, 4 champs de bruit en rotation) + vignette radiale.
- La carte physique apparaît **floutée** derrière la pastille cadenas
  « Bientôt disponible » dès qu'elle est montrée en produit ; nette seulement
  dans les plans « cinéma » (macro, révélation).

## Structure du code (`src/`)

| Fichier | Rôle |
|---|---|
| `common.py` | Utilitaires : palette, cache de polices, grain, vignette, homographies, sprites de halo, texte tracké, dégradés. |
| `context.py` | Contexte de rendu : chargement des assets, moteur d'éclairage par plaques (`LitCard`), sprites de texte, compositing. |
| `make_assets.py` | **Régénère** `assets/card_sako.png` et `assets/logo_sako_blanc.png` en procédural. |
| `ui.py` | iPhone + écrans d'app (solde, cartes, transfert) + carte à coins arrondis. |
| `seq1..seq4.py` | Les 4 séquences du teaser principal. |
| `render.py` | Orchestrateur : streaming rawvideo → ffmpeg, rendu par chunks, grilles de test. |
| `pole.py` | Le spot 1:1 « pole position » (séquences dédiées + runner). |
| `music.py` | Synthèse des bandes-son (`build`, `build_pole`). |

> **Note sur les assets.** Les **fichiers officiels** sont en place :
> `assets/card_sako.png` (carte 1536×969) et `assets/logo_sako_blanc.png`
> (wordmark « Sako » Montserrat, blanc sur transparent) ; `assets/Sora.ttf` pour
> la typo à l'écran. Le black logo officiel est conservé
> (`Logo_Sako_Montserrat_Noir.png`).
>
> `src/make_assets.py` reste un **générateur de secours** : il régénère une carte
> et un logo procéduraux (croix d'Agadez en pointillisme) mais écrit désormais
> vers `*_procedural.png` afin de **ne jamais écraser** les fichiers officiels.
> Il n'est nécessaire que si les assets officiels manquent.

## Reproduire

```bash
pip install numpy pillow            # + ffmpeg dans le PATH
# assets officiels dans assets/ (card_sako.png, logo_sako_blanc.png, Sora.ttf)
# python3 src/make_assets.py        # SECOURS uniquement -> *_procedural.png
python3 src/music.py out/sako_music.wav 29.1            # bande-son principale
python3 src/music.py out/sako_pole_music.wav 22.0 pole  # bande-son pole
bash scripts_build.sh 9x16 out/sako_teaser_9x16.mp4     # rendu 9:16
bash scripts_build.sh 16x9 out/sako_teaser_16x9.mp4     # rendu 16:9
bash scripts_pole.sh                                    # rendu 1:1

# Grille de frames de test à des instants clés (validation avant rendu complet) :
python3 src/render.py grid 9x16 30,175,300,470,600,865 build/test.jpg
```

Le rendu se fait en **chunks séquentiels** (~300 frames) concaténés puis muxés
(`ffmpeg -c:v ... -c:a aac -shortest`). Les masters sont encodés en CRF 18 puis
ré-encodés en CRF 25 pour des livrables partageables (< 15 Mo).

---

## Tutoriels Mobile Money Bénin (`out/tuto_*`)

Deux enregistrements d'écran iPhone de l'app Sako re-montés « façon démo
produit » (même esprit que la vidéo d'exemple : téléphone sur fond noir,
zooms doux vers chaque bouton, repère de tap).

| Fichier | Durée | Parcours |
|---|---|---|
| `tuto_ajout_9x16.mp4` | 52 s | **Ajouter de l'argent** via MTN MoMo Bénin (réception Bénin → Sako) |
| `tuto_envoi_9x16.mp4` | 43 s | **Envoyer de l'argent** de Sako vers un numéro MTN MoMo au Bénin |
| `tuto_*_music.wav` | — | Bande-son originale de chaque tuto |

Traitements (`src/tuto.py`) :

- **Bandeau « SANDBOX » supprimé** : la barre d'état est reconstruite à chaque
  image (fond échantillonné ligne par ligne, « 9:41 », réseau, wifi, batterie) ;
  le point rouge d'enregistrement d'écran est aussi effacé de la Dynamic Island.
- **Flèches** vertes animées sur chaque bouton à toucher, puis point + onde au
  moment du tap ; traînée pour les défilements.
- **Caméra** : zoom ×1,24 vers la zone touchée, retour au plan large entre deux
  actions ; iPhone dessiné en PIL.
- **Temps morts accélérés** (attente de validation MoMo ×6, hésitations ×3–4).
- Carton final logo Sako (2 s).
- **Contacts anonymisés** (tuto envoi) : dans la liste « Qui reçoit l'argent ? »,
  les 4 vrais contacts sont remplacés par des contacts fictifs (Aïcha Dossou,
  Mariam Zinsou, Rodrigue Akpovi, Sènami Gbaguidi, numéros +229 fictifs),
  redessinés en Sora aux mêmes taille/graisse/couleur, initiales des pastilles
  comprises. Le remplacement suit aussi les animations d'entrée (feuille qui
  monte) et de sortie (push iOS) : décalage retrouvé par corrélation, partie
  encore visible de la page détectée colonne par colonne (`ContactPatch`).

Les gestes (instant, position) sont déclarés dans `CUTS` en haut de
`src/tuto.py` — pour décaler une flèche, modifier ses coordonnées (écran source
1320×2868) puis relancer.

Musique (`src/tuto_music.py`) : groove afro-pop léger ~104 BPM (Do majeur,
I-vi-IV-V), mailloches façon balafon, guitare highlife Karplus-Strong, basse,
kick doux, shaker ; petits clics sur les taps, carillon sur les succès. 100 %
synthétisée, libre de droits.

```bash
bash scripts_tuto.sh            # les deux tutoriels (~4 min sur 4 cœurs)
bash scripts_tuto.sh envoi      # un seul
python3 src/tuto.py ajout prev.png --preview 1.5,5.3,7.6   # planche de contrôle
```

Les rushes sont lus depuis `$SAKO_RUSHES` (dossier contenant les deux MP4 source).
