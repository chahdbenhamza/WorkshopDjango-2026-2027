from decimal import Decimal
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from rest_framework.test import APIClient

from EntrepriseApp.models import Utilisateur, Entreprise
from .models import Expedition
from VehiculesApp.models import Vehicule
from OffreApp.models import Offre


class ExpeditionAPISecurityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        test_password = get_random_string(24)
        self.chargeur_a = Utilisateur.objects.create_user(
            username='chargeur_a',
            email='chargeur.a@gmail.com',
            password=test_password,
            roles='chargeur',
        )
        self.entreprise_a = Entreprise.objects.create(
            gerant=self.chargeur_a,
            raison_sociale='Chargeur A',
            matricule_fiscal='1234567AAM001',
            type_entreprise='chargeur',
            adresse='Adresse valide Chargeur A, Tunis',
        )
        self.chargeur_b = Utilisateur.objects.create_user(
            username='chargeur_b',
            email='chargeur.b@gmail.com',
            password=test_password,
            roles='chargeur',
        )
        self.entreprise_b = Entreprise.objects.create(
            gerant=self.chargeur_b,
            raison_sociale='Chargeur B',
            matricule_fiscal='1234567AAM002',
            type_entreprise='chargeur',
            adresse='Adresse valide Chargeur B, Tunis',
        )
        self.expedition_a = Expedition.objects.create(
            entreprise=self.entreprise_a,
            ville_depart='Tunis',
            ville_arrive='Sousse',
            date_souhaitée=timezone.now() + timedelta(days=3),
            poid_kg=Decimal('100.00'),
            description='Expedition A',
            statut='publiee',
        )
        self.expedition_b = Expedition.objects.create(
            entreprise=self.entreprise_b,
            ville_depart='Sfax',
            ville_arrive='Gabes',
            date_souhaitée=timezone.now() + timedelta(days=3),
            poid_kg=Decimal('150.00'),
            description='Expedition B',
            statut='publiee',
        )
        self.list_url = reverse('expedition-list')

    def test_anonymous_list_returns_401(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 401)

    def test_transporteur_cannot_create_expedition(self):
        test_password = get_random_string(24)
        transporteur = Utilisateur.objects.create_user(
            username='transporteur_a',
            email='transporteur.a@gmail.com',
            password=test_password,
            roles='transporteur',
        )
        Entreprise.objects.create(
            gerant=transporteur,
            raison_sociale='Transporteur A',
            matricule_fiscal='1234567BAM001',
            type_entreprise='transporteur',
            adresse='Adresse valide Transporteur A, Tunis',
        )
        self.client.force_authenticate(transporteur)
        response = self.client.post(self.list_url, {
            'ville_depart': 'Tunis',
            'ville_arrive': 'Nabeul',
            'date_souhaitée': (timezone.now() + timedelta(days=2)).isoformat(),
            'poid_kg': '50.00',
            'description': 'Test transporteur',
        })
        self.assertEqual(response.status_code, 403)

    def test_chargeur_creates_for_its_own_enterprise(self):
        self.client.force_authenticate(self.chargeur_a)
        response = self.client.post(self.list_url, {
            'ville_depart': 'Tunis',
            'ville_arrive': 'Nabeul',
            'date_souhaitée': (timezone.now() + timedelta(days=2)).isoformat(),
            'poid_kg': '50.00',
            'description': 'Test chargeur',
            'entreprise': self.entreprise_b.pk,
        })
        self.assertEqual(response.status_code, 201)
        expedition = Expedition.objects.get(description='Test chargeur')
        self.assertEqual(expedition.entreprise, self.entreprise_a)

    def test_create_rejects_invalid_expedition_business_fields(self):
        self.client.force_authenticate(self.chargeur_a)
        valid_payload = {
            'ville_depart': 'Tunis',
            'ville_arrive': 'Sfax',
            'date_souhaitée': (timezone.now() + timedelta(days=2)).isoformat(),
            'poid_kg': '50.00',
            'description': 'Validation partagée REST',
        }
        invalid_payloads = [
            {
                **valid_payload,
                'ville_arrive': 'tunis',
            },
            {
                **valid_payload,
                'date_souhaitée': (timezone.now() - timedelta(days=1)).isoformat(),
            },
            {
                **valid_payload,
                'poid_kg': '0.00',
            },
        ]

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post(self.list_url, payload, format='json')
                self.assertEqual(response.status_code, 400)

    def test_owner_can_patch_but_other_chargeur_gets_403(self):
        own_url = reverse('expedition-detail', args=[self.expedition_a.pk])
        other_url = reverse('expedition-detail', args=[self.expedition_b.pk])

        self.client.force_authenticate(self.chargeur_a)
        own_response = self.client.patch(own_url, {'description': 'Modifiée'}, format='json')
        other_response = self.client.patch(other_url, {'description': 'Interdite'}, format='json')

        self.assertEqual(own_response.status_code, 200)
        self.assertEqual(other_response.status_code, 403)


class ResourceAPISecurityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        password = get_random_string(24)

        self.chargeur = Utilisateur.objects.create_user(
            username='chargeur_resource',
            email='chargeur.resource@gmail.com',
            password=password,
            roles='chargeur',
        )
        self.chargeur_entreprise = Entreprise.objects.create(
            gerant=self.chargeur,
            raison_sociale='Chargeur Ressources',
            matricule_fiscal='1234567DAM001',
            type_entreprise='chargeur',
            adresse='Adresse valide du chargeur ressources',
        )
        self.transporteur = Utilisateur.objects.create_user(
            username='transporteur_resource',
            email='transporteur.resource@gmail.com',
            password=password,
            roles='transporteur',
        )
        self.transporteur_entreprise = Entreprise.objects.create(
            gerant=self.transporteur,
            raison_sociale='Transporteur Ressources',
            matricule_fiscal='1234567EAM002',
            type_entreprise='transporteur',
            adresse='Adresse valide du transporteur ressources',
        )
        self.other_transporteur = Utilisateur.objects.create_user(
            username='transporteur_resource_b',
            email='transporteur.resource.b@gmail.com',
            password=password,
            roles='transporteur',
        )
        self.other_transporteur_entreprise = Entreprise.objects.create(
            gerant=self.other_transporteur,
            raison_sociale='Autre Transporteur Ressources',
            matricule_fiscal='1234567FAM003',
            type_entreprise='transporteur',
            adresse='Adresse valide de l autre transporteur',
        )
        self.vehicule = Vehicule.objects.create(
            immatriculation='210 TUN 9000',
            type_vehicule='camionnette',
            capacite_kg=1000,
            entreprise=self.transporteur_entreprise,
        )
        self.expedition = Expedition.objects.create(
            entreprise=self.chargeur_entreprise,
            ville_depart='Tunis',
            ville_arrive='Sfax',
            date_souhaitée=timezone.now() + timedelta(days=3),
            poid_kg=Decimal('200.00'),
            description='Expedition ressources',
            statut='publiee',
        )
        self.offre = Offre.objects.create(
            expedition=self.expedition,
            transporteur=self.transporteur_entreprise,
            vehicule=self.vehicule,
            prix=Decimal('300.00'),
            delai_jours=2,
        )

    def test_vehicle_create_owner_and_role(self):
        vehicle_url = reverse('vehicule-list')

        self.client.force_authenticate(self.chargeur)
        chargeur_response = self.client.post(vehicle_url, {
            'immatriculation': '211 TUN 9001',
            'type_vehicule': 'fourgon',
            'capacite_kg': 2000,
        })
        self.assertEqual(chargeur_response.status_code, 403)

        self.client.force_authenticate(self.transporteur)
        transporteur_response = self.client.post(vehicle_url, {
            'immatriculation': '211 TUN 9001',
            'type_vehicule': 'fourgon',
            'capacite_kg': 2000,
            'entreprise': self.other_transporteur_entreprise.pk,
        })
        self.assertEqual(transporteur_response.status_code, 201)
        vehicle = Vehicule.objects.get(immatriculation='211 TUN 9001')
        self.assertEqual(vehicle.entreprise, self.transporteur_entreprise)

    def test_vehicle_other_owner_cannot_patch(self):
        vehicle_url = reverse('vehicule-detail', args=[self.vehicule.pk])
        self.client.force_authenticate(self.other_transporteur)
        response = self.client.patch(
            vehicle_url,
            {'capacite_kg': 1500},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_offer_is_scoped_by_role(self):
        offer_url = reverse('offre-list')

        self.client.force_authenticate(self.transporteur)
        transporteur_response = self.client.get(offer_url)
        self.assertEqual(transporteur_response.status_code, 200)
        self.assertEqual(len(transporteur_response.data), 1)

        self.client.force_authenticate(self.chargeur)
        chargeur_response = self.client.get(offer_url)
        self.assertEqual(chargeur_response.status_code, 200)
        self.assertEqual(len(chargeur_response.data), 1)

    def test_enterprise_api_is_read_only(self):
        enterprise_url = reverse('entreprise-list')
        self.client.force_authenticate(self.chargeur)

        response = self.client.post(enterprise_url, {
            'raison_sociale': 'Doit être refusée',
            'matricule_fiscal': '1234567GAM004',
            'type_entreprise': 'chargeur',
            'adresse': 'Adresse valide pour entreprise test',
        })
        self.assertEqual(response.status_code, 405)
