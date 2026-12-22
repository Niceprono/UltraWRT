# UltraWRT Desktop · Alpha 3

**Sources actuelles.** La compilation locale et le kit vérifié ciblent Linux 6.12.122 et OpenWrt 25.12.7. Un ancien lot 6.12.118 peut servir à identifier la version déjà installée lors d’une migration. Les anciennes applications distribuées gardent leur comportement initial. Voir [l’avis de sécurité](../SECURITY.md).

**Dossiers de la bêta 6.** Desktop exige le champ `openwrt` égal à `25.12.7` dans le manifeste de la cible. Si le champ manque, reconstruire les images avec cette version de Desktop, même pour une image 25.12.7 créée avant ce contrôle. Conserver le dossier de l’installation actuelle pour la migration et le secours. Ne jamais modifier son manifeste. Pour une mise à jour privée, reconstruire puis signer le nouveau lot avec les outils à jour. Les anciens lots signés ne contiennent pas ce champ.

**AW1000 Ultra Meteor2 uniquement.** Le nouvel assistant est accessible dans **06 · Assistant A/B**. Le mode **Vérifier hors ligne** examine les fichiers sans connexion au modem. L’installation et l’armement sont de vraies commandes d’écriture. Leur comportement a été testé avec un modem simulé. Le [test matériel du dashboard 4e984ffc](Essais.md#dashboard-4e984ffc) a suivi une procédure manuelle distincte.

## Trois parcours

| Parcours | Préparation | Action et résultat attendu |
|---|---|---|
| Installation depuis B | Connexion Ethernet directe isolée, empreinte SSH de B vérifiée indépendamment, sauvegarde Desktop complète et deux images privées prêtes. | Après consentement, **Installer sur A** enchaîne les vérifications, le transfert d’essai en RAM, la relecture des écritures, un démarrage et la validation. |
| Mise à jour depuis A | Installation Desktop active et saine, dossier privé correspondant, mot de passe de B, dossier de réception privé et clé publique Ed25519 du signataire obtenue séparément. Au moins 20 Gio libres. | **Armer pour 15 min** surveille le dossier toutes les cinq secondes. Le premier fichier de signature déclenche une seule tentative. Une signature incorrecte désarme la session. |
| Téléchargement GitHub | Dossier actif, réception privée, dépôt privé, accès en lecture, clé publique de signature et clé AES. | Récupère et vérifie un seul lot. Aucun accès au modem. |

Une installation en un clic suppose une préparation terminée. L’assistant ne fabrique pas les images à la place de l’étape **Images**. Le dossier doit contenir les 55 copies avec leur manifeste, les images et `images.json`, la référence de clé hôte et la paire administrative au format Desktop. La clé administrative générée par Desktop est stockée sans phrase secrète. Utiliser un volume privé chiffré, hors synchronisation. Un lot manuel avec une clé chiffrée séparée ne correspond pas à ce format.

L’installation se fait depuis un lot local. GitHub peut alimenter ce dossier sur demande. Aucun téléchargement de firmware public, service permanent ou lancement au démarrage du Mac. Un dossier armé contenant déjà une signature est traité immédiatement. Le délai limite l’attente de la signature. Une opération engagée peut durer plus longtemps. Quitter la page, changer de langue, de dossier ou de connexion, ou choisir **Désarmer** annule l’attente. L’application ne conserve pas le mot de passe de B sur disque.

## Télécharger depuis GitHub sans installer

**06 · Assistant A/B → GitHub · Téléchargement automatique** fonctionne sans connexion au modem. La surveillance commence uniquement sur demande. Elle cherche la prochaine séquence dès le lancement, puis environ chaque minute pendant 15 minutes si le tag est absent. Un téléchargement déjà lancé dispose de son propre délai de 15 minutes, avec un délai réseau de 15 secondes par opération bloquante. Aucun lancement automatique à l’ouverture du logiciel.

1. Choisir en haut le dossier Desktop de A et en dessous un dossier de réception **distinct et privé**, sur un volume local chiffré hors synchronisation. Prévoir 1 Gio libre pour le téléchargement. Sous macOS ou Linux utiliser des dossiers de mode 700 et une clé AES de mode 600. Sous Windows limiter les droits du volume et des dossiers à son compte.
2. Sélectionner la clé **publique** SSH Ed25519 du signataire vérifiée par un canal indépendant et la clé AES de 32 octets obtenue séparément. Les garder hors du dossier de réception. Ne jamais choisir une clé fournie par le paquet lui-même.
3. Saisir le dépôt privé dédié à cet appareil au format `compte/nom` et un jeton GitHub à durée limitée, réservé à ce dépôt avec **Contents en lecture seule**. Le client ne contrôle pas les permissions supplémentaires du jeton. Il ne l’enregistre pas dans les préférences. Aucune clé AES ou SSH ne part vers GitHub. La requête indique le dépôt et le numéro de séquence attendu.
4. Choisir **Surveiller GitHub pendant 15 min**. Pour interrompre, utiliser **Arrêter la surveillance** entre les tentatives ou **Arrêter** pendant un transfert. Quitter la page annule l’attente. Un échec de signature, de téléchargement ou de déchiffrement arrête la session. Une réponse 404 sur le tag peut aussi indiquer des droits insuffisants.
5. Après validation, le dossier `ultrawrt-a-N` est sélectionné dans le parcours local, **sans armement ni accès SSH**. Utiliser **Vérifier hors ligne** pour contrôler aussi la sauvegarde locale. Le bouton d’armement reste indépendant. Un paquet déjà présent déclenche immédiatement l’opération si elle est autorisée.

Le client utilise la [recherche GitHub par tag](https://docs.github.com/en/rest/releases/releases#get-a-release-by-tag-name) et le [téléchargement des fichiers de version](https://docs.github.com/en/rest/releases/assets#get-a-release-asset). Il accepte une réponse directe ou une redirection HTTPS vers un hôte de distribution GitHub autorisé, sans transmettre le jeton à cet hôte. Il refuse les dépôts publics, les brouillons, les préversions et les sauts de séquence. Le dépôt public du projet et les exécutables Alpha 2 ne constituent pas une source de firmware.

## Préparer le canal privé

Réserver un dépôt privé à chaque appareil et contrôler les droits de diffusion des images. Le signataire doit connaître le dossier actif exact et créer le nouveau lot pour ce même appareil. Cette étape exige les mêmes prérequis que la signature locale ci-dessous. Elle ne doit pas être exécutée sur un service CI public. Créer une clé AES aléatoire distincte des clés SSH, une seule fois, dans un répertoire privé extérieur aux sources et aux lots. Exemple pour macOS et Linux depuis la racine des sources, en adaptant les chemins.

```sh
umask 077
python3 -c 'import os, sys; open(sys.argv[1], "xb").write(os.urandom(32))' /chemin/prive/canal.key
python3 -B -m desktop.sign_update DOSSIER_ACTUEL NOUVEAU_LOT /chemin/prive/export CLE_SIGNATURE \
  --github compte/depot-prive --aes /chemin/prive/canal.key
```

Le dossier `export` doit être nouveau et extérieur aux lots. Le programme demande la phrase secrète de signature, prépare les trois fichiers et affiche le tag attendu, par exemple `ultrawrt-a-1` pour une installation sans compteur. Il ne publie rien. Pour un futur essai autorisé, joindre uniquement `ultrawrt-a.json`, `ultrawrt-a.sig` et `ultrawrt-a.bin` à une version publiée de ce tag dans le dépôt privé prévu. Ne jamais y déposer de clé, d’image brute, de sauvegarde ou de dossier de réception. Le dépôt et le tag font partie des données signées.

Le premier contrôle Ed25519 porte sur un manifeste canonique qui fixe la cible Meteor2, le slot A, la séquence, les tailles et l’empreinte SHA-256 du fichier chiffré. Le client limite les octets reçus et vérifie cette empreinte avant déchiffrement AES-256-GCM. Il extrait sept fichiers prédéfinis dans un dossier temporaire privé puis vérifie la signature interne et le lien avec l’installation active avant renommage. Il ne remplace pas un lot existant. Une fermeture brutale peut laisser des résidus privés dans un dossier temporaire. Le moteur A/B vérifie à nouveau le lot et l’état du modem avant toute écriture.

## Déroulement et échecs

1. L’assistant vérifie le modèle, les images, l’identité attendue, la sauvegarde et les empreintes. Pour une mise à jour, le paquet signé doit viser la version active exacte, la même clé administrative et le système A. La séquence doit progresser d’une unité. Le noyau ne doit pas régresser.
2. L’opération de mise à jour passe temporairement par le système vendeur B. Ses anciens services peuvent redevenir accessibles. Un réseau Ethernet isolé et une alimentation stable sont indispensables. La reconnexion suppose que le modem conserve son adresse IPv6 locale et son interface. Si l’accès à B échoue, aucune réécriture automatique supplémentaire n’est lancée.
3. Depuis B, la mise à jour crée une sauvegarde de 55 fichiers dans `alpha3-update/next` sous le dossier actuel. Les données de la partie modifiable de A sont sauvegardées. Elles ne sont pas migrées automatiquement. Les images privées, y compris la clé hôte, transitent par la RAM du système vendeur.
4. Seuls p26 et p28 peuvent recevoir les images. Le sélecteur p1 commande le passage entre systèmes. L’outil vérifie l’inactivité de A et les références du secours. Sur B sans blockdev, il exige que les trois cibles soient déjà accessibles en écriture. Il ne cible jamais p39, p40 ou p41. Le système vendeur peut lui-même modifier ses données pendant son démarrage.
5. Un essai unique précède la validation permanente. La clé de A doit correspondre. L’assistant contrôle l’état d’essai consommé, les témoins de démarrage, le noyau, le modem, les protections du secours, le démarrage et la partie SquashFS de A ainsi que le fichier du dashboard servi localement. Ce dernier contrôle ne teste pas une connexion interactive à LuCI.
6. Un échec avant validation laisse l’essai sans engagement. Si le chargeur reconnaît l’essai consommé, le prochain démarrage peut sélectionner B. Aucun redémarrage forcé en cas de perte de liaison et aucune garantie de récupération après coupure. B conserve le système vendeur, pas une copie de l’ancienne version UltraWRT.

Les dossiers `alpha3-install` et `alpha3-update` servent de verrous durables pour chaque opération. Le fichier `steps.log` conserve les étapes. En cas d’interruption, ne pas effacer le verrou pour relancer une écriture. Vérifier d’abord l’état réel et les sauvegardes. Une sélection non confirmée impose une inspection manuelle. Après succès, le dossier actif pour la prochaine mise à jour est le nouveau dossier `next`.

## Préparer une offre signée hors ligne

Le module `desktop.sign_update` est destiné à l’opérateur du banc. Depuis la racine des sources, utiliser Python 3.13 avec cryptography. Préparer deux dossiers Desktop distincts pour le même matériel et la même clé administrative, une nouvelle clé hôte, une clé de signature SSH Ed25519 chiffrée et indépendante, et un dossier de réception vide et privé. Le signataire doit vérifier la provenance des images avant de les signer.

```sh
python3 -B -m desktop.sign_update DOSSIER_ACTUEL NOUVEAU_LOT RECEPTION CLE_SIGNATURE
```

La commande demande la phrase secrète du signataire au terminal. Elle dépose les images privées, leurs métadonnées et les références publiques puis publie la signature en dernier. Aucune clé privée administrative ni clé de signature ne doit être placée dans le dossier de réception. Le système de fichiers du modem contient sa propre clé privée. Ne jamais partager ce dossier, même après signature. La signature atteste l’approbation du lot et ne remplace pas la vérification du kit noyau.

## Reproduire les tests sans matériel

Avec Paramiko, cryptography et PySide6 Essentials dans l’environnement de test, exécuter depuis la racine du dépôt.

```sh
python3 -IB tests/test_alpha3.py
python3 -IB tests/test_alpha3_ui.py
python3 -IB tests/test_github_update.py
python3 -IB tests/test_github_full.py  # environ 2 Gio de travail
node tests/publication.cjs
```

Dans ces tests automatisés, les réponses GitHub sont simulées. Lors d’un essai séparé sur Mac Apple Silicon, le client a récupéré un lot factice signé et chiffré depuis un dépôt GitHub privé. Les sept fichiers déchiffrés étaient conformes et l’installation est restée désarmée. Le test de taille réelle utilise 32 + 256 Mio de données factices et passe par la commande de signature. La simulation A/B conserve le moteur de transfert et remplace le transport, les données matérielles et les tailles des images. Les contrôles de santé et de secours réels nécessitent une qualification séparée. Une préversion de bureau ne constitue pas un firmware prêt à flasher.
