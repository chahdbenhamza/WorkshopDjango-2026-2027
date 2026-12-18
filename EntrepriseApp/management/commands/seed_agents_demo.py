"""Jeu de données du workshop « Agents A2A – TransConnect ».

Crée (sans doublon si on relance la commande) :
  - le chargeur « Dattes du Jérid » (compte jerid) ;
  - le transporteur « Sahel Transport » (compte sahel) : camionnette 1 500 kg
    et semi-remorque 24 000 kg ;
  - le transporteur « Cap Bon Logistique » (compte capbon) : fourgon 3 500 kg
    et camion porteur 12 000 kg (utile pour la partie 2) ;
  - des expéditions publiées couvrant les scénarios du bloc 4.

Mot de passe des comptes : variable SEED_TEST_PASSWORD (sinon inutilisable).

    $env:SEED_TEST_PASSWORD = "Passw0rd!2026"
    uv run python manage.py seed_agents_demo
"""

import os
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from EntrepriseApp.models import Entreprise, Utilisateur
from ExpeditionApp.models import Expedition
from VehiculesApp.models import Vehicule

COMPTES = [
    # username, email, rôle, raison sociale, matricule fiscal, adresse
    ("jerid", "jerid.dattes.demo@gmail.com", "chargeur", "Dattes du Jérid",
     "7000001AAM001", "Route de Nefta, zone artisanale, 2200 Tozeur"),
    ("sahel", "sahel.transport.demo@gmail.com", "transporteur", "Sahel Transport",
     "7000002BAM002", "Avenue de la République, 4000 Sousse, Tunisie"),
    ("capbon", "capbon.logistique.demo@gmail.com", "transporteur", "Cap Bon Logistique",
     "7000003CAM003", "Zone industrielle, 8000 Nabeul, Tunisie"),
]

VEHICULES = {
    "sahel": [
        ("123 TUN 4567", "camionnette", 1500),
        ("124 TUN 1001", "semi_remorque", 24000),
    ],
    "capbon": [
        ("201 TUN 3500", "fourgon", 3500),
        ("202 TUN 1200", "camion_porteur", 12000),
    ],
}

# ville de départ, ville d'arrivée, poids (kg), description
EXPEDITIONS = [
    ("Tozeur", "Sfax", "7500", "[A2A] Dattes deglet nour, 7,5 t"),
    ("Tozeur", "Sousse", "1200", "[A2A] Dattes en cartons, 1,2 t"),
    ("Tozeur", "Tunis", "800", "[A2A] Pâte de dattes, palettes"),
    ("Sfax", "Gabès", "700", "[A2A] Emballages vides"),
    ("Tozeur", "Bizerte", "30000", "[A2A] Lot complet hors gabarit, 30 t"),
]


class Command(BaseCommand):
    help = "Comptes, véhicules et expéditions du workshop Agents A2A."

    @transaction.atomic
    def handle(self, *args, **options):
        mot_de_passe = os.environ.get("SEED_TEST_PASSWORD")
        entreprises = {}
        for username, email, role, raison, matricule, adresse in COMPTES:
            user = Utilisateur.objects.filter(username=username).first()
            if user is None:
                user = Utilisateur(username=username, email=email, roles=role)
                if mot_de_passe:
                    user.set_password(mot_de_passe)
                else:
                    user.set_unusable_password()
                user.save()
            entreprise = Entreprise.objects.filter(gerant=user).first()
            if entreprise is None:
                entreprise = Entreprise.objects.create(
                    gerant=user,
                    raison_sociale=raison,
                    matricule_fiscal=matricule,
                    type_entreprise=role,
                    adresse=adresse,
                )
            entreprises[username] = entreprise

        for username, vehicules in VEHICULES.items():
            for immatriculation, type_vehicule, capacite in vehicules:
                Vehicule.objects.get_or_create(
                    immatriculation=immatriculation,
                    defaults={
                        "type_vehicule": type_vehicule,
                        "capacite_kg": capacite,
                        "entreprise": entreprises[username],
                    },
                )

        date = timezone.now() + timedelta(days=7)
        for depart, arrivee, poids, description in EXPEDITIONS:
            expedition = Expedition.objects.filter(
                entreprise=entreprises["jerid"], description=description
            ).first()
            if expedition is None:
                expedition = Expedition.objects.create(
                    ville_depart=depart,
                    ville_arrive=arrivee,
                    date_souhaitée=date,
                    poid_kg=Decimal(poids),
                    description=description,
                    entreprise=entreprises["jerid"],
                )
            self.stdout.write(
                f"{expedition.reference}  {depart} -> {arrivee}  "
                f"{poids} kg  ({expedition.statut})"
            )

        if not mot_de_passe:
            self.stdout.write(self.style.WARNING(
                "SEED_TEST_PASSWORD absent : mots de passe inutilisables."
            ))
        self.stdout.write(self.style.SUCCESS("Jeu de données A2A prêt."))
