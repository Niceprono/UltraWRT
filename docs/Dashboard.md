# Tableau de bord UltraWRT

Ouvrir **Réseau → UltraWRT** dans une session LuCI locale authentifiée. La route reste `admin/network/telstra-cellular`. Le menu classique reste disponible. Le module remplace la vue mobile dans le correctif produit par [preparer.py](../integration/preparer.py). Il n’ajoute aucun serveur Web, compte, ou service de télémétrie.

La vue suit le thème clair ou sombre du navigateur à l’ouverture. Les commandes de langue et de thème changent l’affichage sans faire relire le modem. Les boutons sont accessibles au clavier. Choisir **Suivi · 10 s** pour interrompre les lectures périodiques, ou **Actualiser** pour lire une fois. L’horaire indiqué est celui du navigateur. Une lecture longue peut décaler la suivante. Les mesures manquantes apparaissent sous forme de tirets. Un échec du RPC masque les valeurs et interrompt les calculs de variation.

## Les onze sections

| Section | Interprétation et limites |
| --- | --- |
| Vue d’ensemble | Le lien actif de l’interface WAN ne démontre pas la disponibilité d’Internet. La qualité est une indication basée sur le SINR NR, à défaut LTE. Le nombre de baux DHCPv4 inclut parfois des appareils partis et exclut les adresses fixes. |
| Mobile | État de la SIM, opérateur déclaré ou code réseau, accès radio annoncé, bandes, puissance et qualité, canaux, PCI et porteuses LTE si renseignés. Le modem peut rapporter un mode sans connexion utilisable. La 5G SA reste à confirmer. Une cellule voisine ne prouve aucune agrégation. Le Cell ID reste indisponible. L’APN se configure dans LuCI classique si le protocole Telstra et les droits sont présents. Les essais disposent de leur propre onglet. |
| Radio | Bandes LTE et NR et sélection d’une cellule par canal et PCI. [Conditions et limites](Mobile.md). |
| Placement | Mesures instantanées et moyennes glissantes de la radio choisie. Les mesures n’ouvrent aucune connexion vers un serveur de test. |
| Wi-Fi | Nom, mot de passe, pays et arrêt du Wi-Fi sur les deux bandes, après confirmation et sans console. Raccourcis vers les radios, stations, canaux et zones de pare-feu de LuCI. L’image durcie peut n’exposer aucune radio configurée. Aucun réseau invité n’est créé. |
| Réseau local | État observé des interfaces et renvois vers les réglages natifs accessibles dans le menu LuCI. Les fonctionnalités disponibles dépendent des paquets et des droits locaux. |
| Statistiques | Historique de la page, débits et SINR, volumes partiels du jour et du mois, douze dernières transitions WAN observées vers l’état inactif. Aucune collecte en arrière-plan après fermeture. Pas de mesure de latence, de perte ni de facturation par appareil. |
| Système | Linux, OpenWrt, durée de marche, emplacement actif annoncé au démarrage, ressources et températures. Le drapeau de démarrage ne garantit pas que le secours est utilisable. Les raccourcis évitent le flash générique. |
| Captures | Chronologie ECELL ou lecture expérimentale des porteuses CAINFO enregistrées. Pas de nouveau relevé périodique dans cet onglet. |
| SMS | Seuls les compteurs sont actualisés. **Afficher les SMS** appelle `telstra-cell.inbox` (groupe `ultrawrt-inbox`). Les messages disparaissent en quittant l’onglet. Le modem peut les marquer comme lus. La suppression exige une fenêtre locale. |
| [Shield](Shield.md) | Filtrage DNS sur A. Lecture par `ultra-shield.status`, demande confirmée par `ultra-shield.submit`. AdGuard Home est réservé à la vue Pro. |

La consultation du modem utilise `telstra-cell.status`. La confirmation peut déposer une proposition unique via `ultra-radio.trial` si une console locale a ouvert la fenêtre correspondante. `ultra-radio.wifi` règle uniquement le Wi-Fi, sans fenêtre, car la même session root peut déjà le modifier dans LuCI. Les liens vers les écrans classiques dépendent du menu fourni par `ui.menu.load()` et des routes statiques de LuCI. Les destinations ont leurs propres autorisations et peuvent modifier le routeur. Les chaînes du modem et des comparaisons sont insérées comme texte. Aucun champ SIM nominatif, clé ou adresse réseau ne figure dans les séries exportées.

## Explorer les cellules et les porteuses

Pour la démo hors ligne, lancer `python3 -IB tools/dashboard-demo.py ../captures.html --captures` puis ouvrir le fichier. Les huit notifications simulées montrent des changements aux positions 2, 5 et 7. Cliquer sur une colonne pour rejoindre la notification ou sur **Changement** pour passer à la prochaine transition. Sur petit écran, faire défiler la chronologie horizontalement. **Dessertes** masque les autres observations. Les deux lignes représentent la 4G en vert et la 5G en bleu. Les intervalles entre les mesures sont inconnus.

**Ouvrir une capture** lit le fichier en mémoire. La section **Captures** ne lance aucune requête. Une lecture LuCI déjà en cours peut se terminer. En quittant l’onglet ou en choisissant **Effacer**, la vue abandonne les données importées. Elles restent séparées des réglages radio, de l’historique, des emplacements et des exports. Les fichiers originaux peuvent contenir des identifiants sensibles, même si la vue ne les affiche pas.

### Données acceptées

Le lecteur accepte un fichier binaire d’au plus 1 Mio et 128 messages complets d’un seul type. En-tête de 16 octets, identifiant à +10 et longueur utile à +14. Types et longueurs sur 16 bits en petit-boutiste. Champs intégrés de longueur non nulle alignés sur huit octets. Un compteur ou une longueur incohérente dans une liste décodée provoque le rejet du fichier. Les journaux texte, références indirectes et réponses GET_BASE_STATIONS sont exclus.

| Format | Données présentées | Limites |
|---|---|---|
| ECELL `0x4410` | Cellules LTE et NR, bande si disponible, canal, PCI et rôle. Pour UMTS, nombre d’entrées uniquement. | 20 entrées cumulées par notification. Le PSC UMTS ne sert jamais de PCI. |
| CAINFO `0x440b` | Nombre de porteuses descendantes par technologie, bande, canal et PCI. | Format expérimental. 64 entrées au total, liaisons montantes comprises. Aucun identifiant de cellule ni voisinage. |

Pour ECELL, le champ `state` à 1 signale une desserte selon le logiciel vendeur. Zéro suggère une voisine. Les autres valeurs restent explicites. Les repères locaux C01, C02… utilisent la technologie, le code opérateur numérique et l’identité de cellule complète, sur 64 bits en NR. La présence compte chaque notification une seule fois par identité, quel que soit le rôle. Un même PCI peut être réutilisé. Le changement de desserte exige une seule desserte identifiée de chaque côté, dans deux notifications consécutives de la même technologie. Les changements de bande ou de PCI seuls ne suffisent pas. Une capture ne prouve ni verrouillage, ni agrégation, ni mode SA ou NSA.

CAINFO réutilise certains numéros de champs ECELL avec un autre sens. Les compteurs descendants LTE et NR occupent un octet aux types `0x0100` et `0x0102`. Les listes correspondantes `0x0104` et `0x0106` ont des entrées de 24 octets. Ces positions sont déduites du logiciel sauvegardé. Seul le cas UMTS a été vérifié avec une capture réelle de l’AW1000. Les essais 4G, 5G et CAINFO utilisent des simulations.

### Vue Mobile

La section **Mobile** trie les observations par puissance RSRP décroissante dans chaque technologie et affiche la qualité RSRQ si elle est disponible. Les barres RSRP utilisent la plage graphique −140 à −44 dBm. Une puissance manquante reste inconnue. La liste `ecell.observations` du statut est réservée à l’affichage. Elle conserve aussi la première entrée ECELL quand ECSQ ne fournit aucune puissance NR. Les couples canal et PCI importés ou présents uniquement dans cette liste ne créent aucune nouvelle option de verrouillage.

Le lecteur de statut distingue l’absence de réponse, une liste vide, plusieurs réponses, un format inconnu et les groupes de 13 champs de type 2 observés sur l’AW1000. Ces derniers ne donnent aucun canal 4G ou 5G. Les listes LTE et NR attendent 15 champs par entrée. Aucune commande modem supplémentaire n’est nécessaire.

## Comparer les emplacements

1. Choisir LTE ou NR, déplacer le routeur et garder la même orientation.
2. Choisir **Relancer la mesure**. Attendre au moins trois lectures complètes, de préférence six. Une mesure manquante, un changement de bande ou de PCI renseigné, ou une interruption de la série rompt la fenêtre de calcul.
3. Nommer l’emplacement avec un repère neutre comme « A » puis choisir **Enregistrer ici**. Répéter à un autre endroit. La comparaison conserve les six dernières lectures complètes au maximum sous forme de moyennes et d’écart type de population du SINR en dB. Elle ne prouve pas la stabilité sur une journée.
4. Comparer à technologie, orientation, trafic et heure similaires. Un SINR élevé et peu variable est préférable. Les seuils visuels de 0, 10 et 20 dB sont indicatifs, sans garantie de débit. À SINR proche, comparer aussi le RSRP et le RSRQ. La sélection ne change ni la bande ni la cellule.
5. Sur un ordinateur partagé, effacer les comparaisons avant de partir. Le navigateur conserve au plus douze résumés dans `ultrawrt.places.v1`, avec nom, radio, nombre de points, moyennes et dispersion. Ce stockage est partagé par les pages de même origine, y compris si plusieurs routeurs empruntent successivement le même port de tunnel. La préférence de langue reste dans `ultrawrt.language`. Aucun de ces choix n’écrit sur la mémoire flash du routeur.

## Calculs et export

- Le graphique utilise jusqu’à 60 lectures et le CSV jusqu’à 180 lectures réussies en mémoire. Une fermeture de la page efface l’historique. Le CSV contient l’heure UTC et des nombres uniquement. Un champ vide indique une valeur manquante.
- Débit en Mb/s = différence des octets × 8 / secondes écoulées / 1 000 000. Les intervalles valides exigent deux compteurs cohérents sur la même interface active, un écart de 1 à 30 secondes et une durée WAN compatible. Il s’agit de trafic constaté, sans téléchargement de mesure ni estimation de la capacité maximale.
- Les volumes du jour et du mois additionnent les différences valides dans la même période locale. L’intervalle à cheval sur deux périodes est écarté du total correspondant. Une lecture manquée peut masquer une coupure. Aucun chiffre ne permet d’estimer avec certitude le solde du forfait.
- Le CPU exprime la fraction des ticks totaux hors repos et attente d’E/S entre deux lectures. Pour la RAM et `/overlay`, la fraction indisponible vaut 1 moins le rapport entre disponible et total. Seul le volume de la couche inscriptible est concerné.

## Contrôles reproductibles hors matériel

Depuis la racine, exécuter `node integration/test-luci.cjs` pour vérifier l’ACL, les relevés simulés, le calcul et les erreurs. Pour le rendu, installer Playwright dans un environnement de test distinct, puis utiliser le binaire Chromium disponible. L’option `LUCI_CSS` accepte le chemin local de la feuille de style Bootstrap de LuCI. L’option `UI_SHOTS` accepte un dossier temporaire existant pour les captures de simulation.

```sh
CHROMIUM=/usr/bin/chromium node tests/ui/dashboard.cjs
```

Essai hors matériel avec Playwright, Chromium 156.0.8078.79 et la feuille Bootstrap locale de LuCI. Les 88 combinaisons des onze sections, quatre largeurs (320, 390, 768, 1280 px) et deux langues ont passé les vérifications de largeur et de contenu. Le test exerce aussi l’activation clavier, la sélection des liens, l’enregistrement et l’effacement locaux, l’échappement du texte et le téléchargement CSV. Un bandeau distingue les données fictives dans ces captures.

Ces essais remplacent le menu, les lectures périodiques et le RPC par des doubles locaux. Il reste à valider le chargement avec LuCI complet, l’expiration de la session, les affiliations radio, le débit des compteurs CCMNI, le coût des lectures AT et la stabilité de la page sur le matériel. En cas de doute, suspendre le suivi et revenir au menu LuCI classique.

## Essayer la vue sans routeur

Depuis la racine, lancer `python3 -IB tools/dashboard-demo.py ../simulation.html` puis ouvrir le fichier local. Le générateur inclut le JavaScript réel de la vue et un service simulé. Les graphiques et compteurs sont fictifs, l’horloge avance par pas de dix secondes par lecture et les comparaisons disparaissent à la fermeture. Les liens de configuration LuCI sont absents. Ne pas utiliser l’export de cette simulation comme relevé matériel.
