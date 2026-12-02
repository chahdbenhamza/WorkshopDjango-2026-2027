from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Expedition
from .serializers import ExpeditionSerializer
from OffreApp.serializers import OffreSerializer
from myproject.permissions import (
    IsChargeur,
    IsOwnerEntrepriseOrAdmin,
)

class ExpeditionViewSet(viewsets.ModelViewSet):
    queryset = Expedition.objects.all()
    serializer_class = ExpeditionSerializer
    owner_field = 'entreprise'

    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated(), IsChargeur()]
        if self.action in ('update', 'partial_update', 'destroy', 'offres'):
            return [IsAuthenticated(), IsOwnerEntrepriseOrAdmin()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(entreprise=self.request.user.entreprise)

    @action(detail=True, methods=['get'])
    def offres(self, request, pk=None):
        expedition = self.get_object()
        queryset = expedition.offre_set.all().select_related(
            'transporteur', 'vehicule'
        ).order_by('-created_at')
        return Response(OffreSerializer(queryset, many=True).data)