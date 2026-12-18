# Captures d'écran – Agents A2A TransConnect

- [Partie 1 – les cinq scénarios](#mise-en-place)
- [Partie 2 – appel d'offres](#partie-2--appel-doffres)

# Partie 1 – Scénarios

Essai du 18/12/2026, sur la base du projet après `seed_agents_demo`.
Expéditions de test :

| Référence | Trajet | Poids |
|---|---|---|
| EXP-26-00010 | Tozeur → Sfax | 7 500 kg |
| EXP-26-00011 | Tozeur → Sousse | 1 200 kg |
| EXP-26-00012 | Tozeur → Tunis | 800 kg |
| EXP-26-00013 | Sfax → Gabès | 700 kg |
| EXP-26-00014 | Tozeur → Bizerte | 30 000 kg |

L'agent Transporteur « Sahel Transport » (port 9101) dispose d'une camionnette
de 1 500 kg (`123 TUN 4567`) et d'une semi-remorque de 24 000 kg
(`124 TUN 1001`). Tarif : 80 TND de prise en charge + 0,09 TND/kg.

## Mise en place

**Terminal 1 : jeu de données et lancement de TransConnect** (Django + serveur
MCP, port 8000).

![Jeu de données et TransConnect](captures_workshop_A2A_partie1/00_transconnect_seed.png)

**Terminal 2 : jeton de l'entreprise et agent Transporteur.** Le jeton refresh
du compte `sahel` est obtenu par `POST /api/auth/jwt/` et écrit dans `.env`.
`test_connexion.py` confirme la connexion MCP (« Sahel Transport » et ses deux
véhicules). L'agent démarre ensuite sur le port 9101.

![Jeton, test de connexion et agent Transporteur](captures_workshop_A2A_partie1/00_agent_transporteur.png)

Les cinq scénarios suivants sont lancés depuis le terminal 3 avec
`agent_chargeur.py`.

## Scénario 1 – Devis accepté

```
uv run python agent_chargeur.py EXP-26-00011 --budget 300
```

![Scénario 1 – devis accepté](captures_workshop_A2A_partie1/01_devis_accepte.png)

La tâche passe par `SUBMITTED`, `WORKING` puis `INPUT_REQUIRED`, avec un devis
de **188,0 TND**, soit 80 + 0,09 × 1 200. Ce prix reste sous le budget de
300 TND, donc le chargeur répond « oui » dans la même tâche. L'agent dépose
l'offre avec l'outil MCP `proposer_offre`. Django renvoie l'offre créée
(statut `proposee`, transporteur 14 = Sahel Transport), transmise comme
artefact `offre`.
**État final : `TASK_STATE_COMPLETED`.**

## Scénario 2 – Devis trop cher

```
uv run python agent_chargeur.py EXP-26-00012 --budget 50
```

![Scénario 2 – devis trop cher](captures_workshop_A2A_partie1/02_devis_trop_cher.png)

Le devis de **152,0 TND** (80 + 0,09 × 800) dépasse le budget de 50 TND : le
chargeur répond « non ». L'agent annule la tâche sans rien déposer sur
TransConnect.
**État final : `TASK_STATE_CANCELED`.**

## Scénario 3 – Même expédition, une seconde fois

```
uv run python agent_chargeur.py EXP-26-00011 --budget 300
```

![Scénario 3 – offre déjà proposée](captures_workshop_A2A_partie1/03_offre_deja_proposee.png)

L'agent calcule le même devis et le chargeur l'accepte. Au dépôt, Django
refuse l'offre : `Offre.clean()` interdit une seconde offre `proposee` du même
transporteur sur une expédition. L'agent n'a pas à connaître cette règle : le
message d'erreur de Django est remonté tel quel dans la tâche.
**État final : `TASK_STATE_FAILED`.**

## Scénario 4 – Expédition inconnue

```
uv run python agent_chargeur.py EXP-26-09999 --budget 300
```

![Scénario 4 – expédition inconnue](captures_workshop_A2A_partie1/04_expedition_inconnue.png)

La lecture de la ressource MCP `transconnect://expeditions/EXP-26-09999`
échoue (« Aucune expédition publiée EXP-26-09999 »). L'agent rejette la demande
dès le premier tour, sans proposer de devis.
**État final : `TASK_STATE_REJECTED`.**

## Scénario 5 – Flotte trop petite

```
uv run python agent_chargeur.py EXP-26-00014 --budget 5000
```

![Scénario 5 – flotte trop petite](captures_workshop_A2A_partie1/05_flotte_trop_petite.png)

L'expédition pèse 30 000 kg. Aucun véhicule de Sahel Transport ne convient : la
camionnette porte 1 500 kg, et la semi-remorque 24 000 kg au plus (plafond de
26 000 kg pour ce type). L'agent rejette la demande sans proposer de devis.
**État final : `TASK_STATE_REJECTED`.**

## Récapitulatif

| # | Scénario | Commande | Attendu | Obtenu |
|---|---|---|---|---|
| 1 | Devis accepté | `EXP-26-00011 --budget 300` | `completed` + artefact `offre` | ✅ `COMPLETED`, offre 188,00 TND |
| 2 | Devis trop cher | `EXP-26-00012 --budget 50` | `canceled` | ✅ `CANCELED` |
| 3 | Même expédition, une seconde fois | `EXP-26-00011 --budget 300` | `failed` : offre déjà proposée | ✅ `FAILED` |
| 4 | Expédition inconnue | `EXP-26-09999 --budget 300` | `rejected` | ✅ `REJECTED` |
| 5 | Flotte trop petite (30 000 kg) | `EXP-26-00014 --budget 5000` | `rejected` | ✅ `REJECTED` |

Remarque : l'avertissement `VIRTUAL_ENV ... does not match` visible sur les
captures est sans effet. Le venv du projet Django était activé dans le
terminal, et `uv` utilise bien celui de `transconnect-agents`. Pour le faire
disparaître, tapez `deactivate` avant de lancer les agents.

---

# Partie 2 – Appel d'offres

Trois agents lancés : Sahel Transport (port 9101, 80 TND + 0,09 TND/kg),
Cap Bon Logistique (port 9102, 80 TND + 0,08 TND/kg) et l'agent Chargeur
`agent_chargeur_multi.py`. Les deux transporteurs exigent la clé `AGENT_CLE`,
que le chargeur envoie dans l'en-tête `Authorization: Bearer`.

Expédition neuve `EXP-26-00018` (Tozeur → Sfax, 7 500 kg), créée avec
`seed_agents_demo --nouvelle-expedition` : un transporteur ne peut proposer
qu'une offre par expédition.

## Appel d'offres avec deux transporteurs

```
uv run python agent_chargeur_multi.py EXP-26-00018 --budget 900
```

![Appel d'offres avec deux transporteurs](captures_workshop_A2A_partie2/01_appel_offres_deux_transporteurs.png)

Les deux devis sont demandés en parallèle : Sahel Transport **755,0 TND**
(80 + 0,09 × 7 500) et Cap Bon Logistique **680,0 TND** (80 + 0,08 × 7 500). Les
deux sont cohérents et dans le budget de 900 TND. Le chargeur retient le moins
cher et répond « oui » à Cap Bon : l'offre est déposée sur TransConnect
(`TASK_STATE_COMPLETED`). Il répond « non » à Sahel, dont la tâche se termine
en `TASK_STATE_CANCELED` au lieu de rester en `input-required`.
**Retenu : Agent Cap Bon Logistique.**

## Appel d'offres sans transporteur dans le budget

```
uv run python agent_chargeur_multi.py EXP-26-00018 --budget 500
```

![Appel d'offres sans transporteur dans le budget](captures_workshop_A2A_partie2/02_appel_offres_hors_budget.png)

Les mêmes devis (755,0 et 680,0 TND) dépassent tous les deux le budget de
500 TND. Le chargeur répond « non » aux deux agents : les deux tâches se
terminent en `TASK_STATE_CANCELED` et aucune offre n'est déposée.
**Retenu : aucun transporteur dans le budget.**
