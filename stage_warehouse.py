import os
from datetime import datetime, timezone
from pathlib import Path

from psycopg import sql

from etl_journal import JournalETL
from main import connect_postgres
from transformations import CATEGORY_COLUMNS, CLIENT_COLUMNS, PRODUCT_COLUMNS, SALE_COLUMNS


TABLES = {
    "categories": CATEGORY_COLUMNS,
    "clients": CLIENT_COLUMNS,
    "produits": PRODUCT_COLUMNS,
    "ventes": SALE_COLUMNS,
}
STAGING_DDL = Path(__file__).resolve().parent / "sql" / "create_staging.sql"


def refresh_staging():
    database = os.environ.get("PGOLAPDATABASE", "novashop_olap")
    counts = {}
    with (
        JournalETL("copier_staging") as journal,
        connect_postgres() as source,
        connect_postgres(database=database) as target,
    ):
        source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        if source.info.dbname == target.info.dbname:
            raise ValueError("Les bases OLTP et OLAP doivent être distinctes")

        target.execute(STAGING_DDL.read_text(encoding="utf-8"))
        stage_tables = [sql.Identifier("staging", table) for table in TABLES]
        target.execute(sql.SQL("TRUNCATE {}").format(sql.SQL(", ").join(stage_tables)))

        with source.cursor() as reader, target.cursor() as writer:
            for table, columns in TABLES.items():
                entry = journal.commencer(f"oltp.{table}", f"staging.{table}")
                fields = sql.SQL(", ").join(map(sql.Identifier, columns))
                source_table = sql.Identifier("oltp", table)
                target_table = sql.Identifier("staging", table)
                export = sql.SQL("COPY {} ({}) TO STDOUT").format(source_table, fields)
                import_ = sql.SQL("COPY {} ({}) FROM STDIN").format(target_table, fields)
                with reader.copy(export) as rows, writer.copy(import_) as destination:
                    for block in rows:
                        destination.write(block)
                counts[table] = writer.rowcount
                entry.traitees = counts[table]
                entry.fin = datetime.now(timezone.utc)
                entry.message = f"{counts[table]} lignes copiées"
    return counts


if __name__ == "__main__":
    for table, count in refresh_staging().items():
        print(f"staging.{table} : {count} lignes copiées")
