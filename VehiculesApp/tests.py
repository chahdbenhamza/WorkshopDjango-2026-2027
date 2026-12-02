from django.test import TestCase, Client
from django.urls import reverse
from django.utils.crypto import get_random_string
from EntrepriseApp.models import Utilisateur, Entreprise
from VehiculesApp.models import Vehicule

TEST_PASSWORD = get_random_string(24)


class VehiculeCRUDViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = Utilisateur(
            username="transp_test_user",
            email="transp.test@gmail.com",
            roles="transporteur",
        )
        self.user.set_password(TEST_PASSWORD)
        self.user.save()

        self.entreprise = Entreprise.objects.create(
            gerant=self.user,
            raison_sociale="Transporteur Test Flotte",
            matricule_fiscal="1234567AAM888",
            type_entreprise="transporteur",
            adresse="Avenue Habib Bourguiba, 1000 Tunis, Tunisie",
        )
        self.vehicule = Vehicule.objects.create(
            immatriculation="180 TUN 4321",
            type_vehicule="camionnette",
            capacite_kg=1200,
            disponibilite=True,
            entreprise=self.entreprise,
        )
        self.client.force_login(self.user)

    def test_list_vehicules(self):
        res = self.client.get(reverse('vehicules:list'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "180 TUN 4321")

    def test_create_vehicule(self):
        res = self.client.post(
            reverse('vehicules:create'),
            {
                'immatriculation': '190 TUN 5555',
                'type_vehicule': 'fourgon',
                'capacite_kg': 2500,
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        vehicule = Vehicule.objects.get(immatriculation='190 TUN 5555')
        self.assertEqual(vehicule.entreprise, self.entreprise)

    def test_update_vehicule(self):
        res = self.client.post(
            reverse('vehicules:update', args=[self.vehicule.pk]),
            {
                'immatriculation': '180 TUN 4321',
                'type_vehicule': 'fourgon',
                'capacite_kg': 3000,
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.vehicule.refresh_from_db()
        self.assertEqual(self.vehicule.capacite_kg, 3000)

    def test_autre_transporteur_cannot_update_or_delete_vehicule(self):
        autre_user = Utilisateur(
            username="autre_transp",
            email="autre.transp@gmail.com",
            roles="transporteur",
        )
        autre_user.set_password(TEST_PASSWORD)
        autre_user.save()
        Entreprise.objects.create(
            gerant=autre_user,
            raison_sociale="Autre Transporteur SA",
            matricule_fiscal="7654321AAM888",
            type_entreprise="transporteur",
            adresse="Avenue Habib Bourguiba, 1000 Tunis, Tunisie",
        )
        self.client.force_login(autre_user)

        res_update = self.client.get(reverse('vehicules:update', args=[self.vehicule.pk]))
        res_delete = self.client.post(reverse('vehicules:delete', args=[self.vehicule.pk]))
        self.assertEqual(res_update.status_code, 404)
        self.assertEqual(res_delete.status_code, 404)
        self.assertTrue(Vehicule.objects.filter(pk=self.vehicule.pk).exists())

    def test_delete_vehicule(self):
        res = self.client.post(
            reverse('vehicules:delete', args=[self.vehicule.pk]),
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Vehicule.objects.filter(pk=self.vehicule.pk).exists())

    def test_vehicule_pages_require_login(self):
        anonymous_client = Client()
        protected_urls = [
            reverse('vehicules:list'),
            reverse('vehicules:create'),
            reverse('vehicules:update', args=[self.vehicule.pk]),
            reverse('vehicules:delete', args=[self.vehicule.pk]),
        ]

        for url in protected_urls:
            with self.subTest(url=url):
                response = anonymous_client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse('login')))
