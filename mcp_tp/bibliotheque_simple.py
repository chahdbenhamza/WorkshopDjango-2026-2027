"""Serveur MCP minimal : une petite bibliothèque.

Lancer :  python bibliotheque_simple.py          (stdio)
          python bibliotheque_simple.py --http   (http://127.0.0.1:8001/mcp)
"""
import sys
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

mcp = MCPServer("bibliotheque")


class Livre(BaseModel):
    code: str
    titre: str
    auteur: str
    disponible: bool


CATALOGUE = {
    "LIV-001": Livre(code="LIV-001", titre="Le Petit Prince", auteur="Saint-Exupéry", disponible=True),
    "LIV-002": Livre(code="LIV-002", titre="L'Étranger", auteur="Albert Camus", disponible=False),
    "LIV-003": Livre(code="LIV-003", titre="Le Prophète", auteur="Khalil Gibran", disponible=True),
}


# --- Outils : des actions que le modèle peut appeler ---

@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def lister_livres() -> list[Livre]:
    """Renvoie tous les livres du catalogue."""
    return list(CATALOGUE.values())


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def rechercher_livres(
    texte: Annotated[str, Field(description="Mot du code, du titre ou de l'auteur", min_length=2)],
) -> list[Livre]:
    """Recherche des livres par code, titre ou auteur (au plus 10 résultats)."""
    texte = texte.lower()
    resultats = [
        livre for livre in CATALOGUE.values()
        if texte in livre.code.lower() or texte in livre.titre.lower() or texte in livre.auteur.lower()
    ]
    return resultats[:10]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, idempotent_hint=False))
def emprunter_livre(
    code: Annotated[str, Field(description="Code du livre, ex. LIV-001", pattern=r"^LIV-\d{3}$")],
) -> Livre:
    """Emprunte un livre disponible, à partir de son code (ex. LIV-001)."""
    livre = CATALOGUE.get(code)
    if livre is None:
        raise ToolError(f"Aucun livre {code}. Utilisez rechercher_livres pour trouver un code.")
    if not livre.disponible:
        raise ToolError(f"« {livre.titre} » est déjà emprunté.")
    livre.disponible = False
    return livre


# --- Ressource : un document que l'application peut lire ---

@mcp.resource("bibliotheque://reglement")
def reglement() -> str:
    """Règlement de prêt de la bibliothèque."""
    return "Durée de prêt : 14 jours. Trois livres au plus par lecteur."


# --- Prompt : un modèle de demande choisi par l'utilisateur ---

@mcp.prompt()
def conseil_lecture(theme: str) -> str:
    """Demande un conseil de lecture sur un thème."""
    return f"Conseille-moi un livre disponible sur le thème « {theme} », en une phrase."


if __name__ == "__main__":
    if "--http" in sys.argv:
        mcp.run("streamable-http", port=8001)
    else:
        mcp.run()
