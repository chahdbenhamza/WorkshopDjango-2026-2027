# Rapport court — Authentification vs Autorisation (TransConnect)

## 1. Différence entre authentification et autorisation

- **Authentification** (« *Qui es-tu ?* ») : vérifie l'identité de l'utilisateur (via `LoginView`, `login()`, les sessions et `LoginRequiredMixin`). Un visiteur non authentifié (`AnonymousUser`) est redirigé vers `LOGIN_URL`.
- **Autorisation** (« *As-tu le droit d'effectuer cette action sur cet objet ?* ») : vérifie les permissions et l'appartenance des données une fois l'utilisateur connecté.

## 2. Constat (Section VII) et correction appliquée

Avec `LoginRequiredMixin` seul, tout utilisateur connecté pouvait :
1. Accéder à une vue réservée à un autre rôle (ex. un chargeur créant un véhicule ou une offre).
2. Modifier ou supprimer un objet appartenant à une autre entreprise en passant simplement son `pk` dans l'URL (ex. `/vehicules/7/update/`). En effet, `UpdateView` et `DeleteView` chargent par défaut `Model.objects.all()`.

**Corrections mises en place :**
- **Contrôle de rôle (`UserPassesTestMixin`)** : `TransporteurRequisMixin` et `ChargeurRequisMixin` dans `EntrepriseApp/mixins.py` renvoient une **403 Forbidden** si l'entreprise connectée n'a pas le bon `type_entreprise`.
- **Contrôle d'appartenance (`get_queryset()`)** : `VehiculesDeMonEntrepriseMixin`, `ExpeditionsDeMonEntrepriseMixin` et `OffresDeMonEntrepriseMixin` filtrent le queryset sur `self.request.user.entreprise`. Si un utilisateur tente d'accéder à l'objet d'une autre entreprise, Django renvoie une **404 Not Found** sans même confirmer l'existence de l'objet.
- **Assignation côté serveur** : le champ `entreprise` (ou `transporteur`) est retiré des formulaires (`ExpeditionForm`, `VehiculeForm`, `OffreForm`) et injecté dans `form_valid()` à partir de `self.request.user.entreprise`.
