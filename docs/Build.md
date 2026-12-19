# Produire et vérifier le kit noyau UltraWRT

**Portée** — Le kit cible exclusivement l’Arcadyan AW1000 Ultra, `telstra,meteor2` sur MT6890. Il réunit Linux 6.12.122, le DTB de la carte, la configuration et trois modules Wi-Fi signés par la clé éphémère de cette compilation. Il ne se flashe pas. L’assemblage du système OpenWrt 25.12.6 et du démarrage sur A reste local. Aucun routeur, compte cloud, identifiant matériel ou fichier privé n’est requis pour compiler ce kit.

## Contrôles et compilation

Dans un clone propre d’UltraWRT sous Linux x86-64, prévoir Git, Python ≥ 3.11, Node ≥ 18, Bash, tar GNU, curl, Clang avec ASan/UBSan, OpenSSH récent (`ssh-keygen -Y`), OpenSSL 3 et Docker BuildKit. Réserver 20 Gio libres. Utiliser un dossier distinct pour le portage. Le dossier de sortie doit être absent. Depuis la racine UltraWRT, exécuter les commandes suivantes.

```sh
git clone --no-checkout https://github.com/dpusta/telstra-5g-modem-2.git ../port
git -C ../port checkout --detach 03986f7b23443897ffd5282b7848933e825eb063
node tests/publication.cjs
python3 -IB tests/suite.py ../port
python3 -IB tests/build/test_release.py
bash tools/release/build.sh check ../port
bash tools/release/build.sh probe ../port
bash tools/release/build.sh kernel ../port ../kernel-kit
```

- `check` exporte la révision Git, ignore les fichiers locaux du portage, prépare le correctif LuCI, contrôle puis applique les deux patchs dans un dossier temporaire. Il compile et exécute les extraits de CCCI sous ASan/UBSan sur l’hôte. Aucun accès réseau dans cette étape.
- `probe` ajoute le téléchargement de Linux, le contrôle du SHA-256, la construction du conteneur, la préparation des sources et la compilation croisée des objets CCMNI, eCCCI, GRO, dev, du réassemblage IPv6 Netfilter et du DTB. La préparation commune à `probe` et `kernel` vérifie `make kernelversion` et le SHA-256 du fichier complet de réassemblage IPv6 pour [CVE-2026-139281](../SECURITY.md) dans les sources préparées. Il vérifie aussi les appels ARM64 et le harnais GRO. Aucun kit en sortie.
- `kernel` reprend `check` puis exige un dépôt propre et son manifeste valide. Il lance la compilation complète avec le profil amont `openwrt`, contrôle le harnais GRO, le DTB et sa racine p28, les paramètres des modules et leurs signatures CMS. Le dossier final exclut les secrets, la racine, les données radio et les images de partition. Si le contrôle échoue, abandonner le dossier de sortie éventuel et corriger la cause avant de recommencer.

[GitHub Actions](../.github/workflows/build.yml) lance la suite hors matériel et `probe` sur chaque push ou pull request. Les envois sur `feature/dashboard-radio`, les branches `feature/beta-*` et les lancements manuels produisent aussi des artefacts Windows et Linux après autotest, conservés sept jours. Seul le lancement manuel depuis Actions (`workflow_dispatch`) ajoute `kernel` et un artefact non signé conservé sept jours. Le workflow doit d’abord être présent sur la branche par défaut pour que GitHub propose ce lancement. Accès au contenu en lecture seule, aucune clé de publication, aucun déploiement ou création de release. Un artefact d’un dépôt public doit être considéré comme public. Ne jamais utiliser un dossier de sauvegarde comme source ou sortie.

## Dépendances, reproductibilité et licences

- Le portage est verrouillé au commit ci-dessus et son sous-arbre `kernel-port` à `6ba8a958cb02fb6afec99873645d9764de439699`. L’archive [Linux 6.12.122](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.122.tar.xz) doit correspondre à `9996dbb27157f37ead16b49d64fef540a5a49e87165aeb129dd088d1dfc18f3a`. Vérifier les signatures des sources amont séparément lors de chaque changement de version.
- Le [Dockerfile](../tools/release/Dockerfile) fixe le digest Debian et l’instantané signé du 1er décembre 2026. L’expiration temporelle de cet instantané est ignorée. La vérification des signatures par APT reste obligatoire. Le paquet de certificats publics de l’hôte sert à HTTPS pendant la préparation. La compilation se déroule ensuite sans réseau ni privilèges supplémentaires. Les actions sont épinglées par commit. Les outils du runner et les flux APK de l’assemblage privé ne sont pas entièrement verrouillés.
- Le nom d’hôte, l’auteur, la date et le numéro de compilation Kbuild sont normalisés. La clé de signature des modules est régénérée par Linux à chaque compilation et supprimée avec les fichiers temporaires. Il faut donc s’attendre à des différences binaires, y compris dans le noyau. Ne jamais mélanger modules, noyau et certificat de deux compilations.
- Conserver ensemble les sources correspondantes (`UltraWRT.tar`, `port.tar`, `linux-6.12.122.tar.xz`), `config`, l’inventaire du conteneur `toolchain.tsv`, le manifeste et les binaires. Le SBOM CycloneDX 1.6 couvre ces trois sources à haut niveau, sans prétendre inventorier les paquets du routeur. Les notes générées décrivent l’artefact et ses limites.
- Le portage et UltraWRT fournissent leurs licences GPLv2. Sur la révision vérifiée, les 223 fichiers C, en-têtes et DTS de l’overlay après correctif indiquent GPL-2.0 ou GPL-2.0-only. Les 15 Makefile et Kconfig restants relèvent du dépôt amont. Linux conserve ses propres mentions et exceptions par fichier. Avant distribution, relire les modifications de licences et conserver les sources accessibles aussi longtemps que les binaires. Une rétention CI de sept jours ne suffit pas pour une release.
- Ne pas ajouter au kit les fichiers issus du modem, les clés du SDK, les bibliothèques propriétaires, les firmwares radio, la calibration ni les images assemblées. La [procédure locale](Deploiement-612.md) extrait les données nécessaires des sauvegardes propres au routeur. Les droits de redistribution de ces éléments ne sont pas établis.

## Signature et utilisation sans recompiler

La signature du kit est distincte de la signature Linux des modules et de la signature du démarrage du routeur. Aucune clé de confiance officielle n’est fournie par ce changement. Avant signature, le mainteneur examine la provenance et les licences des sources, les résultats de CI et les fichiers à distribuer. Une empreinte seule ne garantit pas leur origine. Sur une machine de confiance, avec une clé de publication Ed25519 dédiée, protégée et conservée hors du dépôt, signer le manifeste des empreintes.

```sh
python3 -IB tools/release/bundle.py sign ../kernel-kit "$RELEASE_KEY"
```

Le destinataire doit obtenir séparément la clé publique de confiance et vérifier son empreinte par un canal indépendant. Utiliser une copie déjà vérifiée de l’outil, une arborescence locale privée et un répertoire de portage neuf. Ne pas accepter la clé fournie par le même téléchargement non authentifié.

```sh
ssh-keygen -lf "$TRUSTED_PUBLIC_KEY"
awk 'NR == 1 && $1 == "ssh-ed25519" {print "ultrawrt", $1, $2}' "$TRUSTED_PUBLIC_KEY" > ../allowed_signers
python3 -IB tools/release/bundle.py verify ../kernel-kit ../allowed_signers
python3 -IB tools/release/bundle.py verify ../kernel-kit ../allowed_signers \
  --stage ../port/kernel-port/out/openwrt
```

La vérification exige une signature OpenSSH dans l’espace `ultrawrt-kernel-v1` pour l’identité `ultrawrt`, les noms de fichiers exacts et leurs empreintes, le Linux attendu et les signatures CMS des modules avec le certificat authentifié. OpenSSL vérifie la signature avec ce certificat précis, sans autorité de certification publique. Comparer la révision UltraWRT de `manifest.json` à celle attendue pour prévenir un retour à une ancienne version signée. Le certificat des modules seul n’authentifie pas le distributeur.

L’option `--stage` écrit seulement les six fichiers nécessaires à la construction dans un nouveau dossier. Dans le [guide de déploiement](Deploiement-612.md), préparer ces fichiers dans `$DPUSTA_DIR/kernel-port/out/openwrt` au §2.1 si vous sautez la compilation du §5. Conserver les contrôles de version, le durcissement et la signature du démarrage.

## Choix du noyau dans Desktop

Les trois applications reconstruites depuis cette branche proposent **Linux 6.12.122 · compilation locale** par défaut. Docker doit pouvoir exécuter des conteneurs Linux ARM64. Prévoir du temps et de l’espace pour les sources et les fichiers intermédiaires. Le script [build-local.sh](../integration/kernel/build-local.sh) part d’un dossier neuf, télécharge l’archive Linux et utilise le portage corrigé pour en vérifier le SHA-256, puis compiler sans réseau. Cette voie utilise le conteneur ARM64 amont, distinct du conteneur de compilation croisée x86-64 de la CI. Les applications déjà distribuées ne changent pas.

Pour éviter cette compilation, choisir **Linux 6.12.122 · kit local signé**. Sélectionner le dossier du kit, puis le fichier `allowed_signers` vérifié indépendamment et conservé hors du kit. Saisir les 40 caractères du commit UltraWRT attendu, obtenu par un canal de confiance. Le vérificateur livré avec l’application prépare le noyau dans un nouveau dossier privé avant toute construction Docker. Une erreur arrête l’assemblage sans repli vers un autre noyau. Prévoir Python 3.11+, OpenSSH avec `-Y verify` et OpenSSL avec la commande `cms` dans l’environnement de construction (Ubuntu WSL 2 sous Windows). L’outil local n’exécute aucun fichier du kit pour vérifier sa signature. Le kit validé ne dispense pas de vérifier le système assemblé et les clés du routeur.

La commande de préparation accepte aussi `--revision "$COMMIT_ATTENDU"` en complément de `--stage` pour refuser une autre version signée. Le dossier créé contient les six entrées utilisées pour le démarrage et les modules. Ne pas le réutiliser entre compilations.

## Contrôle Windows facultatif

Le même déclenchement manuel lance sur Windows x64 les tests Qt, PyInstaller et l’autotest de l’exécutable. Cette tâche ne publie aucun binaire. Elle dépend de la disponibilité de Python 3.14.7 et des roues listées dans `windows/requirements.txt`. Leur version est fixée, leurs empreintes restent à verrouiller. Le poste Windows, WSL, Docker ARM64 et le parcours avec appareil doivent être vérifiés séparément.
