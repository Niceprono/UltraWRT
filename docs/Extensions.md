# Extensions facultatives

La commande SSH `ultra-extensions list` interroge les paquets installés avec APK. Elle ne contacte aucun fournisseur. « installed » indique la présence du paquet de référence, sans garantie de démarrage ou de configuration. Les paquets disponibles dépendent des dépôts signés configurés dans OpenWrt 25.12.6. Aucune extension n’est téléchargée au démarrage.

Sur **A seulement**, depuis la console d’administration, `ultra-extensions plan add ddns` demande une simulation APK et affiche les dépendances. Le plan peut contacter les dépôts. Si l’index est périmé, vérifier leur origine et leur signature avant de demander manuellement `apk update`. Vérifier l’espace libre et sauvegarder la configuration. Abandonner si un plan remplace le noyau, demande des kmods génériques incompatibles, retire un élément du socle ou ouvre un service non souhaité. Ne jamais forcer les dépendances ni accepter un paquet non signé.

L’installation est expérimentale pour `ddns`, `doh` et `stats`. Par exemple, `ultra-extensions apply add ddns --confirm` refait la simulation, demande de saisir l’action sur un terminal interactif puis lance APK en mode interactif. Des scripts d’installation de paquets peuvent s’exécuter comme root et démarrer des services. Refuser tout changement inattendu. Configurer séparément dans LuCI classique. Pour revenir en arrière, désactiver le service, restaurer les fichiers modifiés, vérifier `ultra-extensions plan del ddns` puis utiliser `ultra-extensions apply del ddns --confirm`. Le retrait du paquet d’interface peut laisser ses dépendances, données et réglages. Ne jamais effacer des dépendances utilisées ailleurs. Pour les autres paquets le gestionnaire s’arrête au plan.

| Choix et utilité | Paquet de référence et prérequis | Coût estimatif et droits en jeu | Conditions de retrait |
|---|---|---|---|
| wireguard · VPN | luci-proto-wireguard, wireguard-tools et CONFIG_WIREGUARD | Faible au repos. Clés et routage réseau. | Socle protégé. Désactiver le tunnel et retirer ses routes et règles. |
| tailscale · VPN maillé | tailscale, TUN, coordination externe | Élevé en espace et RAM. Accès réseau, identité externe. | Révoquer le nœud, arrêter le démon, retirer le paquet et son état privé. |
| [Shield](Shield.md) · filtrage natif | dnsmasq et curl inclus sur A, listes téléchargées après activation | RAM selon les listes. Historique facultatif. | Désactiver depuis LuCI et contrôler le DNS. |
| [adguard](AdGuard.md) · mode Pro | adguardhome, préparation SSH avant installation, ports locaux 5354 et 3000 libres | Élevé. Accès aux requêtes DNS. | Désactiver le renvoi Shield et vérifier le DNS avant retrait. |
| doh · DNS chiffré | luci-app-https-dns-proxy, certificats et horloge | Modéré. Résolveur externe choisi explicitement. | Rétablir les serveurs amont et vérifier la résolution avant retrait. |
| sqm · files CAKE | luci-app-sqm, sqm-scripts et support tc/IFB | CPU élevé à haut débit. Contrôle des files. | Arrêter SQM, rétablir qdisc et offloading précédents, retirer les paquets optionnels. |
| ddns · adresse dynamique | luci-app-ddns, ddns-scripts et fournisseur | Faible, identifiants privés et IP externe. Inutile pour contourner un CGNAT. | Désactiver les mises à jour et révoquer le jeton fournisseur avant retrait. |
| samba · partage LAN | luci-app-samba4, stockage dédié | Élevé. Accès aux fichiers et sockets LAN. | Déconnecter les clients, retirer partages, puis paquets, préserver les fichiers. |
| stats · supervision locale | luci-app-statistics, collectd et RRD | Modéré à élevé. Mesures locales, écritures possibles. Utiliser la RAM. | Arrêter la collecte, exporter les séries souhaitées, retirer l’interface. |

Coûts qualitatifs, sans mesure sur T750. Les trois options de modification sont des interfaces LuCI avec dépendances résolues par APK. La configuration du noyau contient TUN, WireGuard et CAKE, ce qui ne garantit ni la résolution APK ni la compatibilité de tous les modules. SMS, notifications locales et sauvegarde automatique restent à étudier. Aucun accès au contenu des messages, aucune destination de sauvegarde ou notification prédéfinie. Tests sur doublure APK uniquement, voir [les contrôles](../tests/extensions.py).

## luci-app-5gmodem 4.2.14 Lite

Extension tierce non intégrée. D’après le [test amont sur 6.12](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/README.md), la détection, la vue générale et la reconnexion fonctionnent. Les SMS, l’USSD et le GPS ne sont pas disponibles dans cette extension sur ce portage. Les bandes LTE sont en lecture seule quand le pilotage automatique est actif. Cela ne préjuge pas des fonctions SMS propres à UltraWRT.

L’installation ajoute un dépôt APK et une clé autorisant de futurs scripts root, modifie les règles ICMPv6 (source `fe80::1` côté mobile) et les exceptions de protection DNS contre le rebinding. Son superviseur peut redémarrer le réseau filaire ou Wi-Fi et modifier les métriques. La recherche d’IP publique contacte des tiers (Yandex, ip-api) si elle reste activée. Éviter de combiner ces mécanismes avec les essais de bascule.

Avant tout essai, conserver une sauvegarde locale des configurations et des dépôts. Pour le retrait, désinstaller le paquet via APK puis comparer à cette sauvegarde. Retirer uniquement ses ajouts résiduels dans `/etc/apk/repositories.d/customfeeds.list`, la clé `/etc/apk/keys/5gmodem.pem`, `/etc/config/5gmodem` et `/etc/5gmodem`. Restaurer les seules règles pare-feu, options dnsmasq et métriques modifiées. Vérifier DNS, routes, absence du superviseur et accès LAN avant de quitter la console.
