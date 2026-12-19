# Priorités de validation et de développement

**État actuel · branche de développement pour essai en laboratoire.** La première alpha précède le dashboard actuel. Aucun nouveau micrologiciel prêt à flasher ni kit officiel signé. Le [bilan des essais](Essais.md) indique ce qui a été vérifié sur matériel.

## P0 · avant un essai public d’installation

1. Vérifier sur un second Meteor2 les chaînes du DTS vendeur, les outils BusyBox de B, les empreintes des composants et le plan eMMC. Comparer les deux géométries simulées aux appareils et vérifier séparément chaque racine B inconnue. Tester la préparation sans écriture et le respect du périmètre A. Trouver une voie de préparation qui n’expose pas la clé hôte privée de A au système vendeur. Protéger au repos les clés générées par les applications.
2. Reproduire sur un autre appareil [les essais de la Bêta 1](Essais.md#dashboard-125a1f9d), vérifier la distribution de paquets, le pare-feu, les services et le Wi-Fi initial.
3. Étendre les essais de reprise WAN à une perte de couverture et à une panne distante avec route intacte. Mesurer la stabilité LTE/NR, la double pile, le blocage d’itinérance et le verrouillage de cellule.
4. Mesurer le premier paquet TCP et la charge avec et sans réglage global GRO, sans autre changement. Conserver le comportement actuel jusqu’à preuve reproductible. Tester la concurrence lors des déconnexions. Documenter les échecs et variations de cellule.

## P1 · avant une distribution grand public

- Exécuter le workflow complet sur runner propre. Épingler toutes les dépendances et empreintes restantes, auditer les droits par composant, éprouver la [rotation et la révocation des clés](Update-trust.md), conserver les sources et vérifier le kit depuis un second poste. Inclure un inventaire APK du système privé à usage local.
- Tester Qt et les installateurs sous Windows x64 avec WSL 2, macOS Intel et Apple Silicon, Linux x86-64 avec FUSE. Vérifier les signatures de plateforme et la notarisation avant distribution. Revoir le parcours débutant avec utilisateurs non techniques.
- Étendre la validation du dashboard LuCI à une connexion mobile active. Comparer les emplacements et le coût des lectures AT. Étudier le suivi long en RAM, l’export privé et les tests de débit avec budget approuvé.
- Tester la réglementation CH, les clients WPA3 et HE160, l’isolation invité, DSA/VLAN et le lien externe 2,5 G. N’intégrer la gestion automatique des IRQ ou SQM qu’après mesures. Ne pas assimiler une liaison CCMNI à un port de pont.

## P2 · après stabilisation du socle

Vérifier l’ABI des modules disponibles, les dépendances APK, le retrait des services, l’espace et les flux externes. Préparer ensuite un gestionnaire LuCI avec droits spécifiques. Évaluer la sauvegarde locale chiffrée et les notifications avant les SMS, qui nécessitent un canal documenté et un modèle de confidentialité distinct.

Pour chaque changement, mettre à jour les [critères d’essai](Hardware-validation.md), ajouter un test négatif et noter les conditions de retour arrière. Un résultat sur un boîtier ne suffit pas à certifier toutes les révisions.
