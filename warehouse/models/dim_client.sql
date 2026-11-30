select
    dbt_scd_id as client_sk,
    client_id,
    nom,
    prenom,
    email,
    telephone,
    adresse,
    ville,
    code_postal,
    date_naissance,
    updated_at,
    dbt_valid_from as date_debut,
    dbt_valid_to as date_fin,
    dbt_valid_to is null as est_courante
from {{ ref('snap_clients') }}
