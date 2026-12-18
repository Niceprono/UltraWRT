# UltraWRT · Guide Windows · 0.1 bêta 3

[English](https://github.com/Niceprono/UltraWRT/blob/desktop-v0.1.0-beta.3/windows/README.en.md) · [Source](https://github.com/Niceprono/UltraWRT/tree/desktop-v0.1.0-beta.3/windows) · [GitHub Releases](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.3)

**Bêta 3** · L’[assistant A/B](../docs/Alpha-3.md) nécessite un lot privé préparé avec Desktop. Le téléchargement ne déclenche aucune installation. L’[essai matériel de 125a1f9d](../docs/Essais.md#dashboard-125a1f9d) a suivi la procédure manuelle.

**Sécurité · [CVE-2026-139281](../SECURITY.md)** — Desktop reconstruit depuis cette branche compile **Linux 6.12.122** localement par défaut. Un [kit signé vérifié](../docs/Build.md) de même version peut aussi être utilisé. Les binaires bêta 3 déjà publiés utilisent encore 6.12.118 par défaut. Évitez cette ancienne option. Ouvrir l’application ne met pas le modem à jour.

> **Prototype non signé et non testé sur modem.** Commencer par la lecture des versions. Ne pas utiliser pour flasher un appareil dont la perte serait problématique. Le programme peut réellement écrire sur le modem. L’autotest ne garantit ni le démarrage ni la récupération. Pas de télémétrie. Ne jamais partager le dossier privé.

Télécharger UltraWRT.exe depuis la préversion GitHub. Elle vise uniquement l’Arcadyan AW1000 Ultra MT6890 (Telstra Meteor2). Ouvrir l’application ne nécessite ni Python ni terminal. Comparer le SHA-256 du fichier à celui de SHA256SUMS.txt. Si Windows bloque le lancement, arrêter et vérifier la provenance.

## Première connexion

1. Ouvrir UltraWRT.exe. Pour changer de langue, cliquer en bas à gauche avant la connexion. Changer de langue réinitialise la session. Sélectionner un dossier sur un volume NTFS local chiffré et non synchronisé.
2. Relier directement le PC au modem, sur un réseau isolé. Cliquer sur Détecter. Si plusieurs cartes sont proposées, choisir le bon port et relancer Détecter. Saisir l’adresse IPv6 locale manuellement si nécessaire. La détection recherche les voisins IPv6, elle ne prouve pas l’identité du modem.
3. Pour B d’origine, lire et comparer l’empreinte SSH ECDSA à une référence indépendante de confiance. Si elle manque ou diffère, arrêter. Cocher la confirmation puis utiliser le mot de passe root de son propre appareil. L’application ne le sauvegarde pas sur disque. Pour un système A créé par cette application, choisir le dossier de sauvegarde correspondant et le mode clé A.
4. Lire les versions OpenWrt, Linux et radio. Une valeur absente signifie que le système ne la fournit pas via les commandes prises en charge. Les cartes A/B représentent les emplacements attendus, pas une identification du logiciel inactif.

Choisir **Connexion → Détecter → Lire la clé SSH**. Une fois la clé vérifiée, choisir **Lire les versions et les partitions**. Pour une première évaluation, arrêter ici. La détection et la sauvegarde ne dépendent pas de WSL.

## Sauvegarde et installation expérimentale

Prévoir un moyen de récupération avant toute écriture. Une simulation réussie ne garantit pas le redémarrage.

5. Sauvegarde crée un sous-dossier horodaté et compare les 51 partitions, boot0, boot1 et les deux zones GPT. Prévoir 18 Gio libres minimum, davantage pour la compilation. Une partition active peut changer. Toute différence interrompt le processus. Conserver une deuxième copie privée et exporter séparément la configuration LuCI. La sauvegarde ne constitue pas une restauration automatique.
6. Images nécessite une distribution WSL 2 nommée Ubuntu et Docker Desktop avec intégration Ubuntu activée. Les liens figurent dans Aide. L’installation des outils Ubuntu utilise apt comme administrateur dans la distribution. Prévoir Internet, de l’espace pour les conteneurs et les clés du SDK compatibles obtenues séparément. Aucune clé SDK ni image constructeur fournie. Utiliser une distribution dédiée. Débrancher le modem pendant la construction. Le programme télécharge puis exécute le code amont dpusta à la révision 0138e998 et cible Linux 6.12.122 uniquement. La compilation complète et l’émulation ARM64 restent à tester.
7. Le choix A correspond à p26 et p28. B reste protégé en p39/p40/p41. Le portage actuel dépend de p28. La simulation envoie les images en RAM et relit les empreintes. L’écriture exige une confirmation supplémentaire et modifie aussi les métadonnées de démarrage de p1. Ne pas couper le courant. En cas d’état incertain, ne pas redémarrer ni répéter l’écriture à l’aveugle.
8. Après un essai, le mode clé A permet de contrôler le démarrage et d’ouvrir un tunnel LuCI. Vérifier manuellement les services avant de rendre A permanent. Le retour B modifie le choix de démarrage depuis A et ne restaure pas les anciennes données A. Le tunnel reste ouvert jusqu’à la fermeture du programme. Les clés générées ne sont pas protégées par phrase secrète, conserver le dossier sur un stockage chiffré.
