# Consommation mobile et alertes locales

L’outil SSH `ultra-usage` est **désactivé par défaut**. Il estime le trafic du WAN mobile géré par OpenWrt sur Meteor2, emplacement A. L’alerte signale une consommation observée sans jamais déconnecter la carte SIM. Consulter le relevé de l’opérateur avant de prendre une décision tarifaire.

## Essai

Dans la [session SSH de A](Security.md), vérifier d’abord la date UTC avec `date -u` et la connectivité mobile. Pour un essai limité au démarrage courant, lancer les commandes suivantes.

```sh
/etc/init.d/ultra-usage start
ultra-usage status
ultra-usage events
```

Attendre au moins deux lectures, espacées d’environ 30 secondes. Le résultat JSON `inactive` indique que le service n’a pas encore fourni de relevé disponible. `check_clock` indique que la date est antérieure à 2026 ou au mois déjà enregistré. Avec `running`, contrôler la fraîcheur de `sample_epoch` (secondes Unix) et le champ `wan`. Une liaison locale `up` ne garantit pas la disponibilité d’Internet. `unknown` indique une observation incertaine.

Après l’essai, les commandes suivantes définissent un seuil indicatif de **20 Go** (20 000 Mo décimaux), activent la sauvegarde quotidienne facultative et lancent le service à chaque démarrage.

```sh
uci set ultra_usage.main.warn_mb='20000'
uci set ultra_usage.main.checkpoint='1'
uci commit ultra_usage
/etc/init.d/ultra-usage enable
/etc/init.d/ultra-usage restart
```

Le seuil accepte un entier décimal de 0 à 99 999 999 Mo. La valeur 0 coupe les alertes de consommation. La lecture des options a lieu au démarrage du service. Aucun abonnement ou service externe n’est requis.

## Lecture et confidentialité

- Le mois civil `month_utc` est au format AAAAMM en **UTC**. Additionner `rx_bytes` et `tx_bytes` pour le trafic observé. `samples` compte les intervalles mesurés et `skipped` les observations sans intervalle exploitable, y compris l’initialisation. Zéro avec `samples=0` signifie qu’aucun trafic n’a encore pu être mesuré.
- Les compteurs proviennent uniquement de l’interface CCMNI en IP brute désignée par netifd pour `wan`. Le service réutilise les [contrôles locaux du WAN](../integration/mobile/wan.sh). Il n’émet pas de sonde et n’agit pas sur le superviseur radio. Une rupture de lien, une interface remplacée, un compteur en baisse ou une interruption de plus de 90 secondes imposent un nouveau point de départ. Le passage de mois écarte l’intervalle qui chevauche la limite. Une horloge incorrecte, une coupure entre deux lectures ou un changement de SIM peuvent fausser le résultat. Le mois est commun au routeur, sans suivi par SIM ou appareil.
- `level` passe de `below` à `near` à partir de 80 % du seuil puis à `reached` à partir de 100 %. Sans seuil, il vaut `none`. Le journal des **32 derniers événements** contient uniquement la date Unix et les codes `wan_down`, `wan_up`, `budget_near`, `budget_reached` et `checkpoint_failed`. L’état initial du WAN et les observations incertaines ne déclenchent pas d’alerte. Une alerte de seuil peut se répéter au redémarrage du service. Une coupure de moins de 30 secondes peut passer inaperçue.
- Le répertoire privé `/tmp/ultra-usage` contient le journal et l’état courant en RAM. Aucun envoi de message, aucun appel de webhook ni transfert vers syslog. L’historique RAM et les alertes disparaissent au redémarrage du routeur. Le tableau de bord conserve ses mesures de session distinctes.
- Avec `checkpoint=1`, le service sauvegarde uniquement le mois, les deux volumes et les deux compteurs d’intervalles dans `/etc/ultra-usage.saved`, au plus une fois par 24 heures continues de fonctionnement. L’état vaut `pending`, `ok` ou `failed`, et `off` lorsque cette option est coupée. Aucun enregistrement forcé à l’arrêt. Un redémarrage peut faire perdre les dernières 24 heures ou davantage en cas de panne ou de redémarrages fréquents.

## Arrêter et restaurer les options par défaut

```sh
/etc/init.d/ultra-usage stop
/etc/init.d/ultra-usage disable
uci set ultra_usage.main.warn_mb='0'
uci set ultra_usage.main.checkpoint='0'
uci commit ultra_usage
```

L’arrêt conserve les derniers totaux en RAM pour une reprise pendant le même démarrage. Désactiver la sauvegarde ignore le fichier persistant sans l’effacer. Si nécessaire, vérifier son contenu en privé avant de retirer uniquement `/etc/ultra-usage.saved` avec le service arrêté.

## Vérification

`python3 -IB tests/test_usage.py` utilise une arborescence de test et des relevés fictifs. Pour une seconde exécution avec BusyBox, définir `UW_BUSYBOX` sur le chemin absolu du binaire. Sur matériel, comparer les deux compteurs de l’interface avant et après un transfert maîtrisé, vérifier le seuil et les changements après une coupure volontaire, puis tester la reprise du mois après 24 heures et un redémarrage autorisé. Ces essais matériels restent à faire.
