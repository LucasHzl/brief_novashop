BEGIN;

CREATE SCHEMA oltp;

CREATE TABLE oltp.clients (
    client_id integer PRIMARY KEY,
    nom text NOT NULL,
    prenom text NOT NULL,
    email text NOT NULL,
    telephone text,
    adresse text,
    ville text,
    code_postal text NOT NULL CHECK (code_postal ~ '^[0-9]{5}$'),
    date_naissance date,
    updated_at timestamp NOT NULL,
    date_traitement timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE oltp.categories (
    categorie_id integer PRIMARY KEY,
    libelle text NOT NULL CHECK (btrim(libelle) <> ''),
    updated_at timestamp NOT NULL,
    date_traitement timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE oltp.produits (
    produit_id integer PRIMARY KEY,
    libelle text NOT NULL,
    categorie_id integer NOT NULL REFERENCES oltp.categories (categorie_id),
    prix numeric(12, 2) NOT NULL CHECK (prix > 0),
    updated_at timestamp NOT NULL,
    date_traitement timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE oltp.ventes (
    vente_id integer PRIMARY KEY,
    date_vente date NOT NULL,
    client_id integer NOT NULL REFERENCES oltp.clients (client_id),
    produit_id integer NOT NULL REFERENCES oltp.produits (produit_id),
    quantite integer NOT NULL CHECK (quantite > 0),
    montant numeric(12, 2) NOT NULL,
    date_traitement timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

COMMIT;
