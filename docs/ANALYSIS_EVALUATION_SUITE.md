# Offline/Online analysis evaluation suite

Документ генерируется командой `python scripts/analysis_eval_suite.py`.
Evaluation подтверждает, что типовые обращения закрываются локально и не используют OpenAI.

- Кейсов: `20`
- Успешно: `20`
- AI used: `0`

## Кейсы

### `payment_pending_ru` — OK

- text: Оплатил, но отчёт не пришёл
- source: `local_knowledge_base`
- next_step: `contact_support`
- ai_used: `False`
- support: `True`

### `payment_duplicate_ru` — OK

- text: Списали деньги два раза
- source: `local_response_catalog`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `report_resend_ru` — OK

- text: Пришлите PDF ещё раз
- source: `local_response_catalog`
- next_step: `open_report_detail`
- ai_used: `False`
- support: `False`

### `privacy_delete_ru` — OK

- text: Хочу удалить все персональные данные
- source: `local_response_catalog`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `ai_cost_ru` — OK

- text: Как сократить расходы OpenAI и использовать кэш?
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `birth_time_ru` — OK

- text: Я не знаю точное время рождения
- source: `local_response_catalog`
- next_step: `resend_report`
- ai_used: `False`
- support: `False`

### `city_error_ru` — OK

- text: Бот не принимает город рождения
- source: `local_response_catalog`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `ascendant_ru` — OK

- text: Что такое асцендент?
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `yookassa_ru` — OK

- text: YooKassa webhook вернул ошибку подписи
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `prodamus_ru` — OK

- text: Prodamus оплата pending
- source: `local_knowledge_base`
- next_step: `contact_support`
- ai_used: `False`
- support: `True`

### `telegram_stars_ru` — OK

- text: Telegram Stars successful_payment не обработался
- source: `local_response_catalog`
- next_step: `contact_support`
- ai_used: `False`
- support: `True`

### `docker_health_ru` — OK

- text: health/db падает в docker compose
- source: `local_knowledge_base`
- next_step: `contact_support`
- ai_used: `False`
- support: `True`

### `alembic_ru` — OK

- text: alembic upgrade head падает
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `staging_ready_ru` — OK

- text: Можно ли ставить staging-ready без Docker?
- source: `local_knowledge_base`
- next_step: `show_main_menu`
- ai_used: `False`
- support: `False`

### `finance_product_ru` — OK

- text: Что входит в финансовый отчёт?
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `relationship_product_ru` — OK

- text: Расскажи про совместимость и отношения
- source: `local_knowledge_base`
- next_step: `resend_report`
- ai_used: `False`
- support: `False`

### `child_product_ru` — OK

- text: Безопасен ли детский отчёт?
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `solar_product_ru` — OK

- text: Что такое соляр на год?
- source: `local_knowledge_base`
- next_step: `contact_support`
- ai_used: `False`
- support: `True`

### `vip_product_ru` — OK

- text: Чем VIP отличается от обычного отчёта?
- source: `local_knowledge_base`
- next_step: `human_support`
- ai_used: `False`
- support: `True`

### `unknown_safe_ru` — OK

- text: зеленый камертон 4815162342
- source: `local_unknown_fallback`
- next_step: `human_support`
- ai_used: `False`
- support: `True`
