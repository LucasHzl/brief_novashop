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
