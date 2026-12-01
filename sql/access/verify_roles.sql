\set ON_ERROR_STOP on

DO $verifier$
BEGIN
    IF EXISTS (
        SELECT FROM pg_roles
        WHERE rolname IN ('engineer', 'lucas_engineer', 'analyst', 'lucas_analyst')
          AND rolsuper
    ) THEN
        RAISE EXCEPTION 'Un rôle NovaShop est superutilisateur';
    END IF;
    IF has_database_privilege('lucas_analyst', 'novashop_oltp', 'CONNECT')
        OR NOT has_database_privilege('lucas_analyst', 'novashop_olap', 'CONNECT')
    THEN
        RAISE EXCEPTION 'Droits de connexion de l’analyste invalides';
    END IF;
END;
$verifier$;

\connect novashop_oltp

BEGIN;
SET LOCAL ROLE lucas_engineer;
ALTER TABLE oltp.ventes ADD COLUMN verification_roles boolean;
ROLLBACK;

\connect novashop_olap

BEGIN;
DO $verifier$
BEGIN
    IF EXISTS (
        SELECT FROM pg_tables
        WHERE schemaname = 'dwh' AND tableowner <> 'engineer'
    ) THEN
        RAISE EXCEPTION 'Une table dwh appartient à un autre rôle que engineer';
    END IF;
END;
$verifier$;

SET LOCAL ROLE lucas_engineer;
ALTER TABLE dwh.fct_ventes ADD COLUMN verification_roles boolean;
RESET ROLE;

SET LOCAL ROLE engineer;
CREATE TABLE dwh.verification_roles (id integer);
INSERT INTO dwh.verification_roles VALUES (1);
RESET ROLE;

SET LOCAL ROLE lucas_analyst;
SELECT count(*) AS ventes_lisibles FROM dwh.fct_ventes;
SELECT id AS lecture_nouvelle_table FROM dwh.verification_roles;

DO $verifier$
BEGIN
    BEGIN
        INSERT INTO dwh.verification_roles VALUES (2);
        RAISE EXCEPTION 'L’analyste a pu écrire dans dwh';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE 'Écriture analyste refusée';
    END;
END;
$verifier$;
ROLLBACK;

\echo Vérifications des rôles terminées
