# Génération de clé RSA, VM et entropie

> 🚧 En cours de rédaction.

## Objectif

Comparer la génération de clés RSA avec une ancienne version non modifiée d'OpenSSL
(1.0.2u) dans deux situations sur la même VM, en ne faisant varier que le moment de la
génération :

- **A (témoin)** : après le boot, une fois `crng init done` présent dans dmesg + 2 minutes ;
  longue campagne dans un seul démarrage.
- **B (démarrage)** : le plus tôt possible au boot ; beaucoup de démarrages, peu de clés
  par démarrage.

Les clés générées ne sont jamais versionnées : seuls les scripts et les statistiques le sont.

## Environnement

| Élément | Version / valeur |
|---|---|
| Hôte | Windows 11 Home 10.0.26200 |
| VirtualBox | 7.2.14r174565 |
| Moteur d'exécution VirtualBox | **NEM (Hyper-V / Windows Hypervisor Platform)** : VT-x non disponible, voir « Remarques » |
| VM | `Crypto` : Debian 13.8 (Trixie), **4 vCPU** (1 à l'origine), 2 Go RAM, démarrage BIOS (grub-pc 2.12-9+deb13u4), port série COM1 → fichier hôte `serial_ttyS0.log` |
| Hôte : CPU / RAM | Intel Core Ultra 7 255HX (8 P-cores + 12 E-cores), 31,4 Go |
| Python (analyse, hôte) | 3.12.10, gmpy2 2.3.2 (GMP 6.3.0) |
| Noyau invité | 6.12.118+deb13-amd64 |
| systemd | 257 (257.13-1~deb13u1) |
| OpenSSL du système (non utilisé pour l'étude) | 3.5.9 (29 Sep 2026) |
| openssh-server | 1:10.0p1-7+deb13u4 |
| NetworkManager | 1.52.1 |
| **OpenSSL de l'étude** | **1.0.2u (20 Dec 2019)**, sources officielles, statique, dans `/opt/openssl-1.0.2` |
| GCC | 14.2.0 (Debian 14.2.0-19) |
| GNU Make | 4.4.1 |
| Perl | 5.40.1 |
| GnuPG | 2.4.7 |
| strace | 6.13 |
| faketime | 0.9.10+2024-06-05+gba9ed5b2-0.6 |

## État de la VM après remise à zéro (04/12/2026)

| Réglage | État initial (anciens essais) | État final |
|---|---|---|
| Snapshot de test | annoncé, mais absent dans VirtualBox | aucun snapshot |
| `VBoxInternal/CPUM/EnableRDRAND` | `0` (sans effet sous NEM : `rdrand` restait visible dans l'invité) | clé supprimée (valeur par défaut) ; `rdrand`/`rdseed` présents dans `/proc/cpuinfo` |
| Ligne de commande du noyau | `quiet splash random.trust_cpu=off random.trust_bootloader=off` | `quiet splash random.trust_cpu=off` (choix méthodologique, identique pour A et B, voir ci-dessous ; copie de l'ancien fichier : `/etc/default/grub.bak-2026-12-04`) |
| `systemd-random-seed.service` | masqué, graine supprimée à chaque boot | démasqué, état `static` (défaut Debian), actif ; `/var/lib/systemd/random-seed` présent |
| `coldboot-entropy.service` + `/usr/local/bin/coldboot_entropy.sh` | activé avant `sysinit.target` | désactivé et supprimé |
| `/var/log/rsa_study/` | 4 runs, 24 fichiers | vidé ; archive sur l'hôte : `archives/rsa_study_ancien_2026-12-04.tar.gz` (SHA-256 `f31349ff8005c1cf1a631ced012fea1dff632bb816b858f47875a3016579c504`, hors git) |
| Réseau | pont sur l'Ethernet Realtek de l'hôte (débranché → pas de réseau) | **nic1 NAT** (`enp0s3`, DHCP 10.0.2.15) + **nic2 host-only** (`enp0s8`, IP fixe 192.168.56.10, profil NM `hostonly`, `never-default`) |
| Accès | console uniquement | SSH par clé ed25519 (`SHA256:JFD5ZB8p+zBiMFipVA0L97sN4O/2ZCSL8Q929zVVa7s`) |
| sudo | avec mot de passe | `vboxuser` sans mot de passe (`/etc/sudoers.d/vboxuser-nopasswd`) : affaiblissement assumé, VM dédiée au projet |
| vCPU | 1 | 4 (avant toutes les campagnes, identique pour A, A-graines et B) |
| Cible de démarrage | `graphical.target` (GNOME) | `multi-user.target` (mode texte) ; `cups`, `cups-browsed` désactivés (extinction de 93 s → quelques secondes) |
| Mises à jour automatiques | — | `unattended-upgrades` absent : aucun paquet ne change pendant l'étude (les timers `apt-daily` ne font que télécharger les listes) |
| Port série | aucun | COM1 (0x3F8, IRQ 4) en mode fichier sur l'hôte (ajouté avant A-graines et B ; absent pendant l'ancien A) |

**Ligne de commande finale du noyau** (A-graines et B) :
`quiet splash random.trust_cpu=off console=tty0 console=ttyS0,115200n8`.
L'ancien A (4 graines) a tourné avec `quiet splash random.trust_cpu=off` (sans console série).

Vérification après redémarrage (avec `quiet splash` seul) : `systemd-random-seed` actif,
aucune unité `coldboot`, `/var/log/rsa_study` vide, `random: crng init done` à **0,000000 s**.

### Choix méthodologique : `random.trust_cpu=off` (permanent, cas A et B)

Avec la configuration par défaut, le noyau crédite RDRAND (visible dans l'invité, voir
« Remarques ») et le CRNG est initialisé dès 0 s : aucun programme ne peut générer avant.
`random.trust_cpu=off` est donc conservé **pour les deux cas** (le moment de la génération
reste la seule variable). Le paramètre `random.trust_bootloader=off` n'est pas remis : en
démarrage BIOS avec grub-pc, aucune graine n'est fournie par le chargeur.

Mesure après redémarrage : `random: crng init done` à **6,10 s** (initialisation par la
jitter entropy du noyau ; `systemd-random-seed` ne termine qu'à 8,18 s). Il s'agit d'un
système volontairement affaibli par rapport au défaut.

## Remarques et résultats surprenants

- **VirtualBox s'exécute au-dessus d'Hyper-V** (`HM: HMR3Init: Attempting fall back to NEM:
  VT-x is not available` dans `VBox.log`). Dans ce mode, le masquage CPUID de RDRAND
  (`EnableRDRAND=0`) n'est pas appliqué : les anciens essais « sans RDRAND » ne l'étaient pas.
- Anciens essais (`trust_cpu=off`, `trust_bootloader=off`, graine supprimée) :
  `crng init done` entre 4,1 et 4,8 s, avant le lancement de l'ancien service (6,3 à 7,3 s).
- Configuration par défaut (RDRAND pris en compte) : `crng init done` dès **0,000000 s**.
- `entropy_avail` vaut constamment 256 : depuis le noyau 5.18 ce compteur n'est plus
  significatif ; il est relevé mais pas interprété.
- OpenSSL 3 refuse les clés RSA < 512 bits (0 clé de 256 bits dans les anciens essais).

## OpenSSL 1.0.2u : vérification, compilation, source d'aléa

**Authenticité de l'archive** (`https://www.openssl.org/source/old/1.0.2/`) :

- SHA-256 `ecd0c6ffb493dd06707d38b14bb4d8c2288bb7033735606569d8f90f89669d16` = valeur publiée.
- Signature GPG valide (`Good signature`, 20/12/2019) par la clé
  `8657 ABB2 60F0 56B1 E519 0839 D9C4 D26D 0E60 4491` (Matt Caswell), présente dans la liste
  officielle `doc/fingerprints.txt` du dépôt GitHub openssl/openssl.

**Compilation** avec GCC 14 : réussie sans modification du code ; 5 avertissements
(`-Warray-bounds`, `-Wstringop-overflow`, `-Warray-parameter`), aucun bloquant.
Bibliothèques statiques uniquement : le binaire n'est lié qu'à la libc (`ldd`).
OpenSSL du système inchangé (`dpkg -V openssl libssl3t64` : aucun fichier modifié).

**Tests** (`make -k test`) : un seul échec, `test_cms`, dû aux certificats de test
expirés (`smrsa1.pem` le 26/05/2023, `smroot.pem` le 15/07/2023). Preuve : sous
`faketime '2020-01-01 12:00:00'`, `make test_cms` → `ALL TESTS SUCCESSFUL`.

**Source d'aléa** (code + strace) :

- `e_os.h:85` : `DEVRANDOM "/dev/urandom","/dev/random","/dev/srandom"` ; aucune
  occurrence de `getrandom` dans tout le code source.
- `crypto/rand/rand_unix.c` (`RAND_poll`) : ouvre les fichiers dans cet ordre en
  `O_NONBLOCK`, `poll()` 10 ms, lit jusqu'à `ENTROPY_NEEDED` = 32 octets ; s'arrête dès que
  32 octets sont obtenus. Ajoute ensuite pid, uid et `time()` (crédités 0).
- `crypto/rand/md_rand.c:401` : `RAND_poll()` appelé une seule fois, à la première demande
  d'aléa du processus (puis le PRNG interne MD/SHA-1 d'OpenSSL produit tout le reste).
- strace de `openssl genrsa 512` : `openat("/dev/urandom", O_RDONLY|O_NOCTTY|O_NONBLOCK)`,
  `poll(..., 10)`, `read(3, ..., 32) = 32`. Le seul `getrandom(8, GRND_NONBLOCK)` vient de la
  glibc au démarrage du processus, pas d'OpenSSL.
- ⚠️ L'outil `openssl` (CLI) lit et réécrit aussi `~/.rnd` (fichier de graine de 1024 octets
  qui persiste d'un lancement et d'un boot à l'autre). Le programme de l'étude n'appelle
  pas `RAND_load_file` / `RAND_write_file` et n'utilise donc que `/dev/urandom`.

**Clés de 256 bits** : acceptées (`genrsa 256` → `Private-Key: (256 bit)`, `RSA key ok`).

## Programme de génération `src/rsagen.c`

Un seul processus génère les clés en boucle (`RSA_generate_key_ex`, e = 65537), lié
statiquement à `/opt/openssl-1.0.2/lib/libcrypto.a` (`src/build.sh` vérifie avec `ldd`
qu'aucune `libcrypto.so` n'est chargée). Sortie : métadonnées `# clé=valeur` et une ligne
`K <bits> <n_hex>` par clé ; jamais p, q ni clé privée. Le fichier de sortie est ouvert en
`O_EXCL` (jamais écrasé) et vidé après chaque clé.

Vérification strace (2 clés par taille) : une seule ouverture de `/dev/urandom`
(`O_NONBLOCK`), `poll` 10 ms, une lecture de 32 octets ; aucun accès à `~/.rnd` ni à
`openssl.cnf`.

### Débit mesuré (VM 4 vCPU, chronométré avec l'horloge de l'hôte)

| Taille | 1 processus | 4 processus en parallèle |
|---|---|---|
| 256 bits | 0,51 ms/clé | ≈ 7 700 clés/s |
| 512 bits | 1,89 ms/clé | ≈ 1 800 clés/s |
| 1024 bits | 7,24 ms/clé | ≈ 540 clés/s |

⚠️ **L'horloge de la VM n'est pas fiable sous Hyper-V (NEM).** Le noyau n'arrive pas à
calibrer le TSC (`tsc: Marking TSC unstable due to could not calculate TSC khz`) et utilise
`acpi_pm`, émulé par VirtualBox. Sous charge, le temps de l'invité ralentit fortement :
4 × 1000 clés de 1024 bits = 7,4 s à l'horloge de l'hôte, mais 0,47 s à celle de l'invité.
Les durées et uptimes mesurés dans la VM sont donc indicatifs ; les débits ci-dessus sont
chronométrés depuis l'hôte.

L'erreur va aussi dans l'autre sens. À chaque boot, le noyau étalonne le TSC sur le PM timer
et la fréquence trouvée varie de **23 MHz à 3,1 GHz** selon le boot (< 100 MHz dans 162 des
507 boots collectés). Quand elle est très basse, l'horloge de l'invité avance trop vite :
dans 15 boots, l'initramfs démarre à « 30 à 78 s » d'uptime alors que l'hôte voit le CRNG prêt
à 17-18 s, comme ailleurs (exemple : boot `56197601…`, `tsc: Detected 22.895 MHz`). Les
colonnes d'uptime des tableaux sont donc en horloge de la VM, à lire avec prudence ; le
classement des graines par rapport au CRNG ne dépend pas de l'horloge (voir « Classement des
graines par rapport au CRNG » ci-dessous).

## Unité statistique : la graine

OpenSSL 1.0.2u lit 32 octets de `/dev/urandom` **une seule fois par processus** ; toutes les
clés d'un processus découlent de cette graine (PRNG interne d'OpenSSL). Les résultats sont
donc comptés **en graines** (processus), le nombre de clés n'étant qu'indicatif.

| Campagne | Graines | Clés | Rôle |
|---|---|---|---|
| A (ancien témoin, 1 boot, `rsagen-2`) | **4** (pid 1884-1887) | 3 000 000 (1 M par taille) | test du PRNG interne d'OpenSSL et du Batch GCD à grande échelle |
| **A-graines** (témoin principal, 1 boot) | 20 000 | 60 000 | même unité que B, même ligne de commande du noyau |
| **B-initramfs** | 1 par boot réussi | 3 par boot | génération le plus tôt possible |
| **B-systemd** | 4 par boot réussi | 12 par boot | point intermédiaire (premier service systemd possible) |

Seuls les fichiers `rsagen-5` sont comptés pour A-graines et B. Les boots `rsagen-3`
(4 graines B-initramfs en parallèle, avant la correction) et `rsagen-4` (sans console série)
sont conservés dans `data/raw/` mais écartés des statistiques.

## Cas B : conception et blocages observés

**Pourquoi l'initramfs et pas un service systemd.** Avec `trust_cpu=off`, `crng init done`
arrive pendant l'initramfs (≈ 2,9 s, temps VM), avant le démarrage de systemd (≈ 4 s) : un
service systemd arrive toujours après l'initialisation. La génération B est donc faite par
`rsagen` dans la phase `init-top` de l'initramfs ; un service systemd très tôt
(`rsa-b-systemd.service`) sert de point intermédiaire.

**Résultat central : la lecture de `/dev/urandom` attend le CRNG.** Dans le noyau 6.12
(`drivers/char/random.c`), `urandom_read_iter()` appelle `try_to_generate_entropy()` si le
CRNG n'est pas prêt ; cette fonction boucle `while (!crng_ready() && !signal_pending(current))`.
Toutes les graines B-initramfs observées sont `seed_vs_crng=pendant`, sans aucun message
`uninitialized urandom read` : aucun programme n'a obtenu d'aléa avant l'initialisation.

**Classement des graines par rapport au CRNG.** `rsagen` (`src/rsagen.c`, l. 263-286) relit
`/dev/kmsg` juste avant et juste après la lecture de `/dev/urandom` et classe la graine
d'après la présence du message `random: crng init done` : déjà présent avant → `apres_init` ;
absent avant, présent après → `pendant` (la lecture a attendu) ; absent après → `avant_init`.
Aux mêmes instants, il relève l'état de `getrandom(1, GRND_NONBLOCK)`, qui ne déclenche pas
la collecte d'entropie. Ce second indicateur n'entre pas dans le classement ; il le recoupe.
Il concorde pour les 22 637 graines où les deux sont relevés (dont les 132 des échecs de
collecte, lues sur la console série) : 22 104 `apres_init` avec `pret` / `pret`, 533 `pendant`
avec `pas_pret(EAGAIN)` / `pret`. Le premier témoin A (rsagen-2) ne relevait pas `getrandom`. Limite : si `crng init done` avait été chassé du tampon circulaire
du noyau, une graine tardive serait classée à tort `avant_init` ; aucune ne l'est.

Vérification du message `uninitialized urandom read` :
- `dmesg` complet (depuis `Linux version`) des **507 boots collectés** : **0** message
  (`crng init done` présent dans les 507) ;
- compteur relevé par `rsagen` lui-même dans `/dev/kmsg` (qui contient tous les niveaux, même
  avec `quiet`) avant et après la lecture de chaque graine : **0** pour les 22 641 graines,
  y compris les 132 des échecs de collecte ;
- pas de `dmesg` pour : l'ancien A (boot `bb1a732a`, non capturé), les 32 échecs de collecte
  et les 272 boots bloqués. Pour ceux-ci on n'a que la console série, où `quiet` masque ce
  message (niveau notice) ; les boots bloqués n'ont de toute façon fini aucune lecture.

**Blocages.** Sous Hyper-V, l'horloge de la VM gèle quand les vCPU travaillent ; la collecte
de jitter entropy, qui dépend des ticks d'horloge, peut alors durer très longtemps :

- 4 `rsagen` en parallèle dans l'initramfs : boots bloqués > 10 min (4/4) ; une touche
  clavier simulée a débloqué 1 boot sur 2 seulement → abandonnée ;
- 1 seul `rsagen` : quand le CRNG devient prêt, c'est **17 à 21 s** après le démarrage de la
  VM (horloge hôte, marqueur `apres_lecture` ; médiane 18 s, 527 boots : 495 réussis + 32
  échecs de collecte) ; sinon, il n'est toujours pas prêt à 90 s. Aucun boot entre les deux :
  la distribution est bimodale ;
- certains blocages surviennent **avant** le script (aucun marqueur sur la console série) :
  ils ne sont pas liés à l'entropie.

**Diagnostic par la console série.** Chaque boot écrit sur COM1 (fichier côté hôte) des
marqueurs `RSAB <étape> uptime=… crng=…` (état testé par `getrandom(1, GRND_NONBLOCK)`,
programme `src/crngstate.c`, qui ne déclenche pas la collecte d'entropie) et `rsagen -m`
y recopie chaque ligne (métadonnées, modules). Étapes : `initramfs_debut`, `avant_lecture`,
`apres_lecture`, `init_top_fin`, `initramfs_fin`, `systemd_debut`, `systemd_fin`,
`collecte_fin`. Pour chaque boot bloqué, le journal `host/campaign_B.log` indique l'étape
atteinte : `avant_script_initramfs`, `avant_lecture_urandom`, `pendant_lecture_urandom`,
`apres_lecture_cle_generee`, `apres_initramfs`.

**Règle de la campagne.** Pas de touche. Si le marqueur `apres_lecture` n'apparaît pas dans
les 90 s (horloge hôte), le boot est compté **bloqué**, la VM est éteinte de force et un
nouveau boot démarre. Un boot bloqué n'a produit aucune clé (la lecture attend) : l'écarter
ne masque aucune clé faible ; tous les boots bloqués sont comptés et déclarés.

**Bilan de la campagne principale** (4 déc. 20:55Z → 5 déc. 13:00Z, 799 boots) :

| Résultat | Boots | Étape atteinte |
|---|---|---|
| réussi (données collectées) | 495 | 484 `complet`, 11 `apres_initramfs(dernier=systemd_fin)` |
| bloqué (CRNG non prêt à 90 s) | 272 | 257 `pendant_lecture_urandom`, 15 `avant_script_initramfs` |
| échec de collecte (CRNG prêt, `rsa_study_done` absent 120 s après) | 32 | 25 `apres_initramfs(dernier=systemd_fin)`, 7 `apres_lecture_cle_generee(dernier=init_top_fin)` |

Les 32 échecs de collecte ont généré leurs clés : leurs modules ne sont connus que par la
console série (`data/raw/B_bloques/`) ; ils entrent dans la recherche de collisions mais sur
des lignes séparées (`B-initramfs-echec_collecte` : 32 graines, toutes `pendant` ;
`B-systemd-echec_collecte` : 100 graines de 25 boots, toutes `apres_init`).

**Durée d'un blocage.** Les 3 boots à attente longue lancés après la campagne n'ont pas
bloqué (CRNG prêt à 17-18 s) et ne mesurent donc rien ; il n'en a pas été relancé. On retient :
un boot sans CRNG après **3600 s** (4 déc., mesure tronquée) et **272 boots > 90 s**.

## Résultats

Tous les tableaux sont dans `results/` (CSV) et les figures dans `results/figures/` (PNG),
produits par `analysis/batch_gcd.py` puis `analysis/tables.py`. Aucun module n'y figure.

### Collisions (étape 6) : toutes les clés ensemble

Doublons exacts puis Batch GCD sur **tous** les modules à la fois (ancien A, A-graines,
B-initramfs, B-systemd et modules des échecs de collecte lus sur la console série), un calcul
par taille : 1 022 637 modules d'étude + 40 du témoin par taille, soit 1 022 677 modules
distincts (73 s à 256 bits, 185 s à 512 bits, 398 s à 1024 bits sur l'hôte).

| Groupe | Boots | Graines | Clés (indicatif) | Graines / CRNG | Graines avec doublon exact | Graines avec facteur commun |
|---|---|---|---|---|---|---|
| A (ancien, rsagen-2) | 1 | 4 | 3 000 000 | 4 après init | 0 | 0 |
| A-graines | 1 | 20 000 | 60 000 | 20 000 après init | 0 | 0 |
| B-initramfs | 501 | 501 | 1 503 | 501 pendant | 0 | 0 |
| B-initramfs, échecs de collecte | 32 | 32 | 96 | 32 pendant | 0 | 0 |
| B-systemd | 501 | 2 004 | 6 012 | 2 004 après init | 0 | 0 |
| B-systemd, échecs de collecte | 25 | 100 | 300 | 100 après init | 0 | 0 |
| **Témoin positif** (synthétique) | — | — | 120 (40 par taille) | — | 0 | **120 / 120** détectés, p·q = n vérifié |

Les 501 boots B comprennent 495 boots de la campagne principale, les 3 boots à attente longue,
2 boots de test rsagen-5 et le boot de A-graines. Lecture : 35 fichiers rsagen-3/4 écartés,
0 ligne de console série corrompue, 0 graine en double.

**Aucune collision** : ni module identique, ni premier partagé, dans aucun groupe ni entre
groupes. Le témoin positif (20 paires partageant un premier, mélangées aux données, à chaque
taille) prouve que la chaîne détecte ce qu'elle doit détecter.

Lecture : sur cette VM et ce noyau, une génération « le plus tôt possible » ne produit pas de
clé faible parce que la lecture de `/dev/urandom` **attend** le CRNG (toutes les graines B-initramfs
sont `pendant`). Le prix est la disponibilité : 272 boots sur 799 restent bloqués plus de 90 s,
et un a dépassé une heure. Portée statistique : 0 graine touchée sur 533 graines B-initramfs
(501 + 32) donne, par la règle de trois, une borne supérieure à 95 % d'environ 3/533 ≈ 0,56 %
pour la proportion de graines B-initramfs en collision ; une proportion plus faible ne peut
pas être exclue par cette étude.

### Messages `uninitialized urandom read`

**0** : dans les `dmesg` complets des 507 boots collectés, et dans le compteur relevé par
rsagen dans `/dev/kmsg` avant et après la lecture de chacune des 22 641 graines (y compris les
132 des échecs de collecte). Pas de `dmesg` pour l'ancien A, les 32 échecs de collecte et les
272 boots bloqués : seule la console série existe, et `quiet` y masque ce message.

### Tests statistiques sur `/dev/urandom` brut (étape 7)

Les tests portent sur l'aléa brut, pas sur les modules.

| Jeu | Origine | Quantité |
|---|---|---|
| début de boot | les 501 captures `head -c 65536 /dev/urandom` de l'initramfs (juste après la graine B-initramfs), concaténées dans l'ordre des boot_id | 32 833 536 octets |
| après boot | boot `37e855be…` : `crng init done` + 120 s (horloge hôte), 501 lectures `head -c 65536` par des processus séparés | 32 833 536 octets |
| flux après boot | `cat /dev/urandom \| dieharder -a -g 200` (octets bruts sur l'entrée standard), boot distinct, `crng init done` + 120 s | sans limite |

**NIST SP 800-22 (STS 2.1.2)** : 250 séquences de 10⁶ bits par jeu (31,25 Mo ; le NIST
conseille au moins 100 séquences de 10⁶ bits pour que les proportions soient interprétables),
188 sous-tests, α = 0,01. **Aucun échec** dans les deux jeux : aucune proportion sous le seuil
imprimé par NIST (242/250 ; excursions aléatoires 148/154 en début de boot, 135/140 après boot,
selon le nombre de séquences ayant assez de cycles), aucune uniformité des p-values < 0,0001.
Voir `results/nist_synthese.csv` et `results/figures/nist_proportions.png`.

**dieharder 3.31.1** : une suite `dieharder -a` avec les paramètres par défaut consomme
≈ **219 Go** (le fichier de 32,8 Mo a été rembobiné 6 667 fois, dès le premier test). Les
résultats sur les fichiers ne sont donc **pas valables** (données réutilisées) et ne sont
pas interprétés. Pour obtenir 219 Go d'aléa de début de boot à raison de 64 Kio par boot, il
faudrait environ 3,3 millions de boots : dieharder ne peut pas comparer les deux moments dans
cette étude. Il est appliqué au seul flux après boot (`results/dieharder_synthese.csv`).

⚠️ **Défaut de l'outil : le générateur `/dev/urandom` intégré à dieharder (`-g 501`) est
défectueux.** Un premier essai sur le flux (`cat /dev/urandom | dieharder -g 200`) s'est arrêté
après 7 tests sans message (cause inconnue, le code de sortie n'avait pas été conservé) ; il a
été remplacé par `-g 501`. Après 17 tests, 5 échouaient avec p = 0 (`parking_lot`, `2dsphere`,
`3dsphere`, `squeeze`, `sums`), tous fondés sur des réels uniformes, alors qu'ils réussissent sur
les fichiers issus de `/dev/urandom`. Contrôle, même source, en parallèle :
`diehard_parking_lot` → p = 0,000 avec `-g 501`, p = 0,873 avec `-g 200`
(`data/stat/apres/controle_g501_vs_g200.txt`). Le run `-g 501` a été arrêté et n'est pas
interprété (`data/stat/apres/dieharder_flux_g501_invalide.txt`) ; le flux a été relancé par
l'entrée standard (`-g 200`) dans un nouveau boot, code de sortie consigné.

**Résultat dieharder sur le flux après boot** (`cat /dev/urandom | dieharder -a -g 200`, boot
`6620d08d…`, `crng init done` + 120 s à l'horloge hôte) : suite complète, **114 tests, code de
sortie 0 : 112 PASSED, 2 WEAK, 0 FAILED**. Les deux WEAK (`diehard_birthdays` p = 0,004,
`sts_serial` ntup 10 p = 0,99992) sont dans ce qu'on attend du hasard : dieharder classe WEAK
une p-value < 0,005 ou > 0,995, ce qui arrive à environ 1 % des tests même pour un aléa parfait,
soit un peu plus d'un test attendu sur 114. Les 5 tests qui échouaient avec `-g 501` réussissent
tous ici (`parking_lot` 0,16, `2dsphere` 0,84, `3dsphere` 0,87, `squeeze` 0,93, `sums` 0,26).

### Figures

- `results/figures/boots_B_etapes.png` : 799 boots de la campagne B par résultat et étape ;
- `results/figures/crng_pret_boots_B.png` : délai avant CRNG prêt (horloge hôte), bimodal ;
- `results/figures/uptime_graines.png` : moment de la lecture de chaque graine (horloge VM) ;
- `results/figures/nist_proportions.png` : proportions NIST, début de boot et après boot.

## Campagnes et scripts

| Script | Où | Rôle |
|---|---|---|
| `src/rsagen.c`, `src/crngstate.c`, `src/build.sh` | VM | programme de génération, test d'état du CRNG, compilation (vérifie `ldd`) |
| `vm/campaign_A.sh`, `host/run_campaign_A.sh` | VM / hôte | ancien A : 4 processus × 250 000 clés par taille |
| `vm/campaign_Aseeds.sh`, `host/run_campaign_Aseeds.sh` | VM / hôte | A-graines : 20 000 processus × 1 clé par taille, 2 min (horloge hôte) après `crng init done` |
| `vm/initramfs/…`, `vm/systemd/…`, `vm/rsa_b_collect.sh`, `vm/rsa_mark.sh` | VM | cas B (génération initramfs, B-systemd, collecte, marqueurs) |
| `host/run_campaign_B.sh` | hôte | boucle de boots B, reprise après coupure, journal par boot |
| `host/campaign_night.sh`, `host/start_campaign.ps1`, `host/install_task.ps1` | hôte | orchestration indépendante (tâche planifiée Windows `RSA-Campagne-B`, relancée à l'ouverture de session) |
| `analysis/batch_gcd.py` | hôte | toutes sources ensemble (fichiers rsagen + console série) : doublons exacts + Batch GCD (gmpy2) + témoin positif + p·q = n + provenance du module et de son partenaire |
| `vm/stat_tests.sh`, `host/run_stat_tests.sh` | VM / hôte | étape 7 : capture après boot, NIST STS 2.1.2, dieharder (fichiers et flux) |
| `analysis/tables.py` | hôte | étape 8 : tableaux CSV et figures PNG (`results/`) |

Le facteur premier p d'une clé de l'étude n'est **jamais** écrit (seulement sa taille et le
résultat de p·q = n) ; il ne l'est que pour les modules synthétiques du témoin positif.

## Reproduire

Commandes pour tout refaire sur une machine vierge (hôte Windows + VirtualBox, VM Debian 13).

### Étape 0 : accès à la VM

```powershell
# Hôte (Windows, VM éteinte)
VBoxManage modifyvm Crypto --nic1 nat
VBoxManage modifyvm Crypto --nic2 hostonly --hostonlyadapter2 "VirtualBox Host-Only Ethernet Adapter"
ssh-keygen -t ed25519 -N "" -f $HOME\.ssh\id_ed25519_crypto_vm
```

```bash
# VM (console)
sudo nmcli connection modify "Wired connection 1" connection.interface-name enp0s3
sudo nmcli connection add type ethernet ifname enp0s8 con-name hostonly \
  ipv4.method manual ipv4.addresses 192.168.56.10/24 ipv4.never-default yes ipv6.method disabled
sudo nmcli connection up "Wired connection 1"; sudo nmcli connection up hostonly
sudo apt update && sudo apt install -y openssh-server
echo 'vboxuser ALL=(ALL) NOPASSWD: ALL' | sudo tee /etc/sudoers.d/vboxuser-nopasswd
sudo chmod 440 /etc/sudoers.d/vboxuser-nopasswd && sudo visudo -c
```

### Étape 2 bis : `random.trust_cpu=off`

```bash
sudo sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT=.*/GRUB_CMDLINE_LINUX_DEFAULT="quiet splash random.trust_cpu=off"/' /etc/default/grub
sudo update-grub && sudo reboot
```

### Étape 3 : OpenSSL 1.0.2u dans /opt

```bash
sudo apt-get install -y build-essential perl gnupg wget strace faketime
mkdir -p ~/build && cd ~/build
for f in openssl-1.0.2u.tar.gz{,.sha256,.asc}; do wget "https://www.openssl.org/source/old/1.0.2/$f"; done
echo "$(cat openssl-1.0.2u.tar.gz.sha256)  openssl-1.0.2u.tar.gz" | sha256sum -c
gpg --keyserver hkps://keyserver.ubuntu.com --recv-keys 8657ABB260F056B1E5190839D9C4D26D0E604491
gpg --verify openssl-1.0.2u.tar.gz.asc openssl-1.0.2u.tar.gz
tar xzf openssl-1.0.2u.tar.gz && cd openssl-1.0.2u
./config --prefix=/opt/openssl-1.0.2 --openssldir=/opt/openssl-1.0.2/ssl
make depend && make && make -k test      # seul test_cms échoue (certificats expirés)
(cd test && faketime '2020-01-01 12:00:00' make test_cms)
sudo make install_sw
/opt/openssl-1.0.2/bin/openssl version -a
```

`~/.ssh/config` sur l'hôte :

```
Host crypto-vm
    HostName 192.168.56.10
    User vboxuser
    IdentityFile ~/.ssh/id_ed25519_crypto_vm
    IdentitiesOnly yes
```

### Étape 4 : programme de génération

```bash
# Hôte : copier le dépôt dans la VM (les fins de ligne LF sont imposées par .gitattributes)
scp -r src vm crypto-vm:rsa-study/
# VM
cd ~/rsa-study && sh src/build.sh            # vérifie ldd et la version OpenSSL embarquée
sudo install -m 755 src/rsagen src/crngstate /usr/local/sbin/
/usr/local/sbin/rsagen -c A -b 256 -n 2 -o /tmp/essai.txt && grep -c '^K ' /tmp/essai.txt
```

### Étape 5 : cas B (initramfs + systemd) et console série

```powershell
# Hôte, VM éteinte : port série COM1 vers un fichier
VBoxManage modifyvm Crypto --uart1 0x3F8 4 --uartmode1 file "C:\Users\<utilisateur>\VirtualBox VMs\Crypto\serial_ttyS0.log"
```

```bash
# VM
cd ~/rsa-study
sudo install -m 755 vm/initramfs/hooks/rsagen          /etc/initramfs-tools/hooks/rsagen
sudo install -m 755 vm/initramfs/init-top/rsagen_b     /etc/initramfs-tools/scripts/init-top/rsagen_b
sudo install -m 755 vm/initramfs/init-bottom/rsagen_b_fin /etc/initramfs-tools/scripts/init-bottom/rsagen_b_fin
sudo update-initramfs -u
sudo install -m 755 vm/rsa_mark.sh vm/rsa_b_collect.sh /usr/local/sbin/
sudo install -m 644 vm/systemd/rsa-b-systemd.service vm/systemd/rsa-b-collect.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable rsa-b-systemd.service rsa-b-collect.service
sudo sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT=.*/GRUB_CMDLINE_LINUX_DEFAULT="quiet splash random.trust_cpu=off console=tty0 console=ttyS0,115200n8"/' /etc/default/grub
sudo update-grub && sudo poweroff
```

```bash
# Hôte (Git Bash), VM éteinte
sh host/run_campaign_Aseeds.sh 20000 4      # témoin A-graines (+ collecte B de ce boot)
DEADLINE=$(date -d '2026-12-05T13:00:00Z' +%s) sh host/campaign_night.sh   # campagne B
# ou, pour qu'elle survive à une fermeture de session : powershell -File host/install_task.ps1
# (tâche « RSA-Campagne-B » ; à désactiver ensuite : Disable-ScheduledTask -TaskName RSA-Campagne-B)
```

Pour récupérer une VM bloquée au boot : dans GRUB, `e`, ajouter `break=top` à la ligne
`linux`, puis dans le shell de l'initramfs `rm /scripts/init-top/rsagen_b` et `exit`.

### Étape 6 : collisions (hôte)

```bash
pip install gmpy2==2.3.2
for b in 256 512 1024; do
  python analysis/batch_gcd.py --rsagen A=data/raw/A:rsagen-2 --rsagen A-graines=data/raw/A-graines \
    --rsagen @cas=data/raw/B --serie=-echec_collecte=data/raw/B_bloques --temoin 20 \
    --bits $b --sortie analysis/out/collisions_$b
done
```

Le code de retour vaut 1 si le témoin positif n'est pas entièrement détecté ou si un facteur
ne vérifie pas p·q = n.

### Étape 7 : tests statistiques

```bash
sh host/run_stat_tests.sh lancer      # boot, capture après boot, outils, NIST + dieharder (VM)
sh host/run_stat_tests.sh rapatrier   # attend la fin, rapports dans data/stat/, éteint la VM
sh host/run_stat_tests.sh flux        # cat /dev/urandom | dieharder -a -g 200 (nouveau boot)
```

NIST STS 2.1.2 : `https://csrc.nist.gov/CSRC/media/Projects/Random-Bit-Generation/documents/sts-2_1_2.zip`
(SHA-256 de l'archive utilisée : `0238d2f1d26e120e3cc748ed2d4c674cdc636de37fc4027c76cc2a394fff9157`),
compilé dans `~/rsa-study/stat/sts` ; dieharder 3.31.1.4-1.1+b1 (paquet Debian).

### Étape 8 : tableaux et figures

```bash
pip install matplotlib==3.11.2
python analysis/tables.py             # écrit results/*.csv et results/figures/*.png
```
