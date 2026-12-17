from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from . import django_bridge  # noqa: F401

from asgiref.sync import async_to_sync
from django.test import TestCase
from django.utils import timezone
from mcp import Client
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from EntrepriseApp.models import Entreprise, Utilisateur
from ExpeditionApp.models import Expedition
from OffreApp.models import Offre
from VehiculesApp.models import Vehicule
from .mcp_auth import JWTTokenVerifier
from .server import (
    changer_disponibilite,
    comparer_offres,
    fiche_entreprise_courante,
    fiche_expedition,
    mes_expeditions,
    mes_vehicules,
    offres_recues,
    publier_expedition,
    proposer_offre,
    rechercher_expeditions,
    retirer_offre,
    trajets_compatibles,
    mcp,
)


class TransConnectMCPTests(TestCase):
    def setUp(self) -> None:
        self.chargeur_a = self._create_company(
            "chargeur_a",
            "chargeur.a@gmail.com",
            "Chargeur A",
            "1234567AAM101",
            "chargeur",
        )
        self.chargeur_b = self._create_company(
            "chargeur_b",
            "chargeur.b@gmail.com",
            "Chargeur B",
            "1234567AAM102",
            "chargeur",
        )
        self.transporteur_a = self._create_company(
            "transporteur_a",
            "transporteur.a@gmail.com",
            "Transporteur A",
            "1234567BAM101",
            "transporteur",
        )
        self.transporteur_b = self._create_company(
            "transporteur_b",
            "transporteur.b@gmail.com",
            "Transporteur B",
            "1234567BAM102",
            "transporteur",
        )
        self.expedition_a = self._create_expedition(
            self.chargeur_a,
            "Tunis",
            "Sfax",
        )
        self.expedition_b = self._create_expedition(
            self.chargeur_b,
            "Sousse",
            "Gabes",
        )
        self.vehicule_a = self._create_vehicle(self.transporteur_a, "111 TUN 1101")
        self.vehicule_b = self._create_vehicle(self.transporteur_b, "222 TUN 2202")

    def _create_company(
        self,
        username: str,
        email: str,
        name: str,
        fiscal_id: str,
        company_type: str,
    ) -> Entreprise:
        user = Utilisateur.objects.create_user(
            username=username,
            email=email,
            password="Workshop-Test-Password-123!",
            roles=company_type,
        )
        return Entreprise.objects.create(
            gerant=user,
            raison_sociale=name,
            matricule_fiscal=fiscal_id,
            type_entreprise=company_type,
            adresse=f"Adresse de test pour {name}, Tunis",
        )

    def _create_expedition(
        self,
        entreprise: Entreprise,
        depart: str,
        arrivee: str,
    ) -> Expedition:
        return Expedition.objects.create(
            entreprise=entreprise,
            ville_depart=depart,
            ville_arrive=arrivee,
            date_souhaitée=timezone.now() + timedelta(days=3),
            poid_kg=Decimal("300.00"),
            description="Marchandise de test",
            statut="publiee",
        )

    def _create_vehicle(self, entreprise: Entreprise, plate: str) -> Vehicule:
        return Vehicule.objects.create(
            immatriculation=plate,
            type_vehicule="camionnette",
            capacite_kg=1000,
            entreprise=entreprise,
        )

    def _create_offer(
        self,
        expedition: Expedition,
        entreprise: Entreprise,
        vehicule: Vehicule,
        price: str,
        delay: int,
    ) -> Offre:
        return Offre.objects.create(
            expedition=expedition,
            transporteur=entreprise,
            vehicule=vehicule,
            prix=Decimal(price),
            delai_jours=delay,
        )

    def test_search_filters_published_expeditions_case_insensitively(self) -> None:
        results = rechercher_expeditions(ville_depart="tUNIS")
        self.assertEqual([item["reference"] for item in results], [self.expedition_a.reference])
        self.assertTrue(all(item["statut"] == "publiee" for item in results))

    async def test_server_registers_all_workshop_tools(self) -> None:
        async with Client(mcp) as client:
            tools = {tool.name for tool in (await client.list_tools()).tools}
        self.assertEqual(
            tools,
            {
                "rechercher_expeditions",
                "mes_vehicules",
                "proposer_offre",
                "changer_disponibilite",
                "publier_expedition",
                "mes_expeditions",
                "offres_recues",
                "retirer_offre",
            },
        )

    def test_jwt_verifier_accepts_active_access_tokens_only(self) -> None:
        user = self.chargeur_a.gerant
        access_token = AccessToken.for_user(user)
        verifier = async_to_sync(JWTTokenVerifier().verify_token)

        verified = verifier(str(access_token))
        self.assertEqual(verified.subject, str(user.pk))
        self.assertIsNone(verifier(str(RefreshToken.for_user(user))))

        user.is_active = False
        user.save(update_fields=["is_active"])
        self.assertIsNone(verifier(str(access_token)))

    def test_resource_hides_unpublished_and_unknown_expeditions(self) -> None:
        self.assertEqual(
            fiche_expedition(self.expedition_a.reference)["nombre_offres"],
            0,
        )
        self.expedition_a.statut = "Attribue"
        self.expedition_a.save()
        with self.assertRaises(ResourceNotFoundError):
            fiche_expedition(self.expedition_a.reference)

    def test_prompts_include_user_inputs_and_confirmation(self) -> None:
        self.assertIn("Sfax", trajets_compatibles("Sfax", "111 TUN 1101"))
        prompt = comparer_offres("EXP-TEST")
        self.assertIn("EXP-TEST", prompt)
        self.assertIn("n'accepte aucune offre", prompt)

    def test_publishing_uses_authenticated_company_and_validates_business_rules(self) -> None:
        company = self.chargeur_a
        with patch("mcp_tp.server.entreprise_courante", return_value=company):
            result = publier_expedition(
                "Sfax",
                "Tunis",
                timezone.localdate() + timedelta(days=2),
                250,
                "Colis test",
            )
            self.assertEqual(result["entreprise"], company.pk)

            with self.assertRaises(ToolError):
                publier_expedition(
                    "Tunis",
                    "tunis",
                    timezone.localdate() + timedelta(days=2),
                    250,
                    "Colis test",
                )
            with self.assertRaises(ToolError):
                publier_expedition(
                    "Tunis",
                    "Sfax",
                    timezone.localdate() - timedelta(days=1),
                    250,
                    "Colis test",
                )
            with self.assertRaises(ToolError):
                publier_expedition(
                    "Tunis",
                    "Sfax",
                    timezone.localdate() + timedelta(days=2),
                    0,
                    "Colis test",
                )

    def test_carrier_vehicle_and_offer_actions_are_owner_scoped(self) -> None:
        with patch("mcp_tp.server.entreprise_courante", return_value=self.transporteur_a):
            with self.assertRaises(ToolError):
                changer_disponibilite(self.vehicule_b.pk, False)
            self.vehicule_b.refresh_from_db()
            self.assertTrue(self.vehicule_b.disponibilite)

            offer = self._create_offer(
                self.expedition_a,
                self.transporteur_a,
                self.vehicule_a,
                "250.00",
                3,
            )
            with self.assertRaises(ToolError):
                retirer_offre(
                    self._create_offer(
                        self.expedition_b,
                        self.transporteur_b,
                        self.vehicule_b,
                        "300.00",
                        2,
                    ).pk
                )
            result = retirer_offre(offer.pk)
            self.assertTrue(result["supprimee"])
            self.assertFalse(Offre.objects.filter(pk=offer.pk).exists())

            changer_disponibilite(self.vehicule_a.pk, False)
            self.vehicule_a.refresh_from_db()
            self.assertFalse(self.vehicule_a.disponibilite)

    def test_vehicle_list_contains_only_the_connected_carriers_vehicles(self) -> None:
        with patch("mcp_tp.server.entreprise_courante", return_value=self.transporteur_a):
            results = mes_vehicules()
        self.assertEqual([item["id"] for item in results], [self.vehicule_a.pk])

    def test_proposing_offer_uses_authenticated_company_and_serializer_rules(self) -> None:
        with (
            patch("mcp_tp.server.entreprise_courante", return_value=self.transporteur_a),
            patch(
                "mcp_tp.server.utilisateur_courant",
                return_value=self.transporteur_a.gerant,
            ),
        ):
            result = proposer_offre(
                self.expedition_a.reference,
                self.vehicule_a.pk,
                300,
                3,
            )
            offer = Offre.objects.get(pk=result["id"])
            self.assertEqual(offer.transporteur, self.transporteur_a)

            with self.assertRaises(ToolError):
                proposer_offre(
                    self.expedition_a.reference,
                    self.vehicule_b.pk,
                    400,
                    4,
                )
            with self.assertRaises(ToolError):
                proposer_offre(
                    self.expedition_a.reference,
                    self.vehicule_a.pk,
                    0,
                    4,
                )

    def test_shipper_only_sees_own_expeditions_and_received_offers(self) -> None:
        offer_exp_a = self._create_offer(
            self.expedition_a,
            self.transporteur_a,
            self.vehicule_a,
            "300.00",
            4,
        )
        cheaper_offer = self._create_offer(
            self.expedition_a,
            self.transporteur_b,
            self.vehicule_b,
            "200.00",
            5,
        )
        with patch("mcp_tp.server.entreprise_courante", return_value=self.chargeur_a):
            results = mes_expeditions()
            self.assertEqual(
                [item["reference"] for item in results],
                [self.expedition_a.reference],
            )
            offers = offres_recues(self.expedition_a.reference)
            self.assertEqual(
                [item["id"] for item in offers],
                [cheaper_offer.pk, offer_exp_a.pk],
            )
            self.assertEqual(offers[0]["type_vehicule"], "camionnette")
            with self.assertRaises(ToolError):
                offres_recues(self.expedition_b.reference)

    def test_company_resource_omits_manager_account(self) -> None:
        with patch("mcp_tp.server.entreprise_courante", return_value=self.chargeur_a):
            result = fiche_entreprise_courante()
        self.assertNotIn("gerant", result)

