# Deux accès Internet sur Meteor2

## Lire la priorité des routes

Sous Linux 6.12.122 sur A, le portage déclare le réseau mobile `wan` avec la métrique 10 et le port filaire `wanb` en DHCP sur `eth0` avec la métrique 20. Les deux appartiennent à la zone WAN. La route IPv4 mobile a normalement la priorité si ces métriques sont effectivement installées. Le retrait de la route préférée peut libérer le passage à l’autre. Une panne en amont qui conserve le lien et la route échappe à ce mécanisme. Les enfants IPv6 `wan_6` et `wanb6` peuvent avoir des préférences différentes.

Source vérifiable dans [90-telstra-mobile](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/files/etc/uci-defaults/90-telstra-mobile). Garder l’administration Ethernet directe sur une **prise LAN Gigabit**.

Le [diagnostic de priorités](../integration/network/wan-check.sh) se lance depuis le poste en reprenant la commande SSH du [diagnostic réseau](Network.md#diagnostic-sans-changement). Remplacer la fin `'sh -s -- standard' < integration/network/profile.sh` par `'sh -s' < integration/network/wan-check.sh`. Il demande que les deux interfaces soient actives. Il ne redémarre aucun service, ne modifie aucune préférence et n’émet aucune sonde Internet.

- `ipv4_lower_main_metric` et `ipv6_lower_main_metric` indiquent le lien à la métrique la plus basse observée dans la table principale. `unknown` signale une comparaison impossible, par exemple des routes supplémentaires, à égalité, sans métrique explicite ou dépendantes de la source.
- `reachability=untested` rappelle que ni la connectivité de bout en bout ni les règles de routage externes ne sont établies par cette lecture.
- `unavailable` avec un code de sortie non nul signale un prérequis absent ou incompatible. Le diagnostic écarte notamment SQM, l’accélération des flux, les politiques de routage UCI par table, le pilotage automatique des paquets, une file mobile différente du profil standard et des gestionnaires tiers connus. Ne pas supprimer une protection pour obtenir une réponse.

Les essais `python3 -IB tests/test_guest.py` utilisent des sorties locales simulées. Ils vérifient aussi les priorités opposées en IPv4 et IPv6 et les refus. Aucun essai de bascule n’a été réalisé avec deux fournisseurs.

## Pourquoi la bascule supervisée reste à valider

Le [superviseur mobile](../integration/mobile/passive-monitor.patch) tente déjà de récupérer la perte de la route CCMNI. Il surveille aussi le trafic et peut utiliser une sonde explicite. Supprimer volontairement cette route pour privilégier le câble risque de provoquer des reconnexions. Un autre gestionnaire, par exemple la fonction de bascule de luci-app-5gmodem, peut aussi changer les métriques. La disponibilité et la compatibilité du paquet mwan3 avec les dépôts signés et le noyau de cette image restent à vérifier.

Avant d’inverser les priorités, tester séparément les deux chemins dans chaque famille. L’utilisateur doit choisir la destination des sondes et autoriser leur consommation. Lier chaque sonde à son interface, exclure un résultat obtenu via le secours, compter les échecs et reprises consécutifs en RAM et éviter les oscillations. Conserver la route mobile pendant le changement de préférence. Vérifier les DNS actifs, le changement de préfixe IPv6, l’itinérance, les sessions NAT existantes, les interactions avec les essais radio et le retour aux priorités initiales. Un second gestionnaire ne doit jamais redémarrer le modem.

## Pont, délégation d’IP et DMZ

Le [protocole netifd](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/files/lib/netifd/proto/telstra.sh) configure CCMNI en IP brute avec une IPv4 /32 et une route par défaut sur l’interface. Il n’y a pas de trames Ethernet à relayer jusqu’au routeur aval. Le réglage DMZ existant est un DNAT IPv4. Il conserve la traduction du modem et ne supprime pas le CGNAT de l’opérateur.

Un transfert de l’adresse IPv4 demanderait de réserver une prise DSA séparée, de vérifier le support d’une route vers une passerelle hors sous-réseau sur le client DHCP /32 et d’éviter que la même IP soit traitée comme locale sur le modem. Un proxy ARP seul ne règle pas le routage retour. Il faut aussi gérer le changement d’adresse à la reconnexion et la protection du client exposé. Le /64 IPv6 partagé par le LAN ne constitue pas une délégation de préfixe au routeur aval. Avant tout essai, exiger une voie d’administration indépendante sur le LAN, un rétablissement temporisé autonome et la vérification de la conservation du tunnel SSH. Aucun mode pont ou transfert d’adresse n’est activé par ces outils.
