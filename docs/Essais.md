# Ce que les essais ont établi

## Dashboard 125a1f9d

Le 17 décembre 2026, une image privée `612-22-uw125a1f9d` a été installée manuellement sur un AW1000 Ultra Meteor2 avec OpenWrt 25.12.6 et Linux 6.12.122. Le suffixe identifie le correctif généré par les sources. Le système a redémarré automatiquement sur A. Les empreintes du sélecteur et des trois partitions de B étaient identiques avant et après ce redémarrage. Les témoins de démarrage étaient présents.

Les neuf onglets LuCI ont été parcourus sur ordinateur et en affichage mobile simulé. Actualisation manuelle et automatique, changement de langue et thème sombre ont fonctionné. Deux exceptions JavaScript liées à `uci.get` ont été relevées à la connexion et à la déconnexion, sans exception durant les tests du dashboard authentifié.

### Reprise automatique du WAN mobile

Une session LTE fonctionnait sur `ccmni1`. Après retrait volontaire de sa route par défaut IPv4, le superviseur a demandé la reprise à netifd. La première observation d’une liaison utilisable sur `ccmni2` est intervenue à 29 secondes. La porteuse, l’adresse et la route concordaient. Le pare-feu et le dashboard ont suivi. DNS et HTTPS ont réussi avant et après. Le secours indépendant du banc d’essai n’est pas intervenu.

Il s’agit d’une seule panne de route provoquée. Le délai mesuré concerne le retour local du WAN. Il ne décrit ni la durée de toute panne Internet ni les performances moyennes. Aucune mesure comparative de débit n’en découle.

### Observation 5G

Une sonde de laboratoire séparée a vérifié sur cet exemplaire l’activation de treize bandes NR déclarées compatibles. Le gardien du test a repris la session mobile après le changement. Trois pings ont réussi. Les observations ont alterné entre LTE B3 et 5G NSA sur n8 avec ancrage B3. La persistance du profil radio après redémarrage, la tenue de la 5G dans la durée et le verrouillage de cellule restent à vérifier.

Cette manipulation ne se lance pas à l’ouverture de Desktop. La préversion publique ne fournit ni profil universel, ni sonde d’activation des treize bandes, ni image à flasher. L’installation automatique par Desktop reste expérimentale.

## Dashboard 4e984ffc

Le 16 décembre 2026, un AW1000 Ultra Meteor2 a redémarré automatiquement sur A avec la version privée `612-21-uw4e984ffc`, OpenWrt 25.12.6 et Linux 6.12.122. La clé d’hôte attendue a été reconnue après 40 secondes. Le sélecteur et les trois partitions de secours B avaient les mêmes empreintes intégrales avant et après ce redémarrage. Aucun essai de panne forcée.

Les neuf onglets de LuCI ont été contrôlés après authentification aux formats ordinateur et téléphone. L’onglet Système indiquait A, la version lue dans `/rom` et les deux témoins présents. L’actualisation manuelle et la reprise du suivi ont réussi. Une erreur de lecture `uci/get` est apparue sur la page de connexion et à la déconnexion. Aucune exception JavaScript pendant le parcours authentifié.

Le test a utilisé un lot privé et une installation manuelle depuis B. L’image de démarrage sur A était déjà conforme. Seule l’image racine de A a été remplacée avant l’essai unique et la validation. Cette expérience ne valide ni l’installation automatique par Desktop, ni le retour après panne, ni les performances mobiles. Les données mobiles étaient déconnectées. La réception LTE et NR et le verrouillage de cellule restent à essayer avec une SIM active.

Le suffixe `4e984ffc` identifie le correctif du dashboard testé. La version publique Desktop contient les sources nécessaires aux compilations privées. Elle ne contient aucune image de l’appareil ni clé d’hôte.

## Dashboard ba97d44d

Le 15 décembre 2026, un AW1000 Ultra Meteor2 sans SIM a redémarré automatiquement sur A après validation de l’essai unique. La version privée `612-20-uwba97d44d` utilise OpenWrt 25.12.6 et Linux 6.12.122. Le suffixe correspond aux huit premiers caractères du SHA-256 du correctif local du dashboard. L’alpha 2 renomme ensuite un compteur JavaScript local pour éviter un faux positif du contrôle de publication.

| Contrôle | Observation |
|---|---|
| Redémarrage normal par Ethernet | Clé d’hôte de A reconnue après 41 s. Nouvel identifiant de démarrage, racine p28 et deux témoins de santé présents. Ce délai mesure le retour de SSH. |
| Sélecteur et secours | Sélecteur p1 inchangé. Même SHA-256 intégral avant et après pour chacune des partitions p39, p40 et p41. Leur protection en lecture seule était active. |
| Dashboard LuCI authentifié | Neuf sections aux formats 1 240 × 770 et 390 × 844 dans Brave. Français, anglais, thèmes, pause, reprise et actualisations manuelle et automatique contrôlés. LuCI refuse une lecture de configuration sur la page de connexion. Aucune exception observée pendant les tests authentifiés. |
| Sans SIM | Modem non enregistré. ECELL ne rapportait que des entrées UMTS. Aucune cellule LTE ou NR affichée. Les commandes d’application radio sont restées désactivées. |

Le contrôle des périphériques a utilisé le repli BusyBox de [l’outil de préparation](../integration/slotA-ipv6-trial.sh) lorsque `stat` manquait. L’essai ne qualifie ni les installateurs graphiques, ni une récupération après panne, ni la 4G ou la 5G avec SIM. Les images, sauvegardes et données propres à l’appareil restent privées.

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
