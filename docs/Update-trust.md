# Mises à jour et gestion des clés

**Aucune mise à jour autonome du noyau depuis le routeur n’est fournie.** L’assistant Desktop prépare une opération locale sur A avec passage par B. Le téléchargement ne donne aucune autorisation d’installer. La distribution publique doit exclure les images personnalisées, les clés privées, les sauvegardes et les composants dont la redistribution n’est pas autorisée.

## Qui atteste quoi ?

| Objet | Vérification existante | Limite |
|---|---|---|
| [Kit noyau](Build.md) | Signature OpenSSH du fichier `SHA256SUMS`, identité `ultrawrt`, espace `ultrawrt-kernel-v1`. La clé de publication Ed25519 est choisie indépendamment dans `allowed_signers`. Le kit lie la carte, A, le noyau et les sources. | Un kit signé ancien reste signé. Exiger aussi la révision UltraWRT attendue avec `--stage` et `--revision`. Un artefact CI sans signature n’est pas directement utilisable comme kit de confiance. |
| Modules Wi-Fi | Le [vérificateur](../tools/release/bundle.py) contrôle les signatures CMS avec le certificat inclus dans le kit authentifié. Linux impose les signatures de modules. | La clé de compilation est éphémère. Changer les modules impose de conserver un ensemble cohérent avec le noyau et le certificat. |
| [Lot privé Desktop](Alpha-3.md) | Le [contrôle Ed25519](../desktop/alpha3.py) vérifie un manifeste canonique qui lie Meteor2, A, le manifeste précédent, la séquence suivante, les versions Linux et OpenWrt, les empreintes des images et celles des clés publiques d’administration et d’hôte. La clé hôte de A doit changer. | Le format impose 32 Mio pour le démarrage et 256 Mio pour la racine. Les tailles sont contrôlées par le code. La séquence repose sur l’historique local et la correspondance avec le système installé. Aucun compteur matériel anti-retour n’est garanti. |
| Accès SSH | La clé d’administration autorise l’accès et la clé hôte authentifie le routeur. Conserver la référence de B séparément de celle de A. | Ces clés ne servent jamais à signer un kit ni à autoriser une publication. Une image privée contient la clé hôte de A. Un B compromis peut y avoir accès lors du transfert. |

## Contrôle de la cible Desktop

Une compilation locale réussie inscrit la version d’OpenWrt imposée par le durcissement dans `images.json`, avec les empreintes des images. Le dossier local doit rester de confiance. Desktop vérifie ces métadonnées avant simulation et écriture, sans extraire à nouveau le SquashFS. La simulation lie son accord au contenu exact du manifeste. Pour un lot reçu, la signature interne couvre également la version d’OpenWrt. Un ancien dossier est accepté comme source de migration uniquement lorsqu’il correspond au système installé.

Avant de rendre A permanent, Desktop relit aussi `DISTRIB_RELEASE` dans `/rom/etc/openwrt_release` sur A. En cas d’écart, conserver le dossier initial et consulter [la procédure de secours](Recovery.md). Le retour sur B reste indépendant de cette vérification.

## Rotation planifiée

1. Tenir hors du dépôt un registre des clés **publiques** autorisées par rôle avec leur empreinte SHA-256, la date de début, la date de retrait et les versions concernées. Conserver les clés privées de signature distinctes, protégées par phrase secrète et hors des appareils, des dossiers de réception et de la CI.
2. Créer la nouvelle paire sur un poste de confiance. Vérifier son empreinte publique avec `ssh-keygen -lf "$NOUVELLE_CLE_PUBLIQUE"` depuis un second poste. Communiquer la transition par un canal indépendant du téléchargement, en précisant l’ancienne empreinte, la nouvelle et la première révision visée. Pour un lot privé, réserver ces informations au propriétaire.
3. Désarmer les sessions Desktop. Pour un kit, préparer un nouveau fichier `allowed_signers` suivant [la procédure de vérification](Build.md), avec la seule nouvelle clé autorisée pour ce rôle. Pour les lots privés, sélectionner la nouvelle clé publique externe dans l’assistant. La clé d’administration du modem reste inchangée lors de cette rotation.
4. Tester hors ligne un lot signé par la nouvelle clé et vérifier le refus d’un lot signé par la clé retirée. Contrôler séparément la révision ou la séquence et les empreintes. Après validation, remplacer les références sur tous les postes et retirer l’ancienne clé de la production. Ne conserver les anciennes clés publiques que pour l’audit, dans une archive distincte des clés actives.

## Révocation d’urgence

- Suspendre les distributions, désarmer les sessions et isoler les lots reçus depuis le dernier état fiable. Identifier les versions et les postes exposés. Si une écriture est déjà engagée, ne pas couper l’alimentation. Suivre les [consignes de secours](Recovery.md).
- Annoncer l’empreinte révoquée par un canal indépendant. Retirer immédiatement les autorisations sur chaque poste, y compris les copies de `allowed_signers`. Aucun service de révocation automatique ne protège un poste resté hors ligne. Ne pas accepter une clé de remplacement sur la seule foi d’une signature de la clé compromise.
- Vérifier sur un poste sain les sources, les outils de vérification, les clés concernées et les versions installées. Reconstruire les lots depuis une base de confiance puis appliquer les contrôles de rotation. Ne pas simplement signer à nouveau les fichiers suspects. Si l’incident touche une clé d’administration, une image ou un secret de transport, traiter aussi ces accès séparément.

## Pourquoi conserver la mise à jour supervisée

Le [gestionnaire amont de p28](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/openwrt612/files/lib/upgrade/platform.sh) vérifie notamment une somme interne et la concordance du module `mt7915e`. Il ne couvre ni la signature d’un couple p26 et p28 ni l’essai de démarrage via `misc`. L’archive intermédiaire amont est créée avant le durcissement UltraWRT. **Ne pas l’installer avec le menu de mise à jour générique.**

Lors d’une mise à jour autonome depuis A, le système en cours d’exécution serait aussi celui à remplacer. B doit rester disponible au titre du secours vendeur. Une panne pendant le remplacement de A peut laisser le noyau et la racine incompatibles alors que le chargeur sélectionne encore A. Une signature valide ne protège pas contre cette interruption.

L’assistant actuel vérifie le lot, passe par B, recontrôle les images et prépare un essai unique de A. Le [garde de démarrage](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7b23443897ffd5282b7848933e825eb063/full/files/usr/sbin/bootguard-ok) vérifie toutes les cinq secondes le stockage, le réseau local et plusieurs services pendant 90 secondes par défaut. Ce délai est configurable. Il ne mesure ni la continuité de la 5G ni l’accès effectif d’un poste par SSH. Desktop attend les marqueurs de démarrage, vérifie aussi l’identité, la santé locale, le noyau, les contenus immuables et la réponse de LuCI avant de confirmer l’essai. Le seul écoulement du délai ne doit pas déclencher une confirmation.

Avant d’ajouter une commande de mise à jour sur le routeur, il reste à démontrer une exécution indépendante des partitions réécrites, le maintien d’une voie d’administration, la vérification finale du lot dans cet environnement, la protection de la séquence après réinitialisation et la reprise après interruption à chaque étape. Une simulation ne valide pas le comportement du chargeur réel.
