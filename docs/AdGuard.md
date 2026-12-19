# AdGuard Home avec UltraWRT Shield

**Option avancée du mode Pro, sur A uniquement.** Ce guide cible le paquet OpenWrt 25.12.6 `adguardhome-1.0.1-r2` pour `aarch64_cortex-a53`. L’installation est volontaire et réservée à SSH. LuCI peut vérifier son état et sélectionner ce moteur. Aucune installation de paquet et aucune modification du mot de passe AdGuard ne passent par rpcd.

Les appareils du réseau continuent d’interroger dnsmasq sur le port 53. En mode AdGuard, dnsmasq transmet les demandes non locales au résolveur de boucle locale `127.0.0.1:5354`. Le DHCP et les noms locaux restent gérés par OpenWrt. AdGuard voit dnsmasq comme client. Ce montage ne permet pas d’attribuer chaque demande à un appareil dans AdGuard. Les applications qui utilisent un autre résolveur peuvent contourner ce filtrage.

## Préparer avant toute installation

Les scripts APK peuvent lancer le service dès l’installation. **Sans configuration, l’assistant d’AdGuard peut écouter sur toutes les interfaces.** Préparer les réglages ci-dessous avant d’ajouter le paquet. Ne pas lancer l’assistant Web initial. Une configuration préexistante interrompt la préparation pour éviter de l’écraser.

1. Vérifier le [tunnel SSH et la clé de A](Security.md). Sauvegarder la configuration et vérifier l’espace libre sur `/overlay` et `/tmp`. Prévoir plus de 32 Mio pour le seul exécutable, de la marge pour les listes et de la RAM pour les caches. Écarter tout autre proxy DNS en conflit. Garder le filtrage Shield désactivé pendant la préparation.
2. Choisir explicitement le fournisseur DNS chiffré. `quad9` utilise `https://dns.quad9.net/dns-query` et `9.9.9.9` pour l’amorçage. `cloudflare` utilise `https://cloudflare-dns.com/dns-query` et `1.1.1.1`. Le fournisseur reçoit les requêtes, l’amorçage peut utiliser le DNS en clair et le téléchargement des listes contacte le registre AdGuard sur GitHub. Les statistiques et le journal des requêtes sont désactivés initialement.
3. Sur le **poste d’administration** avec Bash, Python 3 et le module [bcrypt](https://pypi.org/project/bcrypt/), reprendre les variables du [guide SSH](Security.md). Créer un mot de passe unique pour le compte AdGuard `admin`. Le programme le lit sans l’afficher. Seule son empreinte bcrypt passe par l’entrée standard SSH. Ne jamais transmettre cette empreinte dans une conversation ou dans un journal.

```bash
set -o pipefail
ssh_a=(ssh -F /dev/null -i "$ADMIN_KEY" -o IdentitiesOnly=yes
  -o HostKeyAlias=ultrawrt-a -o HostKeyAlgorithms=ssh-ed25519
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$SLOTA_HOST_PUB"
  -o GlobalKnownHostsFile=/dev/null -o PreferredAuthentications=publickey)
dest="root@${ROUTER_A_LL}%${IFACE}"
python3 -c '
import bcrypt, getpass, sys
pw = getpass.getpass("AdGuard Home: ").encode()
if not 16 <= len(pw) <= 72 or pw != getpass.getpass("Confirmation: ").encode():
    sys.exit("Utilisez 16 à 72 octets identiques.")
print(bcrypt.hashpw(pw, bcrypt.gensalt(rounds=12)).decode())
' | "${ssh_a[@]}" -T "$dest" ultra-adguard setup quad9 --confirm
```

Le fichier privé `/etc/adguardhome/adguardhome.yaml` est créé avec le mode 0600. Remplacer `quad9` par `cloudflare` avant l’exécution si souhaité. Si la préparation échoue, ne pas continuer.

## Installer et contrôler

Dans une session SSH interactive sur A, vérifier les dépôts signés configurés et la date avant toute actualisation. Consulter [les limites des extensions](Extensions.md). Contrôler la simulation, les dépendances et l’espace disponible. Si la révision diffère, si un paquet du socle doit changer ou si une signature n’est pas vérifiable, interrompre la procédure.

```sh
ultra-extensions plan add adguard
apk add --simulate 'adguardhome=1.0.1-r2'
```

Une fois le plan accepté, installer en mode interactif. Le script conserve le compte système dédié et la configuration procd du paquet.

```sh
apk add --interactive 'adguardhome=1.0.1-r2'
ultra-adguard start --confirm
ultra-adguard status
```

Seul `ready` permet l’activation. Le contrôle vérifie le service, les sockets IPv4 et IPv6 de son utilisateur et une réponse locale pour `health.ultrawrt.test`. Conserver cette règle personnalisée. Les états `absent`, `unconfigured`, `stopped` et `unsafe` bloquent la sélection. En cas d’écoute inattendue, arrêter le service et isoler le modem. Le contrôle local ne garantit ni le fonctionnement du résolveur amont ni le téléchargement des filtres.

Sur le poste, utiliser les variables Bash définies ci-dessus pour ouvrir le tunnel dédié.

```bash
"${ssh_a[@]}" -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8300:127.0.0.1:3000 "$dest"
```

Ouvrir `http://127.0.0.1:8300/`. Vérifier la connexion avec `admin`, le chargement du filtre **AdGuard DNS filter** et le test du résolveur amont. Ne modifier ni les interfaces d’écoute, ni le DHCP, ni le compte système. Ne pas pointer le résolveur amont vers dnsmasq, ce qui créerait une boucle. Fermer la session puis le tunnel avec Ctrl+C. Dans LuCI, choisir **Pro → Shield → AdGuard Home**, confirmer et vérifier sur un client la résolution d’un nom public et le blocage d’un domaine présent dans la liste.

## Retour arrière

Désactiver Shield ou sélectionner un profil natif et vérifier que dnsmasq résout de nouveau les noms avant d’arrêter le service. Une panne détectée du moteur local peut rétablir le DNS ordinaire sans filtrage ni garantie de chiffrement. En cas de panne du fournisseur amont avec un service local encore actif, changer manuellement de profil.

```sh
ultra-adguard stop --confirm
ultra-extensions plan del adguard
```

Après examen du plan, `apk del --interactive adguardhome` retire le paquet. Conserver la sauvegarde confidentielle. Les réglages et le marqueur `/etc/ultra-adguard-managed` ne sont pas effacés automatiquement.

## Validation

- [Recette du paquet](https://github.com/openwrt/packages/tree/openwrt-25.12/net/adguardhome) et [sources d’AdGuard Home 1.0.1](https://github.com/AdguardTeam/AdGuardHome/tree/v1.0.1) consultées. La configuration utilise le schéma 35.
- `python3 -IB tests/test_adguard.py` vérifie la préparation, les refus et les états du service sur données fictives.
- La configuration générée a passé `--check-config` avec le binaire officiel Linux x86-64 1.0.1. Dans un conteneur sans réseau externe, la requête BusyBox sur 5354 a renvoyé `192.0.2.5` et seules les écoutes locales attendues du service ont été observées.
- L’installation APK, procd, les mises à jour des listes, le DNS chiffré et la récupération après panne restent à valider sur AW1000 Ultra.
