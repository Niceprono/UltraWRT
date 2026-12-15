# CCMNI et le premier paquet TCP après une pause

## Conclusion pour la branche 6.12.122

La pile Linux permet bien qu'un paquet TCP reçu reste en attente après `napi_gro_flush()`. Le scénario suppose un pilote qui injecte des paquets hors d'un cycle de poll NAPI et omet de livrer la liste des paquets terminés. **Le portage utilisé par UltraWRT traite déjà ce cas.** La durée de plusieurs secondes évoquée par BYTE reste à mesurer sur notre matériel. Une première connexion lente ne suffit pas à en déterminer la cause.

Le [commit amont f37fdd7](https://github.com/dpusta/telstra-5g-modem-2/commit/f37fdd7ded48a3ce4028f1203c90f74f6c124cc2) précède notre [révision épinglée](../integration/references.json). Il ajoute deux drainages dans [apply.py, section 31](https://github.com/dpusta/telstra-5g-modem-2/blob/0138e998ad8baaece079ea65aef85bb8138628c6/kernel-port/scripts/apply.py#L1312) et un filet de sécurité global dans [98-ccmni-gro.conf](https://github.com/dpusta/telstra-5g-modem-2/blob/0138e998ad8baaece079ea65aef85bb8138628c6/openwrt612/files/etc/sysctl.d/98-ccmni-gro.conf). Le fichier C brut du portage ne suffit donc pas pour faire le diagnostic. Le [patch UltraWRT](../integration/UltraWRT-6.12.122.patch) conserve ces ajouts. La révision amont suivante examinée, `8aea8f6`, change la validation des fichiers modem, sans modification du chemin RX.

L'auteur amont rapporte dans [STATUS.md](https://github.com/dpusta/telstra-5g-modem-2/blob/0138e998ad8baaece079ea65aef85bb8138628c6/kernel-port/STATUS.md) 15 connexions de 20 à 40 ms sur son owrt15 avec seuil 8. Ses conditions, le témoignage commercial et notre compilation ne remplacent pas un essai sur l'Ultra de l'utilisateur.

## Du modem à la pile IP

Chemins et numéros de lignes relatifs à l'arbre Linux 6.12.122 **préparé**, profil `openwrt`. Sous `drivers/misc/mediatek/` :

1. `eccci/mt6890/ccci_config.h` sélectionne la génération 6297 et le plan de données DPMAIF. Les transports CCIF de contrôle et CLDMA ne sont pas le chemin de données normal ici. Le profil compilé n'active ni CLDMA ni le chemin alternatif MEDMCU. Les constantes d'affinité sous condition MED ne prouvent donc aucune affinité à l'exécution.
2. `eccci/hif/ccci_hif_dpmaif.c` traite le signal de fin de réception dans `dpmaif_irq_cb`, masque l'interruption RX dans `dpmaif_irq_rx_done`, puis programme le tasklet RX0. `dpmaif_rxq0_tasklet` et le repli en workqueue appellent `dpmaif_rx_data_collect`. `dpmaif_rx_start` parcourt les descripteurs. `dpmaif_send_skb_to_net` place les SKB en file, protégée par son spinlock. `NOTIFY_RX_PUSH` réveille le thread consommateur.
3. `dpmaif_net_rx_push_thread` (ligne 841) dépile et appelle `ccci_md_recv_skb` (`eccci/modem_sys.h`, option `USING_BATCHING` inactive). `ccci_port_recv_skb` et `proxy_dispatch_recv_skb` dans `eccci/port/port_proxy.c` choisissent le canal via le champ `netif` de l'en-tête LHIF. `port_net_recv_skb` dans `port_net.c` enlève l'en-tête et appelle `ccmni_ops.rx_callback`.
4. Dans `ccmni/ccmni.c`, `ccmni_rx_callback` reconstruit les métadonnées IP et Ethernet. `ccmni_is_skb_gro` sélectionne TCP directement dans IPv4 ou comme premier Next Header IPv6. Les autres paquets, notamment ICMP, UDP et IPv6 avec un en-tête intermédiaire, passent ici par `netif_rx_ni` redéfini en `netif_rx` dans `include/linux/mtk_ccci_compat.h`. Un ping réussi ne teste donc pas le cas TCP.
5. `CONFIG_MTK_ECCCI_C2K=y` active `ENABLE_WQ_GRO`. Dans `mt6890/md_sys1_platform.c`, la configuration démarre à zéro puis lit `mediatek,modem_capability`, propriété absente du DTS Meteor2 compilé. Les propriétés `cldma_capability` et `dpmaif_capability` sont distinctes. Le bit 0 `MODEM_CAP_NAPI` n'est pas annoncé ici. `modem_sys1.c` transmet la capacité à `port_net_init`. Recontrôler le DT effectif sur le routeur si le chargeur le modifie.
6. CCMNI enregistre la structure NAPI mais conditionne son activation à ce bit. Sous WQ GRO, `ccmni_napi_poll` retourne zéro. Le thread exécute `napi_gro_receive`, puis `ccmni_gro_flush` et enfin `gro_normal_list` (lignes 2058–2060). Le « timer » de 1 ms est un test du temps réel écoulé lors d'une réception. Aucune minuterie autonome ne réveille le processeur à son échéance. À la première réception, il initialise seulement l'horodatage.
7. Quand la file se vide, avant d'attendre, le thread diffuse `RX_FLUSH` via `dpmaif_queue_broadcast_state`, `ccci_port_queue_status_notify`, `proxy_dispatch_queue_status` et `port_net_queue_state_notify`. Les ports réseau DPMAIF utilisent la file RX 0 (`port_cfg.c`). `ccmni_queue_state_callback` force alors `napi_gro_flush(napi, false)` suivi de `gro_normal_list` (2122–2123). Une notification manquante ou un modem en exception restent d'autres scénarios à étudier.

## Ce que Linux garantit

- [net/core/gro.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/net/core/gro.c?h=v6.12.122) distingue la table des agrégats encore retenus et la liste prête à livrer. `napi_gro_flush(false)` termine les agrégats de la table. `napi_gro_complete` transmet les succès à `gro_normal_one`. Un SKB `GRO_NORMAL` y arrive aussi directement depuis `napi_skb_finish`.
- Dans [include/net/gro.h](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/include/net/gro.h?h=v6.12.122), `gro_normal_one` augmente `rx_count` du nombre de **segments**. Un seul SKB peut représenter plusieurs segments. Le défaut de `net/core/hotdata.c` est 8. En dessous du seuil, la liste reste en attente jusqu'au prochain drainage. La fonction inline `gro_normal_list` livre via `netif_receive_skb_list_internal`, réinitialise la liste et remet le compteur à zéro. Un seuil de 1 ne termine pas à lui seul un agrégat retenu.
- [net/core/dev.c](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/net/core/dev.c?h=v6.12.122) effectue ce drainage dans `napi_complete_done` et sur des sorties de poll. Ici le thread ne possède pas de cycle NAPI à terminer. Appeler artificiellement `napi_complete_done` toucherait les bits de planification et pourrait rompre le protocole de propriété.
- Les deux passages du pilote sont encadrés par `preempt_disable`, `spin_lock_bh(ccmni->spinlock)`, déverrouillage et réactivation. Sur ce profil non RT cela sérialise les deux accès de l'instance et empêche les interruptions logicielles locales pendant le traitement critique. Cela ne transforme pas le thread en poll NAPI. La livraison en aval peut s'exécuter sous ce verrou ou être redirigée par RPS. Tester sous charge les contentions, la fermeture/réouverture du lien et la réentrance, avec lockdep sur un noyau de diagnostic si disponible.
- `gro_normal_list` est interne à cette version du noyau. La configuration embarque CCMNI en dur. Ne pas présumer la compatibilité d'un module externe avec les symboles internes. Une refonte pourrait utiliser [gro_cells](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/net/core/gro_cells.c?h=v6.12.122) avec NAPI par CPU, initialisation et destruction adaptées, ou une vraie file NAPI avec budget. Vérifier les contraintes de contexte, la durée de vie et l'ordre des paquets avant toute migration. Aucun changement de cette ampleur n'est justifié par les mesures disponibles.

## Vérifier puis comparer deux variantes

Conserver le comportement amont par défaut. Le [patch expérimental](../integration/kernel/ccmni-local-only.patch) retire uniquement le fichier qui impose `net.core.gro_normal_batch=1` à toutes les interfaces. Il laisse le drainage **local** déjà présent dans CCMNI. Il ne force pas non plus une valeur de 8. D'autres réglages peuvent la modifier. Aucune écriture à chaud, aucune modification de la partition B. Les fichiers chargés sur un ancien overlay restent à contrôler.

1. Suivre [la préparation du noyau](Deploiement-612.md) avec la révision épinglée, le patch 6.12.122 et le profil `openwrt`. Dans l'environnement de compilation qui contient l'arbre préparé, utiliser le chemin absolu du dépôt UltraWRT pour `ULTRAWRT_DIR`. Sur hôte x86-64, exporter aussi `CROSS_COMPILE=aarch64-linux-gnu-`. Le test requiert Python 3, un compilateur C natif et `readelf`.

```sh
cd /k/linux
make ARCH=arm64 -j3 drivers/misc/mediatek/ccmni/ccmni.o net/core/gro.o \
    net/core/dev.o mediatek/mt6890-meteor2.dtb drivers/misc/mediatek/eccci/
python3 -IB "$ULTRAWRT_DIR/tests/test_kernel_gro.py" /k/linux
```

2. Si ce contrôle réussit, réserver **exactement le même noyau** pour les deux constructions de la racine. Les objets testés ne suffisent pas à produire une image. Sur l'hôte, avant `openwrt612/build-mac.sh`, dans une copie de travail amont distincte de la variante témoin :

```sh
(
  set -eu
  cd "$DPUSTA_DIR"
  test "$(git rev-parse HEAD)" = 0138e998ad8baaece079ea65aef85bb8138628c6
  patch="$ULTRAWRT_DIR/integration/kernel/ccmni-local-only.patch"
  git apply --check "$patch"
  git apply "$patch"
)
```

3. Pour annuler **dans la copie de travail amont**, exécuter `git -C "$DPUSTA_DIR" apply -R "$ULTRAWRT_DIR/integration/kernel/ccmni-local-only.patch"` et reconstruire la racine. Cette opération ne restaure pas une machine déjà déployée. Ne jamais mélanger la variante expérimentale avec un noyau ancien ou non identifié.

4. [Protocole de performance](Performance.md) sur le même appareil et le même emplacement A, avec deux variantes successives. Relever en lecture seule `cat /proc/sys/net/core/gro_normal_batch` avant chaque série. Si le résultat est identique, la comparaison ne permet pas de conclure. Comparer TCP après repos, réutilisation HTTP, DNS UDP et ICMP comme témoins, débit Wi-Fi et Ethernet, CPU par cœur, softirq, files et température. Écarter une variante qui aggrave les queues de distribution, les pertes ou la stabilité. Une valeur globale de 1 peut augmenter le coût CPU en supprimant des lots utiles hors CCMNI. Aucun gain de débit ou de latence n'est acquis.

## Résultats hors appareil

- Archive Linux 6.12.122 contrôlée par l'empreinte épinglée, patch UltraWRT appliqué sur `0138e998`, puis exécution de `apply.py`. Compilation croisée ciblée Debian 13 x86-64, GCC AArch64 14.2, profil OpenWrt. Les scripts de préparation ont été relocalisés dans un répertoire temporaire pour ce test sans Docker. Les 450 lignes du fragment ont été contrôlées et 43 autres plateformes désactivées.
- Cibles ci-dessus compilées, dont CCMNI, eCCCI, GRO, le cœur réseau et le DTB. 85 avertissements lors de cette compilation ciblée, dont un qualificatif `const` écarté dans CCMNI. Deux appels ARM64 vers `napi_gro_flush` et deux vers `netif_receive_skb_list_internal` dans l'objet CCMNI. Les relocalisations peuvent varier selon le compilateur. Une différence impose une relecture.
- [Harnais hôte](../tests/test_kernel_gro.py) exécuté. Vérification de dix empreintes, du profil et des appels ARM64, compilation native d'extraits exacts de Linux et CCMNI avec [doubles de test](../tests/test_kernel_gro.c.in). Le contrôle négatif laisse un segment en attente sans drainage explicite. Les deux seuils 1 et 8 livrent correctement les cas normal, retenu puis fin de file, double notification et temporisation. Les événements de verrouillage, le temps et la file GRO sont simulés. Aucun test de concurrence effective ni d'ordonnancement NAPI.
- Application, refus d'une deuxième application et réversion du patch de configuration vérifiés sur une copie amont. Empreinte du fichier restaurée à l'identique. Ni exécution de l'image sur le modem, ni validation radio, ni comparaison de performance réelles.
