\set ON_ERROR_STOP on

\connect novashop_oltp

BEGIN READ ONLY;
SELECT 'oltp.clients' AS copie, count(*) AS lignes, count(DISTINCT client_id) AS clients
FROM oltp.clients;
COMMIT;

\connect novashop_olap

BEGIN READ ONLY;
SELECT 'staging.clients' AS copie, count(*) AS lignes, count(DISTINCT client_id) AS clients
FROM staging.clients
UNION ALL
SELECT 'dwh_snapshots.snap_clients', count(*), count(DISTINCT client_id)
FROM dwh_snapshots.snap_clients
UNION ALL
SELECT 'dwh.dim_client', count(*), count(DISTINCT client_id)
FROM dwh.dim_client;

SELECT count(*) AS ventes_liees_a_une_version_client
FROM dwh.fct_ventes
WHERE client_sk IS NOT NULL;
COMMIT;
