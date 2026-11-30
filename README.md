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
d’importer le lot 2. Le script Python copie les trois tables dans le schéma
`staging` de la base OLAP. dbt historise les clients et les produits dans
`dwh_snapshots`, puis construit et teste les trois dimensions dans `dwh`.

```sh
uv run stage_warehouse.py && (
  . ./.env
  export DBT_ENV_SECRET_POSTGRES_PASSWORD="$POSTGRES_PASSWORD"
  export DBT_LOG_PATH=warehouse/logs
  uvx --from 'dbt-core==1.12.7' --with 'dbt-postgres==1.11.0' dbt build \
    --project-dir warehouse --profiles-dir warehouse
)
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
garde ses données d’origine. Le lot doit produire 5 000 ventes dans l’OLTP.

Relancer ensuite la copie vers `staging`, `dbt build` et la requête de contrôle
des dimensions de la section précédente.

| Dimension | Versions totales | Versions courantes | Versions clôturées |
|---|---:|---:|---:|
| Clients | 595 | 550 | 45 |
| Produits | 95 | 85 | 10 |
| Catégories | 9 | 9 | 0 |
