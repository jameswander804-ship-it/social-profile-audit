# Social Profile Audit

Outil CLI en Python qui examine **un lien de profil public fourni explicitement** et lit uniquement les métadonnées visibles dans la page (titre, description et Open Graph). À utiliser sur vos propres profils ou avec l'autorisation de la personne concernée.

Le programme n'effectue ni recherche de comptes, ni collecte de contacts/localisation, ni connexion à un compte, ni contournement de protections. Il ne suit pas les redirections, ne conserve rien sur disque et retire les paramètres de suivi de l'URL avant la requête. Seuls les domaines de réseaux sociaux autorisés dans le code peuvent être contactés.

## Utilisation

Nécessite Python 3.10+ et aucune dépendance externe.

```bash
python3 social_profile_audit.py https://github.com/octocat
python3 social_profile_audit.py https://www.instagram.com/compte/ --json
```

Les plateformes acceptées sont Instagram, X/Twitter, TikTok, LinkedIn, GitHub et YouTube. Certaines plateformes limitent les requêtes automatisées ou ne rendent pas leurs métadonnées publiquement; dans ce cas, l'outil affiche l'erreur au lieu d'inventer des résultats. Respectez les conditions d'utilisation des plateformes et les lois applicables.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Limites et confidentialité

- Une URL saisie déclenche une requête HTTPS vers le domaine exact autorisé; aucun autre domaine n'est consulté.
- Taille de réponse limitée à 1 Mio, délai d'attente de 8 secondes et redirections désactivées.
- Les métadonnées récupérées peuvent contenir des informations personnelles; ne les partagez pas sans base légale/consentement.
- Ce projet est un outil d'audit passif, pas un outil de surveillance ou de ciblage.
