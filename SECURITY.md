# Sécurité et confidentialité

## GHSA-788h-w5m4-j5xv · uhttpd

La méthode `list` du point d’accès `/ubus` d’uhttpd, utilisé par LuCI, répond sans authentification. Une requête construite pour cela corrompt la mémoire et permet d’exécuter des commandes en tant que root. Voir l’[avis OpenWrt](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv), classé critique. La correction est livrée dans **uhttpd 2026.11.05~93b05e0b**, à partir d’**OpenWrt 25.12.7**.

- **Reconstruire toute image A construite avant ce changement.** Ces images utilisent OpenWrt 25.12.6. Reprendre le [guide de déploiement](docs/Deploiement-612.md) au §2.1 avec un correctif régénéré, puis repasser par l’essai unique avant confirmation.
- Ne pas mettre à jour les paquets directement sur le modem. L’image réunit des paquets officiels, des composants adaptés et des paquets de substitution pour le noyau. Seule une image reconstruite passe les contrôles prévus.
- Sur les images durcies, uhttpd n’écoute que sur `127.0.0.1:80`. Un appareil du réseau ne peut donc pas l’atteindre directement. Un programme local ou un poste qui tient un tunnel SSH ouvert le peut. Cette limite réduit l’exposition sans corriger la faille. En attendant la nouvelle image, fermer le tunnel après usage.
- Le durcissement refuse toute image dont la version n’est pas 25.12.7 ou dont uhttpd, dropbear, hostapd, wpad, dnsmasq, procd ou odhcpd est antérieur à la version attendue. Sur A, [ultra-selftest](docs/Selftest.md) applique les mêmes seuils aux huit paquets, y compris le module ubus d’uhttpd. Une version absente ou illisible empêche un résultat global positif.
- [Desktop](docs/Update-trust.md) exige OpenWrt 25.12.7 dans le manifeste de la cible et vérifie la version démarrée avant confirmation de A. Reconstruire tout lot sans ce champ. Conserver intact le dossier de la version installée pour la migration.
- Ces contrôles lisent les versions déclarées par la base des paquets. Ils ne testent pas la faille. B conserve le système du vendeur et n’est pas couvert.

**English.** OpenWrt 25.12.6 ships an uhttpd that allows unauthenticated remote code execution as root through `/ubus`. Rebuild every slot A image made before this change. Do not upgrade packages in place on the modem. Hardened images only listen on loopback, which reduces exposure but does not fix the flaw. Image hardening now requires OpenWrt 25.12.7 and fixed package versions. The local self-test checks all eight package minimums. Desktop requires 25.12.7 in the target manifest and checks the running release before committing A. Rebuild targets with missing metadata. Keep existing installation folders intact for migration.

## CVE-2026-139281 · Netfilter IPv6

Lors du réassemblage de fragments IPv6, le suivi de connexion du noyau peut interpréter un port différent de celui du paquet livré. Cette incohérence peut contourner certaines règles de filtrage. Voir la [fiche CVE](https://www.cve.org/CVERecord?id=CVE-2026-139281) et le [code corrigé dans Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv6/netfilter/nf_conntrack_reasm.c#L400-L407).

- Sur la branche Linux 6.12, la correction est intégrée à partir de **6.12.119**. Considérer 6.12.118 sans rétroportage comme vulnérable. La version seule ne permet pas de juger le noyau constructeur sur B.
- Pour A, les [nouvelles compilations](docs/Build.md) ciblent **6.12.122**. La préparation vérifie la version des sources et l’empreinte SHA-256 du fichier complet de réassemblage IPv6 après application des correctifs. Ce contrôle de régression ne démontre pas à lui seul l’efficacité du filtrage.
- Dans une session SSH locale authentifiée, exécuter `uname -r` sur le modem. Si A utilise encore 6.12.118, isoler le modem du WAN et préparer une [migration vérifiée](docs/Deploiement-612.md) avec sauvegarde et secours B. Conserver IPv6 local au lien pour l’administration. Ne pas utiliser la construction par défaut des anciens binaires Desktop.
- Le parcours de mise à jour peut lire un ancien lot 6.12.118 pour identifier le système installé. Il rejette cette version comme destination. Le kit de compilation exige exactement 6.12.122. Le contrôle de version des mises à jour privées impose au minimum 6.12.119 dans la série 6.12 et interdit les retours en arrière.

**English.** Linux 6.12.119 fixes this IPv6 connection tracking issue in the 6.12 series. Check `uname -r` on slot A over authenticated local SSH. For 6.12.118, isolate the WAN and prepare a verified upgrade to 6.12.122. Keep link-local IPv6 for administration and preserve recovery slot B. Rebuild Desktop from this branch before using the default build path.

## Retour sur B · Wi-Fi du vendeur

**Réserver B au secours.** Un retour sur B rétablit les services et réglages du vendeur, y compris sa pile Wi-Fi si les radios sont activées. Préparer une liaison Ethernet directe et isolée, débrancher le WAN et retirer la SIM appareil éteint avant une intervention planifiée. Sur B, désactiver les deux radios par l’interface locale et vérifier qu’elles restent éteintes après redémarrage. Une coupure du WAN ne protège pas des échanges radio de proximité.

L’[inventaire d’un exemplaire](docs/UltraWRT-composants.tsv) mentionne `kmod-mt_wifi` et `wapp`. Deux avis MediaTek justifient la prudence.

- [CVE-2024-20017 · mars 2024](https://www.mediatek.com/product-security-bulletin/March-2024) concerne une écriture hors limites dans le service WLAN pouvant permettre une exécution de code à distance sans interaction. Le bulletin vise notamment le MT6890 sous OpenWrt 19.07 et 21.02.
- [CVE-2024-20137 · décembre 2024](https://www.mediatek.com/product-security-bulletin/December-2024) concerne une déconnexion de clients pouvant entraîner un déni de service à distance dans le pilote WLAN. MediaTek cite le MT6890 et le MT7915. La borne de version SDK 7.4.0.1 indiquée pour le MT7915 ne suffit pas à identifier le pilote installé sur B.

La présence de ces composants ou le numéro de version OpenWrt ne prouvent pas que B est vulnérable. Les éventuels correctifs de Telstra ou du fournisseur restent à vérifier pour chaque image. Sur A, la construction 6.12 utilise `mt76` et `mt7915e` avec `wpad`, sans installer `wapp`. Les [essais de chargement des modules](docs/Essais.md) ne constituent pas un audit de la sécurité du Wi-Fi. Voir les [limites du secours](docs/Recovery.md).

**English.** Keep vendor slot B for recovery only. Use isolated Ethernet, disconnect the WAN, remove the SIM with the device powered off and keep Wi-Fi disabled on B. MediaTek’s advisories do not establish whether your specific vendor build received fixes. Slot A uses a different Wi-Fi stack.

## Signaler un problème

Pour une anomalie ordinaire, préciser le modèle, les versions du noyau et d’OpenWrt, le résultat attendu et le résultat observé. Reproduire si possible le problème hors ligne avec des valeurs fictives.

Pour une faille, utiliser **Security → Report a vulnerability** si le bouton est proposé par GitHub. Sinon, demander un canal privé sans publier de détail sensible. Ne pas joindre de commande contenant un secret, de capture brute ou de sauvegarde, même dans une discussion privée.

## Ce qui doit rester local

Conserver en dehors du dossier de travail les images eMMC, exports LuCI, clés d’hôte, profils VPN, relevés radio, captures réseau et sauvegardes. Un fichier de configuration peut contenir un numéro de série, un identifiant de carte SIM ou des clés sans que son nom l’indique.

Avant de partager un diagnostic, remplacer les valeurs par des exemples fictifs. Vérifier le nom du compte dans l’invite de commande, les chemins locaux, les adresses réseau, les SSID et les métadonnées des photos. Préférer un court extrait de texte.

## Vérifier une publication

Avant d’utiliser une signature, identifier sa fonction et l’origine de la clé. La [procédure de rotation et de révocation](docs/Update-trust.md) distingue les kits noyau publiables des images privées et précise les limites du contrôle des mises à jour.

1. Examiner les sources et l’historique de toutes les références, notamment les noms et courriels des auteurs et des validateurs, les messages et les fichiers supprimés. Un ajout à `.gitignore` laisse les anciennes versions accessibles.
2. Contrôler séparément le profil public, les branches et tags, les pièces jointes, les versions publiées, les discussions et les journaux des automatisations.
3. Depuis une copie propre, exécuter `node tests/publication.cjs` avec Node.js 18 ou ultérieur. Le contrôle vérifie les empreintes du manifeste, signale les fichiers supplémentaires et recherche quelques formats sensibles sans afficher leur contenu. En cas de changement, relire les fichiers avant de mettre à jour le manifeste.
4. Pour repartir sans historique, utiliser uniquement les fichiers contrôlés d’une archive extraite dans un dossier neuf. Créer un dépôt distinct sans importer de branche, de tag ou de dossier `.git`. Vérifier l’auteur du premier commit et utiliser une adresse de confidentialité GitHub.
5. Relire la publication finale. Le contrôle automatique ne détecte pas tous les noms, secrets ou identifiants et ne prouve pas la provenance du manifeste.

Si un secret a déjà été partagé, le révoquer ou le renouveler et examiner les copies existantes avant de publier une nouvelle version.

## Précautions matérielles

Les pages de démonstration fonctionnent sans accès au modem. Les opérations de déploiement peuvent écrire sur le stockage du routeur. Vérifier le modèle, conserver des sauvegardes privées et disposer d’une solution de récupération adaptée avant tout essai. Les résultats décrits dans le dépôt concernent un exemplaire.

## Administration de la branche de développement

Consulter le [parcours de première connexion et les contrôles de l’image](docs/Security.md). Garder le routeur isolé jusqu’à vérification des clés SSH, du pare-feu et des services. B conserve le système vendeur. Le transfert en RAM sur B peut exposer la clé d’hôte contenue dans l’image A si B est compromis. Ne partager aucune image personnalisée.

## DNS et vie privée dans la bêta 5

[Shield](docs/Shield.md) est facultatif. Accorder le droit de lecture expose les domaines personnalisés et, si activé, le classement des règles bloquées. Le droit d’écriture distinct modifie le DNS de tout le réseau. Réserver ces deux droits aux administrateurs de confiance. Aucun droit d’installation de paquet ou de commande libre n’est nécessaire via rpcd.

Les [listes](docs/Shield-lists.md) sont téléchargées depuis GitHub en HTTPS après activation. L’[historique](docs/Shield-stats.md) est désactivé par défaut. Une fois activé, son journal privé en RAM contient temporairement les noms demandés et les IP des clients. Éviter de partager les journaux, captures, exceptions et sauvegardes. Le basculement sur le DNS ordinaire peut lever le filtrage et le chiffrement. Vérifier les restrictions d’écoute et la politique du fournisseur avant de sélectionner [AdGuard Home](docs/AdGuard.md).

### SMS et permissions LuCI

Le suivi périodique `telstra-cell.status` ne demande que les compteurs SMS. Réserver le groupe en lecture `ultrawrt-inbox` aux personnes autorisées à lire des messages privés, y compris d’éventuels codes de connexion. Un compte root avec droits généraux dispose déjà de cette permission. Tout client autorisé peut appeler `telstra-cell.inbox` directement. Le clic dans LuCI évite une lecture involontaire, il ne remplace pas le contrôle rpcd. La lecture de secours du modem peut changer l’état « non lu ». Aucun transfert automatique.
