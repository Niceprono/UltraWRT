# UltraWRT pour Mac · 0.1 bêta 3

[English](https://github.com/Niceprono/UltraWRT/blob/desktop-v0.1.0-beta.3/macos/README.en.md) · [Téléchargements](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.3) · [Code source](https://github.com/Niceprono/UltraWRT/tree/desktop-v0.1.0-beta.3/macos)

**Bêta 3** · L’[assistant A/B](../docs/Alpha-3.md) nécessite un lot privé préparé avec Desktop. Le téléchargement ne déclenche aucune installation. L’[essai matériel de 125a1f9d](../docs/Essais.md#dashboard-125a1f9d) a suivi la procédure manuelle.

**Sécurité · [CVE-2026-139281](../SECURITY.md)** — Desktop reconstruit depuis cette branche compile **Linux 6.12.122** localement par défaut. Un [kit signé vérifié](../docs/Build.md) de même version peut aussi être utilisé. Les binaires bêta 3 déjà publiés utilisent encore 6.12.118 par défaut. Évitez cette ancienne option. Ouvrir l’application ne met pas le modem à jour.

> **Version expérimentale pour l’Arcadyan AW1000 Ultra MT6890 uniquement.** Applications sans notarisation Apple. Installation sur modem depuis ces applications encore à valider. Une écriture interrompue peut empêcher le modem de démarrer. Pour une première évaluation, limitez-vous à la lecture des versions.

## 1. Choisir et ouvrir l’application

Dans le menu Pomme, ouvrez **À propos de ce Mac**. Vérifiez que vous disposez de macOS 14 ou ultérieur et choisissez une seule archive.

| Indication sur le Mac | Archive |
| --- | --- |
| Puce Apple de série M | [Apple Silicon](https://github.com/Niceprono/UltraWRT/releases/download/desktop-v0.1.0-beta.3/UltraWRT-macOS-Apple-Silicon.zip) |
| Processeur Intel | [Intel](https://github.com/Niceprono/UltraWRT/releases/download/desktop-v0.1.0-beta.3/UltraWRT-macOS-Intel.zip) |

Les empreintes des archives figurent dans `SHA256SUMS.txt` sur la page de la préversion. Décompressez le ZIP dans le Finder puis ouvrez **UltraWRT.app**. Python est inclus. La détection ne nécessite ni terminal ni Docker.

Les applications ne sont ni signées avec un certificat Apple Developer ID ni notariées. Si macOS bloque l’ouverture, arrêtez-vous et conservez les protections du Mac. Consultez les [explications d’Apple](https://support.apple.com/fr-fr/102445).

## 2. Lire les informations sans flasher

1. Choisissez la langue avant la connexion. Changer de langue réinitialise les champs. Reliez directement le modem au port Ethernet du Mac ou à son adaptateur USB Ethernet. Isolez cette liaison des autres appareils.
2. Ouvrez **Connexion → Détecter**. Si macOS vous demande l’accès au réseau local, la détection en a besoin. Si plusieurs ports apparaissent, sélectionnez le bon puis relancez la détection.
3. Vérifiez l’adresse IPv6 locale du modem. Si nécessaire, saisissez son adresse connue commençant par `fe80::`. Une adresse détectée ne prouve pas l’identité de l’appareil.
4. Pour le système d’origine B, choisissez **Origine • mot de passe**, puis **Lire la clé SSH**. Comparez l’empreinte avec une référence indépendante et fiable. Si elle manque ou diffère, arrêtez-vous. Sinon, cochez la confirmation et saisissez le mot de passe root de votre appareil. Pour un système A créé avec UltraWRT, sélectionnez le dossier privé correspondant et le mode **UltraWRT • clé A**.
5. Cliquez sur **Lire les versions et les partitions**. Vérifiez l’emplacement actif, la version OpenWrt, la révision, le noyau Linux et la version radio lorsqu’elle est disponible. Les cartes A et B représentent la disposition attendue. Elles n’identifient pas le logiciel de la partition inactive.

**Vous pouvez fermer l’application ici.** Cette consultation ne lance aucune installation.

## 3. Sauvegarder depuis B

Choisissez **Dossier privé** sur un volume APFS local chiffré hors iCloud et hors synchronisation. Prévoyez au moins 18 Gio libres pour la sauvegarde et de l’espace supplémentaire pour Docker. Dans **Sauvegarde**, créez une copie dans un dossier neuf. L’application compare les empreintes des 51 partitions, de boot0, de boot1 et des deux zones GPT. Une partition active peut changer pendant la copie. En cas d’écart, ne poursuivez pas.

Cliquez sur **Vérifier les 55 fichiers**. Conservez une seconde copie privée. Exportez séparément la configuration LuCI. Les clés et les images sont confidentielles. La sauvegarde ne garantit pas une restauration automatique.

## 4. Construction et installation expérimentales

- **Images** nécessite les outils de ligne de commande Apple, Docker Desktop actif, Internet et les clés SDK compatibles fournies séparément. Débranchez le modem pendant la construction. Cliquez sur **Vérifier les outils**, sélectionnez le dossier des clés et utilisez **Construire et signer**. Cette action télécharge et exécute le code amont de dpusta. La cible est OpenWrt 25.12.6 avec Linux 6.12.122. La signature concerne l’image de démarrage du modem.
- **Installation** cible uniquement A, sur p26 et p28. B reste protégé. Rebranchez le modem, vérifiez sa clé, contrôlez les images locales et lancez la simulation en RAM. Une simulation réussie ne valide pas le démarrage. Ne passez pas à l’écriture sans solution de récupération, alimentation stable et sauvegarde vérifiée. L’écriture modifie aussi les métadonnées de démarrage sur p1. Si l’état devient incertain, ne redémarrez pas et ne répétez pas l’écriture à l’aveugle.
- **Démarrage** permet, après un essai sur A, de refaire la détection en mode clé A, de contrôler les services et d’ouvrir LuCI par tunnel SSH. Vérifiez le fonctionnement réel avant de rendre A permanent. Réactiver B modifie le choix de démarrage sans restaurer les anciennes données de A. Fermez l’application pour arrêter le tunnel.
