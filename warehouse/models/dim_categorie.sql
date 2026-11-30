select categorie_id, libelle, updated_at
from {{ source('staging', 'categories') }}
