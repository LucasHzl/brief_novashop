# Suivi du niveau de service NovaShop

Le **SLI** est la valeur mesurée. Le **SLO** est la cible qu’on fixe à
cette mesure. Le **SLA** est l’engagement envers l’utilisateur. Pour
NovaShop, l’engagement de démonstration porte sur un entrepôt actualisé
depuis 30 heures au maximum et une complétude des ventes de 100 %. Si un
objectif est manqué, l’équipe vérifie le journal et l’état du DAG, corrige
la cause, puis relance et contrôle les volumes. Les seuils sont proposés
pour ce projet pédagogique.

| SLI | Calcul et source | SLO |
|---|---|---|
| Fraîcheur | Temps depuis la fin du dernier dbt réussi, journal ETL | ≤ 30 h |
| Réussite dbt | Passages dbt réussis / passages dbt terminés sur 7 jours, journal ETL | ≥ 95 % |
| Durée dbt | Médiane des durées des passages dbt réussis sur 7 jours, journal ETL | ≤ 60 s |
| Taux de rejet | Lignes rejetées / lignes lues lors des chargements OLTP terminés sur 7 jours, journal ETL | ≤ 1 % |
| Complétude | Ventes de staging retrouvées par identifiant dans les faits, PostgreSQL OLAP | 100 % |

Le journal inclut les essais manuels et les échecs volontaires. Le taux de
réussite couvre la tâche dbt. Un échec survenu avant cette tâche apparaît
dans Airflow et dans le journal de l’étape concernée. La fraîcheur mesure
le dernier rafraîchissement réussi de l’entrepôt. Une relance peut
rafraîchir l’entrepôt avec les mêmes données source.

Un indicateur sans données suffisantes est marqué « Non mesuré ».
La génération du tableau de bord se lance depuis la racine du dépôt avec
`uv run sla_dashboard.py`. Le résultat se trouve dans `logs/sla_dashboard.html`.
