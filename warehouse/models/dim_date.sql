with bornes as (
    select min(date_vente) as premiere_date, max(date_vente) as derniere_date
    from {{ source('staging', 'ventes') }}
),
calendrier as (
    select premiere_date + serie.jour as date_jour
    from bornes
    cross join lateral generate_series(0, derniere_date - premiere_date) as serie(jour)
)
select
    to_char(date_jour, 'YYYYMMDD')::integer as date_id,
    date_jour,
    extract(year from date_jour)::integer as annee,
    extract(quarter from date_jour)::integer as trimestre,
    extract(month from date_jour)::integer as mois,
    extract(isodow from date_jour)::integer as jour_semaine
from calendrier
