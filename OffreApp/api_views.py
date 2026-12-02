from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .models import Offre
from .serializers import OffreSerializer
from myproject.permissions import IsTransporteur, IsOwnerEntrepriseOrAdmin


class OffreViewSet(viewsets.ModelViewSet):
    queryset = Offre.objects.all()
    serializer_class = OffreSerializer
    owner_field = 'transporteur'

    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated(), IsTransporteur()]
        if self.action in ('update', 'partial_update', 'destroy'):
            return [IsAuthenticated(), IsOwnerEntrepriseOrAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        queryset = Offre.objects.all().select_related(
            'expedition', 'transporteur', 'vehicule'
        ).order_by('-created_at')
        role = getattr(user, 'roles', None)
        if role in (' admin', 'administrateur'):
            return queryset
        if role == 'transporteur':
            entreprise = getattr(user, 'entreprise', None)
            return queryset.filter(transporteur=entreprise) if entreprise else queryset.none()
        if role == 'chargeur':
            entreprise = getattr(user, 'entreprise', None)
            return queryset.filter(expedition__entreprise=entreprise) if entreprise else queryset.none()
        return queryset.none()

    def perform_create(self, serializer):
        serializer.save(transporteur=self.request.user.entreprise)
