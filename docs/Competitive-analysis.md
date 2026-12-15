# AW1000 Ultra · comparaison technique

Cible unique **Arcadyan AW1000 Ultra, Telstra 5G Modem 2 / Meteor2, MediaTek MT6890 / T750, Fibocom FG360-EAU**. L’AW1000 Qualcomm, les builds NSS et leurs performances ne sont pas comparables.

## Périmètre et méthode

L’audit part de [Niceprono/UltraWRT à 046705d](https://github.com/Niceprono/UltraWRT/tree/046705dc7473046f0de8e3931ef593961f8b7de5). Il couvre les documents et anciens relevés, les scripts de préparation et de déploiement, les applications de bureau, le portage, le noyau préparé, le service rpcd, le menu et l’ACL. Les statuts ci-dessous portent sur la branche de travail. Les [essais matériels](Essais.md) concernent un exemplaire, dont un essai du dashboard sans SIM. Les commandes radio restent évaluées avec des données de test. L’affichage d’une commande ne garantit ni sa prise en charge ni son effet.

La base [dpusta 0138e998ad8baaece079ea65aef85bb8138628c6](https://github.com/dpusta/telstra-5g-modem-2/tree/0138e998ad8baaece079ea65aef85bb8138628c6) intègre [f37fdd7](https://github.com/dpusta/telstra-5g-modem-2/commit/f37fdd7ded48a3ce4028f1203c90f74f6c124cc2). La [révision suivante observée](https://github.com/dpusta/telstra-5g-modem-2/commit/8aea8f6e2eb7a0ee9609524b3dff2f616b863b5d) accepte plusieurs empreintes de composants vendeur dans la préparation et les essais RAM. Elle ne change ni CCMNI ni GRO. Conserver le verrou actuel en attendant une vérification des variantes.

Pour BYTE by Ace, consultation publique de la [présentation](https://aw1000ultra.cv/), des [captures](https://aw1000ultra.cv/#screens), de la [procédure](https://aw1000ultra.cv/#install), du [journal](https://aw1000ultra.cv/#changelog), de la [FAQ](https://aw1000ultra.cv/#faq) et du [secours](https://aw1000ultra.cv/#recovery). Le relevé portait sur la page indiquant « profile27locked » du 15 décembre 2026 et la bêta du 14 décembre. Les captures montrent notamment la page d’accueil, le choix des bandes et modes, deux radios, des tendances radio et des volumes journaliers. Aucun achat, accès privé, essai comparatif physique ou contrôle de leurs binaires. Toute mention d’une capacité de BYTE dans cette étude est une **revendication concurrente non vérifiée**. Une absence de preuve publique ne signifie pas que la fonction manque.

## Matrice des capacités et du niveau de preuve

| Sujet | UltraWRT | Périmètre et écart avec BYTE |
|---|---|---|
| Démarrage du socle 6.12.122 sur A et retour volontaire sur B | Implémenté et testé sur matériel | Historique seulement. OpenWrt 25.12.6 ici. BYTE affiche SNAPSHOT et 6.12.118. La version du noyau ne classe pas la sécurité globale. |
| Détection des deux MT7915, sondes, commandes de lecture AT | Implémenté et testé sur matériel | Ancien essai, radios désactivées et sans SIM. Ni couverture ni débit établis. |
| Livraison de la liste GRO côté CCMNI | Implémenté et testé hors matériel | Deux sites déjà modifiés en amont. Objets compilés et extraits testés. [Analyse](CCMNI.md) et variante réversible sans seuil global imposé. |
| Suppression des délais de plusieurs secondes annoncée par BYTE | Revendication concurrente non vérifiée | Le site rapporte trois connexions et cinq réutilisations avant correction. Aucun p95 ou p99 fiable sur ces effectifs. [Protocole](Performance.md) séparant DNS, TCP, TLS et charge. |
| Masques IRQ 2 et réception 6, absence de contention annoncée | Revendication concurrente non vérifiée | Affinités effectives et CPU en ligne à inspecter. Aucun masque IRQ imposé. |
| Diagnostic, cinq profils et restauration RPS | Implémenté et testé hors matériel | Lectures simulées et essais temporaires sur interface détectée. Impact sur le trafic à mesurer. |
| Suivi SIM, opérateur, mesures LTE/NR, agrégation | Partiellement implémenté | État SIM et affichage selon réponses disponibles. Les bandes secondaires et unités restent à confirmer. Pas d’identifiants de cellule persistés. |
| APN, reconnexion et double pile | Partiellement implémenté | APN manuel validé, surveillance passive et IPv6 dynamique. Pas de base opérateur automatique, session IPv4 requise. |
| Modes et bandes LTE | Implémenté et testé hors matériel | Essais SSH temporaires sur version documentée avec restauration simulée. BYTE montre un sélecteur graphique. |
| Masques 4G/5G et verrouillage par canal et PCI | Expérimental | Sélection graphique et essais avec doubles. Commande de verrouillage à valider sur le modem, NSA exclue. Aucun déverrouillage PIN. |
| HE160 et DFS | Implémenté mais non validé | Chemin dans mt7915e sous conditions. Le canal annoncé par BYTE ne vaut pas autorisation en Suisse. [Matrice radio](Network.md). |
| Wi-Fi chiffré, VLAN, Ethernet 2,5 Gbit/s | Partiellement implémenté | Socle LuCI/DSA, port WAN séparé. Association sécurisée, séparation et négociation à mesurer. |
| Passthrough IP cellulaire, assistant invité, band steering Wi-Fi | Absent | Aucune promesse de pont transparent sur un lien IP brut. |
| Dashboard bilingue, comparaison d’emplacements, CSV | Validation partielle sur appareil | Navigation et suivi vérifiés sans SIM. Placement et CSV évalués avec données simulées. BYTE met en avant Vantage et ses courbes. Vue UltraWRT indépendante, moyennes et dispersion locales. |
| Suivi des volumes journaliers et mensuels | Partiellement implémenté | Différences de compteurs pendant la session, sans comptabilité permanente ou par appareil. |
| Durcissement et installation avec contrôles A/B | Validation partielle sur appareil | A démarré automatiquement et B intact après redémarrage. Installateurs graphiques à qualifier. Aucun essai de panne de démarrage sur ce lot. |
| Signatures, sources et kit noyau | Partiellement implémenté | Vérificateur hors ligne et CI dédiée. Aucun canal public signé validé. BYTE annonce des artefacts signés. |
| Extensions OpenWrt | Partiellement implémenté | Huit entrées, trois transactions autorisées sous conditions, gestion par SSH. |
| Licence commerciale par appareil, validation Telegram | Non pertinent pour UltraWRT | Le site indique 10 USD et une approbation. UltraWRT reste gratuit, GPLv2, sans activation ni compte obligatoire. |

## Sources publiques complémentaires

- Le dépôt [6.12-t750](https://github.com/Ace1337z/6.12-t750) décrit aussi une base 25.12.6 et un repli 4.19. Cela ne démontre pas la correspondance entre son arbre et le produit commercial. Recouper chaque modification avec le portage de dpusta.
- Les descriptions [aw1000-ultra-unbrick](https://github.com/Ace1337z/aw1000-ultra-unbrick) et [bslot](https://github.com/Ace1337z/bslot) concernent le démarrage et le secours. Aucun script de ces dépôts n’est intégré. [luci-app-byte](https://github.com/Ace1337z/luci-app-byte) concerne une pile DNS distincte.
- [AW1000_BYTE](https://github.com/Ace1337z/AW1000_BYTE) et [AW1000_BYTE_NSS](https://github.com/Ace1337z/AW1000_BYTE_NSS) sont hors périmètre. [Vantage](https://github.com/anothaDev/luci-theme-vantage) a servi de référence fonctionnelle. Aucun thème, visuel ou fichier du concurrent n’est livré.

Une comparaison de performances publiable exige le même appareil, la même cellule et un même protocole, des données brutes anonymisées, des erreurs incluses et un échantillon suffisant. Aucune supériorité n’est établie.
