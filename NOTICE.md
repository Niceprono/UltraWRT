# Crédits et licences

UltraWRT est un projet indépendant. Les noms des projets et fabricants désignent les sources utilisées et le matériel étudié.

| Source | Utilisation dans UltraWRT |
| --- | --- |
| [dpusta · telstra-5g-modem-2](https://github.com/dpusta/telstra-5g-modem-2/tree/0138e998ad8baaece079ea65aef85bb8138628c6) | Portage MT6890, base des adaptations LuCI, rpcd, netifd, surveillance du lien et noyau. Le drainage CCMNI est déjà intégré à cette révision. La révision et les empreintes utilisées pour l’intégration sont dans [references.json](integration/references.json). |
| [OpenWrt](https://openwrt.org/) et [LuCI](https://github.com/openwrt/luci) | Système embarqué et interface d’administration. Les paquets cités dans l’inventaire conservent leurs licences respectives. |
| [Linux](https://www.kernel.org/) et MediaTek | Le [correctif 6.12.122](integration/UltraWRT-6.12.122.patch) inclut notamment du code CCCI portant la mention Copyright (C) 2015 MediaTek Inc. et l’identifiant GPL-2.0. |
| [GNOME mobile-broadband-provider-info](https://gitlab.gnome.org/GNOME/mobile-broadband-provider-info) | Table mondiale hors ligne des codes opérateurs MCC-MNC ([plmn.tsv](integration/mobile/plmn.tsv)), dédiée au domaine public. |

## Adaptations documentées

Les travaux décrits les 14 et 15 décembre 2026 comprennent la vue cellulaire française, le menu et les droits de consultation, les outils de démonstration, les essais et les adaptations du noyau. Les [résultats](docs/Essais.md) distinguent les essais virtuels des observations sur matériel.

Les fichiers dérivés du portage sous GPL v2 conservent les obligations applicables, notamment les mentions de droit d’auteur, la licence et l’indication des modifications. Voir le [texte de la GNU GPL v2](docs/LICENCE-AMONT.txt). Les mentions propres aux fichiers et composants tiers sont conservées.

## Contributions originales

Les contributions originales d’UltraWRT sont distribuées sous la [GNU General Public License, version 2 uniquement](LICENSE) (identifiant SPDX `GPL-2.0-only`). Les licences et mentions des composants tiers restent applicables. Ce logiciel est fourni sans garantie dans les limites prévues par cette licence.

UltraWRT fournit également la sélection locale du français ou de l’anglais pour l’atelier, la console et la vue cellulaire dérivée du portage. Le [correctif d’intégration](integration/preparer.py) conserve les droits de lecture de cette vue.
