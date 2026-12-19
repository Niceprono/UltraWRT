# UltraWRT Shield · bêta 5 en préparation

Shield filtre les domaines demandés au DNS de l’AW1000 Ultra. Il concerne ensemble les clients qui utilisent ce DNS. Il ne lit pas les pages HTTPS. Les publicités servies par le même domaine que le contenu, notamment sur YouTube, restent difficiles à bloquer. Un VPN ou un DNS privé peut contourner le filtre. Il n’y a ni politique par appareil ni interception forcée des requêtes.

## Essayer et activer

**Démo locale.** Depuis les sources, lancer `python3 -IB tools/dashboard-demo.py ../shield.html --shield` puis ouvrir le fichier créé. Les chiffres sont fictifs et les commandes ne modifient que la page. Fermer la page efface la simulation.

**Sur le routeur.** Il faut une image privée de A intégrant ces sources. Les téléchargements Desktop bêta 4 ne contiennent pas Shield. Ni un changement de version de Desktop seul ni l’ouverture de la démo ne mettent à jour le modem.

1. Vérifier l’accès local de secours par SSH et la résolution DNS ordinaire. Vérifier la date système et l’espace dans `/tmp`. Ouvrir **LuCI → Réseau → UltraWRT → Shield**.
2. Commencer par **Standard**. **Strict** élargit le filtrage au risque de casser certains sites. **Famille** ajoute à Standard une liste pour adultes, avec les limites d’un filtre DNS. Consulter les [sources HaGeZi et leur licence](Shield-lists.md).
3. Saisir si besoin les domaines à autoriser ou bloquer, un par ligne, sans URL, adresse IP ni joker. Limites de 64 noms par liste et 3 000 caractères cumulés, séparateurs compris. Une exception s’étend aux sous-domaines et prime sur les blocages. Une saisie identique dans les deux champs est refusée.
4. Choisir séparément les mises à jour quotidiennes et [l’historique local](Shield-stats.md). Les deux options et le filtrage sont initialement désactivés. L’historique écrit temporairement toutes les requêtes et les adresses clientes dans un journal privé en RAM. Les graphiques comptent les réponses bloquées observées.
5. Confirmer l’activation. Attendre la fin du traitement et vérifier l’état, la date et le nombre de règles. Une demande acceptée peut encore échouer. Le changement redémarre dnsmasq, ce qui peut brièvement interrompre le DNS et le DHCP. Tester un nom local et un site public depuis un client du LAN.

Pour un site inaccessible, essayer **Pause 15 min** puis une exception précise. La pause efface les statistiques et expire selon le temps de fonctionnement du routeur. Un redémarrage annule la pause. Les caches DNS des clients peuvent conserver une ancienne réponse. **Désactiver** retire le filtre natif ou le renvoi à AdGuard et garde les préférences. Passer à [AdGuard Home](AdGuard.md) dans le mode Pro remplace les réglages natifs. Son service se prépare et s’arrête séparément en SSH.

## Données, panne et retour arrière

- Les préférences sont enregistrées dans `/etc/ultrawrt-shield`. Garder ce fichier et les sauvegardes privés. Le service procd ne télécharge rien tant que le filtrage reste désactivé.
- Les listes restent en RAM. Le premier chargement et chaque démarrage avec un profil natif actif demandent environ 2 à 4 Mo de données mobiles via GitHub. L’actualisation manuelle ou quotidienne consomme de nouveau ce volume. En cas d’échecs répétés du renouvellement, le délai double à partir de cinq minutes jusqu’à six heures. La commande manuelle permet de réessayer immédiatement.
- Le service vérifie le modèle, le démarrage sur A et la présence d’une seule instance standard de dnsmasq. Il prépare les règles, teste leur syntaxe, remplace son propre fichier dans le répertoire temporaire de cette instance et teste une réponse locale sur `127.0.0.1`. Un échec de téléchargement conserve les règles actives. Un échec du redémarrage ou de la sonde déclenche une tentative de restauration.
- Le service peut revenir au DNS ordinaire, **sans garantie de filtrage ni de chiffrement**, si le moteur local tombe en panne ou pendant le chargement au démarrage. Une sonde locale réussie ne prouve ni l’accès à Internet ni la disponibilité du résolveur distant. D’autres configurations DNS personnalisées peuvent entrer en conflit. Vérifier le chemin effectif avant utilisation.
- En SSH sur A, `ultra-shield status` affiche aussi les noms des exceptions. Ne pas publier sa sortie. Pour demander la désactivation, exécuter `ultra-shield submit disable standard '' '' 0 0`. Attendre la fin de la tâche puis relire l’état. Si le service ne répond plus, vérifier `/etc/init.d/ultra-shield status` et relancer le service avant de réessayer. Ne supprimer aucun fichier d’une autre instance. Vérifier le DNS depuis le LAN avant de quitter la session.

## Validation

Hors matériel, les tests couvrent les contrôles d’accès, les entrées invalides, les conflits, les mises à jour, la pause, les statistiques et la restauration sur pannes simulées. Le DNS local a été testé avec dnsmasq 2.92 sur Linux et les trois profils avec dnsmasq 2.93 ARM64 d’OpenWrt 25.12.6 sous QEMU utilisateur. Les volumes et les nombres de domaines évoluent avec les listes publiques. La simulation ne reproduit ni procd et sa prison de service ni les performances du T750.

Pour rejouer les tests avec un binaire dnsmasq local, définir `UW_DNSMASQ` sur son chemin absolu puis lancer `python3 -IB tests/suite.py ../telstra-5g-modem-2` avec le portage épinglé. L’essai DNS utilise un port local éphémère sans serveur amont. Voir aussi la [fiche de validation sur A](Hardware-validation.md#shield) et les [contrôles AdGuard](AdGuard.md#validation).
