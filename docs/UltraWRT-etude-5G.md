# UltraWRT · Conserver la 5G et administrer le routeur en français

**Étude au 14 décembre 2026** · Arcadyan AW1000 Ultra · Copies A et B · Aucune installation

> **Document historique.** Cette étude précède l’installation du 15 décembre 2026. Sa recommandation de ne pas flasher décrit l’état des connaissances à cette date. Pour la suite, voir le [bilan des essais](Essais.md) et le [guide de déploiement](Deploiement-612.md).

## Décision proposée

Étudier le portage **OpenWrt 25.12.6 pour Telstra Meteor2** et développer une page LuCI française limitée à la consultation. Garder l’AW1000 isolé. Aucun des deux emplacements sauvegardés ne constitue un retour constructeur vérifié. **Ne pas flasher à ce stade.**

L’arbre matériel lu indépendamment dans p26 et p39 donne le modèle `AW1000_Ultra` et les trois identifiants `mediatek,evb6890v1_64_cpe`, `mediatek,mt6890` et `telstra,meteor2`. La correspondance avec le portage est forte. La révision physique, la version du micrologiciel radio et la récupération restent à confirmer sur cet exemplaire.

[Maquette française hors ligne](UltraWRT-interface-locale.html) · [Inventaire par paquet](UltraWRT-composants.tsv) · [Comparaison A/B](UltraWRT-comparaison-AB.md)

## Quelle mise à jour viser ?

Au 14 décembre, [OpenWrt indique 25.12.6](https://downloads.openwrt.org/) comme version stable, publiée le 18 octobre 2026. La [branche 19.07 a atteint sa fin de maintenance](https://lists.openwrt.org/pipermail/openwrt-announce/2022-April/000027.html). Le numéro de version affiché par le vendeur ne permet pas de déterminer les correctifs qu’il a rétroportés.

| Piste vérifiée | Apport pour UltraWRT | Décision |
|---|---|---|
| [dpusta · telstra-5g-modem-2](https://github.com/dpusta/telstra-5g-modem-2) | Portage communautaire pour Meteor2 MT6890. L’auteur rapporte des essais sur matériel réel avec Linux 6.12.118, OpenWrt 25.12.6, 5G NSA, LTE, IPv6, Wi-Fi et LuCI cellulaire. | Meilleure piste à étudier. La [publication owrt15](https://github.com/dpusta/telstra-5g-modem-2/releases/tag/v25.12.6-6.12-owrt15) du 12 décembre fournit des composants du noyau. Il reste à construire une image adaptée avec certains fichiers du fabricant. |
| [disclosurez · AW1000Ultra-OpenWRT](https://github.com/disclosurez/AW1000Ultra-OpenWRT) | Personnalisation de LuCI sur la branche vendeur 19.07.7 et le noyau 4.19.190. | Référence ergonomique. Elle conserve l’ancienne base. Les fonctions externes proposées sortent du périmètre local. |
| [Images officielles arcadyan_aw1000](https://downloads.openwrt.org/releases/25.12.6/targets/qualcommax/ipq807x/) | Images destinées à la plateforme Qualcomm IPQ807x. L’[index MediaTek](https://downloads.openwrt.org/releases/25.12.6/targets/mediatek/) ne propose pas de cible MT6890 correspondante. | **Incompatibles avec cet Ultra.** Le nom AW1000 seul est insuffisant. |

Le [portage 6.12](https://github.com/dpusta/telstra-5g-modem-2/blob/main/openwrt612/README.md) utilise ses propres pilotes et mécanismes de gestion du modem. Il conserve des éléments propriétaires et ne met pas à jour le micrologiciel du modem cellulaire ni les chargeurs de démarrage. Les [essais publiés](https://github.com/dpusta/telstra-5g-modem-2/blob/main/kernel-port/STATUS.md) ne valident ni notre carte SIM, ni notre opérateur, ni la 5G autonome sur cet appareil. À la date d’une éventuelle construction, revérifier la stable officielle, la révision compatible du portage, sa provenance et les correctifs. La dernière version amont ne suffit pas à garantir la sécurité de l’ensemble.

## Ce que la copie révèle sur la connexion mobile

Dans B, `wan` et `wan6` utilisent **ccmni1** avec DHCP et DHCPv6. Le profil de carte dans `/etc/board.d/99-default_network` désigne également ccmni1 pour Meteor2. Le réglage de diagnostic 3ginfo mentionne **ccmni2**. Il faut vérifier l’interface active avant d’afficher des compteurs. Le trafic cellulaire ne se déduit pas de la seule valeur de 3ginfo.

Le script `mipc_wan.init` peut reconfigurer la connexion avec la SIM et l’APN. Il consulte `/data/startup_option` et le réglage d’autoconfiguration. La valeur livrée dans `/etc/startup_option` vaut 1. Le fichier de travail relève de `user_data` (p50 d’après le relevé SSH et `/etc/fstab`), hors des six sauvegardes. **Le mode effectif n’est donc pas établi.** La copie sans SIM ne montre pas la séquence d’enregistrement radio complète.

### Composants à conserver sur la base actuelle

| Fonction | Éléments observés | Justification et niveau de certitude |
|---|---|---|
| Démarrage matériel et données radio | Noyau, arbre matériel, `0mount_all`, `1restore`, `mtk_nvram`, `nvram_daemon`, `libnvram`, `ccci_fsd`, `ccci_mdinit`, `libccci` | Priorité maximale. Liens de démarrage précoces, bibliothèques liées et rôle corroboré par les [observations sur Meteor2](https://github.com/dpusta/telstra-5g-modem-2/blob/main/docs/FINDINGS.md). Les partitions de calibration et de micrologiciel radio ne sont pas dans la sauvegarde des six images. |
| Commande du modem et trafic | `mipc`, `libmipc_msg.so`, `mipc-wan`, `mipc_wan_cli`, profils APN, `mtk_netagent`, pilotes CCMNI et intégration `netifd` | Le client et l’agent lient la même bibliothèque MIPC. Les scripts de protocole prennent en compte l’agent. Le client est également utilisé par des fonctions LuCI. |
| Température, antennes et carte | `thermal_core`, `thermal_monitor`, pilotes Fibocom RF, broches et révision PCB, gestion des antennes et fin de démarrage A/B | À préserver par précaution. Le portage 6.12 annonce une régulation thermique différente. Ne pas transposer ce choix au noyau vendeur. |
| Services à dépendances incertaines | `ql-netd`, `ql-ril-service`, `libql_at`, `libql_mipc`, `atcid`, `atci_service`, `fibofwa`, `fibowebs`, `fibocom-nw-status-app` | Éviter tout retrait initial. Certains sont conditionnels ou servent au diagnostic. Leur nécessité pour les seules données 5G reste à vérifier. Les services Fibocom dépendent notamment du mode de démarrage. |
| Routeur et récupération | `procd`, `ubus`, UCI, `netifd`, pare-feu, DNS, DHCP, délégation IPv6, accès d’administration local vérifié | Nécessaires aux fonctions retenues pour UltraWRT. Conserver une voie d’administration éprouvée pendant les essais. |
| Wi-Fi actuel | `kmod-mt_wifi`, `kmod-warp`, `kmod-wifi_md_coex`, gestion Wi-Fi MediaTek | La pile actuelle dépend de ces modules. Le portage 6.12 utilise une autre pile. La migration du Wi-Fi doit être validée séparément. |

### Trois pièges pour une suppression par paquet

1. **Telnet.** Le fichier `/etc/init.d/telnetd` appartient à `mipc-wan`. Le programme Telnet relève de BusyBox. Écarter le service de la future image tout en conservant les fonctions mobiles et système requises. Le relevé précédent confirme le service actif. Aucun nouvel accès Telnet n’a été tenté.
2. **API du fabricant.** `modem_tools` fournit ensemble `/bin/modem_webapi` et `/bin/modem_status`. Le second est référencé dans les deux noyaux et dans le profil FG360 de 3ginfo. Les [notes du portage](https://github.com/dpusta/telstra-5g-modem-2/blob/main/docs/STOCK-FIRMWARE.md) décrivent une dépendance au démarrage sur un autre exemplaire. Ne pas supprimer ce paquet. Isoler l’API et qualifier une source de mesures indépendante.
3. **3ginfo-lite.** Le paquet regroupe l’affichage, la restauration de réglages radio, la gestion du TTL et le transfert SMS. Dans B, la restauration des choix de bandes et de cellule est activée, celle de l’APN et le transfert SMS sont désactivés. La présence d’une option de restauration ne prouve pas qu’une sélection soit enregistrée. Séparer l’affichage des automatismes.

### Fonctions candidates à l’exclusion dans une future image

| Groupe | Proposition |
|---|---|
| Test et administration | Exclure Telnet et les utilitaires de certification `sigma_dut`, `sigma_daemon` et `wfa_dut` après essai Wi-Fi. Conserver un seul service SSH local une fois la voie de secours éprouvée. |
| Tunnel et proxy | Écarter par défaut Tailscale, ZeroTier, Xray, OpenClash, PassWall, PassWall2, SSR-Plus et leurs pages. VPN classiques en option selon besoin. Ne pas retirer leurs bibliothèques partagées par déduction. |
| Accès distants et automatisations | Pas de transfert SMS, de relais cloud, de DDNS, d’UPnP ou de traitement TTL dans la première version. Conserver DNS et DHCP locaux. Remplacer les fichiers de pare-feu par une configuration cohérente avec les composants retenus. |
| Fonctions non démontrées | Attendre avant de trancher pour la téléphonie, les services AT, le suivi matériel, le diagnostic, les mises à jour du fabricant et `luci-app-authcode`. La présence d’un module ne démontre pas son utilisation. |

Ces décisions visent une construction séparée. Aucune désinstallation n’est proposée sur la copie en service. Le firmware livré contient des scripts d’initialisation susceptibles de remettre certaines fonctions en place.

## Comparaison avec les constats publics de sécurité

Un propriétaire [décrit un appareil d’occasion déjà associé à un réseau Tailscale tiers](https://blog.euhe.eu/posts/second-hand-router-backdoor/). Le [même auteur documente plusieurs marqueurs](https://github.com/dpusta/telstra-5g-modem-2/blob/main/docs/STOCK-FIRMWARE.md). Ces sources décrivent son appareil et ne constituent pas deux confirmations indépendantes.

- Dans nos copies, la chaîne `HNXYWIFI` apparaît dans quatre exécutables de base cités dans ses notes, dont le démon Tailscale. Le binaire Xray remplacé dans la couche de B ne contient plus cette chaîne. Le script d’antenne contient aussi une référence de téléchargement. Sa fonction de démarrage ne l’utilise pas directement. Aucun contenu distant de ce script n’a été récupéré.
- La configuration Tailscale de B est identique à celle de la base. Le dernier état observé précédemment était `NeedsLogin`. Le fichier d’état privé n’a pas été décodé. **Aucune association au réseau du vendeur ni intrusion n’a été établie.** Ces ressemblances justifient de conserver l’isolement et d’éviter de reprendre ces binaires dans la future interface.

## Interface UltraWRT entièrement locale

**La maquette fournie est autonome.** Ouvrir le fichier HTML sur le Mac, choisir « Sans SIM » ou « Exemple 5G », puis sélectionner une des trois vues. Les données sont fictives. Le fichier n’utilise ni JavaScript, ni bibliothèque externe, ni stockage persistant. Il ne lit aucune donnée du routeur. Les six combinaisons ont été vérifiées dans WebKit à 390 et 1 280 pixels de large, sans chargement de ressources externes.

**Pour la future version embarquée**, privilégier une page [LuCI](https://github.com/openwrt/luci) française sur un système maintenu. L’image actuelle contient déjà douze catalogues français. Ils constituent un point de départ pour le vocabulaire. Le portage 6.12 propose sa propre page cellulaire. Il faudra comparer son modèle de données aux besoins ci-dessous, puis utiliser des traductions compatibles avec la version choisie.

| Vue | Données utiles | Comportement attendu |
|---|---|---|
| Vue d’ensemble | SIM présente ou absente, enregistrement, session de données, interface, durée et compteurs | Séparer « routeur joignable », « réseau mobile enregistré » et « Internet disponible ». Aucun test Internet automatique. |
| Signal radio | Technologie LTE, 5G NSA ou SA si rapportée, bande, RSRP, RSRQ et SINR, horodatage | Séparer LTE et NR uniquement si la source les distingue. Afficher « indisponible » pour une valeur absente ou périmée. |
| Accès local | État de la session, langue, accès LAN, état des mesures | HTTPS sur le LAN de gestion, authentification locale et session limitée. Aucun compte tiers ni dépendance au WAN. |

Le navigateur ne devrait recevoir que les champs nécessaires via une méthode locale dédiée, avec des [droits RPC explicites](https://github.com/openwrt/luci/blob/master/modules/luci-base/root/usr/share/rpcd/acl.d/luci-base.json). La vue existante `3gdetail.js` exécute un script généraliste et son module distingue des droits de lecture et d’écriture. Pour UltraWRT, aucun accès générique aux fichiers, aucune commande libre et aucune modification radio ou SMS depuis cette vue. Exclure les identifiants d’abonné, les clés, les SMS, les fichiers d’état et les réponses brutes. Charger les polices, icônes, scripts et traductions depuis l’appareil. Vérifier le fonctionnement WAN débranché puis surveiller les destinations réseau du navigateur et du service avant validation.

## Portée et vérification

L’[inventaire](UltraWRT-composants.tsv) recense les 864 paquets de B, leur version, leurs liens de démarrage attribuables et les dépendances déclarées dans les deux sens. Les alias de paquets `ip`, `wget` et `libncursesw6` ont été résolus à partir de `Provides`. La sélection conservatrice de 53 paquets de départ entraîne 83 autres dépendances déclarées. **Ces 136 noms ne constituent pas une image minimale fonctionnelle.** Le tableau classe aussi 25 options hors socle et laisse 328 paquets sans décision. Les appels de scripts, les programmes non attribués par opkg et les pilotes intégrés au noyau ne sont pas tous décrits dans les dépendances.

Les prochaines vérifications utiles sont l’identification de la variante radio et du mode de démarrage effectif, la conservation privée des données matérielles et de la configuration LuCI, puis la validation d’une méthode de récupération. Les essais de SIM, de reconnexion, de température en charge, de Wi-Fi, d’IPv6 et de redémarrage restent à faire dans un environnement maîtrisé. L’auteur du portage ne présente pas de récupération USB éprouvée pour ce modèle. Aucun basculement A/B, aucune installation et aucune écriture sur le modem pendant cette étude.
