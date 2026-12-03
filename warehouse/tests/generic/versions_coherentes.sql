{% test versions_coherentes(model, identifiant) %}

with chronologie as (
    select
        {{ identifiant }} as identifiant_metier,
        date_debut,
        date_fin,
        est_courante,
        lead(date_debut) over (
            partition by {{ identifiant }}
            order by date_debut
        ) as debut_suivant,
        count(*) filter (where est_courante) over (
            partition by {{ identifiant }}
        ) as versions_courantes
    from {{ model }}
)

select identifiant_metier, date_debut, date_fin, debut_suivant, versions_courantes
from chronologie
where identifiant_metier is null
   or date_debut is null
   or versions_courantes <> 1
   or est_courante is distinct from (date_fin is null)
   or date_fin is distinct from debut_suivant
   or date_fin <= date_debut

{% endtest %}
