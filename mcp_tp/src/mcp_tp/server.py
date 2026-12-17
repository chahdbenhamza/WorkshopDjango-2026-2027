from datetime import date, datetime, time
from types import SimpleNamespace
from typing import Annotated, Any

from . import django_bridge  # noqa: F401

from django.utils import timezone
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .mcp_auth import JWTTokenVerifier, entreprise_courante, utilisateur_courant
from .mcp_utils import enregistrer
from EntrepriseApp.serializers import EntrepriseSerializer
from ExpeditionApp.models import Expedition
from ExpeditionApp.serializers import ExpeditionSerializer
from OffreApp.models import Offre
from OffreApp.serializers import OffreSerializer
from VehiculesApp.models import Vehicule
from VehiculesApp.serializers import VehiculeSerializer


mcp = MCPServer(
    "TransConnect",
    instructions="Serveur MCP de TransConnect pour le fret routier en Tunisie.",
    token_verifier=JWTTokenVerifier(),
    auth=AuthSettings(
        issuer_url="http://127.0.0.1:8000",
        resource_server_url="http://127.0.0.1:8000/mcp",
        validate_token_resource=False,
    ),
)


class MCPEntrepriseSerializer(EntrepriseSerializer):
    class Meta(EntrepriseSerializer.Meta):
        read_only_fields = ("gerant",)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def rechercher_expeditions(
    ville_depart: Annotated[
        str | None,
        Field(description="Ville de départ, ex. Sfax"),
    ] = None,
    ville_arrivee: Annotated[
        str | None,
        Field(description="Ville d'arrivée, ex. Tunis"),
    ] = None,
    date_min: Annotated[
        date | None,
        Field(description="Date souhaitée au plus tôt (AAAA-MM-JJ)"),
    ] = None,
    date_max: Annotated[
        date | None,
        Field(description="Date souhaitée au plus tard (AAAA-MM-JJ)"),
    ] = None,
    poids_max_kg: Annotated[
        float | None,
        Field(description="Poids maximal transportable, en kg", gt=0),
    ] = None,
) -> list[dict[str, Any]]:
    """Recherche les expéditions publiées, avec des filtres optionnels combinés."""
    queryset = Expedition.objects.filter(statut="publiee").order_by("date_souhaitée")
    if ville_depart:
        queryset = queryset.filter(ville_depart__iexact=ville_depart)
    if ville_arrivee:
        queryset = queryset.filter(ville_arrive__iexact=ville_arrivee)
    if date_min:
        queryset = queryset.filter(date_souhaitée__date__gte=date_min)
    if date_max:
        queryset = queryset.filter(date_souhaitée__date__lte=date_max)
    if poids_max_kg is not None:
        queryset = queryset.filter(poid_kg__lte=poids_max_kg)
    return ExpeditionSerializer(queryset[:20], many=True).data


@mcp.resource("transconnect://expeditions/{reference}", mime_type="application/json")
def fiche_expedition(reference: str) -> dict[str, Any]:
    """Fiche d'une expédition publiée, avec le nombre d'offres reçues."""
    expedition = Expedition.objects.filter(
        reference=reference,
        statut="publiee",
    ).first()
    if expedition is None:
        raise ResourceNotFoundError(f"Aucune expédition publiée {reference}.")

    data = dict(ExpeditionSerializer(expedition).data)
    data["nombre_offres"] = expedition.offre_set.count()
    return data


@mcp.prompt(title="Trajets compatibles avec mon véhicule")
def trajets_compatibles(ville_depart: str, immatriculation: str) -> str:
    """Prépare une recherche d'expéditions adaptée au véhicule du transporteur."""
    return (
        f"Je suis transporteur sur TransConnect. Trouve les expéditions au départ de "
        f"{ville_depart} cette semaine, compatibles avec mon véhicule {immatriculation}. "
        f"Utilise mes_vehicules pour connaître sa capacité, puis rechercher_expeditions. "
        f"Présente les résultats dans un tableau (référence, trajet, poids, date) "
        f"et ne propose aucune offre sans ma confirmation."
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def mes_vehicules() -> list[dict[str, Any]]:
    """Liste les véhicules de l'entreprise du transporteur connecté."""
    entreprise = entreprise_courante("transporteur")
    return VehiculeSerializer(
        entreprise.vehicules.order_by("immatriculation"),
        many=True,
    ).data


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
    )
)
def proposer_offre(
    reference: Annotated[
        str,
        Field(description="Référence de l'expédition publiée"),
    ],
    vehicule_id: Annotated[
        int,
        Field(description="Identifiant d'un de vos véhicules, obtenu via mes_vehicules"),
    ],
    prix_tnd: Annotated[
        float,
        Field(description="Prix proposé en dinars tunisiens", gt=0),
    ],
    delai_jours: Annotated[
        int,
        Field(description="Délai de livraison en jours", gt=0),
    ],
) -> dict[str, Any]:
    """Propose une offre sur une expédition publiée au nom du transporteur connecté."""
    entreprise = entreprise_courante("transporteur")
    expedition = Expedition.objects.filter(reference=reference).first()
    if expedition is None:
        raise ToolError(f"Aucune expédition {reference}.")

    serializer = OffreSerializer(
        data={
            "expedition": expedition.pk,
            "vehicule": vehicule_id,
            "prix": prix_tnd,
            "delai_jours": delai_jours,
        },
        context={"request": SimpleNamespace(user=utilisateur_courant())},
    )
    return enregistrer(serializer, transporteur=entreprise)


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
    )
)
def changer_disponibilite(
    vehicule_id: int,
    disponible: bool,
) -> dict[str, Any]:
    """Change la disponibilité d'un véhicule de l'entreprise connectée."""
    entreprise = entreprise_courante("transporteur")
    try:
        vehicule = Vehicule.objects.get(pk=vehicule_id, entreprise=entreprise)
    except Vehicule.DoesNotExist as exc:
        raise ToolError(f"Véhicule {vehicule_id} introuvable.") from exc

    vehicule.disponibilite = disponible
    vehicule.save(update_fields=["disponibilite", "updated_at"])
    return VehiculeSerializer(vehicule).data


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
    )
)
def publier_expedition(
    ville_depart: Annotated[
        str,
        Field(description="Ville de départ", min_length=1, max_length=20),
    ],
    ville_arrivee: Annotated[
        str,
        Field(description="Ville d'arrivée, différente du départ", min_length=1, max_length=20),
    ],
    date_souhaitee: Annotated[
        date,
        Field(description="Date souhaitée (AAAA-MM-JJ), aujourd'hui ou ultérieure"),
    ],
    poids_kg: Annotated[
        float,
        Field(description="Poids de l'expédition en kg", gt=0),
    ],
    description: Annotated[
        str,
        Field(description="Description de la marchandise", min_length=1, max_length=100),
    ],
) -> dict[str, Any]:
    """Publie une expédition au nom de l'entreprise chargeur connectée."""
    entreprise = entreprise_courante("chargeur")
    date_heure = timezone.make_aware(
        datetime.combine(date_souhaitee, time.min),
        timezone.get_current_timezone(),
    )
    serializer = ExpeditionSerializer(
        data={
            "ville_depart": ville_depart,
            "ville_arrive": ville_arrivee,
            "date_souhaitée": date_heure,
            "poid_kg": poids_kg,
            "description": description,
        },
    )
    return enregistrer(serializer, entreprise=entreprise)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def mes_expeditions(
    statut: Annotated[
        str | None,
        Field(description="Filtre facultatif sur le statut de l'expédition"),
    ] = None,
) -> list[dict[str, Any]]:
    """Liste uniquement les expéditions de l'entreprise chargeur connectée."""
    entreprise = entreprise_courante("chargeur")
    queryset = Expedition.objects.filter(entreprise=entreprise).order_by(
        "date_souhaitée",
    )
    if statut:
        queryset = queryset.filter(statut=statut)
    return ExpeditionSerializer(queryset[:20], many=True).data


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def offres_recues(
    reference: Annotated[
        str,
        Field(description="Référence d'une de vos expéditions"),
    ],
) -> list[dict[str, Any]]:
    """Liste par prix puis délai les offres reçues sur une expédition à vous."""
    entreprise = entreprise_courante("chargeur")
    expedition = Expedition.objects.filter(
        reference=reference,
        entreprise=entreprise,
    ).first()
    if expedition is None:
        raise ToolError(f"Expédition {reference} introuvable.")

    offres = list(
        Offre.objects.filter(expedition=expedition)
        .select_related("transporteur", "vehicule")
        .order_by("prix", "delai_jours")
    )
    results = OffreSerializer(offres, many=True).data
    for offre, result in zip(offres, results, strict=True):
        result["raison_sociale_transporteur"] = offre.transporteur.raison_sociale
        result["type_vehicule"] = offre.vehicule.type_vehicule
    return results


@mcp.prompt(title="Comparer les offres reçues")
def comparer_offres(reference: str) -> str:
    """Prépare une comparaison des offres reçues sans accepter d'offre."""
    return (
        f"Pour l'expédition {reference}, utilise offres_recues puis compare les offres "
        f"par prix en TND, délai et type de véhicule. Recommande une offre en expliquant "
        f"les compromis, mais n'accepte aucune offre et demande ma confirmation."
    )


@mcp.resource("transconnect://entreprises/moi", mime_type="application/json")
def fiche_entreprise_courante() -> dict[str, Any]:
    """Fiche de l'entreprise de l'utilisateur connecté, sans le compte gérant."""
    entreprise = entreprise_courante()
    data = dict(MCPEntrepriseSerializer(entreprise).data)
    data.pop("gerant", None)
    return data


@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
    )
)
def retirer_offre(offre_id: int) -> dict[str, Any]:
    """Retire une offre encore proposée appartenant au transporteur connecté."""
    entreprise = entreprise_courante("transporteur")
    offre = Offre.objects.filter(
        pk=offre_id,
        transporteur=entreprise,
        statut="proposee",
    ).first()
    if offre is None:
        raise ToolError(f"Offre {offre_id} introuvable.")

    offre.delete()
    return {"offre_id": offre_id, "supprimee": True}
