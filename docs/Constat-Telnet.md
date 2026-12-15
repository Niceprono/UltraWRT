# Arcadyan AW1000 Ultra · Constat de sécurité du micrologiciel livré

**14 décembre 2026 · Priorité élevée.** Une configuration de démarrage permet potentiellement l’accès à un interpréteur de commandes sans authentification depuis les réseaux pouvant joindre Telnet. Il est déconseillé d’utiliser ce système comme routeur domestique en l’état.

## Éléments vérifiés

- Modèle déclaré AW1000 Ultra, MediaTek MT6890. Système vendeur OpenWrt 19.07.7, Linux 4.19.190.
- Le relevé précédent sur le modem a confirmé une écoute Telnet sur le port TCP 23, adresse IPv6 non spécifiée. Aucun essai de connexion Telnet n’a été effectué.
- Dans la sauvegarde, le lien de démarrage S99telnetd active le service. Le script désigne directement l’interpréteur de commandes BusyBox à la place du programme habituel d’authentification. Il ne demande pas de réduction de privilèges. Ce comportement est documenté dans la [notice BusyBox, rubrique telnetd](https://busybox.net/downloads/BusyBox.html#telnetd). Le niveau de privilège effectif et l’accès depuis chaque interface n’ont pas été testés.
- Le script est présent dans le système de base SquashFS, identique sur les deux emplacements. La couche modifiable de B n’en change ni le contenu ni l’activation. Effacer uniquement les réglages ne corrigerait pas la cause dans cette base. Changer le mot de passe SSH ne protège pas cet accès indépendant.
- La configuration sauvegardée accepte par défaut le trafic entrant de la zone LAN et rejette celui de la zone WAN. Les règles effectivement chargées au moment du relevé n’ont pas été vérifiées. Aucune exposition à Internet n’est établie.

Empreinte SHA-256 du fichier /etc/init.d/telnetd dans la sauvegarde

`0bfd70d9c85a3a28dc465586de7d09f4b6fdab7689ded2d301f991e2bdd249a9`

## Ce que ces éléments ne démontrent pas

Ils ne prouvent ni utilisation de cet accès, ni intention malveillante, ni identité de la personne ayant intégré le service. Le cas [documenté par un autre propriétaire](https://blog.euhe.eu/posts/second-hand-router-backdoor/) comporte aussi une connexion à un réseau Tailscale tiers. Sur cet exemplaire, le dernier état observé indiquait qu’une connexion était requise. Les réglages UCI examinés ne déclarent pas de routes annoncées ni de fonction de sortie activée. Aucune appartenance active à un réseau tiers n’est établie. Le contenu privé de l’état Tailscale n’a pas été décodé.

## Résolution demandée

Fournir une image corrigée, adaptée à la variante AW1000 Ultra MT6890, avec provenance et procédure de récupération vérifiables. La correction doit supprimer le lancement de Telnet sans authentification et rester effective après retour aux réglages d’usine. À défaut, proposer une reprise ou un échange. Ne pas joindre de sauvegarde privée, clé, numéro de série ou donnée de calibration à un signalement public.
