# UltraWRT · Comparaison des images A et B de l’AW1000 Ultra

**14 décembre 2026 · Analyse hors ligne sur Mac · Sauvegarde des six partitions**

## Conclusion

**A et B contiennent la même base personnalisée.** Le noyau empaqueté dans les images de démarrage, les partitions nommées `rootfs_sig` et la totalité du SquashFS concordent octet pour octet. B contient en plus une couche ext4 modifiable. Les scripts qui expliquent plusieurs changements de B sont déjà intégrés à A. Basculer vers A n’apporterait donc aucune garantie de retour au logiciel constructeur.

**Conserver l’isolement réseau.** L’accès Telnet et la configuration des mises à jour demandent un examen prioritaire avant de rétablir le WAN ou la SIM. Aucune preuve de compromission n’est établie. Sans image d’origine authentifiée ni historique de fabrication, on ne peut pas attribuer chaque modification au vendeur, au fabricant ou à un autre intégrateur.

## Constats à traiter en priorité

| Sujet | Preuve locale et interprétation | Limite |
|---|---|---|
| Telnet | Dans la base commune, le service est inscrit au démarrage. Le script `/etc/init.d/telnetd`, lignes 8 à 11, évoque les essais Wi-Fi et lance directement un interpréteur de commandes à la place de la connexion habituelle. Le diagnostic SSH précédent a constaté le processus actif et le port 23 en écoute. | Risque sérieux d’accès sans authentification classique selon le [fonctionnement de BusyBox](https://busybox.net/downloads/BusyBox.html). Aucune tentative de connexion Telnet. L’accessibilité depuis le WAN reste inconnue. |
| Paquets | La configuration de base contient `option check_signature`. Le script `/etc/uci-defaults/14_opkg_update`, lignes 3 à 22, réécrit la configuration sans cette option. Les deux fichiers de B correspondent exactement aux deux modèles du script. | Le contrôle explicite des signatures des index n’est plus demandé dans les fichiers opkg examinés. Le comportement effectif du binaire personnalisé n’a pas été testé. |
| Dépôts et architecture | B utilise six dépôts HTTPS sous `downloads.openwrt.org/releases/19.07.9/packages/aarch64_cortex-a53/`. Le système déclare 19.07.7 et Cortex-A55. Le script donne priorité aux paquets Cortex-A53. | Les chemins changent de version et de cible. Aucune compatibilité ni disponibilité des paquets n’est garantie. Aucun dépôt contacté par le modem pendant cette analyse. |
| Maintenance | La cible `mt6890/evb6890v1_64_cpe` ne figure pas dans [l’index amont 19.07.7](https://downloads.openwrt.org/releases/19.07.7/targets/) ni dans [la rubrique MediaTek](https://downloads.openwrt.org/releases/19.07.7/targets/mediatek/). [OpenWrt a arrêté la maintenance de 19.07](https://lists.openwrt.org/pipermail/openwrt-announce/2022-April/000027.html). | Des correctifs propres au fabricant restent possibles, sans confirmation indépendante. |

## Ce que les scripts de la base expliquent dans B

- **Xray.** Les deux listes opkg comptent 864 noms de paquets. Seul `xray-core` change de version, d’architecture ou de statut. La version passe de `25.7.26-1` à `25.12.2-strx_ws_0.1.5`. Le script `15_install_prebuilt_ipk` prévoit l’installation des paquets fournis dans `/prebuilt`. L’archive Xray y est présente dans les deux SquashFS. Sa copie sous `/prebuilt/installed` dans B est identique, de même que son exécutable interne comparé à celui de B. Le réglage principal de Xray est désactivé.
- **LuCI et OpenClash.** Le script `/etc/uci-defaults/luci-openclash` explique les ajouts de fonctions de détection WAN dans `model/network.lua` et le passage de la constante de taille maximale de contenu HTTP de 100 Kio à 10 Mio dans `http.lua`. Cette constante ne suffit pas à déterminer la limite de chaque requête. Le réglage principal OpenClash est désactivé.
- **Pare-feu.** La politique d’entrée WAN reste `REJECT` dans le fichier de configuration. Huit inclusions supplémentaires apparaissent pour miniupnpd, 3ginfo TTL, OpenClash, PassWall, PassWall2, leurs deux serveurs et ShadowsocksR. Ces inclusions ne démontrent ni leur exécution ni l’exposition d’un service. Aucune vérification en direct des règles chargées.
- **SMS et accès distant.** Le démarrage du service de transfert SMS est prévu, mais le transfert est désactivé et la destination vide dans la configuration examinée. Les réglages principaux PassWall, PassWall2, ZeroTier, SmartDNS et UPnP sont aussi désactivés. Le processus Tailscale observé précédemment ne prouve pas une session distante. Les données d’authentification n’ont pas été décodées.
- **Interface française.** Douze catalogues LuCI français non vides figurent dans la base, dont le cœur, 3ginfo, le Wi-Fi, le pare-feu et WireGuard. B déclare le français et conserve la langue automatique. Le thème sélectionné est Bootstrap. La couverture des pages spécifiques au modem reste à contrôler. Un module `luci-app-authcode` figure également dans la base. Sa présence ne prouve aucune dépendance à un serveur externe.

## Comparaison physique

| Images | Taille par image | Résultat |
|---|---:|---|
| p26 et p39 · boot | 32 Mio | Identiques |
| p27 et p40 · rootfs_sig | 512 Kio | Identiques, signature non validée cryptographiquement |
| p28 et p41 · rootfs | 256 Mio | 107 937 792 premiers octets identiques, puis 160 497 664 octets réservés à des contenus différents |

Le SquashFS occupe **107 885 248 octets**. Le remplissage suivant est identique jusqu’au décalage 107 937 792, compté depuis zéro. Au-delà, A ne contient que deux marqueurs `deadc0de` et du remplissage. B contient un système ext4 dont la taille correspond exactement à la zone restante. Ce résultat concorde avec le montage de B et de sa couche modifiable observé sur le modem. Il ne renseigne pas sur la capacité de démarrage de A.

**SHA-256 du SquashFS commun**
`9217b24db94b9404496f3ec4a2a18ee7263082835932e54a35d64860e0a41d28`

**SHA-256 du binaire Xray dans le paquet embarqué et dans B**
`2eac61b4f1dcea0b5c2f415695fa2ca31e68aad435e44752b226e9ffbbf31b79`

Le superbloc SquashFS porte la date du 15 février 2021. Les versions déclarées par certains modules, dont 3ginfo-lite `1.0.75-20260713.1`, intègrent des indications bien plus récentes. La date du superbloc ne suffit pas à dater l’assemblage final.

## Inventaire de la couche supérieure de B

Le tableau détaillé conservé hors dépôt contient 606 entrées. Les comparaisons portent sur le contenu et, séparément, les permissions classiques. Les valeurs de configuration, clés et états privés sont exclus du tableau. Les empreintes sont limitées à une sélection de composants utiles à la vérification.

| Type | Nombre | Lecture |
|---|---:|---|
| Fichiers modifiés | 30 | Inclut configurations, changements de paquets et clés locales générées ou remplacées |
| Fichiers ajoutés | 39 | Inclut fichiers d’état et configurations créées à l’initialisation |
| Fichiers de même contenu | 83 | Les permissions diffèrent pour 23 d’entre eux |
| Entrées masquées | 391 | 389 scripts d’initialisation, le lien de démarrage Sigma et l’archive Xray à son emplacement initial |
| Liens symboliques | 4 | Trois identiques et un ajouté |
| Répertoires et socket | 59 | 58 répertoires et un socket |

Le script `/etc/init.d/boot` exécute les scripts d’initialisation et retire ceux qui réussissent. Les [marqueurs de masquage OverlayFS](https://docs.kernel.org/filesystems/overlayfs.html) correspondent à ce mécanisme. Un fichier masqué dans B reste présent dans la base. Ces 391 entrées ne constituent donc pas 391 suppressions suspectes.

## Vérifications et limites

Analyse locale des copies ouvertes en lecture seule, sans montage, lancement de code du modem, connexion au modem ni transmission des images. Lecture des structures [SquashFS](https://www.kernel.org/doc/html/latest/filesystems/squashfs.html) et [ext4](https://docs.kernel.org/filesystems/ext4/ifork.html) par un lecteur local dédié. Les 8 669 entrées de la base ont été parcourues, dont 7 694 fichiers ordinaires et 592 liens. Les onze empreintes relevées précédemment dans `/rom` concordent avec la copie hors ligne.

Le [superbloc ext4](https://docs.kernel.org/filesystems/ext4/super.html) porte le drapeau de récupération du journal. La partition a été copiée pendant son utilisation. Le journal n’a pas été rejoué et aucune réparation n’a été tentée. La stabilité des empreintes ne prouve pas la cohérence complète d’une restauration.

**Garder les images privées.** B contient des clés d’hôte et des états de services. Ne pas partager l’image brute. Les six partitions ne couvrent pas toutes les données spécifiques au matériel. Avant tout changement, préserver séparément la configuration LuCI et les données matérielles, rechercher une référence constructeur authentifiée et valider une méthode de récupération.
