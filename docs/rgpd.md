# Registre et procédures de traitement des données clients

## Fiche de traitement NovaShop

Registre du projet pédagogique sur les lots de démonstration NovaShop. Pour un
déploiement réel, l’organisation responsable du traitement valide la base
légale, les durées, les destinataires et les modalités d’exercice des droits.

| Rubrique | Description pour le projet |
|---|---|
| Traitement | Intégration de données clients et analyse des ventes NovaShop |
| Finalités | Charger les lots, contrôler leur qualité, analyser les ventes et démontrer l’historisation des modifications |
| Personnes représentées | Clients présents dans les lots de démonstration |
| Données directes | Nom, prénom, email, téléphone et adresse |
| Autres données associées | Identifiant client, ville, code postal, date de naissance, date de mise à jour et ventes liées au client |
| Destinataires | Équipe projet via le rôle `engineer`, utilisateurs `analyst` en lecture sur `dwh`, évaluateurs pour les preuves agrégées |
| Hébergement | Instance PostgreSQL locale et fichiers sur le poste du projet. Les alertes Slack contiennent le pipeline, la tâche et l’identifiant d’exécution |
| Mesures mises en place | Comptes nominatifs, rôles séparés, secrets et données brutes hors Git, archives en permissions `0600`, restauration de test dans des bases dédiées |
| Contact | Équipe NovaShop pour l’exercice pédagogique. En production, coordonnées du responsable et du délégué à la protection des données, s’il est désigné |

## Inventaire et tri

| Copie | Données à traiter | Règle de conservation proposée |
|---|---|---|
| `data/input/` | Lots CSV pour le chargement et le rejeu | Conserver jusqu’à la fin de l’évaluation pour pouvoir rejouer la démonstration, puis retirer les lots locaux |
| `data/rejects/` | Valeurs sources et motifs de rejet, dont des données clients en clair | Examiner après chaque lot. Supprimer les rejets une fois le diagnostic et la correction terminés |
| `oltp.clients`, `staging.clients` | Fiche client utilisée par le chargement | Conserver pendant le projet. La copie de staging est remplacée au chargement suivant |
| `dwh_snapshots.snap_clients`, `dwh.dim_client` | Versions courantes et anciennes avec données clients | Conserver pendant la démonstration de l’historisation. Inclure les deux tables dans toute demande concernant le client |
| `oltp.ventes`, `staging.ventes`, `dwh.fct_ventes` | Achats liés par identifiant ou clé de version client | Traiter comme des données liées au client tant que le rapprochement reste possible |
| `backups/` et bases `novashop_restore_…` | Archives et copies restaurées, incluant l’historique client | Proposition de rotation locale de 35 jours pour les complètes et 14 jours pour les partielles. Retirer les bases de test après collecte des preuves |
| Journal ETL et preuves | Volumes, statuts, durées et résultats agrégés | Conserver les preuves agrégées pour le rendu. Retirer les journaux de travail à la clôture du projet |

La planification actuelle crée les archives. La rotation proposée et le tri de
fin de projet sont des actions manuelles. Les délais de cet exercice sont des
choix de projet à adapter aux finalités et obligations d’un déploiement réel.

## Traiter une demande client

1. Consigner la référence de la demande, sa date et la personne chargée du
   suivi. Identifier le client avec le minimum d’informations nécessaire.
2. Recenser ses occurrences dans les lots, les rejets, les deux bases, les
   snapshots, les archives et les bases de restauration. Inclure toutes ses
   versions ainsi que les ventes qui portent sa clé client.
3. Pour une rectification, corriger la source avant de relancer le pipeline.
   Si la demande couvre les anciennes valeurs, traiter aussi les versions
   historiques et vérifier le résultat après reconstruction de la dimension.
4. Pour un effacement accepté, coordonner le traitement avec le responsable.
   Préparer la source corrigée avant tout rejeu, éliminer ou traiter la fiche
   et ses versions dans chaque copie, puis décider du sort des ventes liées
   selon leur finalité et les obligations de conservation applicables.
   Le retrait d’un nom ou d’un email laisse subsister un lien si un identifiant
   ou d’autres attributs permettent encore de retrouver la personne.
5. Si une archive antérieure doit être restaurée, restaurer en espace isolé
   et réappliquer les rectifications et effacements enregistrés avant de
   rouvrir l’accès. Contrôler que les sources et rejets restants ne peuvent
   pas réintroduire les données au prochain chargement.
6. Vérifier le résultat par zone et consigner les actions et leur date, avec
   des preuves agrégées. Transmettre la réponse par le canal prévu.

Le registre et les procédures décrivent les actions à mener. La commande de
contrôle fournie avec le dépôt inventorie les copies en base en lecture seule.

## Références

- [CNIL — registre des activités de traitement](https://www.cnil.fr/fr/definition/registre-des-activites-de-traitement)
- [CNIL — article 30 du RGPD](https://www.cnil.fr/fr/reglement-europeen-protection-donnees/chapitre4)
