"""Agent d'un chargeur : appel d'offres auprès de plusieurs transporteurs (A2A).

1. Demande un devis à tous les agents de la liste, en parallèle.
2. Écarte les agents qui rejettent la demande et les devis incohérents.
3. Retient le devis le moins cher dans le budget et lui répond « oui ».
4. Répond « non » à tous les autres, pour que chaque tâche se termine.
5. Affiche un résumé.

Lancement :
    uv run python agent_chargeur_multi.py EXP-26-00015 --budget 900 \
        --agents http://127.0.0.1:9101 http://127.0.0.1:9102
"""

import argparse
import asyncio
import os
from dataclasses import dataclass, field

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import get_data_parts, get_message_text, new_data_message, new_text_message
from a2a.types import Role, SendMessageRequest, TaskState

from agent_chargeur import devis_coherent  # charge aussi le fichier .env


@dataclass
class Reponse:
    """Ce qu'un agent transporteur a répondu au premier tour."""

    nom: str
    etat: str  # nom de l'état A2A, ou « injoignable »
    texte: str = ""
    devis: dict | None = None
    valide: bool = False
    # Gardés ouverts jusqu'au second tour (tâche en input-required)
    client: object = field(default=None, repr=False)
    http: httpx.AsyncClient | None = field(default=None, repr=False)
    task_id: str = ""
    context_id: str = ""

    @property
    def en_attente(self) -> bool:
        return self.etat == "TASK_STATE_INPUT_REQUIRED"

    async def fermer(self) -> None:
        if self.client is not None:
            await self.client.close()
        if self.http is not None:
            await self.http.aclose()


async def dernier_statut(client, message):
    """Envoie un message en streaming ; renvoie le dernier statut de la tâche."""
    dernier, ids = None, ("", "")
    async for evenement in client.send_message(SendMessageRequest(message=message)):
        if evenement.HasField("task"):
            dernier = evenement.task.status
            ids = (evenement.task.id, evenement.task.context_id)
        elif evenement.HasField("status_update"):
            dernier = evenement.status_update.status
            ids = (evenement.status_update.task_id, evenement.status_update.context_id)
    return dernier, ids


async def demander_devis(url: str, reference: str, cle: str) -> Reponse:
    """Premier tour : s'arrête en input-required et garde le client ouvert."""
    http = httpx.AsyncClient(headers={"Authorization": f"Bearer {cle}"}, timeout=30)
    try:
        # La carte est publique : lue sans clé
        async with httpx.AsyncClient(timeout=10) as http_carte:
            carte = await A2ACardResolver(http_carte, url).get_agent_card()
        if "devis_transport" not in {c.id for c in carte.skills}:
            await http.aclose()
            return Reponse(carte.name, "écarté", "ne propose pas de devis de transport")
        client = await create_client(
            carte, client_config=ClientConfig(streaming=True, httpx_client=http)
        )
        statut, (task_id, context_id) = await dernier_statut(
            client, new_data_message({"reference": reference}, role=Role.ROLE_USER)
        )
    except Exception as erreur:  # agent arrêté, clé refusée, réponse illisible...
        await http.aclose()
        return Reponse(url, "injoignable", f"{type(erreur).__name__}: {erreur}")

    reponse = Reponse(
        nom=carte.name,
        etat=TaskState.Name(statut.state),
        texte=get_message_text(statut.message, delimiter=" "),
        client=client,
        http=http,
        task_id=task_id,
        context_id=context_id,
    )
    if reponse.en_attente:
        donnees = get_data_parts(statut.message.parts)
        reponse.devis = donnees[0] if donnees and isinstance(donnees[0], dict) else {}
        # Ne jamais faire confiance aveuglément aux données d'un autre agent
        reponse.valide = devis_coherent(reponse.devis, reference)
    else:  # rejected, failed... : rien à répondre
        await reponse.fermer()
    return reponse


async def repondre(reponse: Reponse, decision: str) -> str:
    """Second tour : envoie « oui » ou « non » dans la même tâche."""
    try:
        statut, _ = await dernier_statut(
            reponse.client,
            new_text_message(
                decision,
                role=Role.ROLE_USER,
                task_id=reponse.task_id,
                context_id=reponse.context_id,
            ),
        )
        etat = TaskState.Name(statut.state)
        if statut.state == TaskState.TASK_STATE_FAILED:
            etat += f" ({get_message_text(statut.message, delimiter=' ')})"
        return etat
    except Exception as erreur:
        return f"erreur {type(erreur).__name__}: {erreur}"
    finally:
        await reponse.fermer()


def decrire(reponse: Reponse) -> str:
    if reponse.valide:
        d = reponse.devis
        return f"{d['prix_tnd']} TND en {int(d['delai_jours'])} jours"
    if reponse.en_attente:
        return f"devis incohérent, écarté : {reponse.devis}"
    return f"écarté ({reponse.etat}) : {reponse.texte}"


async def main(reference: str, budget: float, urls: list[str]) -> None:
    cle = os.environ["AGENT_CLE"]

    # 1. Demandes de devis en parallèle
    reponses = await asyncio.gather(
        *(demander_devis(url, reference, cle) for url in urls)
    )
    print(f"Appel d'offres pour {reference} (budget {budget} TND) :")
    for r in reponses:
        print(f"  {r.nom} : {decrire(r)}")

    # 2-3. Le moins cher parmi les devis cohérents et dans le budget
    dans_budget = [r for r in reponses if r.valide and r.devis["prix_tnd"] <= budget]
    retenu = min(dans_budget, key=lambda r: r.devis["prix_tnd"], default=None)

    # 4. « oui » au retenu, « non » à tous les autres agents en attente
    en_attente = [r for r in reponses if r.en_attente]
    decisions = ["oui" if r is retenu else "non" for r in en_attente]
    etats = await asyncio.gather(
        *(repondre(r, d) for r, d in zip(en_attente, decisions))
    )

    # 5. Résumé
    for r, decision, etat in zip(en_attente, decisions, etats):
        print(f"  {r.nom} → {decision} : {etat}")
    print(f"Retenu : {retenu.nom if retenu else 'aucun transporteur dans le budget'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Agent chargeur TransConnect : appel d'offres (client A2A)"
    )
    parser.add_argument("reference")
    parser.add_argument(
        "--budget", type=float, required=True, help="Budget maximal en TND"
    )
    parser.add_argument(
        "--agents",
        nargs="+",
        default=["http://127.0.0.1:9101", "http://127.0.0.1:9102"],
        help="Adresses des agents transporteurs",
    )
    args = parser.parse_args()
    asyncio.run(main(args.reference, args.budget, args.agents))
