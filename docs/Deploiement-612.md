# UltraWRT · Guide de déploiement Linux 6.12 + OpenWrt 25.12.6 (emplacement A)

Ce guide résume la procédure reproductible validée sur **Arcadyan AW1000 Ultra (MediaTek MT6890 / `telstra,meteor2`)** pour démarrer **OpenWrt 25.12.6** sur **Linux 6.12** (`6.12.118 owrt15` ou `6.12.122` compilé avec [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch)) sur l’emplacement **A** (`boot_a` / `p26` + `rootfs_a` / `p28`), tout en conservant l’emplacement **B** (`boot_b`, `rootfs_sig_b`, `rootfs_b`) intact comme secours automatique.

> **Sécurité matérielle.** Aucune méthode de récupération USB/BROM en écriture n’est démontrée sur ce modèle. Ne jamais modifier `proinfo`, `nvdata`, `nvram`, `para`, `fibo_para`, `board_data`, `rootfs_sig_*`, le preloader, LK, ATF ou les images modem. Ne jamais utiliser la mise à jour LuCI ou `sysupgrade` du micrologiciel vendeur 19.07.7.

---

## 1. Prérequis (conservés hors du dépôt)

1. **Sauvegarde matérielle complète vérifiée en SHA-256** (les 51 partitions GPT, les zones `boot0`/`boot1` eMMC, les secteurs GPT et l’archive de configuration LuCI), stockée hors de Git. En particulier, conserver des copies brutes de `rootfs_b` (`p41`) et `boot_b` (`p39`) extraites depuis votre propre routeur.
2. **Liaison Ethernet isolée en IPv6 link-local uniquement** (par exemple `en0` sous macOS ou `eth0` sous Linux, sans adresse IPv4 ; Wi-Fi conservé pour Internet) afin d’éviter toute collision avec une box principale sur `192.168.1.1`.
3. **Clés SSH épinglées** (dans un dossier privé hors Git, par exemple `PRIV=/chemin/prive`) :
   - **Clé hôte de B (`SLOTB_HOST_PUB`)** : récupérer et vérifier la clé ECDSA du routeur sur B, puis enregistrer une ligne `known_hosts` sous l’alias exact `ultrawrt-en0` :
     ```sh
     ssh-keyscan -6 -t ecdsa "${ROUTER_B_LL}%${IFACE}" \
       | awk '{print "ultrawrt-en0", $2, $3}' > "$PRIV/modem-b.known_hosts"
     chmod 600 "$PRIV/modem-b.known_hosts"
     ```
     *(Comparer l’empreinte affichée par `ssh-keygen -lf "$PRIV/modem-b.known_hosts"` avec la clé observée sur le routeur avant toute utilisation.)*
   - **Paire d’administration Ed25519 pour A (`ADMIN_KEY` / `ADMIN_PUB`)** :
     ```sh
     ssh-keygen -t ed25519 -f "$PRIV/admin_ed25519" -C "ultrawrt-admin"
     ```
   - **Clé hôte de A (`SLOTA_HOST_PUB`)** : générée et épinglée automatiquement sous l’alias `ultrawrt-a` lors du durcissement de `rootfs_a` avec [durcir-rootfs.sh](../integration/durcir-rootfs.sh) (§2.1).
4. **Dépôt amont `dpusta/telstra-5g-modem-2` à la révision [`0138e998`](https://github.com/dpusta/telstra-5g-modem-2/tree/0138e998ad8baaece079ea65aef85bb8138628c6)** (avec Docker / Lima `linux/arm64` recommandé), plus au choix :
   - les composants noyau précompilés GPL-2.0 `6.12.118-owrt15` de la [publication de dpusta](https://github.com/dpusta/telstra-5g-modem-2/releases/tag/v25.12.6-6.12-owrt15) (`Image.gz`, `mt6890-meteor2.dtb`, modules `mt76`/`mt7915e` signés, `.config`) ;
   - ou une compilation locale **Linux 6.12.122** avec [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch) (§5).
5. **Clés de test du SDK MediaTek (`hsm_test_keys`)** : fichiers `root_pubk.pem`, `img_pubk.pem`, `img_prvk.pem` correspondant aux modules publics vérifiés dans `p26`/`p39` (jamais publiés dans ce dépôt ; voir les [notes amont](https://github.com/dpusta/telstra-5g-modem-2/blob/0138e998ad8baaece079ea65aef85bb8138628c6/docs/FINDINGS.md) sur la chaîne de signature).

---

## 2. Préparation hors ligne des deux images de l’emplacement A

### 2.1 Racine OpenWrt 25.12.6 française et durcie (`rootfs_a`, 256 Mio)

Dans une copie propre de `dpusta/telstra-5g-modem-2` à la révision `0138e998` (en fins de ligne LF : `git clone -c core.autocrlf=false ...`) :

1. **Préparer et appliquer le correctif français UltraWRT** :
   ```sh
   essai="$(mktemp -d)"
   (cd "$essai" && python3 -I "$ULTRAWRT_DIR/integration/preparer.py" "$DPUSTA_DIR")
   git -C "$DPUSTA_DIR" apply "$essai/interface-fr.patch"
   ```
2. **Extraire la base matériel depuis votre `rootfs_b.img` et assembler l’image OpenWrt 6.12** (selon la procédure amont `dpusta`, qui passe par `image 8` puis `openwrt612/build-mac.sh`) :
   ```sh
   cd "$DPUSTA_DIR"
   # Préparation initiale (une seule fois) : construit le conteneur Docker telstra-build et image 8
   ./build.sh setup "$PRIV/p41_rootfs_b.img"
   VERSION=8 ./build.sh image

   # Placer les composants noyau (owrt15 décompressés ou compilation 6.12.122 du §5) dans kernel-port/out/openwrt/
   # (Image, mt6890-meteor2.dtb, config, modules/*.ko) puis construire la racine 6.12 :
   bash openwrt612/build-mac.sh out/telstra-image8-PRIVATE.img 20
   ```
3. **Durcir l’image produite avec [integration/durcir-rootfs.sh](../integration/durcir-rootfs.sh)** :
   L’image générée par `dpusta` laisse par défaut `root` sans mot de passe, SSH par mot de passe activé et `uhttpd` sur toutes les interfaces. Le script `durcir-rootfs.sh` applique le durcissement UltraWRT et produit l’image finale de `268 435 456` octets, son `.sha256` et le fichier `SLOTA_HOST_PUB` :
   ```sh
   ADMIN_PUB="$PRIV/admin_ed25519.pub" \
   SLOTA_HOST_PUB="$PRIV/hote-a.known_hosts" \
   SLOTA_HOST_KEY="$PRIV/dropbear_ed25519_host_key" \
   "$ULTRAWRT_DIR/integration/durcir-rootfs.sh" \
     "$DPUSTA_DIR/out/telstra-owrt612-20-PRIVATE.img" \
     "$PRIV/racine-A.img"
   ```
   Ce script vérifie et applique avant empaquetage :
   - compte `root` sans mot de passe initial (`root:*:` dans `/etc/shadow`) ;
   - Dropbear limité à `DirectInterface 'lan'` (`br-lan`), `PasswordAuth 'off'`, `RootPasswordAuth 'off'`, unique clé publique Ed25519 autorisée et clé hôte Ed25519 épinglée ;
   - `uhttpd` limité à `127.0.0.1:80` (accès LuCI uniquement par tunnel SSH local) ;
   - langue LuCI `'fr'` et vue cellulaire en lecture seule (`ubus` `telstra-cell:status`) ;
   - absence de `/etc/config/wireless` (radios Wi-Fi créées désactivées au premier démarrage, `disabled='1'`), absence de `telnetd`/`fibo*` et présence des 3 modules Wi-Fi signés.

### 2.2 Image de démarrage signée (`boot_a`, 32 Mio)

Assembler l’image de partition `boot_a` (32 Mio exacts) avec `kernel/make-boot.py --raw` du projet amont et `STOCK_TEXT_OFFSET=1`, à partir de :

- votre propre sauvegarde `p39_boot_b.img` (en-tête Android v2, conteneur `dt_table` et `cert1` conservés à l’identique) ;
- `Image` (décompressé depuis `owrt15-Image.gz` ou compilé en 6.12.122) et `mt6890-meteor2.dtb` (`root=/dev/mmcblk0p28`, `init=/etc/preinit`) ;
- votre dossier privé `hsm_test_keys` (`root_pubk.pem`, `img_pubk.pem`, `img_prvk.pem`).

```sh
cd "$DPUSTA_DIR"
STOCK_TEXT_OFFSET=1 python3 kernel/make-boot.py --raw \
  "$PRIV/p39_boot_b.img" \
  kernel-port/out/openwrt/Image \
  kernel-port/out/openwrt/mt6890-meteor2.dtb \
  "$PRIV/hsm_test_keys" \
  "$PRIV/boot-A.img"
shasum -a 256 "$PRIV/boot-A.img" | cut -c1-64 > "$PRIV/boot-A.img.sha256"
```
*(Sous Linux, remplacer `shasum -a 256` par `sha256sum`.)*

`make-boot.py` exécute ses propres auto-contrôles hors ligne avant écriture :
- reproduction octet pour octet de votre `boot_b` et de son conteneur `dt_table` ;
- taille exacte de `33 554 432` octets ;
- `cert1` identique à celui de votre appareil et vérification RSA-PSS SHA-256 de `cert2` sur les condensats de l’en-tête et du contenu.

---

## 3. Essai unique (`TRIES=1`) sur l’emplacement A

Le script [slotA-ipv6-trial.sh](../integration/slotA-ipv6-trial.sh) fonctionne sous **macOS** et **Linux** et évite les limites du script amont (pas d’IPv4 `192.168.1.1`, `StrictHostKeyChecking=yes`, `TRIES=1` par défaut, `DRYRUN=1` respecté partout, relecture non mise en cache compatible BusyBox).

Exporter vos chemins locaux (hors dépôt) :

```sh
export IFACE=en0   # ou eth0 / enp... sous Linux
export ROUTER_B_LL='fe80::xxxx:xxxx:xxxx:xxxx'
export SLOTB_HOST_PUB="$PRIV/modem-b.known_hosts"
export SLOTA_HOST_PUB="$PRIV/hote-a.known_hosts"
export ADMIN_KEY="$PRIV/admin_ed25519"
export BOOT_IMG="$PRIV/boot-A.img"
export ROOT_IMG="$PRIV/racine-A.img"
```
*(Si votre exemplaire embarque une puce eMMC dont le nombre total de secteurs diffère de `30547968`, vérifier la table GPT avant d’exporter éventuellement `EXPECTED_MMC_SECTORS`.)*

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

1. Appliquer [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch) sur une copie propre de `dpusta@0138e998`, vérifier facultativement le tampon circulaire CCCI et le message d’horloge avec [tests_radio.py](../integration/tests_radio.py) (requiert `clang`), compiler le noyau et ses modules signés, puis reconstruire et durcir `rootfs_a` (§2.1) et signer `boot_a` (§2.2) :
   ```sh
   cd "$DPUSTA_DIR"
   git apply "$ULTRAWRT_DIR/integration/UltraWRT-6.12.122.patch"

   # Contrôle hors ligne ASan/UBSan optionnel (nécessite clang) :
   python3 -I "$ULTRAWRT_DIR/integration/tests_radio.py" "$DPUSTA_DIR"

   # Compilation du noyau 6.12.122 + DTB + 3 modules mt76/mt7915e signés dans kernel-port/out/openwrt/ :
   docker build --platform linux/arm64 -t telstra-kp-img kernel-port
   docker run -d --name telstra-kp --platform linux/arm64 \
     -v "$PWD/kernel-port:/p" -v kport:/k telstra-kp-img sleep infinity
   docker exec -e PROFILE=openwrt telstra-kp bash /p/scripts/build.sh
   ```
   Reconstruire ensuite `rootfs_a` (`bash openwrt612/build-mac.sh out/telstra-image8-PRIVATE.img 20` puis `integration/durcir-rootfs.sh` en réutilisant `SLOTA_HOST_KEY`) et signer le nouveau `boot_a` (32 Mio).
2. Revenir d’abord sur l’emplacement B (`./integration/slotA-ipv6-trial.sh back`) afin que `p26` et `p28` soient totalement démontés.
3. Depuis B, exporter `ALLOW_OLD_BOOT_SHA` (empreinte du `boot_a` précédent) et `EXPECTED_KERNEL=6.12.122`, puis exécuter `kernel`, `prepare`, `DRYRUN=1 trial`, `trial`, `verify-a` et `commit`.

---

## 6. Rappels après mise en service

- **Wi-Fi 5 GHz (`radio0`) :** conserver `HE80` pour exploiter les 4×4 chaînes MT7915 (le passage en `HE160` réduit la carte en 2×2), et activer WPA2/WPA3 sur les deux radios avant de les activer.
- **Carte SIM / 5G :** vérifier l’enregistrement et le trafic dans LuCI (**Réseau → Cellulaire**) ou via `ubus call telstra-cell status`.
- **Confidentialité :** ne jamais commiter de sauvegardes, journaux bruts, clés, adresses MAC/IPv6 personnelles ou images construites.
