import argparse
import os
import subprocess

from etl_journal import JournalETL
from main import ROOT, postgres_options, postgres_setting


def build_warehouse(*, echec_test=False):
    with JournalETL("construire_dbt") as journal:
        entry = journal.commencer("warehouse/dbt_project.yml", "dwh")
        if echec_test:
            raise RuntimeError("Échec volontaire avant dbt pour tester l’alerte Slack")

        env = os.environ.copy()
        if not env.get("DBT_ENV_SECRET_POSTGRES_PASSWORD"):
            password = postgres_setting("POSTGRES_PASSWORD")
            if not password:
                raise RuntimeError("Mot de passe PostgreSQL absent")
            env["DBT_ENV_SECRET_POSTGRES_PASSWORD"] = password
        env.setdefault("DBT_LOG_PATH", str(ROOT / "warehouse" / "logs"))
        env["PGOPTIONS"] = postgres_options()

        subprocess.run(
            [
                "uvx", "--from", "dbt-core==1.12.7", "--with", "dbt-postgres==1.11.0",
                "dbt", "build", "--project-dir", "warehouse", "--profiles-dir", "warehouse",
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        entry.message = "Construction des modèles et tests dbt réussis"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Construire et tester l’entrepôt")
    parser.add_argument("--echec-test", action="store_true", help=argparse.SUPPRESS)
    build_warehouse(echec_test=parser.parse_args().echec_test)
