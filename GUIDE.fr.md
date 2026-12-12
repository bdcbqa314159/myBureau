# Ton site, mode d'emploi

Tout ce qu'il faut savoir pour voir le site sur ton Mac, le modifier, et
le publier. Aucune connaissance technique supposée.

Tu n'as besoin de rien installer d'autre que ce qui est décrit ici, et
tu ne taperas qu'une seule commande dans ta vie — celle de l'étape 1.

---

## Les deux adresses

Garde-les sous la main — tout le reste du guide en dépend.

| | |
|---|---|
| **la démonstration en ligne**, à regarder tout de suite | <https://bdcbqa314159.github.io/myBureau/> |
| **ton site à toi**, quand ta copie est en place | `Settings → Pages` te donne l'adresse |
| **le dépôt**, d'où tu copieras le site sur ton Mac | <https://github.com/bdcbqa314159/myBureau> |

---

## Ce qu'il faut comprendre d'abord, en trois phrases

Le site **est** un dossier de fichiers. Les dossiers que tu vois sur ton
Mac deviennent les dossiers que les visiteurs voient à l'écran, et les
photos que tu y déposes deviennent les photos des pages.

Il y a donc deux copies : celle sur ton Mac, où tu travailles
tranquillement, et celle en ligne, que tout le monde voit. **Rien de ce
que tu fais sur ton Mac n'apparaît en ligne tant que tu ne l'as pas
publié**, et publier est un bouton.

Tu peux donc tout essayer sans aucun risque.

---

## Étape 1 — installer les deux outils (une seule fois)

### a. Homebrew

Homebrew sert à installer l'outil suivant. Ouvre **Terminal**
(⌘-espace, tape `terminal`, Entrée), colle cette ligne, Entrée, et
suis ce qu'il demande — il te demandera ton mot de passe de session,
c'est normal :

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Ça prend quelques minutes. C'est la seule commande de tout ce guide.

### b. GitHub Desktop

C'est l'application qui fait l'aller-retour entre ton Mac et GitHub,
sans ligne de commande.

1. va sur <https://desktop.github.com>, télécharge, installe
2. ouvre-la, **Sign in to GitHub.com**, connecte-toi avec ton compte
3. menu **File → Clone repository…**, onglet **URL**, et colle l'adresse
   du dépôt dans le premier champ :

```
https://github.com/bdcbqa314159/myBureau
```

4. **Clone**

> Elle te propose aussi la liste de tes dépôts : **myBureau n'y est
> pas**, parce qu'il est pour l'instant sous le compte de Bernardo et
> pas sous le tien. C'est pour ça qu'on passe par l'adresse. Rien
> d'anormal.

Elle te demande où le mettre. L'endroit par défaut (`Documents/GitHub/`)
est parfait. À la fin tu as un dossier `myBureau` dans
`Documents/GitHub/` : c'est le site.

---

## Étape 2 — voir le site

Ouvre le dossier `myBureau` dans le Finder et **double-clique sur
`preview.command`**.

Une fenêtre noire s'ouvre — c'est normal, laisse-la tranquille — puis ton
navigateur ouvre le site.

> **La première fois**, il installe Zola (le programme qui fabrique le
> site) et ça prend une minute. Les fois suivantes c'est immédiat.

> Si macOS dit que le fichier *ne peut pas être ouvert car il provient
> d'un développeur non identifié* : clic droit sur `preview.command` →
> **Ouvrir** → **Ouvrir**. C'est à faire une seule fois.

**Laisse la fenêtre noire ouverte pendant que tu travailles.** Chaque
fois que tu enregistres un fichier, la page se recharge toute seule.

### Le panneau

Deux onglets s'ouvrent, pas un : ton site, et **le panneau**.

Au milieu du panneau, **c'est ton site** — la vraie page, pas un dessin.

> Dans le panneau, **un clic sert à modifier**, pas à ouvrir. Clique une
> icône : elle s'entoure de bleu et ses réglages apparaissent à droite.
> **Double-clique** pour entrer dedans. Attrape-la pour la déplacer.

Tu peux :

- **attraper une icône dans la page et la poser** où tu veux — sa place
  est enregistrée tout de suite, dans les deux langues
- **changer un nom ou un texte** dans la colonne de droite, une langue à
  la fois
- **changer le fond d'écran** d'un bureau : dépose une image sur le carré
  à droite
- **changer l'apparence** de n'importe quoi : dépose une image sur le
  petit carré « apparence ». C'est la seule façon de donner une tête à un
  dossier.
- **créer** un projet ou un dossier : en bas à gauche, choisis **dans
  quel dossier**, puis quoi (des photos, un film, un document, une page,
  un dossier), donne un nom, Créer. Le panneau te dit ce que ça va faire
  avant de le faire.

> **« un document »** ne veut pas dire que le site montrera ton PDF — il
> ne sait pas les afficher. Ça veut dire que l'icône aura l'air d'un
> document. Exporte les pages du PDF en JPEG et dépose-les : ce sont
> elles qu'on verra.

> **Un dossier ne fait pas la même chose partout.** Sur la page
> d'accueil, il a sa propre page — un nouveau bureau — et une place dans
> le bandeau. Rangé dans un autre dossier, il ouvre **sa propre page** :
> son titre, sa description, et ses photos dessous.
- **regarder** une chose plutôt que le bureau où elle est posée : le
  bouton « regarder » au-dessus de la page
- **ranger** : attrape une chose **dans la page** et lâche-la sur un
  dossier — il s'entoure de vert quand il peut la prendre. Ça marche
  aussi depuis la liste de gauche. Tout part avec — les deux langues, les photos, ce qu'il y a
  dedans. Son adresse change.
- **jeter** : le bouton rouge en bas à droite. Annuler la ramène.
- **un film** : dépose la vidéo sur « le film », et une image sur
  « l'affiche » — c'est l'image qu'on voit avant de lancer.

> Chaque case ne prend qu'une sorte de fichier. Si tu te trompes, le
> panneau te dit où il fallait la déposer. Et si le site ne sait pas
> montrer ton fichier — un PDF, un .psd — il te dit quoi faire à la
> place.
- **cliquer un projet** pour voir ses photos
- **déposer des photos** dessus : elles sont numérotées toutes seules.
  La première est l'icône du projet.

> **Tu peux déposer tes fichiers d'origine, tels qu'ils sortent de
> l'appareil.** Une photo trop grande pour n'importe quel écran est
> réduite à 3200 px au moment où tu la déposes — le site n'en affiche
> jamais plus de 2400, et garder le reste alourdirait ton dossier pour
> rien. Le panneau te le dit quand il le fait. **Ton fichier d'origine
> ne bouge pas** : il reste là où tu l'as pris, et une copie part dans
> la corbeille du panneau.
- **réordonner** les photos en les faisant glisser
- **Annuler** : reprend la dernière chose faite, même une photo jetée

Tout ce que fait le panneau, tu peux aussi le faire à la main dans les
fichiers — c'est le même dossier `content/`. Si tu modifies un fichier
dans TextEdit, le panneau s'en aperçoit et se met à jour.

> Le panneau ne marche que sur ton Mac, pendant que la fenêtre noire est
> ouverte. Il ne touche jamais au site en ligne.

Pour arrêter : clique dans la fenêtre noire et fais **Ctrl-C**, ou ferme
simplement la fenêtre.

---

## Étape 3 — modifier le site

Tout se passe dans `Documents/GitHub/myBureau/content/`. Il n'y a rien à
comprendre d'autre que ça.

### Avec quoi ouvrir les fichiers `.md`

**TextEdit**, qui est déjà sur ton Mac : clic droit sur le fichier →
**Ouvrir avec → TextEdit**. Aucune application à installer.

### Déposer une vidéo

Choisis le projet, puis dépose le fichier sur la case **« le film »**.

Pendant que tu fais glisser le fichier, **seules les cases qui peuvent le
recevoir s'allument** — une vidéo n'éclaire que la case du film, une image
n'éclaire que les photos et l'affiche. Celle qui est sous ton curseur est
encadrée en bleu : c'est celle qui prendra le fichier.

Quand c'est fait, la case **montre une image du film** et une ligne verte
dit son nom. S'il n'y a pas de changement visible, le fichier n'est pas
passé — regarde le message en bas du panneau.

> **L'affiche se fait toute seule.** La première image du film devient son
> affiche : c'est ce qu'on voit sur le bureau comme icône, et dans la
> fenêtre avant d'appuyer sur lecture. Tu peux en choisir une autre en
> déposant une image sur « l'affiche » — à partir de là c'est la tienne,
> et changer le film n'y touchera plus.
>
> Une exception : les `.webm`. macOS ne sait pas en lire une image, donc
> pour ceux-là il faut déposer l'affiche toi-même. Les `.mp4` et `.mov`
> marchent tout seuls.

### Des fichiers pour t'entraîner

Avant de toucher à tes vraies photos : le dossier **`kit/`** contient des
fichiers faits exprès pour ça — des images de toutes les formes, deux
fonds d'écran, des portraits pour `about me.txt`, un PDF de quatre pages,
deux petites vidéos.

Tire-les dans le panneau, casse tout, appuie sur **Annuler**. Rien de ce
qui est dans `kit/` n'apparaît sur le site : c'est un bac à sable.

Il y a même un dossier `kit/wrong/` avec des fichiers qui **mentent** sur
ce qu'ils sont — un PDF renommé en `.jpg`, par exemple. Le panneau doit
les refuser en t'expliquant pourquoi. C'est normal, et c'est fait pour.

### Ajouter un projet

**Dans le panneau : clic droit sur le bureau, à l'endroit où tu veux
que la chose se pose.** Un petit menu s'ouvre et ne propose que ce qui
a le droit d'exister là — une photo, un film, une page dans un bureau ;
un dossier sur la page d'accueil. Choisis, et la chose arrive sous ton
curseur, avec son nom à remplir.

C'est tout. Pas de fichier à créer, pas de `x` et `y` à recopier, pas
de langue à oublier : les deux versions sont écrites ensemble.

#### À la main, si tu préfères le Finder

Ça marche toujours, et c'est utile à savoir le jour où le panneau ne
démarre pas. **Duplique un projet qui existe déjà** : dans le Finder,
va dans `content/da/`, clic droit sur un dossier de projet →
**Dupliquer** (⌘-D), puis :

1. renomme le dossier (`mon-projet`, sans accent ni espace)
2. jette les images qui étaient dedans, dépose les tiennes
3. ouvre `index.md` **et** `index.en.md` — il y en a un par langue — et
   change le titre entre les guillemets dans les deux
4. dans les deux, change aussi les deux nombres `x` et `y` : le dossier
   dupliqué a gardé ceux de l'original, et sans ça la nouvelle icône se
   pose exactement sur celle que tu as dupliquée

Le projet apparaît sur le bureau et a sa page.

> **L'ordre fait la mise en page, et c'est toi qui le décides.** La
> première image ouvre la page en grand, toute la largeur. Les
> suivantes se rangent deux par deux, avec de l'air autour.
>
> Pour changer l'ordre : choisis le projet dans le panneau et **fais
> glisser les photos dans la liste**. Rien n'est renommé — tes noms de
> fichiers restent les tiens, et l'ordre est noté à côté. Avant, il
> fallait renommer `03.jpg` en `01.jpg`, ce qui écrasait le nom que tu
> avais donné et, pire, ne changeait pas toujours la page.
>
> Une image verticale n'est jamais coupée — elle est simplement limitée
> en hauteur pour qu'on voie la suite de la page sans faire défiler
> pendant dix secondes.

> **Pourquoi dupliquer plutôt que créer.** Un fichier créé de zéro dans
> TextEdit arrive en texte enrichi et s'enregistre en `index.md.txt` —
> dans les deux cas le dossier n'apparaît pas du tout sur le site, sans
> aucun message d'erreur. Le dossier dupliqué, lui, est déjà correct.
> Si tu y tiens, le contenu minimum d'un `index.md` est :

```
+++
title = "mon projet.jpg"
+++
```

### L'icône d'un projet, c'est le projet

Tu n'as rien à faire : **l'icône d'un projet est sa première image.** Le
calendrier montre le calendrier, la brochure montre sa couverture. Le
bureau se remplit de ton travail et pas de petits dessins gris.

Tant que tu n'as rien choisi, c'est la première photo qui sert
d'icône. **Pour en choisir une autre, le panneau propose trois cases**,
et une seule peut être remplie à la fois :

| la case | ce qu'elle prend |
|---|---|
| **un dossier** | un de nos quatre dessins, ou un dessin à toi |
| **une photo** | une image que tu déposes |
| **un GIF** | une image qui bouge |

Choisir l'une efface les deux autres — il n'y a jamais deux réponses à
« à quoi ça ressemble ».

**Un dossier de la page d'accueil n'a que la première case.** Un
dossier est un dossier : lui donner la tête d'une photo, ce serait
mentir sur ce que c'est. Mais le dessin peut être le tien.

**La taille de ton fichier n'a pas d'importance.** Ton dessin est posé
exactement là où les nôtres sont posés, donc il arrive sur le bureau à
la même taille qu'eux, quelles que soient ses dimensions — inutile de
le redimensionner avant. Le transparent autour d'un PNG reste
transparent.

À la main, ça marche aussi : mets dans le dossier un fichier appelé
**`icon`** :

```
mon-projet/
  icon.png        ← l'icône, et elle n'apparaît pas dans le projet
  01.jpg
  02.jpg
  index.md
```

Une image nommée `icon` sert d'icône et **n'est jamais montrée** parmi
les photos du projet. C'est aussi comme ça qu'on donne une texture à un
dossier — le léopard, le croco — en mettant un `icon.png` à côté de son
`_index.md`.

> **Trois autres noms sont réservés** — `poster`, `wallpaper` et
> `about` — mais **seulement dans un projet** : l'affiche d'un film, le
> fond d'écran d'un bureau, ton portrait. Sur **pellicules** et sur
> **travail sélectionné**, ces noms ne veulent rien dire : une photo
> que tu appelles `poster.jpg` y est une photo comme les autres. Seul
> `icon` reste réservé partout.

> S'il n'y a aucune image dans le dossier, c'est la fin du titre qui
> décide : `.jpg` donne une photo, `.mov` une pellicule, le reste un
> document.


> **Une icône qui bouge.** Si ton `icon` est un **GIF animé**, il
> s'anime sur le bureau. C'est fait pour les travaux qui n'ont rien à
> montrer autrement — un dossier de vingt pages, un PDF dense : quelques
> pages qui défilent en boucle, et le clic ouvre le document comme
> d'habitude.
>
> Le fichier est copié tel quel, sans être redimensionné, donc garde-le
> petit : quelques images, pas une vidéo déguisée.

**En fabriquer un à partir de tes images.** Dans la fenêtre noire :

```
python3 tools/gif.py mon-dossier/icon.gif mon-dossier/01.jpg mon-dossier/02.jpg
```

Mets autant d'images que tu veux, dans l'ordre où elles doivent passer.
Quatre suffisent largement.

> **Tes images n'ont pas besoin d'avoir la même forme.** Un GIF n'a
> qu'un seul cadre pour toutes ses images, alors **c'est la première qui
> donne la forme** : les suivantes sont recadrées dessus, centrées,
> jamais déformées. Mets donc en premier celle dont la forme te
> convient — et si tu veux tout voir de chacune, prends des images de
> même format.

> **Ça demande ffmpeg**, qui n'est pas installé par défaut. Si la
> commande te dit qu'il manque, colle ceci une fois pour toutes :
>
> ```
> brew install ffmpeg
> ```
>
> Tant que tu ne fabriques pas de GIF, tu n'en as pas besoin.

Un exemple tout fait t'attend dans **`kit/icons/icon-loop.gif`** : tu
peux le glisser dans un projet pour voir l'effet avant de faire le
tien.


### Ce qui se passe quand on clique

Une seule règle : **un clic montre la chose**, il ne t'emmène pas
ailleurs. La photo s'ouvre sur le bureau, en grand et **sans cadre
autour** — comme la barre d'espace sur un Mac. Échap la referme, ou un
clic à côté. Et un clic **sur la photo** ouvre la vraie page du projet,
si tu veux aller plus loin.

Le film, lui, garde son cadre : il a ses boutons, et le texte écrit à
côté de lui.

Deux exceptions, et elles tombent toutes seules :

- un dossier qui contient une **vidéo** est un film : il s'ouvre comme un
  film, avec ton texte à côté — sauf si tu demandes sa page, voir plus bas
- un dossier **sans aucune image** n'a rien à montrer en aperçu : il va
  directement à sa page
- un dossier qui contient un **PDF** est un dossier à lire : il va
  directement à sa page, où le PDF s'affiche en grand — voir juste en
  dessous

#### Si un projet mérite sa page tout de suite

Certains projets ne se regardent pas en petit. Une ligne le dit :

```
+++
title = "grocery list.png"

[extra]
opens = "page"
+++
```

Rien du tout, et c'est l'aperçu qui s'ouvre.

> Ça marche aussi pour une vidéo. `opens = "page"` sur un film l'envoie
> sur sa page, où la vidéo s'affiche en grand avec les photos en dessous
> — pratique pour un projet qui a beaucoup à raconter.

#### Un dossier PDF — une brochure, un book, un dossier de presse

Pose le `.pdf` dans le dossier du projet. C'est tout : la page du projet
l'affiche **en grand, directement dans la page**. Personne ne le
télécharge — rien sur le site ne propose le fichier, on le lit sur place.

```
content/da/grocery/
    index.md
    index.en.md
    grocery.pdf       ← s'affiche en grand dans la page
    01.jpg            ← la couverture : c'est l'icône sur le bureau
```

Les images que tu mets à côté viennent **sous** le PDF, et la première
sert d'icône — donc mets la couverture en `01.jpg` et l'icône est la
couverture.

Depuis le panneau : **Nouveau → un dossier PDF**, puis dépose le PDF dans
la case « le dossier ».

> **Un film ou un dossier, pas les deux.** Un projet qui contient une
> vidéo s'ouvre comme un film, et un film ne montre pas de PDF. Si tu as
> les deux, fais-en deux projets — le panneau te le dira si tu essaies.

> La barre d'outils du lecteur PDF (avec son bouton de téléchargement)
> appartient au navigateur, pas au site. Chrome et Safari la cachent quand
> on le leur demande, Firefox la garde. Ce n'est pas réglable depuis ici.

### Écrire un texte de présentation

Sous le deuxième `+++`, écris ce que tu veux :

```
+++
title = "mon projet.jpg"
+++

Une série faite en une nuit, à la lumière des phares.
```

### La page pellicules

Dans le panneau, choisis-la et tu vois toutes ses photos : tu peux les
réordonner, en jeter, en déposer de nouvelles. Elle n'a pas de fond
d'écran — c'est une galerie, pas un bureau — et on ne peut rien ranger
dedans à part des photos.

> **Attention à une chose ici** : une image déposée sur pellicules
> rejoint ses photos, même si tu voulais en faire son icône. Pour
> l'icône, c'est la case **« un dossier »** dans ses réglages. Le
> panneau te le rappelle chaque fois qu'une photo arrive, et **Annuler**
> reprend la dernière déposée. C'est pareil pour « travail
> sélectionné » : ces deux-là tiennent leurs photos elles-mêmes.


Celle-là n'est pas un bureau : c'est une galerie. Dépose tes photos à
côté de son `_index.md` et elles apparaissent, en cinq colonnes. Pas de
`index.md` à écrire, pas de dossier par photo.

Un clic sur une photo l'ouvre en grand dans une fenêtre. Échap la ferme.

### La page « travail sélectionné »

Elle tient des photos, comme pellicules — choisis-la dans le panneau et
tu les vois toutes : tu peux en déposer, en jeter, en décrire. Rien
d'autre ne se range dedans.

**Ce qu'elle a de différent, c'est sa page.** Pellicules range ses
photos en colonnes et tu choisis seulement l'ordre. Ici tu choisis
l'endroit : entre dans la page, et chaque photo se déplace à la main.

> **Une photo que tu viens de déposer arrive en bas de la page**, sous
> les autres, à un peu moins de la moitié de la largeur — il faut
> descendre pour la voir. C'est fait exprès : elle ne recouvre rien, et
> elle est assez étroite pour que tu puisses la faire glisser où tu
> veux. À toi de lui donner sa place.

> **Un GIF animé y garde son mouvement.** Les photos sont
> redimensionnées pour le web ; un GIF est copié tel quel, parce que le
> redimensionner en ferait une image fixe. C'est donc son poids
> complet qui part sur le site : si tu en mets un gros, `preview.sh` te
> le dit.

> **Du vide en haut de la page ?** Si tu jettes les photos du haut de ta
> composition, leur place reste vide : les autres ne remontent pas
> toutes seules, parce qu'elles bougeraient les unes dans les autres.
> Le panneau te dit combien il y a de vide et te propose
> **« Resserrer vers le haut »** : toute ta composition remonte d'un
> bloc, sans que rien change de place les unes par rapport aux autres.
> **Annuler** la remet où elle était.

- **attrape une photo** pour la poser ailleurs
- **attrape son coin en bas à droite** pour la rendre plus grande ou
  plus petite
- deux photos peuvent se trouver à la même hauteur, côte à côte

Tout est en pourcentages de la largeur de la page, ce qui veut dire que
ta composition garde ses proportions quelle que soit la taille de la
fenêtre. Sur un téléphone elle ne rétrécit pas jusqu'à l'illisible :
les photos passent en une colonne, chacune garde le côté où tu l'avais
posée et les silences que tu as laissés entre elles.

Rien n'y est cliquable. C'est une page où l'on arrive, où l'on fait
défiler, et c'est tout.

### Ajouter un dossier (un nouveau bureau)

Pareil, mais le fichier s'appelle **`_index.md`** (avec le tiret bas) et
contient une ligne de plus :

```
+++
title = "scénographie"
template = "section.html"
+++
```

Il apparaît sur le bureau **et** dans le bandeau du haut, tout seul.

> **Où tu le mets change ce qu'il fait.** Un dossier posé sur la page
> d'accueil ouvre **un nouveau bureau**, en plein écran, avec son propre
> fond d'écran — c'est le cas de `DA`, `graphic design` et `pellicules`.
> Un dossier rangé *à l'intérieur* d'un de ceux-là ouvre **sa page** :
> fond clair, son titre, le texte que tu écris dans son `_index.md`, et
> ses photos dessous. Pas de fond d'écran, pas de fenêtre — c'est une
> page de projet, comme `grocery list`.

### Changer le fond d'écran d'un bureau

Dépose une image appelée **`wallpaper.jpg`** à côté du `_index.md` du
bureau. C'est tout.

```
content/da/
    _index.md
    _index.en.md
    wallpaper.jpg     ← le fond de ce bureau
```

Rien à écrire, aucun chemin à taper. Elle sert **les deux langues**, et
les dossiers rangés à l'intérieur de ce bureau la reprennent aussi — sauf
si tu leur en donnes une à eux.

> Si tu remplaces une image par une autre et que tu vois encore
> l'ancienne : ton navigateur l'a gardée en mémoire. Recharge en appuyant
> sur **⌘-Maj-R**, ou attends quelques minutes.

### Ta photo dans « about me.txt »

Même principe. Dépose une image appelée **`about.jpg`** à côté du
`_index.md` de la page d'accueil, et elle s'affiche en haut de la fenêtre
`about me.txt`, au-dessus de ton texte.

```
content/
    _index.md
    _index.en.md
    about.jpg         ← ta photo, au-dessus du texte
```

Le texte, c'est ce qui est écrit **sous les `+++`** dans ce même
`_index.md` — et sous les `+++` de `_index.en.md` pour l'anglais. La
photo, elle, sert les deux langues.

Depuis le panneau : **about me.txt** a sa propre ligne dans la colonne de
gauche, sous la page d'accueil. Choisis-la et tu as ta photo et ton texte
— rien d'autre. Double-clique sur son icône dans la page pour voir la
fenêtre telle qu'elle sera.

### Décider où une icône se pose

Optionnel. Sans rien, elle se range sur une grille :

```
+++
title = "mon projet.jpg"

[extra]
x = 40
y = 60
+++
```

`x` et `y` sont des pourcentages : `x = 0` tout à gauche, `x = 100` tout
à droite.

### Décrire une photo pour les personnes qui ne la voient pas

Optionnel, et c'est à toi de l'écrire — personne d'autre ne peut décrire
ta photo :

```
+++
title = "mon projet.jpg"

[extra.alt]
"01.jpg" = "Deux silhouettes sur une plage, au crépuscule."
+++
```

**Depuis le panneau, c'est plus simple** : sous chaque photo il y a une
petite case. Écris ce qu'on voit, et c'est enregistré.

Une description sert **les deux langues** : elle est écrite une fois. Si
tu veux la version anglaise à part, change-la à la main dans
`index.en.md` — le panneau ne touche que la ligne de la photo.

> Sans description, le site dit à un lecteur d'écran qu'il n'y avait rien
> à cet endroit. Dans un portfolio, les photos **sont** le contenu — donc
> ça vaut le quart d'heure.

### Changer la police de tout le site

Choisis la page d'accueil dans le panneau : sous les deux mots du
bandeau, il y a **la police**. Un clic sur un nom et tout le site
change — les titres et tes textes. Les petits caractères de
l'interface, eux, ne bougent pas : ils font partie du décor.

**Et si tu en as trouvé une ailleurs ?** Télécharge-la et dépose le
fichier dans la case. Le panneau accepte les trois formats qu'on
trouve : **.woff2**, **.ttf** (c'est ce que donne Google Fonts) et
**.otf** (c'est ce que donnent les fonderies). Il regarde l'intérieur
du fichier, pas son nom — un `.zip` renommé est refusé tout de suite
plutôt que de casser la page.

Une seule à la fois : la précédente part à la corbeille, et
**Annuler** la ramène.

> **Attention aux droits.** Une police se vend et s'achète comme une
> photo. Le site est public, donc une police déposée ici est publiée
> avec lui — et la plupart des licences de bureau ne le permettent
> pas. Celles que nous fournissons sont libres de ce point de vue.
> Pour une autre, vérifie avant.

> Une police téléchargée n'a souvent qu'une seule graisse. Le
> navigateur fabrique alors le gras lui-même : c'est lisible, un peu
> moins beau qu'un vrai gras dessiné.

### Changer les textes du site lui-même

Les mots qui ne sont pas les tiens — *contact*, *retour à*, les messages
du formulaire — sont tous dans `config.toml`, dans le bloc
`[translations]`. Une ligne par mot.

> **Recevoir les messages du formulaire à ton adresse.** Le formulaire
> passe par un service, **Web3Forms**, qui relaie les messages par
> e-mail. Il faut une clé, à ton nom :
>
> 1. va sur <https://web3forms.com/#start>
> 2. donne **ton adresse e-mail** — c'est là que les messages arriveront
> 3. si on te demande l'adresse du site, mets celle de ton site
>    (`Settings → Pages` te la donne)
> 4. tu reçois une clé par e-mail : une longue suite de lettres et de
>    chiffres
> 5. dans `config.toml`, colle-la entre les guillemets sous
>    `[extra.contact.real]`
>
> **Dès que cette ligne est remplie, les messages t'arrivent** — pas
> besoin d'attendre la mise en ligne. Tant qu'elle est vide, ils vont à
> Bernardo, qui te les transmet.

---

## Étape 4 — publier

> **Sur ta propre copie, Push marche.** Si tu travailles sur une copie
> du dépôt faite depuis ton compte (une *fork*), le dépôt est le tien et
> tu as le droit d'y écrire. Si tu travailles sur le dépôt de Bernardo,
> **Push origin** sera refusé — c'est normal : tu regardes avec
> `preview.command` et tu lui envoies tes remarques.
>
> **Deux réglages, une seule fois**, sur github.com dans TON dépôt —
> GitHub ne les met pas tout seul sur une copie :
>
> 1. onglet **Actions** → le bouton vert *I understand my workflows, go
>    ahead and enable them*
> 2. **Settings → Pages** → *Source* : **GitHub Actions**
>
> C'est tout. Ensuite **GitHub Desktop suffit** : *Commit to main*, puis
> *Push origin*, comme ci-dessous — et ton site se réécrit tout seul.
>
> Ton adresse est `https://TON-COMPTE.github.io/NOM-DU-DÉPÔT/` — tu la
> retrouves toujours dans **Settings → Pages**.
>
> **Si Bernardo t'a préparé une autre branche** (`develop` par exemple)
> et que c'est là que tu travailles, il y a un troisième réglage :
> **Settings**, en haut → *Default branch* → cette branche. C'est **la
> branche par défaut, et elle seule, qui est publiée** : comme ça, les
> mises à jour du moteur n'écrasent jamais ton site.

Dans **GitHub Desktop** :

1. à gauche, la liste de ce que tu as changé — regarde-la, c'est ton
   dernier contrôle
2. en bas à gauche, écris une petite phrase (« nouveau projet janvier »)
3. **Commit to main**
4. en haut, **Push origin**

Attends une à deux minutes : le site en ligne se met à jour tout seul.

> Si tu veux vérifier que ça s'est bien passé : sur github.com, dans le
> dépôt, l'onglet **Actions** montre une coche verte quand c'est publié.
> Une croix rouge veut dire que quelque chose n'allait pas et que **rien
> n'a été publié** — le site en ligne est resté comme avant. Envoie une
> capture à Bernardo.

---

## Quand quelque chose ne va pas

### La fenêtre noire affiche des lignes et le navigateur ne s'ouvre pas

Elle dit `The site did not build` et montre le fichier en cause. Annule
ta dernière modification (⌘-Z dans ton éditeur, ou dans GitHub Desktop :
clic droit sur le fichier → **Discard changes**), et ça repart.

**Le site en ligne n'est pas touché.** Une erreur chez toi reste chez toi.

### La fenêtre noire dit « X thing(s) worth a look »

Ce ne sont **pas** des erreurs : le site fonctionne. Ce sont des lignes
de tes fichiers qui ne font rien. Chaque remarque nomme le fichier, puis
donne la correction sur la ligne `fix:`. Les trois courantes :

| ce qui est écrit | ce que ça veut dire |
|---|---|
| `there is no such file` | le nom d'une icône est mal orthographié |
| `no https://` | un lien vers l'extérieur sans `https://` au début |
| `is not shown on the site` | une image en `.tiff`, `.psd`… — réexporte en JPEG |
| `is not index.md` | le fichier texte du dossier n'est pas nommé exactement `index.md` — le dossier n'est pas sur le site |
| `the same title as` | deux projets portent le même nom, en général un dossier dupliqué dont un seul fichier de langue a été renommé |

### La fenêtre noire dit `Error when parsing front matter`

Ce sont presque toujours les guillemets. Les lignes entre les `+++`
veulent des guillemets droits `"`. Des guillemets courbes `“ ”` — ceux
que tu obtiens en collant un titre depuis un mail, Word ou Pages — et le
site ne se construit plus.

Réécris la ligne en tapant les guillemets toi-même. Si ton éditeur les
transforme en courbes pendant que tu tapes, cherche **Guillemets
typographiques** (*Smart quotes*) dans ses réglages et décoche-le.

### Un dossier que j'ai ajouté n'apparaît nulle part

Son fichier texte n'est pas nommé `index.md`. Affiche les extensions
dans le Finder (**Finder → Réglages → Avancé → Afficher tous les noms
d'extension de fichier**) et regarde : un `index.md.txt` ou un
`index.rtf` ne compte pas. Renomme-le en `index.md`.

### « Couldn't find front matter in … » — le site ne se construit plus

Un fichier `.md` a perdu son en-tête. Un fichier de contenu doit toujours
commencer comme ça :

```
+++
title = "mon projet.jpg"
+++

Le texte, ici.
```

Pour savoir **lequel**, lance :

```
python3 tools/look.py
```

Il te donne le chemin exact et ce qui manque. Le panneau, lui, ne peut
plus créer cette situation : il refuse d'écrire un fichier qui finirait
sans en-tête, et il te dit de quel fichier il parle.

Le plus simple pour réparer : dans GitHub Desktop, fais un clic droit sur
le fichier et **Discard changes**. Tu reviens à la dernière version qui
marchait.

### Le panneau dit qu'il n'écrit plus

> *Le panneau a changé pendant qu'il tournait : il tient encore
> l'ancien code, alors il n'écrit plus rien.*

C'est ce qui arrive quand le site a été mis à jour pendant que le
panneau était ouvert — un **Pull** dans GitHub Desktop, par exemple.
Le panneau a chargé son code en démarrant et il tient toujours
l'ancien ; plutôt que d'écrire tes fichiers avec des règles qui
n'existent plus, il s'arrête.

Rien n'est perdu, et tu peux continuer à regarder ton site. Pour
repartir : ferme la fenêtre noire, double-clique `preview.command`, et
ouvre **la nouvelle adresse** — elle change à chaque fois.

### Un seul panneau à la fois

Si tu lances `preview.command` deux fois, le deuxième te dira qu'un
panneau tourne déjà. C'est voulu : deux panneaux qui écrivent dans le même
dossier finissent par se marcher dessus. Ferme le premier (**Ctrl-C** dans
sa fenêtre) ou utilise celui qui est déjà ouvert.

### Le panneau refuse une photo en disant qu'elle « n'est pas une image »

Ça veut dire que le fichier ne porte pas le bon nom. Un `.pdf` ou une
photo d'iPhone (`.heic`) renommée en `.jpg` **reste** un PDF ou un
`.heic` : changer l'extension ne change pas le fichier.

Avant, le panneau acceptait ce fichier et **le site ne se construisait
plus** — l'erreur arrivait plus tard, loin du geste. Maintenant il le
refuse tout de suite et dit ce que c'est vraiment.

Ouvre le fichier dans **Aperçu**, puis *Fichier ▸ Exporter*, et choisis
JPEG.

### Une photo n'apparaît pas

Son format n'est probablement pas reconnu. Le site affiche `.jpg`,
`.jpeg`, `.png`, `.webp`, `.avif`, `.gif`. Un `.tiff` ou un `.psd` ne
s'affiche pas — réexporte en JPEG.

### J'ai tout cassé

Dans GitHub Desktop, menu **Branch → Discard all changes**. Tu retrouves
exactement l'état de la dernière publication. Rien n'est jamais perdu de
ce qui a été publié.

---

## Ce qu'il ne faut pas faire

- **ne mets jamais dans ce dossier** un document qu'un client t'a envoyé
  (brief, deck, maquette) : ce dépôt est public. Ces fichiers vont dans
  `_ref/`, qui n'est jamais publié.
- ne touche pas aux dossiers `templates/`, `src/`, `static/css/` et
  `tools/` — c'est la mécanique. Si quelque chose doit y changer, c'est
  pour Bernardo.

---

## En résumé

| | |
|---|---|
| voir le site en ligne | <https://bdcbqa314159.github.io/myBureau/> |
| voir le site sur ton Mac | double-clic sur `preview.command` |
| ajouter un projet | duplique un dossier de projet, remplace les images |
| écrire un texte | sous le deuxième `+++` |
| publier | GitHub Desktop → Commit → Push |
| tout annuler | GitHub Desktop → Branch → Discard all changes |
