# Administration et durcissement de l’AW1000 Ultra

Pour le filtrage IPv6, consulter [CVE-2026-139281 et les versions de noyau acceptées](../SECURITY.md).

Les [observations sur un appareil](Essais.md) et les essais de cette branche ont des portées différentes. Les nouveaux contrôles ont été exécutés sur des fichiers synthétiques. Leur exécution sur un appareil reste à faire. [Signaler un problème en privé](../SECURITY.md).

## Première connexion

1. Garder le WAN débranché et la SIM retirée. Utiliser uniquement un câble Ethernet isolé. Sur A, brancher le PC sur un port **LAN Gigabit**. Le port 2,5 G devient un WAN sur cette configuration. La session SSH doit rejoindre une adresse IPv6 locale au lien, sur cette interface seulement.
2. Suivre le [guide de déploiement](Deploiement-612.md) pour les sauvegardes, les empreintes et le choix du système. Comparer la clé de B à une empreinte déjà vérifiée. La collecte d’une clé sur le réseau ne prouve pas à elle seule son origine. Comparer la clé de A à celle épinglée lors de la construction. Si une clé change, s’arrêter.
3. Attendre le démarrage complet avant `verify-a`. Si celui-ci échoue, ne pas engager A. Après vérification, ouvrir une session avec la clé d’administration créée pour cet appareil. Les variables sont celles du guide. Définir explicitement `ROUTER_A_LL` sans le suffixe d’interface.
   ```sh
   ssh -F /dev/null -6 -i "$ADMIN_KEY" -o IdentitiesOnly=yes \
     -o HostKeyAlias=ultrawrt-a -o HostKeyAlgorithms=ssh-ed25519 \
     -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$SLOTA_HOST_PUB" \
     -o GlobalKnownHostsFile=/dev/null -o PreferredAuthentications=publickey \
     "root@${ROUTER_A_LL}%${IFACE}"
   ```
4. Le mot de passe système de root est verrouillé au départ. Dans la session SSH sur **A**, lancer `passwd` et saisir un mot de passe unique pour LuCI, sans l’écrire dans une commande. Cette action modifie le mot de passe système de root. SSH reste limité aux clés. Quitter avec `exit`. Les applications ne doivent jamais présumer un mot de passe vide.
5. Lancer `./integration/slotA-ipv6-trial.sh luci-tunnel`, puis ouvrir `http://127.0.0.1:8080/cgi-bin/luci/` sur le même ordinateur. Conserver le navigateur à jour et éviter les postes partagés. Ne jamais exposer le tunnel sur le réseau. Se déconnecter de LuCI, fermer la page et interrompre le tunnel par Ctrl+C.
6. Vérifier le domaine réglementaire et configurer la sécurité et les clés Wi-Fi avant d’allumer les radios. Recontrôler la politique réseau avant d’insérer une SIM ou de connecter le WAN. B conserve le système du vendeur, y compris les [risques liés à Telnet](Constat-Telnet.md).

## Contrôles et limites

| Périmètre | Contrôle appliqué | Limite à vérifier |
|---|---|---|
| Image locale | Le durcissement exige OpenWrt 25.12.7 et des [versions minimales corrigées](../SECURITY.md) d’uhttpd, dropbear, hostapd, wpad, dnsmasq, procd et odhcpd. Il refuse les comptes UID 0 inattendus, les fichiers d’administration liés, les clés autorisées déjà présentes et plusieurs noms de services indésirables, dont `telnetd`, `modem_webapi`, `atcid`, `wfa_dut`, `tailscaled` et `zerotier*`. | Le contrôle par nom ne démontre pas l’absence de logiciel caché. Des programmes modem propriétaires restent nécessaires. Ne traiter qu’une image construite localement et vérifiée. Le conteneur peut utiliser le binaire Dropbear de l’image dans un chroot. |
| Dropbear | Une seule clé publique Ed25519 validée, commentaire retiré. Une seule clé d’hôte Ed25519 dans la liste `keyfile`. Dropbear peut créer des clés ECDSA et RSA au premier démarrage, sans les utiliser. Mot de passe SSH refusé, interface logique LAN, redirection locale conservée, redirection distante et annonce mDNS SSH désactivées. | Vérifier l’interface effective et la reconnexion par clé après chaque redémarrage. Les droits d’une session SSH root restent étendus. |
| Pare-feu | Empreintes vérifiées de `etc/config/firewall` issu de `finalize.sh` et de `90-telstra-mobile` à la [révision épinglée](../integration/references.json). Entrées WAN rejetées par défaut, exceptions réseau DHCP et ICMPv6. `wan_6`, `wanb` et `wanb6` rejoignent la zone WAN. UPnP doit être désactivé dans sa configuration et le lien de démarrage de miniupnpd est retiré. | Contrôler les règles effectivement chargées après le premier démarrage et après modification des interfaces ou des extensions. Aucune preuve de filtrage WAN sur appareil pour cette branche. |
| LuCI | Une seule instance uhttpd sur la boucle locale. Filtre RFC1918, authentification ubus obligatoire, CORS désactivé. La limite de scripts par adresse est levée, car le tunnel présente toutes les pages depuis 127.0.0.1. La limite globale de 3 scripts simultanés reste active. Une seule entrée rpcd d’administration liée au compte root. La lecture utilise `telstra-cell.status`. Une ACL distincte limite les essais à `ultra-radio.trial`, sous contrôle de la console locale, et le réglage Wi-Fi à `ultra-radio.wifi`, sans console. | HTTP est local aux deux extrémités du tunnel SSH. La session root de LuCI classique demeure privilégiée. Vérifier le refus hors fenêtre, une demande invalide et la réutilisation du même identifiant. Conserver les sessions et protections CSRF natives de LuCI. Retester refus anonyme, expiration, déconnexion et refus des requêtes d’écriture sans jeton. |
| Services | `verify-a` et `commit` vérifient les options SSH et HTTP et les sockets TCP IPv4 et IPv6. Une seule écoute 127.0.0.1 sur 80 est attendue. Les autres écoutes sur 80, 443, 23 et 10240 bloquent le contrôle. | Instantané de tables TCP locales. Aucun verdict sur UDP, sur d’autres ports ni sur l’accessibilité externe. Les signalements visant le pilote WLAN du vendeur restent distincts de mt76. |
| Essai A/B en ligne de commande | Avant `commit` et `back`, vérifier modèle, eMMC, partitions, noyau, emplacement et état de démarrage. Le script relit les métadonnées avant de les modifier. `commit` requiert aussi Bootguard, les copies de données modem, un noyau sans taint et B en lecture seule. | Après une erreur d’écriture ou de relecture des métadonnées, le script s’arrête sans seconde écriture aveugle. Ne pas redémarrer. La récupération n’est pas garantie. `back` ne dépend pas de la bonne santé du modem ou de LuCI. |

### Informations privées

- Le chemin des fichiers `known_hosts` doit être absolu et limité aux lettres ASCII, chiffres, barres obliques, points, tirets et soulignés. Un fichier par emplacement avec une seule ligne de trois champs. L’alias de B reste `ultrawrt-en0`, même sous Linux. Le durcisseur exige de nouvelles destinations pour l’image, son empreinte et la clé publique hôte. Une clé privée d’hôte existante peut être réutilisée uniquement pour le même appareil.
- Chiffrer le support des sauvegardes, clés et images. La racine construite contient la clé privée d’hôte. Ne pas la redistribuer. Les clés générées par l’application peuvent être sans phrase secrète. Conserver les clés de récupération à part.
- Les journaux de l’essai CLI évitent les adresses de connexion et remplacent les sorties IP et modem brutes par des compteurs et un verdict. Les empreintes des partitions, chemins locaux, erreurs SSH, journaux système et relevés radio restent privés. Ne pas envoyer les fichiers bruts.
- `DRYRUN=1` sur `kernel` ou `prepare` transfère les images en RAM sur **B**, qui reste un système de confiance limitée. Les fichiers temporaires sont privés et leur retrait est tenté à la fermeture. Une rupture SSH peut empêcher le nettoyage. Un système B compromis pourrait copier l’image, y compris sa clé d’hôte. La simulation hors appareil évite ce transfert.

## Reproduire les contrôles

Depuis la racine, lancer les tests sous Linux avec Bash, OpenSSH et Python 3.10 ou plus récent.

```sh
bash -n integration/durcir-rootfs.sh
bash -n integration/slotA-ipv6-trial.sh
python3 -I -B -m unittest discover -s tests/security -v
```

Le test Docker est facultatif. Pour l’exécuter avec une copie amont épinglée dans le dossier voisin, utiliser un conteneur Debian **jetable**, vide, sans volume ni accès aux appareils. Les chemins internes `/b` et `/exp` sont réservés à ce test.

```sh
(
  set -eu
  tmp_container=$(docker run -d debian:trixie-slim sleep 1800)
  trap 'docker rm -f "$tmp_container" >/dev/null' EXIT
  docker exec "$tmp_container" sh -ec 'mkdir -p /b /exp
    apt-get update -qq
    apt-get install --no-install-recommends -qy squashfs-tools e2fsprogs dropbear-bin openssh-client python3'
  UW_DOCKER_TEST="$tmp_container" python3 -I -B tests/security/test_rootfs.py -v
)
```

Les tests normaux utilisent des clés éphémères et un faux client SSH. Ils vérifient les refus sur dérives et la simulation. Le test Docker passe par le véritable assembleur amont, SquashFS, ext4, Dropbear et les contrôles du durcisseur, sur une arborescence synthétique. Les marqueurs de modules de cette fixture ne sont pas des signatures vérifiées. Aucune image démarrable produite ni preuve de démarrage, de compatibilité ARM, d’écriture ou de restauration sur appareil.
