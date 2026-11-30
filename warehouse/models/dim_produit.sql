select
    dbt_scd_id as produit_sk,
    produit_id,
    libelle,
    categorie_id,
    prix,
    updated_at,
    dbt_valid_from as date_debut,
    dbt_valid_to as date_fin,
    dbt_valid_to is null as est_courante
from {{ ref('snap_produits') }}
