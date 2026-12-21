# Meteor2 · préparation après la bêta 5 / post-Beta 5 validation

**Branche de développement.** Aucune image publique à flasher. Les téléchargements Desktop bêta 4 ne contiennent pas ces changements. [English below](#english).

## Notes en français

**Ajouts bêta 6** · [Diagnostic opérateur en lecture seule](MIPC.md) et [sauvegarde des calibrations du boîtier depuis A](WiFi-calibration.md). Les scénarios simulés doivent être complétés par un relevé MIPC avec SIM sur Meteor2 et deux sauvegardes identiques de l’exemplaire.

UltraWRT reste un projet libre sous GPL v2 pour ses propres contributions, sans activation ni compte commercial. Le dépôt fournit le code et [les sommes de contrôle](../SHA256SUMS). Les licences amont sont conservées. Les composants privés du modem doivent provenir de l’appareil concerné et restent locaux. Un fichier de sommes de contrôle ne remplace pas une signature de publication.

| Changement | Vérifié hors appareil | À établir sur Meteor2 |
|---|---|---|
| [Portage](Deploiement-612.md) | Correctif appliqué puis inversé sur [03986f7](https://github.com/dpusta/telstra-5g-modem-2/commit/03986f7), 13 entrées et deux archives OpenWrt épinglées. Images antérieures à OpenWrt 25.12.7 refusées ([avis uhttpd](../SECURITY.md)). Détection de fichiers modifiés, du binaire de bandes manquant et de bibliothèques inconnues. | Démarrage de la combinaison UltraWRT, Linux 6.12.122 et OpenWrt 25.12.7 avec les composants du second boîtier. |
| [Stockage et secours](Recovery.md) | Deux tailles eMMC simulées. Refus des décalages, doublons, recouvrements et erreurs de nom. Position de sauvegarde GPT calculée sur l’appareil. | Une autre empreinte de libubus est admise. L’empreinte de la partie immuable de B reste obligatoire dans Desktop. Toute B inconnue bloque l’installation. |
| [Diagnostic](Selftest.md) et [vue A/B](Slots.md) | Rapports sur données simulées, autorisations de lecture, décodage de misc et empreintes de démarrage à la demande. | Comparer au relevé privé et vérifier les protections de B. Ne pas confirmer un démarrage à partir du seul rapport. |
| [Mobile](Mobile.md) et [SMS](Dashboard.md) | Essais guidés réversibles, interruptions, réponse de la sonde et retour arrière simulés. Les lectures périodiques ne consultent plus le contenu des SMS. | Vérifier les bandes réellement utilisées, la restauration après perte de liaison et la lecture explicite de SMS sur une SIM de test. |
| [Compteur](Usage.md) | État local facultatif, seuil d’alerte et transitions WAN sur compteurs simulés. | Mesurer l’écart avec l’opérateur après redémarrage, changement de mois et changement de CCMNI. |
| [Invités](Guest.md) et [double WAN](Wan.md) | Génération UCI hors ligne et diagnostic de routes. | Vérifier deux clients isolés en IPv4 et IPv6, la coupure de toutes les radios, la panne avec route conservée et la reprise du superviseur. |

### Décisions avant publication

- **Conserver B pour le secours.** La pile Wi-Fi du vendeur nécessite une vérification indépendante des correctifs. Utiliser B hors ligne, Wi-Fi éteint. Les sources USB divergent et une mauvaise écriture de misc peut supprimer la voie de retour. Aucune écriture USB proposée.
- **Garder la sélection A/B hors de LuCI.** A est aussi le système qui tourne. Une mise à jour depuis A nécessite un environnement de secours vérifié, une paire noyau et contenu authentifiée et un contrôle de version résistant au retour arrière. [Gestion de la confiance](Update-trust.md).
- **Ne pas ouvrir un réseau invité ni changer les routes automatiquement.** Le bouton Wi-Fi actuel ne couvre pas tous les BSS possibles. Le superviseur mobile gère déjà les reprises. Le réseau mobile peut ne fournir qu’un seul /64. Le mode bridge reste à étudier sur le lien IP brut. La DMZ ne transmet pas une adresse mobile au routeur suivant.
- **Alerter sans couper.** Des échantillons perdus peuvent fausser le quota. Les événements restent locaux. Les transferts externes nécessitent une politique de consentement et de protection des secrets. Aucun envoi de SMS vérifié via les outils MIPC de cette révision. [Extensions](Extensions.md).
- **Garder HE80 et Linux 6.12.122.** Un autre appareil MT6890 ne valide ni 6.18 ni ses pilotes sur Meteor2. HE160 exige des mesures avec clients compatibles et respect du domaine local et de DFS. RJ11, audio, sonnerie et GPS restent à l’étude.

Avant toute publication, exécuter le [protocole matériel](Hardware-validation.md) et lever chaque [P0](Roadmap.md). Vérifier séparément le workflow sur un runner propre, la signature et les droits de redistribution. Les essais antérieurs sur appareil sont datés dans le [journal](Essais.md).

## English

**Beta 6 additions** · [Read-only carrier diagnostics](MIPC.md) and [slot A Wi-Fi calibration backup](WiFi-calibration.md#english-quick-guide). Validate live SIM readings and two matching exports from the same Meteor2 before distribution.

**Development branch only.** There is no public flashable image for this revision. Desktop Beta 4 downloads do not contain these changes. UltraWRT contributions are GPL v2, with no activation or commercial account required. Sources and [checksums](../SHA256SUMS) are public. Original licenses apply. Extract private components locally from the same device. Checksums alone do not authenticate a release.

- The [pinned port](Deploiement-612.md) moves to 03986f7. Off-device tests cover applying and reversing the patch, tool prerequisites, both known libubus hashes and partition checks on simulated 30,547,968 and 20,365,312 sector devices. Desktop still rejects unknown immutable B filesystem contents. A layout match alone cannot establish support.
- New [local diagnostics](Selftest.md) and the [read-only slot panel](Slots.md) use simulated device data in tests. The band guide restores each trial before the next. The dashboard fetches SMS bodies only on request under a separate permission. [Optional usage alerts](Usage.md) record WAN transitions locally. Partial sampling rules out enforcing a hard data cap.
- The [guest generator](Guest.md) and [WAN checks](Wan.md) are planning tools. Isolation, radio shutdown, IPv6 delegation and failover with an intact route need physical tests. Raw mobile IP passthrough is unresolved. SMS sending is unverified and no messages or notifications are forwarded.
- Keep B offline with Wi-Fi disabled for recovery. No USB writer, browser slot changes or in-place A update. Verify recovery, signature trust and downgrade protection before considering these operations. HE160, Linux 6.18, voice and GPS remain research topics.
- No hardware validation of this branch. Require a second Meteor2, [field tests](Hardware-validation.md), clean-runner builds, redistribution review and verified signing before a public release. Previous hardware results apply only to the revisions recorded in [Essais](Essais.md).
