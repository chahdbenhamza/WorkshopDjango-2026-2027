# Agents A2A – TransConnect (partie 1)

Deux agents qui négocient un transport. L'agent **Chargeur** (client A2A)
demande un devis à l'agent **Transporteur** (serveur A2A). Ce dernier agit sur
TransConnect par le serveur MCP du workshop précédent (`mcp_tp`), avec le jeton
JWT de son entreprise.

```
agent_chargeur.py  ──A2A──▶  agent_transporteur.py  ──MCP + JWT──▶  TransConnect (Django + /mcp)
                              Sahel Transport :9101                    :8000
                              Cap Bon Logistique :9102
```

| Fichier | Rôle |
|---|---|
| `transconnect.py` | Échange le jeton refresh contre un jeton d'accès, ouvre le client MCP authentifié |
| `test_connexion.py` | Vérifie la connexion MCP (`transconnect://entreprises/moi`, `mes_vehicules`) |
| `agent_transporteur.py` | Serveur A2A : carte d'agent, compétence `devis_transport`, exécuteur |
| `agent_chargeur.py` | Client A2A : découverte, demande de devis, décision selon le budget |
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

   Copiez `.env.example` en `.env` et collez la valeur `refresh`.
   **`.env` et `login.json` sont ignorés par git** : ne les commitez jamais. Le
   jeton refresh expire au bout d'un jour.

4. **Vérification** : `uv sync`, puis `uv run python test_connexion.py`

5. **Agents** :

   ```powershell
   uv run python agent_transporteur.py          # Sahel Transport, port 9101
   curl.exe http://127.0.0.1:9101/.well-known/agent-card.json

   # Second agent (jeton de capbon dans .env.capbon)
   $env:AGENT_ENV=".env.capbon"; $env:AGENT_NOM="Cap Bon Logistique"; $env:AGENT_PORT="9102"
   $env:AGENT_TARIF_FIXE="60"; $env:AGENT_TARIF_KG="0.1"
   uv run python agent_transporteur.py
   ```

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
