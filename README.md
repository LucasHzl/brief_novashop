# NovaShop

## Démarrer PostgreSQL

Docker Compose lance une instance PostgreSQL qui héberge deux bases. La base
`novashop_oltp` contient le schéma `oltp` et ses quatre tables. La base
`novashop_olap` est réservée à l’entrepôt.

Depuis la racine du dépôt, avec Docker Desktop démarré :

```sh
if [ ! -e .env ]; then
  (umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
fi
docker compose up -d --wait
docker compose exec -T postgres psql -U postgres -d novashop_oltp -c '\dt oltp.*'
docker compose exec -T postgres psql -U postgres -d novashop_olap -c 'SELECT current_database();'
```

L’instance écoute sur le port local `5433`. Le volume `postgres_data` conserve
les bases. Les scripts de `sql/init/` s’exécutent lors de l’initialisation
d’un volume neuf.

## Charger le lot 1

Placer `categories.csv`, `clients.csv` et `produits.csv` du lot 1 dans
`data/input/lot1/`. Depuis la racine du dépôt, valider les fichiers à blanc
puis charger le lot dans la base OLTP :

```sh
uv run main.py --dry-run
uv run main.py
docker compose exec -T postgres psql -U postgres -d novashop_oltp <<'SQL'
SELECT 'categories' AS table_cible, count(*) FROM oltp.categories
UNION ALL SELECT 'clients', count(*) FROM oltp.clients
UNION ALL SELECT 'produits', count(*) FROM oltp.produits
UNION ALL SELECT 'ventes', count(*) FROM oltp.ventes;
SQL
```

Sur une base vide, le lot 1 charge 8 catégories, 500 clients et 80 produits.
La table `ventes` reste vide. Deux doublons clients sont écartés. Si plusieurs
lignes valides partagent un identifiant client, la plus récente selon
`updated_at` est retenue. À date égale, la première ligne valide est retenue.

Les fichiers dans `data/rejects/lot1/` contiennent le numéro de ligne, les
valeurs reçues et le motif de chaque rejet. Le chargement écrit les catégories
avant les produits, qui les référencent, et valide le lot dans une seule
transaction. Une relance du même lot laisse les données identiques inchangées.

## Historiser les dimensions

Après le chargement OLTP du lot 1, exécuter les commandes suivantes avant
d’importer le lot 2. Le script Python copie les quatre tables dans le schéma
`staging` de la base OLAP. dbt historise les clients et les produits dans
`dwh_snapshots`, puis construit et teste les modèles dans `dwh`. Le calendrier
et la table de faits sont vides tant que l’OLTP ne contient aucune vente.

```sh
uv run stage_warehouse.py &&
uv run build_warehouse.py
```

Le premier chargement doit produire 500 clients, 80 produits et 8 catégories.
À chaque exécution, dbt compare les attributs métier des clients et produits.
Une modification clôture l’ancienne version et crée la version courante.
Les dates de validité correspondent à l’observation du changement par dbt.
La dimension catégorie reflète le libellé courant.

```sh
docker compose exec -T postgres psql -U postgres -d novashop_olap <<'SQL'
SELECT 'clients' AS dimension, count(*) AS versions,
       count(*) FILTER (WHERE est_courante) AS courantes
FROM dwh.dim_client
UNION ALL
SELECT 'produits', count(*), count(*) FILTER (WHERE est_courante)
FROM dwh.dim_produit
UNION ALL
SELECT 'categories', count(*), count(*) FROM dwh.dim_categorie;
SQL
```

## Charger le lot 2 et vérifier l’historique

Placer les quatre CSV du lot 2 dans `data/input/lot2/`. Après avoir vérifié
les volumes OLAP du lot 1, valider les CSV à blanc puis les charger.

```sh
uv run main.py --lot lot2 --dry-run
uv run main.py --lot lot2
```

Les ventes sont chargées après les clients et les produits. Pour chaque vente,
le script contrôle les références, la date, la quantité et la cohérence du
montant avec le prix du produit, à un centime près. Une vente déjà présente
garde ses données d’origine, même si le prix du produit a changé depuis.
Le lot doit produire 5 000 ventes dans l’OLTP.

Relancer ensuite la copie vers `staging`, `dbt build` et la requête de contrôle
des dimensions de la section précédente.

| Dimension | Versions totales | Versions courantes | Versions clôturées |
|---|---:|---:|---:|
| Clients | 595 | 550 | 45 |
| Produits | 95 | 85 | 10 |
| Catégories | 9 | 9 | 0 |

## Vérifier les ventes dans l’entrepôt

`dwh.dim_date` contient un jour par date entre la première et la dernière
vente, y compris les jours sans vente. Le numéro de jour de la semaine suit la
convention ISO, du lundi (1) au dimanche (7).

`dwh.fct_ventes` contient une ligne par vente, avec sa quantité et son
montant. Au premier chargement de chaque vente, dbt fixe les clés de version
client et produit à partir des dimensions courantes. Les exécutions
incrémentales ajoutent les identifiants de vente encore absents.

Après la copie vers `staging` et le `dbt build`, vérifier les volumes et les
totaux en base OLAP.

```sh
docker compose exec -T postgres psql -U postgres -d novashop_olap <<'SQL'
SELECT count(*) AS jours, min(date_jour) AS debut, max(date_jour) AS fin
FROM dwh.dim_date;
SELECT count(*) AS ventes, sum(quantite) AS quantite, sum(montant) AS montant
FROM dwh.fct_ventes;
SQL
```

Le lot 2 donne 655 jours, du 15 janvier 2024 au 30 octobre 2025, et 5 000
ventes pour une quantité totale de 12 429 et un montant total de 746 503,79.
Relancer `dbt build` sur les mêmes données doit donner les mêmes résultats.

## Consulter le journal ETL

Le chargement OLTP et la copie vers `staging` ajoutent leurs résultats dans
`logs/etl_log.csv`. Le premier écrit une ligne par CSV lu et le second une
ligne par table source copiée. Les horodatages sont en UTC. Les lignes
traitées comprennent les doublons et les rejets lus dans le CSV. Le message
indique le nombre d’écritures effectives. Une relance sans écriture ni rejet
est marquée `skip` côté OLTP. Une simulation avec `--dry-run` sert à contrôler
les entrées avant chargement.

Depuis la racine du dépôt, sur la base contenant déjà le lot 2, exécuter :

```sh
uv run main.py --lot lot2 &&
uv run stage_warehouse.py &&
head -n 1 logs/etl_log.csv &&
tail -n 8 logs/etl_log.csv
```

Le journal doit montrer quatre lignes `skip` pour la relance OLTP et quatre
lignes `ok` pour la copie, dont 5 000 ventes. Si la connexion ou le chargement
échoue, le journal indique `error` et la commande renvoie un code d’échec.
`ETL_LOG_PATH` permet de choisir un autre fichier de journal.

## Orchestrer NovaShop avec Airflow

Le DAG `novashop` exécute `charger_oltp`, `copier_staging` et
`construire_dbt` dans cet ordre. Il planifie une exécution quotidienne à
06 h UTC, avec le lot 2 par défaut et une seule exécution simultanée.
Airflow conserve ses métadonnées locales dans `.airflow/`. Les traitements
utilisent les deux bases PostgreSQL du projet.

### Premier terminal

Depuis la racine du dépôt, initialiser les environnements et démarrer PostgreSQL.

```sh
uv sync --locked &&
mkdir -p .airflow &&
uv venv --python 3.12 .airflow/venv &&
uv pip install --python .airflow/venv/bin/python \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.1.8/constraints-3.12.txt \
  apache-airflow==3.1.8 &&
docker compose up -d --wait
```

Créer un webhook entrant dans [Slack Apps](https://api.slack.com/apps) pour le
canal de test. Dans le terminal zsh, coller son URL à l’invite suivante puis
appuyer sur Entrée. Les caractères collés restent invisibles. Le lanceur
confirme que le format de l’URL est reconnu avant de démarrer Airflow.

```zsh
read -rs 'NOVASHOP_SLACK_WEBHOOK_URL?URL du webhook Slack : '
printf '\n'
export NOVASHOP_SLACK_WEBHOOK_URL
sh scripts/airflow_local.sh standalone
```

Laisser Airflow tourner et ouvrir [l’interface locale](http://127.0.0.1:8080)
avec les identifiants affichés au démarrage.

### Second terminal

Depuis la racine du dépôt, vérifier que le DAG apparaît sans erreur d’import.

```sh
sh scripts/airflow_local.sh dags list-import-errors &&
sh scripts/airflow_local.sh dags list
```

Pour une base vide, initialiser les snapshots avec le lot 1 avant d’activer
la planification. Attendre la fin de cette commande avant de poursuivre.

```sh
sh scripts/airflow_local.sh dags test novashop --conf '{"lot":"lot1"}'
```

Sur la base contenant déjà le lot 2, activer le DAG et déclencher un passage.

```sh
sh scripts/airflow_local.sh dags unpause novashop &&
sh scripts/airflow_local.sh dags trigger novashop --conf '{"lot":"lot2"}'
```

Attendre l’état `success` dans l’interface et vérifier le journal. La dernière
étape ajoute une ligne `novashop,construire_dbt` avec le statut `ok`.

```sh
tail -n 9 logs/etl_log.csv
```

Déclencher ensuite le test d’alerte.

```sh
sh scripts/airflow_local.sh dags trigger novashop \
  --conf '{"lot":"lot2","echec_test":true}'
```

Le rejeu du lot 2 laisse les données métier identiques. La tâche
`construire_dbt` échoue volontairement avant d’appeler dbt. Attendre l’état
`failed`, puis vérifier le message Slack qui nomme `novashop` et
`construire_dbt`, ainsi que la ligne `error` du journal.

```sh
tail -n 1 logs/etl_log.csv
```

## Configurer les rôles PostgreSQL

`engineer` possède les bases et les objets NovaShop. `analyst` peut se
connecter à l’OLAP et lire les tables métier de `dwh`, y compris les futures
tables créées par `engineer`. Les schémas techniques `staging` et
`dwh_snapshots` sont réservés à l’exploitation. Les comptes nominatifs sont
`lucas_engineer` et `lucas_analyst`.

Appliquer la configuration sur l’instance existante depuis la racine du dépôt.

```sh
docker compose exec -T postgres psql -X -U postgres -d postgres \
  -f - < sql/access/setup_roles.sql &&
(grep -qx 'NOVASHOP_PG_ROLE=engineer' .env ||
  printf '\nNOVASHOP_PG_ROLE=engineer\n' >> .env)
```

Les scripts ETL et dbt utilisent alors `engineer` comme rôle effectif.
Relancer la construction avant le contrôle des droits pour vérifier que dbt
recrée ses tables sous ce rôle.

```sh
uv run stage_warehouse.py &&
uv run build_warehouse.py &&
docker compose exec -T postgres psql -X -U postgres -d postgres \
  -f - < sql/access/verify_roles.sql
```

Attribuer un mot de passe à chaque compte avec les invites de PostgreSQL.

```sh
docker compose exec postgres psql -X -U postgres -d postgres -c '\password lucas_engineer'
docker compose exec postgres psql -X -U postgres -d postgres -c '\password lucas_analyst'
```

Tester la connexion analyste avec le même mot de passe sur les deux bases.
La requête OLAP compte 5 000 ventes après le lot 2. La connexion OLTP est refusée.

```sh
docker compose exec postgres psql -X -h 127.0.0.1 -W -U lucas_analyst \
  -d novashop_olap -c 'SELECT count(*) FROM dwh.fct_ventes;'
docker compose exec postgres psql -X -h 127.0.0.1 -W -U lucas_analyst \
  -d novashop_oltp -c 'SELECT 1;'
```

## Sauvegarder et restaurer l’OLAP

Depuis la racine du dépôt, créer le fichier `.pgpass` local à partir de la
configuration PostgreSQL du projet, puis contrôler la disponibilité du serveur.
Les outils PostgreSQL 17 s’exécutent dans le service ponctuel `backup-client`.

```sh
uv run backup_warehouse.py configure &&
docker compose up -d --wait postgres
```

Produire les deux archives au format custom dans `backups/` et les restaurer
dans deux nouvelles bases de test. L’archive partielle contient uniquement
le schéma `dwh_snapshots`. Les archives et le fichier de mot de passe restent
locaux.

```sh
full="$(uv run backup_warehouse.py backup full)" &&
partial="$(uv run backup_warehouse.py backup partial)" &&
ls -lh "$full" "$partial" &&
uv run backup_warehouse.py restore full "$full" &&
uv run backup_warehouse.py restore partial "$partial"
```

Après le lot 2, les deux restaurations doivent afficher 595 versions clients,
dont 550 courantes, et 95 versions produits, dont 85 courantes.
La restauration complète affiche aussi 5 000 ventes, 12 429 unités et un
montant total de 746 503,79. Les deux bases de test sont conservées pour
permettre l’inspection des données restaurées. Le script retire le droit
de connexion de `PUBLIC` sur chaque nouvelle base de test.

Installer les deux horaires dans la crontab utilisateur. La sauvegarde
complète est planifiée le dimanche à 02 h. La partielle est planifiée chaque
jour à 03 h. Les heures sont celles de la machine. Le Mac doit être allumé
et Docker Desktop démarré. Les sorties de cron sont écrites dans
`logs/backup_cron.log`.

```sh
uv run backup_warehouse.py install-cron &&
crontab -l
```

Pour vérifier que cron peut lancer une sauvegarde dans son propre
environnement, programmer un essai à la deuxième minute suivante :

```sh
uv run backup_warehouse.py test-cron &&
crontab -l
```

Garder le Mac éveillé et Docker Desktop démarré. Après l’heure affichée,
vérifier que le journal contient le marqueur de test suivi du chemin d’une
nouvelle archive partielle. Réinstaller ensuite les deux horaires habituels
pour retirer la ligne de test.

```sh
tail -n 25 logs/backup_cron.log
```

```sh
uv run backup_warehouse.py install-cron &&
crontab -l
```

## Protection des données clients

Le [registre RGPD NovaShop](docs/rgpd.md) recense les données, leurs copies
et leurs usages. Il décrit le tri des fichiers, le traitement des demandes
clients et les précautions à prendre après une restauration.

Pour compter les lignes dans les quatre tables clients et les ventes
liées sans afficher de données individuelles, lancer depuis la racine :

```sh
docker compose exec -T postgres psql -X -U postgres -d postgres \
  -f - < sql/privacy/inventory.sql
```

Après le lot 2, l’OLTP et staging contiennent chacun 550 clients. Le snapshot
et la dimension contiennent chacun 595 versions pour 550 clients distincts.

## Consulter le tableau de bord SLA

Les indicateurs et les objectifs sont décrits dans [le SLA NovaShop](docs/sla.md).
Depuis la racine du dépôt, régénérer le tableau de bord après le passage ETL.

```sh
uv run sla_dashboard.py &&
open logs/sla_dashboard.html
```

## Exploitation et rendu

- [Modèle de l’entrepôt et traçabilité des données](docs/entrepot.md)
- [Maintenance et preuves à réunir](docs/exploitation.md)
