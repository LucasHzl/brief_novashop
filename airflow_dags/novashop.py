import json
import os
import subprocess
from pathlib import Path

import pendulum
from airflow.sdk import DAG, Param, get_current_context, task


ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv" / "bin" / "python"


def alerter_slack(context):
    webhook = os.environ.get("NOVASHOP_SLACK_WEBHOOK_URL")
    if not webhook:
        raise RuntimeError("Webhook Slack non configuré pour NovaShop")

    instance = context["task_instance"]
    text = (
        f"Échec du pipeline `{instance.dag_id}` — étape `{instance.task_id}`.\n"
        f"Exécution `{instance.run_id}`"
    )
    print(f"Envoi de l’alerte Slack pour {instance.dag_id}.{instance.task_id}", flush=True)
    try:
        response = subprocess.run(
            [
                "curl", "--disable", "--silent", "--max-time", "10",
                "--header", "Content-Type: application/json",
                "--data-binary", json.dumps({"text": text}),
                "--write-out", "\n%{http_code}", "--config", "-",
            ],
            input=f"url = {json.dumps(webhook)}\n",
            text=True,
            capture_output=True,
            timeout=12,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Envoi de l’alerte Slack impossible") from None
    if response.returncode:
        raise RuntimeError(f"Envoi de l’alerte Slack impossible (curl {response.returncode})")
    body, _, status = response.stdout.strip().rpartition("\n")
    if status != "200" or body.strip() != "ok":
        raise RuntimeError(f"Slack a refusé le webhook (HTTP {status})")
    print(f"Alerte Slack envoyée pour {instance.dag_id}.{instance.task_id}", flush=True)


def executer(script, *arguments):
    subprocess.run([str(PYTHON), script, *arguments], cwd=ROOT, check=True)


with DAG(
    dag_id="novashop",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    default_args={"retries": 0, "on_failure_callback": alerter_slack},
    params={
        "lot": Param("lot2", type="string", enum=["lot1", "lot2"]),
        "echec_test": Param(False, type="boolean"),
    },
) as dag:

    @task
    def charger_oltp():
        executer("main.py", "--lot", get_current_context()["params"]["lot"])

    @task
    def copier_staging():
        executer("stage_warehouse.py")

    @task
    def construire_dbt():
        if get_current_context()["params"]["echec_test"]:
            executer("build_warehouse.py", "--echec-test")
        else:
            executer("build_warehouse.py")

    charger_oltp() >> copier_staging() >> construire_dbt()
