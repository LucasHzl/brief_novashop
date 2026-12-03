\set ON_ERROR_STOP on

BEGIN READ ONLY;

SELECT 'clients' AS dimension, count(*) AS versions,
       count(*) FILTER (WHERE est_courante) AS courantes,
       count(*) FILTER (WHERE NOT est_courante) AS cloturees
FROM dwh.dim_client
UNION ALL
SELECT 'produits', count(*), count(*) FILTER (WHERE est_courante),
       count(*) FILTER (WHERE NOT est_courante)
FROM dwh.dim_produit;

-- Deux versions du même client doivent se succéder sans trou lors du changement.
WITH sequences AS (
    SELECT client_id, client_sk, ville, date_debut, date_fin, est_courante,
           lead(date_debut) OVER (PARTITION BY client_id ORDER BY date_debut) AS debut_suivant,
           lead(ville) OVER (PARTITION BY client_id ORDER BY date_debut) AS ville_suivante
    FROM dwh.dim_client
),
exemple AS (
    SELECT client_id
    FROM sequences
    WHERE date_fin = debut_suivant AND ville IS DISTINCT FROM ville_suivante
    ORDER BY client_id
    LIMIT 1
)
SELECT 'Client de démonstration' AS client, client_sk, date_debut, date_fin, est_courante
FROM sequences JOIN exemple USING (client_id)
ORDER BY date_debut;

SELECT count(*) AS ventes, count(DISTINCT vente_id) AS ventes_distinctes,
       sum(quantite) AS quantite, sum(montant) AS montant
FROM dwh.fct_ventes;

COMMIT;
