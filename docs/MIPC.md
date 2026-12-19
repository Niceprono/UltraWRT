# Diagnostic opérateur et étude MIPC · bêta 6

## Lire le diagnostic

Dans **LuCI → Réseau → UltraWRT → Mobile**, la rubrique **Diagnostic opérateur** combine les résultats de la dernière interrogation. Le réseau qui dessert la SIM peut différer de la marque du forfait. En Suisse, 22802 désigne Sunrise. Voir Sunrise avec un abonnement Lebara ne permet pas de déduire un changement d’abonnement, une itinérance ou un verrouillage.

| Observation | Interprétation | Vérification conseillée |
|---|---|---|
| PIN ou PUK SIM | La carte demande un code | Consulter le support SIM ou l’opérateur. Aucun essai de code automatique. |
| Code réseau, sous-réseau, fournisseur ou entreprise | Le modem signale explicitement une demande de personnalisation | Contacter le fournisseur d’origine. Ne pas essayer le PIN de la SIM. |
| Aucun code demandé avec cette SIM | Le modem a répondu READY | Cela ne permet pas de certifier le fonctionnement avec une autre SIM. |
| Refus LTE ou 5G | Échec d’enregistrement sur l’accès indiqué | Relever l’accès refusé et, si disponible, le numéro de cause LTE. Vérifier couverture, contrat et autorisations réseau. |
| SMS seuls ou urgences seules | Service limité signalé via MIPC | Contrôler la couverture et le service de données. La voix et les appels d’urgence ne sont pas validés sur ce routeur. |
| Enregistré sans données | L’enregistrement et la liaison IP sont deux étapes distinctes | Vérifier l’APN Internet, la politique d’itinérance et les erreurs de netifd. |
| Liaison active | L’interface mobile a un chemin IP local cohérent | Le diagnostic ne teste ni la joignabilité Internet, ni le DNS, ni le débit. |
| Résultats contradictoires ou inconnus | Lectures asynchrones, changement de réseau, canal occupé ou format inconnu | Attendre une autre lecture avant de changer les réglages. |

Le statut de double connectivité DCNR concerne l’accès 4G/5G. Il ne prouve aucun verrouillage de SIM. Un refus sur la 5G peut coexister avec un service LTE fonctionnel. Une cellule verrouillée par un réglage radio relève d’un mécanisme distinct.

## Sources examinées et décisions

Étude statique du [dépôt dotywrt/mipc-wan au commit 4c789bdb](https://github.com/dotywrt/mipc-wan/tree/4c789bdb54b8516fa13b4dcdc41f75c9241d6717). Inventaire Git complet, lecture ciblée de fichiers de données et inspection des trois archives gzip ci-dessous. Le code tiers n’a pas été lancé. Les images modem et DSP n’ont pas été installées ni auditées au niveau binaire.

| Source | Constat | Décision UltraWRT |
|---|---|---|
| [EAU_UPDATE_INFO](https://github.com/dotywrt/mipc-wan/blob/4c789bdb54b8516fa13b4dcdc41f75c9241d6717/EAU_UPDATE_INFO.txt) | L’auteur indique un modem 81107.7000.00.08.01.27, FG360-EAU-05-13_CFT_V02_B, avec des données MDDB/MCF de SDK 81102.7000.00.05.01.18. | Cette combinaison ne démontre ni compatibilité des structures binaires ni validité des profils sur un second appareil. Conserver les composants de l’exemplaire. |
| `mipc.release.tar.gz` | 13 en-têtes, 7 sources sous src, 13 exemples et des outils Lua. Les en-têtes comportent un avis de propriété MediaTek. Des exemples modifient la radio ou lancent des sessions de données. | Aucun code SDK, exemple, paquet ou certificat importé. Le transport du portage lit déjà la bibliothèque locale via [telstra-at](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/full/at/telstra-at.c). |
| Messages système et réseau | La requête AT et le champ de texte 0x8100 concordent avec les appels du lecteur amont. Le SDK distingue l’état de la carte, l’enregistrement général, l’itinérance, les échecs de session et les services limités. | Lire uniquement les valeurs textuelles autorisées des commandes existantes. Aucun décodage direct des structures mémoire, aucun nouveau client concurrent. |
| Personnalisation et SMS | Le SDK distingue les demandes de personnalisation réseau, sous-réseau, service et entreprise du PIN de la SIM. Il décrit aussi des messages d’envoi de SMS et des champs sensibles tels que l’ICCID. | Un symbole dans le SDK ne démontre pas une API utilisable sur le firmware installé. Pas d’envoi de SMS, de lecture d’identifiants supplémentaires, de modification d’IMEI ou de déverrouillage. |
| `MCF_OTA_FILES.tar.gz` et `MDDB.MCF.ODB.tar.gz` | La première contient des profils opérateur et métadonnées, la seconde un dictionnaire XML. | Aucun remplacement de profil, d’image radio, de base modem ou de données de calibration. |
| `mddata` | 507 fichiers de profils APN, 219 entrées de fichiers PLMN et 32 fichiers sous cacerts. [Le profil 228_02](https://github.com/dotywrt/mipc-wan/blob/4c789bdb54b8516fa13b4dcdc41f75c9241d6717/mddata/apncfg/228_02.conf) contient uniquement IMS. | Conserver la table PLMN locale. Un profil IMS ne fournit pas à lui seul l’APN Internet du forfait. Ne jamais changer l’APN d’un MVNO à partir du seul réseau de service. |

## Comportement vérifiable

- [Backend rpcd](../integration/racine/usr/libexec/rpcd/telstra-cell) et [vue LuCI](../integration/racine/www/luci-static/resources/view/telstra/cellular.js). La méthode existante `telstra-cell.status` ajoute `carrierCheck` avec les seules clés `state`, `lock`, `epsReject` et `mipc`. Les permissions et la cadence ne changent pas. Ni journal supplémentaire, ni collecte externe.
- Les réponses `+CPIN`, `+CEREG` et `+C5GREG` sont distinguées par leurs préfixes et, quand il est présent, l’en-tête de la commande émis par telstra-at. Les réponses multiples à une même question ne sont pas départagées arbitrairement. La cause EPS est facultative, seulement en cas de refus dans les modes 3 et 5 avec cause standard de type 0. La cause 5GS a une structure différente et n’est pas extrapolée. Aucun changement du mode de notification. Voir [3GPP TS 27.007](https://www.3gpp.org/dynareport/27007.htm).
- Le statut général vient de l’appel déjà présent à `telstra-cli --show_register_detail`. Un résultat en erreur, un statut absent, multiple ou inconnu ne produit pas de valeur MIPC. Un statut général ne remplit pas les champs LTE et 5GS. La [gestion de l’accès WAN](https://github.com/dpusta/telstra-5g-modem-2/blob/03986f7/openwrt612/files/lib/netifd/proto/telstra.sh) reste à netifd.
- Les outils SSH [ultra-mobile](Mobile.md) et [ultra-selftest](Selftest.md) distinguent les demandes de code. Le rapport anonymisé n’inclut aucun nom de réseau ni numéro de SIM. Ne pas publier la réponse complète de rpcd ou une capture du modem.
- Les [tests synthétiques](../tests/status.py) couvrent Sunrise, les refus, la personnalisation, les contradictions et l’absence de fuite de canaris dans les nouveaux champs. La présence de chaque état sur un vrai FG360-EAU reste à confirmer. Pour les essais, observer une SIM déjà opérationnelle puis une reconnexion ordinaire. Ne pas provoquer un blocage PIN/PUK, une itinérance payante ou une panne pour tester l’interface.
