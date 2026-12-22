# Choisir un parcours d’installation

**Branche expérimentale pour AW1000 Ultra exclusivement.** Si l’objectif est de découvrir l’interface, commencer par les [essais hors matériel](Hardware-validation.md). Il n’existe ici ni image universelle ni mise à niveau via le bouton de flash de LuCI. Ne rien écrire si le modèle, le plan de partitions, la sauvegarde ou le moyen de secours restent incertains.

## Quelle version utiliser ?

| Parcours | Entrée | Ce qu’il fait |
|---|---|---|
| Diagnostic | Guides [Windows x64](../windows/README.md), [macOS 14+ Intel ou Apple Silicon](../macos/README.md) et [Linux AppImage x86-64](../linux/README.md) | Lecture locale via Ethernet et SSH. Les binaires des tags alpha précédents ne contiennent pas les modifications de cette branche. |
| Application reconstruite | [Windows](../windows/BUILD.md), [Mac](../macos/BUILD.md), [Linux](../linux/BUILD.md) | Linux 6.12.122 compilé localement par défaut ou [kit signé](Build.md) 6.12.122 vérifié localement. Éviter le choix par défaut de la bêta 3 publiée, voir [CVE-2026-139281](../SECURITY.md). L’assemblage privé dépend toujours de Docker et des outils de la plateforme. |
| Linux 6.12.122 et OpenWrt 25.12.7 | [Kit et compilation](Build.md), puis [guide technique](Deploiement-612.md) | Choisir la compilation ou la préparation d’un kit authentifié. Aucune clé officielle de distribution ni kit public de cette branche. Le kit remplace la compilation du noyau seulement. |

## Du diagnostic au premier démarrage

1. Couper l’alimentation avant de retirer la SIM. Débrancher le WAN. Relier le poste seul à un **port LAN Gigabit**, garder l’interface dédiée en IPv6 local au lien, sans partage de connexion. Ne pas brancher le poste sur le port WAN 2,5 G pour administrer A.
2. Relever et comparer la clé hôte B par un canal indépendant. Vérifier localement le modèle, les chaînes de compatibilité et le stockage. Une page LuCI intitulée « AW1000 » ou le nom commercial d’un vendeur ne suffisent pas. Le modèle de carte, la racine réelle en lecture seule sur p41 et les métadonnées B doivent être cohérents. Une variante refusée reste à étudier. Ne pas contourner le contrôle.
3. Conserver les sauvegardes chiffrées hors du dépôt, sur un volume privé avec suffisamment d’espace pour plusieurs copies de l’eMMC. Relire les empreintes. Les applications attendent 55 éléments, incluant 51 partitions, deux zones de démarrage et les deux extrémités GPT. Garder aussi la configuration privée. Ne jamais transposer une sauvegarde entre routeurs.
4. Vérifier les sources puis assembler les images privées dans un dossier neuf. Le portage extrait localement les composants indispensables du système B. Ne pas utiliser la racine intermédiaire sans durcissement. Vérifier les deux images finales, les clés et les versions. Les scripts d’assemblage ne doivent pas servir à déployer une autre archive trouvée sur Internet.
5. **Distinguer diagnostic et simulation.** La simulation connectée transfère les images en RAM sur B et vérifie leurs empreintes. B peut donc lire la racine, y compris la clé hôte privée de A. Elle ne doit jamais contenir la clé privée d’administration. Si cette exposition est inacceptable, s’arrêter au diagnostic et aux tests locaux. Le système vendeur peut aussi effectuer ses propres écritures ordinaires.
6. Examiner la liste des changements et les [limites de secours](Recovery.md). L’application demande un consentement avant transfert et une décision distincte avant écriture. Une modification du manifeste entre simulation et déploiement invalide la préparation. Le guide CLI emploie des commandes distinctes dont certaines écrivent immédiatement. Les commandes de simulation ne constituent pas une autorisation de les enlever.
7. Pour un **essai matériel ultérieurement autorisé**, seules p26 et p28 reçoivent des images, avec relecture, puis huit octets de sélection dans p1 permettent l’essai unique. Ces opérations distinctes peuvent être interrompues. Ni p27 ni le chargeur ni les images B ne sont des cibles. Conserver une alimentation stable.
8. Attendre la fin du démarrage et les contrôles du [protocole matériel](Hardware-validation.md). Ne jamais valider un état inattendu. Ouvrir ensuite le [tunnel SSH local](Security.md) et **Réseau → UltraWRT**. Comparer versions, interfaces et état du modem. Décider séparément de l’engagement de A après examen complet.

Le diagnostic quotidien et le suivi du signal n’exigent ni un compte externe ni une connexion à un service du projet. La préparation initiale peut requérir des téléchargements de sources et paquets. Ne pas utiliser du matériel de production pour un premier essai.
