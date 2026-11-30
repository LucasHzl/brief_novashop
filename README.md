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

## Charger les catégories du lot 1

Depuis la racine du dépôt, valider le CSV puis charger les catégories dans la
base OLTP :

```sh
uv run main.py --dry-run
uv run main.py
docker compose exec -T postgres psql -U postgres -d novashop_oltp -c 'SELECT count(*) FROM oltp.categories;'
```

Le fichier des rejets `data/rejects/lot1/categories.csv` contient le numéro de
ligne, les valeurs reçues et le motif de chaque rejet. La première exécution
sur une table vide insère huit catégories. Une relance du même fichier laisse
les huit catégories inchangées.
