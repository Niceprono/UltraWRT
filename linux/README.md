# UltraWRT pour Linux x86-64 · 0.1 bêta 3

[English](https://github.com/Niceprono/UltraWRT/blob/desktop-v0.1.0-beta.3/linux/README.en.md) · [Préversion GitHub](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.3) · [Sources](https://github.com/Niceprono/UltraWRT/tree/desktop-v0.1.0-beta.3/linux)

**Bêta 3** · L’[assistant A/B](../docs/Alpha-3.md) nécessite un lot privé préparé avec Desktop. Le téléchargement ne déclenche aucune installation. L’[essai matériel de 125a1f9d](../docs/Essais.md#dashboard-125a1f9d) a suivi la procédure manuelle.

**Sécurité · [CVE-2026-139281](../SECURITY.md)** — Desktop reconstruit depuis cette branche compile **Linux 6.12.122** localement par défaut. Un [kit signé vérifié](../docs/Build.md) de même version peut aussi être utilisé. Les binaires bêta 3 déjà publiés utilisent encore 6.12.118 par défaut. Évitez cette ancienne option. Ouvrir l’application ne met pas le modem à jour.

> **Alpha expérimentale pour Arcadyan AW1000 Ultra MT6890 uniquement.** La première alpha a démarré dans une machine virtuelle Debian 13 sous X11. La connexion à un modem réel, la fabrication des images et le flash restent à valider. Une interruption pendant une écriture peut rendre le modem inutilisable.

## 1. Ouvrir l’AppImage

1. Téléchargez [UltraWRT-x86_64.AppImage](https://github.com/Niceprono/UltraWRT/releases/download/desktop-v0.1.0-beta.3/UltraWRT-x86_64.AppImage). Choisissez un PC Intel ou AMD 64 bits avec glibc 2.34 ou ultérieur, une session X11 ou XWayland et les bibliothèques graphiques XCB, dont libxcb-cursor. La session Wayland native n’a pas été testée. Cette version ne cible ni ARM ni les systèmes musl.
2. Comparez le SHA-256 au fichier SHA256SUMS.txt de la préversion. Dans votre gestionnaire de fichiers, faites un clic droit sur le fichier, ouvrez **Propriétés → Permissions**, puis autorisez son exécution comme programme. Lancez-le par double-clic avec votre compte habituel, sans sudo. Python et Qt sont inclus. Docker est inutile pour consulter le modem.
3. L’ouverture standard a fonctionné avec FUSE 2. Dans la machine virtuelle de test, le montage FUSE 3 a échoué. Si le montage est indisponible, ouvrez un terminal dans le dossier du fichier et utilisez la commande suivante. Ce mode extrait temporairement l’application sans monter de système de fichiers.

    `./UltraWRT-x86_64.AppImage --appimage-extract-and-run`

Si le bureau signale une erreur XCB, vérifiez les bibliothèques X11 de votre distribution, notamment `libxcb-cursor0` sous Debian. Pour la détection IPv6, installez `iproute2` et `iputils-ping` si nécessaire. Ne lancez jamais l’application en administrateur pour contourner une erreur.

## 2. Lire les informations sans flasher

1. Choisissez la langue avant la connexion. Changer de langue réinitialise les champs. Reliez directement le modem au port Ethernet du PC Linux ou à un adaptateur USB Ethernet. Isolez cette liaison des autres appareils.
2. Ouvrez **Connexion → Détecter**. La détection utilise iproute2 et ping. Si plusieurs ports apparaissent, sélectionnez le bon puis relancez la détection.
3. Vérifiez l’adresse IPv6 locale du modem. Si nécessaire, saisissez son adresse connue commençant par `fe80::`. Une adresse détectée ne prouve pas l’identité de l’appareil.
4. Pour le système d’origine B, choisissez **Origine • mot de passe**, puis **Lire la clé SSH**. Comparez l’empreinte avec une référence indépendante et fiable. Si elle manque ou diffère, arrêtez-vous. Sinon, cochez la confirmation et saisissez le mot de passe root de votre appareil. Pour un système A créé avec UltraWRT, sélectionnez le dossier privé correspondant et le mode **UltraWRT • clé A**.
5. Cliquez sur **Lire les versions et les partitions**. Vérifiez l’emplacement actif, la version OpenWrt, la révision, le noyau Linux et la version radio lorsqu’elle est disponible. Les cartes A et B représentent la disposition attendue. Elles n’identifient pas le logiciel de la partition inactive.

**Vous pouvez fermer l’application ici.** Cette consultation ne lance aucune installation.

## 3. Sauvegarder depuis B

Choisissez **Dossier privé** sur un volume Linux local chiffré qui gère les permissions Unix, hors synchronisation. Prévoyez au moins 18 Gio libres pour la sauvegarde et de l’espace supplémentaire pour Docker. Dans **Sauvegarde**, créez une copie dans un dossier neuf. L’application compare les empreintes des 51 partitions, de boot0, de boot1 et des deux zones GPT. Une partition active peut changer pendant la copie. En cas d’écart, ne poursuivez pas.

Cliquez sur **Vérifier les 55 fichiers**. Conservez une seconde copie privée. Exportez séparément la configuration LuCI. Les clés et les images sont confidentielles. La sauvegarde ne garantit pas une restauration automatique.

## 4. Construction et installation expérimentales

- **Images** nécessite Git, curl, OpenSSL, shasum, Bash, tar, gzip, rsync, make, Docker actif avec émulation ARM64, Internet et les clés SDK compatibles fournies séparément. Débranchez le modem pendant la construction. Cliquez sur **Vérifier les outils**, sélectionnez le dossier des clés et utilisez **Construire et signer**. Cette action télécharge et exécute le code amont de dpusta. La cible est OpenWrt 25.12.6 avec Linux 6.12.122. La signature concerne l’image de démarrage du modem.
- **Installation** cible uniquement A, sur p26 et p28. B reste protégé. Rebranchez le modem, vérifiez sa clé, contrôlez les images locales et lancez la simulation en RAM. Une simulation réussie ne valide pas le démarrage. Ne passez pas à l’écriture sans solution de récupération, alimentation stable et sauvegarde vérifiée. L’écriture modifie aussi les métadonnées de démarrage sur p1. Si l’état devient incertain, ne redémarrez pas et ne répétez pas l’écriture à l’aveugle.
- **Démarrage** permet, après un essai sur A, de refaire la détection en mode clé A, de contrôler les services et d’ouvrir LuCI par tunnel SSH. Vérifiez le fonctionnement réel avant de rendre A permanent. Réactiver B modifie le choix de démarrage sans restaurer les anciennes données de A. Fermez l’application pour arrêter le tunnel.
