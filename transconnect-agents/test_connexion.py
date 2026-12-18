"""Vérifie que l'agent sait parler au serveur MCP TransConnect avec son jeton."""

import asyncio

from transconnect import connexion_mcp


async def main():
    async with connexion_mcp() as mcp:
        ressource = await mcp.read_resource("transconnect://entreprises/moi")
        print("Connecté pour :", ressource.contents[0].text)
        resultat = await mcp.call_tool("mes_vehicules", {})
        for v in resultat.structured_content["result"]:
            etat = "disponible" if v["disponibilite"] else "indisponible"
            print(
                f"  véhicule {v['id']} : {v['immatriculation']} ({v['type_vehicule']}), "
                f"{v['capacite_kg']} kg, {etat}"
            )


asyncio.run(main())
