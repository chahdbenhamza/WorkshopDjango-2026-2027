"""Connexion de l'agent au serveur MCP TransConnect (workshop MCP).

L'agent agit pour UNE entreprise : il utilise le jeton refresh de son compte,
l'échange contre un jeton d'accès, puis appelle le serveur MCP avec ce jeton.
"""

import os
from contextlib import asynccontextmanager

import httpx2
from dotenv import load_dotenv
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

# AGENT_ENV permet de lancer un second agent avec le jeton d'une autre
# entreprise (partie 2) : AGENT_ENV=.env.capbon uv run python agent_transporteur.py
load_dotenv(os.environ.get("AGENT_ENV", ".env"))

URL_TRANSCONNECT = os.environ.get("TRANSCONNECT_URL", "http://127.0.0.1:8000")
# Dans ce projet Django, SimpleJWT est monté sur /api/auth/jwt/ (et non /api/token/).
ROUTE_REFRESH = os.environ.get("TRANSCONNECT_REFRESH_PATH", "/api/auth/jwt/refresh/")


async def jeton_acces() -> str:
    """Échange le jeton refresh (longue durée) contre un jeton d'accès (court)."""
    async with httpx2.AsyncClient() as http:
        reponse = await http.post(
            f"{URL_TRANSCONNECT}{ROUTE_REFRESH}",
            json={"refresh": os.environ["TRANSCONNECT_REFRESH_TOKEN"]},
        )
        reponse.raise_for_status()
        return reponse.json()["access"]


@asynccontextmanager
async def connexion_mcp():
    """Ouvre un client MCP authentifié vers TransConnect."""
    jeton = await jeton_acces()
    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {jeton}"}
    ) as http:
        async with Client(
            streamable_http_client(f"{URL_TRANSCONNECT}/mcp", http_client=http)
        ) as mcp:
            yield mcp
