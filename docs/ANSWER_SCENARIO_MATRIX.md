# Матрица готовых сценариев ответа ASTRO AI

Документ генерируется командой `python scripts/build_answer_matrix.py`.
Матрица не использует OpenAI, Telegram API или платёжные API; она описывает локальные сценарии ответа.

## Сводка

- Сценариев в полной матрице: `190512`
- Продуктов: `6`
- Каналов: `3`
- Семейств intent: `12`
- AI-политик: `3`
- Проверка осей: `passed`

## Как читать матрицу

Каждый сценарий содержит `scenario_id`, канал, продукт, семейство intent, статусы заказа/платежа/отчёта, AI-политику, ключ ответа и безопасные действия UI. Даже если `hybrid_allowed`, сценарий не требует OpenAI сам по себе: `openai_required=false`.

## Примеры сценариев

### `telegram::free_mini_report::onboarding::draft::none::none::offline_only`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт none. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::none::hybrid_allowed`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт none. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.

### `telegram::free_mini_report::onboarding::draft::none::none::ai_disabled`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт none. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = ai_disabled.

### `telegram::free_mini_report::onboarding::draft::none::queued::offline_only`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт queued. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::queued::hybrid_allowed`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт queued. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.

### `telegram::free_mini_report::onboarding::draft::none::queued::ai_disabled`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт queued. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = ai_disabled.

### `telegram::free_mini_report::onboarding::draft::none::generating::offline_only`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт generating. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::generating::hybrid_allowed`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт generating. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.

### `telegram::free_mini_report::onboarding::draft::none::generating::ai_disabled`

- response_key: `product_free_mini_report`
- actions: `show_main_menu`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт generating. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = ai_disabled.

### `telegram::free_mini_report::onboarding::draft::none::ready::offline_only`

- response_key: `product_free_mini_report`
- actions: `open_my_reports, open_report_detail, resend_report`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт ready. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::ready::hybrid_allowed`

- response_key: `product_free_mini_report`
- actions: `open_my_reports, open_report_detail, resend_report`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт ready. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.

### `telegram::free_mini_report::onboarding::draft::none::ready::ai_disabled`

- response_key: `product_free_mini_report`
- actions: `open_my_reports, open_report_detail, resend_report`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт ready. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = ai_disabled.

### `telegram::free_mini_report::onboarding::draft::none::pdf_failed::offline_only`

- response_key: `scenario_report_pdf_failed`
- actions: `open_my_reports, open_report_detail`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт pdf_failed. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::pdf_failed::hybrid_allowed`

- response_key: `scenario_report_pdf_failed`
- actions: `open_my_reports, open_report_detail`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт pdf_failed. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.

### `telegram::free_mini_report::onboarding::draft::none::pdf_failed::ai_disabled`

- response_key: `scenario_report_pdf_failed`
- actions: `open_my_reports, open_report_detail`
- human_required: `False`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт pdf_failed. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = ai_disabled.

### `telegram::free_mini_report::onboarding::draft::none::failed_quality_check::offline_only`

- response_key: `scenario_report_failed_quality_check`
- actions: `open_my_reports, open_report_detail`
- human_required: `True`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт failed_quality_check. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::failed_quality_check::hybrid_allowed`

- response_key: `scenario_report_failed_quality_check`
- actions: `open_my_reports, open_report_detail`
- human_required: `True`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт failed_quality_check. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.

### `telegram::free_mini_report::onboarding::draft::none::failed_quality_check::ai_disabled`

- response_key: `scenario_report_failed_quality_check`
- actions: `open_my_reports, open_report_detail`
- human_required: `True`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт failed_quality_check. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = ai_disabled.

### `telegram::free_mini_report::onboarding::draft::none::failed::offline_only`

- response_key: `product_free_mini_report`
- actions: `open_my_reports, open_report_detail`
- human_required: `True`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт failed. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = offline_only.

### `telegram::free_mini_report::onboarding::draft::none::failed::hybrid_allowed`

- response_key: `product_free_mini_report`
- actions: `open_my_reports, open_report_detail`
- human_required: `True`
- ai_used: `false`

Локальный сценарий: тема onboarding, продукт free_mini_report, заказ draft, платёж none, отчёт failed. Проверьте /my_reports, статус заказа и поддержку. OpenAI не требуется: политика AI = hybrid_allowed.
