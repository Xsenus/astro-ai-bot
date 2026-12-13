# Матрица тестового покрытия ASTRO AI

Этот файл сгенерирован командой:

```bash
python scripts/build_test_coverage_matrix.py
```

Матрица дополняет `coverage_report.sh`: она показывает, какие тесты или quality gates дают evidence для каждого `app/`-модуля.

## Summary

```text
source modules:      323
test files:          101
direct evidence:     320
domain evidence:     3
global gate only:    0
unmapped:            0
```

## Правила чтения

- `direct` — тест прямо упоминает модуль/символ.
- `domain` — модуль покрыт тестами подсистемы.
- `global_quality_gate` — модуль минимум проходит import/compile/docstring/static gates; такие строки первыми кандидатами идут на future direct tests.

## Модули

| Модуль | Категория | Evidence | Тесты |
|---|---:|---:|---|
| `app/__init__.py` | `__init__` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/admin_panel/__init__.py` | `admin_panel` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/admin_panel/payment_setup.py` | `admin_panel` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/admin_panel/routes.py` | `admin_panel` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py` |
| `app/admin_panel/routes_base.py` | `admin_panel` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/admin_panel/routes_dashboard.py` | `admin_panel` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py` |
| `app/admin_panel/routes_products.py` | `admin_panel` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/admin_panel/routes_prompts.py` | `admin_panel` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py` |
| `app/admin_panel/routes_reports.py` | `admin_panel` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/admin_panel/routes_users.py` | `admin_panel` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py` |
| `app/api/__init__.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/api/report_assets.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/api/routes/__init__.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/api/routes/admin.py` | `api` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/api/routes/bots.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py` |
| `app/api/routes/dev.py` | `api` | `direct` | `tests/test_local_ephemeris.py`, `tests/test_stage5_telegram_runtime.py`, `tests/test_stage7_6_dev_mock_routes.py`, `tests/test_stage7_6_seed_dev_runtime_coverage.py` |
| `app/api/routes/health.py` | `api` | `direct` | `tests/test_client_and_scenarios.py`, `tests/test_reports_and_admin.py`, `tests/test_stage2_flow.py`, `tests/test_stage7_13_readiness_and_resilience.py` |
| `app/api/routes/miniapp.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/miniapp_account.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/miniapp_base.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/miniapp_catalog.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/miniapp_checkout.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/miniapp_forms.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/api/routes/miniapp_journal.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/miniapp_practice.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/miniapp_reading.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/miniapp_trials.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/api/routes/mock_payments.py` | `api` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/api/routes/orders.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/payments.py` | `api` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/api/routes/products.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/reports.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/api/routes/telegram.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/users.py` | `api` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_interface_languages.py`, `tests/test_miniapp_checkout.py`, `tests/test_multibot_models.py` |
| `app/api/routes/web_shop.py` | `api` | `direct` | `tests/test_checkout_terms.py`, `tests/test_generated_document_contracts.py`, `tests/test_interface_languages.py`, `tests/test_interface_themes.py` |
| `app/api/routes/web_shop_base.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/web_shop_calendar.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py`, `tests/test_generated_document_contracts.py` |
| `app/api/routes/web_shop_catalog.py` | `api` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py` |
| `app/api/routes/web_shop_orders.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/api/routes/web_shop_practice.py` | `api` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/api/routes/webhooks.py` | `api` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_report_languages.py`, `tests/test_stage4_payments.py`, `tests/test_stage7_6_api_helpers_catalog.py` |
| `app/api/trial_worksheet.py` | `api` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py` |
| `app/bot/__init__.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/bot/customer_help.py` | `bot` | `direct` | `tests/test_checkout_terms.py`, `tests/test_interface_themes.py`, `tests/test_miniapp_order_history.py`, `tests/test_paid_report_resume.py` |
| `app/bot/handlers/__init__.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/bot/handlers/common.py` | `bot` | `direct` | `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_stage7_11_router_performance.py`, `tests/test_stage7_16_ai_redaction.py` |
| `app/bot/handlers/finance_reviews.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/bot/handlers/mini_practice.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/bot/handlers/my_reports.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/handlers/payments.py` | `bot` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/bot/handlers/personal_day.py` | `bot` | `direct` | `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py`, `tests/test_personal_month_reminders.py` |
| `app/bot/handlers/personal_month.py` | `bot` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py`, `tests/test_miniapp_checkout.py` |
| `app/bot/handlers/practice_exercises.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/bot/handlers/practice_queue.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/bot/handlers/practice_review.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/bot/handlers/practice_schedule.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/bot/handlers/profile.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/handlers/report_months.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/handlers/report_practice.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/handlers/report_trials.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/handlers/reports.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/handlers/sky.py` | `bot` | `direct` | `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_browser.py`, `tests/test_miniapp_checkout.py` |
| `app/bot/handlers/solar_journal.py` | `bot` | `direct` | `tests/test_finance_measurements.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py` |
| `app/bot/handlers/start.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py`, `tests/test_finance_measurements.py` |
| `app/bot/handlers/support.py` | `bot` | `direct` | `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_interface_languages.py`, `tests/test_interface_themes.py` |
| `app/bot/handlers/weekly_overview.py` | `bot` | `direct` | `tests/test_finance_measurements.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/bot/helpers.py` | `bot` | `direct` | `tests/test_stage7_13_ai_decision_matrix.py`, `tests/test_stage7_6_api_helpers_catalog.py`, `tests/test_stage7_7_branch_hardening.py`, `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/bot/keyboards/__init__.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/bot/keyboards/main.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/bot/keyboards/products.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/bot/languages.py` | `bot` | `direct` | `tests/test_interface_languages.py`, `tests/test_report_languages.py`, `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/bot/middlewares/__init__.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/bot/middlewares/bot_context.py` | `bot` | `direct` | `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py`, `tests/test_interface_themes.py` |
| `app/bot/middlewares/database.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/bot/middlewares/logging.py` | `bot` | `direct` | `tests/test_stage7_6_api_helpers_catalog.py`, `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/bot/mock_flow.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/bot/report_text.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/bot/routers.py` | `bot` | `direct` | `tests/test_stage7_6_api_helpers_catalog.py`, `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/bot/runner.py` | `bot` | `direct` | `tests/test_chunked_runner.py`, `tests/test_stage7_13_ai_decision_matrix.py`, `tests/test_stage7_7_scripts_and_cli_coverage.py`, `tests/test_stage7_9_quality_gates_and_repositories.py` |
| `app/bot/sky_help.py` | `bot` | `direct` | `tests/test_checkout_terms.py`, `tests/test_interface_themes.py`, `tests/test_miniapp_order_history.py`, `tests/test_paid_report_resume.py` |
| `app/bot/states/__init__.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/bot/states/birth_profile.py` | `bot` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/config.py` | `config` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/database.py` | `database` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/localization.py` | `localization` | `direct` | `tests/test_interface_languages.py`, `tests/test_report_languages.py` |
| `app/main.py` | `main` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/models/__init__.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/models/admin_log.py` | `models` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/models/ai_cache.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/models/birth_profile.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/bot.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/daily_practice_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/models/month_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/models/order.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/models/payment.py` | `models` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/models/personal_month_reminder.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/models/personal_year_reflection.py` | `models` | `direct` | `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py`, `tests/test_personal_month_reminders.py` |
| `app/models/product.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/promocode.py` | `models` | `domain` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/models/prompt.py` | `models` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_client_and_scenarios.py`, `tests/test_miniapp_checkout.py`, `tests/test_report_practice_telegram.py` |
| `app/models/report.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_aspect_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_finance_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_house_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_month_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_month_reminder.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_practice.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_quarter_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_year_followup.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_year_followup_reminder.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/report_year_note.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/saved_report_trial.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/models/solar_journal.py` | `models` | `direct` | `tests/test_finance_measurements.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py` |
| `app/models/user.py` | `models` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/repositories/__init__.py` | `repositories` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/repositories/birth_profiles.py` | `repositories` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/repositories/bots.py` | `repositories` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py` |
| `app/repositories/orders.py` | `repositories` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/repositories/payments.py` | `repositories` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/repositories/products.py` | `repositories` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/repositories/prompts.py` | `repositories` | `direct` | `tests/test_stage3_admin.py`, `tests/test_stage6_ai_reports.py`, `tests/test_stage7_7_branch_hardening.py`, `tests/test_stage7_7_deep_quality_coverage.py` |
| `app/repositories/reports.py` | `repositories` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/repositories/users.py` | `repositories` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_interface_languages.py`, `tests/test_miniapp_checkout.py`, `tests/test_multibot_models.py` |
| `app/rolling.py` | `rolling` | `direct` | `tests/test_rolling.py` |
| `app/schemas/__init__.py` | `schemas` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/schemas/admin.py` | `schemas` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/schemas/bots.py` | `schemas` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py` |
| `app/schemas/orders.py` | `schemas` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/schemas/payments.py` | `schemas` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/schemas/products.py` | `schemas` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/schemas/reports.py` | `schemas` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/schemas/users.py` | `schemas` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_interface_languages.py`, `tests/test_miniapp_checkout.py`, `tests/test_multibot_models.py` |
| `app/seed.py` | `seed` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/__init__.py` | `services/__init__` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/admin/__init__.py` | `services/admin` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/admin/auth.py` | `services/admin` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/services/admin/delivery_queue.py` | `services/admin` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py` |
| `app/services/admin/logger.py` | `services/admin` | `domain` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/services/admin/permissions.py` | `services/admin` | `direct` | `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/services/admin/report_engagement.py` | `services/admin` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/admin/secrets.py` | `services/admin` | `direct` | `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_report_trials_telegram.py`, `tests/test_saved_report_trials.py` |
| `app/services/ai/__init__.py` | `services/ai` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/ai/base.py` | `services/ai` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/ai/cache.py` | `services/ai` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/services/ai/decision.py` | `services/ai` | `direct` | `tests/test_practice_exercises_telegram.py`, `tests/test_stage7_13_ai_decision_matrix.py`, `tests/test_web_shop.py` |
| `app/services/ai/mock_provider.py` | `services/ai` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/services/ai/openai_provider.py` | `services/ai` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/services/ai/redaction.py` | `services/ai` | `direct` | `tests/test_generated_document_contracts.py`, `tests/test_stage7_16_ai_redaction.py` |
| `app/services/ai/report_generator.py` | `services/ai` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/analysis/__init__.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/analysis/ai_mode_matrix.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/analysis/ai_toggle_comparison.py` | `services/analysis` | `direct` | `tests/test_finance_measurements.py`, `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py` |
| `app/services/analysis/analysis_contracts.py` | `services/analysis` | `direct` | `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_stage7_10_scenario_planner_and_matrix.py` |
| `app/services/analysis/analysis_trace.py` | `services/analysis` | `direct` | `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_stage7_10_scenario_planner_and_matrix.py` |
| `app/services/analysis/answer_matrix.py` | `services/analysis` | `direct` | `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/services/analysis/answer_orchestrator.py` | `services/analysis` | `direct` | `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/services/analysis/answer_quality.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/analysis/answer_trace.py` | `services/analysis` | `direct` | `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/services/analysis/base.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/analysis/cache_control.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/services/analysis/catalog_audit.py` | `services/analysis` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py` |
| `app/services/analysis/composite.py` | `services/analysis` | `direct` | `tests/test_stage7_12_answer_quality.py`, `tests/test_stage7_8_catalog_and_docs.py`, `tests/test_stage7_8_composite_analysis.py` |
| `app/services/analysis/domain_analyzer.py` | `services/analysis` | `direct` | `tests/test_stage7_10_scenario_planner_and_matrix.py`, `tests/test_stage7_11_router_performance.py`, `tests/test_stage7_14_system_quality_manifest.py`, `tests/test_stage7_14_trace_docs_matrix.py` |
| `app/services/analysis/dynamic_answer_builder.py` | `services/analysis` | `direct` | `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_first_step_feedback.py`, `tests/test_generated_document_contracts.py` |
| `app/services/analysis/incident_analyzer.py` | `services/analysis` | `direct` | `tests/test_generated_document_contracts.py`, `tests/test_stage7_10_scenario_planner_and_matrix.py`, `tests/test_stage7_11_router_performance.py`, `tests/test_stage7_14_system_quality_manifest.py` |
| `app/services/analysis/knowledge_base.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/analysis/message_analyzer.py` | `services/analysis` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/analysis/readiness.py` | `services/analysis` | `direct` | `tests/test_generated_document_contracts.py`, `tests/test_stage7_13_readiness_and_resilience.py`, `tests/test_stage7_14_system_quality_manifest.py`, `tests/test_stage7_14_trace_manifest_catalog.py` |
| `app/services/analysis/response_database_completeness.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/services/analysis/scenario_matrix.py` | `services/analysis` | `direct` | `tests/test_client_and_scenarios.py`, `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_practice_exercises_telegram.py` |
| `app/services/analysis/scenario_planner.py` | `services/analysis` | `direct` | `tests/test_client_and_scenarios.py`, `tests/test_local_ephemeris.py`, `tests/test_practice_exercises_telegram.py`, `tests/test_practice_queue_telegram.py` |
| `app/services/analysis/system_quality_manifest.py` | `services/analysis` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_chunked_runner.py` |
| `app/services/astro/__init__.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/astro/base.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/astro/calculator.py` | `services/astro` | `direct` | `tests/test_stage6_ai_reports.py` |
| `app/services/astro/chart.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/astro/daily_practice_journal.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/astro/ephemeris.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/astro/geocoding.py` | `services/astro` | `domain` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/astro/interpretation.py` | `services/astro` | `direct` | `tests/test_numerology_reports.py`, `tests/test_stage6_ai_reports.py` |
| `app/services/astro/local_birth_time.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/astro/locations.py` | `services/astro` | `direct` | `tests/test_local_ephemeris.py`, `tests/test_runtime_index.py`, `tests/test_sky.py` |
| `app/services/astro/mock_calculator.py` | `services/astro` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/services/astro/numerology.py` | `services/astro` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/services/astro/personal_month_journal.py` | `services/astro` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py`, `tests/test_miniapp_checkout.py` |
| `app/services/astro/personal_month_reminders.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/astro/personal_year_reflections.py` | `services/astro` | `direct` | `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py`, `tests/test_personal_month_reminders.py` |
| `app/services/astro/planet_stations.py` | `services/astro` | `direct` | `tests/test_client_and_scenarios.py`, `tests/test_interface_themes.py`, `tests/test_miniapp_browser.py`, `tests/test_sky.py` |
| `app/services/astro/positions.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/services/astro/relationship.py` | `services/astro` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_house_review_reminders.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_browser.py` |
| `app/services/astro/sky.py` | `services/astro` | `direct` | `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_browser.py`, `tests/test_miniapp_checkout.py` |
| `app/services/astro/sky_year.py` | `services/astro` | `direct` | `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py`, `tests/test_personal_month_telegram.py` |
| `app/services/astro/solar_options.py` | `services/astro` | `direct` | `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py`, `tests/test_client_and_scenarios.py`, `tests/test_interface_themes.py` |
| `app/services/astro/timezone.py` | `services/astro` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/astro/transit_calendar.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py` |
| `app/services/astro/transit_practice.py` | `services/astro` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/bot_flow.py` | `services/bot_flow` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_house_review_reminders.py` |
| `app/services/bots/__init__.py` | `services/bots` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/bots/appearance.py` | `services/bots` | `direct` | `tests/test_interface_themes.py` |
| `app/services/bots/bot_manager.py` | `services/bots` | `direct` | `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py`, `tests/test_mini_practice.py` |
| `app/services/bots/bot_registry.py` | `services/bots` | `direct` | `tests/test_stage5_telegram_runtime.py`, `tests/test_stage7_7_branch_hardening.py`, `tests/test_stage7_8_runtime_branch_coverage.py` |
| `app/services/bots/session_factory.py` | `services/bots` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/bots/telegram_settings.py` | `services/bots` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/bots/token_crypto.py` | `services/bots` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py` |
| `app/services/content/__init__.py` | `services/content` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/content/local_intent.py` | `services/content` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py` |
| `app/services/content/response_catalog.py` | `services/content` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_finance_measurements.py` |
| `app/services/payments/__init__.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/payments/base.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/payments/checkout_terms.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_finance_measurements.py` |
| `app/services/payments/completion.py` | `services/payments` | `direct` | `tests/test_stage5_telegram_runtime.py`, `tests/test_stage7_5_utility_coverage.py`, `tests/test_stage7_7_branch_hardening.py` |
| `app/services/payments/cryptopay.py` | `services/payments` | `direct` | `tests/test_miniapp_checkout.py`, `tests/test_web_shop.py` |
| `app/services/payments/cryptopay_testnet.py` | `services/payments` | `direct` | `tests/test_miniapp_checkout.py`, `tests/test_web_shop.py` |
| `app/services/payments/flow.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_house_review_reminders.py` |
| `app/services/payments/manager.py` | `services/payments` | `direct` | `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py`, `tests/test_mini_practice.py` |
| `app/services/payments/mock_flow.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/payments/mock_provider.py` | `services/payments` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/services/payments/payment_provider_manager.py` | `services/payments` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/services/payments/processing.py` | `services/payments` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_paid_report_resume.py`, `tests/test_practice_exercises_telegram.py`, `tests/test_report_practice_telegram.py` |
| `app/services/payments/prodamus_provider.py` | `services/payments` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py` |
| `app/services/payments/security.py` | `services/payments` | `direct` | `tests/test_report_languages.py`, `tests/test_stage4_payments.py`, `tests/test_stage7_7_branch_hardening.py`, `tests/test_stage7_7_catalog_expansion.py` |
| `app/services/payments/stars_checkout.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_finance_measurements.py` |
| `app/services/payments/stars_refunds.py` | `services/payments` | `direct` | `tests/test_checkout_terms.py`, `tests/test_miniapp_checkout.py`, `tests/test_report_engagement.py`, `tests/test_report_trials_telegram.py` |
| `app/services/payments/telegram_stars_provider.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/payments/web_checkout.py` | `services/payments` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_finance_measurements.py` |
| `app/services/payments/yookassa_provider.py` | `services/payments` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_first_step_feedback.py` |
| `app/services/payments/yoomoney.py` | `services/payments` | `direct` | `tests/test_stage7_staging_validation.py`, `tests/test_web_shop.py`, `tests/test_yoomoney_direct.py` |
| `app/services/pdf/__init__.py` | `services/pdf` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/pdf/generator.py` | `services/pdf` | `direct` | `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py`, `tests/test_miniapp_checkout.py` |
| `app/services/prompts/__init__.py` | `services/prompts` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/prompts/service.py` | `services/prompts` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/__init__.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/aspect_notes.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/reports/aspect_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/calculation_facts.py` | `services/reports` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py`, `tests/test_local_ephemeris.py` |
| `app/services/reports/calendar_export.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py` |
| `app/services/reports/career.py` | `services/reports` | `direct` | `tests/test_miniapp_checkout.py`, `tests/test_practice_exercises_telegram.py`, `tests/test_sample_publication.py`, `tests/test_web_shop.py` |
| `app/services/reports/catalog.py` | `services/reports` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_client_and_scenarios.py`, `tests/test_interface_themes.py` |
| `app/services/reports/celestial.py` | `services/reports` | `direct` | `tests/test_celestial_reports.py` |
| `app/services/reports/celestial_deep.py` | `services/reports` | `direct` | `tests/test_celestial_reports.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/celestial_scenes.py` | `services/reports` | `direct` | `tests/test_celestial_reports.py` |
| `app/services/reports/chart_export.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/chart_figure.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_celestial_reports.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/chart_note_export.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/chart_note_search.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/reports/child_comparison_examples.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_generated_document_contracts.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py` |
| `app/services/reports/child_observations.py` | `services/reports` | `direct` | `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/services/reports/finance_calendar.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/finance_focus.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/finance_followup_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/finance_measurements.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/finance_notes.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/finance_trial.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/finance_worksheet.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/first_step_feedback.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/generation.py` | `services/reports` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_miniapp_checkout.py`, `tests/test_paid_report_resume.py`, `tests/test_report_trials_telegram.py` |
| `app/services/reports/house_notes.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/reports/house_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/interactive_practice.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/international.py` | `services/reports` | `direct` | `tests/test_interface_languages.py`, `tests/test_report_languages.py` |
| `app/services/reports/mini_practice.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/month_focus.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py` |
| `app/services/reports/month_journal.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/month_practice.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/month_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/order_history.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/order_report_service.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/paid_recovery.py` | `services/reports` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/pair_checkin_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/pair_conversation.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py` |
| `app/services/reports/pair_worked_examples.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/pdf_generator.py` | `services/reports` | `direct` | `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/practice_exercises.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/practice_links.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/practice_plan.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_client_and_scenarios.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/practice_queue.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/practice_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/practice_repeat_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/quality_checker.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_generated_document_contracts.py` |
| `app/services/reports/quarter_examples.py` | `services/reports` | `direct` | `tests/test_generated_document_contracts.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/relationship_practice.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/relationship_request_examples.py` | `services/reports` | `direct` | `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/reminder_recipient.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/renderer.py` | `services/reports` | `direct` | `tests/test_celestial_reports.py`, `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/report_renderer.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/report_review_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/report_theme.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/samples.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_practice_schedule_telegram.py` |
| `app/services/reports/saved_trials.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_finance_measurements.py`, `tests/test_generated_document_contracts.py`, `tests/test_local_ephemeris.py` |
| `app/services/reports/snapshot.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/reports/solar_goal_example.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/reports/solar_goal_measurements.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_browser.py` |
| `app/services/reports/solar_journal.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_mini_practice.py` |
| `app/services/reports/solar_note_content.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/reports/solar_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/solar_review.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_house_review_reminders.py` |
| `app/services/reports/solar_roadmap.py` | `services/reports` | `direct` | `tests/test_interface_themes.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_browser.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/themes.py` | `services/reports` | `direct` | `tests/test_interface_themes.py`, `tests/test_stage7_staging_validation.py` |
| `app/services/reports/transit_details.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_miniapp_order_history.py` |
| `app/services/reports/trial.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py` |
| `app/services/reports/trial_focus.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py` |
| `app/services/reports/trial_pdf.py` | `services/reports` | `direct` | `tests/test_finance_measurements.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_numerology_reports.py` |
| `app/services/reports/trial_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/reports/vip_start.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py`, `tests/test_finance_measurements.py` |
| `app/services/reports/web_trials.py` | `services/reports` | `direct` | `tests/test_miniapp_checkout.py`, `tests/test_practice_queue_telegram.py`, `tests/test_report_engagement.py`, `tests/test_report_trials_telegram.py` |
| `app/services/reports/year_followup_reminders.py` | `services/reports` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_finance_measurements.py`, `tests/test_first_step_feedback.py` |
| `app/services/runtime_index.py` | `services/runtime_index` | `direct` | `tests/test_aspect_notes.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py`, `tests/test_chunked_runner.py` |
| `app/services/settings/__init__.py` | `services/settings` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/settings/report_settings.py` | `services/settings` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/telegram/__init__.py` | `services/telegram` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/services/telegram/api_session.py` | `services/telegram` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/services/telegram/delivery.py` | `services/telegram` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_finance_measurements.py` |
| `app/services/telegram/dry_run.py` | `services/telegram` | `direct` | `tests/test_first_step_feedback.py`, `tests/test_interface_languages.py`, `tests/test_mini_practice.py`, `tests/test_personal_month_telegram.py` |
| `app/services/telegram/report_actions.py` | `services/telegram` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_celestial_reports.py` |
| `app/services/telegram_delivery.py` | `services/telegram_delivery` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_audit_cost_minimization.py`, `tests/test_checkout_terms.py` |
| `app/utils/__init__.py` | `utils` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/utils/dates.py` | `utils` | `direct` | `tests/test_interface_languages.py`, `tests/test_local_ephemeris.py`, `tests/test_miniapp_checkout.py`, `tests/test_personal_report_month_reference.py` |
| `app/utils/files.py` | `utils` | `direct` | `tests/test_audit_cost_minimization.py`, `tests/test_chunked_runner.py`, `tests/test_generated_document_contracts.py`, `tests/test_miniapp_checkout.py` |
| `app/utils/money.py` | `utils` | `direct` | `tests/test_miniapp_checkout.py`, `tests/test_stage3_admin.py`, `tests/test_stage7_7_branch_hardening.py`, `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/utils/security.py` | `utils` | `direct` | `tests/test_report_languages.py`, `tests/test_stage4_payments.py`, `tests/test_stage7_7_branch_hardening.py`, `tests/test_stage7_7_catalog_expansion.py` |
| `app/workers/__init__.py` | `workers` | `direct` | `tests/test_aspect_notes.py`, `tests/test_aspect_review_reminders.py`, `tests/test_checkout_terms.py`, `tests/test_finance_measurements.py` |
| `app/workers/celery_app.py` | `workers` | `direct` | `tests/test_stage7_7_legacy_wrappers_and_utils.py` |
| `app/workers/tasks.py` | `workers` | `direct` | `tests/test_finance_measurements.py`, `tests/test_miniapp_checkout.py`, `tests/test_pdf_rendering_runtime.py`, `tests/test_rolling.py` |
