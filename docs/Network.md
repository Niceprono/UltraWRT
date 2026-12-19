# Réseau de l’AW1000 Ultra

Cible exclusive du profil expérimental : le **Meteor2 MT6890**, sous Linux 6.12.122 sur A. Les [essais antérieurs](Essais.md) établissent la détection de deux radios et du LAN sur un exemplaire. Aucun nouveau résultat de débit, de consommation électrique ou de latence sur appareil ne découle de l’analyse ci-dessous.

## Diagnostic sans changement

L’outil [profile.sh](../integration/network/profile.sh) est indépendant de l’image. Il n’installe rien, n’ouvre aucun port et ne fait aucun appel réseau externe. Sur un ordinateur Linux ou macOS déjà configuré pour A selon le [guide de déploiement](Deploiement-612.md), utiliser le câble sur un port LAN Gigabit. Définir `ROUTER_A_LL` avec l’adresse IPv6 locale de **A** sans suffixe et `IFACE` avec le nom de l’interface Ethernet. Vérifier les empreintes du dépôt et de la clé hôte avant d’envoyer le script local.

```sh
ssh -F /dev/null -6 -T -i "${ADMIN_KEY:?}" \
  -o IdentitiesOnly=yes -o PreferredAuthentications=publickey \
  -o HostKeyAlias=ultrawrt-a -o HostKeyAlgorithms=ssh-ed25519 \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="${SLOTA_HOST_PUB:?}" \
  -o GlobalKnownHostsFile=/dev/null -o ForwardAgent=no -o ForwardX11=no \
  "root@${ROUTER_A_LL:?}%${IFACE:?}" 'sh -s -- standard' < integration/network/profile.sh
```

La sortie indique le périphérique mobile de `network.interface.wan`, les compteurs par cœur, les interruptions détectées, les masques de réception et d’émission, les disciplines de file, la mémoire en kio, les températures en millièmes de degré Celsius et le pays déclaré par `iw`. Les vitesses de lien Ethernet sont en Mbit/s. Une ligne absente ou `?` indique une donnée indisponible. Par exemple, `ethtool` est facultatif. Les options UCI indiquent la **configuration demandée**, à comparer à l’état effectif avant un essai. Ne pas diffuser les relevés bruts.

## Profils d’essai

Remplacer uniquement la commande distante entre apostrophes du diagnostic par l’une des commandes suivantes. `plan` prévisualise la cible sans écrire et sans certifier les prérequis de l’essai. La durée de `trial` va de 1 à 300 secondes de temporisation, auxquelles s’ajoute le temps des vérifications. Les noms des profils indiquent **une hypothèse à tester**.

| Profil | Exemple | RPS sur le WAN mobile | Hypothèse et compromis |
| --- | --- | --- | --- |
| Standard | `sh -s -- standard` | Inchangé | Lecture seule, choix par défaut. La politique amont attend le masque 4. |
| Performance | `sh -s -- plan performance` puis `sh -s -- trial 90 performance --experimental` | 6, CPU1 et CPU2 | Répartir plusieurs flux au prix de transferts entre cœurs et d’une concurrence possible avec les IRQ et le Wi-Fi. |
| Faible latence | `sh -s -- trial 90 latency --experimental` | 2, CPU1 | Faire converger la réception logicielle et les IRQ modem. Une saturation de CPU1 peut augmenter la latence. |
| Économie d’énergie | `sh -s -- trial 90 eco --experimental` | 0, RPS désactivé | Limiter les réveils interprocesseurs, au risque de concentrer la charge. Ne change ni tension ni fréquence. Mesurer les watts à la prise. |
| Personnalisé | `sh -s -- trial 90 custom 8 --experimental` | Un chiffre hexadécimal minuscule, 0 à f | Exemple CPU3, déjà sollicité par le Wi-Fi 2,4 GHz. Le masque 4 est refusé car identique à la référence. |

L’essai exige un arbre de périphériques et une ligne de démarrage concordants, les quatre CPU en ligne, les deux IRQ dédiées au masque 2, un WAN actif de protocole `telstra` sur `ccmniN` en IP brute, une file RX unique avec RPS à 4 et RFS désactivé. Il refuse une configuration SQM existante, une discipline autre que `fq_codel` seule en racine, le pilotage général des paquets ou un offload actif dans UCI. Un fichier de configuration SQM présent, même désactivé, suffit à le bloquer. Ne pas supprimer des réglages pour passer un contrôle. Exclure les règles nftables manuelles d’accélération et les services tiers modifiant les affinités avant d’essayer. L’outil ne détecte pas toutes les politiques externes.

**Retour.** La seule écriture de réglage porte sur `queues/rx-0/rps_cpus` de l’interface détectée. Le script utilise un verrou dans `/tmp`, vérifie la relecture, surveille le masque et l’index de l’interface et relit netifd environ toutes les dix secondes. À la fin, en cas d’échec ou sur HUP, INT, TERM ou PIPE, il tente de restaurer 4 et contrôle la relecture. Il ne remplace pas une valeur tierce ou une interface recréée. Après tout arrêt, refaire le diagnostic. Une perte SSH ne garantit pas l’envoi d’un signal. Un arrêt brutal du processus peut laisser le réglage en RAM. Si nécessaire, depuis un second accès LAN déjà établi, après avoir vérifié l’arrêt de l’essai, l’index, le nom et le masque effectif, remettre manuellement `4` dans le même fichier sysfs, vérifier puis retirer le répertoire vide `/tmp/ultrawrt-rps.lock` avec `rmdir`. Ne rien forcer si la cible a changé. Aucun changement de l’essai ne survit à un redémarrage. Ne jamais redémarrer une installation en cours d’écriture ou en attente de validation pour ce seul motif.

## Interpréter les mesures CPU et réseau

Analyse de [dpusta à la révision 03986f7](https://github.com/dpusta/telstra-5g-modem-2/tree/03986f7b23443897ffd5282b7848933e825eb063) et de Linux 6.12.122. Le changement suivant en amont (`8aea8f6`) concerne la validation des fichiers du modem. Les observations du développeur amont concernent son exemplaire.

- **IRQ.** `openwrt612/files/usr/sbin/telstra-tune` place déjà `DPMAIF_AP` et `CCIF_AP_DATA` sur CPU1. Les libellés viennent de `request_irq` dans `eccci/hif/ccci_hif_dpmaif.c` et `ccci_hif_ccif.c`. Les numéros sont lus dans `/proc/interrupts` à chaque exécution. Vérifier les variations des compteurs et l’affinité effective. Le traitement différé peut changer de cœur.
- **RPS.** L’amont fixe tous les `ccmni*` à 4, `phy0-ap0` à 4 et `phy1-ap0` à 8. Le masque 6 annoncé par BYTE recouvre alors CPU2 du Wi-Fi et CPU1 des IRQ. Il ne démontre pas une séparation complète. Le hachage RPS répartit des flux, un flux unique peut rester sur un cœur. Mesurer le débit multi-flux, le réordonnancement UDP, les pertes et la latence sous charge. `99-telstra-tune` réapplique la politique lors de certains événements réseau. Rejeter les mesures si les masques changent en cours d’essai.
- **XPS et steering.** `ccmni_init` alloue une RX et, selon les capacités, deux TX. Le pilote gère notamment une file rapide. L’outil relève XPS sans modifier cette sélection. `92-telstra-steering` signale un blocage TX Ethernet avec le pilotage générique OpenWrt. Le laisser désactivé. Voir [Linux, répartition réseau](https://docs.kernel.org/networking/scaling.html).
- **GRO, GSO, TSO.** GRO agrège en réception. GSO segmente à l’émission et TSO peut déléguer la segmentation TCP au matériel. `ccmni_dev_init` active GRO sous conditions et ne déclare pas explicitement TSO. Comparer les états effectifs avec `ethtool -k` si disponible. Isoler les changements de pilote des essais RPS. Le profil ne modifie aucun sysctl.
- **Offload et files.** `93-telstra-firewall` désactive l’offload logiciel en raison de gigue UDP rapportée. Aucune accélération matérielle de CCMNI démontrée par la présence de WED ou du pilote Ethernet. Le noyau cible inclut `fq_codel`, CAKE, IFB et HTB. Une file équitable ne maîtrise pas à elle seule le goulot radio. Pour étudier SQM séparément, mesurer le débit soutenable dans les deux sens, limiter d’abord en dessous de ce débit puis ajuster sous charge. Comparer la perte de débit utile et la charge CPU à la baisse de latence. Vérifier la disponibilité des paquets SQM, de leurs options `tc` et la persistance des files après reconnexion. Le hotplug amont peut remplacer CAKE. Conserver les offloads désactivés et revenir au profil de files antérieur après l’essai.
- **Température et énergie.** Les fragments `kernel-port/config/netboot.config` désactivent CPU_FREQ et CPU_IDLE. Un profil ne peut donc pas simplement choisir un gouverneur. Conserver toutes les protections thermiques. Comparer `MemAvailable`, les températures et l’énergie par Gio à charge et ventilation identiques. Les maxima de buffers de 4 Mio du portage sont des plafonds. Les champs `cpuN` de `/proc/stat` sont des temps cumulés, `NET_RX` et `NET_TX` des exécutions de SoftIRQ. Prendre les différences entre deux relevés, sans confondre compteurs et pourcentages. Garder la même cadence de supervision, y compris pendant le témoin, et quantifier son coût.

## Wi-Fi en Suisse

La configuration de départ proposée pour un appareil **situé en Suisse** dans LuCI, **Réseau → Sans-fil**, est `CH` sur chaque radio, HE20 en 2,4 GHz et HE80 en 5 GHz. Garder les radios coupées jusqu’à la définition d’une clé unique et d’une politique de sécurité. Utiliser le pays réel ailleurs. Aucune modification automatique du pays, de la puissance, des canaux, des chaînes ou de la calibration.

1. Vérifier avec un second appareil dès la mise sous tension qu’aucun réseau ouvert temporaire n’apparaît, y compris après réinitialisation sur un appareil de laboratoire. Le script amont `telstra-wifi` attend la création de la configuration avant la désactivation des radios. Une observation tardive ne suffit pas. Il charge les copies de calibration propres au boîtier en RAM et demande le rechargement de la base réglementaire. Vérifier la présence des deux radios, de la base signée acceptée par cfg80211 et du pays effectif avec `iw reg get`.
2. Examiner localement `iw phy phyN info` pour chaque radio. Le diagnostic ne retient que les largeurs HE annoncées en mode point d’accès. Pour le détail, vérifier les tables MCS/NSS RX et TX, les fréquences autorisées, les restrictions d’intérieur, les canaux interdits et DFS. La sélection automatique dépend de la compilation ACS de hostapd et des mesures disponibles. Utiliser uniquement un bloc réglementaire valide sur toute la largeur. Conserver détection radar, délai CAC et périodes d’indisponibilité. Ne jamais forcer un canal si le démarrage échoue.
3. [mt7915/init.c](https://github.com/gregkh/linux/blob/v6.12.122/drivers/net/wireless/mediatek/mt76/mt7915/init.c) calcule dans `mt7915_init_he_caps` la moitié des flux spatiaux à 160 MHz pour le MT7915 hors DBDC, soit deux avec quatre flux initiaux. En DBDC sur cette puce il n’annonce pas HE160. Deux puces PCIe ne prouvent pas le mode de chacune. `mac.c` configure une détection radar supplémentaire à 160 MHz. Réserver HE160 à une comparaison HE80/HE160 sur bloc autorisé avec clients 80 et 160 MHz. Vérifier largeur réellement négociée, flux, erreurs, reprises DFS, débits dans chaque sens et couverture. Aucun doublement automatique du débit.
4. Dans `mt7915_mcu_sta_muru_tlv` de `mcu.c`, l’OFDMA descendant est demandé, le MU-MIMO descendant dépend des capacités et l’activation explicite du MU-MIMO montant exclut le MT7915. Le firmware et les clients déterminent l’utilisation réelle. Comparer plusieurs clients simultanés. Le choix d’une bande Wi-Fi par le client est distinct de la sélection LTE de `telstra-bandsteer`. Aucun service de pilotage Wi-Fi ajouté.
5. Le portage demande `wpad-basic-mbedtls`. Vérifier WPA3-SAE avec protection des trames de gestion obligatoire, puis WPA2-PSK/CCMP ou transition SAE/PSK pour les clients anciens selon le besoin. Confirmer les associations et le refus des clés erronées sur chaque bande. Pour un réseau invité, prévoir un réseau IP distinct, une zone pare-feu dédiée avec transfert seulement vers WAN, DHCP/DNS et ICMPv6 indispensables, aucun accès LAN ou administration, isolation des stations et séparation entre points d’accès. Tester IPv4 et IPv6 entre invités, entre bandes et vers le LAN. L’isolation d’un seul BSS ne couvre pas ces cas. Aucun réseau invité préactivé.

## Ethernet, VLAN et pont

La préparation intermédiaire 4.19 de dpusta peut inclure `telstra-phy`, `aqrd` et deux fichiers de micrologiciel PHY. Sous Linux 6.12, le pilote natif `realtek` gère le RTL8221B. UltraWRT importe uniquement les six exécutables modem prévus depuis cette étape intermédiaire. Un transfert intégral de `opt/telstra` pourrait importer un septième exécutable et faire échouer le contrôle amont. Voir le [DTS de la carte](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/kernel-port/backport/arch/arm64/boot/dts/mediatek/mt6890-meteor2.dts#L641).

Le DTS `mt6890-meteor2.dts` distingue le PHY externe RTL8221B du port `eth0` et le lien CPU interne fixe à 2,5 Gbit/s du MT7531 sur `eth1`. Les prises LAN Gigabit utilisent DSA. Le débit du lien CPU ne prouve aucune négociation externe. Conserver `eth0` dans `wanb` et l’administration sur `br-lan`. En labo isolé, utiliser un pair 2,5 Gbit/s sur `eth0`, vérifier les deux extrémités, le duplex et les compteurs d’erreurs avant essais bidirectionnels. Un seul client LAN Gigabit limite le débit de bout en bout.

Le noyau inclut 802.1Q. Tester les VLAN via filtrage du pont DSA avec un port d’administration de secours, sauvegarde privée et application LuCI avec retour temporisé. Garder WAN et LAN séparés. Le pilote CCMNI indique `NETIF_F_VLAN_CHALLENGED` et fonctionne ici en IP brute. Un pont Ethernet local ne réalise donc pas un passthrough IP cellulaire. Ne pas ajouter CCMNI au pont ni désactiver le pare-feu. La délégation d’adresse opérateur, l’IPv6 et la compatibilité CGNAT restent à étudier séparément.

## Reproduire les contrôles hors appareil

```sh
sh -n integration/network/profile.sh
shellcheck integration/network/profile.sh
python3 -I -B integration/network/test_profile.py
```

Les neuf tests remplacent les chemins système, UCI, netifd, `tc` et `iw` par des données locales. La variable de test `PROFILE_SHELL` peut désigner un exécutable `ash` BusyBox. Ils vérifient notamment les refus, la prévisualisation, les quatre variantes expérimentales, la perte du lien, les changements externes, le remplacement de l’interface et un signal TERM. Ils ne modélisent ni le coût réseau, ni les écritures réelles de sysfs, ni les courses avec hotplug.
