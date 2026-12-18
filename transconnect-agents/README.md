# Agents A2A – TransConnect (parties 1 et 2)

Des agents qui négocient un transport. L'agent **Chargeur** (client A2A)
demande un devis à l'agent **Transporteur** (serveur A2A). Ce dernier agit sur
TransConnect par le serveur MCP du workshop précédent (`mcp_tp`), avec le jeton
JWT de son entreprise. La partie 2 protège l'agent Transporteur par une clé,
fait valider les devis par le chargeur et ajoute un appel d'offres à plusieurs
transporteurs ([voir plus bas](#partie-2--sécurité-et-appel-doffres)).

```
agent_chargeur.py  ──A2A + clé──▶  agent_transporteur.py  ──MCP + JWT──▶  TransConnect (Django + /mcp)
                              Sahel Transport :9101                    :8000
                              Cap Bon Logistique :9102
```

| Fichier | Rôle |
|---|---|
| `transconnect.py` | Échange le jeton refresh contre un jeton d'accès, ouvre le client MCP authentifié |
| `test_connexion.py` | Vérifie la connexion MCP (`transconnect://entreprises/moi`, `mes_vehicules`) |
| `agent_transporteur.py` | Serveur A2A : carte d'agent, compétence `devis_transport`, exécuteur |
| `agent_chargeur.py` | Client A2A : découverte, demande de devis, validation, décision selon le budget |
| `agent_chargeur_multi.py` | Partie 2 : appel d'offres en parallèle à plusieurs transporteurs |
| `demande.json`, `reponse_non.json` | Messages JSON-RPC bruts (bloc 4) |

## Adaptations par rapport au sujet

- **Routes JWT.** Dans ce projet, SimpleJWT est servi sur `/api/auth/jwt/` et
  `/api/auth/jwt/refresh/` (et non `/api/token/`). La route de rafraîchissement
  peut être changée avec `TRANSCONNECT_REFRESH_PATH`.
- **Noms des champs** des serializers Django : `poid_kg`, `ville_arrive`,
  `disponibilite`, `type_vehicule`.
- **Règle de devis.** `Offre.clean()` impose une plage de poids par type de
  véhicule (camionnette ≤ 1 500 kg, fourgon ≤ 3 500 kg, camion porteur ≤ 19 000 kg,
  semi-remorque ≤ 26 000 kg). L'agent choisit donc le plus petit véhicule
  disponible, assez grand **et** d'un type admis pour ce poids. Sinon, il
  proposerait un devis que Django refuserait au dépôt. Django reste l'autorité.
- **`AGENT_ENV`** choisit le fichier `.env` à charger. Un second agent peut
  ainsi tourner avec le jeton d'une autre entreprise sans copier le code.

## Mise en place

1. **Jeu de données** (depuis la racine du dépôt). La commande crée le chargeur
   `jerid`, les transporteurs `sahel` et `capbon`, leurs véhicules et cinq
   expéditions publiées. Les références affichées dépendent de votre base.

   ```powershell
   $env:SEED_TEST_PASSWORD = "Passw0rd!2026"
   uv run --project mcp_tp python manage.py seed_agents_demo
   ```

2. **TransConnect** (terminal 1, racine du dépôt) : `uv run --project mcp_tp mcp-tp`

3. **Jeton du transporteur** (terminal 2, dans `transconnect-agents`).
   Écrivez `{"username": "sahel", "password": "Passw0rd!2026"}` dans `login.json`, puis :

   ```powershell
   curl.exe -X POST http://127.0.0.1:8000/api/auth/jwt/ -H "Content-Type: application/json" --data "@login.json"
   ```

   Copiez `.env.example` en `.env` et collez la valeur `refresh`. Ajoutez
   `AGENT_CLE=` suivi d'une valeur longue et aléatoire (partie 2) :
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
   **`.env` et `login.json` sont ignorés par git** : ne les commitez jamais. Le
   jeton refresh expire au bout d'un jour.

4. **Vérification** : `uv sync`, puis `uv run python test_connexion.py`

5. **Agents** :

   ```powershell
   uv run python agent_transporteur.py          # Sahel Transport, port 9101
   curl.exe http://127.0.0.1:9101/.well-known/agent-card.json

   ```

   Le second agent (Cap Bon Logistique, port 9102) est décrit dans la
   [partie 2](#lancer-les-trois-agents).

   Sous Windows, si un caractère (`→`, `«`) fait planter l'affichage, faites
   `$env:PYTHONIOENCODING="utf-8"`.

## Scénarios (bloc 4)

Essai du 18/12/2026, sur une copie de la base après `seed_agents_demo`. Les
expéditions de test étaient `EXP-26-00010` à `EXP-26-00014` :

| Scénario | Commande | État final attendu | Observé |
|---|---|---|---|
| Devis accepté | `EXP-26-00011 --budget 300` (1 200 kg) | `completed` + artefact `offre` | ✅ 188.0 TND, offre déposée |
| Devis trop cher | `EXP-26-00012 --budget 50` | `canceled` | ✅ |
| Même expédition, une seconde fois | `EXP-26-00011 --budget 300` | `failed` : offre déjà proposée | ✅ message de Django |
| Expédition inconnue | `EXP-26-09999 --budget 300` | `rejected` | ✅ |
| Flotte trop petite (30 000 kg) | `EXP-26-00014 --budget 5000` | `rejected` | ✅ |
| Cas d'étude 7,5 t Tozeur → Sfax, Sahel | `EXP-26-00010 --budget 1000` | `rejected` (aucun camion porteur) | ✅ |
| Idem, Cap Bon | `EXP-26-00010 --budget 1000 --agent http://127.0.0.1:9102` | `completed` | ✅ 810.0 TND |

Ces deux dernières lignes datent de la partie 1 : depuis la partie 2, Sahel
Transport possède aussi un camion porteur et peut transporter 7,5 t.

<details>
<summary>Sortie de l'agent Chargeur (texte du terminal)</summary>

```
===== agent_chargeur.py EXP-26-00011 --budget 300
Agent contacté : Agent Sahel Transport
  tâche 8a5d6b7a créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-00011...
  TASK_STATE_INPUT_REQUIRED    Devis Sahel Transport : 188.0 TND, livraison en 2 jours (123 TUN 4567). Acceptez-vous ? (oui/non)
Décision du chargeur (188.0 TND, budget 300.0 TND) : oui
  TASK_STATE_WORKING           Dépôt de l'offre sur TransConnect...
  artefact « offre » : {'delai_jours': 2.0, 'vehicule': 12.0, 'created_at': '2026-12-18T22:00:47.844260Z', 'date_proposition': '2026-12-18', 'transporteur': 14.0, 'statut': 'proposee', 'id': 12.0, 'expedition': 8.0, 'prix': '188.00', 'updated_at': '2026-12-18T22:00:47.844289Z'}
  TASK_STATE_COMPLETED         Offre déposée sur TransConnect pour EXP-26-00011.
===== agent_chargeur.py EXP-26-00012 --budget 50
Agent contacté : Agent Sahel Transport
  tâche 4e6b3b10 créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-00012...
  TASK_STATE_INPUT_REQUIRED    Devis Sahel Transport : 152.0 TND, livraison en 2 jours (123 TUN 4567). Acceptez-vous ? (oui/non)
Décision du chargeur (152.0 TND, budget 50.0 TND) : non
  TASK_STATE_CANCELED          Devis refusé : aucune offre déposée.
===== agent_chargeur.py EXP-26-00011 --budget 300
Agent contacté : Agent Sahel Transport
  tâche 4d7580ec créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-00011...
  TASK_STATE_INPUT_REQUIRED    Devis Sahel Transport : 188.0 TND, livraison en 2 jours (123 TUN 4567). Acceptez-vous ? (oui/non)
Décision du chargeur (188.0 TND, budget 300.0 TND) : oui
  TASK_STATE_WORKING           Dépôt de l'offre sur TransConnect...
  TASK_STATE_FAILED            Error executing tool proposer_offre: Données refusées - statut: Cette entreprise a déjà une offre 'proposee' active sur cette expédition.
===== agent_chargeur.py EXP-26-09999 --budget 300
Agent contacté : Agent Sahel Transport
  tâche e72eb3ea créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-09999...
  TASK_STATE_REJECTED          Aucune expédition publiée EXP-26-09999.
===== agent_chargeur.py EXP-26-00014 --budget 5000
Agent contacté : Agent Sahel Transport
  tâche 395aab51 créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-00014...
  TASK_STATE_REJECTED          Aucun véhicule disponible pour 30000.00 kg.
===== agent_chargeur.py EXP-26-00010 --budget 1000 --agent http://127.0.0.1:9102
Agent contacté : Agent Cap Bon Logistique
  tâche d5e6c94e créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-00010...
  TASK_STATE_INPUT_REQUIRED    Devis Cap Bon Logistique : 810.0 TND, livraison en 2 jours (202 TUN 1200). Acceptez-vous ? (oui/non)
Décision du chargeur (810.0 TND, budget 1000.0 TND) : oui
  TASK_STATE_WORKING           Dépôt de l'offre sur TransConnect...
  artefact « offre » : {'delai_jours': 2.0, 'vehicule': 15.0, ..., 'transporteur': 15.0, 'statut': 'proposee', 'id': 13.0, 'expedition': 7.0, 'prix': '810.00', ...}
  TASK_STATE_COMPLETED         Offre déposée sur TransConnect pour EXP-26-00010.
```

</details>

Les captures d'écran des cinq scénarios sont commentées dans
[CAPTURES.md](CAPTURES.md) (images dans `captures_workshop_A2A_partie1/`).

### Message JSON-RPC brut

```powershell
curl.exe -X POST http://127.0.0.1:9101/a2a -H "Content-Type: application/json" -H "A2A-Version: 1.0" --data "@demande.json"
```

La réponse est une tâche `TASK_STATE_INPUT_REQUIRED`. Son message a deux
parties : `{"text": "Devis Sahel Transport : 143.0 TND ..."}` et
`{"data": {"reference": ..., "trajet": "Sfax → Gabès", "vehicule_id": 12.0, "prix_tnd": 143.0, ...}}`.
Reportez son `id` et son `contextId` dans `reponse_non.json`, puis envoyez-le
de la même façon. La tâche passe en `TASK_STATE_CANCELED` (« Devis refusé :
aucune offre déposée. »).

## Questions de compréhension

**1. Pourquoi l'agent Transporteur ne reçoit-il jamais le mot de passe de l'entreprise ?**
Le mot de passe ne sert qu'une fois, pour obtenir une paire de jetons
(`POST /api/auth/jwt/`) hors de l'agent. L'agent ne connaît que le jeton
**refresh**, qu'il échange contre un jeton **d'accès** de 15 minutes, envoyé au
serveur MCP dans `Authorization: Bearer`. Un jeton est limité dans le temps : il
expire seul (un jour pour le refresh) et ne permet pas de changer le mot de
passe ni de se reconnecter ailleurs. Si l'agent ou son `.env` fuit, les dégâts
sont bornés, sans exposer le secret de l'entreprise. Les droits restent décidés
par Django à partir du jeton (principe du moindre privilège). L'agent chargeur,
lui, ne voit aucun jeton TransConnect : A2A ne transporte que le dialogue entre
agents.

**2. Que se passe-t-il si l'on redémarre l'agent Transporteur pendant qu'une tâche est en `input-required` ? Pourquoi ?**
La tâche est perdue. La réponse « oui » envoyée ensuite reçoit l'erreur JSON-RPC
`-32001 Task … not found` (`TASK_NOT_FOUND`), vérifiée lors de l'essai. Les
tâches sont dans un `InMemoryTaskStore`, et le devis en attente dans le
dictionnaire `devis_en_attente` de l'exécuteur : les deux vivent dans la mémoire
du processus et disparaissent au redémarrage. Aucune offre n'est déposée. Pour
survivre à un redémarrage, il faudrait un magasin de tâches persistant
(`DatabaseTaskStore` du SDK, avec SQLite ou PostgreSQL) et garder le devis dans
la tâche elle-même, par exemple dans le message ou les métadonnées, plutôt que
dans un attribut Python.

**3. Quelle partie du code faudrait-il changer pour qu'un LLM comprenne une demande en texte libre ? Le protocole A2A changerait-il ?**
Seule la logique interne de l'agent Transporteur change :
`lire_reference()`, qui aujourd'hui lit la partie `data` ou applique une regex.
On la remplacerait par un appel à un LLM qui extrait la référence (ou ville,
poids, date) du texte. On peut aussi lui donner les outils MCP pour qu'il
cherche lui-même avec `rechercher_expeditions`. La compréhension du « oui/non »
au second tour pourrait suivre le même chemin. Le protocole A2A ne change pas :
la carte accepte déjà `text/plain` (`default_input_modes`), les messages restent
des `parts` texte ou données, et le cycle de vie des tâches est le même. A2A est
indifférent à la façon dont l'agent raisonne. Côté chargeur, on pourrait aussi
envoyer du texte au lieu de `new_data_message`, sans rien changer au transport.

**4. Dans quel état finit la tâche si Django est arrêté au moment du dépôt de l'offre ? Vérifiez.**
`TASK_STATE_FAILED`, avec le message « TransConnect est injoignable, réessayez
plus tard. » C'est vérifié : devis obtenu (`input-required`), Django arrêté,
puis réponse « oui ». `connexion_mcp()` doit d'abord rafraîchir le jeton, la
connexion HTTP échoue (`httpx2.ConnectError`, sous-classe de `httpx2.HTTPError`),
et `execute()` capture l'exception pour passer la tâche en `failed`. Aucune
offre n'est créée. Comme le devis a été retiré de `devis_en_attente`, il faut
refaire une demande de devis une fois Django relancé.

---

# Partie 2 – Sécurité et appel d'offres

## Ce qui change

| Fichier | Modification |
|---|---|
| `agent_transporteur.py` | La carte déclare le schéma `cle_agent` (HTTP Bearer) dans `security_schemes` / `security_requirements`. Le middleware `VerifierCle` renvoie **401** à toute requête vers `/a2a` sans la bonne clé ; la carte reste publique. |
| `agent_chargeur.py` | Envoie `Authorization: Bearer <AGENT_CLE>` (client `httpx` passé à `ClientConfig`). `devis_coherent()` refuse un devis pour une autre référence, ou dont le prix n'est pas un nombre strictement positif. |
| `agent_chargeur_multi.py` | Appel d'offres : `demander_devis()` en parallèle (`asyncio.gather`), tri des réponses, « oui » au moins cher dans le budget, « non » à tous les autres, résumé. |
| `seed_agents_demo` | Ajoute un camion porteur de 12 t à Sahel. Sans lui, Sahel et Cap Bon n'ont aucune plage de poids commune (règle `Offre.clean()`) et ne peuvent jamais répondre à la même expédition. Nouvelle option `--nouvelle-expedition`. |

La clé `AGENT_CLE` et les jetons sont lus dans `.env` ou dans les variables du
terminal. Ils ne sont jamais dans le dépôt (`.env` est ignoré par git ;
`.env.example` ne contient que les noms des variables).

## Lancer les trois agents

Pré-requis : TransConnect est lancé (terminal 1), `.env` contient le jeton de
`sahel` et `AGENT_CLE`. Sous Windows, faites d'abord `$env:PYTHONIOENCODING="utf-8"`
dans chaque terminal.

```powershell
# Terminal 2 – Agent Sahel Transport (port 9101, jeton et clé lus dans .env)
uv run python agent_transporteur.py

# Terminal 3 – Agent Cap Bon Logistique (port 9102). Les variables du terminal
# sont prioritaires sur .env ; la clé AGENT_CLE est partagée.
$r = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/auth/jwt/ -ContentType "application/json" -Body '{"username":"capbon","password":"Passw0rd!2026"}'
$env:AGENT_NOM="Cap Bon Logistique"; $env:AGENT_PORT="9102"; $env:AGENT_TARIF_KG="0.08"
$env:TRANSCONNECT_REFRESH_TOKEN=$r.refresh; uv run python agent_transporteur.py

# Expédition neuve (depuis la racine du dépôt) : note la référence affichée
uv run --project mcp_tp python manage.py seed_agents_demo --nouvelle-expedition

# Terminal 4 – Agent Chargeur (dans transconnect-agents, clé lue dans .env)
uv run python agent_chargeur_multi.py EXP-26-000XX --budget 900 --agents http://127.0.0.1:9101 http://127.0.0.1:9102
```

Un transporteur ne peut proposer qu'une offre par expédition : créez une
expédition neuve (`--nouvelle-expedition`) avant chaque appel d'offres qui doit
déposer une offre.

## Étape 1 – Constater le problème (avant la sécurisation)

L'agent de la partie 1 (sans clé, version du commit de la partie 1) a été lancé
sur un port de test. On lui a envoyé `demande.json` avec curl, **sans aucun
identifiant**, sur l'expédition neuve `EXP-26-00019`, puis « oui » dans la même
tâche :

```
=== 1. Demande de devis SANS aucun identifiant
HTTP 200 | TASK_STATE_INPUT_REQUIRED | Devis Sahel Transport : 755.0 TND, livraison en 2 jours (125 TUN 7500). Acceptez-vous ? (oui/non)
=== 2. Réponse « oui » dans la même tâche, toujours SANS identifiant
TASK_STATE_COMPLETED | Offre déposée sur TransConnect pour EXP-26-00019.
artefact offre : {'id': 17.0, 'transporteur': 14.0, 'prix': '755.00', 'statut': 'proposee'}
```

N'importe quel programme a donc déposé l'offre n°17 **au nom de Sahel
Transport**. Le jeton JWT protège TransConnect, mais l'agent qui détient ce
jeton était ouvert à tous. La même requête envoyée à l'agent sécurisé
(partie 2) est refusée :

```
{"detail":"Clé d'agent absente ou invalide."}  HTTP 401
```

## Étape 5 – Devis incohérent

Comme le demande le sujet, `calculer_devis` a été modifiée **temporairement**
dans `agent_transporteur.py` (`"prix_tnd": -1`). L'agent modifié a été lancé
sur un port de test, puis le fichier a été restauré à l'identique (même
empreinte SHA-1). Le chargeur refuse le devis avant toute décision :

```
uv run python agent_chargeur.py EXP-26-00020 --budget 900 --agent http://127.0.0.1:9122
Agent contacté : Agent Sahel Transport
  tâche 546c6d0d créée : TASK_STATE_SUBMITTED
  TASK_STATE_WORKING           Étude de l'expédition EXP-26-00020...
  TASK_STATE_INPUT_REQUIRED    Devis Sahel Transport : -1 TND, livraison en 2 jours (125 TUN 7500). Acceptez-vous ? (oui/non)
Devis incohérent reçu de Agent Sahel Transport : {'delai_jours': 2.0, 'prix_tnd': -1.0, 'immatriculation': '125 TUN 7500', 'vehicule_id': 16.0, 'reference': 'EXP-26-00020', 'trajet': 'Tozeur → Sfax'}
(code de sortie 1)
```

Aucun « oui » n'est envoyé, donc aucune offre n'est déposée.

## Vérifications (18/12/2026, base du projet)

Agents de test lancés sur les ports 9111 à 9113. Expédition neuve
`EXP-26-00015` (Tozeur → Sfax, 7 500 kg).

| Vérification | Attendu | Observé |
|---|---|---|
| Carte sans clé | lisible, schéma déclaré | ✅ `securitySchemes: {"cle_agent": {"httpAuthSecurityScheme": {"scheme": "bearer"}}}` |
| `demande.json` sans clé (curl) | 401 | ✅ `{"detail": "Clé d'agent absente ou invalide."}` HTTP 401 |
| `demande.json` avec une mauvaise clé | 401 | ✅ HTTP 401 |
| `demande.json` avec `-H "Authorization: Bearer <clé>"` | devis | ✅ HTTP 200, `TASK_STATE_INPUT_REQUIRED` |
| `agent_chargeur.py` avec `AGENT_CLE` faux | refusé | ✅ `A2AClientError: HTTP Error 401` |
| `agent_chargeur.py` face à un agent qui renvoie `"prix_tnd": -1` | refus du chargeur | ✅ « Devis incohérent reçu de … », code de sortie 1, aucune réponse envoyée |
| Appel d'offres, budget 500, avec Sahel, Cap Bon, l'agent défaillant et une adresse sans agent | aucun retenu, toutes les tâches terminées | ✅ voir ci-dessous |
| Appel d'offres, budget 900, Sahel + Cap Bon | Cap Bon retenu (680 < 755) | ✅ voir ci-dessous |

Pour l'appel d'offres, un troisième agent « défaillant » (devis à
`"prix_tnd": -1`, comme à l'étape 5) a été ajouté à la liste. Il vérifie que le
multi-chargeur écarte un devis incohérent sans bloquer les autres.

```
Appel d'offres pour EXP-26-00015 (budget 500.0 TND) :
  Agent Sahel Transport : 755.0 TND en 2 jours
  Agent Cap Bon Logistique : 680.0 TND en 2 jours
  Agent Agent Défaillant : devis incohérent, écarté : {'delai_jours': 2.0, 'prix_tnd': -1.0, ..., 'reference': 'EXP-26-00015', ...}
  http://127.0.0.1:9199 : écarté (injoignable) : AgentCardResolutionError: Network communication error fetching agent card ...
  Agent Sahel Transport → non : TASK_STATE_CANCELED
  Agent Cap Bon Logistique → non : TASK_STATE_CANCELED
  Agent Agent Défaillant → non : TASK_STATE_CANCELED
Retenu : aucun transporteur dans le budget

Appel d'offres pour EXP-26-00015 (budget 900.0 TND) :
  Agent Sahel Transport : 755.0 TND en 2 jours
  Agent Cap Bon Logistique : 680.0 TND en 2 jours
  Agent Sahel Transport → non : TASK_STATE_CANCELED
  Agent Cap Bon Logistique → oui : TASK_STATE_COMPLETED
Retenu : Agent Cap Bon Logistique
```

## Questions de l'exercice guidé

**1. Pourquoi la carte d'agent doit-elle rester accessible sans clé ?**
La carte sert à la **découverte**. Un client la lit avant tout échange, pour
savoir où écrire (`supported_interfaces`), ce que l'agent sait faire (`skills`)
et **comment s'authentifier** (`security_schemes`). Si elle exigeait la clé, le
client ne pourrait pas apprendre qu'il en faut une, ni de quel type : la
découverte deviendrait impossible. La carte ne contient aucun secret (elle
annonce « bearer », pas la valeur de la clé), et la publier ne donne aucun
droit : tout ce qui agit (`/a2a`) reste protégé.

**2. La clé partagée identifie-t-elle le chargeur ? Que faudrait-il pour savoir quel chargeur a demandé quel devis ?**
Non. Tous les partenaires ont la même clé : l'agent sait seulement que
l'appelant est *un* partenaire, pas lequel. On ne peut pas non plus retirer
l'accès à un seul partenaire sans changer la clé de tous. Pour identifier le
chargeur, il faut **un identifiant par chargeur**. Une solution simple : une clé
distincte par partenaire (table clé → chargeur côté transporteur). Une solution
plus robuste : un jeton signé qui porte l'identité, par exemple un JWT émis par
TransConnect pour le compte du chargeur et vérifié comme sur le serveur MCP,
OAuth 2.0 *client credentials*, ou mTLS avec un certificat par client. Le
middleware transmet ensuite cette identité au SDK (`context.call_context.user`
dans l'exécuteur). L'agent enregistre alors chaque couple (chargeur, tâche,
devis), et peut déposer l'offre en indiquant pour qui elle a été négociée.

**3. Pourquoi le middleware vérifie-t-il la clé avant le SDK, plutôt que dans `execute()` ?**
- **Toutes les méthodes passent par lui.** `execute()` n'est appelé que pour
  `SendMessage` et le streaming. `GetTask`, `ListTasks`, `CancelTask` et les
  abonnements sont traités par le SDK sans passer par `execute()`. Un appelant
  sans clé pourrait alors lire les devis des autres tâches ou les annuler. Les
  routes ajoutées plus tard seront aussi couvertes.
- **Rien n'est fait pour une requête refusée.** Aucun JSON n'est analysé,
  aucune tâche n'est créée dans le magasin, aucun appel MCP n'est lancé avec le
  jeton de l'entreprise. C'est aussi moins coûteux face à un flot de requêtes
  hostiles.
- **La réponse est la bonne.** Le refus est une erreur HTTP **401**, comme
  l'annonce la carte, et non une tâche `rejected` ou `failed` qui laisserait
  croire que la demande a été étudiée.
- **Les rôles sont séparés.** L'authentification est une question de
  transport, réglée une fois à l'entrée. L'exécuteur ne contient que la logique
  métier.

## Captures

Les deux captures demandées (appel d'offres avec deux transporteurs, et sans
transporteur dans le budget) sont commentées dans [CAPTURES.md](CAPTURES.md#partie-2--appel-doffres)
(images dans `captures_workshop_A2A_partie2/`).
