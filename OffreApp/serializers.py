from rest_framework import serializers
from .models import Offre


class OffreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Offre
        fields = '__all__'
        read_only_fields = (
            'transporteur',
            'statut',
            'date_proposition',
            'created_at',
            'updated_at',
        )

    def validate(self, attrs):
        request = self.context['request']
        entreprise = getattr(request.user, 'entreprise', None)
        vehicule = attrs.get('vehicule') or getattr(self.instance, 'vehicule', None)
        if entreprise is not None and vehicule is not None:
            if vehicule.entreprise_id != entreprise.pk:
                raise serializers.ValidationError({
                    'vehicule': "Le véhicule doit appartenir à votre entreprise."
                })
        return attrs
