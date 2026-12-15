# Ce que les essais ont établi

## AW1000 Ultra sur Ethernet isolé

L’essai du 14 décembre 2026 a remplacé temporairement l’environnement utilisateur en mémoire en conservant le noyau vendeur 4.19.190. La SIM était retirée et le WAN débranché. Le Mac a reçu 23 rapports conformes, dont le dernier 299 secondes après la demande de basculement.

Après le redémarrage, la clé hôte initiale a été reconnue. Le montage de `/rom` sur la partition 41 et les métadonnées vérifiées ont confirmé le retour sur B. Cet essai ne démontre pas que B pourrait récupérer un échec de démarrage sur A.

## Machine virtuelle

| Contrôle | Résultat observé |
|---|---|
| [Ethernet](qemu-ethernet.txt) | Système en mémoire, disque témoin en lecture seule, aucune route par défaut |
| [Console française](qemu-console.txt) | Rapport validé, clés inattendues et commande non prévue refusées, redémarrage temporisé |
| [LuCI](qemu-luci.txt) | Connexion en français, accès anonyme refusé, lecture de l’état admise, opérations radio non accordées à la vue |

Ces extraits documentent des essais antérieurs. Les tests livrés avec le dépôt permettent de vérifier les pages et les règles d’accès hors ligne. Ils ne recréent pas la machine virtuelle.

## Mise à jour Linux 6.12.122 sur l’emplacement A (15 décembre 2026)

Passage de `6.12.118` (`owrt15`) à **Linux 6.12.122** compilé localement avec [UltraWRT-6.12.122.patch](../integration/UltraWRT-6.12.122.patch) (correctif FORTIFY sur le message d’horloge CCCI, `ccci_private_log.c` GPL-2.0, corrections de formatage/prototypes et tests ASan/UBSan [tests_radio.py](../integration/tests_radio.py)). La mise à jour a suivi un aller-retour propre par l’emplacement B (`back`, confirmant en conditions réelles le retour sur B), puis écriture atomique de `boot_a` + `rootfs_a` (`6.12.122` + modules Wi-Fi signés correspondants) et essai unique (`TRIES=1`).

| Contrôle sur matériel réel (6.12.122) | Résultat observé |
|---|---|
| Noyau et démarrage | `Linux 6.12.122 #1 SMP aarch64`, `bootslot=a`, `root=/dev/mmcblk0p28`, `tainted=0`, zéro avertissement noyau/FORTIFY dans `dmesg` |
| Surveillance et secours B | `/tmp/bootguard.ok` et `/tmp/telstra/OK` validés après 90 s ; `p39` (`boot_b`) et `p40` (`rootfs_sig_b`) inchangés, `p39`/`p40`/`p41` verrouillés `ro=1` |
| Wi-Fi 6 (2× MT7915) | Modules signés `6.12.122` (`mt76`, `mt76_connac_lib`, `mt7915e`) chargés sous `MODULE_SIG_FORCE=y` (`tainted=0`), `phy0` (5 GHz) et `phy1` (2,4 GHz) détectés |
| Modem 5G et thermiques | Dialogue AT/MIPC (`telstra-at AT+CGMR`), `ubus call telstra-cell status` opérationnel (`antenna: internal`), 17 zones thermiques lues (38,7–44,8 °C) |
| Engagement A/B | `misc` engagé sur A (`A=15/2/1`, `B=14/2/1` en secours) après validation complète |

## Déploiement initial Linux 6.12.118 + OpenWrt 25.12.6 sur l’emplacement A (15 décembre 2026)

L’installation a suivi un essai unique (`TRIES=1`) sur l’emplacement A uniquement (`boot_a` / `p26` + `rootfs_a` / `p28`) sur liaison Ethernet IPv6 link-local isolée, après sauvegarde complète vérifiée et en laissant l’emplacement B (`boot_b`, `rootfs_sig_b`, `rootfs_b`) intact en secours.

| Contrôle sur matériel réel | Résultat observé |
|---|---|
| Noyau et démarrage | `Linux 6.12.118 #181 SMP aarch64` (`owrt15`), `bootslot=a`, `root=/dev/mmcblk0p28`, `tainted=0` |
| Surveillance et stockage | `/tmp/bootguard.ok` et `/tmp/telstra/OK` validés après 90 s, partitions B (`p39`/`p40`/`p41`) verrouillées en lecture seule (`ro=1`), empreintes `boot_b` et `rootfs_sig_b` inchangées |
| Réseau filaire | Pont LAN (`lan0`–`lan4` sur commutateur MT7531) actif en Gigabit ; port 2,5 G (`eth0`) séparé sur `wanb` ; adresses MAC matérielles reprises depuis `nvcfg` |
| Wi-Fi 6 (2× MT7915) | Modules signés `mt76`, `mt76_connac_lib` et `mt7915e` chargés (`tainted=0`) ; `phy0` (5 GHz `HE80`) et `phy1` (2,4 GHz `HE20`) détectés et laissés désactivés par sécurité au premier démarrage |
| Modem 5G et thermiques | `ccci_fsd`, `ccci_mdinit` et `mtk_netagent` actifs ; dialogue AT/MIPC validé (`telstra-at AT+CGMR`), `ubus call telstra-cell status` opérationnel (`antenna: internal`), 17 zones thermiques lues (41–48 °C) |
| Accès et LuCI | Dropbear limité à `br-lan` par clé Ed25519 uniquement (aucun mot de passe SSH, aucun Telnet) ; `uhttpd` limité à `127.0.0.1:80` avec interface LuCI française vérifiée par tunnel SSH local |
| Engagement A/B | Métadonnées `misc` engagées sur A (`A=15/2/1`, `B=14/2/1` en secours) après validation complète |

Tests restant à mener selon l’usage : connexion cellulaire avec carte SIM insérée, activation Wi-Fi chiffré (WPA2/WPA3) et test 2,5 G sur `eth0`.
