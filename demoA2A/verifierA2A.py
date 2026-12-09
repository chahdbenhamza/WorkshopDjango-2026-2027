"""Tests automatiques de l'agent, sans lancer de serveur ni de réseau.
Lancement : python verifier_a2a.py
"""
import asyncio
import logging

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers import get_data_parts, new_text_message
from a2a.types import Role, SendMessageRequest, TaskState
from agent_bibliothecaire import CARTE, app


async def envoyer(client, texte, tache=None):
    message = new_text_message(texte, role=Role.ROLE_USER)
    if tache:
        message.task_id = tache.id
        message.context_id = tache.context_id
    async for reponse in client.send_message(SendMessageRequest(message=message)):
        return reponse.task


async def main():
    logging.disable(logging.WARNING)  # masque les journaux techniques du SDK
    assert [skill.id for skill in CARTE.skills] == ["recherche", "emprunt"]
    assert CARTE.supported_interfaces[0].url.endswith("/a2a")

    # L'application de l'agent est appelée directement, en mémoire
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app))
    try:
        config = ClientConfig(streaming=False, httpx_client=http)
        client = await create_client(CARTE, client_config=config)

        tache = await envoyer(client, "cherche prince")
        assert tache.status.state == TaskState.TASK_STATE_COMPLETED
        assert get_data_parts(tache.artifacts[0].parts)[0]["result"][0]["code"] == "LIV-001"

        tache = await envoyer(client, "cherche camus")
        assert tache.status.state == TaskState.TASK_STATE_COMPLETED
        assert get_data_parts(tache.artifacts[0].parts)[0]["result"][0]["code"] == "LIV-002"

        tache = await envoyer(client, "emprunte LIV-003")
        assert tache.status.state == TaskState.TASK_STATE_INPUT_REQUIRED
        tache = await envoyer(client, "non", tache)
        assert tache.status.state == TaskState.TASK_STATE_CANCELED

        tache = await envoyer(client, "emprunte LIV-002")  # déjà emprunté
        assert tache.status.state == TaskState.TASK_STATE_INPUT_REQUIRED
        tache = await envoyer(client, "oui", tache)
        assert tache.status.state == TaskState.TASK_STATE_FAILED

        tache = await envoyer(client, "emprunte LIV-003")
        assert tache.status.state == TaskState.TASK_STATE_INPUT_REQUIRED
        tache = await envoyer(client, "oui", tache)
        assert tache.status.state == TaskState.TASK_STATE_COMPLETED
        assert get_data_parts(tache.artifacts[0].parts)[0]["code"] == "LIV-003"

        tache = await envoyer(client, "bonjour")
        assert tache.status.state == TaskState.TASK_STATE_REJECTED
        await client.close()
    finally:
        await http.aclose()
    print("Tous les tests passent.")


if __name__ == "__main__":
    asyncio.run(main())
