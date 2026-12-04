# Campagne non fonctionnelle — QualityMind AI

Annexe proposée au [plan global](https://gharbiconsulting.atlassian.net/wiki/spaces/KAN/pages/4260290) · [Catalogue](https://gharbiconsulting.atlassian.net/wiki/spaces/KAN/pages/262145) · [QA-129](https://gharbiconsulting.atlassian.net/browse/QA-129) · [Recette accès](https://gharbiconsulting.atlassian.net/wiki/spaces/KAN/pages/5144577)

Décliner chaque contrôle applicable par module livré. Parcours témoin avec données fictives dans deux projets : import → exigence et critères → analyse IA → tests et scripts → traçabilité → preuves → gouvernance de release et Decision Challenger. Inclure navigation, administration, API et stockage. Séparer les capacités futures, dont LBA, des fonctions livrées.

Priorités et méthodes proposées, sans changement des exigences approuvées. P0 en premier. Chaque ligne est une famille de tests. Les numéros renvoient au catalogue NFR.

| ID | NFR | Priorité | Essai | Attendu et preuve | Statut |
|---|---|---|---|---|---|
| NFT-01 | 001/002 | P0 | Sur deux projets, rejouer sans session, en lecture seule puis depuis l’autre projet les lectures et écritures UI/API de chaque module, y compris preuves et exports disponibles. | Aucune lecture hors périmètre ni écriture interdite. Comparer état avant/après et réponses expurgées. Réutiliser LOGIN/ROLE. | NOT_RUN |
| NFT-02 | 003 | P0 | Injecter un marqueur fictif de secret serveur et provoquer une erreur d’import et d’IA simulée. | Marqueur absent des fichiers frontend, réponses, journaux, traces et exports. Joindre le relevé de recherche. | NOT_RUN |
| NFT-03 | 004 | P0 avant exposition | Inventorier les liaisons navigateur, API, base et fournisseurs en environnement représentatif isolé. | Vérifier chiffrement et rejet des certificats invalides pour chaque liaison applicable. Joindre configuration expurgée et résultats. | NOT_RUN |
| NFT-04 | 007 | P0 | Enregistrer un parcours complet, redémarrer les services QA, puis relire par API et interface. | Même contenu validé, mêmes identifiants, liens, preuves et décisions. Comparer les instantanés. | NOT_RUN |
| NFT-05 | 007/012 | P0 | Modifier la même exigence depuis deux sessions puis interrompre et répéter une validation ou un import. | Aucun écrasement silencieux, doublon ou état partiel présenté comme validé. Comparer versions, compteurs et historique. | NOT_RUN |
| NFT-06 | 008 | P0 | Simuler délai dépassé, indisponibilité et réponse IA invalide pendant analyse et génération. Réessayer. | Source et dernière version validée intactes. Erreur visible, aucun brouillon accepté automatiquement ni décision favorable créée. | NOT_RUN |
| NFT-07 | 012 | P0 | Valider un brouillon, traiter une objection et recalculer le Quality Gate avec preuve manquante puis périmée. | Historique attribuable et daté, entrées et version de règle retrouvables. Même décision à entrées identiques. Aucun GO automatique. | NOT_RUN |
| NFT-08 | 005 | P1 | Chronométrer listes, recherche, détail de traçabilité et tableau de bord à froid puis à chaud, à volume et concurrence croissants. | Cible catalogue < 2 s sous charge définie. Relever durée UI et API, médiane, p95, dépassements et erreurs par parcours. Aucun verdict avant accord sur charge et statistique. | NOT_RUN |
| NFT-09 | 006 | P1 | Pendant un traitement IA simulé ou une exécution de tests longue, consulter une autre exigence et revenir au traitement. | Interface disponible, état et résultat rattachés au bon travail. Relever chronologie et latence. Signaler les traitements absents. | NOT_RUN |
| NFT-10 | 009/010 | P1 | Cartographier les services métier et exécuter leurs suites isolées avec dépendances simulées. | Chaque service possède des tests automatisés de succès et d’erreur exécutables indépendamment. Joindre rapports et lacunes par module. | NOT_RUN |
| NFT-11 | 011 | P1 | Provoquer une erreur API et une panne de dépendance simulée. | Retrouver heure, composant et requête dans les journaux sans données sensibles. Fournir une trace expurgée. | NOT_RUN |
| NFT-12 | 013 | P1 | Examiner un ajout récent de module et ses dépendances selon ADR-001. | Identifier les points d’extension, changements aux modules existants et régressions. Revue architecturale motivée requise. | NOT_RUN |
| NFT-13 | 014 | P1 | Démarrer le candidat en conteneurs sur un environnement QA vierge puis recréer les services en conservant le volume. | Santé, parcours principal et persistance vérifiés sans configuration locale cachée. Joindre versions et relevé de démarrage. | NOT_RUN |
| NFT-14 | Complément | P1 | Parcourir chaque écran au clavier, au lecteur d’écran et à 200 % sur ordinateur et mobile, dans les navigateurs retenus. | Focus visible, erreurs annoncées, tableaux et actions accessibles. Relever écran, navigateur, taille et obstacle. | NOT_RUN |
| NFT-15 | Complément | P1 | Restaurer une sauvegarde synthétique dans une seconde base QA vide. | Comparer enregistrements, liens et preuves. Mesurer délai de reprise et perte de données. Objectifs à approuver. | NOT_RUN |

## Conditions et relevé

Avant exécution, obtenir la remise RP-112 du SHA applicatif exact et vérifier services, ports et identité de la base isolée. Aucun appel IA réel. Pannes, redémarrage, charge plafonnée et restauration sur infrastructure jetable dédiée uniquement. Pour la charge, fixer matériel, volumes, concurrence, durée, réseau et limites d’arrêt avant mesure.

Consigner par essai et module le SHA, environnement, version du jeu, date, testeur, résultat observé, mesures, preuve expurgée et ticket existant ou anomalie. PASS ou FAIL sur preuve. BLOCKED si prérequis absent. Hors périmètre à justifier séparément. Réutiliser les preuves du même SHA après revue. RP-111 réserve les tests techniques à Codex. RP-092 exige la recette P0 acceptée avant fusion fonctionnelle. Aucune autorisation de fusion ou déploiement.
