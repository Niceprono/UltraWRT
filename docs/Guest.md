# Wi-Fi invité · préparer l’isolation

**Étude hors ligne.** Le [générateur](../integration/network/guest.py) produit quatre extraits UCI à relire sur le poste. Aucun réseau invité n’est créé. Il ne demande ni SSID ni clé et n’utilise aucune commande réseau. Les extraits sont volontairement incomplets, l’interface IP ne démarre pas automatiquement et le point d’accès est désactivé. Ne pas remplacer les fichiers de configuration du routeur par ces extraits.

## Essayer sur le poste

Depuis les sources, avec Python 3, cet exemple emploie des adresses de documentation.

```sh
for section in network wireless dhcp firewall; do
    python3 -IB integration/network/guest.py --radio radio1 \
        --guest 192.168.78.0/24 --occupied 192.168.1.0/24 \
        --occupied 2001:db8::/64 --routed-v6 2001:db8:1::/64 \
        --show "$section"
done
```

- Choisir une seule radio déjà configurée légalement. L’outil laisse son pays, sa puissance et son canal inchangés. Le nom UCI ne garantit pas la bande utilisée.
- Répéter `--occupied` pour les sous-réseaux du LAN, des équipements amont et des autres zones à exclure. Le générateur refuse les recouvrements et exige au moins un réseau existant par famille demandée. Il ne peut détecter un réseau oublié.
- Réserver un /24 privé distinct. Omettre `--routed-v6` sans **second /64 effectivement routé**. Le [protocole mobile](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/files/lib/netifd/proto/telstra.sh) utilise déjà `extendprefix` pour le LAN. Le /64 reçu de l’opérateur ne peut pas être dupliqué. Le mode IPv4 seul omet les autorisations IPv6, sans supprimer les adresses locales de lien.
- Vérifier séparément l’absence de sections nommées `guest` ou `uw_guest*`, de règles personnalisées plus permissives et de conflits DNS. Ne pas partager les extraits contenant des préfixes réels.

## Politique proposée

Un seul BSS en WPA3-SAE avec protection des trames obligatoire et `isolate=1`. Aucun pont avec le LAN ou une seconde radio. Une zone dédiée refuse les entrées et transferts par défaut. Les exceptions locales concernent DHCP et DNS, ainsi que DHCPv6 et les messages ICMPv6 nécessaires si un préfixe distinct est fourni. Le seul transfert accepté pour une nouvelle connexion part du préfixe invité vers la zone WAN après exclusion des destinations privées et des réseaux signalés. Les accès à LuCI et SSH sont exclus. Le filtre [Shield](Shield.md) implique que dnsmasq accepte les requêtes du réseau invité et que les clients utilisent ce service. Il faut aussi vérifier que les noms privés du LAN ne sont pas divulgués par le DNS.

L’interface Easy et les permissions rpcd d’activation restent en attente. Le bouton Wi-Fi existant de [ultra-tune](../integration/mobile/ultra-tune) ne désactive que les deux BSS principaux. Un troisième BSS pourrait rester actif alors que l’utilisateur croit le Wi-Fi arrêté. Toute intégration devra traiter cet arrêt, la création d’une clé unique, le refus d’une configuration ambiguë et le retour automatique après un échec de rechargement.

## Ce que les essais vérifient

`python3 -IB tests/test_guest.py` contrôle les sous-réseaux, le cloisonnement demandé, les ports autorisés et les refus dans le modèle. Sur un système ARM64 OpenWrt 25.12.6 sous QEMU utilisateur, UCI a relu les quatre extraits. Dans une copie de travail de fw4, le répertoire de configuration a été redirigé, les interfaces ubus simulées et l’état nft remplacé par une liste vide. Le rendu à partir du pare-feu de `finalize.sh` et des ajouts de `90-telstra-mobile` a montré les rejets vers le LAN puis les autorisations limitées au WAN. Aucune règle n’a été chargée dans le noyau. Aucune liaison radio n’a été testée.

Avant toute activation grand public, contrôler en laboratoire avec deux clients invités et un client LAN, par IPv4 et IPv6, après démarrage et rechargement des services.

| Essai | Résultat requis |
| --- | --- |
| Adressage et Internet | Sous-réseau distinct, DHCP, DNS, Shield si actif, PMTU et trafic public fonctionnels |
| Invité vers les interfaces du routeur | Aucun accès SSH, HTTP, HTTPS ou autre service hors exceptions, y compris en IPv6 locale de lien |
| Invité vers LAN ou vers un autre invité | Aucun échange direct ni routé. Tester l’unicast, la découverte multicast, le contournement par adresse statique et les annonces IPv6 parasites |
| Bascule du lien ou changement de préfixe | Aucune réutilisation du /64 du LAN, aucun accès à l’administration d’une box amont |
| Arrêt et erreur de configuration | BSS invité absent, paramètres précédents restaurés, administration du LAN joignable |

L’isolation des stations par le pilote et le filtrage des trames de couche 2 doivent être mesurés séparément du pare-feu IP. Un essai réussi sur un seul BSS ne suffira pas pour proposer l’invité sur deux bandes.
