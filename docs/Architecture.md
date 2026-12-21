# Architecture UltraWRT

## Du dépôt au routeur

UltraWRT est une couche d’intégration versionnée pour Meteor2. Le portage MediaTek, OpenWrt et Linux se construisent séparément. Les images finales dépendent des données propres à chaque appareil.

| Étape | Entrées et sortie | Frontière de confiance |
|---|---|---|
| Préparation | [references.json](../integration/references.json) fixe dpusta, la cible OpenWrt, ses deux archives et treize fichiers amont. [preparer.py](../integration/preparer.py) produit `interface-fr.patch` et une sélection locale. | Une empreinte modifiée arrête la préparation. Le nom historique du patch couvre maintenant LuCI, rpcd, netifd, la surveillance et les deux commandes SSH. |
| Linux | Archive 6.12.122 vérifiée, overlay du portage, correctif UltraWRT, profil openwrt, configuration, DTB et trois modules signés. | Le [kit](Build.md) exclut toute donnée de l’appareil. Les applications reconstruites compilent 6.12.122 par défaut et acceptent un kit authentifié de même version. |
| Assemblage local | Sauvegarde personnelle et outils amont → image intermédiaire → OpenWrt 25.12.7, composants modem, mt76, calibration en RAM et correctif d’intégration → racine durcie et démarrage A. | Les binaires radio propriétaires et clés restent privés. Vérifier séparément provenance et droits. Le contrôle de l’arbre Git ne couvre pas ces entrées. |
| Essai | [Applications](Installation.md) ou [script d’essai](../integration/slotA-ipv6-trial.sh), Ethernet local et SSH épinglé. | p26 et p28 reçoivent les images. La sélection de démarrage utilise huit octets de p1. B, signatures et partitions propres au boîtier sont préservés. |
| Exploitation | Dropbear LAN → tunnel local → uhttpd → LuCI → rpcd → `telstra-cell.status`. | Session native, ACL de lecture, sorties filtrées. Les pages LuCI classiques avec leurs propres droits restent accessibles. |

## Données et commandes

- **Radio** — netifd utilise le protocole telstra et les wrappers du portage. Le [moniteur](Mobile.md) suit le modem et le lien sans destination externe par défaut. Le diagnostic se limite aux réponses reconnues. L’essai radio se fait sur la console locale SSH, séparé du RPC. Une sauvegarde RAM du réglage et des vérifications de liaison bornent l’essai.
- **Paquets** — DPMAIF → thread de réception → CCCI → CCMNI → GRO pour le TCP éligible → pile IP → pare-feu et routage → LAN ou Wi-Fi. Le [drainage](CCMNI.md) est distinct de la répartition [RPS](Network.md). Le diagnostic de profil est envoyé depuis le poste, sans service supplémentaire.
- **Interface** — [LuCI](Dashboard.md) charge la vue locale depuis Réseau → UltraWRT. Les données de session restent en mémoire. Le navigateur mémorise les préférences et les emplacements enregistrés. Aucune bibliothèque distante. L’atelier et la console de démonstration restent indépendants du routeur.
- **Extensions** — [ultra-extensions](Extensions.md) délègue au gestionnaire APK. Les changements de services et de dépendances sont privilégiés. Le catalogue ne modifie jamais les dépôts.
- **Validation** — [tests/suite.py](../tests/suite.py) reconstruit une copie temporaire des sources sélectionnées, applique et inverse le diff, vérifie le refus d’une dérive et exécute les suites. Les [essais matériels](Hardware-validation.md) et les [mesures](Performance.md) sont des étapes séparées.

## Limites de confiance

Une clé SSH épinglée protège la liaison avec le système identifié. Elle ne garantit pas la sincérité des rapports du système vendeur ni des binaires modem. B demeure un environnement non audité. L’administration locale exige encore des compétences SSH. Lire [Sécurité](Security.md) et [Récupération](Recovery.md) avant toute simulation connectée.
