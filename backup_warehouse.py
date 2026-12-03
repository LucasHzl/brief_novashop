import argparse
import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from main import ROOT, postgres_setting


BACKUPS = ROOT / "backups"
CLIENT = ("docker", "compose", "run", "--rm", "-T", "--no-deps")
POSTGRES = ("--host=postgres", "--username=postgres", "--no-password")
MODES = ("full", "partial")
CRON_START = "# BEGIN NovaShop backups"
CRON_END = "# END NovaShop backups"


def postgres_command(command, *args, run_options=(), **kwargs):
    return subprocess.run(
        [*CLIENT, *run_options, "backup-client", command, *POSTGRES, *args],
        cwd=ROOT,
        check=True,
        **kwargs,
    )


def configure_pgpass():
    password = postgres_setting("POSTGRES_PASSWORD")
    if not password:
        raise ValueError("POSTGRES_PASSWORD absent de l’environnement et du fichier .env")

    escaped = password.replace("\\", "\\\\").replace(":", "\\:")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(f"postgres:5432:*:postgres:{escaped}\n")
            file.close()
            temporary.replace(ROOT / ".pgpass")
        finally:
            temporary.unlink(missing_ok=True)
    print("Fichier .pgpass créé avec les permissions 0600.")


def timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def backup(mode):
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    suffix = f"_{mode}_{timestamp()}.dump"
    destination = BACKUPS / f"novashop_olap{suffix}"
    schema = ["--schema=dwh_snapshots", "--strict-names"] if mode == "partial" else []
    with NamedTemporaryFile(dir=BACKUPS, delete=False) as file:
        temporary = Path(file.name)
        try:
            postgres_command(
                "pg_dump", "--dbname=novashop_olap", "--format=custom", *schema,
                stdout=file,
            )
            file.close()
            with temporary.open("rb") as archive:
                if archive.read(5) != b"PGDMP":
                    raise RuntimeError("Archive PostgreSQL invalide")
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    return destination


def restore(mode, archive):
    archive = archive.resolve(strict=True)
    database = f"novashop_restore_{timestamp().lower()}"
    with archive.open("rb") as file:
        if file.read(5) != b"PGDMP":
            raise ValueError("Le fichier indiqué n’est pas une archive PostgreSQL au format custom")

    container_archive = "/run/novashop_restore.dump"
    postgres_command("createdb", "--template=template0", database)
    postgres_command(
        "psql", "-X", "-v", "ON_ERROR_STOP=1", "--dbname=postgres",
        "--command", f"REVOKE CONNECT ON DATABASE {database} FROM PUBLIC",
    )
    print(f"Base de test : {database}", flush=True)
    postgres_command(
        "pg_restore", f"--dbname={database}", "--single-transaction", container_archive,
        run_options=("--volume", f"{archive}:{container_archive}:ro"),
    )

    history = """
        SELECT 'clients' AS dimension, count(*) AS versions,
               count(*) FILTER (WHERE dbt_valid_to IS NULL) AS courantes
        FROM dwh_snapshots.snap_clients
        UNION ALL
        SELECT 'produits', count(*), count(*) FILTER (WHERE dbt_valid_to IS NULL)
        FROM dwh_snapshots.snap_produits;
    """
    checks = ["--command", history]
    if mode == "full":
        checks.extend((
            "--command",
            "SELECT count(*) AS ventes, sum(quantite) AS quantite, sum(montant) AS montant "
            "FROM dwh.fct_ventes;",
        ))
    postgres_command("psql", "-X", "-v", "ON_ERROR_STOP=1", f"--dbname={database}", *checks)


def cron_entries(test_at=None):
    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker introuvable dans le PATH")

    log = ROOT / "logs" / "backup_cron.log"
    path = f"{Path(docker).parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
    command = shlex.join((sys.executable, str(Path(__file__).resolve()), "backup"))
    command = f"cd {shlex.quote(str(ROOT))} && PATH={shlex.quote(path)} {command}"
    redirect = f">> {shlex.quote(str(log))} 2>&1"
    lines = [
        CRON_START,
        f"0 2 * * 0 ({command} full) {redirect}",
        f"0 3 * * * ({command} partial) {redirect}",
    ]
    if test_at is not None:
        # La condition de date empêche le rejeu de ce test l’année suivante.
        schedule = f"{test_at.minute} {test_at.hour} {test_at.day} {test_at.month} *"
        guard = f'[ "$(date +%Y-%m-%d)" = {test_at:%Y-%m-%d} ]'
        marker = shlex.quote(f"Test cron NovaShop · {test_at:%Y-%m-%d %H:%M}")
        lines.append(
            f"{schedule} ({guard} && echo {marker} && {command} partial) {redirect}"
        )
    lines.append(CRON_END)
    return [line.replace("%", "\\%") for line in lines]


def install_cron(test_at=None):
    existing = subprocess.run(
        ["crontab", "-l"], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}
    )
    if existing.returncode and "no crontab for" not in existing.stderr.lower():
        raise RuntimeError(existing.stderr.strip() or "Impossible de lire la crontab")

    lines = existing.stdout.splitlines()
    if CRON_START in lines or CRON_END in lines:
        if lines.count(CRON_START) != 1 or lines.count(CRON_END) != 1:
            raise RuntimeError("Bloc NovaShop incomplet ou dupliqué dans la crontab")
        start, end = lines.index(CRON_START), lines.index(CRON_END)
        if end < start:
            raise RuntimeError("Marqueurs NovaShop dans le mauvais ordre")
        del lines[start:end + 1]

    (ROOT / "logs").mkdir(exist_ok=True)
    lines.extend(cron_entries(test_at))
    subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)
    print("Planification NovaShop installée.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sauvegarder et restaurer l’OLAP NovaShop")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("configure")
    commands.add_parser("install-cron")
    commands.add_parser("test-cron")
    commands.add_parser("show-cron")
    commands.add_parser("backup").add_argument("mode", choices=MODES)
    restore_args = commands.add_parser("restore")
    restore_args.add_argument("mode", choices=MODES)
    restore_args.add_argument("archive", type=Path)
    args = parser.parse_args()

    match args.command:
        case "configure":
            configure_pgpass()
        case "backup":
            print(backup(args.mode))
        case "restore":
            restore(args.mode, args.archive)
        case "show-cron":
            print("\n".join(cron_entries()))
        case "install-cron":
            install_cron()
        case "test-cron":
            test_at = (datetime.now() + timedelta(minutes=2)).replace(second=0, microsecond=0)
            install_cron(test_at)
            print(f"Sauvegarde partielle de test prévue le {test_at:%d/%m/%Y à %H:%M}, heure locale.")
