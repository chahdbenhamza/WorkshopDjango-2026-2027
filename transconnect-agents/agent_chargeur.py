"""Agent d'un chargeur : cherche un transporteur pour une expédition (client A2A).

Lancement :
    uv run python agent_chargeur.py EXP-26-00001 --budget 300
    uv run python agent_chargeur.py EXP-26-00001 --budget 300 --agent http://127.0.0.1:9102
"""

import argparse
import asyncio

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import (
    get_data_parts,
    get_message_text,
    new_data_message,
    new_text_message,
)
from a2a.types import Role, SendMessageRequest, TaskState


def afficher(evenement) -> None:
    """Affiche un événement du flux : tâche, changement d'état ou artefact."""
    if evenement.HasField("task"):
        print(
            f"  tâche {evenement.task.id[:8]} créée : "
            f"{TaskState.Name(evenement.task.status.state)}"
        )
    elif evenement.HasField("status_update"):
        statut = evenement.status_update.status
        print(
            f"  {TaskState.Name(statut.state):28} "
            f"{get_message_text(statut.message, delimiter=' ')}"
        )
    elif evenement.HasField("artifact_update"):
        artefact = evenement.artifact_update.artifact
        print(
            f"  artefact « {artefact.name} » : {get_data_parts(artefact.parts)[0]}"
        )


async def suivre(client, message):
    """Envoie un message en streaming ; renvoie le dernier statut reçu."""
    dernier = None
    async for evenement in client.send_message(SendMessageRequest(message=message)):
        afficher(evenement)
        if evenement.HasField("status_update"):
            dernier = evenement.status_update
    return dernier


async def main(reference: str, budget: float, url_agent: str) -> None:
    # 1. Découverte de l'agent transporteur et vérification de sa compétence
    async with httpx.AsyncClient() as http:
        carte = await A2ACardResolver(http, url_agent).get_agent_card()
    if "devis_transport" not in {c.id for c in carte.skills}:
        raise SystemExit(f"{carte.name} ne propose pas de devis de transport.")
    print(f"Agent contacté : {carte.name}")
    client = await create_client(carte, client_config=ClientConfig(streaming=True))

    # 2. Demande de devis : une partie données (JSON) plutôt que du texte libre
    statut = await suivre(
        client, new_data_message({"reference": reference}, role=Role.ROLE_USER)
    )

    # 3. Le transporteur attend notre accord : on décide selon le budget
    if statut and statut.status.state == TaskState.TASK_STATE_INPUT_REQUIRED:
        devis = get_data_parts(statut.status.message.parts)[0]
        decision = "oui" if devis["prix_tnd"] <= budget else "non"
        print(
            f"Décision du chargeur ({devis['prix_tnd']} TND, "
            f"budget {budget} TND) : {decision}"
        )
        await suivre(
            client,
            new_text_message(
                decision,
                role=Role.ROLE_USER,
                task_id=statut.task_id,
                context_id=statut.context_id,
            ),
        )
    await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Agent chargeur TransConnect (client A2A)"
    )
    parser.add_argument("reference")
    parser.add_argument(
        "--budget", type=float, required=True, help="Budget maximal en TND"
    )
    parser.add_argument(
        "--agent",
        default="http://127.0.0.1:9101",
        help="Adresse de l'agent transporteur",
    )
    args = parser.parse_args()
    asyncio.run(main(args.reference, args.budget, args.agent))
