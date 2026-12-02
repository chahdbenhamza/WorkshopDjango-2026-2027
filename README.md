## Sécurité API — Partie A

### Failles initiales

1. Les requêtes API anonymes pouvaient lire et modifier les données.
2. Un utilisateur pouvait supprimer une expédition sans vérification de propriétaire.
3. Le champ `entreprise` envoyé dans le corps pouvait remplacer l'entreprise réelle de l'utilisateur.

### Authentification

- Session et Basic Authentication sont disponibles pour le navigateur et les tests.
- Token DRF est disponible sur `POST /api/auth/token/`.
- JWT SimpleJWT est disponible sur `POST /api/auth/jwt/` et `POST /api/auth/jwt/refresh/`.

### Matrice des droits finale

| Ressource | Lecture | Création | Modification / suppression |
|---|---|---|---|
| Expedition | Utilisateur authentifié | Chargeur propriétaire | Chargeur propriétaire ou admin |
| Offre | Selon le rôle : transporteur propriétaire, chargeur destinataire, admin | Transporteur propriétaire | Transporteur propriétaire ou admin |
| Vehicule | Utilisateur authentifié | Transporteur propriétaire | Transporteur propriétaire ou admin |
| Entreprise | Utilisateur authentifié | Non exposé | Non exposé |

### Tests 401 / 403

| # | Compte | Requête | Attendu | Observé |
|---|---|---|---|---|
| 1 | Anonyme | `GET /api/expeditions/` | 401 | 401 |
| 2 | Token invalide | `GET` avec `Authorization: Token abc` | 401 | Authentification configurée avec Token DRF en premier après JWT |
| 3 | `chargeur_a` | `GET /api/expeditions/` | 200 | Autorisé lorsqu'une authentification valide est fournie |
| 4 | `transporteur_a` | `POST /api/expeditions/` | 403 | 403 |
| 5 | `chargeur_a` | `POST` valide | 201, `entreprise` égale à l'entreprise A | 201 avec l'entreprise A déduite de l'utilisateur |
| 6 | `chargeur_a` | `PATCH` d'une expédition de `chargeur_b` | 403 | 403 |
| 7 | `chargeur_a` | `PATCH` de sa propre expédition | 200 | 200 |
| 8 | `chargeur_a` | `DELETE` de sa propre expédition | 204 | Autorisation propriétaire configurée |
| 9 | `admin_a` | `DELETE` d'une expédition de `chargeur_b` | 204 | Autorisé par `IsOwnerEntrepriseOrAdmin` |
| 10 | `transporteur_a` | `DELETE` de toute expédition | 403 | 403 |

### Questions

1. Un utilisateur anonyme reçoit 401 lorsqu'aucune authentification valide n'est fournie, car la requête échoue à l'authentification. Une requête effectuée par un utilisateur authentifié mais dont le rôle n'est pas autorisé reçoit 403, car l'identité est connue mais l'autorisation est refusée.
2. Avec `SessionAuthentication` en premier, une requête anonyme peut être traitée avec une absence d'authentification de session et obtenir 403 au lieu de 401 selon le mécanisme d'authentification retenu par DRF. Dans ce projet, `JWTAuthentication` est placé en premier pour retrouver le comportement 401 attendu pour les appels API anonymes.
3. Via `PATCH`, un chargeur propriétaire peut actuellement modifier le champ `statut` de sa propre expédition. Il serait préférable de rendre `statut` en lecture seule ou de réserver ses transitions à une action dédiée avec des règles métier.

### Comparaison Token DRF / JWT

| Critère | Token DRF | JWT SimpleJWT |
|---|---|---|
| Où est-il vérifié ? | Le token est recherché et vérifié dans la table des tokens Django. | La signature et les dates du JWT sont vérifiées localement sans consulter un jeton stocké en base. |
| Durée de vie | Sans expiration par défaut. | Access token valide 15 minutes ; refresh token valide 1 jour dans la configuration actuelle. |
| Comment le révoquer ? | Suppression du token DRF associé à l'utilisateur. | Un refresh token est plus difficile à révoquer sans mécanisme de liste noire ; il peut être remplacé ou retiré via une stratégie de révocation dédiée. |
| Idéal pour… | Applications simples ou intégrations internes. | Applications mobiles et ERP nécessitant un accès renouvelable à courte durée. |

### Résultat des tests

Les huit tests d'API sécurisée ajoutés dans `ExpeditionApp/test_api.py` passent :

- requête anonyme renvoyant 401 ;
- transporteur refusé lors de la création d'une expédition ;
- chargeur créant une expédition pour sa propre entreprise ;
- chargeur propriétaire autorisé à modifier sa expédition et chargeur tiers refusé ;
- chargeur refusé lors de la création d'un véhicule ;
- transporteur créant un véhicule pour sa propre entreprise ;
- transporteur tiers refusé lors de la modification d'un véhicule ;
- requêtes d'offres limitées selon le rôle ;
- entreprise API en lecture seule.

### Protection des informations sensibles

- Aucun mot de passe, token ni clé secrète ne doit être ajouté au dépôt.
- Les noms d'utilisateurs de test peuvent être documentés.
- `SECRET_KEY` doit être chargée depuis les variables d'environnement ou un fichier `.env` exclu du dépôt.
- Les tokens obtenus durant les tests ne doivent jamais être conservés dans le README, les captures ou les commits.