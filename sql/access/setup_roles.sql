\set ON_ERROR_STOP on

BEGIN;

DO $roles$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'engineer') THEN
        CREATE ROLE engineer NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'analyst') THEN
        CREATE ROLE analyst NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lucas_engineer') THEN
        CREATE ROLE lucas_engineer LOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lucas_analyst') THEN
        CREATE ROLE lucas_analyst LOGIN;
    END IF;
END;
$roles$;

GRANT engineer TO lucas_engineer;
GRANT analyst TO lucas_analyst;

ALTER DATABASE novashop_oltp OWNER TO engineer;
ALTER DATABASE novashop_olap OWNER TO engineer;
REVOKE ALL ON DATABASE novashop_oltp, novashop_olap FROM PUBLIC;
GRANT CONNECT ON DATABASE novashop_olap TO analyst;

COMMIT;

\connect novashop_oltp

BEGIN;
ALTER SCHEMA oltp OWNER TO engineer;

SELECT format('ALTER TABLE %I.%I OWNER TO engineer;', n.nspname, c.relname)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'oltp' AND c.relkind IN ('r', 'p')
  AND c.relowner <> 'engineer'::regrole
\gexec

COMMIT;

\connect novashop_olap

BEGIN;
CREATE SCHEMA IF NOT EXISTS staging AUTHORIZATION engineer;
CREATE SCHEMA IF NOT EXISTS dwh AUTHORIZATION engineer;
CREATE SCHEMA IF NOT EXISTS dwh_snapshots AUTHORIZATION engineer;
ALTER SCHEMA staging OWNER TO engineer;
ALTER SCHEMA dwh OWNER TO engineer;
ALTER SCHEMA dwh_snapshots OWNER TO engineer;

SELECT format('ALTER %s %I.%I OWNER TO engineer;',
              CASE c.relkind
                  WHEN 'v' THEN 'VIEW'
                  WHEN 'm' THEN 'MATERIALIZED VIEW'
                  ELSE 'TABLE'
              END,
              n.nspname, c.relname)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname IN ('staging', 'dwh', 'dwh_snapshots')
  AND c.relkind IN ('r', 'p', 'v', 'm')
  AND c.relowner <> 'engineer'::regrole
\gexec

GRANT USAGE ON SCHEMA dwh TO analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA dwh TO analyst;
ALTER DEFAULT PRIVILEGES FOR ROLE engineer IN SCHEMA dwh
    GRANT SELECT ON TABLES TO analyst;

COMMIT;
