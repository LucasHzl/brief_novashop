import argparse
import csv
import json
import os
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/input/lot1/categories.csv"
REJECTS = ROOT / "data/rejects/lot1/categories.csv"
COLUMNS = ("categorie_id", "libelle", "updated_at")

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


def parse_category(row):
    if len(row) != len(COLUMNS):
        raise ValueError("Nombre de colonnes incorrect")

    raw_id, raw_label, raw_updated_at = row
    try:
        category_id = int(raw_id)
    except ValueError as error:
        raise ValueError("categorie_id doit être un entier") from error
    if not -(2**31) <= category_id < 2**31:
        raise ValueError("categorie_id hors plage du type integer")

    label = " ".join(raw_label.split())
    if not label:
        raise ValueError("Libellé vide")
    if "\x00" in label:
        raise ValueError("Caractère nul dans le libellé")

    try:
        updated_at = datetime.strptime(raw_updated_at.strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError as error:
        raise ValueError("Format de updated_at invalide") from error

    return category_id, label, updated_at


def read_categories(source):
    categories = []
    rejects = []
    with source.open(encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.reader(csv_file, strict=True)
        if next(reader, None) != list(COLUMNS):
            raise ValueError(f"En-tête inattendu dans {source.name}")

        for row in reader:
            try:
                categories.append(parse_category(row))
            except ValueError as error:
                rejects.append((reader.line_num, row, str(error)))
    return categories, rejects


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


def load_categories(categories):
    import psycopg

    password = os.environ.get("POSTGRES_PASSWORD")
    env_path = ROOT / ".env"
    if password is None and env_path.is_file():
        with env_path.open(encoding="utf-8") as env_file:
            password = next(
                (
                    line.partition("=")[2].strip()
                    for line in env_file
                    if line.startswith("POSTGRES_PASSWORD=")
                ),
                None,
            )

    with psycopg.connect(
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=os.environ.get("PGPORT", "5433"),
        dbname=os.environ.get("PGDATABASE", "novashop_oltp"),
        user=os.environ.get("PGUSER", "postgres"),
        password=password,
        connect_timeout=5,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.executemany(UPSERT_CATEGORIES, categories)
            return cursor.rowcount


def main():
    parser = argparse.ArgumentParser(description="Charger les catégories du lot 1")
    parser.add_argument("--dry-run", action="store_true", help="Valider le CSV sans écrire")
    args = parser.parse_args()

    categories, rejects = read_categories(SOURCE)
    print(f"{len(categories)} catégories valides, {len(rejects)} lignes rejetées", flush=True)
    if not args.dry_run:
        write_rejects(REJECTS, rejects)
        written = load_categories(categories)
        print(f"{written} catégories insérées ou mises à jour")


if __name__ == "__main__":
    main()
