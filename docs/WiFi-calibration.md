# Sauvegarder les calibrations Wi-Fi du Meteor2

## Depuis Desktop bêta 6

Cette fonction facultative exporte les deux fichiers E2P de **cet appareil**. Elle exige un démarrage de A avec les copies RAM contrôlées par le portage. Pour un modem encore sur B, conserver la procédure de [sauvegarde complète](Deploiement-612.md). Ne pas installer A uniquement pour cette opération. L’export Wi-Fi ne remplace pas la sauvegarde des partitions.

1. Relier le poste en Ethernet au LAN. Dans Desktop, sélectionner le dossier privé de ce modem sur un disque chiffré local, hors synchronisation. Il doit contenir la référence SSH de A et la clé administrateur utilisées pour le tunnel LuCI.
2. Dans **Connexion**, choisir le mode SSH de A, détecter le routeur et saisir la phrase secrète de la clé si nécessaire. En cas de divergence de clé hôte, interrompre la procédure.
3. Ouvrir **Sauvegarde → Calibration Wi-Fi → Sauvegarder le Wi-Fi de A**. Attendre le message de vérification. Le dossier courant de l’appareil reste sélectionné. Un sous-dossier privé `UltraWRT-WiFi-AAAAMMJJ-HHMMSS.nosync` contient les deux fichiers et `calibration.json`.
4. Déconnecter le routeur. Choisir **Vérifier la calibration hors ligne** et sélectionner ce sous-dossier. Tester aussi la copie conservée sur un second support privé avec les mêmes protections d’accès.

**Données sensibles.** Les fichiers peuvent contenir des identifiants radio propres à l’exemplaire. Le manifeste associe leurs empreintes à la clé publique SSH de A via son empreinte. Ne publier ni les données ni le manifeste. Le suffixe .nosync ne bloque pas tous les clients de synchronisation. Les fichiers sont en clair sur le disque choisi. Préserver les permissions privées lors d’une copie.

## Contrôles et limites

| Fichier local | Copie vérifiée sur A | Domaine PCI utilisé par mt7915e |
|---|---|---|
| `e2p-2g.bin` | `/mnt/vendor/nvcfg/e2p-2g` | 0001 |
| `e2p-5g.bin` | `/mnt/vendor/nvcfg/e2p-5g` | 0000 |

Le [service telstra-data](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/files/usr/sbin/telstra-data) compare les copies en RAM aux originaux au démarrage. Le [service Wi-Fi](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/files/usr/sbin/telstra-wifi) établit la correspondance PCI. Desktop contrôle l’identité, le montage racine et l’état A/B, la présence du témoin de préparation, le montage tmpfs, les protections p39 à p41 et les chemins fixes. Il ne monte aucune partition et ne lit pas le répertoire complet.

Les deux fichiers doivent être distincts, réguliers et non uniformes. La [référence amont](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/ram/ram-switch.sh#L34) exige 131 072 octets par fichier et les octets initiaux 15 79 en hexadécimal. Le logiciel compare les SHA-256 avant le transfert, après la lecture en mémoire et après le transfert, puis relit les fichiers locaux. Les deux [fichiers tiers de 3 776 octets](https://github.com/dotywrt/mt6890-wifi/tree/main/files/lib/firmware/mediatek) n’ont pas le format complet attendu. Ne pas les compléter, les renommer ou les utiliser comme secours.

Le contrôle hors ligne utilise exclusivement les noms locaux fixes et compare au manifeste. Il détecte les altérations accidentelles. Une personne capable de remplacer simultanément le manifeste et les données pourrait fabriquer un nouvel ensemble cohérent. L’empreinte SSH identifie la clé de l’installation et peut changer après reconstruction. Ce contrôle ne prouve ni la qualité radio ni l’intégrité d’un système déjà compromis.

Aucune restauration automatique ou écriture de calibration n’est fournie. En cas d’erreur, garder la dernière sauvegarde vérifiée et ne jamais reprendre un dossier partiel comme référence. Les [tests](../tests/test_calibration.py) emploient des données synthétiques. Sur un appareil réel, comparer deux exports successifs du même boîtier et vérifier hors ligne une copie, sans modifier les originaux.

## English quick guide

Use Desktop Beta 6 with the correct private device folder, a direct LAN connection and pinned slot A SSH credentials. Choose **Backup → Back up Wi-Fi from A**. Keep the new `UltraWRT-WiFi-*.nosync` subfolder on encrypted local storage. Disconnect the router and select **Verify calibration offline**. Both radio files and the local manifest are private and unencrypted. Never upload them to an issue. The export is read-only on the router, requires the checked RAM copies on A and cannot restore data. It does not replace the full backup from B.
