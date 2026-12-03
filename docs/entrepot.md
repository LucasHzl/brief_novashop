# Modèle et traçabilité de l’entrepôt NovaShop

Le serveur PostgreSQL héberge deux bases. `novashop_oltp` tient l’état
courant des données nettoyées. `novashop_olap` héberge le schéma de travail
`staging`, les historiques dbt dans `dwh_snapshots` et les tables d’analyse
dans `dwh`.

| Source CSV | Table OLTP puis copie dans staging | Traitement dans l’OLAP |
|---|---|---|
| `clients.csv` | `oltp.clients` → `staging.clients` | `snap_clients` historise les attributs clients. `dim_client` expose les versions. |
| `produits.csv` | `oltp.produits` → `staging.produits` | `snap_produits` historise les attributs produits. `dim_produit` expose les versions. |
| `categories.csv` | `oltp.categories` → `staging.categories` | `dim_categorie` reprend les libellés courants. |
| `ventes.csv` | `oltp.ventes` → `staging.ventes` | `dim_date` est calculée à partir des dates de vente. `fct_ventes` associe chaque vente à sa date et aux versions client et produit. |

## Dictionnaire des tables métier

| Table | Grain et clé | Attributs et liens |
|---|---|---|
| `dim_client` | Une ligne par version client, clé `client_sk` | `client_id` identifie le client à travers les versions. La table porte les coordonnées, la ville et la date de naissance. |
| `dim_produit` | Une ligne par version produit, clé `produit_sk` | `produit_id` identifie le produit à travers les versions. Le libellé et le prix décrivent la version. `categorie_id` pointe vers `dim_categorie`. |
| `dim_categorie` | Une ligne par catégorie, clé `categorie_id` | Libellé courant et date de mise à jour source. |
| `dim_date` | Une ligne par jour entre les ventes extrêmes, clé `date_id` au format `AAAAMMJJ` | Date, année, trimestre, mois et jour ISO de la semaine. |
| `fct_ventes` | Une ligne par vente, clé `vente_id` | Mesures `quantite` et `montant`. Les clés `date_id`, `client_sk` et `produit_sk` relient les trois dimensions. |

Dans les deux dimensions historisées, `updated_at` vient du fichier et
`date_debut` et `date_fin` viennent du snapshot. `est_courante` vaut vrai
quand `date_fin` est nulle. Les dates de validité indiquent quand dbt a observé
le changement. Les ventes gardent les clés attribuées lors de leur premier
chargement, à partir des versions alors courantes.

Les contrôles dbt vérifient l’unicité des clés, les références des ventes,
leur complétude et le lien entre produits et catégories. Le test
`versions_coherentes` vérifie, pour chaque client et chaque produit, qu’il
existe une seule version courante et que la fin d’une version correspond
au début de la suivante. Pour voir un exemple et contrôler les volumes
en lecture seule après le lot 2, utiliser `sql/verification/warehouse.sql`.
