# Validation sur un AW1000 Ultra

Aucune de ces étapes ne doit être automatisée au démarrage du routeur. Exécuter les contrôles hors matériel d’abord. Un résultat manquant reste « non mesuré ». Les essais de la branche ne remplacent pas ceux d’un exemplaire physique.

## 1. Tests sans appareil

Sur une copie propre sous Linux, préparer le portage épinglé et les outils selon [Build](Build.md). Garder les sorties et environnements virtuels hors du dépôt.

```sh
node tests/publication.cjs
python3 -IB tests/suite.py ../port
python3 -IB tests/build/test_release.py
bash tools/release/build.sh check ../port
bash tools/release/build.sh probe ../port
python3 -IB tools/dashboard-demo.py ../simulation.html
```

Pour tester le shell et awk AArch64, installer QEMU utilisateur et extraire un BusyBox statique ARM64 vérifié. Utiliser des chemins absolus simples. Le premier argument est le dossier du portage. Le [test distinct sur image fictive](Security.md) demande Docker.

```sh
sh tests/qemu-user.sh ../port /chemin/vers/arm64/usr/bin/busybox
```

Exécuter également les tests [LuCI](Dashboard.md), [bureau](Installation.md) et [boucle locale](Performance.md). Ouvrir la simulation HTML sans Internet. Elle n’interroge jamais le routeur. L’émulation utilisateur conserve le noyau de l’hôte et emploie des doublures pour des commandes et périphériques. Le montage, les IRQ, la régulation, les délais radio et le comportement du chargeur ne sont pas émulés.

### Contrôles sur Mac Apple Silicon

Avec Python 3.13, Node et OpenSSL 3 dans le PATH, exécuter la suite hors matériel et les tests de distribution ci-dessus. Vérifier aussi `/bin/bash -n integration/slotA-ipv6-trial.sh` avec le Bash système. Le test de stockage doit refuser un fichier de boucle qui vise A. Les compteurs CPU sont fictifs, y compris le cas où ils manquent. Quand `timeout` est absent, le test mobile utilise une doublure sous le délai maximal du processus Python. Le scénario Docker reste distinct.

Suivre la [construction native](../macos/BUILD.md) dans une copie jetable. Vérifier le code de retour de l’autotest de l’archive extraite et les tests Qt. En cas d’échec, écarter l’archive et conserver la révision précédente. Aucun essai sur le routeur ne fait partie de cette procédure.

## 2. Fiche privée par appareil et par essai

Consigner la révision de la carte, les versions radio, Linux et OpenWrt, le commit des sources et les empreintes des images. Identifier les essais par un numéro neutre. Conserver séparément les données brutes et toute information personnelle. Ne publier que les résultats agrégés après relecture. Consigner le statut de chaque étape, sa durée, la cause des échecs et le résultat du retour arrière.

| Phase | Preuves à recueillir | Motifs d’arrêt |
|---|---|---|
| Avant toute écriture | Vérification visuelle du modèle Ultra, accès local épinglé, compatibilité Meteor2 et MT6890, géométrie et position B, sauvegarde relue, alimentation stable, moyen de secours identifié. | Variante inconnue, doublon d’adresse, empreinte différente, B non identifié, données manquantes ou absence de solution de secours acceptable. |
| Simulation connectée, uniquement après accord | Comparer état de démarrage et empreintes avant et après. Comprendre l’exposition de l’image privée à B dans [Installation](Installation.md). | Transfert incomplet, image modifiée, racine ambiguë ou partition A occupée. |
| Premier démarrage de A déjà autorisé | SIM absente et WAN débranché. Après 90 à 120 s, vérifier depuis Ethernet la clé A, p28, le noyau exact, le DTB, les modules et leurs versions, les témoins bootguard et telstra, le taint nul et les sondes. Contrôler p39 à p41 en lecture seule. | Redémarrage répété, alerte FORTIFY, échec de santé, écriture B ou dérive du contenu immuable. Ne pas engager A. |
| Administration | Vérifier reconnexion par clé LAN, absence de Telnet et API vendeur, restrictions d’écoute, règles WAN IPv4 et IPv6, authentification LuCI, expiration de session, refus anonyme et permissions. Contrôler les deux interfaces WAN sur réseau isolé maîtrisé. | Accès d’administration non autorisé, réseau ouvert inattendu ou fuite de données. Conserver l’isolement. |
| Vue locale | Ouvrir Réseau → UltraWRT. Vérifier états indisponibles, rafraîchissement, suspension, FR/EN, clavier et téléphone. Comparer une série aux compteurs locaux et aux mesures radio de référence. Mesurer le coût CPU et la contention AT avec et sans page active. | Valeurs inventées, sessions perdues, canal AT bloqué ou données personnelles exposées. |
| Retour volontaire | Sur appareil de laboratoire seulement, faire examiner et approuver séparément le scénario [Recovery](Recovery.md). Contrôler la clé B et /rom sur p41. | Un résultat ambigu ne permet pas de conclure au secours automatique. Ne jamais provoquer de panne électrique pour ce test. |

## 3. Après stabilisation du démarrage

Sur une image de développement qui inclut ces outils, lancer [ultra-selftest](Selftest.md) sur A après deux minutes. Contrôler les [emplacements](Slots.md) par rapport à la sauvegarde du même boîtier. Interrompre les essais si la protection de B est inconnue. Relire uniquement le JSON avant un éventuel partage. Garder les journaux bruts et empreintes privés.

1. **Réseau mobile** — hors tension, insérer une SIM de test dont le forfait et l’itinérance sont maîtrisés. Comparer les états absent, verrouillé et prêt sans essai de code. Vérifier APN, routes et résolutions IPv4 puis IPv6, accès LAN, changement de réseau et reprise après une déconnexion contrôlée. Ne jamais déduire le transit IPv6 de la seule présence d’une adresse. Confirmer les unités de signal, LTE, NSA, SA et agrégations avec des observations indépendantes. Si une technologie n’est pas disponible, le noter.
2. **Retour des réglages** — conserver le LAN et une deuxième session. Sur le firmware exact admissible, suivre [Mobile](Mobile.md) pour un seul essai temporaire. Vérifier l’état antérieur et le transit avant, pendant puis après expiration. Ne pas cumuler avec un essai [RPS](Network.md). Suspendre les essais au premier retour non confirmé.
3. **Mesures** — utiliser [Performance](Performance.md). Conserver le profil standard et désactiver les actualisations automatiques. Commencer par les pauses 0, 5, 30 et 120 s. Mesurer séparément connexion froide et réutilisation. Avant les charges, accepter le volume de données. Conserver les erreurs et relever CPU, température et débits. Un p99 sur moins de 100 succès n’est pas publié.
4. **Wi-Fi et Ethernet** — appliquer le pays réel, CH en Suisse. Régler les clés avant d’activer les radios. Contrôler WPA2, WPA3, transition et séparation IPv4/IPv6 avec deux clients de test. Vérifier limite de largeur, CAC, NSS et canaux autorisés avant toute comparaison HE80/HE160. Relever négociation et erreurs des deux extrémités du port 2,5 G. Consigner les capacités non testables.
5. **Endurance** — sur une installation déjà validée, suivre localement sur 24 h les déconnexions, la charge, les températures, la mémoire disponible et l’espace libre. Comparer avec et sans tableau de bord. Vérifier le redémarrage normal et la persistance des choix explicitement enregistrés. Aucune extension ne doit démarrer une collecte externe à l’insu du propriétaire.

[Historique sur appareil](Essais.md) · [Critères de publication](Roadmap.md) · [Signalement confidentiel](../SECURITY.md)

## Shield

À effectuer sur la partition A de Meteor2 avec une connexion Ethernet directe et une session SSH de secours. Relever les résultats sur une fiche privée. Les essais suivants restent à réaliser.

1. Avant activation, contrôler DNS local, DNS public, DHCP, IPv6 et mémoire libre. Vérifier que Shield n’a téléchargé aucune liste. Retirer tout résolveur concurrent pour cet essai.
2. Depuis LuCI, choisir Standard et ajouter `example.org` au blocage avec `www.example.org` comme exception. Vérifier au préalable que les deux noms existent. Depuis un client qui interroge explicitement le routeur, comparer A et AAAA pour les deux noms. Attendre NXDOMAIN pour le premier, la résolution normale pour le second. Revérifier un nom local et un autre site public.
3. Pour les trois profils, relever le délai du redémarrage DNS, les échecs transitoires, la mémoire libre, la charge CPU, la taille de /tmp et le volume téléchargé. Tester une actualisation hors connexion puis le retour du réseau. Vérifier que les anciennes règles continuent de répondre. Retirer les règles de test.
4. Activer l’historique avec des noms de test. Vérifier les agrégats et leur effacement, puis la reprise après 15 minutes de pause. Contrôler après redémarrage que l’historique est vide, que le profil actif recharge ses règles et que le retour à une configuration désactivée persiste. Contrôler les permissions et les montages procd si une étape échoue.
5. Pour [AdGuard Home](AdGuard.md), vérifier séparément les sockets, le tunnel SSH, le fournisseur DNS chiffré et les listes. Simuler l’arrêt du service local, observer la reprise du DNS classique et vérifier la désactivation permanente avant retrait. Une panne du fournisseur amont requiert un contrôle manuel.
