"""Agent A2A « Bibliothécaire » : il cherche et emprunte des livres en utilisant le serveur MCP
bibliotheque_simple.py.
Lancement : python agent_bibliothecaire.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mcp_tp"))

import uvicorn
from mcp import Client
from starlette.applications import Starlette
from a2a.helpers import new_data_part, new_task_from_user_message, new_text_part
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from bibliotheque_simple import mcp as serveur_mcp

# 1. La carte d'agent : sa fiche d'identité publique
CARTE = AgentCard(
    name="Bibliothécaire",
    description="Cherche et emprunte des livres.",
    version="1.0.0",
    supported_interfaces=[
        AgentInterface(
            protocol_binding="JSONRPC",
            protocol_version="1.0",
            url="http://127.0.0.1:9001/a2a",
        ),
    ],
    capabilities=AgentCapabilities(),
    default_input_modes=["text/plain"],
    default_output_modes=["application/json"],
    skills=[
        AgentSkill(
            id="recherche",
            name="Rechercher un livre",
            description="Exemple : cherche prince",
            tags=["livres"],
        ),
        AgentSkill(
            id="emprunt",
            name="Emprunter un livre",
            description="Exemple : emprunte LIV-001 (avec confirmation)",
            tags=["livres"],
        ),
    ],
)


# 2. L'exécuteur : le SDK l'appelle à chaque message reçu
class Bibliothecaire(AgentExecutor):
    def __init__(self):
        self.a_confirmer = {}  # identifiant de tâche -> code du livre

    async def execute(self, context, event_queue):
        # Premier message : on crée la tâche
        if context.current_task is None:
            await event_queue.enqueue_event(new_task_from_user_message(context.message))
        tache = TaskUpdater(event_queue, context.task_id, context.context_id)
        texte = context.get_user_input().strip()
        async with Client(serveur_mcp) as mcp:  # MCP à l'intérieur de l'agent
            # a) Le client répond à notre question de confirmation
            if context.task_id in self.a_confirmer:
                code = self.a_confirmer.pop(context.task_id)
                if texte != "oui":
                    await tache.cancel(dire(tache, "Emprunt annulé."))
                    return
                resultat = await mcp.call_tool("emprunter_livre", {"code": code})
                if resultat.is_error:
                    await tache.failed(dire(tache, resultat.content[0].text))
                    return
                await tache.add_artifact([new_data_part(resultat.structured_content)])
                await tache.complete(dire(tache, f"{code} emprunté."))
            # b) Une recherche : on répond tout de suite
            elif texte.startswith("cherche "):
                resultat = await mcp.call_tool(
                    "rechercher_livres", {"texte": texte[8:]}
                )
                await tache.add_artifact([new_data_part(resultat.structured_content)])
                await tache.complete(dire(tache, "Recherche terminée."))
            # c) Un emprunt : on demande d'abord confirmation
            elif texte.startswith("emprunte "):
                code = texte[9:].upper()
                self.a_confirmer[context.task_id] = code
                await tache.requires_input(
                    dire(tache, f"Confirmez-vous l'emprunt de {code} ? (oui/non)")
                )
            # d) Tout le reste est refusé
            else:
                await tache.reject(
                    dire(tache, "Je sais : « cherche … » ou « emprunte … ».")
                )

    async def cancel(self, context, event_queue):
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()


def dire(tache, texte):
    """Message de l'agent, joint à un changement d'état."""
    return tache.new_agent_message(parts=[new_text_part(texte)])


# 3. L'application web : la carte + le point d'accès JSON-RPC /a2a
gestionnaire = DefaultRequestHandler(
    agent_executor=Bibliothecaire(),
    task_store=InMemoryTaskStore(),
    agent_card=CARTE,
)
app = Starlette(
    routes=[
        *create_agent_card_routes(CARTE),
        *create_jsonrpc_routes(gestionnaire, rpc_url="/a2a"),
    ]
)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9001)
