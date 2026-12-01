#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
export AIRFLOW_HOME="$PWD/.airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/airflow_dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__API__HOST=127.0.0.1
export PATH="$AIRFLOW_HOME/venv/bin:$PATH"

if [ "${1:-}" = standalone ]; then
    case "${NOVASHOP_SLACK_WEBHOOK_URL:-}" in
        https://hooks.slack.com/services/?*|https://hooks.slack-gov.com/services/?*)
            printf '%s\n' 'URL du webhook Slack renseignée.'
            ;;
        *)
            printf '%s\n' 'URL du webhook Slack absente ou invalide. Saisis une URL Incoming Webhook Slack avant de lancer Airflow.' >&2
            exit 1
            ;;
    esac
fi

exec "$AIRFLOW_HOME/venv/bin/airflow" "$@"
