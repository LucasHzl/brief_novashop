CREATE SCHEMA IF NOT EXISTS staging;

CREATE TABLE IF NOT EXISTS staging.categories (
    categorie_id integer PRIMARY KEY,
    libelle text NOT NULL,
    updated_at timestamp NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.clients (
    client_id integer PRIMARY KEY,
    nom text NOT NULL,
    prenom text NOT NULL,
    email text NOT NULL,
    telephone text,
    adresse text,
    ville text,
    code_postal text NOT NULL,
    date_naissance date,
    updated_at timestamp NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.produits (
    produit_id integer PRIMARY KEY,
    libelle text NOT NULL,
    categorie_id integer NOT NULL,
    prix numeric(12, 2) NOT NULL,
    updated_at timestamp NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.ventes (
    vente_id integer PRIMARY KEY,
    date_vente date NOT NULL,
    client_id integer NOT NULL,
    produit_id integer NOT NULL,
    quantite integer NOT NULL,
    montant numeric(12, 2) NOT NULL
);
