from rest_framework import permissions


class IsChargeur(permissions.BasePermission):
    message = "Réservé aux chargeurs."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, 'roles', None) == 'chargeur'
        )


class IsTransporteur(permissions.BasePermission):
    message = "Réservé aux transporteurs."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, 'roles', None) == 'transporteur'
        )


class IsOwnerEntrepriseOrAdmin(permissions.BasePermission):
    message = "Vous n'êtes pas propriétaire de cette ressource."
    owner_field = 'entreprise'

    def has_object_permission(self, request, view, obj):
        user = request.user
        role = getattr(user, 'roles', None)
        if role in (' admin', 'administrateur'):
            return True

        owner = getattr(obj, getattr(view, 'owner_field', self.owner_field), None)
        entreprise = getattr(user, 'entreprise', None)
        return owner is not None and owner == entreprise
