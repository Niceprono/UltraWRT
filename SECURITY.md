# Sécurité et confidentialité

## Signaler un problème

Pour une anomalie ordinaire, préciser le modèle, les versions du noyau et d’OpenWrt, le résultat attendu et le résultat observé. Reproduire si possible le problème hors ligne avec des valeurs fictives.

Pour une faille, utiliser **Security → Report a vulnerability** si le bouton est proposé par GitHub. Sinon, demander un canal privé sans publier de détail sensible. Ne pas joindre de commande contenant un secret, de capture brute ou de sauvegarde, même dans une discussion privée.

## Ce qui doit rester local

Conserver en dehors du dossier de travail les images eMMC, exports LuCI, clés d’hôte, profils VPN, relevés radio, captures réseau et sauvegardes. Un fichier de configuration peut contenir un numéro de série, un identifiant de carte SIM ou des clés sans que son nom l’indique.

Avant de partager un diagnostic, remplacer les valeurs par des exemples fictifs. Vérifier le nom du compte dans l’invite de commande, les chemins locaux, les adresses réseau, les SSID et les métadonnées des photos. Préférer un court extrait de texte.

## Vérifier une publication

1. Examiner les sources et l’historique de toutes les références, notamment les noms et courriels des auteurs et des validateurs, les messages et les fichiers supprimés. Un ajout à `.gitignore` laisse les anciennes versions accessibles.
2. Contrôler séparément le profil public, les branches et tags, les pièces jointes, les versions publiées, les discussions et les journaux des automatisations.
3. Depuis une copie propre, exécuter `node tests/publication.cjs` avec Node.js 18 ou ultérieur. Le contrôle vérifie les empreintes du manifeste, signale les fichiers supplémentaires et recherche quelques formats sensibles sans afficher leur contenu. En cas de changement, relire les fichiers avant de mettre à jour le manifeste.
4. Pour repartir sans historique, utiliser uniquement les fichiers contrôlés d’une archive extraite dans un dossier neuf. Créer un dépôt distinct sans importer de branche, de tag ou de dossier `.git`. Vérifier l’auteur du premier commit et utiliser une adresse de confidentialité GitHub.
5. Relire la publication finale. Le contrôle automatique ne détecte pas tous les noms, secrets ou identifiants et ne prouve pas la provenance du manifeste.

Si un secret a déjà été partagé, le révoquer ou le renouveler et examiner les copies existantes avant de publier une nouvelle version.

## Précautions matérielles

Les pages de démonstration fonctionnent sans accès au modem. Les opérations de déploiement peuvent écrire sur le stockage du routeur. Vérifier le modèle, conserver des sauvegardes privées et disposer d’une solution de récupération adaptée avant tout essai. Les résultats décrits dans le dépôt concernent un exemplaire.

## Administration de la branche de développement

Consulter le [parcours de première connexion et les contrôles de l’image](docs/Security.md). Garder le routeur isolé jusqu’à vérification des clés SSH, du pare-feu et des services. B conserve le système vendeur. Le transfert en RAM sur B peut exposer la clé d’hôte contenue dans l’image A si B est compromis. Ne partager aucune image personnalisée.
