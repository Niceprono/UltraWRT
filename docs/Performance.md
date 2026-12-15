# Mesurer la latence après repos et sous charge

[Le diagnostic du chemin CCMNI](CCMNI.md) identifie un drainage local **déjà présent** dans le portage retenu. Aucune durée après repos, amélioration de débit, absence de régression ni équivalence avec BYTE n’a été établie sur cet AW1000 Ultra par cette suite.

## Deux configurations sur le même emplacement

1. Garder le même noyau vérifié et les mêmes modules sur les deux systèmes comparés. La référence conserve le drainage et le réglage global amont. Le candidat utilise le [patch facultatif](../integration/kernel/ccmni-local-only.patch) qui retire uniquement l’imposition globale de la valeur 1. Les deux variantes concernent **l’emplacement A**. B reste le secours. L’outil ne change aucun paramètre et ne réalise aucune installation.
2. Relever localement `uname -r`, `cat /proc/sys/net/core/gro_normal_batch`, les versions, la configuration [CPU et réseau](Network.md), les températures et la qualité radio pour chaque série. Une valeur effective identique du seuil invalide la comparaison de ce réglage. Ne jamais retirer le drainage local pour ces essais. Ne pas mêler à cette comparaison un changement RPS, SQM ou Wi-Fi.
3. Même client sur un port LAN, même position, SIM et opérateur, serveur sous votre contrôle, famille IP, horaire comparable et alimentation stable. Désactiver les flux parasites des autres clients et débrancher le WAN filaire. Vérifier la route mobile, l’absence de VPN et la progression des compteurs `ccmniN`. Fermer les pages en actualisation automatique. Une temporisation côté client ne prouve pas que le modem était en veille radio. Consigner changements de cellule, signal, trafic de fond et éventuels changements d’interface. Alterner les variantes entre séries quand cela peut être fait sans risque supplémentaire et répéter la référence pour évaluer la dérive.
4. Répéter ensuite séparément sur Wi-Fi. Une différence entre accès filaire et radio peut venir des files locales. Garder les autres réglages constants. Pour un témoin ICMP, exécuter séparément un seul `ping -c 1` vers le même serveur après chaque repos équivalent. Pour un témoin DNS UDP, utiliser séparément `dig +notcp +ignore +tries=1` avec le résolveur et le nom autorisés, en notant les échecs et réponses tronquées. Ne pas lancer ces témoins pendant la pause d’un autre test.

## Client de mesure

Exécuter [measure.py](../benchmarks/measure.py) sur le poste de mesure, avec Python 3.10 ou ultérieur. Prévoir une cible **explicitement autorisée** avec une IP stable, un nom DNS, un certificat TLS reconnu valable pour ce nom et une réponse 2xx à `HEAD /` sur les ports 80 et 443. Le serveur doit accepter la réutilisation HTTP/1.1 au-delà des pauses testées. Ne pas utiliser un site public tiers. Les résultats JSON se sauvegardent sur le poste, hors du dépôt.

```sh
python3 -I -B benchmarks/measure.py --label reference \
  --ip 192.0.2.1 --host perf.example --idle 0 5 30 120 --repeat 3
```

Cet exemple produit seulement un plan. Remplacer le nom et l’IP de documentation par les vôtres et ajouter **`--execute`** pour émettre du trafic. Rediriger la sortie dans un fichier privé. Vérifier le plan avant chaque campagne. La durée nominale des seules pauses ci-dessus est de 2 325 s. Refaire avec `--label candidate`. L’étiquette ne vérifie pas la configuration. Utiliser une IP v4 puis v6 dans des fichiers distincts. Les options `--http-port`, `--https-port` et `--tests tcp keepalive`, par exemple, permettent de cibler un service et d’éviter des requêtes inutiles.

Chaque répétition lance **une nouvelle pause pour chaque mesure**. Le mode par défaut applique des pauses de 0, 5 et 30 secondes et trois répétitions. Le délai maximal par opération de socket vaut 50 s par défaut, réglable avec `--timeout`. La résolution système respecte les délais du système. Un délai par opération ne borne pas le temps total de la série.

| Mesure | Périmètre |
| --- | --- |
| `dns_ms` | Résolution système du nom pour la famille choisie. Le cache, le fichier hosts, les résolveurs et les suffixes de recherche peuvent intervenir. Cette mesure n’isole pas le RTT DNS UDP. |
| `tcp_ms` | Première connexion TCP vers le port HTTPS, sans résolution ni TLS. |
| `http_ms`, `https_ms` | Nouvelle connexion vers l’IP fournie, réponse complète à HEAD. Le nom est utilisé pour Host, SNI et la vérification TLS. Les redirections et certificats invalides sont des échecs. |
| `keepalive_ms` | Préparation d’une session HTTPS **avant** la pause, puis deuxième HEAD sur la même socket, sans reconnexion automatique. Une fermeture par le serveur compte comme échec. Il ne s’agit pas des sondes TCP du noyau. |

## Débit, gigue et latence pendant un transfert

Sur le serveur contrôlé, prévoir iperf3 joignable par le client uniquement le temps du test, TCP et UDP sur le port convenu. Sur le client, utiliser une version compatible `--json-stream` et `--forceflush` (3.18 testée). La latence pendant la charge nécessite toujours le port TCP HTTPS ouvert. Pour tester d’abord le budget de données :

```sh
python3 -I -B benchmarks/measure.py --label reference \
  --ip 192.0.2.1 --host perf.example --tests tcp --idle 0 --repeat 3 \
  --mbps 10 --load-seconds 10 --iperf-port 5201
```

Les quatre transferts par répétition représentent environ **150 Mo** de charge utile au débit cible (10 Mbit/s × 10 s × 4 × 3 / 8). Prévoir plus pour en-têtes, retransmissions, rafales, requêtes et frais éventuels. Aucune limite tarifaire n’est garantie. Seuls **`--execute --accept-load`** ensemble lancent ces transferts avec `--mbps`. Commencer bas puis augmenter par paliers selon le forfait et la capacité du serveur. Le débit indiqué est un débit de réception mesuré sous une consigne de trafic. Un test plafonné ne mesure pas le débit maximal du modem.

- TCP montant et descendant, puis UDP montant et descendant en flux unique. Débit reçu en Mbit/s décimaux, gigue et pourcentage de pertes côté réception UDP fournis par iperf3. Un rapport incomplet ne vaut pas zéro perte.
- Après chaque intervalle actif hors fin de transfert, une connexion TCP courte vise le port HTTPS avec un délai de 900 ms. Les champs `*_connect_ms` mesurent les connexions réussies, à comparer avec `tcp_ms` à repos zéro. Rapporter aussi les échecs. Le trafic peut fluctuer entre le dernier intervalle et la sonde. Les échantillons d’une même charge sont corrélés.
- Pour les temps CPU du routeur, compléter la commande de charge par `--router "${ROUTER_A_LL}%${IFACE}" --key "$ADMIN_KEY" --known-hosts "$SLOTA_HOST_PUB"` selon les [prérequis SSH](Network.md). Ces paramètres sont facultatifs et limités à l’IPv6 locale avec zone, la clé hôte Ed25519 épinglée sous `ultrawrt-a` et une authentification par clé déjà fonctionnelle. Le poste doit avoir OpenSSH. Le calcul avant/après chaque transfert utilise les écarts des huit premiers champs CPU de `/proc/stat`, en excluant idle et iowait du temps occupé. Les cinq chiffres correspondent au total et aux CPU0 à 3. Le coût SSH est inclus. L’absence de mesure ne vaut pas 0 %. Sans ces options, aucun appel SSH.
- Pour quantifier le bufferbloat, relever la hausse de la médiane et des centiles de connexion pour plusieurs débits offerts, avec pertes et débit utile associés. Comparer SQM séparément après contrôle du goulot, sans accélération de flux et à réglages radio identiques.

## Interprétation et tests

Le JSON contient `rows` et `summary` après exécution. Une valeur nulle et un code d’erreur signalent l’absence de mesure. Le programme retourne 1 si une mesure a échoué. La médiane utilise les succès du groupe, p95 et p99 le rang supérieur (⌈p × n⌉) à partir de 20 et 100 succès respectivement. Ces minima n’assurent aucune précision statistique. Utiliser des séries plus longues en présence de variabilité. Présenter `n`, `failed`, les délais maximaux et les conditions avec chaque série. Ne pas conclure à une amélioration si les échecs augmentent, si la couverture change ou si les débits offerts divergent. Ne diffuser aucun relevé personnel.

```sh
python3 -I -B benchmarks/test_measure.py
python3 -I -B benchmarks/loopback.py --execute
```

La première commande exécute dix tests simulés, sans réseau. La seconde ouvre temporairement des serveurs sur 127.0.0.1 uniquement et nécessite iperf3, OpenSSL et une résolution locale de `localhost`. Un certificat TLS éphémère reste limité au test. L’essai contrôle deux durées, 0 et 1 s, une répétition et quatre charges de 5 s à 1 Mbit/s. Aucun modem, aucun relevé CPU distant et aucune donnée de performance cellulaire dans ce test.

Lors de la vérification locale sous Linux avec Python 3.12 et iperf3 3.18, le premier essai a révélé que le champ `sender` des agrégats TCP décrivait le rôle local y compris pour `sum_received`. Après correction de la lecture de cet agrégat et ajout d’un cas de régression, la boucle locale a produit **34 observations dans 22 groupes sans échec**. Ce résultat valide le fonctionnement du banc sur cet hôte uniquement.
