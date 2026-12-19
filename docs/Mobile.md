# Connexion mobile de l’AW1000 Ultra

Le portage vise **Meteor2, MT6890, Linux 6.12, emplacement A**. La [Bêta 1](Essais.md#dashboard-125a1f9d) a été testée sur un appareil avec une SIM active. Le suivi local du WAN a détecté une perte de route IPv4 et rétabli la connexion. Les autres scénarios restent à mesurer.

## Diagnostic local

Voir [Diagnostic opérateur et étude MIPC](MIPC.md) pour la vue LuCI. En console, les états `sim=network_code`, `subset_code`, `provider_code` et `corporate_code` indiquent une demande explicite du modem. Contacter le fournisseur d’origine. Un refus réseau seul ne suffit pas à établir un verrouillage.

Depuis le LAN protégé, utiliser la vue mobile LuCI ou exécuter `ultra-mobile status` dans la session SSH sur A. [preparer.py](../integration/preparer.py) inclut cette commande et le [correctif netifd](../integration/mobile/passive-monitor.patch) dans le diff à appliquer aux sources amont **avant** de reconstruire une image. Une ancienne installation peut ne pas les avoir.

Le diagnostic vérifie la cible, lit `ifstatus wan`, `ifstatus wan_6` et interroge le modem par le lecteur AT filtré. Il ne lance aucun ping, n’écrit aucun réglage et ne rapporte ni adresse, ni identifiant, ni APN, ni réponse brute du modem. L’ouverture du canal AT passe par le verrou temporaire du portage.

| Indication | Interprétation et action |
|---|---|
| `sim=absent`, `NO_SIM` | Le modem ou le dernier essai de netifd indique une absence. Vérifier la SIM hors tension. |
| `sim=pin`, `sim=puk`, `SIM_LOCKED` | Utiliser le parcours sécurisé de l’opérateur sur un autre appareil. Aucune saisie ou tentative automatique ici. |
| `unknown`, `pending` | Donnée manquante, canal occupé ou initialisation en cours. Une erreur AT ne suffit pas à conclure que la SIM est absente. |
| `NO_NETWORK`, `ROAMING_NOT_ALLOWED` | Vérifier couverture, enregistrement et forfait. L’itinérance est désactivée par défaut. |
| `BAD_APN`, `CONNECTION_REFUSED` | Vérifier auprès de l’opérateur l’APN exact dans LuCI classique, **Réseau → Interfaces → wan → Modifier**. Conserver la valeur précédente. L’APN de repli `internet` ne constitue pas une détection automatique. |
| `NO_IPV4`, `BAD_INTERFACE` | Le portage 6.12 exige une IPv4 et une interface CCMNI existante pour accepter la session. Un accès exclusivement IPv6 reste incompatible. |
| `ipv6_address_or_prefix=reported` | Une adresse ou un préfixe a été signalé par le client DHCPv6 dynamique `wan_6`. Vérifier séparément la route, le DNS et le transit IPv6 depuis le LAN. |
| `PROTECTED_DATA_CHANGED`, `MODEM_DATA_NOT_READY` | Arrêter les essais. Contrôler la préparation des copies RAM et leurs signatures, sans modifier les données de calibration ni forcer le démarrage. |
| `BAD_MASK`, `BAD_MODE`, `BAD_PROBE` | La configuration UCI a été refusée avant tout nouveau dialogue radio. Revenir au réglage précédent. |

## Déconnexion, itinérance et confidentialité

Le [protocole 6.12](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/openwrt612/files/lib/netifd/proto/telstra.sh) active une session qui demande les deux familles IP. Le client dynamique reçoit les annonces IPv6. Le script plus ancien dans `full/hw` désactive IPv6 et se fait remplacer lors de la préparation 6.12.

### Détection CCMNI et récupération du WAN

Le [contrôle commun](../integration/mobile/wan.sh) relit le champ `l3_device` de `ifstatus wan` sur chaque échantillon. Il vérifie le protocole Telstra, le nom CCMNI, la porteuse, la présence de l’adresse IPv4 annoncée sur cette interface et sa route par défaut dans le noyau. LuCI affiche une déconnexion si le noyau contredit le gestionnaire réseau, même quand la SIM reste enregistrée. Un état inconnu ou une transition en cours ne valent pas confirmation de panne. Ce contrôle local ne démontre pas que le trafic Internet passe.

Toutes les dix secondes environ, le superviseur vérifie la liaison. Après trois échecs consécutifs sur le même contexte, il relit l’état du WAN et contrôle les signatures ainsi que l’enregistrement sur le réseau habituel. Si la panne persiste sur le WAN géré, il sort avec un code d’erreur pour laisser netifd rétablir la session. Cette récupération est limitée à deux demandes par fenêtre de dix minutes, avec un compteur en RAM. Un changement de contexte remet à zéro les échecs successifs et la référence des compteurs. La détection de panne locale ne force aucune reprise si le démarrage automatique est désactivé, si des modifications réseau sont en attente ou si la table ou la route par défaut a été personnalisée.

Pendant un essai verrouillé, le superviseur poursuit le contrôle des signatures et laisse la récupération au programme d’essai. Hors essai, les contrôles d’enregistrement restent espacés de six itérations. Une perte prolongée de l’enregistrement ou une itinérance non autorisée provoque la sortie du moniteur. Une détection tardive d’itinérance reste possible. Pour prévenir la facturation, bloquer aussi l’itinérance chez l’opérateur.

La validation hors ligne couvre la perte de porteuse avec erreur de lecture, la disparition d’adresse, la route incorrecte, une panne transitoire et un changement de CCMNI. Sur un appareil, netifd a rétabli la session après [une perte de route IPv4 provoquée](Essais.md#dashboard-125a1f9d). Les autres pannes restent à essayer sur matériel.

Les pings de surveillance amont vers deux adresses tierces ont été retirés du fonctionnement par défaut. Une panne située au-delà du modem peut rester invisible si le noyau conserve une liaison, une IPv4 et une route valides. Pour une mesure volontaire uniquement, l’option UCI `network.wan.probe_ipv4` accepte une adresse IPv4 unicast numérique contrôlée par l’utilisateur. Elle est facultative et absente par défaut. Après rechargement de la configuration, le moniteur envoie un ping depuis le CCMNI actif si le compteur de réception ne bouge plus. Deux échecs successifs terminent le moniteur. Une cible indisponible ou un filtrage ICMP peut donc entraîner des reconnexions inutiles. Retirer l’option et recharger la configuration pour désactiver ces sondes. Le service amont distinct `telstra-bandsteer`, désactivé par défaut, contient ses propres sondes externes. Le laisser désactivé, y compris pendant les benchmarks d’inactivité.

## Essai radio temporaire réservé au laboratoire

Le [programme local](../integration/mobile/ultra-mobile) effectue un essai à la fois depuis une console d’administration sur A. La consultation reste indépendante du nouveau droit de proposition. Ne pas l’utiliser à distance via la connexion testée. Garder une voie de secours Ethernet et interrompre tout trafic sensible. La session de données peut tomber et engendrer des frais. L’essai n’est jamais conservé comme configuration permanente.

### Conditions requises avant une modification

- Le modèle physique et le micrologiciel doivent avoir été identifiés localement. L’outil vérifie les deux chaînes de compatibilité du DTS amont, ARM64, Linux 6.12, la racine p28 sur A, le démarrage confirmé par bootguard, les signatures de données, le modem prêt et le processus thermique. Il exige la version `81107.7000.00.08.01.27` dans la réponse à `AT+CGMR`, relevée par [dpusta sur FG360-EAU PCB01](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/docs/FINDINGS.md#6-the-modem). Cette comparaison seule ne prouve pas la compatibilité de l’appareil.
- SIM prête, protocole `telstra`, aucune préférence automatique de bande active ni masque UCI imposé. Ne pas effectuer de réglages simultanés. L’accès aux commandes modem est sérialisé individuellement par les wrappers amont.
- Une IPv4 répondant à ICMP, choisie par l’administrateur sur un serveur autorisé et accessible par le réseau mobile. Elle reçoit les sondes pendant l’essai. Une connexion réussie par le WAN filaire de secours ne suffit pas.
- La construction 612-22 exige `out/telstra-bands`, produit par `./build.sh setup` avec le SDK. La préparation s’arrête si le fichier manque, est vide ou n’est pas exécutable. L’image installe `/usr/libexec/telstra/telstra-bands` et son enveloppe. Le lien `S99telstra-bandsteer` lance le service seulement si `network.wan.band_steer=1`. Le laisser désactivé pendant les essais radio.

Exemples à lire avant toute utilisation. Remplacer la variable par l’adresse autorisée et lancer **une seule** ligne à la fois depuis SSH sur le LAN. Sans adresse définie, le shell refuse l’essai.

```sh
ultra-mobile try rat 3 "${PROBE_IPV4:?}" --confirm
ultra-mobile try lte 3,7 "${PROBE_IPV4:?}" --confirm
```

Les valeurs 3, 15, 19 et 21 correspondent selon l’amont à 4G, 5G seule, 4G avec 5G et 3G avec 4G et 5G. Le mode initial lu par `AT+ERAT?` doit correspondre à UCI (21 par défaut). Le programme utilise `telstra-cli --nw_set_rat`, suivi d’une relecture. Une préférence 5G seule peut couper toute connexion sur un réseau NSA.

Pour LTE, `AT+EPBSEH?` fournit les quatre masques. La sélection restreint les deux mots LTE de 32 bits aux seuls bits déjà actifs selon [le décodage amont](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/openwrt612/files/usr/sbin/telstra-bandsteer). Les autres masques restent identiques, y compris NR. La présence d’un bit ne garantit pas une bande exploitable. Les commandes passent uniquement par [le programme dédié](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/full/at/telstra-bands.c). Le nouveau parcours graphique est décrit ci-dessous. Aucun déverrouillage PIN.

## Onglet Radio et validation à deux étapes

La page **Réseau → UltraWRT → Radio** compose une proposition en mémoire, sans enregistrer de cellule dans le navigateur ni dans le CSV. Les bandes LTE et NR sont sélectionnées ensemble. « Toutes » conserve les bandes du masque lu. « Bande observée » ne conserve que celle signalée pour la technologie choisie si elle existe dans le masque. Il faut conserver au moins une bande par technologie. La cellule se choisit dans un deuxième panneau, par technologie, canal et PCI. Le signal affiché est le RSRP rapporté. Une paire fréquence et PCI peut être réutilisée par plusieurs sites.

La démonstration hors ligne emploie des données fictives. La confirmation affiche un résumé simulé. Sur le firmware, seule la lecture est disponible au démarrage. La vue ne peut demander une action que dans une fenêtre temporaire ouverte par un administrateur sur une console locale. L’administrateur doit être présent et conserver un accès de secours indépendant du lien mobile. Ne jamais ouvrir de fenêtre sur un routeur en service pour une simple consultation.

Pour un essai de laboratoire autorisé, la syntaxe de la console est `ultra-mobile arm bands PROBE_IPV4 --confirm` ou `ultra-mobile arm cell PROBE_IPV4 --confirm`. La sonde est une IPv4 contrôlée par l’administrateur. La fenêtre accepte une proposition unique pendant environ deux minutes. Dans le panneau correspondant, lire le résumé puis confirmer. L’ACL de consultation existante reste limitée à `telstra-cell.status`. Une ACL d’écriture distincte accorde uniquement `ultra-radio.trial` et `ultra-radio.wifi`. Cette dernière règle le Wi-Fi sans fenêtre et ne touche pas au modem. Le serveur vérifie le type, l’identifiant éphémère et la forme des données. La console revalide la cible, la version, la SIM, les protections et la proposition. Le navigateur ne fournit ni hôte, ni chemin, ni commande AT. La fermeture de la page ne met pas fin à un essai. La console conserve la responsabilité de la restauration. Un accusé de dépôt ne confirme pas un changement radio.

### Limites du profil expérimental

- Le décodage NR sur trois mots de 32 bits suit le [relevé MediaTek T750 de dpusta](https://blog.euhe.eu/posts/debugging-5g-gaming-stutter/). Le programme ne peut retirer que des bits déjà présents. Les mots GSM et UMTS sont inchangés. Ni le masque lu ni la présence d’une bande ne prouvent sa disponibilité chez l’opérateur.
- Pour le verrouillage, seuls LTE et NR autonome sont admis, sur la technologie déjà active. La 5G NSA est exclue. Le [manuel Fibocom MBB V2.4, section 9.1.14](https://www.scribd.com/document/975082172/Fibocom-at-Commands-User-Manual-MBB-V2-4) décrit GTCELLLOCK et des limites de la plateforme MTK. Il mentionne la possibilité qu’une réinitialisation soit nécessaire. Le [portage Meteor2](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/docs/FINDINGS.md#6-the-modem) ne confirme pas cette commande sur le canal MIPC de ce micrologiciel. Le binaire spécialisé est séparé du lecteur AT. Ses seuls arguments possibles servent à interroger les capacités et l’état, à demander un verrouillage borné ou à le lever.
- Autoriser un essai de cellule seulement après qualification séparée sur appareil de laboratoire. Réponse absente, format non reconnu, plage refusée, cellule non observée ou verrouillage initial actif entraînent un refus. Après demande, l’outil vérifie le réglage relu et la première cellule signalée en fin d’essai, puis tente de lever le verrou. Le rang dans ECELL ne prouve ni la desserte effective ni la persistance. Une réponse positive ne garantit pas un effet immédiat. Aucun redémarrage, aucune sauvegarde UCI et aucune opération sur la SIM. Un réglage peut persister malgré la tentative de retour.
- Aucun essai de ce profil sur matériel physique. Ne pas prévoir d’application permanente sur la base des tests simulés. En cas d’erreur, vérifier l’état sur la console avant de poursuivre. Un échec de restauration bloque toute nouvelle tentative.

### Retour à l’état initial

L’essai sauvegarde le paramètre en mémoire et arme une tentative de restauration avant la commande, même si celle-ci expire sans réponse. Il contrôle ensuite le lien jusqu’à 12 fois, avec 5 secondes d’attente entre contrôles. Trois échecs consécutifs, une erreur, un signal HUP/INT/TERM/PIPE reçu par le shell ou la fin de l’essai déclenchent le retour au réglage initial. Les commandes modem utilisent un délai externe de 20 secondes avec 3 secondes de grâce. Les attentes et vérifications s’ajoutent aux 60 secondes nominales. La liaison peut aussi être relancée par netifd pendant l’essai.

- `radio=restored` indique que la relecture correspond après au plus deux tentatives. Le réglage initial peut déjà contenir des restrictions. Cette restauration ne force pas toutes les bandes et ne confirme pas à elle seule un transfert de données.
- `link=unverified` signale une sonde en échec. Après restauration radio et seulement si le noyau confirme une panne sur le même contexte, le programme demande un arrêt puis une remontée ciblés du WAN via ubus. Il relit le périphérique réel et vérifie la sonde. `link=recovered` conserve le résultat initial de l’essai. Le code 3 indique que le retour de la liaison reste à vérifier.
- `radio=restore_failed` (code 4) bloque de nouveaux essais par un verrou en RAM et journalise uniquement un avertissement fixe. Inspecter localement et suivre [la procédure de récupération](Recovery.md) avant toute nouvelle tentative. Ne pas contourner les protections.
- Un arrêt brutal, un SIGKILL, un changement concurrent, une erreur MIPC ou une corruption des données protégées peuvent empêcher le retour. La persistance effective du micrologiciel radio doit être vérifiée sur matériel. L’outil n’écrit ni UCI ni les partitions. Le mécanisme ne couvre pas les modifications manuelles réalisées en dehors de cette commande.

## Reproduire les tests

```sh
python3 -I -B integration/mobile/test_mobile.py ../telstra-5g-modem-2
```

Utiliser la révision épinglée. Le test copie et corrige deux fichiers amont dans un dossier temporaire. Sans argument, les tests nécessitant ces fichiers sont ignorés. La variable facultative `ULTRA_TEST_SH` désigne un interpréteur compatible, par exemple un lien `ash` vers BusyBox. Les essais remplacent les exécutables modem, sondes et états système. Ils ne valident ni les binaires propriétaires ni les délais réels de netifd. Pour la qualification, répéter sur A la détection sans SIM puis avec SIM, la perte d’enregistrement, la récupération, la perte de la sonde choisie, la restauration du mode et du masque puis le retour des services IPv4 et IPv6. Ne conserver que des comptes rendus expurgés.

## Comparer quelques combinaisons en console

Sur A, garder une liaison Ethernet LAN directe et une session SSH interactive. Lancer `ultra-mobile guide IP_DE_SONDE` en remplaçant le dernier argument par une adresse IPv4 de confiance répondant aux pings sur le réseau mobile. La sonde verra l’adresse de sortie de la connexion. Ne pas utiliser un lien d’administration dépendant de la 5G.

1. Saisir deux listes en ordre croissant, LTE puis NR, par exemple `3,7:78` uniquement si ces bandes sont disponibles dans le masque initial. Une ligne vide termine le guide.
2. Taper `TRY` pour cet essai. Le modem peut se déconnecter. Le guide réutilise le chemin temporaire de `try bands`, vérifie la sonde avant toute modification et refuse notamment un masque imposé ou le pilotage automatique actif.
3. Comparer `probe_replies` sur douze essais espacés de cinq secondes. Trois échecs successifs interrompent la mesure. Attendre `radio=restored` et le retour de la sonde. Tout échec interrompt la série, limitée à six essais. En cas de `restore_failed`, contrôler le modem en local avant de reprendre.

Le guide ne conserve aucun réglage. Le nombre de réponses mesure la joignabilité vers cette destination. Il ne permet pas de déduire le débit, la cellule réellement choisie ni la meilleure bande. Un arrêt brutal ou une coupure de courant peut empêcher la restauration. Validation par simulations uniquement.

## Antennes

Le service `telstra-antenna` suit l’interrupteur physique via `telstra-gpio follow`. L’interface indique la position connue, sans forcer la sortie. [L’auteur du portage](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/docs/FINDINGS.md#L216-L217) rapporte environ 5 dB de RSRP en plus en revenant aux antennes internes sur son exemplaire. Comparer à emplacement et cellule constants. Le résultat dépend notamment du câble et de l’antenne externe.
