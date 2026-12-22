# UltraWRT

[English](README.en.md) · [GPL v2](LICENSE) · [Résultats des essais](docs/Essais.md) · [Sécurité et confidentialité](SECURITY.md) · [Crédits et licences](NOTICE.md)

UltraWRT propose une interface locale en français et en anglais pour l’**Arcadyan AW1000 Ultra** (MediaTek MT6890, Telstra Meteor2). On peut explorer les paquets, essayer la console hors ligne et consulter l’état du réseau mobile dans LuCI.

**Sécurité · [Avis uhttpd GHSA-788h-w5m4-j5xv](SECURITY.md)** — Les images construites jusqu’ici, y compris avec Desktop bêta 4, utilisent OpenWrt 25.12.6 et doivent être reconstruites en **25.12.7**.

**Sécurité · [CVE-2026-139281](SECURITY.md)** — Desktop bêta 4 compile **Linux 6.12.122** localement par défaut. Un [kit signé vérifié](docs/Build.md) de même version peut aussi être utilisé. Les binaires bêta 3 déjà publiés utilisent encore 6.12.118 par défaut. Évitez cette ancienne option.

**[Desktop 0.1.0 Bêta 4](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4)** · [Assistant A/B](docs/Alpha-3.md). Installez un lot privé préparé ou récupérez une mise à jour signée et chiffrée depuis un dépôt GitHub privé. Le téléchargement laisse l’installation désarmée. L’installation par Desktop reste expérimentale.

## Bêta 6 en développement

Dans **LuCI → Mobile**, le [diagnostic opérateur](docs/MIPC.md) distingue PIN de la SIM, code opérateur, enregistrement et état des données. Une SIM acceptée ne prouve pas le désimlockage. Dans **Desktop → Sauvegarde**, exportez et vérifiez les [deux calibrations Wi-Fi de votre appareil](docs/WiFi-calibration.md) depuis A. Tests hors matériel uniquement. Ces fonctions sont absentes des binaires bêta 4.

[Préparation après la bêta 5](docs/Release-readiness.md) · [Diagnostic local](docs/Selftest.md) · [Emplacements A/B](docs/Slots.md)

## Bêta 5 en préparation · UltraWRT Shield

[Shield](docs/Shield.md) ajoute le filtrage DNS local aux modes Easy et Pro. Choisissez Standard, Strict ou Famille, gérez les exceptions et suspendez le filtrage pendant 15 minutes. Le filtrage, les mises à jour quotidiennes et l’historique en RAM sont désactivés par défaut. [AdGuard Home](docs/AdGuard.md) reste une option avancée à préparer en SSH.

Les essais DNS et LuCI ont été réalisés hors matériel. La bêta 4 téléchargeable ci-dessous ne contient pas Shield. Pour [essayer la démo hors ligne](docs/Shield.md) sans modifier le routeur, lancez `python3 -IB tools/dashboard-demo.py ../shield.html --shield` puis ouvrez le fichier.

## Dashboard 4G et 5G · essai sur AW1000 Ultra

Sur un AW1000 Ultra, [la version 125a1f9d](docs/Essais.md#dashboard-125a1f9d) a redémarré automatiquement sur A avec ses neuf onglets LuCI. Les empreintes de B sont restées identiques lors du redémarrage. Après la suppression volontaire de la route IPv4 mobile, le superviseur a rétabli le WAN sur une nouvelle interface CCMNI en 29 secondes. DNS et HTTPS ont ensuite fonctionné. Un essai radio distinct a permis de relever la 5G NSA sur n8 avec la LTE B3. Le verrouillage de cellule et la stabilité sur la durée restent à valider.

Dans **LuCI → Réseau → UltraWRT**, deux affichages sont proposés. Le **Mode Easy**, par défaut, regroupe la vue d’ensemble, le mobile, le placement, le Wi-Fi, le système, les SMS et Shield. Le **Mode Pro** ajoute la radio, le réseau local, les statistiques et les captures. Les autres réglages avancés restent dans LuCI classique. Le service de lecture et le dépôt d’un essai utilisent des droits distincts. Le diagnostic et les essais radio temporaires sont séparés. Le drainage CCMNI est déjà dans le portage épinglé. Les [notes de la Bêta 2](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.2) citent un essai en 5G NSA où le profil CAKE a réduit la latence p95 de moitié. Ce résultat ne garantit pas un gain sur un autre réseau.

L’onglet [Captures](docs/Dashboard.md) compare les dessertes 4G et 5G des fichiers ECELL et lit les porteuses CAINFO à titre expérimental. Les données restent dans la mémoire du navigateur.

- [Installation et limites](docs/Installation.md) · [Secours](docs/Recovery.md) · [Sécurité](docs/Security.md) · [Validation sur votre appareil](docs/Hardware-validation.md)
- [Dashboard](docs/Dashboard.md) · [4G et 5G](docs/Mobile.md) · [Réseau et Wi-Fi CH](docs/Network.md) · [Extensions](docs/Extensions.md)
- [Architecture](docs/Architecture.md) · [CCMNI et GRO](docs/CCMNI.md) · [Mesures](docs/Performance.md) · [Compilation et signatures](docs/Build.md)
- [Prochaines priorités](docs/Roadmap.md)

## Téléchargements Desktop · Bêta 4

La bêta 4 inclut les sources LuCI pour les compilations privées. Elle ne contient aucune image à flasher.

### Nouveautés de la bêta 4

- **Noyau** — Desktop compile Linux 6.12.122 par défaut dans Docker. Le kit local signé reste une option pour éviter de recompiler le noyau.
- **Sécurité IPv6** — contrôle de la version et de l’empreinte du fichier de réassemblage Netfilter après application des correctifs. L’assemblage vérifie aussi les versions de l’image, de la configuration et des trois modules Wi-Fi.
- **Migration** — l’assistant peut reconnaître une installation 6.12.118 pour la mettre à jour. Il refuse cette version comme destination. [Lire les précautions](SECURITY.md).

### Déjà dans la bêta 3

- **Mode Easy et Mode Pro** — le Mode Easy, par défaut, garde l’essentiel. Le Mode Pro affiche tous les réglages.
- **Wi-Fi depuis LuCI** — nom, mot de passe, pays et arrêt du Wi-Fi après une simple confirmation. Les réglages qui peuvent couper Internet demandent toujours un déverrouillage par la console.
- **Mobile** — lecture des SMS, choix de l’APN et de l’itinérance, DMZ et maintenance planifiée.
- **Desktop** — un bouton ouvre la console Radio & Perf pendant deux minutes. Sous Windows, le contrôle des droits du dossier privé fonctionne quelle que soit la langue du système.
- **Corrections** — page mobile réparée, SMS et noms Wi-Fi contenant des espaces affichés correctement.

### Déjà dans la bêta 2

- **Radio** — bandes 4G et 5G, mode réseau, option 5G SA/NSA, agrégation de porteuses et verrouillage de cellule, avec essai temporaire ou réglage conservé.
- **Suivi** — état de l’agrégation et de l’EN-DC, graphiques RSRP et SINR pour la 4G et la 5G, 834 opérateurs reconnus hors ligne.
- **Performances** — trois profils avec `ultra-tune` (équilibré, débit, latence) et un test de latence.
- **Fiabilité** — détection des connexions mobiles figées qui émettent sans rien recevoir.

**Windows x64 · bêta 4** — [Téléchargement](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4) · [Tutoriel en français](windows/README.md) · [Code source](windows/). Exécutable non signé, essais sur matériel en attente. Commencer par la lecture des versions. Seul A est prévu pour l’installation. B reste le secours.

**Mac · bêta 4** — [Apple Silicon et Intel](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4) · [Tutoriel en français](macos/README.md) · [Code source](macos/). macOS 14 ou ultérieur. Applications sans notarisation Apple. Installation par application à valider sur modem.

**Linux x86-64 · bêta 4** — [AppImage](https://github.com/Niceprono/UltraWRT/releases/tag/desktop-v0.1.0-beta.4) · [Tutoriel en français](linux/README.md) · [Sources](linux/). Première alpha lancée sous Debian 13 en machine virtuelle. Essais sur modem en attente.

> **Matériel expérimental.** Ce dépôt fournit des sources, des correctifs et des comptes rendus. Aucune image prête à flasher n’est distribuée. Le modèle AW1000 sans la mention Ultra utilise une autre plateforme. Une écriture sur une mauvaise partition peut empêcher le démarrage.

## Pourquoi UltraWRT ?

J’ai commencé à regarder de plus près le logiciel de mon AW1000 Ultra après avoir lu un avis sur la fiche du produit. Un acheteur signalait des problèmes de démarrage et de verrouillage de cellule. Un détail m’a surtout interpellé. D’après lui, on pouvait accéder à l’API du modem sans s’authentifier. Avant d’y mettre ma carte SIM, je voulais savoir ce qu’il en était sur mon exemplaire.

J’ai donc relié le modem à un ordinateur par Ethernet, sans SIM ni connexion Internet. Sur le système livré, j’ai constaté que le service Web du modem était en écoute. Ce constat seul ne permet de dire ni si l’API exigeait une authentification ni si elle était accessible depuis Internet. J’ai aussi relevé que Telnet était actif et documenté séparément [sa configuration au démarrage](docs/Constat-Telnet.md).

C’est ainsi qu’est né UltraWRT. Je voulais pouvoir consulter l’état de la 5G en français, choisir quels services activer et comprendre chaque modification du système. Je partage les sources, les résultats et les limites des essais pour que d’autres propriétaires puissent les vérifier sur leur matériel et contribuer au projet.

## Changer de langue

Choisir **Français** ou **English** dans l’en-tête de l’atelier et de la console, ou à côté du bouton d’actualisation de la vue mobile UltraWRT dans LuCI. La sélection conserve le profil, la simulation et les dernières mesures. Elle ne modifie aucun réglage radio.

Au premier affichage, les pages locales suivent la langue du navigateur et la vue mobile suit celle de LuCI. Si la langue n’est pas prise en charge, l’affichage revient au français. Le navigateur peut mémoriser la langue et jusqu’à douze comparaisons de placement si vous les enregistrez. Les séries de trafic restent en mémoire le temps de la page. Les fichiers ouverts séparément et les sessions privées peuvent avoir des préférences distinctes. Le reste des menus LuCI dépend des traductions du système.

## Ce qui a été testé

Le [bilan des essais du 14 au 17 décembre 2026](docs/Essais.md) documente **OpenWrt 25.12.6 et Linux 6.12.122** sur un exemplaire, après une première installation en 6.12.118. L’emplacement A héberge le nouveau système. Les observations initiales sur le système vendeur figurent dans la [comparaison avant installation](docs/UltraWRT-comparaison-AB.md).

- **Vérifié sur cet appareil** — démarrage, détection des deux radios Wi-Fi, dialogue avec le modem et retour sur l’emplacement B. Avec une SIM, [session LTE, DNS et HTTPS, reprise après une perte de route et 5G NSA observée](docs/Essais.md#dashboard-125a1f9d).
- **À confirmer** — stabilité de la connexion cellulaire dans la durée, verrouillage de cellule, Wi-Fi chiffré en usage réel et liaison Ethernet à 2,5 Gbit/s. La récupération après une interruption d’écriture reste incertaine.

## Améliorations de sécurité

Les [essais sur un AW1000 Ultra](docs/Essais.md) concernent **UltraWRT sur l’emplacement A**. L’emplacement B conserve le [système livré](docs/UltraWRT-comparaison-AB.md) pour le secours. Un retour sur B rétablit aussi ses anciens services, dont Telnet.

### Corrections vérifiées sur cet appareil

| Contrôle | Résultat |
| --- | --- |
| Telnet | Le [service actif sur le système livré](docs/Constat-Telnet.md) était absent lors du premier essai sur A. |
| SSH | Dropbear acceptait uniquement les clés Ed25519 sur le réseau local `br-lan`. L’authentification par mot de passe était désactivée. |
| Administration LuCI | Le serveur web écoutait uniquement sur `127.0.0.1:80`. L’accès depuis l’ordinateur a été vérifié par tunnel SSH. |

Ces trois contrôles datent de l’installation initiale sous Linux 6.12.118. **Ils restent à répéter sous 6.12.122.** Sur cette version, le [correctif du noyau](integration/UltraWRT-6.12.122.patch) traite l’avertissement FORTIFY lié au message d’horloge CCCI. Aucun avertissement FORTIFY n’est apparu au démarrage testé.

### Signalements et vérifications restantes

| Sujet | État et prochaine vérification |
| --- | --- |
| API du modem · TCP 10240 | Sur le système livré, le service était en écoute. L’absence d’authentification signalée par un acheteur reste à confirmer. Sur A, vérifier si le service est présent et, le cas échéant, ses restrictions d’accès. |
| Wi-Fi · CVE-2025-20654 | Les pilotes signés `mt76` et `mt7915e` se chargent sous 6.12.122. Vérifier si les composants concernés par la CVE sont présents avant de conclure sur son applicabilité. |
| Blocage au démarrage | Le [script de compilation amont](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/openwrt612/build-in-container.sh) vérifie l’absence de fichiers `fibo*`, dont `fibo_rndis.init`. Le système a démarré sur A. Il reste à tester la page **Système → Démarrage** de LuCI, où le blocage a été signalé. |
| Liste des processus | Vérifier que **État → Processus** affiche et actualise la liste dans LuCI. |
| Verrouillage de cellule (*Cell Lock*) | Sélecteurs LTE et NR et proposition de verrouillage par canal et PCI dans **Radio**. [Essais temporaires](docs/Mobile.md) avec accord local à usage unique. Les notes de la Bêta 2 annoncent une validation sur matériel réel. Le bilan des essais ne la détaille pas encore. À vérifier sur un autre appareil et dans la durée. |

## Essayer hors ligne sans modem

Dans le menu **Code** de GitHub, choisir **Download ZIP** puis décompresser l’archive. Ouvrir les deux pages dans un navigateur (double-clic ou depuis un terminal : `open` sous macOS, `xdg-open` sous Linux) :

```sh
open Atelier.html
open console/Apercu.html
```

- **Atelier** permet de rechercher parmi 864 paquets, d’examiner les options et d’exporter un profil d’étude. Les scénarios LTE et 5G sont simulés. Choisir une option n’active aucun service.
- **Console** affiche un relevé enregistré sous QEMU dans `console/Apercu.html` (hors ligne, sans SSH ni mot de passe). Les autres fichiers de `console/` (`Console.swift`, `report`, `dropbear`, `liaison.py`, `lecture.py`) archivent la console macOS de l’essai initial en mémoire sous noyau vendeur `4.19.190` ; ils ne servent pas au déploiement Linux 6.12.
- **LuCI** propose une vue cellulaire en français et en anglais. Les [droits de la vue](integration/racine/usr/share/rpcd/acl.d/luci-app-telstra-cell.json) se limitent à la lecture de l’état.

## Documentation technique

Consulter le [guide de déploiement Linux 6.12](docs/Deploiement-612.md), le [script de durcissement de `rootfs_a`](integration/durcir-rootfs.sh), l’[outil d’essai IPv6 sur l’emplacement A](integration/slotA-ipv6-trial.sh), le [bilan des essais](docs/Essais.md), la [comparaison des emplacements A et B](docs/UltraWRT-comparaison-AB.md), le [constat Telnet](docs/Constat-Telnet.md) et l’[étude des composants 5G](docs/UltraWRT-etude-5G.md). Ces documents concernent un exemplaire. L’origine de chaque modification du micrologiciel vendeur reste incertaine.

## Vérifier une copie locale

Depuis la racine du dépôt, avec Python 3 et Node.js (sous Linux, `sha256sum -c SHA256SUMS` remplace `shasum -a 256 -c SHA256SUMS` ; sous Windows PowerShell, remplacer `python3` par `python` et vérifier le manifeste depuis WSL ou `Get-FileHash`). Le manifeste couvre tous les fichiers versionnés sauf lui-même. Il permet de repérer une différence avec la copie publiée.

```sh
shasum -a 256 -c SHA256SUMS
python3 -I tests/verifier.py
node integration/test-luci.cjs
node tests/publication.cjs
```

Le dernier contrôle vérifie le contenu du dossier destiné à la publication, y compris les fichiers absents du manifeste. Il ignore le répertoire Git et ne contrôle donc ni les auteurs ni les anciens commits. Voir les [précautions de publication](SECURITY.md).

Après une modification des modèles ou des fonctions partagées, exécuter `python3 -I atelier/assembler.py` puis `(cd console && python3 -I page.py)` pour reconstruire les trois pages avec leurs empreintes de script. Les tests comparent les pages produites aux pages du dépôt et vérifient les contrôles sur les rapports reçus.

## Crédits et intégration au portage de dpusta

Merci à [dpusta](https://github.com/dpusta/telstra-5g-modem-2) pour le portage sur MT6890 et aux communautés [OpenWrt](https://openwrt.org/) et [LuCI](https://github.com/openwrt/luci). Les [crédits et licences](NOTICE.md) précisent les sources et les modifications d’UltraWRT.

Les fichiers LuCI adaptés s’appuient sur le [portage de dpusta à la révision étudiée](https://github.com/dpusta/telstra-5g-modem-2/tree/03986f7b23443897ffd5282b7848933e825eb063). Voir la [licence GPL-2.0 du projet amont](docs/LICENCE-AMONT.txt) et les [versions et empreintes retenues](integration/references.json).

Récupérer d’abord cette révision dans le dossier voisin `telstra-5g-modem-2` :

```sh
git clone -c core.autocrlf=false https://github.com/dpusta/telstra-5g-modem-2 ../telstra-5g-modem-2
git -C ../telstra-5g-modem-2 checkout 03986f7b23443897ffd5282b7848933e825eb063
```

Les commandes suivantes vérifient treize sources et préparent un correctif dans un répertoire temporaire. La dernière commande contrôle son application sans modifier la copie amont.

```sh
projet="$PWD"
source_amont="$PWD/../telstra-5g-modem-2"
essai="$(mktemp -d)" && (
  cd "$essai" &&
  python3 -I "$projet/integration/preparer.py" "$source_amont" &&
  git -C "$source_amont" apply --check "$essai/interface-fr.patch" &&
  printf '%s\n' "$essai"
)
```

Les options figurent dans `selection.json` pour évaluation. Le correctif intègre aussi la lecture et le dépôt conditionnel d’un essai, la surveillance mobile, les commandes SSH et les traductions. Aucun déploiement automatique.

Le [guide de déploiement](docs/Deploiement-612.md) distingue les essais sur un appareil des étapes à confirmer. Le durcissement corrigé reste à tester sur une image réelle et la procédure complète sur un deuxième appareil.

## Confidentialité

Conserver hors du dépôt les sauvegardes de partitions et de LuCI, données radio, configurations personnelles, clés, journaux bruts et images de démarrage. Examiner le contenu de chaque ajout, même si son nom passe les filtres de `.gitignore`.
