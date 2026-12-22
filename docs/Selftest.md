# Diagnostic local d’un Meteor2 sur A

`ultra-selftest` est livré dans les nouvelles images privées qui intègrent cet outil. Attendre au moins deux minutes après le démarrage de A. Ouvrir une [session SSH vérifiée](Security.md) sur le réseau local. Lancer une seule de ces commandes en tant que root.

```sh
ultra-selftest
ultra-selftest --json
ultra-selftest --json --dns
```

La première donne une lecture rapide. La deuxième produit le rapport structuré destiné aux comparaisons entre exemplaires. La troisième ajoute une requête pour `localhost` adressée au résolveur local sur la boucle locale. Le résolveur décide du traitement de ce nom. Cette option peut générer une entrée dans son journal. Aucune sonde vers un site tiers ou un serveur de test.

Le script n’écrit aucun réglage, ne valide aucun démarrage, ne relance aucun service et n’envoie aucun rapport. Il s’appuie sur les outils de l’image. Il ne fonctionne pas sur B. Il ne faut pas l’utiliser pour autoriser un flash ou confirmer A.

Une demande de code est résumée par `pin_required`, `puk_required` ou `personalization_required`. Consulter le [diagnostic opérateur](MIPC.md) pour en comprendre la portée. Ne joindre aucune [sauvegarde Wi-Fi](WiFi-calibration.md).

## Lire le résultat

Le JSON `ultrawrt-selftest-v1` contient un objet `checks` et un code `exit`. Chaque ligne de contrôle possède un `status` et parfois une précision `detail`. Le code est aussi accessible avec `echo $?` juste après l’essai.

| Code | Signification | Suite |
|---|---|---|
| 0 | Contrôles effectués sans alerte. `off` désigne une fonction facultative inactive. | Vérifier séparément les usages réels. |
| 1 | `warn` ou `unknown`. Donnée indisponible ou situation à interpréter, notamment en l’absence de SIM. | Vérifier câbles, SIM et état du démarrage. Réessayer hors d’un essai radio. |
| 2 | `fail`. Au moins une condition obligatoire n’est pas satisfaite. | Ne pas confirmer l’installation. Garder l’accès SSH de secours et consulter [Recovery](Recovery.md). |
| 64 | Option non reconnue. | Reprendre une des commandes ci-dessus. |

### Ce que mesure chaque groupe

- **Système.** Le garde vérifie la plateforme ARM64, les deux identifiants du DTS et le démarrage sur A. La méthode locale de lecture des emplacements contrôle les partitions, le montage et la cohérence de `misc`. Le rapport vérifie aussi les protections de B, la version exacte du noyau, l’indicateur de contamination du noyau (`taint`), les avertissements visibles dans le tampon courant et le témoin de réussite du bootguard. Des messages anciens peuvent être sortis du tampon.
- **Versions.** Le rapport exige OpenWrt `25.12.7` et compare huit paquets aux [minimums du durcissement](../integration/durcir-rootfs.sh). Il compare les composantes numériques puis la révision APK. À la date du 5 novembre 2026, uhttpd et son module ubus doivent aussi porter le suffixe source `93b05e0b`, dès `-r1`. Une autre source à cette date donne `fail`, même avec une révision supérieure. Voir [GHSA-788h-w5m4-j5xv](../SECURITY.md). Une version absente, illisible ou ambiguë donne `unknown`. Une base APK incohérente rend les huit résultats indéterminés. Les versions déclarées ne prouvent pas l’intégrité des exécutables.
- **Mobile.** Le témoin de préparation du modem et l’état CCCI sont vérifiés. Si le canal partagé est libre, le test prend brièvement son verrou existant en lecture seule et demande uniquement `AT+CPIN?`, `AT+CEREG?` et `AT+C5GREG?`. Il ne lit pas les SMS. Le test de trajet mobile confronte l’interface CCMNI annoncée par netifd au lien, à l’adressage et à la route par défaut. Il ne prouve pas la joignabilité d’Internet.
- **Réseau et température.** Deux PHY détectés ne démontrent pas l’émission du Wi-Fi. Le domaine réglementaire effectif d’`iw reg get` est comparé aux pays des deux radios configurées. Plusieurs domaines différents produisent `mixed`. Le test lit la porteuse de `br-lan` et d’`eth0`, la vitesse négociée de ce dernier en Mbit/s et la valeur maximale des sondes thermiques lisibles, arrondie en °C. Cette valeur ne définit pas de seuil de sécurité.
- **Services.** Le test inspecte les écoutes TCP IPv4 et IPv6 de Telnet, uhttpd et Dropbear. Pour SSH, il recoupe les options UCI et les arguments du processus réellement en écoute, notamment `-l br-lan`, `-s` et `-g`. Il ne mesure pas la portée effective du pare-feu depuis un autre appareil. Les cinq fichiers ACL de la vue mobile, des SMS, des essais radio, de Shield et des emplacements sont comparés aux empreintes de référence et les objets ubus recherchés. Le contrôle ne couvre ni les ACL d’autres extensions ni les sessions ouvertes.
- **DNS et Shield.** Le contrôle de base observe les écoutes TCP et UDP de dnsmasq. L’option `--dns` teste une réponse locale. Shield est évalué à partir des témoins du service, du processus et du fichier de règles publié. Une règle active ne garantit ni le chargement complet des listes ni la disponibilité du fournisseur amont.

## Partager le minimum utile

Pour un problème fonctionnel, créer manuellement une issue **Rapport d’appareil** après avoir relu la sortie JSON. Le rapport n’inclut ni contenu de journal, ni numéro de SIM, IMEI, adresses IP ou MAC, identité cellulaire, SSID ou domaine visité. Il peut révéler le pays réglementaire, la présence d’une SIM, l’état de services et des mesures locales. Masquer les champs que vous ne souhaitez pas publier. Ne joindre aucun export de configuration, fichier de clé, photo du terminal ou capture d’écran. Pour un problème de sécurité, suivre [la procédure de signalement](../SECURITY.md) sans le publier dans une issue.

Les [tests](../tests/test_selftest.py) utilisent un arbre de fichiers temporaire, des réponses simulées et une valeur témoin qui ne doit jamais apparaître en sortie. Ils s’exécutent avec `python3 -IB tests/test_selftest.py`. Pour l’essai sous ash, définir `UW_BUSYBOX` sur le chemin absolu d’un binaire BusyBox local. La vérification de cet outil sur un Meteor2 physique reste à faire.
