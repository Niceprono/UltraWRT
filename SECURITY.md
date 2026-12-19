# Sécurité et confidentialité

## CVE-2026-139281 · Netfilter IPv6

Lors du réassemblage de fragments IPv6, le suivi de connexion du noyau peut interpréter un port différent de celui du paquet livré. Cette incohérence peut contourner certaines règles de filtrage. Voir la [fiche CVE](https://www.cve.org/CVERecord?id=CVE-2026-139281) et le [code corrigé dans Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv6/netfilter/nf_conntrack_reasm.c#L400-L407).

- Sur la branche Linux 6.12, la correction est intégrée à partir de **6.12.119**. Considérer 6.12.118 sans rétroportage comme vulnérable. La version seule ne permet pas de juger le noyau constructeur sur B.
- Pour A, les [nouvelles compilations](docs/Build.md) ciblent **6.12.122**. La préparation vérifie la version des sources et l’empreinte SHA-256 du fichier complet de réassemblage IPv6 après application des correctifs. Ce contrôle de régression ne démontre pas à lui seul l’efficacité du filtrage.
- Dans une session SSH locale authentifiée, exécuter `uname -r` sur le modem. Si A utilise encore 6.12.118, isoler le modem du WAN et préparer une [migration vérifiée](docs/Deploiement-612.md) avec sauvegarde et secours B. Conserver IPv6 local au lien pour l’administration. Ne pas utiliser la construction par défaut des anciens binaires Desktop.
- Le parcours de mise à jour peut lire un ancien lot 6.12.118 pour identifier le système installé. Il rejette cette version comme destination. Le kit de compilation exige exactement 6.12.122. Le contrôle de version des mises à jour privées impose au minimum 6.12.119 dans la série 6.12 et interdit les retours en arrière.

**English.** Linux 6.12.119 fixes this IPv6 connection tracking issue in the 6.12 series. Check `uname -r` on slot A over authenticated local SSH. For 6.12.118, isolate the WAN and prepare a verified upgrade to 6.12.122. Keep link-local IPv6 for administration and preserve recovery slot B. Rebuild Desktop from this branch before using the default build path.

## Signaler un problème

Pour une anomalie ordinaire, préciser le modèle, les versions du noyau et d’OpenWrt, le résultat attendu et le résultat observé. Reproduire si possible le problème hors ligne avec des valeurs fictives.

Pour une faille, utiliser **Security → Report a vulnerability** si le bouton est proposé par GitHub. Sinon, demander un canal privé sans publier de détail sensible. Ne pas joindre de commande contenant un secret, de capture brute ou de sauvegarde, même dans une discussion privée.

## Ce qui doit rester local

Conserver en dehors du dossier de travail les images eMMC, exports LuCI, clés d’hôte, profils VPN, relevés radio, captures réseau et sauvegardes. Un fichier de configuration peut contenir un numéro de série, un identifiant de carte SIM ou des clés sans que son nom l’indique.

Avant de partager un diagnostic, remplacer les valeurs par des exemples fictifs. Vérifier le nom du compte dans l’invite de commande, les chemins locaux, les adresses réseau, les SSID et les métadonnées des photos. Préférer un court extrait de texte.

## Vérifier une publication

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
