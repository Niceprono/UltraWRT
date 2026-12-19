# Récupération et limites du secours

**Migration depuis Linux 6.12.118.** Conserver le lot privé et la clé d’hôte du système installé pour l’identifier avant le [retour sur B](Deploiement-612.md). Préparer une nouvelle image A sous 6.12.122. Le contrôle de version interdit de confirmer une nouvelle installation sous 6.12.118. Si la confiance dans une clé est en cause, appliquer les [mesures de révocation](Update-trust.md#révocation-durgence).

**Une sauvegarde vérifiée ne garantit pas la récupérabilité.** Préparer le secours avant toute écriture. Le chargeur doit encore lire la table de partitions et les métadonnées. L’[historique](Essais.md) confirme un retour volontaire réussi sur un exemplaire. Aucune panne forcée de cette branche n’a été reproduite.

| Zone | Usage | Action attendue |
|---|---|---|
| p1, misc | Sélection A/B | Lecture de 16 octets depuis 2048. Seuls les huit derniers à partir de 2056 sont modifiés lors d’un changement d’état. |
| p26, p28 | boot_a, rootfs_a | Images privées de 32 et 256 Mio. Réécriture de l’overlay possible. Sauvegarder la configuration avant mise à jour. |
| p27 | rootfs_sig_a | Préservée. Aucune instruction de remplacement. |
| p39, p40, p41 | boot_b, rootfs_sig_b, rootfs_b | Hors cible. Vérifier p39, p40 et la partie immuable SquashFS de p41 par rapport à la même sauvegarde. L’overlay B peut changer lors d’un démarrage vendeur. |
| Autres partitions et zones de démarrage | Chargeur, radio, étalonnage, clés et données propres au boîtier | Aucune écriture. Ne jamais copier depuis un autre exemplaire. |

## Décider selon l’état observable

- **Avant la sélection de A** — si une empreinte, le montage, un transfert ou une relecture échoue, interrompre la procédure. Ne lancer ni essai ni engagement. Si B fonctionne encore, préserver la session, les preuves privées et les sauvegardes. Vérifier l’état du support et des métadonnées.
- **Pendant une écriture de misc** — si la relecture est ambiguë, ne pas redémarrer, ne pas couper le courant et ne pas relancer la commande. Faire analyser l’état sur place. Une seconde écriture spéculative peut supprimer une voie de secours.
- **A démarre et reste joignable** — garder le LAN isolé. En cas d’échec de santé, refuser l’engagement. Pour évaluer un retour volontaire, utiliser les variables du [guide](Deploiement-612.md) puis `DRYRUN=1 ./integration/slotA-ipv6-trial.sh back`. Le vrai `back` modifie p1 et redémarre. Il exige un état A reconnu et un accès SSH par clé. Il ne restaure aucun contenu de partition.
- **A ne répond plus** — vérifier câble LAN Gigabit, interface et nouvelle adresse locale. Garder les clés épinglées. Le mécanisme d’essai unique prévoit une priorité B après consommation de l’essai et redémarrage. Un blocage précoce, un compteur non consommé ou une corruption peuvent l’empêcher. Ne pas enchaîner les coupures de courant.
- **B de nouveau joignable** — vérifier sa clé d’origine, le montage /rom sur p41, les métadonnées et les empreintes. Garder SIM et WAN déconnectés et [désactiver le Wi-Fi du vendeur](../SECURITY.md#retour-sur-b--wi-fi-du-vendeur). Ne pas confondre `kernel-restore`, qui recopie p39 vers p26, avec une restauration complète de A. Son usage sur des versions différentes n’est pas validé.
- **A et B injoignables** — arrêter les tentatives. Aucun parcours grand public éprouvé de réparation du chargeur, de programmation eMMC ou de restauration intégrale n’est fourni. Rechercher une assistance adaptée à la révision exacte. Ne communiquer ni clés, ni sauvegardes, ni journaux bruts.

## Piste USB, non testée par UltraWRT

**Ne jamais relier deux ports USB-A par un câble USB-A vers USB-A.** Le port hôte du modem fournit du 5 V sur VBUS, commandé par le GPIO 41. Une mise en tension retardée reste dangereuse. Les [observations de dpusta, sections 11 et 12](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/docs/FINDINGS.md#L260-L277) mentionnent des lectures USB et ne valident ni câblage sûr ni écriture de secours.

Un [guide tiers](https://github.com/Ace1337z/aw1000-ultra-unbrick) décrit une tentative de sélection de B avec `mtkclient` et un Download Agent eMMC extrait du micrologiciel de l’appareil lui-même. L’auteur indique que l’agent n’a pas accès en écriture à `boot_a` sur son exemplaire. Changer la sélection suppose que le chargeur et B soient intacts. Cela ne répare ni l’un ni l’autre.

Le [décalage annoncé](https://github.com/Ace1337z/aw1000-ultra-unbrick/blob/main/docs/SLOT-RECORDS.md) est cohérent **uniquement pour la géométrie décrite**. Si p1 débute au secteur 64 de 512 octets, les 16 octets à `0x800` dans p1 se trouvent à `0x8800` sur l’eMMC. Mais l’état « Force slot B » du guide diffère des deux états B reconnus par [Desktop](../desktop/core_engine.py) et [le script d’essai](../integration/slotA-ipv6-trial.sh). Un modem ainsi modifié peut donc être refusé par UltraWRT, même s’il redémarre. Ne pas recopier cet enregistrement ni contourner le refus.

Cette piste reste documentaire. Aucun essai USB en écriture n’a été réalisé par UltraWRT et Desktop ne propose aucun outil USB de programmation. Si le modem ne démarre plus sur aucun emplacement, demander un diagnostic matériel avant tout branchement ou toute intervention sur l’eMMC.

## Réglages temporaires

Le [profil RPS](Network.md) et l’[essai radio](Mobile.md) disposent de retours séparés. Vérifier le résultat de chacun depuis Ethernet. Une coupure de courant ou un arrêt forcé peut empêcher le nettoyage. L’échec d’une restauration radio ne justifie pas de modifier les métadonnées A/B. La variante [GRO](CCMNI.md) est réversible dans les sources avant reconstruction.
