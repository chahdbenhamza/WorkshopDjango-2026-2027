from . import django_bridge  # noqa: F401

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken as MCPAccessToken
from mcp.server.mcpserver.exceptions import ToolError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken

from EntrepriseApp.models import Entreprise, Utilisateur


class JWTTokenVerifier:
    """Vérifie les jetons d'accès émis par l'API Django."""

    async def verify_token(self, token: str) -> MCPAccessToken | None:
        try:
            jwt = AccessToken(token)
            user_id = jwt[api_settings.USER_ID_CLAIM]
        except (TokenError, KeyError):
            return None

        if not await Utilisateur.objects.filter(pk=user_id, is_active=True).aexists():
            return None

        return MCPAccessToken(
            token=token,
            client_id="transconnect",
            subject=str(user_id),
            scopes=[],
            expires_at=jwt["exp"],
        )


def utilisateur_courant() -> Utilisateur:
    access = get_access_token()
    if access is None:
        raise ToolError("Utilisateur non authentifié.")

    try:
        return Utilisateur.objects.select_related("entreprise").get(
            pk=access.subject,
            is_active=True,
        )
    except Utilisateur.DoesNotExist as exc:
        raise ToolError("Utilisateur non authentifié.") from exc


def entreprise_courante(type_requis: str | None = None) -> Entreprise:
    entreprise = getattr(utilisateur_courant(), "entreprise", None)
    if entreprise is None:
        raise ToolError("Votre compte n'est associé à aucune entreprise.")
    if type_requis and entreprise.type_entreprise != type_requis:
        raise ToolError(f"Action réservée aux entreprises de type {type_requis}.")
    return entreprise
