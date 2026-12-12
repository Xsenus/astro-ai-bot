#!/usr/bin/env bash
# Русский комментарий: локальная проверка проекта без Docker и без live API.
# Русский комментарий: pytest выполняется чанками, чтобы полный набор тестов не
# падал от накопления памяти при огромной локальной базе ответов.
set -Eeuo pipefail

cd "$(dirname "$0")/.."

export APP_ENV=test DATABASE_URL='sqlite+aiosqlite:///:memory:'
export ALLOW_LIVE_TELEGRAM_CALLS=false ALLOW_LIVE_PAYMENT_CALLS=false ALLOW_LIVE_AI_CALLS=false
export BOT_TEST_MODE=true BOT_POLLING_ENABLED=false BOT_WEBHOOK_ENABLED=false AI_PROVIDER=mock
export TELEGRAM_STARS_LIVE_PILOT=null TELEGRAM_API_TEST_ENVIRONMENT=false
export YOOKASSA_TEST_SHOP_CALLS=false CRYPTO_PAY_TESTNET_CALLS=false PYTHONUTF8=1

echo "==> python -m compileall -q app migrations tests scripts"
python -m compileall -q app migrations tests scripts

echo "==> response catalog sync"
python scripts/export_response_catalog.py --check
python scripts/expand_response_database_stage7_16.py --check

echo "==> catalog quality audit"
python scripts/catalog_quality_audit.py --min-messages 70000 --min-intents 70000

echo "==> static Docker/staging asset check"
python scripts/static_docker_check.py

echo "==> Python name and import checks"
python -m ruff check app migrations tests scripts --select F

echo "==> Russian comment/docstring audit"
python scripts/comment_audit.py

echo "==> generated code reference sync"
python scripts/build_code_reference.py --check

echo "==> system quality manifest sync"
python scripts/build_system_quality_manifest.py --check

echo "==> project QA manifest sync"
python scripts/project_qa_manifest.py --check

echo "==> test coverage evidence matrix sync"
python scripts/build_test_coverage_matrix.py --check

echo "==> answer trace examples sync"
python scripts/build_answer_trace_examples.py --check

echo "==> analysis trace examples sync"
python scripts/analysis_trace_demo.py --check

echo "==> documentation completeness audit"
python scripts/documentation_completeness_audit.py --check

echo "==> SQLite migration/seed idempotency check"
python scripts/validate_migrations_sqlite.py

echo "==> analysis smoke matrix"
python scripts/analysis_smoke_matrix.py --check

echo "==> answer golden matrix"
python scripts/answer_matrix_check.py --check

echo "==> offline analysis evaluation suite"
python scripts/analysis_eval_suite.py --check

echo "==> analysis readiness report"
python scripts/analysis_readiness_report.py --check

echo "==> answer scenario matrix docs"
python scripts/build_answer_matrix.py --check

echo "==> AI mode decision matrix docs"
python scripts/build_ai_mode_matrix.py --check

echo "==> answer quality audit"
python scripts/answer_quality_audit.py --check

echo "==> dynamic answer builder examples"
python scripts/dynamic_answer_demo.py --check


echo "==> documentation audit"
python scripts/documentation_audit.py --check

echo "==> API reference sync"
python scripts/build_api_reference.py --check
python scripts/build_incident_playbook.py --check

echo "==> AI toggle comparison sync"
python scripts/build_ai_toggle_comparison.py --check

echo "==> AI redaction examples sync"
python scripts/build_ai_redaction_examples.py --check

echo "==> analysis contract suite sync"
python scripts/analysis_contract_suite.py --check

echo "==> response database completeness sync"
python scripts/build_response_database_completeness.py --check


if [[ "${RUN_COVERAGE:-0}" == "1" ]]; then
  echo "==> coverage gate with chunked pytest run"
  ./scripts/coverage_report.sh
else
  echo "==> chunked pytest full suite"
  python scripts/run_tests_chunked.py
  echo "==> coverage gate skipped by default; run RUN_COVERAGE=1 ./scripts/validate_local.sh or ./scripts/coverage_report.sh"
fi

echo "==> smoke AI report generation"
timeout 180 ./scripts/smoke_ai_report.sh

echo "==> Telegram runtime smoke is checked separately by scripts/smoke_telegram_flow.sh when an app server is running"

echo "Local validation passed."
