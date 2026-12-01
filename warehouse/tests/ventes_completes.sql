select source.vente_id
from {{ source('staging', 'ventes') }} as source
left join {{ ref('fct_ventes') }} as fait on fait.vente_id = source.vente_id
where fait.vente_id is null
   or fait.quantite is distinct from source.quantite
   or fait.montant is distinct from source.montant
