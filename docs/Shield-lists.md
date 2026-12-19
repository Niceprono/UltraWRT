# Listes DNS UltraWRT Shield

Shield utilise les [listes HaGeZi](https://github.com/hagezi/dns-blocklists) au format « Wildcard Domains ». Le routeur télécharge les données après activation du profil, ainsi que lors des actualisations demandées ou autorisées. Les archives Desktop et le dépôt UltraWRT n’embarquent aucune de ces listes. Les listes sont distribuées par leur auteur sous [GPL-3.0](https://github.com/hagezi/dns-blocklists/blob/main/LICENSE).

| Profil | Sources | Portée indicative | Volume observé par actualisation |
|---|---|---|---|
| Standard | [Multi LIGHT](https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/light-onlydomains.txt) | Publicités et traceurs courants, avec moins de faux positifs attendus | 1,9 Mo |
| Strict | [Multi NORMAL](https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/multi-onlydomains.txt) | Filtrage renforcé des publicités, traceurs, domaines malveillants et tentatives d’hameçonnage | 3,6 Mo |
| Famille | Multi LIGHT et [NSFW](https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/nsfw-onlydomains.txt) | Standard avec une liste supplémentaire de sites pour adultes | 3,5 Mo |

Les volumes correspondent aux corps des réponses observés le 18 décembre 2026, hors en-têtes et surcoût réseau. Chaque actualisation consomme des données. GitHub voit l’adresse IP de sortie et les fichiers demandés, ce qui peut indiquer le profil choisi. Aucun historique DNS, nom de client ou identifiant du modem ne fait partie de ces requêtes. La liste Famille ne garantit pas un contrôle parental complet. Les clients qui utilisent leur propre résolveur peuvent contourner le filtrage. Une règle DNS ne distingue pas deux pages hébergées sous le même nom.

## Import et sécurité

[ultra-shield-lists](../integration/shield/ultra-shield-lists) accepte uniquement les trois profils ci-dessus. Il utilise curl, le magasin de certificats système et les outils BusyBox. Chaque fichier provient d’une URL HTTPS fixe, sans suivi de redirection. La connexion est limitée à 7 secondes et le transfert complet à 20 secondes par fichier. Le routeur doit disposer d’une heure correcte et d’une résolution DNS fonctionnelle.

La limite est de 6 Mio par réponse et 250 000 entrées par profil avant fusion. Le validateur impose le titre de la liste, un compte annoncé cohérent, un seuil minimal (30 000 pour LIGHT et NSFW, 60 000 pour NORMAL), des noms de domaine ASCII valides et une dernière ligne terminée. Il refuse les doublons internes, les caractères de contrôle, les instructions de configuration et certains noms réservés ou indispensables à la mise à jour. Les doublons entre les deux listes Famille sont éliminés.

Les fichiers intermédiaires restent dans un répertoire privé sur le système de fichiers temporaire. Seul un résultat intégralement validé peut être publié sous un nom neuf. Une panne de la deuxième source Famille ne publie donc pas une liste partielle. Le service Shield garde la responsabilité du remplacement des règles actives. Le transport HTTPS authentifie le serveur, sans signature indépendante du contenu. Une source compromise pourrait fournir des domaines valides mais indésirables. En cas de problème, suspendre le profil, vérifier les exceptions et le signaler à la source.

## Contrôles hors matériel

Depuis la racine du dépôt, lancer `python3 -IB tests/test_shield_lists.py -v`. La suite utilise une doublure de curl, sans accès réseau. La variable facultative `BUSYBOX` permet de préciser le chemin d’un exécutable BusyBox compatible avec la machine de test.

Un essai séparé de téléchargement HTTPS sous Linux x86-64 avec curl 8.14.1 et les outils BusyBox 1.37 a produit 91 845 domaines Standard, 178 002 Strict et 193 030 Famille après fusion. Ces nombres changent avec les sources. Sur le même hôte, la fonction `render` du service a produit trois configurations complètes dont la syntaxe a été acceptée par `dnsmasq 2.92 --test`. Les cinq tests hors ligne ont également réussi avec les applets BusyBox ARM64 sous QEMU en mode utilisateur. La consommation mémoire, la durée et le fonctionnement des paquets OpenWrt restent à vérifier sur le MT6890.
