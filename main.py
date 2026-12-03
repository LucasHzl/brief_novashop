import argparse
import csv
import json
import os
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile

from etl_journal import JournalETL
from transformations import (
    CATEGORY_COLUMNS,
    CLIENT_COLUMNS,
    PRODUCT_COLUMNS,
    SALE_COLUMNS,
    newest_clients,
    parse_category,
    parse_client,
    parse_integer,
    parse_product,
    parse_sale,
)


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/input"
REJECTS = ROOT / "data/rejects"

UPSERT_CATEGORIES = """
INSERT INTO oltp.categories AS cible (categorie_id, libelle, updated_at)
VALUES (%s, %s, %s)
ON CONFLICT (categorie_id) DO UPDATE
SET libelle = EXCLUDED.libelle,
    updated_at = EXCLUDED.updated_at,
    date_traitement = EXCLUDED.date_traitement
WHERE EXCLUDED.updated_at >= cible.updated_at
  AND (cible.libelle, cible.updated_at)
      IS DISTINCT FROM (EXCLUDED.libelle, EXCLUDED.updated_at)
"""

UPSERT_CLIENTS = """
INSERT INTO oltp.clients AS cible (
    client_id, nom, prenom, email, telephone, adresse, ville,
    code_postal, date_naissance, updated_at
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (client_id) DO UPDATE
SET nom = EXCLUDED.nom,
    prenom = EXCLUDED.prenom,
    email = EXCLUDED.email,
    telephone = EXCLUDED.telephone,
    adresse = EXCLUDED.adresse,
    ville = EXCLUDED.ville,
    code_postal = EXCLUDED.code_postal,
    date_naissance = EXCLUDED.date_naissance,
    updated_at = EXCLUDED.updated_at,
    date_traitement = EXCLUDED.date_traitement
WHERE EXCLUDED.updated_at >= cible.updated_at
  AND (cible.nom, cible.prenom, cible.email, cible.telephone, cible.adresse,
       cible.ville, cible.code_postal, cible.date_naissance, cible.updated_at)
      IS DISTINCT FROM
      (EXCLUDED.nom, EXCLUDED.prenom, EXCLUDED.email, EXCLUDED.telephone, EXCLUDED.adresse,
       EXCLUDED.ville, EXCLUDED.code_postal, EXCLUDED.date_naissance, EXCLUDED.updated_at)
"""

UPSERT_PRODUCTS = """
INSERT INTO oltp.produits AS cible (produit_id, libelle, categorie_id, prix, updated_at)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (produit_id) DO UPDATE
SET libelle = EXCLUDED.libelle,
    categorie_id = EXCLUDED.categorie_id,
    prix = EXCLUDED.prix,
    updated_at = EXCLUDED.updated_at,
    date_traitement = EXCLUDED.date_traitement
WHERE EXCLUDED.updated_at >= cible.updated_at
  AND (cible.libelle, cible.categorie_id, cible.prix, cible.updated_at)
      IS DISTINCT FROM (EXCLUDED.libelle, EXCLUDED.categorie_id, EXCLUDED.prix, EXCLUDED.updated_at)
"""

INSERT_SALES = """
INSERT INTO oltp.ventes (vente_id, date_vente, client_id, produit_id, quantite, montant)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (vente_id) DO NOTHING
"""


def read_csv(source, columns, parse_row, *, journal=None):
    entry = (
        journal.commencer(str(source.relative_to(ROOT)), f"oltp.{source.stem}")
        if journal is not None else None
    )
    records = []
    rejects = []
    rows_read = 0
    with source.open(encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.reader(csv_file, strict=True)
        if next(reader, None) != list(columns):
            raise ValueError(f"En-tête inattendu dans {source.name}")

        for row in reader:
            rows_read += 1
            try:
                if len(row) != len(columns):
                    raise ValueError("Nombre de colonnes incorrect")
                record = parse_row(row)
                if record is not None:
                    records.append(record)
            except ValueError as error:
                rejects.append((reader.line_num, row, str(error)))
    if entry is not None:
        entry.traitees = rows_read
        entry.rejetees = len(rejects)
    return records, rejects


def prepare_lot(lot="lot1", existing_category_ids=(), *, journal=None):
    directory = SOURCE / lot
    categories, category_rejects = read_csv(
        directory / "categories.csv", CATEGORY_COLUMNS, parse_category, journal=journal
    )
    clients, client_rejects = read_csv(
        directory / "clients.csv", CLIENT_COLUMNS, parse_client, journal=journal
    )
    unique_clients = newest_clients(clients)
    category_ids = set(existing_category_ids)
    category_ids.update(row[0] for row in categories)
    products, product_rejects = read_csv(
        directory / "produits.csv", PRODUCT_COLUMNS,
        partial(parse_product, category_ids=category_ids), journal=journal,
    )
    batches = {
        "categories": (categories, category_rejects, UPSERT_CATEGORIES),
        "clients": (unique_clients, client_rejects, UPSERT_CLIENTS),
        "produits": (products, product_rejects, UPSERT_PRODUCTS),
    }
    return batches, len(clients) - len(unique_clients)


def prepare_sales(lot, client_ids, prices, *, existing_sale_ids=(), journal=None):
    seen = set(existing_sale_ids)

    def parse_new_sale(row):
        sale_id = parse_integer(row[0], "vente_id")
        if sale_id in seen:
            return None
        record = parse_sale(row, client_ids, prices)
        seen.add(sale_id)
        return record

    records, rejects = read_csv(
        SOURCE / lot / "ventes.csv",
        SALE_COLUMNS,
        parse_new_sale,
        journal=journal,
    )
    return records, rejects, INSERT_SALES


def write_rejects(destination, rejects):
    destination.parent.mkdir(parents=True, exist_ok=True)
    csv_file = NamedTemporaryFile(
        dir=destination.parent, mode="w", encoding="utf-8", newline="", delete=False
    )
    temporary_path = Path(csv_file.name)
    try:
        with csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(("ligne", "valeurs_source", "motif"))
            for line_number, row, reason in rejects:
                writer.writerow((line_number, json.dumps(row, ensure_ascii=False), reason))
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)


def postgres_setting(name):
    value = os.environ.get(name)
    env_path = ROOT / ".env"
    if value is None and env_path.is_file():
        with env_path.open(encoding="utf-8") as env_file:
            value = next(
                (
                    line.partition("=")[2].strip()
                    for line in env_file
                    if line.startswith(f"{name}=")
                ),
                None,
            )

    return value


def postgres_options():
    options = os.environ.get("PGOPTIONS", "")
    if postgres_setting("NOVASHOP_PG_ROLE") == "engineer":
        return f"{options} -c role=engineer".strip()
    return options


def connect_postgres(*, database=None):
    import psycopg

    return psycopg.connect(
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=os.environ.get("PGPORT", "5433"),
        dbname=database or os.environ.get("PGDATABASE", "novashop_oltp"),
        user=os.environ.get("PGUSER", "postgres"),
        password=postgres_setting("POSTGRES_PASSWORD"),
        options=postgres_options(),
        connect_timeout=5,
    )


def write_batch(cursor, lot, table, batch, journal):
    records, rejects, query = batch
    write_rejects(REJECTS / lot / f"{table}.csv", rejects)
    cursor.executemany(query, records)
    written = cursor.rowcount
    entry = journal.entrees[f"oltp.{table}"]
    entry.fin = datetime.now(timezone.utc)
    entry.statut = "ok" if written or rejects else "skip"
    entry.message = f"{written} écritures, {len(rejects)} rejets"
    if table == "ventes":
        ignored = entry.traitees - len(records) - len(rejects)
        entry.message += f", {ignored} ventes déjà connues ou en double"
    return written


def load_lot(lot="lot1"):
    written = {}
    with (
        JournalETL("charger_oltp") as journal,
        connect_postgres() as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute("SELECT categorie_id FROM oltp.categories FOR KEY SHARE")
        batches, duplicates = prepare_lot(
            lot, (category_id for (category_id,) in cursor), journal=journal
        )
        for table, batch in batches.items():
            written[table] = write_batch(cursor, lot, table, batch, journal)
        if lot == "lot2":
            cursor.execute("SELECT client_id FROM oltp.clients FOR KEY SHARE")
            client_ids = {client_id for (client_id,) in cursor}
            cursor.execute("SELECT produit_id, prix FROM oltp.produits FOR SHARE")
            prices = {product_id: price for product_id, price in cursor}
            cursor.execute("SELECT vente_id FROM oltp.ventes")
            batches["ventes"] = prepare_sales(
                lot, client_ids, prices, existing_sale_ids=(sale_id for (sale_id,) in cursor),
                journal=journal,
            )
            written["ventes"] = write_batch(cursor, lot, "ventes", batches["ventes"], journal)
    return batches, duplicates, written


def main():
    parser = argparse.ArgumentParser(description="Charger un lot dans la base OLTP")
    parser.add_argument("--lot", choices=("lot1", "lot2"), default="lot1")
    parser.add_argument("--dry-run", action="store_true", help="Valider le CSV sans écrire")
    args = parser.parse_args()

    if args.dry_run:
        batches, duplicates = prepare_lot(args.lot)
        if args.lot == "lot2":
            client_ids = {row[0] for row in batches["clients"][0]}
            prices = {row[0]: row[3] for row in batches["produits"][0]}
            batches["ventes"] = prepare_sales(args.lot, client_ids, prices)
        written = {}
    else:
        batches, duplicates, written = load_lot(args.lot)

    for table, (records, rejects, _) in batches.items():
        line_label = "nouvelles ventes valides" if table == "ventes" and table in written else "lignes valides"
        message = f"{table} : {len(records)} {line_label}, {len(rejects)} rejets"
        if table == "clients":
            message += f", {duplicates} doublons écartés"
        if table in written:
            message += f", {written[table]} lignes insérées ou mises à jour"
        print(message)


if __name__ == "__main__":
    main()
