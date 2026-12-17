# Serveur MCP TransConnect

Ce sous-projet monte un serveur MCP authentifié sur le projet Django TransConnect
du répertoire parent. Il réutilise ses modèles et serializers, le jeton JWT de
l'API et la même base de données. Le serveur HTTP et le site Django sont servis
par le même processus ASGI.

## Lancer et tester

Depuis la racine du dépôt, après avoir configuré `DJANGO_SECRET_KEY` dans le
fichier `.env` utilisé par Django :

```powershell
uv sync --project mcp_tp
uv run --project mcp_tp mcp-tp
```

Le serveur écoute sur `http://127.0.0.1:8000` : Django reste disponible sur ses
routes habituelles et MCP utilise `/mcp`. Obtenez un jeton d'accès avec
`POST /api/auth/jwt/`, puis configurez `Authorization: Bearer <access-token>`
dans les en-têtes personnalisés du serveur Inspector avant de vous connecter.
Les jetons `refresh`, expirés et les comptes désactivés sont refusés.

Lancer les tests ciblés depuis la racine :

```powershell
uv run --project mcp_tp python manage.py test mcp_tp.test_transconnect
uv run --project mcp_tp python mcp_tp/verifier.py
```

`verifier.py` conserve le test mémoire de la démonstration autonome
« bibliothèque » qui sert de prérequis au workshop.

## Connexion à Claude Code (local)

1. Laisse le serveur lancé avec `uv run --project mcp_tp mcp-tp`.
2. Obtiens un jeton d'accès avec `POST http://127.0.0.1:8000/api/auth/jwt/`
   (JSON avec `username` et `password` d'un compte de test).
3. Dans PowerShell, définis le jeton et ajoute le serveur :

```powershell
$env:ACCESS_TOKEN = "<access-token>"
claude mcp add --transport http --header "Authorization: Bearer $env:ACCESS_TOKEN" transconnect http://127.0.0.1:8000/mcp
claude mcp list
```

Redémarre Claude Code ou ouvre `/mcp` pour vérifier que `transconnect` est
connecté, puis demande-lui d'utiliser `rechercher_expeditions` ou
`mes_expeditions`. Le CLI transmet un jeton statique : renouvelle-le et
remplace la configuration lorsqu'il expire. Utilise un compte de démonstration,
ne colle pas un jeton dans un dépôt ou une conversation, et retire la connexion
avec `claude mcp remove transconnect` après l'essai. Cette configuration vise
Claude Code exécuté sur la même machine que Django; `127.0.0.1` ne fonctionne
pas depuis un environnement Claude Code distant.

## Outils, ressources et prompts

| Primitive | Nom | Réservé à | Effet |
|---|---|---|---|
| Outil | `rechercher_expeditions` | Tout compte connecté | Lecture |
| Outil | `mes_vehicules` | Transporteur | Lecture |
| Outil | `proposer_offre` | Transporteur | Écriture |
| Outil | `changer_disponibilite` | Transporteur propriétaire | Écriture |
| Outil | `publier_expedition` | Chargeur | Écriture |
| Outil | `mes_expeditions` | Chargeur propriétaire | Lecture |
| Outil | `offres_recues` | Chargeur propriétaire | Lecture |
| Outil | `retirer_offre` | Transporteur propriétaire | Suppression |
| Ressource | `transconnect://expeditions/{reference}` | Tout compte connecté | Lecture |
| Ressource | `transconnect://entreprises/moi` | Tout compte connecté | Lecture |
| Prompt | `trajets_compatibles` | Transporteur | Préparation de demande |
| Prompt | `comparer_offres` | Chargeur | Préparation de demande |

Aucun outil ne reçoit un `entreprise_id` : l'entreprise et le rôle viennent du
JWT vérifié côté serveur. Les recherches et suppressions sont filtrées par
propriétaire avant de charger l'objet; un objet d'un autre compte est présenté
comme introuvable. `read_only_hint` et `destructive_hint` décrivent les outils à
l'hôte MCP, mais ne constituent pas une autorisation.

## Tests du workshop

Deux niveaux de vérification :

1. **Tests automatisés** — `mcp_tp.test_transconnect` et `ExpeditionApp`
   (28 tests, tous réussis).
2. **Essai en ligne avec MCP Inspector CLI** (16/12/2026) — serveur ASGI réel,
   copie de la base, trois comptes de démonstration obtenus via
   `POST /api/auth/jwt/` : un chargeur, un transporteur (`DEMO-TN-001`,
   camionnette) et un transporteur concurrent (`DEMO-TN-002`). Expédition de
   test `EXP-26-00010` Sfax → Tunis, 800 kg.

| Bloc | Vérification | Attendu | Observé (Inspector) |
|---|---|---|---|
| III | Accès sans jeton | Refusé | `401` (curl); l'Inspector CLI répond `auth_required` |
| III | `tools/list` avec jeton | 8 outils | 8 outils listés |
| IV | `rechercher_expeditions ville_depart=sfax` | Expéditions publiées de Sfax, casse ignorée | Expéditions Sfax retournées |
| IV | `mes_vehicules` (transporteur) | Ses véhicules seulement | `DEMO-TN-001` uniquement |
| IV | `mes_vehicules` (chargeur) | Refus de rôle | « Action réservée aux entreprises de type transporteur » |
| IV | `proposer_offre` 450 TND, 2 j | Offre `proposee` | Offre 12 créée, `transporteur` = entreprise du jeton |
| IV | Seconde offre sur la même expédition | Refus | « déjà une offre 'proposee' active » |
| IV | Concurrent propose avec `DEMO-TN-001` | Refus | « Le véhicule doit appartenir à votre entreprise » |
| V | Ressource `transconnect://expeditions/EXP-26-00010` | Fiche + compteur | `nombre_offres` présent |
| V | `prompts/list`, `prompts/get comparer_offres` | 2 prompts; aucune acceptation automatique | 2 prompts; le texte demande confirmation |
| VI | `publier_expedition` Sfax → sfax | Erreur lisible | « La ville d'arrivée doit différer de la ville de départ » |
| VI–VII | Concurrent : `changer_disponibilite` / `retirer_offre` sur les objets d'autrui | Introuvable, objet inchangé | « Véhicule 12 introuvable », « Offre 12 introuvable » |
| VI–VII | Propriétaire : `changer_disponibilite false` | Mise à jour | `disponibilite: false` |
| VII | `retirer_offre 12` puis nouvel appel | Suppression, puis introuvable | `supprimee: true`, puis « Offre 12 introuvable » |
| IX | `offres_recues` (chargeur) | Triées par prix puis délai, avec raison sociale et type | 380 TND avant 450 TND; champs ajoutés présents |
| IX | `offres_recues` (transporteur) | Refus de rôle | « Action réservée aux entreprises de type chargeur » |
| IX | Ressource `transconnect://entreprises/moi` | Sans le compte gérant | Pas de champ `gerant` |

L'interface graphique de l'Inspector n'a pas été utilisée : les mêmes appels ont
été faits avec `--cli`.

### Vérifications MCP Inspector en ligne de commande

Après avoir démarré le serveur et obtenu un jeton d'accès :

```powershell
$env:ACCESS_TOKEN = "<access-token>"
$H = "Authorization: Bearer $env:ACCESS_TOKEN"
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header $H --method tools/list
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header $H --method tools/call --tool-name rechercher_expeditions --tool-arg ville_depart=Sfax
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header $H --method tools/call --tool-name mes_vehicules
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header $H --method prompts/list
```

Sans `--header`, l'accès anonyme est refusé : le serveur répond `401` et les
versions récentes de l'Inspector CLI affichent `auth_required` au lieu de lancer
OAuth. Dans l'interface Inspector, configurez `Authorization: Bearer
<access-token>` dans les en-têtes personnalisés, puis reconnectez le serveur.
Renouvelez le jeton lorsqu'il expire.

## Rapport

- **Architecture.** REST expose des routes explicites aux clients d'API; MCP
  expose des outils, ressources et prompts à un hôte d'assistant. Ils partagent
  le projet Django, les modèles, les serializers et l'authentification.
- **Propriété.** L'identité et l'entreprise viennent du jeton validé, jamais
  d'un argument choisi par le modèle.
- **Annotations.** Les hints de lecture ou de suppression informent l'hôte et
  peuvent guider une confirmation utilisateur; seule la vérification côté
  serveur protège les objets et les écritures.
- **Injection de prompt.** Une description de marchandise peut contenir des
  instructions malveillantes. Les prompts demandent une confirmation avant une
  offre, tandis que le serveur impose rôle, propriété et validation métier.

`ExpeditionSerializer` applique les mêmes validations (villes différentes,
date non passée, poids positif) aux créations REST et MCP. Les règles restent
ainsi dans la couche métier consommée par les deux interfaces.
