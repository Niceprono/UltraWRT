# Emplacements A/B en lecture seule

Dans **LuCI → Réseau → UltraWRT → Mode Pro → Système**, choisir **Lire les emplacements**. Cette fonction vise exclusivement le système UltraWRT démarré sur A. L’interface du vendeur sur B ne fournit pas cet outil.

- **A actif** indique que la ligne de démarrage et le montage de `/rom` correspondent à A. La priorité dans `misc` peut différer si un changement est prévu au prochain démarrage.
- **Priorité, essais restants, succès enregistré** décrivent les indicateurs de chaque emplacement. Le succès enregistré suspend normalement le décompte des essais. Un essai avec zéro tentative restante peut encore être en cours. Un redémarrage anormal peut suivre un chemin différent. Aucun indicateur ne prouve que B démarrera.
- **Protection de B** vérifie les attributs de lecture seule des partitions p39, p40 et p41. Si la protection reste incertaine, arrêter le déploiement et vérifier les [conditions de secours](Recovery.md).
- **Calculer les SHA-256 de démarrage** lit sur demande les 32 Mio de `boot_a` (p26) et les 32 Mio de `boot_b` (p39), puis relit les indicateurs. Comparer avec les empreintes d’une sauvegarde de confiance du même appareil ou de son image privée. Garder les empreintes privées. Le système actif peut renvoyer des résultats erronés s’il a été compromis.

Les lectures utilisent une autorisation rpcd limitée aux méthodes `ultra-slots.status` et `ultra-slots.fingerprints`, sans paramètres. Le relevé porte l’heure du navigateur. Il disparaît en quittant le panneau ou le mode Pro. Le suivi périodique ne relance aucune lecture de partition. Une expiration du délai de calcul, un changement de l’enregistrement entre les lectures ou une erreur de lecture invalide le résultat complet. La méthode ne calcule pas les empreintes intégrales de `rootfs`. Ces deux partitions représentent 512 Mio et la zone modifiable de A évolue après installation. Desktop compare séparément le préfixe SquashFS.

## Portée des contrôles

Le [service](../integration/slots/ultra-slots) contrôle les deux identifiants DTS, l’architecture, les partitions eMMC, les numéros de périphériques et le montage de A. Il lit 16 octets dans `misc` à l’offset relatif `0x800`. Il accepte uniquement les enregistrements connus du [script d’essai](../integration/slotA-ipv6-trial.sh). Chaque entrée contient la priorité, le compteur, le succès et un dernier octet que l’interface n’interprète pas. Les données brutes et les chemins des périphériques restent hors des réponses.

Les changements de priorité, la confirmation de A et le redémarrage restent hors de LuCI. Confirmer un essai peut supprimer le retour automatique. Une erreur dans `misc` peut rendre les deux voies d’administration inaccessibles. Conserver les contrôles du poste externe, les sauvegardes et l’accès Ethernet de secours.

## Validation

`python3 -IB tests/test_slots.py` exerce les états reconnus et les refus sur des fichiers fictifs. `node integration/test-luci.cjs` vérifie le parcours en français et en anglais, y compris les erreurs, les droits et l’absence d’enregistrement dans les préférences. Les tests Chromium utilisent des réponses simulées. Sur un second Meteor2, comparer les valeurs avec un relevé indépendant en lecture seule, vérifier la durée du calcul sur eMMC et contrôler que l’ACL ne donne aucun accès d’écriture. Ne jamais publier les empreintes dans un rapport d’appareil.

Voir chez dpusta les [observations sur les emplacements](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/docs/FINDINGS.md) et la [logique d’essai](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/upgrade/slotA-trial-mac.sh).
