import csv
import fcntl
import os
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from statistics import median

from psycopg import Error

from main import ROOT, connect_postgres


def journal_indicators(log_path, now):
    with log_path.open(encoding="utf-8", newline="") as log:
        fcntl.flock(log, fcntl.LOCK_SH)
        rows = [row for row in csv.DictReader(log) if row["pipeline"] == "novashop"]

    cutoff = now - timedelta(days=7)
    builds = []
    successes = []
    input_rows = rejected = 0
    for row in rows:
        end = datetime.fromisoformat(row["heure_fin"])
        if row["etape"] == "construire_dbt" and row["statut"] in {"ok", "error"}:
            if row["statut"] == "ok" and end <= now:
                successes.append(end)
            if cutoff <= end <= now:
                builds.append(row)
        if cutoff <= end <= now and row["etape"] == "charger_oltp" and row["statut"] in {"ok", "skip"}:
            input_rows += int(row["lignes_traitees"])
            rejected += int(row["lignes_rejetees"])

    last_success = max(successes, default=None)
    age = (now - last_success).total_seconds() / 3600 if last_success else None
    durations = [float(row["duree_s"]) for row in builds if row["statut"] == "ok"]
    rate = 100 * len(durations) / len(builds) if builds else None
    rejection_rate = 100 * rejected / input_rows if input_rows else None
    typical_duration = median(durations) if durations else None
    return [
        ("Fraîcheur de l’entrepôt", age, "h", "≤ 30 h", age is not None and age <= 30,
         "Heures écoulées depuis le dernier succès dbt."),
        ("Réussite des passages dbt", rate, "%", "≥ 95 %", rate is not None and rate >= 95,
         f"{len(durations)} succès sur {len(builds)} passages terminés en 7 jours."),
        ("Durée médiane de dbt", typical_duration, "s", "≤ 60 s",
         typical_duration is not None and typical_duration <= 60,
         f"Calculée sur {len(durations)} passages réussis en 7 jours."),
        ("Taux de rejet à l’entrée", rejection_rate, "%", "≤ 1 %",
         rejection_rate is not None and rejection_rate <= 1,
         f"{rejected} rejets sur {input_rows} lignes lues en 7 jours."),
    ]


def warehouse_indicator():
    database = os.environ.get("PGOLAPDATABASE", "novashop_olap")
    try:
        with connect_postgres(database=database) as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            source_count, missing = connection.execute("""
                SELECT count(*), count(*) FILTER (WHERE NOT EXISTS (
                    SELECT 1 FROM dwh.fct_ventes AS fait
                    WHERE fait.vente_id = source.vente_id
                ))
                FROM staging.ventes AS source
            """).fetchone()
    except Error:
        return ("Complétude des ventes", None, "%", "= 100 %", False,
                "Contrôle PostgreSQL indisponible.")

    coverage = 100 * (source_count - missing) / source_count if source_count else None
    return ("Complétude des ventes", coverage, "%", "= 100 %", missing == 0,
            f"{source_count - missing} ventes présentes sur {source_count} attendues depuis staging.")


def render(indicators, now):
    cards = []
    for label, value, unit, target, meets_target, details in indicators:
        display = f"{value:.2f} {unit}".replace(".", ",") if value is not None else "—"
        if value is None:
            state, style = "Non mesuré", "neutral"
        elif meets_target:
            state, style = "Objectif atteint", "good"
        else:
            state, style = "Hors objectif", "bad"
        cards.append(f"""
        <article>
          <h2>{escape(label)}</h2>
          <p class="value">{escape(display)}</p>
          <p>Objectif {escape(target)} · <strong class="{style}">{state}</strong></p>
          <p class="detail">{escape(details)}</p>
        </article>""")
    return f"""<!doctype html>
<html lang="fr">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NovaShop — Suivi du service</title>
<style>
  * {{ box-sizing: border-box }}
  body {{ margin: 0; background: #f3f5f8; color: #17243b; font: 16px system-ui, sans-serif }}
  main {{ max-width: 1050px; margin: auto; padding: 48px 24px }}
  h1 {{ margin: 0; font-size: clamp(2rem, 5vw, 3rem); letter-spacing: -.04em }}
  section {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 16px; margin-top: 28px }}
  article {{ padding: 22px; border: 1px solid #d6deea; border-radius: 12px; background: white }}
  h2 {{ margin: 0; font-size: 1rem }}
  p {{ margin: 8px 0 0 }}
  .value {{ font-size: 2rem; font-weight: 720; font-variant-numeric: tabular-nums }}
  .detail, .date, .neutral {{ color: #4a5870 }}
  .good {{ color: #116044 }}
  .bad {{ color: #9c2a22 }}
</style>
<main>
  <h1>NovaShop · Suivi du service</h1>
  <p class="date">Mesures calculées le {now:%d/%m/%Y à %H:%M} UTC</p>
  <section aria-label="Indicateurs de service">
    {''.join(cards)}
  </section>
</main>
</html>"""


def main():
    now = datetime.now(timezone.utc)
    log_path = Path(os.environ.get("ETL_LOG_PATH", ROOT / "logs" / "etl_log.csv"))
    if not log_path.is_file():
        raise SystemExit(f"Journal introuvable : {log_path}")
    indicators = journal_indicators(log_path, now)
    indicators.append(warehouse_indicator())
    output = ROOT / "logs" / "sla_dashboard.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(render(indicators, now), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
