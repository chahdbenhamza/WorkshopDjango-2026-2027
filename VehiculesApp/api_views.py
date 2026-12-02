from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .models import Vehicule
from .serializers import VehiculeSerializer
from myproject.permissions import IsTransporteur, IsOwnerEntrepriseOrAdmin


class VehiculeViewSet(viewsets.ModelViewSet):
    queryset = Vehicule.objects.all()
    serializer_class = VehiculeSerializer
    owner_field = 'entreprise'

    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated(), IsTransporteur()]
        if self.action in ('update', 'partial_update', 'destroy'):
            return [IsAuthenticated(), IsOwnerEntrepriseOrAdmin()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(entreprise=self.request.user.entreprise)
