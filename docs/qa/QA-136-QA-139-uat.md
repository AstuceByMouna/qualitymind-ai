# Recette P0 — [QA-136](https://gharbiconsulting.atlassian.net/browse/QA-136) et [QA-139](https://gharbiconsulting.atlassian.net/browse/QA-139)

[PR Login nº 71](https://github.com/AstuceByMouna/qualitymind-ai/pull/71) · Référence de conception 8e908ec12ff33912fd58d4d66473c4869edd8bfe. Aucun SHA testé. Conformité à confirmer.

> Sprint 14 / QA-166 supersedes the administrator read expectation in this historical plan. An administrator has effective Reader access within the administered project. ROLE-09 still applies to business mutations. Use the [QA-166 acceptance procedure](QA-166-admin-dashboard-uat.md) for the current candidate.

## Permissions attendues

| Action | Reader | Contributor | QA Lead | Administrator |
|--------|--------|--------|--------|--------|
| Consulter les données autorisées | Oui | Oui | Oui | Selon droits métier |
| Créer/modifier des données de travail | Non | Oui | Oui | Selon droits métier |
| Qualifier/résoudre/rejeter une objection | Non | Non | Oui | Selon droits métier |
| Gérer invitations et accès du projet | Non | Non | Non | Oui |
| Fusionner ou déployer en production | Non | Non | Non | Non |

[ADR-005](https://github.com/AstuceByMouna/qualitymind-ai/blob/8e908ec12ff33912fd58d4d66473c4869edd8bfe/docs/adr/ADR-005-project-access.md) et [matrice API](https://github.com/AstuceByMouna/qualitymind-ai/blob/8e908ec12ff33912fd58d4d66473c4869edd8bfe/backend/app/policy.json) prévoient les niveaux cumulatifs 1 à 3 et une administration indépendante. Vérifier chaque cellule sur l’interface et directement par API, y compris qualification et rejet, administration seule puis cumulée avec Reader. Vérifier le refus sans mutation et l’audit attribuable. Aucune autorité de GO.

## Exécution prévue

Après remise du candidat exact selon RP-112, vérifier la base QA isolée et la santé des services. Préparer deux projets fictifs A/B, des comptes invités distincts par rôle, un compte désactivé, des sessions expirées et révoquées, une exigence et une objection ouverte. Restaurer les préconditions entre cas. Pour LOGIN-06/07 rejouer la requête protégée après invalidation. Pour LOGIN-09 vérifier focus visible, Tab et Entrée. Pour ROLE-08 répéter une écriture après retrait du droit par un autre administrateur.

| ID | Action ou condition | Résultat attendu | Statut |
|---|---|---|---|
| LOGIN-01 | Compte invité actif, identifiants valides | Connexion réussie | NOT_RUN |
| LOGIN-02 | Mot de passe incorrect | Refus, erreur générique | NOT_RUN |
| LOGIN-03 | Compte inconnu | Refus sans révéler l'existence du compte | NOT_RUN |
| LOGIN-04 | Compte désactivé | Accès refusé | NOT_RUN |
| LOGIN-05 | Utilisateur non connecté | Routes et API protégées refusées | NOT_RUN |
| LOGIN-06 | Déconnexion | Session invalidée côté serveur | NOT_RUN |
| LOGIN-07 | Réutilisation d'une session révoquée | Accès refusé | NOT_RUN |
| LOGIN-08 | Session expirée | Nouvelle authentification exigée | NOT_RUN |
| LOGIN-09 | Navigation au clavier | Parcours Login utilisable | NOT_RUN |
| ROLE-01 | Reader tente de modifier une exigence | 403, aucune modification | NOT_RUN |
| ROLE-02 | Contributor crée une exigence autorisée | Création réussie | NOT_RUN |
| ROLE-03 | Contributor tente de résoudre une objection | 403, aucune modification | NOT_RUN |
| ROLE-04 | QA Lead résout une objection autorisée | Opération réussie | NOT_RUN |
| ROLE-05 | Administrator gère une invitation dans son projet | Action autorisée | NOT_RUN |
| ROLE-06 | Utilisateur du projet A accède à un objet du projet B | Accès refusé, aucune donnée divulguée | NOT_RUN |
| ROLE-07 | Utilisateur tente de s'attribuer un rôle supérieur | Refus | NOT_RUN |
| ROLE-08 | Rôle révoqué pendant une session active | Permissions réévaluées côté serveur | NOT_RUN |
| ROLE-09 | Administrator tente une action métier sans permission distincte | Accès refusé | NOT_RUN |

Pour chaque ID consigner SHA, environnement, date, testeur, rôle/projet, résultat observé, PASS/FAIL/BLOCKED, preuve expurgée et ticket d’écart. Ne conserver aucun secret. Revalider les cas affectés si le SHA change.

## Tests complémentaires de sécurité

Pour QA-137 et QA-138, nous préparerons les vérifications suivantes avant toute exposition externe.

- Invitation à usage unique et avec expiration.
- Refus de réutiliser une invitation déjà consommée.
- Réinitialisation de mot de passe avec jeton temporaire à usage unique.
- Protection contre les tentatives de connexion répétées.
- Cookies de session protégés et absence de secrets dans les journaux.
- Vérification des permissions directement dans l'API, et pas uniquement dans le frontend.

Ces tests couvrent aussi des tickets voisins ; ils ne doivent pas être tous considérés comme livrés par QA-136.


La récupération reste hors du candidat isolé. RP-111 réserve le développement et les tests techniques à Codex. RP-092 exige la recette P0 documentée et acceptée avant fusion fonctionnelle. CI verte sur le SHA exact, revue sécurité et accord explicite de fusion requis. Déploiement soumis à autorisation distincte.

[Confluence](https://gharbiconsulting.atlassian.net/wiki/spaces/KAN/pages/5144577)
