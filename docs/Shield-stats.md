# UltraWRT Shield · statistiques DNS facultatives

L’historique de Shield est désactivé par défaut. Il concerne le filtrage local assuré par dnsmasq. AdGuard Home dispose de ses propres réglages de confidentialité et de ses propres compteurs.

## Interprétation

- Le compteur total cumule les réponses de blocage observées depuis la dernière remise à zéro. Une même page peut déclencher plusieurs requêtes, notamment en IPv4 et en IPv6. Le compteur ne permet donc pas de déduire le nombre de publicités affichées ou évitées.
- Les graphiques couvrent 24 créneaux horaires et 30 jours en UTC, du plus ancien au plus récent, créneau en cours inclus. Le collecteur utilise l’heure du routeur lors du relevé. Un changement d’heure système peut décaler un relevé. Les créneaux sans événement observé restent à zéro. Avant la première collecte, la valeur est indisponible.
- Le classement rassemble les dix règles de blocage ayant reçu le plus de réponses correspondantes depuis la remise à zéro. Chaque sous-domaine est regroupé sous la règle la plus précise. Au-delà de 2 048 règles distinctes touchées, le collecteur cesse de conserver leurs noms et masque le classement jusqu’à sa réinitialisation. Les compteurs restent actifs.
- Les applications qui utilisent leur propre résolveur, y compris via DNS chiffré, peuvent échapper au filtrage et au comptage.

## Confidentialité et limites

Avec l’option active, dnsmasq écrit temporairement **toutes les requêtes**, y compris les noms autorisés et les adresses clientes, dans un journal privé en RAM. Un administrateur du routeur peut donc y accéder. La journalisation habituelle de dnsmasq change de destination pendant l’activation. Ne pas activer l’option si cette collecte est indésirable.

Le service consulte les 512 derniers Kio de ce journal et le tronque à chaque collecte, normalement toutes les dix secondes. Cette limite protège la lecture. La taille du fichier entre deux collectes dépend du trafic et de la durée des opérations en cours, notamment les mises à jour de listes. Un arrêt inattendu du collecteur peut prolonger la conservation du journal. Surveiller l’espace en RAM lors des essais. Une charge élevée, une écriture au moment de la troncature ou une ligne incomplète peuvent entraîner un sous-comptage.

Le [collecteur](../integration/shield/ultra-shield-stats) accepte seulement les réponses locales `config … is NXDOMAIN` de dnsmasq en mode `log-queries=extra`, dédupliquées par processus et numéro de requête dans le relevé. Il les compare aux règles de Shield actives lors de la collecte et respecte les exceptions. Les requêtes sans réponse correspondante et les erreurs reçues des résolveurs amont sont ignorées. Aucun identifiant de client ou détail des requêtes n’est conservé dans les agrégats ni fourni à LuCI. Les noms des règles classées peuvent néanmoins révéler des habitudes de navigation.

Effacer l’historique purge les agrégats et tronque le journal. Tant que l’option reste active, de nouvelles observations peuvent commencer immédiatement. Pour interrompre la collecte, désactiver l’historique. Le redémarrage efface les données en RAM.

## Contrôles hors matériel

Depuis la racine du dépôt, exécuter `python3 -IB tests/test_shield_stats.py -v`. Pour inclure l’essai sur boucle locale, définir `UW_DNSMASQ` avec le chemin absolu de dnsmasq 2.92. Pour exécuter le collecteur avec BusyBox, définir aussi `UW_BUSYBOX` avec le chemin absolu du binaire. Les tests utilisent des dossiers temporaires. L’essai réseau interroge uniquement 127.0.0.1 sur un port éphémère sans serveur amont.

Sur Meteor2, vérifier séparément les droits du dossier de journalisation dans la cage procd, les mesures CPU et RAM sous charge, l’effacement, le retour au DNS habituel et le comportement en cas d’arrêt du service.
