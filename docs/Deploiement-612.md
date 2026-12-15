# UltraWRT · Guide de déploiement Linux 6.12.118 + OpenWrt 25.12.6 (emplacement A)

Ce guide résume la procédure reproductible validée sur **Arcadyan AW1000 Ultra (MediaTek MT6890 / `telstra,meteor2`)** pour démarrer **OpenWrt 25.12.6** sur **Linux 6.12.118 (`owrt15`)** sur l’emplacement **A** (`boot_a` / `p26` + `rootfs_a` / `p28`), tout en conservant l’emplacement **B** (`boot_b`, `rootfs_sig_b`, `rootfs_b`) intact comme secours automatique.

> **Sécurité matérielle.** Aucune méthode de récupération USB/BROM en écriture n’est démontrée sur ce modèle. Ne jamais modifier `proinfo`, `nvdata`, `nvram`, `para`, `fibo_para`, `board_data`, `rootfs_sig_*`, le preloader, LK, ATF ou les images modem. Ne jamais utiliser la mise à jour LuCI ou `sysupgrade` du micrologiciel vendeur 19.07.7.

---

## 1. Prérequis (conservés hors du dépôt)

1. **Sauvegarde matérielle complète vérifiée en SHA-256** (les 51 partitions GPT, les zones `boot0`/`boot1` eMMC, les secteurs GPT et l’archive de configuration LuCI), stockée hors de Git.
2. **Liaison Ethernet isolée en IPv6 link-local uniquement** (par exemple `en0` sans adresse IPv4, Wi-Fi `en1` conservé pour Internet) afin d’éviter toute collision avec une box principale sur `192.168.1.1`.
3. **Clés hôtes SSH épinglées** :
   - un fichier `known_hosts` pour B sous l’alias `ultrawrt-en0` (clé ECDSA vérifiée) ;
   - une paire Ed25519 d’administration dédiée à A (chiffrée par phrase secrète) et la clé hôte Ed25519 générée pour la racine A sous l’alias `ultrawrt-a`.
4. **Composants noyau GPL-2.0 `owrt15`** issus de la [publication de dpusta](https://github.com/dpusta/telstra-5g-modem-2/releases/tag/v25.12.6-6.12-owrt15) (`Image.gz`, `mt6890-meteor2.dtb`, modules `mt76`/`mt7915e` signés, `.config`) et révision amont [`0138e998`](https://github.com/dpusta/telstra-5g-modem-2/tree/0138e998ad8baaece079ea65aef85bb8138628c6) patchée avec `integration/preparer.py`.

---

## 2. Préparation hors ligne des deux images de l’emplacement A

### 2.1 Racine OpenWrt 25.12.6 française (`rootfs_a`, 256 Mio)

Construire la racine dans le conteneur Linux (Lima/Docker) à partir de votre propre copie `rootfs_b.img` et du correctif `interface-fr.patch`, avec durcissement avant empaquetage :

- compte `root` sans mot de passe initial (`root:*:` dans `/etc/shadow`) ;
- Dropbear limité à `DirectInterface 'lan'` (`br-lan`), `PasswordAuth 'off'`, `RootPasswordAuth 'off'`, unique clé publique Ed25519 autorisée ;
- `uhttpd` limité à `127.0.0.1:80` (accès LuCI uniquement par tunnel SSH local) ;
- langue LuCI `'fr'` et vue cellulaire en lecture seule (`ubus` `telstra-cell:status`) ;
- radios Wi-Fi désactivées au premier démarrage (`disabled='1'`).

Produire ensuite le fichier `.sha256` associé à l’image de `268 435 456` octets.

### 2.2 Image de démarrage signée (`boot_a`, 32 Mio)

Assembler l’image de partition `boot_a` (32 Mio exacts) avec `kernel/make-boot.py --raw` du projet amont et `STOCK_TEXT_OFFSET=1`, à partir de :

- votre propre sauvegarde `p39_boot_b.img` (en-tête Android v2, conteneur `dt_table` et `cert1` conservés à l’identique) ;
- `Image` (décompressé depuis `owrt15-Image.gz`) et `mt6890-meteor2.dtb` (`root=/dev/mmcblk0p28`, `init=/etc/preinit`) ;
- les clés de test du SDK MediaTek (`root_pubk.pem`, `img_pubk.pem`, `img_prvk.pem`) correspondant aux modules publics vérifiés dans `p26`/`p39` (jamais publiées dans le dépôt).

Vérifier hors ligne que :
- `make-boot.py` reproduit d’abord votre `boot_b` octet pour octet ;
- l’image produite fait exactement `33 554 432` octets ;
- `cert1` est identique à celui de votre appareil et `cert2` vérifie les condensats SHA-256 de l’en-tête et du contenu en RSA-PSS SHA-256 (et rejette une donnée altérée).

Produire le fichier `.sha256` correspondant.

---

## 3. Essai unique (`TRIES=1`) sur l’emplacement A

Le script générique [slotA-ipv6-trial.sh](../integration/slotA-ipv6-trial.sh) évite les limites du script amont (pas d’IPv4 `192.168.1.1`, `StrictHostKeyChecking=yes`, `TRIES=1` par défaut, `DRYRUN=1` respecté partout, relecture non mise en cache compatible BusyBox).

Exporter vos chemins locaux (hors dépôt) :

```sh
export IFACE=en0
export ROUTER_B_LL='fe80::xxxx:xxxx:xxxx:xxxx'
export SLOTB_HOST_PUB='/chemin/prive/modem.pub'
export SLOTA_HOST_PUB='/chemin/prive/hote.pub'
export ADMIN_KEY='/chemin/prive/admin'
export BOOT_IMG='/chemin/prive/boot-A-6.12.118-owrt15.img'
export ROOT_IMG='/chemin/prive/racine-A.img'
```

### Étape 1 — Contrôle lecture seule et simulations (`DRYRUN=1`)

```sh
./integration/slotA-ipv6-trial.sh status
DRYRUN=1 ./integration/slotA-ipv6-trial.sh kernel
DRYRUN=1 ./integration/slotA-ipv6-trial.sh prepare
```

Vérifier que le routeur tourne sur `bootslot=b root=/dev/mmcblk0p41`, que `misc` vaut `00414230000000000e0201010f020101` (ou un repli propre `...000000000f020101`) et que les deux transferts RAM passent leur SHA-256.

### Étape 2 — Écriture de A uniquement (`p26` et `p28`), B et `misc` intacts

```sh
./integration/slotA-ipv6-trial.sh kernel
./integration/slotA-ipv6-trial.sh prepare
DRYRUN=1 ./integration/slotA-ipv6-trial.sh trial
```

### Étape 3 — Démarrage d’essai unique (`TRIES=1`)

```sh
./integration/slotA-ipv6-trial.sh trial
```

Ne pas couper l’alimentation. Attendre **90 à 120 secondes** afin que le noyau démarre et que `bootguard-ok` crée `/tmp/bootguard.ok`.

> **Point crucial sur les ports Ethernet sous Linux 6.12.** Sur le micrologiciel vendeur 19.07.7, le port **2,5 G (`eth0`)** peut être ponté dans `br-lan`. Sous Linux 6.12 (`02_network`), le port **2,5 G (`eth0`)** devient l’interface WAN filaire **`wanb`** (zone pare-feu WAN qui bloque SSH entrant), tandis que les **4 ports LAN Gigabit (`lan0`–`lan4`)** forment `br-lan` où écoute Dropbear. Les adresses `wan_mac` et `lan_mac` lues dans `nvcfg` diffèrent également (et donc leur adresse IPv6 link-local EUI-64). **Brancher impérativement le câble Ethernet sur l’un des 4 ports LAN Gigabit** pour joindre A en SSH.

---

## 4. Vérification, LuCI français et engagement de A

Déverrouiller éventuellement votre clé Ed25519 dans `ssh-agent` (`ssh-add "$ADMIN_KEY"`), puis vérifier A :

```sh
./integration/slotA-ipv6-trial.sh verify-a
```

Contrôler avant tout engagement :
- `bootslot=a`, `root=/dev/mmcblk0p28`, noyau `6.12.118`, `tainted=0` ;
- présence de `/tmp/bootguard.ok` et `/tmp/telstra/OK` ;
- partitions B (`p39`, `p40`, `p41`) en lecture seule (`ro=1`) ;
- présence des deux radios `mt7915e` (`phy0` 5 GHz, `phy1` 2,4 GHz), des 17 zones thermiques et de la réponse AT/MIPC du modem (`telstra-at AT+CGMR`).

Ouvrir l’interface LuCI française en local :

```sh
./integration/slotA-ipv6-trial.sh luci-tunnel
```

Puis consulter `http://127.0.0.1:8080/cgi-bin/luci/`. *(Pour se connecter à LuCI lorsque `root` est verrouillé par mot de passe, définir un mot de passe web via `passwd` en session SSH ; Dropbear reste en authentification par clé Ed25519 uniquement.)*

### Engager A (ou revenir sur B)

Tant que `commit` n’a pas été exécuté, un redémarrage ramène automatiquement sur B (`TRIES=1` déjà consommé). Une fois satisfait :

```sh
DRYRUN=1 ./integration/slotA-ipv6-trial.sh commit
./integration/slotA-ipv6-trial.sh commit
```

`misc` passe à `00414230000000000f0201010e020101` (A prioritaire et validé, B conservé comme secours bootable).

Pour revenir manuellement sur B à tout moment :

```sh
./integration/slotA-ipv6-trial.sh back
```

---

## 5. Mises à jour de sécurité 6.12.x ultérieures (ex. 6.12.118 → 6.12.122)

Lorsque la version du noyau change (`CONFIG_MODULE_SIG_FORCE=y`), les trois modules Wi-Fi (`/lib/modules/<version>/*.ko`) de `rootfs_a` doivent provenir de la même compilation que `boot_a`.

1. Appliquer [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch) sur une copie propre de `dpusta@0138e998`, compiler le noyau et ses modules signés, reconstruire `rootfs_a` avec les nouveaux `.ko` et signer le nouveau `boot_a` (32 Mio).
2. Revenir d’abord sur l’emplacement B (`./integration/slotA-ipv6-trial.sh back`) afin que `p26` et `p28` soient totalement démontés.
3. Depuis B, exporter `ALLOW_OLD_BOOT_SHA` (empreinte du `boot_a` précédent) et `EXPECTED_KERNEL=6.12.122`, puis exécuter `kernel`, `prepare`, `DRYRUN=1 trial`, `trial`, `verify-a` et `commit`.

---

## 6. Rappels après mise en service

- **Wi-Fi 5 GHz (`radio0`) :** conserver `HE80` pour exploiter les 4×4 chaînes MT7915 (le passage en `HE160` réduit la carte en 2×2), et activer WPA2/WPA3 sur les deux radios avant de les activer.
- **Carte SIM / 5G :** vérifier l’enregistrement et le trafic dans LuCI (**Réseau → Cellulaire**) ou via `ubus call telstra-cell status`.
- **Confidentialité :** ne jamais commiter de sauvegardes, journaux bruts, clés, adresses MAC/IPv6 personnelles ou images construites.
