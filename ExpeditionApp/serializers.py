from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from .models import Expedition


class ExpeditionSerializer(serializers.ModelSerializer):
    class Meta:
        model=Expedition
        fields='__all__'
        read_only_fields=('reference','entreprise','created_at','updated_at')

    def validate(self, attrs):
        attrs = super().validate(attrs)
        errors = {}
        instance = self.instance

        if instance is None or {'ville_depart', 'ville_arrive'} & attrs.keys():
            ville_depart = attrs.get('ville_depart', getattr(instance, 'ville_depart', ''))
            ville_arrive = attrs.get('ville_arrive', getattr(instance, 'ville_arrive', ''))
            if ville_depart.strip().casefold() == ville_arrive.strip().casefold():
                errors['ville_arrive'] = "La ville d'arrivée doit différer de la ville de départ."

        date_changee = instance is None or 'date_souhaitée' in attrs
        date_souhaitee = attrs.get('date_souhaitée')
        if date_changee and date_souhaitee is not None:
            date_locale = (
                timezone.localtime(date_souhaitee).date()
                if timezone.is_aware(date_souhaitee)
                else date_souhaitee.date()
            )
            if date_locale < timezone.localdate():
                errors['date_souhaitée'] = "La date souhaitée ne peut pas être passée."

        poids_change = instance is None or 'poid_kg' in attrs
        poids = attrs.get('poid_kg')
        if poids_change and poids is not None and poids <= Decimal('0'):
            errors['poid_kg'] = "Le poids doit être supérieur à 0."

        if errors:
            raise serializers.ValidationError(errors)
        return attrs
