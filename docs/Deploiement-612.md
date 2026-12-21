# UltraWRT · Guide de déploiement Linux 6.12 + OpenWrt 25.12.7 (emplacement A)

Lire d’abord [Installation](Installation.md), [Sécurité](Security.md) et [Récupération](Recovery.md). La simulation transfère la racine privée au système B en RAM. Les essais sur un appareil sont décrits dans le [bilan](Essais.md). Le script de durcissement corrigé reste à vérifier sur une image réelle et la procédure complète sur un second appareil.

Ce guide décrit les étapes prévues sur **Arcadyan AW1000 Ultra (MediaTek MT6890 / `telstra,meteor2`)** pour démarrer **OpenWrt 25.12.7** sur **Linux 6.12.122** (compilé avec [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch)) sur l’emplacement **A** (`boot_a` / `p26` + `rootfs_a` / `p28`), tout en conservant l’emplacement **B** (`boot_b`, `rootfs_sig_b`, `rootfs_b`) intact comme secours automatique.

> **Sécurité matérielle.** UltraWRT n’a validé aucune récupération USB/BROM en écriture. Voir [Secours](Recovery.md). Ne jamais modifier `proinfo`, `nvdata`, `nvram`, `para`, `fibo_para`, `board_data`, `rootfs_sig_*`, le preloader, LK, ATF ou les images modem. Ne jamais utiliser la mise à jour LuCI ou `sysupgrade` du micrologiciel vendeur 19.07.7.

---

## 1. Prérequis (conservés hors du dépôt)

Prévoir Bash, Git, Python 3, Docker, OpenSSH, OpenSSL et `shasum`. Utiliser un nouveau dossier privé pour chaque sauvegarde. Garder le même terminal pour tout le guide. Sous macOS, y lancer d’abord `bash` : le shell par défaut, `zsh`, refuse les commentaires `#` collés avec une commande.

> **Compatibilité OS.** Les essais matériels ont été menés sous **macOS** ; les scripts sont prévus pour **macOS et Linux**. Sous **Windows**, les outils hors ligne et tests fonctionnent nativement et la construction des images est réalisable dans **WSL 2 + Docker Desktop**, mais la sauvegarde SSH et le flash en IPv6 link-local ne sont pas pris en charge sous Windows natif ni WSL 2 (passer par une clé USB Linux Live : voir [§7 · Procédure pour Windows](#7-procédure-pour-windows-wsl-2--clé-usb-linux-live)).

Définir ensuite les chemins :

```sh
export PRIV=/chemin/prive                        # dossier privé hors Git, chemin court et sans espace
export ULTRAWRT_DIR=/chemin/UltraWRT             # ce dépôt
export DPUSTA_DIR=/chemin/telstra-5g-modem-2     # copie du dépôt amont (§2.1)
export IFACE=en0                                 # ou eth0 / enp... sous Linux
mkdir -p "$PRIV" && chmod 700 "$PRIV"
```

1. **Liaison Ethernet isolée en IPv6 link-local uniquement** (par exemple `en0` sous macOS ou `eth0` sous Linux, sans adresse IPv4 ; Wi-Fi conservé pour Internet) afin d’éviter toute collision avec une box principale sur `192.168.1.1`. Avec le routeur seul sur ce câble, relever son adresse `fe80::…` :
   ```sh
   # macOS (ignorer la ligne « permanent », qui est celle de l’ordinateur)
   ping6 -c 2 "ff02::1%${IFACE}"; ndp -an | grep "%${IFACE}"
   # Linux
   ping -6 -c 2 -I "$IFACE" ff02::1; ip -6 neigh show dev "$IFACE"

   export ROUTER_B_LL='fe80::xxxx:xxxx:xxxx:xxxx'   # adresse relevée, sans %interface
   ```
2. **Clés SSH épinglées** (dans le dossier privé `PRIV`) :
   - **Clé hôte de B (`SLOTB_HOST_PUB`)** : récupérer et vérifier la clé ECDSA du routeur sur B, puis enregistrer une ligne `known_hosts` sous l’alias exact `ultrawrt-en0` :
     ```sh
     ssh-keyscan -6 -t ecdsa "${ROUTER_B_LL}%${IFACE}" \
       | awk '$2 ~ /^ecdsa-sha2-/ {print "ultrawrt-en0", $2, $3}' > "$PRIV/modem-b.known_hosts"
     chmod 600 "$PRIV/modem-b.known_hosts"
     ```
     *(Comparer l’empreinte affichée par `ssh-keygen -lf "$PRIV/modem-b.known_hosts"` avec la clé observée sur le routeur avant toute utilisation.)*
   - **Paire d’administration Ed25519 pour A (`ADMIN_KEY` / `ADMIN_PUB`)** :
     ```sh
     ssh-keygen -t ed25519 -f "$PRIV/admin_ed25519" -C "ultrawrt-admin"
     ```
   - **Clé hôte de A (`SLOTA_HOST_PUB`)** : générée et épinglée automatiquement sous l’alias `ultrawrt-a` lors du durcissement de `rootfs_a` avec [durcir-rootfs.sh](../integration/durcir-rootfs.sh) (§2.1).
3. **Accès `root` à B et sauvegarde des partitions avec comparaison SHA-256 et copies complémentaires** (les 51 partitions GPT, les zones `boot0`/`boot1` eMMC, les secteurs GPT et l’archive de configuration LuCI), stockée hors de Git.

   Le script d’essai se connecte à B en SSH avec le compte `root` et son mot de passe. Sur l’exemplaire testé, SSH était déjà actif sur le système livré et le mot de passe figurait sous l’appareil. Ne pas publier de photo de cette étiquette. **Si ce mot de passe est absent ou refusé, la procédure s’arrête ici.** La fonction suivante reprend les mêmes réglages SSH que le script :
   ```sh
   ssh_b() {
     ssh -F /dev/null -6 \
       -o HostKeyAlias=ultrawrt-en0 -o HostKeyAlgorithms=ecdsa-sha2-nistp256 \
       -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$PRIV/modem-b.known_hosts" \
       -o GlobalKnownHostsFile=/dev/null \
       -o PubkeyAuthentication=no -o PreferredAuthentications=password \
       -o ControlMaster=auto -o ControlPath="$PRIV/ssh-b" -o ControlPersist=600 \
       "root@${ROUTER_B_LL}%${IFACE}" "$@"
   }
   ssh_b true   # demande le mot de passe une fois, puis garde la session ouverte
   ```
   Les commandes de copie ne font que lire l’eMMC. Prévoir environ 16 Go libres :
   ```sh
   (
   set -euo pipefail
   set -C
   umask 077
   : "${PRIV:?Dossier privé requis}"
   trap 'echo "Sauvegarde incomplète. Ne pas poursuivre." >&2' ERR
   for n in $(seq 1 51); do
     nom="$(ssh_b "sed -n s/^PARTNAME=//p /sys/class/block/mmcblk0p$n/uevent" </dev/null)"
     case "$nom" in ''|*[!A-Za-z0-9_.-]*) echo "Nom invalide pour p$n" >&2; exit 1;; esac
     copie="$PRIV/p${n}_${nom}.img"
     ssh_b "cat /dev/mmcblk0p$n" </dev/null > "$copie"
     test -s "$copie"
     ici="$(shasum -a 256 "$copie" | cut -c1-64)"
     routeur="$(ssh_b "sha256sum /dev/mmcblk0p$n" </dev/null | cut -c1-64)"
     if [ "${#ici}" != 64 ] || [ "$ici" != "$routeur" ]; then
       echo "Arrêt — p$n $nom : empreinte différente ou absente" >&2
       exit 1
     fi
     echo "p$n $nom : identique"
   done
   for z in boot0 boot1; do
     ssh_b "cat /dev/mmcblk0$z" </dev/null > "$PRIV/mmcblk0$z.img"
     test -s "$PRIV/mmcblk0$z.img"
     ici="$(shasum -a 256 "$PRIV/mmcblk0$z.img" | cut -c1-64)"
     routeur="$(ssh_b "sha256sum /dev/mmcblk0$z" </dev/null | cut -c1-64)"
     test "${#ici}" = 64
     test "$ici" = "$routeur"
   done
   ssh_b 'dd if=/dev/mmcblk0 bs=512 count=34 2>/dev/null' </dev/null > "$PRIV/gpt-debut.img"
   ssh_b 'dd if=/dev/mmcblk0 bs=512 skip=$(( $(cat /sys/class/block/mmcblk0/size) - 33 )) count=33 2>/dev/null' \
     </dev/null > "$PRIV/gpt-fin.img"
   test "$(wc -c < "$PRIV/gpt-debut.img")" -eq 17408
   test "$(wc -c < "$PRIV/gpt-fin.img")" -eq 16896
   echo "51 partitions et boot0/boot1 comparés, tailles GPT vérifiées"
   )
   ```
   Ne poursuivre que si le message final apparaît. Les secteurs GPT sont contrôlés par taille uniquement. Une partition active peut changer entre les lectures. En cas d’écart, conserver la copie séparément et recommencer dans un dossier neuf lorsque les données sont stables. Le contrôle du SquashFS ci-dessous ne valide que la partie immuable de `p41`.

   La suite du guide utilise `$PRIV/p39_boot_b.img` et `$PRIV/p41_rootfs_b.img`. Pour `p41`, contrôler le SquashFS seul, sans les réglages modifiables de B :
   ```sh
   head -c 107885248 "$PRIV/p41_rootfs_b.img" | shasum -a 256
   ```
   Sur l’exemplaire testé, son empreinte est `9217b24db94b9404496f3ec4a2a18ee7263082835932e54a35d64860e0a41d28` ([comparaison A/B](UltraWRT-comparaison-AB.md)). Une autre valeur signale un système livré différent, que ce guide ne couvre pas.

   Exporter enfin l’archive de configuration depuis LuCI. La conserver dans le dossier privé et vérifier que son contenu est lisible.
4. **Dépôt amont `dpusta/telstra-5g-modem-2` à la révision [`03986f7b`](https://github.com/dpusta/telstra-5g-modem-2/tree/03986f7b23443897ffd5282b7848933e825eb063)** (avec Docker / Lima `linux/arm64` recommandé), plus au choix :
   - une compilation locale **Linux 6.12.122** avec [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch) (§5, étape 1) par défaut,
   - ou un [kit 6.12.122 signé et vérifié](Build.md).
5. **Clés de test du SDK MediaTek (`hsm_test_keys`)** : fichiers `root_pubk.pem`, `img_pubk.pem`, `img_prvk.pem` correspondant aux modules publics vérifiés dans `p26`/`p39` (jamais publiés dans ce dépôt). Les [notes amont](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/docs/FINDINGS.md) expliquent leur rôle (§3) et citent un projet public qui contient les outils et clés de test du SDK (§13). Dans le SDK, le dossier s’appelle `mtk/tools/common/security/tool/hsm_test_keys`. Le copier dans `$PRIV/hsm_test_keys`. Au §2.2, `make-boot.py` s’arrête si les clés publiques ne vérifient pas votre propre `boot_b`, ou si la clé privée ne leur correspond pas.

---

## 2. Préparation hors ligne des deux images de l’emplacement A

### 2.1 Racine OpenWrt 25.12.7 française et durcie (`rootfs_a`, 256 Mio)

Récupérer une copie propre de `dpusta/telstra-5g-modem-2` à la révision `03986f7b`, en fins de ligne LF :

```sh
git clone -c core.autocrlf=false https://github.com/dpusta/telstra-5g-modem-2 "$DPUSTA_DIR"
git -C "$DPUSTA_DIR" checkout 03986f7b23443897ffd5282b7848933e825eb063
```

Puis, dans cette copie :

1. **Préparer et appliquer le correctif UltraWRT (LuCI, RPC et modem)** :
   ```sh
   essai="$(mktemp -d)"
   (cd "$essai" && python3 -I "$ULTRAWRT_DIR/integration/preparer.py" "$DPUSTA_DIR")
   git -C "$DPUSTA_DIR" apply "$essai/interface-fr.patch"
   ```
2. **Extraire la base matériel depuis votre `rootfs_b.img` et assembler l’image OpenWrt 6.12** (selon la procédure amont `dpusta`, qui passe par `image 8` puis `openwrt612/build-mac.sh`) :
   ```sh
   cd "$DPUSTA_DIR"
   # Préparation initiale (une seule fois) : construit le conteneur et les outils du SDK
   ./build.sh setup "$PRIV/p41_rootfs_b.img"
   test -s out/telstra-bands && test -x out/telstra-bands || exit 1
   VERSION=8 ./build.sh image
   ```
   Après un changement de version d’OpenWrt, relancer `./build.sh setup` avec de nouveaux noms pour `BUILD_CONTAINER`, `WORK_VOLUME` et `SDK_VOLUME`. Un volume SDK de la version précédente fait échouer le contrôle d’empreinte.

   Depuis la révision `03986f7b`, `./build.sh setup` produit le binaire obligatoire `out/telstra-bands`. Le correctif UltraWRT ajoute `ultra-cell` sans recompiler deux fois `telstra-bands`. L’image 8 sert uniquement d’intermédiaire local. L’étape 6.12 sélectionne les six programmes modem attendus, exclut `aqrd` et vérifie l’empreinte de la bibliothèque `libubus.so.20210603` à son emplacement précis. Les deux empreintes admises proviennent de `ram/modem.list`, dont le contenu est également épinglé.

   Compiler **Linux 6.12.122** (§5, étape 1 uniquement) ou [vérifier et préparer un kit signé](Build.md) avec `--stage "$DPUSTA_DIR/kernel-port/out/openwrt"` et `--revision`. Contrôler la version de l’image ARM64, de la configuration et des trois modules avant assemblage. Ce dernier contrôle ne remplace pas la vérification de la signature d’un kit.
   ```sh
   python3 -IB "$ULTRAWRT_DIR/tools/release/bundle.py" check-output "$DPUSTA_DIR/kernel-port/out/openwrt"
   ```
   Construire enfin la racine 6.12 :
   ```sh
   cd "$DPUSTA_DIR"
   bash openwrt612/build-mac.sh out/telstra-image8-PRIVATE.img 22
   ```
3. **Durcir l’image produite avec [integration/durcir-rootfs.sh](../integration/durcir-rootfs.sh)** :
   L’image générée par `dpusta` laisse par défaut `root` sans mot de passe, SSH par mot de passe activé et `uhttpd` sur toutes les interfaces. Le script `durcir-rootfs.sh` applique le durcissement UltraWRT et produit l’image finale de `268 435 456` octets, son `.sha256` et le fichier `SLOTA_HOST_PUB` :
   ```sh
   ADMIN_PUB="$PRIV/admin_ed25519.pub" \
   SLOTA_HOST_PUB="$PRIV/hote-a.known_hosts" \
   SLOTA_HOST_KEY="$PRIV/dropbear_ed25519_host_key" \
   "$ULTRAWRT_DIR/integration/durcir-rootfs.sh" \
     "$DPUSTA_DIR/out/telstra-owrt612-22-PRIVATE.img" \
     "$PRIV/racine-A.img"
   ```
   Ce script vérifie et applique avant empaquetage :
   - OpenWrt 25.12.7 et versions minimales d’uhttpd, dropbear, hostapd, wpad, dnsmasq, procd et odhcpd, avec arrêt sans image en sortie si l’une est plus ancienne ([avis uhttpd](../SECURITY.md)) ;
   - compte `root` sans mot de passe initial (`root:*:` dans `/etc/shadow`) ;
   - Dropbear limité à `DirectInterface 'lan'` (`br-lan`), `PasswordAuth 'off'`, `RootPasswordAuth 'off'`, unique clé publique Ed25519 autorisée et clé hôte Ed25519 épinglée ;
   - `uhttpd` limité à `127.0.0.1:80` (accès LuCI uniquement par tunnel SSH local), sans limite de scripts par adresse et avec la limite globale de 3 ;
   - langue LuCI `'fr'` et vue cellulaire en lecture seule (`ubus` `telstra-cell:status`) ;
   - absence de `/etc/config/wireless` (radios Wi-Fi créées désactivées au premier démarrage, `disabled='1'`), absence de `telnetd`/`fibo*` et présence des 3 modules Wi-Fi signés.

   *(La version actuelle du script a été contrôlée sous Linux x86-64 avec une image factice. Elle reste à confirmer sur une image construite depuis un vrai `rootfs_b`.)*

### 2.2 Image de démarrage signée (`boot_a`, 32 Mio)

Assembler l’image de partition `boot_a` (32 Mio exacts) avec `kernel/make-boot.py --raw` du projet amont et `STOCK_TEXT_OFFSET=1`, à partir de :

- votre propre sauvegarde `p39_boot_b.img` (en-tête Android v2, conteneur `dt_table` et `cert1` conservés à l’identique) ;
- `Image` (Linux 6.12.122) et `mt6890-meteor2.dtb` (`root=/dev/mmcblk0p28`, `init=/etc/preinit`) ;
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

Compléter les variables du §1 (`IFACE` et `ROUTER_B_LL` comprises), puis se placer dans ce dépôt :

```sh
cd "$ULTRAWRT_DIR"
export LOG_ROOT="$PRIV"   # les journaux contiennent l’adresse du routeur : les garder hors du dépôt
export SLOTB_HOST_PUB="$PRIV/modem-b.known_hosts"
export SLOTA_HOST_PUB="$PRIV/hote-a.known_hosts"
export ADMIN_KEY="$PRIV/admin_ed25519"
export BOOT_IMG="$PRIV/boot-A.img"
export ROOT_IMG="$PRIV/racine-A.img"
```
**Vérification eMMC.** La capacité n’identifie pas le modèle. Desktop et le script contrôlent ARM64, les deux compatibles du DTS, le montage de la ROM, les numéros des périphériques et les partitions suivantes en secteurs de 512 octets.

| Nom | Partition | Début | Taille |
|---|---|---:|---:|
| misc | p1 | 64 | 1 024 |
| boot_a | p26 | 552 000 | 65 536 |
| rootfs_a | p28 | 618 560 | 524 288 |
| boot_b | p39 | 1 345 600 | 65 536 |
| rootfs_b | p41 | 1 412 160 | 524 288 |

Un doublon, un décalage ou un chevauchement d’une de ces plages fait échouer le contrôle. Les noms et les tailles des partitions de signature p27 et p40 restent contrôlés. La sauvegarde GPT finale couvre les 33 derniers secteurs en fonction de la capacité mesurée.

Les tests sur données synthétiques couvrent 30 547 968 et 20 365 312 secteurs. [L’issue amont nº 4](https://github.com/dpusta/telstra-5g-modem-2/issues/4) documente une petite eMMC avec une autre bibliothèque libubus. Cette compatibilité géométrique ne valide ni la racine B entière ni l’installation sur un second appareil. Desktop exige toujours l’empreinte du SquashFS de B indiquée au §1. En cas de différence, rester au diagnostic et à la sauvegarde. Ne pas remplacer cette empreinte par celle d’une bibliothèque.

### Étape 1 — Contrôle lecture seule et simulations (`DRYRUN=1`)

```sh
./integration/slotA-ipv6-trial.sh status
DRYRUN=1 ./integration/slotA-ipv6-trial.sh kernel
DRYRUN=1 ./integration/slotA-ipv6-trial.sh prepare
```

Vérifier que le routeur tourne sur `bootslot=b root=/dev/mmcblk0p41`, que `misc` vaut `00414230000000000e0201010f020101` (ou un repli propre `...000000000f020101`) et que les deux transferts RAM passent leur SHA-256.

Si le script s’arrête, ne pas contourner le contrôle sans en comprendre la cause :

| Message | Signification et suite |
| --- | --- |
| `le routeur ne tourne pas sur B` | L’appareil a démarré sur A. Ce guide ne couvre pas ce cas. Ne pas modifier `misc` à la main. |
| `état misc inattendu` ou `table de partitions inattendue` | L’appareil diffère de l’exemplaire testé. S’arrêter là. |
| `contenu inattendu dans boot_a` | `boot_a` diffère de `boot_b`, alors qu’ils étaient identiques sur l’exemplaire testé. Arrêter la procédure et identifier la version présente sur A avant toute écriture. Ce cas n’a pas été essayé sur matériel. `kernel-restore` recopie `boot_b` et ne remet pas l’ancien `boot_a`. |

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
- `bootslot=a`, `root=/dev/mmcblk0p28`, noyau `6.12.122`, `tainted=0` ;
- présence de `/tmp/bootguard.ok` et `/tmp/telstra/OK` ;
- partitions B (`p39`, `p40`, `p41`) en lecture seule (`ro=1`) ;
- présence des deux radios `mt7915e` (`phy0` 5 GHz, `phy1` 2,4 GHz), des 17 zones thermiques et de la réponse AT/MIPC du modem (`telstra-at AT+CGMR`).

Ouvrir l’interface LuCI française en local :

```sh
./integration/slotA-ipv6-trial.sh luci-tunnel
```

Puis consulter `http://127.0.0.1:8080/cgi-bin/luci/`. *(Pour se connecter à LuCI lorsque `root` est verrouillé par mot de passe, définir un mot de passe web via `passwd` en session SSH ; Dropbear reste en authentification par clé Ed25519 uniquement.)*

### Engager A (ou revenir sur B)

Après consommation de l’essai unique, le retour sur B au redémarrage est attendu, sans garantie. Une fois satisfait :

```sh
DRYRUN=1 ./integration/slotA-ipv6-trial.sh commit
./integration/slotA-ipv6-trial.sh commit
```

`misc` passe à `00414230000000000f0201010e020101` (A prioritaire et validé, B conservé comme secours bootable).

Pour demander le retour sur B depuis A joignable et vérifié :

```sh
./integration/slotA-ipv6-trial.sh back
```

---

## 5. Compilation de Linux 6.12.122 et migration depuis 6.12.118

Lorsque la version du noyau change (`CONFIG_MODULE_SIG_FORCE=y`), les trois modules Wi-Fi (`/lib/modules/<version>/*.ko`) de `rootfs_a` doivent provenir de la même compilation que `boot_a`.

1. **Compilation locale.** Utiliser la copie de `dpusta@03986f7b` préparée au §2.1. Appliquer le correctif noyau une seule fois dans cette copie et compiler dans un espace neuf. Ne jamais réutiliser un volume contenant un ancien noyau.
   ```sh
   cd "$DPUSTA_DIR"
   git apply "$ULTRAWRT_DIR/integration/UltraWRT-6.12.122.patch"
   # Facultatif, avec Clang
   python3 -IB "$ULTRAWRT_DIR/integration/tests_radio.py" "$DPUSTA_DIR"
   travail="$(mktemp -d)"
   bash "$ULTRAWRT_DIR/integration/kernel/build-local.sh" "$travail/k" "uw-kernel-$$"
   ```
   Reprendre au contrôle `check-output` du §2.1, reconstruire et durcir `rootfs_a`, puis signer `boot_a` (§2.2). Utiliser de nouveaux chemins de sortie et, en cas de migration, conserver `SLOTA_HOST_KEY`. Protéger puis supprimer l’espace temporaire après vérification, car il contient la clé éphémère des modules.
2. **Migration uniquement.** Depuis la racine UltraWRT, revenir sur B pour que `p26` et `p28` soient démontés. Si le noyau installé sur A a été identifié comme 6.12.118 dans une session SSH authentifiée, utiliser `EXPECTED_KERNEL=6.12.118 ./integration/slotA-ipv6-trial.sh back` pour ce retour seulement. Pour A déjà en 6.12.122, utiliser `./integration/slotA-ipv6-trial.sh back`. En cas de doute sur la version ou sur le secours B, interrompre la procédure.
3. Depuis B, exporter `ALLOW_OLD_BOOT_SHA` (empreinte du `boot_a` précédent) et `EXPECTED_KERNEL=6.12.122`, puis exécuter `kernel`, `prepare`, `DRYRUN=1 trial`, `trial`, `verify-a` et `commit`.

---

## 6. Rappels après mise en service

- **Wi-Fi 5 GHz (`radio0`) :** commencer en HE80. Configurer le pays réel (CH en Suisse) et le chiffrement avant activation. Vérifier [les capacités et restrictions DFS](Network.md) avant tout essai HE160.
- **Carte SIM / 5G :** vérifier l’enregistrement et le trafic dans LuCI (**Réseau → UltraWRT**) ou via `ubus call telstra-cell status`.
- **Confidentialité :** ne jamais commiter de sauvegardes, journaux bruts, clés, adresses MAC/IPv6 personnelles ou images construites.

---

## 7. Procédure pour Windows (WSL 2 + clé USB Linux Live)

> **Statut.** Cette variante n’a pas été testée de bout en bout sur matériel. Ne jamais exécuter le flash (`slotA-ipv6-trial.sh`) depuis PowerShell, Git Bash (pas de sockets SSH `ControlMaster` ni de découverte IPv6 link-local compatible) ni depuis WSL 2 (le réseau NAT virtuel bloque `fe80::…%IFACE`).

### 7.1 Essai hors ligne et vérifications (Windows natif)

`Atelier.html` et `console/Apercu.html` s’ouvrent directement dans un navigateur. Depuis PowerShell à la racine du dépôt (avec Python 3 et Node.js 18+) :

```powershell
python -I tests/verifier.py
node integration/test-luci.cjs
node tests/publication.cjs
```

### 7.2 Sauvegarde eMMC initiale depuis une clé USB Linux Live

Avant de construire `rootfs_a` et `boot_a`, il faut vos propres copies `p41_rootfs_b.img` et `p39_boot_b.img` (ainsi que la sauvegarde complète des 51 partitions).

1. Démarrer le PC Windows sur une **clé USB Linux Live** (Ubuntu ou Debian Live) et garder le Wi-Fi coupé pendant les opérations sur le câble Ethernet.
2. Brancher uniquement le modem sur le port Ethernet du PC, repérer son interface (ex. `eth0` ou `enp...`) et **désactiver IPv4** dessus pour rester en IPv6 link-local isolé :
   ```sh
   export IFACE=eth0   # adapter au nom affiché par : ip -br link
   # Si NetworkManager gère l’interface :
   nmcli dev set "$IFACE" managed no 2>/dev/null || true
   sudo ip -4 addr flush dev "$IFACE"
   sudo ip link set "$IFACE" up
   ```
3. Monter un support privé (disque ou clé USB en `ext4` avec au moins **20 Go libres**, pour conserver `chmod 600`/`700`), définir `PRIV` dessus, puis exécuter exactement les étapes **§1.1, §1.2 et §1.3** (découverte `fe80::…`, `modem-b.known_hosts`, sauvegarde vérifiée des 51 partitions + `boot0`/`boot1` + GPT).

### 7.3 Construction hors ligne des images sous Windows (WSL 2 + Docker Desktop)

Une fois `p41_rootfs_b.img`, `p39_boot_b.img` et `$PRIV/hsm_test_keys` disponibles :

1. Installer **WSL 2 (Ubuntu)** (`wsl --install -d Ubuntu` dans PowerShell administrateur) et **Docker Desktop** avec l’intégration WSL 2 activée (Docker Desktop fournit l’émulation `linux/arm64` via QEMU ; la compilation est plus lente sur x86-64 que sur Apple Silicon).
2. Dans le terminal **Ubuntu (WSL 2)**, installer les prérequis (`perl` fournit `shasum`) :
   ```sh
   sudo apt update && sudo apt install -y git python3 openssh-client openssl perl
   ```
3. **Travailler dans le système de fichiers Linux de WSL (`$HOME/...`), jamais sous `/mnt/c/...`** (pour préserver les permissions `chmod 600`/`700`, les fins de ligne LF et les performances Docker) :
   ```sh
   export PRIV="$HOME/ultrawrt-priv"
   export ULTRAWRT_DIR="$HOME/UltraWRT"
   export DPUSTA_DIR="$HOME/telstra-5g-modem-2"
   mkdir -p "$PRIV" && chmod 700 "$PRIV"
   ```
   Copier `p41_rootfs_b.img`, `p39_boot_b.img`, `admin_ed25519(.pub)` et `hsm_test_keys` dans `$PRIV`, cloner ce dépôt dans `$ULTRAWRT_DIR` (`git clone -c core.autocrlf=false ...`), puis suivre intégralement les **§2.1, §2.2** (et **§5** pour Linux 6.12.122).
4. Recopier les fichiers produits (`boot-A.img`, `boot-A.img.sha256`, `racine-A.img`, `racine-A.img.sha256`, `hote-a.known_hosts`, `dropbear_ed25519_host_key`) sur votre support privé `ext4` et vérifier les empreintes SHA-256 après copie.

### 7.4 Essai unique (`TRIES=1`) et engagement depuis Linux Live

Redémarrer le PC sur la **clé USB Linux Live**, isoler de nouveau l’interface Ethernet en IPv6 link-local (§7.2), monter le support privé `$PRIV` (`chmod 600` sur les clés si nécessaire) et exécuter exactement les étapes **§3 et §4** avec `./integration/slotA-ipv6-trial.sh` (`status`, `DRYRUN=1`, `kernel`, `prepare`, `trial`, `verify-a`, `luci-tunnel`, `commit`).
