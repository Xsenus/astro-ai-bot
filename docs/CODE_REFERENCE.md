# Справочник по коду ASTRO AI

Этот файл сгенерирован из русских docstring-комментариев командой:

```bash
python scripts/build_code_reference.py
```

Ищите путь или имя символа. Прочерк означает, что исходное описание повторяет имя и путь.

Всего модулей: 430.

## `app/__init__.py`

## `app/admin_panel/__init__.py`

## `app/admin_panel/payment_setup.py`

Представление настроек и доступности способов оплаты для оператора.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentAvailability` | 36 | Показывает фактический режим способа и необходимую настройку. |
| `def` | `payment_editor` | 46 | Передаёт форме параметры и признаки сохранённых секретов. |
| `async def` | `payment_availability` | 63 | Сверяет методы с теми же правилами, которые применяет касса. |
| `def` | `global_miniapp_configured` | 149 | Проверяет наличие общего HTTPS-адреса Mini App в настройках приложения. |

## `app/admin_panel/routes.py`

Панель управления. Сохраняет порядок регистрации обработчиков и общие точки импорта.

## `app/admin_panel/routes_base.py`

Общие шаблоны, данные панели и проверки файлов и платёжных настроек.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `demo_profile` | 41 | Возвращает вымышленную анкету, подходящую для выбранного отчёта. |
| `async def` | `demo_report_content` | 55 | Готовит текст и карту для предпросмотра на одной вымышленной анкете. |
| `def` | `_admin_report_file` | 76 | Находит существующий файл внутри хранилища отчётов. |
| `def` | `_safe_report_file_response` | 91 | Выдаёт администратору файл после проверки пути. |
| `def` | `admin_template` | 101 | — |
| `def` | `checkbox` | 113 | — |
| `async def` | `bot_map` | 120 | — |
| `async def` | `get_bot_or_404` | 126 | — |
| `async def` | `build_dashboard_counts` | 134 | — |
| `def` | `bot_filter` | 136 | — |
| `async def` | `list_recent` | 164 | — |
| `def` | `payment_settings_payload` | 178 | — |
| `def` | `webhook_url` | 250 | — |
| `async def` | `upsert_payment_setting` | 257 | — |
| `def` | `_logo_extension_from_signature` | 303 | — |
| `async def` | `save_logo_file` | 314 | — |

## `app/admin_panel/routes_dashboard.py`

Вход в панель управления, сводка и настройки ботов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `login_page` | 48 | — |
| `async def` | `login_submit` | 54 | — |
| `async def` | `logout_submit` | 74 | — |
| `async def` | `dashboard` | 90 | — |
| `async def` | `delivery_page` | 114 | Показывает оператору причину задержки оплаченного отчёта и состояние обработчиков. |
| `async def` | `bots_page` | 152 | — |
| `async def` | `bot_form_new` | 161 | — |
| `async def` | `bot_form_edit` | 167 | — |
| `async def` | `update_appearance` | 179 | Применяет тему без отправки токена и других полей общей формы. |
| `async def` | `bot_detail` | 198 | — |
| `async def` | `bot_telegram_page` | 221 | — |
| `async def` | `generate_bot_webhook_secret` | 242 | — |
| `async def` | `check_bot_telegram_runtime` | 254 | — |
| `async def` | `simulate_bot_message_delivery` | 273 | — |
| `async def` | `simulate_bot_pdf_delivery` | 285 | — |
| `async def` | `create_bot_from_form` | 301 | — |
| `async def` | `update_bot_from_form` | 361 | — |
| `async def` | `toggle_bot` | 407 | — |
| `async def` | `check_bot_settings` | 419 | — |

## `app/admin_panel/routes_products.py`

Каталог, показатели использования и управление способами оплаты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `products_page` | 66 | — |
| `async def` | `report_catalog_page` | 77 | Показывает содержание, установленные цены и режим генерации для отчётов бота. |
| `async def` | `report_engagement_page` | 96 | Показывает администратору, как покупатели работают с упражнениями. |
| `async def` | `product_edit_page` | 129 | — |
| `async def` | `create_product_from_form` | 140 | — |
| `async def` | `update_product_from_form` | 166 | — |
| `async def` | `payment_settings_page` | 201 | — |
| `async def` | `payment_settings_upsert` | 251 | — |
| `async def` | `payment_setting_test_page` | 292 | — |
| `async def` | `payment_setting_test_create` | 324 | — |
| `async def` | `payment_setting_check` | 423 | — |

## `app/admin_panel/routes_prompts.py`

Редактирование промптов, настроек отчётов и проверка генерации.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `prompts_page` | 35 | — |
| `async def` | `prompt_edit_page` | 48 | — |
| `async def` | `create_prompt_from_form` | 59 | — |
| `async def` | `update_prompt_from_form` | 80 | — |
| `async def` | `activate_prompt` | 102 | — |
| `async def` | `deactivate_prompt` | 113 | — |
| `async def` | `copy_prompt_to_bot` | 124 | — |
| `async def` | `prompt_preview` | 135 | — |
| `async def` | `prompt_test_generate` | 157 | — |
| `async def` | `report_settings_page` | 183 | — |
| `async def` | `report_settings_update` | 193 | — |
| `async def` | `ai_page` | 232 | — |
| `async def` | `ai_test_generation` | 253 | — |
| `async def` | `settings_page` | 268 | — |

## `app/admin_panel/routes_reports.py`

Предпросмотр, отправка и повторная сборка отчётов, журналы.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `reports_page` | 39 | — |
| `async def` | `preview_report_html` | 52 | — |
| `async def` | `preview_report_pdf` | 75 | — |
| `async def` | `report_detail` | 99 | — |
| `async def` | `report_download` | 116 | — |
| `async def` | `report_html_download` | 125 | — |
| `async def` | `resend_report` | 134 | — |
| `async def` | `regenerate_report` | 153 | — |
| `async def` | `logs_page` | 180 | — |

## `app/admin_panel/routes_users.py`

Данные клиентов, обезличивание, заказы и управление оплатой.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `users_page` | 59 | — |
| `async def` | `user_detail` | 76 | — |
| `async def` | `anonymize_user` | 88 | — |
| `async def` | `orders_page` | 227 | — |
| `async def` | `order_detail` | 249 | — |
| `async def` | `order_resend_report` | 260 | — |
| `async def` | `order_regenerate_report` | 274 | — |
| `async def` | `payments_page` | 297 | — |
| `async def` | `payment_detail` | 312 | — |
| `async def` | `admin_refund_stars` | 324 | Выполняет подтверждённый оператором возврат для исходного покупателя. |
| `async def` | `admin_mock_paid` | 350 | — |

## `app/api/__init__.py`

## `app/api/report_assets.py`

Выдаёт версии публичных PDF по ссылкам витрины и читалки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportAssets` | 18 | Оставляет URL образцов прежними и учитывает указанную версию. |
| `async def` | `get_response` | 21 | Выдаёт PDF. Долгий кеш разрешён только для закреплённой версии. |

## `app/api/routes/__init__.py`

## `app/api/routes/admin.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `admin_me` | 11 | — |

## `app/api/routes/bots.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `list_bots` | 17 | — |
| `async def` | `create_bot` | 23 | — |
| `async def` | `get_bot` | 50 | — |
| `async def` | `update_bot` | 59 | — |

## `app/api/routes/dev.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `require_dev_mode` | 27 | — |
| `async def` | `create_demo_order` | 36 | — |
| `async def` | `demo_order_status` | 96 | — |
| `async def` | `demo_mock_payment_status` | 128 | — |
| `async def` | `simulate_telegram_update` | 165 | — |

## `app/api/routes/health.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `healthcheck` | 14 | — |
| `async def` | `health` | 29 | — |
| `async def` | `health_db` | 35 | — |

## `app/api/routes/miniapp.py`

Telegram Mini App. Сохраняет порядок регистрации обработчиков и общие точки импорта.

## `app/api/routes/miniapp_account.py`

Личный кабинет, история заказов и восстановление оплаченных отчётов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `account_report_cards` | 49 | Собирает действия и ближайшие сверки для одной страницы личной библиотеки. |
| `async def` | `miniapp_account` | 84 | Показывает аккаунт либо следующую страницу отчётов того же владельца. |
| `async def` | `miniapp_aspect_reviews_calendar` | 129 | Выдаёт календарь назначенных сверок владельца в Mini App. |
| `async def` | `miniapp_orders` | 147 | Показывает историю заказов в текущем аккаунте Telegram. |
| `async def` | `miniapp_restore_pdf` | 171 | Собирает оплаченный PDF из сохранённого текста по запросу владельца. |
| `async def` | `miniapp_resume_report` | 196 | Даёт владельцу возобновить прерванную подготовку по записанной квитанции. |
| `def` | `miniapp_practice_calendar` | 231 | Отдаёт событие на выбранный день с общим названием и подсказкой для дневника. |

## `app/api/routes/miniapp_base.py`

Авторизация Telegram, проверка прав и общие сведения о профиле.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `account_profile` | 56 | Показывает владельцу анкеты данные, достаточные для осознанного выбора. |
| `def` | `account_report` | 71 | Показывает название PDF и позволяет различить документы разных анкет. |
| `def` | `verify_init_data` | 140 | Проверяет подпись Telegram и возраст данных авторизации. |
| `async def` | `get_miniapp_bot` | 163 | Загружает активного бота по идентификатору маршрута. |
| `async def` | `get_telegram_user` | 171 | Принимает только подписанную Telegram анкету пользователя этого бота. |
| `async def` | `current_user` | 192 | Ищет пользователя только среди аккаунтов выбранного бота. |
| `async def` | `owned_miniapp_profile` | 200 | Проверяет принадлежность анкеты подписанному пользователю этого бота. |

## `app/api/routes/miniapp_catalog.py`

Витрина Mini App и общедоступный календарь событий.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `client_script` | 89 | Собирает один скрипт в исходном порядке, с общей областью видимости и строгим режимом. |
| `def` | `miniapp_asset` | 97 | Отдаёт стили и скрипт приложения из ограниченного списка. |
| `async def` | `miniapp_page` | 116 | Отдаёт окно Mini App и браузерный просмотр витрины. |
| `async def` | `miniapp_catalog` | 128 | Возвращает программу отчётов и цены, указанные в админке. |
| `def` | `miniapp_sky` | 186 | Считает снимок неба и события у горизонта для выбранного города. |
| `def` | `miniapp_moon_calendar` | 245 | Отдаёт общедоступный лунный календарь или файл точных дат выбранного месяца. |
| `def` | `miniapp_planet_stations` | 279 | Показывает развороты и переходы от момента, выбранного на вкладке «Небо». |
| `def` | `miniapp_sky_year` | 300 | Показывает глобальные события и по городу рассчитывает местные солнечные затмения. |

## `app/api/routes/miniapp_checkout.py`

Анкета, оформление покупки и скачивание PDF.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `miniapp_profile` | 42 | Сохраняет анкету через общую логику бота. |
| `async def` | `miniapp_checkout` | 98 | Подготавливает ссылку на счёт через Telegram и серверный каталог. |
| `async def` | `miniapp_download` | 142 | Отдаёт готовый PDF только его владельцу из хранилища отчётов. |

## `app/api/routes/miniapp_forms.py`

Схемы пользовательского ввода для Mini App.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BirthForm` | 18 | Ограничивает длину полей анкеты до передачи общему обработчику. |
| `class` | `MiniWeekStartForm` | 29 | Принимает версию упражнения, которую пользователь увидел перед стартом. |
| `class` | `MiniWeekNoteForm` | 35 | Ограничивает число и длину полей личной записи. |
| `class` | `MiniWeekReminderForm` | 45 | Принимает явно выбранное состояние напоминания. |
| `class` | `SolarSelectionForm` | 51 | Проверяет поля года и места в Mini App. |
| `class` | `SolarPreviewForm` | 59 | Проверяет выбранную анкету для сравнения городов. |
| `class` | `ReportSelectionForm` | 65 | Проверяет параметры персонализации до пробы или покупки. |
| `def` | `solar_selection` | 73 | Передаёт указанные год и место общему расчёту соляра. |
| `class` | `ReportTrialForm` | 80 | Требует явного выбора анкеты для бесплатной пробы. |
| `class` | `TrialSnapshotForm` | 86 | Принимает подписанный снимок упражнения. |
| `class` | `SaveTrialForm` | 91 | Принимает упражнение и необязательное наблюдение для сохранения. |
| `class` | `TrialNoteForm` | 96 | Принимает новую заметку и версию, которую открывал покупатель. |
| `class` | `TrialReviewForm` | 103 | Принимает дату, итог сверки и текущую версию пробы. |
| `class` | `TrialReminderForm` | 111 | Требует отдельного согласия для сохранённых даты и версии сверки. |
| `class` | `CheckoutForm` | 119 | Добавляет оформление PDF и согласие к параметрам покупки. |
| `class` | `MonthNoteForm` | 128 | Принимает заметку и версию, которую видел автор при открытии редактора. |
| `class` | `PersonalMonthNoteForm` | 136 | Принимает обычную месячную запись в личном дневнике. |
| `class` | `PersonalYearReflectionForm` | 142 | Принимает оба поля итога календарного года в личном дневнике. |
| `class` | `ReportMonthNoteForm` | 151 | Принимает выбранную дату сверки для оплаченного отчёта. |
| `class` | `ReportPeriodReviewForm` | 158 | Принимает вывод и следующий шаг для трёхмесячной или годовой сверки. |
| `class` | `ReportYearFollowupForm` | 167 | Принимает дату, результат и версию сверки следующего шага. |
| `class` | `ReportYearFollowupReminderForm` | 178 | Принимает явное согласие на уведомление для сохранённой версии шага. |
| `class` | `MonthReminderForm` | 186 | Принимает явное включение или отключение напоминания. |
| `class` | `DailyPracticeNoteForm` | 192 | Принимает дневной результат и версию редактируемой записи. |
| `class` | `FinanceDateNoteForm` | 199 | Передаёт текст и начало периода с выбранным упражнением. |
| `class` | `SolarReminderForm` | 205 | Передаёт согласие с часовым поясом устройства или выключает напоминания. |
| `class` | `PracticeStartForm` | 211 | Фиксирует выбранный день начала для текущего снимка плана. |
| `class` | `PracticeWeekForm` | 218 | Передаёт явное состояние недели, чтобы повтор запроса был безопасен. |
| `class` | `PracticeReminderForm` | 225 | Устанавливает напоминания для плана или явно выключает их. |
| `class` | `PracticeResultForm` | 233 | Содержимое и версия личной записи. |
| `class` | `PairCheckinDayForm` | 242 | Проверяет ключ плана, редакцию и выбранную парой дату сверки. |
| `class` | `PracticeRepeatForm` | 249 | Передаёт изменения повтора и согласие на напоминание. |
| `class` | `FinanceMeasurementForm` | 261 | Принимает числа в текстовом виде с учётом десятичной запятой. |
| `class` | `FinanceFollowupForm` | 270 | Передаёт поля сверки и версию актуальной записи недели. |
| `class` | `ChildSupportOutcomeForm` | 278 | Передаёт личный итог к конкретному шагу поддержки и дате. |
| `class` | `CheckinReminderForm` | 287 | Передаёт дату, редакцию сверки и решение о напоминании. |
| `class` | `PairCheckinReminderForm` | 295 | Отличает согласие на парную сверку от еженедельного расписания. |

## `app/api/routes/miniapp_journal.py`

Личные планы, дневные записи и наблюдения за транзитами.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `miniapp_numerology_plan` | 92 | Показывает владельцу личные годы, месяцы и практики последних семи дней. |
| `async def` | `miniapp_set_personal_month_reminder` | 144 | Включает или отключает отдельную сверку в личном Telegram владельца. |
| `async def` | `miniapp_month_plan_calendar` | 167 | Выгружает выбранную сверку или годовой план без содержимого дневника. |
| `def` | `daily_note_for_app` | 200 | Возвращает сохранённый вопрос вместе с результатом одной дневной практики. |
| `async def` | `miniapp_daily_notes` | 206 | Читает приватный архив дневных результатов, по одной странице за запрос. |
| `async def` | `miniapp_daily_notes_week` | 229 | Читает сохранённые наблюдения за неделю по местным датам анкеты. |
| `async def` | `miniapp_daily_notes_month` | 253 | Возвращает дневные наблюдения для сверки в личном месячном дневнике. |
| `async def` | `miniapp_daily_notes_export` | 271 | Выгружает владельцу результаты и сохранённые вопросы по датам. |
| `async def` | `miniapp_daily_note` | 290 | Возвращает сохранённую версию дневной записи для сверки перед редактированием. |
| `async def` | `miniapp_save_daily_note` | 306 | Сохраняет дневной результат с версией или удаляет его по явному запросу. |
| `async def` | `miniapp_birth_time_comparison` | 326 | Сравнивает вводимое время только в принадлежащей владельцу анкете. |
| `async def` | `miniapp_transits` | 359 | Возвращает аспекты за выбранный период только для анкеты владельца. |
| `async def` | `miniapp_transit_observation` | 391 | Открывает упражнение из личного Telegram на исходную минуту расчёта. |
| `def` | `journal_entry` | 415 | Возвращает наблюдение и сохранённую исходную практику для личного редактора. |
| `async def` | `miniapp_journal` | 423 | Показывает страницу записей и отдельно загружает выбранный месяц. |
| `async def` | `miniapp_journal_export` | 449 | Выгружает месяцы и отдельные итоги лет в порядке дат одной анкеты. |
| `async def` | `miniapp_save_note` | 476 | Сохраняет или удаляет заметку, проверяя версию и состояние записи владельца. |

## `app/api/routes/miniapp_practice.py`

Практика по отчётам, календарь и сверка результатов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `owned_report_practice` | 144 | Загружает доступный владельцу план и при записи защищает его от параллельных изменений. |
| `async def` | `miniapp_solar_calendar` | 155 | Отдаёт календарь готового соляра только владельцу отчёта. |
| `async def` | `miniapp_report_practice` | 174 | Открывает упражнения и сохранённые отметки из выбранного PDF. |
| `async def` | `_owned_solar_planner` | 198 | Открывает готовый годовой планер владельцу, блокируя запись при сохранении. |
| `async def` | `_owned_report_months` | 208 | Проверяет покупателя и выбранный месяц перед загрузкой или записью. |
| `async def` | `miniapp_report_months` | 224 | Показывает дневник отчёта или наблюдения выбранного месяца владельцу. |
| `async def` | `miniapp_add_report_month_plan` | 244 | Создаёт дополнительный дневник по запросу покупателя в Mini App. |
| `async def` | `_miniapp_month_journal_response` | 256 | Возвращает дневник и состояние уведомлений в приватном ответе. |
| `async def` | `miniapp_report_month_calendar` | 266 | Отдаёт владельцу календарь месячных сверок по отчёту. |
| `async def` | `miniapp_report_month_notes` | 283 | Скачивает записи по месяцам в границах покупателя Telegram. |
| `async def` | `miniapp_month_reminder` | 296 | Управляет напоминаниями только для владельца оплаченного отчёта. |
| `async def` | `miniapp_save_report_month` | 311 | Сохраняет запись месяца или вывод за период. |
| `async def` | `miniapp_solar_journal` | 346 | Показывает периоды из PDF и сохранённые владельцем ответы. |
| `async def` | `_miniapp_solar_journal_response` | 361 | Добавляет к дневнику настройки уведомлений для подписанного владельца. |
| `async def` | `miniapp_solar_reminders` | 377 | Принимает согласие на уведомления только от владельца оплаченного дневника. |
| `async def` | `miniapp_solar_notes` | 397 | Скачивает сохранённые заметки из годового дневника владельца. |
| `async def` | `miniapp_save_solar_note` | 409 | Сохраняет ответ к периоду или удаляет его при очистке записи. |
| `class` | `SolarMeasurementForm` | 426 | Принимает показатель, четыре замера и версию листа. |
| `async def` | `miniapp_save_solar_measurement` | 435 | Сохраняет числовую сверку владельца с блокировкой готового отчёта. |
| `async def` | `miniapp_current_finance` | 453 | Пересчитывает финансовые даты для владельца готового PDF. |
| `async def` | `miniapp_save_finance_date_note` | 467 | Записывает итог даты с проверкой аккаунта покупки и редакции. |
| `async def` | `miniapp_compare_finance_notes` | 494 | Сравнивает сохранённые записи одной темы для владельца отчёта. |
| `async def` | `miniapp_report_practice_calendar` | 514 | Выгружает даты и повторы в календарь владельца плана. |
| `async def` | `miniapp_report_practice_results` | 553 | Скачивает текстовые итоги только для владельца плана в Telegram. |
| `async def` | `miniapp_schedule_practice` | 565 | Сохраняет выбранную дату начала и распределяет четыре недели по календарю. |
| `async def` | `miniapp_mark_practice_week` | 583 | Отмечает или возвращает в работу одну неделю личного плана. |
| `async def` | `miniapp_practice_reminders` | 600 | Меняет согласие только из личной библиотеки владельца отчёта. |
| `async def` | `miniapp_update_practice_repeat` | 627 | Сохраняет повтор и возвращает обновлённый личный план. |
| `async def` | `miniapp_save_practice_result` | 654 | Сохраняет личный результат или удаляет выбранную запись владельца. |
| `async def` | `miniapp_save_pair_checkin_day` | 675 | Меняет дату открытой сверки владельца парного отчёта. |
| `async def` | `miniapp_save_finance_measurement` | 695 | Проверяет покупку и сохраняет один финансовый замер. |
| `async def` | `miniapp_finance_followup_reminder` | 716 | Включает или отзывает напоминание только для актуальной сверки владельца. |
| `async def` | `miniapp_save_child_support_outcome` | 732 | Сохраняет итог повтора после проверки покупки, даты и редакции. |
| `async def` | `miniapp_save_finance_followup` | 749 | Сохраняет поля финансовой сверки только у владельца оплаченного плана. |

## `app/api/routes/miniapp_reading.py`

Чтение отчёта, закладки и записи о наблюдениях.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `_owned_report_reading` | 86 | Открывает сохранённый текст владельцу при действующей покупке. |
| `def` | `_report_reading_chapters` | 102 | Привязывает закладки к заголовкам, учитывая их повторы. |
| `def` | `_report_reading_charts` | 121 | Привязывает закладки к типу сохранённой карты и номеру дома. |
| `def` | `_reading_house_keys` | 130 | Собирает доступные места для закладок и наблюдений. |
| `async def` | `_reading_bookmarks` | 135 | Выбирает закладки, которые можно открыть в сохранённом отчёте. |
| `async def` | `miniapp_reading_queue` | 144 | Показывает до трёх доступных отчётов для продолжения чтения. |
| `class` | `HouseObservationCursor` | 187 | Хранит адрес последней записи выданной страницы. |
| `class` | `ObservationSearchFields` | 194 | Принимает текст поиска по личным наблюдениям в теле запроса. |
| `class` | `HouseObservationSearch` | 201 | Поддерживает курсор ранее выпущенного поиска по домам. |
| `async def` | `miniapp_house_observations` | 208 | Открывает поиск по записям в личной библиотеке покупателя. |
| `class` | `ChartObservationCursor` | 228 | Отмечает последнюю строку общей выдачи с её настоящим видом записи. |
| `def` | `validate_key` | 236 | Проверяет длину ключа для выбранного вида записи. |
| `class` | `ChartObservationFilter` | 243 | Принимает фильтр по домам, аспектам и состоянию заметки. |
| `class` | `ChartObservationSearch` | 249 | Добавляет позицию для продолжения списка совпадений. |
| `async def` | `miniapp_chart_observations` | 256 | Ищет записи по доступным отчётам проверенного пользователя. |
| `async def` | `miniapp_export_chart_observations` | 271 | Скачивает все подходящие наблюдения, включая записи за пределами видимой страницы. |
| `async def` | `miniapp_report_reading` | 284 | Отдаёт покупателю главы уже сохранённого отчёта без повторной генерации. |
| `class` | `FirstStepFeedbackForm` | 345 | Передаёт выбранный ответ или пустое значение для его удаления. |
| `async def` | `miniapp_save_first_step_feedback` | 352 | Принимает ответ только от владельца действующего готового отчёта. |
| `async def` | `miniapp_report_positions` | 369 | Скачивает сохранённые положения из действующей покупки в Mini App. |
| `async def` | `miniapp_reading_aspect_note` | 381 | Сохраняет результат выбранного аспекта для владельца действующей покупки. |
| `class` | `ReviewReminderInput` | 410 | Выражает согласие только на указанную дату сверки. |
| `async def` | `miniapp_aspect_review_reminder` | 418 | Включает или отменяет одно напоминание о конкретной практике владельца. |
| `async def` | `miniapp_record_reading_open` | 440 | Отмечает открытие только в читалке владельца оплаченного отчёта. |
| `async def` | `miniapp_save_reading_position` | 462 | Запоминает главу, которую владелец открыл в читалке. |
| `async def` | `miniapp_reading_bookmark` | 484 | Сохраняет или удаляет выбранную закладку владельца. |
| `class` | `HouseNoteInput` | 508 | Запись наблюдения по дому карты и версия сохранённого текста. |
| `def` | `validate_review_date` | 518 | Принимает календарную дату без времени, смещения и округления. |
| `async def` | `miniapp_reading_house_note` | 531 | Сохраняет наблюдение владельца по конкретному дому и карте. |
| `async def` | `miniapp_house_review_reminder` | 559 | Включает или отменяет согласие владельца на повторную сверку. |
| `async def` | `miniapp_house_review_calendar` | 582 | Отдаёт владельцу срок незавершённой сверки и переход к записи. |

## `app/api/routes/miniapp_trials.py`

Бесплатные отчёты, сохранённые пробы и напоминания.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `miniapp_solar_preview` | 87 | Сравнивает два варианта соляра для принадлежащей пользователю анкеты до оплаты. |
| `async def` | `miniapp_report_trial` | 107 | Считает одно упражнение для выбранных анкет до выставления счёта. |
| `async def` | `saved_trial_owner` | 141 | Проверяет владельца и сериализует запись относительно анонимизации. |
| `def` | `saved_trial_query` | 150 | Ограничивает любые операции с журналом текущим владельцем. |
| `async def` | `owned_saved_trial` | 155 | Находит только запись владельца из текущего подписанного запроса. |
| `async def` | `private_trial_detail` | 166 | Добавляет состояние напоминания только в приватный ответ об открытой пробе. |
| `async def` | `miniapp_trial_worksheet` | 178 | Скачивает лист из подписанной пробы без сохранения заметки или создания заказа. |
| `async def` | `miniapp_saved_trials` | 192 | Возвращает страницу приватного журнала бесплатных проб. |
| `async def` | `miniapp_save_trial` | 217 | Сохраняет именно показанное упражнение, не затрагивая оплату. |
| `async def` | `miniapp_saved_trial` | 252 | Открывает сохранённое упражнение и заметку владельца. |
| `async def` | `miniapp_saved_trial_worksheet` | 262 | Печатает показанное ранее упражнение из журнала владельца. |
| `async def` | `miniapp_update_saved_trial` | 272 | Меняет заметку с проверкой параллельного редактирования. |
| `async def` | `miniapp_update_trial_review` | 291 | Обновляет сверку владельца отдельно от его ответов на рабочем листе. |
| `async def` | `miniapp_trial_reminder` | 316 | Меняет согласие на Telegram-напоминание для открытой версии сверки. |
| `async def` | `miniapp_trial_review_calendar` | 337 | Выдаёт событие незавершённой сверки со ссылкой в личный Telegram. |
| `async def` | `miniapp_trial_reviews_calendar` | 355 | Выдаёт один приватный календарь открытых сверок проб. |
| `async def` | `miniapp_delete_saved_trial` | 369 | Удаляет только открытую версию пробы и личную запись вместе с ней. |
| `async def` | `miniapp_saved_mini_report` | 383 | Возвращает готовый мини-разбор без повторной генерации и создания заказа. |
| `async def` | `miniapp_mini_chart` | 401 | Отдаёт отфильтрованную карту из готового мини-разбора его владельцу. |
| `async def` | `owned_mini_practice` | 419 | Проверяет владельца перед чтением, скачиванием и записью недельной пробы. |
| `async def` | `miniapp_mini_practice` | 430 | Открывает упражнение и сохранённые ответы только их владельцу. |
| `async def` | `miniapp_start_mini_practice` | 441 | Начинает неделю один раз по местной дате анкеты. |
| `async def` | `miniapp_save_mini_practice` | 457 | Сохраняет черновик или итог с проверкой версии записи. |
| `async def` | `miniapp_repeat_mini_practice` | 475 | Сохраняет ответы прежней попытки перед началом новой. |
| `async def` | `miniapp_mini_practice_history` | 491 | Показывает владельцу даты и ответы из завершённых попыток. |
| `async def` | `miniapp_mini_practice_reminder` | 502 | Меняет только согласие владельца на одно напоминание. |
| `async def` | `miniapp_mini_practice_calendar` | 518 | Отдаёт владельцу одну дату сверки в формате календаря. |

## `app/api/routes/mock_payments.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `ensure_mock_payment_routes_enabled` | 16 | — |
| `async def` | `mock_payment_page` | 25 | — |
| `async def` | `mock_payment_pay` | 62 | — |
| `async def` | `mock_payment_pay_get` | 97 | — |

## `app/api/routes/orders.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `list_orders` | 23 | — |
| `async def` | `create_order` | 33 | — |

## `app/api/routes/payments.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `list_payments` | 20 | — |
| `async def` | `create_payment_for_order` | 31 | — |
| `async def` | `mock_succeed` | 48 | — |

## `app/api/routes/products.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `list_products` | 16 | — |
| `async def` | `create_product` | 22 | — |

## `app/api/routes/reports.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `list_reports` | 23 | — |
| `async def` | `get_report` | 29 | — |
| `async def` | `render_report_pdf` | 38 | — |
| `async def` | `generate_report_for_order` | 81 | — |
| `async def` | `resend_report` | 89 | — |

## `app/api/routes/telegram.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `telegram_webhook_with_header_secret` | 19 | — |
| `async def` | `telegram_webhook_with_path_secret` | 33 | — |
| `async def` | `_handle_update` | 46 | — |

## `app/api/routes/users.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `list_users` | 15 | — |

## `app/api/routes/web_shop.py`

Веб-витрина. Сохраняет порядок регистрации обработчиков и общие точки импорта.

## `app/api/routes/web_shop_base.py`

Настройки витрины, проверка браузерной сессии и доступ к заказам.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `WebOrderForm` | 103 | Ограничивает поля заказа до проверки анкеты и цены. |
| `async def` | `shop_bot` | 130 | Разрешает доступ к включённой витрине активного проекта. |
| `def` | `_secure_shop` | 139 | Выбирает защищённое имя cookie и режим HTTPS по настройкам сайта. |
| `def` | `_token` | 144 | Читает только cookie ожидаемого формата. |
| `def` | `_csrf` | 150 | Привязывает подтверждение формы к браузеру и магазину. |
| `def` | `_require_form` | 155 | Проверяет, что действие отправлено покупателем с открытой витрины. |
| `def` | `_render` | 163 | Показывает приватную страницу и сохраняет сессию браузера. |
| `async def` | `_shop_product` | 190 | Загружает продаваемый отчёт и цену из серверного каталога. |
| `async def` | `_browser_trial` | 200 | Открывает сохранённую пробу в сессии её владельца. |
| `async def` | `_get_order` | 212 | Показывает заказ только браузеру, в котором его оформили. |
| `def` | `_order_path` | 226 | Формирует постоянный адрес заказа без секретов сессии. |
| `def` | `_rubles` | 231 | Форматирует точную цену в рублях для карточки и заказа. |
| `def` | `_practice_day` | 239 | Показывает календарное число в привычном формате сайта. |
| `def` | `_paid_report` | 247 | Применяет одну проверку готовности к PDF и его плану. |
| `def` | `_paid_report_months` | 256 | Открывает сохранённый дневник покупателю с подтверждённой оплатой. |
| `async def` | `_shop_practice_queue` | 263 | Собирает ближайшие сверки упражнений, календарей и дневников покупателя. |
| `def` | `_comparison_pair` | 278 | Выбирает два разных отчёта из доступных на этой витрине. |

## `app/api/routes/web_shop_calendar.py`

Календарь отчёта, итоги месяца и дневник соляра в веб-витрине.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `_web_report_months` | 67 | Проверяет сессию покупки и принадлежность месяца сохранённому отчёту. |
| `async def` | `shop_add_report_month_plan` | 84 | Создаёт план только в сессии покупателя с подтверждённой оплатой. |
| `async def` | `shop_report_months` | 101 | Открывает вопросы и записи по месяцам в браузере покупки. |
| `async def` | `shop_save_report_year_followup` | 124 | Записывает дату или результат сверки в личном веб-заказе. |
| `async def` | `shop_report_month_calendar` | 153 | Отдаёт календарь общих сверок в браузере покупки. |
| `async def` | `shop_report_month_notes` | 170 | Скачивает записи по сессии браузера, где сделан заказ. |
| `async def` | `shop_save_report_month` | 182 | Сохраняет запись или подставляет прежний шаг либо наблюдение в редактор. |
| `async def` | `_web_solar_planner` | 283 | Проверяет сессию покупателя и наличие оплаченного годового планера. |
| `async def` | `shop_solar_journal` | 298 | Открывает годовой дневник в браузере покупки. |
| `async def` | `shop_solar_notes` | 319 | Скачивает записи по сессии браузера покупки. |
| `async def` | `shop_save_solar_note` | 330 | Сохраняет запись, подставляет прошлый вывод или сравнивает периоды. |
| `async def` | `shop_save_solar_measurement` | 392 | Сохраняет лист в браузере покупки и оставляет черновик при ошибке. |

## `app/api/routes/web_shop_catalog.py`

Каталог, создание заказа и сохранение проб в браузере.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `shop_catalog` | 100 | Отдаёт независимую витрину и предыдущие заказы покупателя. |
| `async def` | `shop_aspect_reviews_calendar` | 123 | Выдаёт назначенные сверки только браузеру, в котором оформлены покупки. |
| `async def` | `shop_product` | 142 | Показывает состав отчёта, анкету и доступные способы оплаты. |
| `async def` | `_preview_birth_profile` | 169 | Приводит анкету к расчётным полям без записи и указывает, что исправить в форме. |
| `def` | `_apply_birth_field_choice` | 181 | Применяет уточнение к форме, оставляя пользователю решение о покупке. |
| `def` | `_split_web_birth_fields` | 198 | Сохраняет распознанные данные нужной анкеты перед показом уточнений. |
| `async def` | `shop_create_order` | 219 | Проверяет анкету и фиксирует сумму, способ оплаты и режим заказа. |
| `async def` | `shop_trial_worksheet` | 396 | Скачивает показанный рабочий лист в браузере владельца пробы. |
| `async def` | `shop_trials` | 416 | Показывает историю бесплатных проб текущего браузера. |
| `async def` | `shop_trial_calendar` | 434 | Отдаёт приватный файл назначенных дат открытых проб покупателя. |
| `async def` | `_render_browser_trial` | 449 | Возвращает запись и ссылку на покупку, если программа доступна. |
| `async def` | `_trial_return_navigation` | 467 | Разрешает возврат к оплаченной неделе только владельцу исходной пробы. |
| `async def` | `shop_trial` | 490 | Открывает сохранённую карточку и заметки автора. |
| `async def` | `shop_update_trial` | 502 | Сохраняет наблюдение и сверку с проверкой версии исходной записи. |
| `async def` | `shop_single_trial_calendar` | 553 | Выгружает одну незавершённую сверку в браузере, сохранившем пробу. |
| `async def` | `shop_saved_trial_pdf` | 569 | Печатает исходный рабочий лист сохранённой пробы. |

## `app/api/routes/web_shop_orders.py`

Открытие заказа, заметки, оплата и выдача материалов покупателю.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `shop_order` | 91 | Показывает фактический статус платежа и доступность PDF. |
| `def` | `_paid_report_action` | 100 | Подбирает действие для оплаченного заказа с незавершённым отчётом. |
| `async def` | `_render_order` | 114 | Повторно показывает доступные действия после обновления заказа. |
| `async def` | `shop_save_first_step_feedback` | 185 | Обновляет ответ с подтверждением сессии покупателя и блокировкой заказа. |
| `async def` | `shop_export_chart_observations` | 209 | Скачивает наблюдения из оплаченного заказа в браузере его владельца. |
| `async def` | `shop_save_aspect_note` | 221 | Сохраняет практику из авторизованной страницы заказа с JavaScript или без него. |
| `async def` | `shop_pay` | 265 | Открывает счёт с сохранённой ценой и способом оплаты. |
| `async def` | `shop_confirm` | 297 | Сверяет реальный платёж с провайдером или подтверждает локальную имитацию. |
| `async def` | `shop_download` | 352 | Выдаёт PDF только покупателю после подтверждённой оплаты. |
| `async def` | `shop_report_positions` | 366 | Скачивает сохранённые положения по сессии покупателя на сайте. |
| `async def` | `shop_solar_calendar` | 379 | Скачивает календарь по сессии покупателя оплаченного соляра. |

## `app/api/routes/web_shop_practice.py`

Практические задания и сохранение наблюдений на веб-витрине.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `_get_web_practice` | 80 | Загружает план оплаченного заказа и при записи блокирует владельца и отчёт. |
| `async def` | `_web_practice_with_trials` | 98 | Добавляет к плану записи из совместимых проб покупателя. |
| `async def` | `shop_practice` | 121 | Открывает план и сохранённые отметки покупателя. |
| `async def` | `shop_order_reviews` | 177 | Открывает сверки одной покупки в браузере её владельца. |
| `async def` | `shop_save_finance_date_note` | 188 | Сохраняет итог даты и оставляет черновик покупателя при конфликте. |
| `async def` | `shop_practice_calendar` | 225 | Выгружает даты и повторы в календарь покупателя. |
| `async def` | `shop_practice_results` | 263 | Скачивает текстовые итоги по сессии покупателя оплаченного отчёта. |
| `async def` | `_save_web_practice` | 273 | Сохраняет выбранную дату или одну отметку с проверкой версии плана. |
| `async def` | `shop_schedule_practice` | 305 | Записывает дату начала четырёх недель с веб-страницы. |
| `async def` | `shop_mark_practice_week` | 315 | Отмечает неделю из формы браузера покупателя. |
| `async def` | `shop_update_practice_repeat` | 328 | Записывает повтор из формы покупателя и сохраняет черновик при конфликте. |
| `async def` | `shop_save_practice_result` | 359 | Принимает результат из формы и сохраняет черновик при конфликте. |
| `async def` | `shop_save_finance_measurement` | 452 | Обновляет замер с проверкой сессии покупки, CSRF и редакции. |
| `async def` | `shop_save_pair_checkin_day` | 515 | Меняет дату из формы сверки веб-заказа. |
| `async def` | `shop_save_child_support_outcome` | 541 | Сохраняет итог и показывает обе записи владельцу при конфликте. |
| `async def` | `shop_save_finance_followup` | 568 | Сохраняет сверку и оставляет поля в форме при конфликте или ошибке. |

## `app/api/routes/webhooks.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `payment_webhook_without_bot` | 26 | — |
| `async def` | `payment_webhook` | 36 | — |
| `async def` | `telegram_stars_webhook` | 43 | — |
| `async def` | `_handle_payment_webhook` | 52 | — |
| `async def` | `_request_payload` | 117 | — |
| `def` | `_infer_bot_id` | 136 | — |
| `def` | `_int_or_none` | 160 | — |

## `app/api/trial_worksheet.py`

Выдаёт приватные листы бесплатных проб через общую очередь PDF.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `trial_pdf_response` | 15 | Освобождает подключение перед печатью и ограничивает параллельные пробы. |

## `app/bot/__init__.py`

## `app/bot/customer_help.py`

Короткие ответы покупателю без внутренних инструкций из общего каталога.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `customer_help` | 9 | Распознаёт вопросы о заказах, конфиденциальности, оплате и вводе данных. |
| `def` | `public_catalog_answer` | 150 | Пропускает только тематические справки, исключая служебные сценарии и отладочные тексты. |

## `app/bot/handlers/__init__.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_root_router` | 29 | — |
| `def` | `setup_routers` | 55 | — |
| `def` | `setup_handlers` | 60 | — |

## `app/bot/handlers/common.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `is_shared_chat` | 25 | Определяет чат, в котором ответы могут видеть другие участники. |
| `def` | `private_chat_telegram_id` | 30 | Читает ID покупателя из личного чата, в том числе при нажатии кнопки бота. |
| `def` | `birth_profile_label` | 36 | Различает анкеты по имени, дате, времени и месту рождения. |
| `def` | `is_profile_reply` | 49 | Оставляет глобальные команды и кнопки меню их обработчикам. |
| `async def` | `get_bot` | 57 | — |
| `async def` | `ensure_telegram_user` | 65 | — |
| `async def` | `active_telegram_user` | 78 | Читает владельца личного дневника и защищает запись от одновременной анонимизации. |
| `def` | `product_menu_intro` | 88 | — |

## `app/bot/handlers/finance_reviews.py`

Открывает даты из финансового PDF и сохраняет наблюдения в недельном плане.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_finance_topic_key` | 80 | Даёт короткий стабильный адрес темы без её текста в кнопке. |
| `def` | `_finance_note_view_callback` | 85 | Открывает итог в исходном периоде его записи. |
| `def` | `_finance_aspect_button` | 92 | Открывает только сверку координат для выбранной финансовой даты. |
| `async def` | `_show_finance` | 100 | Показывает даты отчёта либо вопрос, измерение и действия выбранного дня. |
| `async def` | `_show_current_finance` | 158 | Показывает новые даты, вопросы и возврат к исходному плану. |
| `async def` | `send_chat_current_finance` | 234 | Открывает упражнение из закрытого календарного файла покупателя. |
| `async def` | `send_chat_finance_reviews` | 255 | Проверяет покупателя при переходе из PDF или календаря. |
| `async def` | `_start_finance_result` | 276 | Готовит дополнение к недельному итогу с проверкой оставшегося места. |
| `async def` | `finance_review_button` | 302 | Повторно проверяет доступ перед просмотром, скачиванием или началом записи. |
| `async def` | `finance_date_note_button` | 364 | Открывает ввод результата к рассчитанному упражнению покупателя. |
| `async def` | `save_chat_finance_date_note` | 407 | Сохраняет итог после повторной проверки покупки и исходной редакции. |
| `async def` | `finance_note_compare_button` | 441 | Показывает последние два итога темы владельцу оплаченного отчёта. |
| `def` | `build_router` | 476 | Подключает кнопки финансовых дат из личного плана. |

## `app/bot/handlers/mini_practice.py`

Открывает упражнение из мини-разбора и сверку на седьмой день в личном чате.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MiniPracticeStates` | 54 | Запоминает поле и версию, которую пользователь собирается изменить. |
| `def` | `mini_practice_button` | 60 | Открывает недельное упражнение из готового мини-разбора. |
| `def` | `_saved_timings` | 65 | Показывает внесённые минуты, в том числе ноль, и готовую разницу. |
| `async def` | `_owned` | 73 | Проверяет владельца по Telegram и загружает его упражнение. |
| `async def` | `_show` | 79 | Показывает даты и ответы, которые видны только владельцу в личном чате. |
| `async def` | `_show_archived` | 122 | Показывает одну прошлую попытку с переходом к соседним датам. |
| `async def` | `_choices` | 146 | Показывает только анкеты владельца с готовым мини-разбором. |
| `async def` | `mini_week` | 171 | Открывает сохранённые мини-разборы по команде /week. |
| `async def` | `linked_mini_week` | 181 | Открывает неделю из календарного события после проверки владельца. |
| `async def` | `mini_week_action` | 202 | Открывает упражнение, начинает неделю или готовит одно поле для ответа. |
| `async def` | `write_mini_week` | 291 | Сохраняет одно поле и защищает от перезаписи ответа из другого окна. |
| `def` | `build_router` | 327 | Регистрирует пробную неделю, варианты анкеты и ввод личной записи. |

## `app/bot/handlers/my_reports.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `send_linked_chart_practice` | 64 | Открывает аспект или наблюдение после проверки владельца и сохранённой карты. |
| `async def` | `send_linked_report_plan` | 100 | Проверяет владельца отчёта перед переходом к плану или дневнику. |
| `async def` | `send_my_reports` | 172 | — |
| `async def` | `my_reports` | 233 | — |
| `async def` | `my_reports_callback` | 238 | — |
| `async def` | `resend_report` | 244 | — |
| `def` | `build_router` | 284 | — |

## `app/bot/handlers/payments.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ProfileCheckoutStates` | 67 | Хранит выбор анкеты для текущего заказа. |
| `class` | `SolarCheckoutStates` | 73 | Собирает год и город перед выставлением счёта за соляр. |
| `class` | `PurchaseTermsStates` | 81 | Ожидает согласия покупателя с условиями перед выставлением счёта Stars. |
| `class` | `ReportFocusCheckoutStates` | 87 | Ожидает выбор задачи или ситуации перед выставлением счёта. |
| `async def` | `create_payment` | 93 | — |
| `async def` | `_show_purchase_terms` | 136 | Открывает условия и выдаёт одноразовую кнопку согласия в контексте заказа. |
| `async def` | `confirm_purchase_terms` | 160 | Проверяет редакцию условий и продолжает оформление для того же покупателя. |
| `async def` | `expired_purchase_terms` | 205 | Закрывает устаревшее подтверждение условий без создания заказа. |
| `async def` | `_trial_checkout_profiles` | 210 | Проверяет обе анкеты пробы в границах текущего аккаунта. |
| `async def` | `_show_trial_profile_confirmation` | 228 | Предлагает явно продолжить с анкетами пробы до создания заказа. |
| `async def` | `create_trial_payment` | 262 | Возвращает из пробы к выбору оплаты с сохранением обеих анкет. |
| `async def` | `create_saved_finance_payment` | 294 | Передаёт сохранённую пробу в обычное оформление после проверки владельца. |
| `async def` | `_choose_checkout_profile` | 314 | Передаёт выбранный отчёт и согласие в подбор анкеты. |
| `async def` | `_show_profile_choices` | 337 | Выводит постраничный список подходящих для отчёта анкет. |
| `async def` | `select_report_profile` | 375 | Проверяет выбор анкеты для открытого заказа и начинает его оформление. |
| `async def` | `expired_report_profile` | 457 | Закрывает старую кнопку выбора анкеты без создания заказа. |
| `async def` | `_start_report_checkout` | 462 | Привязывает анкету к настройкам соляра или сразу открывает счёт. |
| `async def` | `expired_report_focus` | 547 | Закрывает устаревший или неподходящий выбор задачи отчёта. |
| `async def` | `select_report_focus` | 552 | Фиксирует выбор упражнения и открывает счёт по сохранённой анкете. |
| `async def` | `_publish_checkout` | 589 | Создаёт и показывает счёт с зафиксированной анкетой и настройками. |
| `async def` | `_request_solar_city` | 672 | Просит указать место, в котором пользователь планирует встретить соляр. |
| `async def` | `solar_year_entry` | 684 | Принимает введённый вручную год цикла. |
| `async def` | `solar_year_default` | 704 | Переходит к выбору города для ближайшего цикла. |
| `async def` | `_finish_solar_checkout` | 710 | Разрешает одноимённые города и передаёт проверенный выбор в кассу. |
| `async def` | `expired_solar_preview` | 769 | Подсказывает, как открыть действующий выбор города. |
| `async def` | `solar_preview_choice` | 774 | Открывает счёт для просмотренного города или возвращает к выбору города. |
| `async def` | `solar_city_entry` | 792 | Принимает текстовое название города соляра. |
| `async def` | `solar_city_choice` | 801 | Принимает город рождения или один из последних предложенных вариантов. |
| `async def` | `send_linked_order_payment` | 818 | Открывает в личном чате сохранённый счёт без нового заказа или платежа. |
| `async def` | `mock_payment_paid` | 847 | — |
| `async def` | `stars_pre_checkout` | 926 | Подтверждает сумму и владельца до списания звёзд. |
| `async def` | `stars_success` | 941 | Обрабатывает квитанцию от Telegram и выдаёт PDF при первом подтверждении. |
| `async def` | `stars_refunded` | 992 | Сверяет уведомление о возврате в уже связанном личном чате. |
| `def` | `build_router` | 1008 | — |

## `app/bot/handlers/personal_day.py`

Показывает числа и наблюдения личного дня прямо в Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DayChoice` | 30 | Открывает анкету, календарный день или редактор этой записи. |
| `class` | `DayWeekChoice` | 39 | Открывает понедельник и воскресенье вокруг выбранной местной даты. |
| `class` | `PersonalDayStates` | 46 | Запоминает дату и версию записи перед вводом наблюдения. |
| `async def` | `_show_day` | 52 | Показывает исходный вопрос и сохранённое наблюдение владельца. |
| `def` | `_week_preview` | 107 | Оставляет короткий фрагмент для сообщения со всеми днями недели. |
| `async def` | `_show_day_week` | 113 | Показывает сохранённые вопросы с переходами к отдельным дням. |
| `async def` | `personal_day_week_action` | 153 | Проверяет владельца и открывает указанную календарную неделю. |
| `async def` | `_show_profiles` | 179 | Открывает единственную анкету или показывает страницу списка. |
| `async def` | `open_personal_day` | 206 | Открывает практику для личного аккаунта. |
| `async def` | `personal_day_action` | 219 | Проверяет право открыть дату и запоминает версию при редактировании. |
| `async def` | `save_chat_personal_day` | 265 | Сохраняет наблюдение или показывает конфликт с другой версией. |
| `def` | `build_router` | 292 | Регистрирует практику и дневную запись. |

## `app/bot/handlers/personal_month.py`

Открывает личную нумерологическую практику и дневник в Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PersonalMonthStates` | 66 | Сохраняет месяц, анкету и версию до получения текста заметки. |
| `def` | `is_personal_month_question` | 73 | Открывает практику по вопросу из чата, когда пользователь завершил ввод. |
| `async def` | `_close_journal_editor` | 78 | Завершает прежний ввод при переходе к другому месяцу или анкете. |
| `def` | `_neighbor_period` | 85 | Сдвигает календарный месяц, в том числе через границу года. |
| `def` | `_month_reference_body` | 92 | Подписывает прошлый итог исходным заданием, когда оно сохранено. |
| `def` | `_transit_summary` | 100 | Подписывает даты аспектов в часовом поясе анкеты. |
| `async def` | `_show_month` | 117 | Показывает формулу, вопрос и действия календарного месяца. |
| `async def` | `_show_personal_year` | 187 | Показывает тему года и ведёт в личный дневник исходной анкеты. |
| `async def` | `_show_year_month_comparison` | 253 | Выбирает месяцы или показывает два наблюдения перед годовым итогом. |
| `async def` | `_show_profiles` | 308 | Подбирает личную анкету или показывает страницу сохранённых анкет. |
| `async def` | `open_personal_month` | 336 | Открывает личный месяц из меню, команды /month или обычного вопроса. |
| `async def` | `send_personal_month` | 347 | Открывает месяц из календаря после проверки личного чата и анкеты. |
| `async def` | `_show_month_days` | 364 | Показывает даты или одну исходную запись, не меняя месячный итог. |
| `async def` | `_use_month_day` | 397 | Показывает черновик или добавляет выбранное наблюдение после проверки редакций. |
| `async def` | `personal_month_action` | 433 | Проверяет владельца при переходе, просмотре и начале записи. |
| `async def` | `save_chat_personal_month` | 580 | Сохраняет итог в том же дневнике, который открывает Mini App. |
| `def` | `build_router` | 628 | Регистрирует доступ к личному месяцу и запись наблюдения. |

## `app/bot/handlers/practice_exercises.py`

Задаёт вопросы листа по одному и сохраняет ответы в итог недели.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_append_checkin_reminder` | 99 | Показывает согласие и часы отправки рядом с сохранённой датой. |
| `def` | `_active_exercise` | 117 | Находит лист для текущих сохранённых условий. |
| `async def` | `_trial_exercise_answers` | 125 | Читает поля подходящей пробы для того же листа оплаченного отчёта. |
| `async def` | `_show_exercise` | 146 | Показывает инструкцию из PDF и состояние сохранённых ответов. |
| `async def` | `send_chat_exercise` | 285 | Открывает лист из ссылки PDF после проверки покупателя. |
| `async def` | `checkin_reminder_button` | 300 | Меняет согласие только у владельца текущей редакции сверки. |
| `def` | `_answer_limit` | 330 | Учитывает место, занятое прежним итогом, подписями и другими ответами. |
| `async def` | `_show_draft` | 341 | Показывает один вопрос или защищённый предварительный просмотр перед сохранением. |
| `async def` | `_advance_answer` | 372 | Меняет ответ и переходит к следующему полю или предпросмотру. |
| `async def` | `practice_exercise_button` | 386 | Проверяет оплату и версию черновика перед каждым действием. |
| `async def` | `answer_practice_exercise` | 565 | Принимает ответ для текущего вопроса в приватном черновике. |
| `async def` | `answer_pair_checkin_day` | 585 | Принимает полную дату и сохраняет её под блокировкой оплаченного отчёта. |
| `def` | `build_router` | 619 | Подключает вопросы, предпросмотр и сохранение ответов в четырёхнедельном плане. |

## `app/bot/handlers/practice_queue.py`

Показывает ближайшие сверки отчётов и проб в личном Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_review_destination` | 41 | Связывает карточку с нужной неделей, датой или периодом отчёта. |
| `def` | `practice_review_card` | 74 | Описывает ближайшее действие и открывает ту же форму во всех меню Telegram. |
| `async def` | `_send_queue` | 98 | Заново собирает страницу по текущим заказам и записям владельца. |
| `async def` | `show_practice_queue` | 149 | Показывает первую страницу по команде или кнопке меню. |
| `async def` | `aspect_calendar_button` | 157 | Выдаёт текущие даты по запросу владельца в личном чате. |
| `async def` | `practice_queue_button` | 173 | Обновляет очередь или переключает страницу в личном чате. |
| `async def` | `trial_calendar_button` | 191 | Выгружает актуальные даты проб в личном чате владельца. |
| `def` | `build_router` | 210 | Подключает очередь сверок к меню и карточкам отчётов. |

## `app/bot/handlers/practice_review.py`

Показывает итоги купленного плана и помогает назначить повтор упражнения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_excerpt` | 41 | Оставляет место для полных записей в одном сообщении Telegram. |
| `async def` | `_show_review` | 46 | Показывает записи рядом с упражнениями и вопросом для сравнения. |
| `async def` | `_show_repeat_review` | 109 | Показывает исходный итог рядом с упражнением, назначенным на повтор. |
| `async def` | `_show_repeat_history` | 145 | Показывает две сохранённые попытки и даёт перейти к соседним повторам. |
| `async def` | `send_linked_practice_repeat` | 165 | Открывает точный повтор из календаря после проверки личного заказа. |
| `async def` | `review_button` | 192 | Открывает итоги, выгружает архив или начинает выбор даты повтора. |
| `async def` | `save_repeat_date` | 313 | Сохраняет повтор и выдаёт отдельное календарное событие. |
| `async def` | `save_repeat_result` | 359 | Сохраняет результат повторной попытки отдельно от первой записи. |
| `async def` | `repeat_reminder_button` | 389 | Включает или отзывает напоминание из личного чата по редакции повтора. |
| `def` | `build_router` | 421 | Подключает итоги, сравнение и выбор даты повтора. |

## `app/bot/handlers/practice_schedule.py`

Настраивает расписание и добровольные напоминания в личном Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_saved_start` | 39 | Читает дату только для текущей версии упражнений. |
| `async def` | `practice_zone` | 44 | Использует выбранный ранее пояс либо пояс анкеты заказа. |
| `async def` | `_show_schedule` | 64 | Показывает даты сверок и настройки только этого плана. |
| `async def` | `schedule_button` | 104 | Открывает расписание или применяет явное действие владельца. |
| `async def` | `save_chat_practice_date` | 174 | Сохраняет введённую дату с проверкой версии и прежнего расписания. |
| `def` | `build_router` | 212 | Подключает расписание, экспорт и ввод даты в Telegram. |

## `app/bot/handlers/profile.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `answer_birth_input_help` | 44 | Показывает подсказку к формату, оставляя текущий шаг анкеты открытым. |
| `async def` | `start_profile_collection` | 62 | — |
| `async def` | `birth_name` | 80 | — |
| `async def` | `birth_date` | 103 | — |
| `async def` | `_accept_birth_date` | 123 | Сохраняет дату и продолжает анкету с учётом вставленного времени. |
| `async def` | `birth_time` | 150 | — |
| `async def` | `_accept_birth_time` | 164 | Показывает следующий шаг и при необходимости повторяет проверку места. |
| `async def` | `_ask_birth_input_choice` | 202 | Предлагает только варианты, проверенные парсером для текущего шага. |
| `async def` | `_birth_input_keyboard` | 218 | Создаёт кнопки, привязанные к текущему шагу анкеты. |
| `async def` | `birth_input_selected` | 231 | Применяет актуальное уточнение к той же анкете в личном чате. |
| `async def` | `birth_city` | 255 | — |
| `async def` | `birth_city_selected` | 274 | Продолжает анкету с городом, выбранным среди предложенных для неё вариантов. |
| `async def` | `birth_offset_selected` | 289 | Продолжает анкету после выбора смещения или перехода к исправлению времени. |
| `async def` | `expired_birth_offset` | 316 | Закрывает устаревшую кнопку уточнения времени. |
| `async def` | `_complete_birth_profile` | 321 | Сохраняет проверенную анкету и показывает бесплатный отчёт или выбор города. |
| `async def` | `cancel_profile` | 425 | Возвращает в меню и прекращает сбор незавершённой анкеты. |
| `def` | `build_router` | 431 | — |

## `app/bot/handlers/report_months.py`

Открывает месячные упражнения и принимает записи в личном чате Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportMonthStates` | 54 | Запоминает выбранный месяц до ввода шага или наблюдения. |
| `async def` | `_owned_months` | 61 | Проверяет плательщика и доступность расчёта перед открытием или изменением. |
| `def` | `_selected_month` | 76 | Выбирает заданный период или ближайший месяц по сохранённому календарю. |
| `async def` | `_show_month` | 85 | Показывает упражнение, переходы и переключатель уведомлений в чате. |
| `async def` | `send_chat_report_month` | 188 | Открывает упражнение после проверки личного чата и оплаты отчёта. |
| `async def` | `_show_month_template` | 222 | Показывает сохранённое упражнение и предлагает заполнить свободное поле шага. |
| `async def` | `_show_finance_reference` | 257 | Показывает владельцу цифры недельной практики и выбранный следующий шаг. |
| `async def` | `_show_pair_reference` | 283 | Показывает общий следующий шаг и даёт сохранить его в выбранном месяце. |
| `async def` | `_show_child_reference` | 304 | Показывает результат взрослому и предлагает сохранить выбранное продолжение. |
| `async def` | `_show_career_reference` | 325 | Предлагает сохранить шаг и исходную дату карьерной сверки. |
| `def` | `_review_preview` | 347 | Умещает заметку в сводку Telegram; полная запись доступна по кнопке месяца. |
| `async def` | `_show_three_month_review` | 353 | Показывает защищённую сверку, учитывая месяц, из которого к ней пришли. |
| `async def` | `_show_quarter_example` | 426 | Показывает вымышленный пример и возвращает к той же сверке. |
| `async def` | `_show_year_review` | 444 | Показывает годовой итог и переходы к исходным заметкам того же отчёта. |
| `async def` | `_show_year_history` | 484 | Даёт переходы к исходным периодам, в которых есть сохранённые итоги или выводы. |
| `async def` | `_show_year_followup` | 502 | Показывает дату и результат назначенной сверки в личном чате. |
| `async def` | `_show_month_comparison` | 538 | Показывает два итога или предлагает выбрать месяцы из того же отчёта. |
| `async def` | `_show_daily_observations` | 618 | Открывает даты или один исходный вопрос с разрешённым действием. |
| `async def` | `report_month_action` | 653 | Обрабатывает навигацию, подписку и начало записи из личной кнопки. |
| `async def` | `save_chat_report_month` | 1052 | Записывает шаг или наблюдение с той же версией, что проверяют Mini App и веб. |
| `async def` | `save_chat_report_review` | 1101 | Записывает одно поле сверки с проверкой покупки и версии. |
| `def` | `build_router` | 1152 | Подключает кнопки уведомлений и сообщения с наблюдениями. |

## `app/bot/handlers/report_practice.py`

Ведёт четырёхнедельный план купленного PDF в личном Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportPracticeStates` | 65 | Хранит черновик результата, даты начала или даты повтора. |
| `async def` | `clear_practice_input` | 77 | Закрывает редактор плана при переходе к другой карточке. |
| `async def` | `load_chat_practice` | 87 | Проверяет покупателя и при записи блокирует план от параллельного изменения. |
| `async def` | `_show_week` | 95 | Показывает упражнение, срок сверки и кнопки работы с неделей. |
| `async def` | `send_chat_practice` | 173 | Открывает план из PDF или календаря с проверкой покупателя. |
| `async def` | `practice_button` | 187 | Проверяет доступ, версию и действие выбранной кнопки. |
| `async def` | `save_chat_practice_result` | 314 | Записывает результат в тот же план, который открывает Mini App. |
| `async def` | `report_first_step_button` | 362 | Открывает подсказку и записывает выбор только в личном чате покупателя. |
| `def` | `build_router` | 403 | Подключает недельные кнопки и личные записи в чате. |

## `app/bot/handlers/report_trials.py`

Открывает бесплатные персональные пробы платных программ в личном чате.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TrialChoice` | 48 | Маршрут к списку или одной пробе. Каждый запрос заново проверяет владельца анкеты. |
| `def` | `unpack` | 59 | Принимает также ранее отправленные кнопки без задачи. |
| `def` | `button` | 65 | Упаковывает выбранное действие для кнопки Telegram. |
| `class` | `SaveFinanceTrialChoice` | 70 | Связывает кнопку сохранения с открытой финансовой пробой. |
| `class` | `ReadFinanceTrialChoice` | 75 | Открывает сохранённую пробу по идентификатору записи. |
| `class` | `FinanceTrialMeasureChoice` | 80 | Начинает ввод замеров для выбранной финансовой пробы. |
| `class` | `EditFinanceTrialMeasureChoice` | 85 | Передаёт действие и номер поля текущего черновика замеров. |
| `class` | `FinanceTrialMeasurementStates` | 92 | Хранит состояние пошагового редактирования замеров в Telegram. |
| `def` | `trial_menu_button` | 97 | Открывает общий список проб из каталога или карточки. |
| `async def` | `_trial_catalog` | 102 | Оставляет программы, доступные в текущем каталоге этого бота. |
| `async def` | `get_trial_product` | 108 | Проверяет, что программа активна в каталоге этого бота и допускает пробу. |
| `async def` | `eligible_trial_profiles` | 115 | Оставляет анкеты владельца, подходящие для выбранной программы. |
| `async def` | `send_trial_menu` | 123 | Предлагает выбрать программу для одного упражнения на своей анкете. |
| `async def` | `open_trial_menu` | 145 | Открывает список по кнопке без показа личных данных в группе. |
| `async def` | `show_trial_profiles` | 152 | Показывает страницу подходящих анкет и защищает её от пересылки. |
| `def` | `_trial_focus_line` | 192 | Добавляет выбранную тему к заголовку соответствующей пробы. |
| `async def` | `start_trial_profile_collection` | 200 | Открывает анкету и запоминает настройки бесплатной пробы. |
| `async def` | `_send_trial` | 213 | Считает одну практику и предлагает путь к примеру или к заказу. |
| `async def` | `send_trial_on_new_profile` | 283 | Возобновляет ту же пробу после заполнения анкеты и сверяет доступность заново. |
| `async def` | `select_trial` | 307 | Открывает пробу по анкете этого аккаунта без изменения её или создания заказа. |
| `async def` | `unavailable_trial` | 368 | Закрывает недействительную кнопку без раскрытия анкеты. |
| `async def` | `_show_saved_finance_trial` | 373 | Показывает исходное упражнение и переход к заказу или замерам. |
| `async def` | `save_finance_trial` | 400 | Сохраняет ровно ту пробу, которую показал бот, без создания заказа. |
| `async def` | `read_saved_finance_trial` | 434 | Открывает сохранённую финансовую запись только в личном чате владельца. |
| `async def` | `_show_finance_measurement_draft` | 454 | Показывает вопрос или предпросмотр с теми же полями, что и в отчёте. |
| `async def` | `open_finance_measurements` | 495 | Открывает черновик по сохранённой схеме замеров. |
| `async def` | `_enter_finance_measurement` | 526 | Проверяет отдельное число, оставляя проверку связи показателей до сохранения. |
| `async def` | `answer_finance_measurement` | 545 | Принимает число только во время открытого вопроса владельца. |
| `async def` | `edit_finance_measurements` | 562 | Обновляет черновик или изменённые поля записи под блокировкой владельца. |
| `async def` | `send_saved_trials` | 623 | Показывает личный журнал и недавние финансовые пробы. |
| `def` | `build_router` | 647 | Регистрирует команду проб и кнопки выбора анкет. |

## `app/bot/handlers/reports.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_focus_sample_menu` | 64 | Возвращает меню тематических образцов при доступном расчёте и опубликованных файлах. |
| `class` | `ChildExampleChoice` | 70 | Открывает общедоступный пример по возрасту и наблюдаемой ситуации. |
| `def` | `button` | 76 | Сохраняет возрастную группу и ситуацию в кнопке. |
| `def` | `_catalog_price` | 124 | Различает бесплатный разбор и платную программу без заданной цены. |
| `async def` | `_send_report_details` | 131 | Показывает состав, условия анкеты и действия для одной программы. |
| `async def` | `send_report_catalog_details` | 174 | Выбирает активные программы и цены текущего бота для карточки или сравнения. |
| `async def` | `answer_report_catalog_question` | 201 | Отвечает на вопросы о программе при помощи витрины выбранного бота. |
| `async def` | `open_report_catalog_details` | 229 | Открывает актуальную карточку или сравнение из кнопки Telegram. |
| `async def` | `send_products_menu` | 242 | — |
| `async def` | `choose_report` | 279 | — |
| `async def` | `send_samples_menu` | 284 | Показывает доступные образцы без оформления заказа. |
| `async def` | `open_samples_menu` | 306 | Открывает образцы из приветствия или каталога. |
| `async def` | `open_focus_samples` | 313 | Показывает PDF по выбранной задаче или ситуации для двух типов анкет. |
| `async def` | `open_child_examples` | 342 | Показывает возрастные варианты без ввода и обработки анкеты ребёнка. |
| `async def` | `_show_report_methodology` | 383 | Объясняет источники и даёт переход к проверяемому расчёту без анкеты. |
| `async def` | `send_report_methodology` | 407 | Открывает объяснение расчётов из каталога Telegram. |
| `async def` | `show_cover_gallery` | 414 | Показывает обложки и позволяет выбрать тему для будущего заказа. |
| `async def` | `select_cover_theme` | 427 | Открывает каталог с уже выбранным оформлением PDF. |
| `async def` | `send_report_sample` | 438 | Выдаёт готовый образец или рабочий лист выбранного активного отчёта. |
| `def` | `build_router` | 504 | — |

## `app/bot/handlers/sky.py`

Показывает астрономические данные по запросу в Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `show_linked_sky` | 60 | Открывает сохранённый момент из отчёта прямо в чате. |
| `async def` | `show_linked_transit` | 70 | Открывает выбранный транзит владельцу анкеты в личном чате. |
| `async def` | `show_sky` | 123 | Присылает фазу Луны и положения небесных тел сейчас или на указанную дату. |
| `async def` | `show_planet_stations` | 195 | Показывает предстоящие развороты и предлагает сохранить их в календарь. |
| `async def` | `download_planet_stations` | 227 | Отдаёт события для того периода, который был показан в сообщении. |
| `async def` | `show_sky_year` | 247 | Показывает годовой календарь и предлагает скачать те же события. |
| `async def` | `show_current_sky` | 271 | Показывает текущие положения по кнопке без анкеты. |
| `async def` | `download_sky_year` | 278 | Отправляет iCalendar по кнопке под общедоступным списком событий. |
| `def` | `build_router` | 290 | Подключает команду и кнопку календаря к Telegram-меню. |

## `app/bot/handlers/solar_journal.py`

Открывает годовые сверки, личные записи и календарь соляра в Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SolarJournalStates` | 72 | Хранит выбранную сверку и версию записи до ввода ответа. |
| `def` | `_day` | 78 | Показывает местную дату из сохранённого планера. |
| `def` | `_button` | 83 | Строит кнопку дневника с номером периода и действием. |
| `async def` | `_owned` | 89 | Находит оплаченный планер для владельца личного чата. |
| `async def` | `_show_journal` | 97 | Показывает список периода или упражнение с общим для всех экранов статусом. |
| `def` | `_recap_excerpt` | 209 | Оставляет место для всех периодов в одном сообщении Telegram. |
| `async def` | `_show_quarter_recap` | 214 | Показывает приоритеты квартала и даёт перейти к полным записям. |
| `async def` | `_show_previous_cycle` | 260 | Показывает выбранный итог и переход к его исходной сверке в личном чате. |
| `async def` | `_show_trial_priority` | 281 | Предлагает перенос после защищённого просмотра исходной цели. |
| `async def` | `send_chat_solar_journal` | 299 | Открывает ссылку из PDF или календаря после проверки доступа. |
| `async def` | `_download` | 319 | Выгружает тот же личный календарь или архив, что доступен в Mini App. |
| `async def` | `_show_measurement` | 339 | Показывает сохранённые числа и действие для редактирования. |
| `async def` | `_measurement_button` | 361 | Открывает числовой лист, редактор или подтверждение удаления. |
| `async def` | `solar_journal_button` | 400 | Проверяет доступ и выполняет действие с выбранным годовым планером. |
| `async def` | `save_chat_solar_note` | 559 | Сохраняет наблюдение с проверкой периода, оплаты и версии текста. |
| `def` | `build_router` | 609 | Подключает кнопки годового календаря и ввод заметок. |

## `app/bot/handlers/start.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `send_linked_month_plan` | 50 | Открывает месячную практику после проверки владельца анкеты. |
| `async def` | `send_linked_report_month` | 64 | Проверяет право на отчёт и открывает весь план или выбранный месяц. |
| `async def` | `send_linked_trial` | 83 | Сохраняет выбор программы на пути из браузера в личный чат. |
| `async def` | `send_linked_trial_review` | 107 | Проверяет владельца пробы и открывает её сверку в Mini App. |
| `async def` | `start` | 130 | — |
| `async def` | `welcome_card` | 197 | Показывает актуальное оформление при каждом старте, сохраняя кнопки при ошибке фото. |
| `async def` | `send_returning_welcome` | 216 | Открывает ближайшее действие по сохранённым отчётам и пробам владельца. |
| `async def` | `welcome_shortcut` | 243 | Открывает каталог или личные PDF с карточки приветствия, покидая анкету. |
| `async def` | `open_app` | 258 | Показывает защищённый вход в приложение, сохраняя текущий шаг анкеты. |
| `def` | `build_router` | 270 | — |

## `app/bot/handlers/support.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_help_links` | 39 | Показывает только настроенные публичные HTTPS-адреса продавца. |
| `async def` | `support` | 47 | Предлагает быстрые действия и контакты именно этого магазина. |
| `async def` | `show_terms` | 71 | Показывает условия, контакты и политику до оформления заказа. |
| `async def` | `payment_support` | 80 | Показывает статусы последних покупок только в личном чате покупателя. |
| `async def` | `delete_my_data` | 116 | До подтверждения не регистрирует обращение и не меняет профиль. |
| `async def` | `confirm_erasure` | 135 | Регистрирует один запрос владельца анкеты для ручной проверки в админке. |
| `async def` | `local_intent_fallback` | 158 | отвечает на свободный текст через offline-first анализатор. |
| `def` | `build_router` | 198 | — |

## `app/bot/handlers/weekly_overview.py`

Показывает ближайшие семь дней для выбранной анкеты в личном чате.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `WeekChoice` | 36 | Выбирает сохранённую анкету или страницу списка. |
| `async def` | `_show_overview` | 43 | Соединяет практику дня, сверки и аспект уже проверенной анкеты. |
| `async def` | `_open_week` | 147 | Проверяет аккаунт и открывает выбранную анкету или их список. |
| `async def` | `open_week` | 186 | Открывает обзор или выбор анкеты, сохраняя текущий шаг ввода. |
| `async def` | `open_week_choice` | 194 | Проверяет владельца при каждом переходе из обзора. |
| `def` | `build_router` | 211 | Подключает команду и открытие анкеты из карточки Telegram. |

## `app/bot/helpers.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `get_or_create_user_from_telegram` | 10 | — |
| `async def` | `user_from_message` | 28 | — |
| `async def` | `user_from_callback` | 33 | — |

## `app/bot/keyboards/__init__.py`

## `app/bot/keyboards/main.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `app_button` | 21 | Запускает Mini App из сообщения, чтобы Telegram передал подписанные данные. |
| `def` | `main_menu_keyboard` | 28 | — |

## `app/bot/keyboards/products.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TrialCheckoutChoice` | 25 | Передаёт анкеты и задачу из пробы в начало оформления. |
| `def` | `unpack` | 34 | Принимает также ранее отправленные кнопки без задачи. |
| `class` | `SavedFinanceCheckoutChoice` | 41 | Открывает настройки заказа из сохранённой финансовой пробы. |
| `def` | `price_text` | 47 | Показывает точную цену и добавляет дробную часть при наличии копеек. |
| `def` | `product_price_text` | 56 | Отображает цену выбранной кассы или цену товара в каталоге. |
| `def` | `products_keyboard` | 63 | — |
| `def` | `chat_payment_url` | 86 | Скрывает адрес локальной тестовой кассы из сообщения для пользователя Telegram. |
| `def` | `payment_keyboard` | 101 | — |
| `def` | `open_order_keyboard` | 118 | Даёт владельцу перейти к своему заказу из личного чата. |
| `def` | `report_resend_keyboard` | 128 | — |

## `app/bot/languages.py`

Язык Telegram выбирается в личном чате, отдельно для каждого бота.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `language_button` | 14 | Добавляет всегда узнаваемую кнопку выбора языка. |
| `def` | `picker` | 21 | Помечает текущий язык и оставляет названия языков на родном языке. |
| `async def` | `choose_language` | 35 | Не прерывает незавершённую анкету при открытии меню. |
| `async def` | `set_language` | 41 | Сохраняет только язык отправителя кнопки в личном чате. |
| `def` | `menu_actions` | 80 | Старые клавиатуры остаются рабочими после смены языка. |
| `async def` | `localize_update` | 92 | Устанавливает язык лишь на время одного обновления, включая вложенные ответы. |
| `def` | `translated_button` | 121 | Обновляет текст, сохраняя служебные данные и передавая язык в Mini App. |
| `async def` | `localize_request` | 140 | Меняет только отображаемый текст исходящего сообщения, не касаясь параметров оплаты. |

## `app/bot/middlewares/__init__.py`

## `app/bot/middlewares/bot_context.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BotContextMiddleware` | 14 | — |
| `def` | `__init__` | 18 | — |
| `async def` | `__call__` | 23 | — |

## `app/bot/middlewares/database.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DatabaseSessionMiddleware` | 10 | — |
| `def` | `__init__` | 12 | — |
| `async def` | `__call__` | 16 | — |

## `app/bot/middlewares/logging.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `UpdateLoggingMiddleware` | 12 | — |
| `async def` | `__call__` | 14 | — |

## `app/bot/mock_flow.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MockOrderPaymentResult` | 24 | — |
| `class` | `MockTelegramFlow` | 30 | — |
| `def` | `__init__` | 34 | — |
| `async def` | `start` | 38 | — |
| `async def` | `create_birth_profile` | 49 | — |
| `async def` | `generate_free_mini_report` | 70 | — |
| `async def` | `create_order_and_payment` | 86 | — |
| `async def` | `pay` | 110 | — |

## `app/bot/report_text.py`

Вывод длинных отчётов в личном чате.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `mini_report_parts` | 7 | Делит текст по абзацам до разметки HTML, сохраняя длинные строки и заголовки. |

## `app/bot/routers.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `setup_dispatcher` | 13 | — |

## `app/bot/runner.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `main` | 12 | — |

## `app/bot/sky_help.py`

Короткие справки для клиента по темам общего каталога.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `sky_help` | 82 | Собирает объяснение только из известных обозначений и редакционных фраз. |

## `app/bot/states/__init__.py`

## `app/bot/states/birth_profile.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BirthProfileStates` | 6 | — |

## `app/config.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Settings` | 14 | — |
| `def` | `normalize_api_prefix` | 114 | — |
| `def` | `normalize_base_url` | 122 | — |
| `def` | `normalize_urls` | 128 | — |
| `def` | `normalize_log_level` | 135 | — |
| `def` | `_is_placeholder_value` | 143 | — |
| `def` | `normalize_ai_call_policy` | 171 | — |
| `def` | `normalize_ai_provider` | 181 | — |
| `def` | `normalize_default_payment_provider` | 191 | — |
| `def` | `normalize_storage_aliases` | 200 | — |
| `def` | `ai_external_product_code_set` | 217 | — |
| `def` | `session_cookie_secure` | 222 | — |
| `def` | `sync_database_url` | 227 | — |
| `def` | `async_database_url` | 237 | — |
| `def` | `effective_pdf_engine` | 249 | — |
| `def` | `is_dev_mode` | 256 | — |
| `def` | `is_production` | 261 | — |
| `def` | `validate_runtime` | 265 | — |
| `def` | `_configured_env_keys` | 404 | — |
| `def` | `get_settings` | 418 | — |

## `app/database.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Base` | 20 | — |
| `async def` | `get_session` | 33 | — |

## `app/localization.py`

Локальные переводы интерфейса без запросов к сторонним сервисам.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `LanguageMiddleware` | 26 | Передаёт язык витрины только в рамках текущего HTTP-запроса. |
| `def` | `__init__` | 29 | Сохраняет приложение без изменяемого состояния пользователя. |
| `async def` | `__call__` | 33 | Отделяет заказы сайта от обновлений Telegram и фоновой выдачи. |
| `def` | `locale` | 48 | Сопоставляет коды Telegram и браузера с поддерживаемыми языками. |
| `def` | `translations` | 55 | Загружает только разрешённый статический словарь. |
| `def` | `translate` | 62 | Переводит известные подписи целиком, оставляя суммы, команды и ссылки неизменными. |
| `def` | `label` | 68 | Отделяет значок кнопки и числовой суффикс от подписи. |

## `app/main.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `ensure_runtime_directory` | 34 | безопасно создаёт runtime-директорию даже если текущая рабочая папка процесса была удалена. |
| `def` | `configure_logging` | 51 | — |
| `async def` | `lifespan` | 61 | Хранит браузер до остановки обработчиков и фоновых задач приложения. |
| `async def` | `_app_workers` | 85 | Запускает очереди только у владельца polling и дожидается текущих операций. |
| `async def` | `warm_telegram_answers` | 129 | Готовит быстрые ответы, пока сервер уже обслуживает запросы. |
| `def` | `create_app` | 139 | — |

## `app/models/__init__.py`

## `app/models/admin_log.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AdminLog` | 15 | — |

## `app/models/ai_cache.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AIReportCache` | 18 | — |

## `app/models/birth_profile.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BirthProfile` | 18 | — |

## `app/models/bot.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Bot` | 23 | — |
| `class` | `BotSetting` | 60 | — |
| `class` | `BotPaymentSetting` | 75 | — |
| `class` | `BotReportSetting` | 92 | — |

## `app/models/daily_practice_note.py`

Приватный результат дневной практики по сохранённой анкете.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DailyPracticeNote` | 11 | Хранит запись и исходный вопрос для одного дня одной анкеты. |

## `app/models/month_note.py`

Приватная заметка владельца анкеты за календарный месяц.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MonthNote` | 9 | Хранит единственную заметку на месяц и версию для параллельного редактирования. |

## `app/models/order.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Order` | 22 | — |

## `app/models/payment.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Payment` | 16 | — |

## `app/models/personal_month_reminder.py`

Согласие на одну сверку бесплатного личного месяца.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PersonalMonthReminder` | 11 | Хранит согласие и одну попытку доставки за выбранный месяц анкеты. |

## `app/models/personal_year_reflection.py`

Хранит личный итог и выбранный шаг за календарный год анкеты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PersonalYearReflection` | 9 | Связывает итог с исходной практикой и версией для редактирования. |

## `app/models/product.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Product` | 17 | — |

## `app/models/promocode.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Promocode` | 16 | — |

## `app/models/prompt.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Prompt` | 15 | — |

## `app/models/report.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Report` | 18 | — |
| `class` | `ReportReadingBookmark` | 58 | Закладка владельца на главу или дом карты сохранённого отчёта. |
| `class` | `ReportReadingPosition` | 67 | Хранит последнюю открытую владельцем главу отчёта. |
| `class` | `ReportReadingActivity` | 77 | Хранит первое открытие читалки и первый возврат в пределах недели. |
| `class` | `ReportFirstStepFeedback` | 87 | Хранит текущий ответ владельца о начале работы с отчётом. |
| `class` | `AIGeneration` | 97 | — |

## `app/models/report_aspect_note.py`

Личная запись о практике по рассчитанному аспекту отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportAspectNote` | 11 | Хранит черновик действия и отдельный итог для одной пары точек. |
| `class` | `ReportAspectReminder` | 24 | Хранит согласие и отметку отправки для аспекта на указанную дату. |

## `app/models/report_finance_note.py`

Хранит личный итог упражнения из финансового календаря.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportFinanceNote` | 11 | Связывает запись с отчётом, местной датой и темой упражнения. |

## `app/models/report_house_note.py`

Личное наблюдение по дому сохранённой карты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportHouseNote` | 11 | Хранит начальную запись и результат её повторной проверки. |
| `class` | `ReportHouseReminder` | 24 | Хранит согласие и одну попытку доставки на каждую дату наблюдения. |

## `app/models/report_month_note.py`

Приватная запись к месяцу купленного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportMonthNote` | 11 | Хранит одну запись на месяц конкретного отчёта. |

## `app/models/report_month_reminder.py`

Согласие владельца на напоминания о месяцах отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportMonthReminder` | 11 | Хранит диапазон сверок, часовой пояс и последнюю попытку уведомления. |

## `app/models/report_practice.py`

Хранит расписание, личные записи и попытки доставки напоминаний по отчёту.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportPracticeProgress` | 11 | Отделяет прогресс пользователя от сохранённого расчёта и текста PDF. |
| `class` | `PracticeReminderDelivery` | 30 | Фиксирует одну попытку сообщения на неделю и календарный день. |
| `class` | `ReportCheckinReminder` | 43 | Хранит согласие и одну попытку на дату сверки конкретного упражнения. |

## `app/models/report_quarter_note.py`

Личный вывод по трём месяцам оплаченного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportQuarterNote` | 9 | Хранит итог и следующий шаг отдельно от месячных записей. |

## `app/models/report_year_followup.py`

Хранит назначенную сверку следующего шага годового отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportYearFollowup` | 11 | Сохраняет исходный шаг, чтобы его сверка пережила изменение годового вывода. |

## `app/models/report_year_followup_reminder.py`

Хранит добровольное напоминание о сверке годового шага.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportYearFollowupReminder` | 11 | Связывает согласие и попытку доставки с выбранной датой и версией сверки. |

## `app/models/report_year_note.py`

Хранит личный итог за двенадцать месяцев оплаченного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportYearNote` | 9 | Хранит вывод и следующий шаг владельца отдельно от итогов месяцев. |

## `app/models/saved_report_trial.py`

Сохранённая бесплатная проба отделена от заказов и платежей.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SavedReportTrial` | 11 | Хранит увиденное упражнение и заметку владельца. |
| `class` | `SavedTrialReminder` | 36 | Хранит отдельное согласие и единственную попытку для каждой даты сверки. |

## `app/models/solar_journal.py`

Хранит записи владельца к периодам соляра и согласие на уведомления.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SolarJournalNote` | 12 | Хранит одну заметку на период конкретного отчёта. |
| `class` | `SolarGoalMeasurement` | 25 | Хранит один набор сопоставимых замеров к выбранному периоду. |
| `class` | `SolarReminder` | 41 | Хранит согласие и отметки отправки для двенадцати сверок отчёта. |

## `app/models/user.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `User` | 18 | — |
| `def` | `is_anonymized` | 43 | Распознаёт архивную запись, в том числе после анонимизации старой версией. |

## `app/repositories/__init__.py`

## `app/repositories/birth_profiles.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BirthProfileRepository` | 14 | — |
| `def` | `__init__` | 16 | — |
| `async def` | `get` | 20 | — |
| `async def` | `get_for_user` | 24 | Находит анкету в пределах аккаунта и бота. |
| `async def` | `resolve_for_checkout` | 35 | Разрешает автоматический выбор только при наличии единственной анкеты. |
| `async def` | `resolve_partner` | 54 | Проверяет, что вторая анкета принадлежит покупателю и отличается от первой. |
| `async def` | `create` | 67 | — |
| `async def` | `get_latest_for_user` | 98 | — |
| `async def` | `latest_for_user` | 108 | — |
| `async def` | `list_for_user` | 112 | — |

## `app/repositories/bots.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BotRepository` | 11 | — |
| `def` | `__init__` | 13 | — |
| `async def` | `get` | 17 | — |
| `async def` | `get_by_slug` | 21 | — |
| `async def` | `list` | 26 | — |
| `async def` | `list_active` | 34 | — |
| `async def` | `create` | 38 | — |
| `async def` | `get_active_payment_setting` | 44 | — |
| `async def` | `get_report_setting` | 54 | — |

## `app/repositories/orders.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `OrderRepository` | 16 | — |
| `def` | `__init__` | 18 | — |
| `async def` | `get` | 22 | — |
| `async def` | `get_with_details` | 26 | — |
| `async def` | `get_with_relations` | 51 | — |
| `async def` | `create` | 55 | — |
| `async def` | `mark_paid` | 98 | — |
| `async def` | `mark_completed` | 106 | — |
| `async def` | `list` | 116 | — |

## `app/repositories/payments.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentRepository` | 16 | — |
| `def` | `__init__` | 18 | — |
| `async def` | `get` | 22 | — |
| `async def` | `get_with_order` | 28 | — |
| `async def` | `get_latest_for_order` | 35 | — |
| `async def` | `get_for_order` | 39 | — |
| `async def` | `create` | 57 | — |
| `async def` | `get_by_provider_payment_id` | 82 | — |
| `async def` | `mark_succeeded_idempotently` | 92 | — |
| `async def` | `list` | 109 | — |

## `app/repositories/products.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ProductRepository` | 11 | — |
| `def` | `__init__` | 13 | — |
| `async def` | `get` | 17 | — |
| `async def` | `get_by_code` | 21 | — |
| `async def` | `list_for_bot` | 34 | — |
| `async def` | `create` | 60 | — |

## `app/repositories/prompts.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PromptRepository` | 11 | — |
| `def` | `__init__` | 13 | — |
| `async def` | `get_active` | 17 | — |
| `async def` | `list` | 30 | — |

## `app/repositories/reports.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportRepository` | 17 | — |
| `def` | `__init__` | 19 | — |
| `async def` | `get` | 23 | — |
| `async def` | `get_for_user` | 27 | — |
| `async def` | `get_readable_purchase` | 40 | Открывает сохранённый текст только владельцу действующей покупки. |
| `async def` | `get_owned_purchase` | 53 | Находит отчёт и его заказ по проверенным владельцу и боту. |
| `async def` | `get_by_order` | 66 | — |
| `async def` | `get_by_order_id` | 88 | — |
| `async def` | `create` | 95 | — |
| `async def` | `list` | 101 | — |
| `def` | `_owned_report_list` | 118 | Готовит список отчётов и загружает только связанные анкеты владельца. |
| `async def` | `list_for_user` | 133 | Загружает документы пользователя для очереди Telegram. |
| `async def` | `pdf_library_page` | 137 | Возвращает страницу, границу следующей страницы и отдельно добавленный отчёт по ссылке. |
| `def` | `_ready_mini_reports` | 172 | Ограничивает мини-разборы готовыми заказами и анкетами владельца. |
| `async def` | `mini_report_profile_ids` | 181 | Получает номера анкет с мини-разборами без загрузки их текста. |
| `async def` | `latest_mini_report_text` | 185 | Читает последний готовый текст для уже проверенной анкеты владельца. |
| `async def` | `latest_mini_report` | 190 | Загружает последний готовый разбор для одной анкеты. |
| `async def` | `mini_report_chart` | 196 | Читает снимок конкретного мини-разбора вместе с именем выбранной анкеты. |
| `async def` | `mini_report_choices` | 205 | Выбирает один последний мини-разбор на анкету для меню Telegram. |

## `app/repositories/users.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `UserRepository` | 11 | — |
| `def` | `__init__` | 13 | — |
| `async def` | `get` | 17 | — |
| `async def` | `get_by_telegram_id` | 21 | — |
| `async def` | `get_or_create_telegram_user` | 28 | — |
| `async def` | `list_by_bot` | 56 | — |
| `async def` | `list` | 63 | — |

## `app/rolling.py`

Последовательная передача фоновых задач между двумя версиями на одном Linux-хосте.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `pause` | 19 | Позволяет завершить текущую рассылку без ожидания следующего интервала. |
| `def` | `save_dialogs` | 31 | Передаёт незавершённые диалоги через зашифрованный файл в закрытом /run. |
| `async def` | `restore_dialogs` | 46 | Забирает снимок ровно один раз под блокировкой владельца polling. |
| `async def` | `wait_lease` | 59 | Разрешает запуск только выбранной версии после освобождения файловой блокировки. |
| `async def` | `rolling_workers` | 76 | Готовит HTTP и подключение к Telegram до передачи единственного обработчика. |
| `async def` | `run` | 83 | Удерживает блокировку до завершения всех обработчиков и сохранения анкет. |

## `app/schemas/__init__.py`

## `app/schemas/admin.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AdminDashboardStats` | 6 | — |

## `app/schemas/bots.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BotBase` | 8 | — |
| `class` | `BotCreate` | 25 | — |
| `class` | `BotUpdate` | 30 | — |
| `class` | `BotRead` | 47 | — |
| `class` | `BotPaymentSettingRead` | 56 | — |
| `class` | `BotReportSettingRead` | 68 | — |

## `app/schemas/orders.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `OrderCreate` | 9 | — |
| `class` | `OrderRead` | 19 | — |

## `app/schemas/payments.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentRead` | 9 | — |

## `app/schemas/products.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ProductCreate` | 9 | — |
| `class` | `ProductRead` | 21 | — |

## `app/schemas/reports.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportRead` | 8 | — |

## `app/schemas/users.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `UserRead` | 8 | — |

## `app/seed.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `seed_session` | 56 | — |
| `async def` | `seed` | 182 | — |
| `def` | `run` | 192 | — |

## `app/services/__init__.py`

## `app/services/admin/__init__.py`

## `app/services/admin/auth.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `verify_admin_credentials` | 19 | — |
| `def` | `login_admin` | 26 | — |
| `def` | `logout_admin` | 32 | — |
| `def` | `get_admin_username` | 38 | — |
| `def` | `get_csrf_token` | 44 | — |
| `def` | `csrf_input` | 53 | — |
| `def` | `_basic_username_if_valid` | 59 | — |
| `def` | `is_basic_auth_valid` | 66 | — |
| `async def` | `require_admin` | 75 | — |
| `def` | `require_csrf` | 93 | — |
| `def` | `add_flash` | 103 | — |
| `def` | `pop_flashes` | 110 | — |

## `app/services/admin/delivery_queue.py`

Сводка оплаченных заказов, которым ещё нужна подготовка или доставка.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_open_delivery_orders` | 41 | Классифицирует очередь по квитанции, файлу и сохранённому состоянию Telegram. |
| `async def` | `delivery_queue` | 82 | Читает число заказов по этапам и ограниченную страницу без личных данных. |
| `def` | `worker_status` | 103 | Отличает конфигурацию обработчика от состояния задачи в этом процессе. |
| `def` | `delivery_time_utc` | 110 | Показывает время очереди в UTC, включая даты без зоны из SQLite. |

## `app/services/admin/logger.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `log_admin_action` | 11 | — |

## `app/services/admin/permissions.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AdminPermission` | 7 | — |
| `def` | `has_permission` | 23 | — |

## `app/services/admin/report_engagement.py`

Считает агрегированную работу с пробами и выданными отчётами.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_edition_title` | 49 | Показывает парную программу отдельной строкой в сводке. |
| `def` | `_payment_mode` | 54 | Определяет среду по данным последнего подтверждённого платежа заказа. |
| `async def` | `saved_trial_engagement` | 88 | Считает сверки и сопоставляет покупки с пробами по программе и месту сохранения. |
| `def` | `_issued_report_cohort` | 166 | Формирует общий набор выданных платных отчётов с фильтром среды оплаты. |
| `async def` | `report_engagement` | 197 | Возвращает числа аккаунтов по программам без чтения текстов заметок. |
| `async def` | `reading_report_engagement` | 229 | Считает открытия и недельные возвраты к читалке по программам. |
| `async def` | `first_step_report_engagement` | 262 | Считает текущие ответы по программам и выбранной среде. |
| `async def` | `house_report_engagement` | 279 | Считает покупателей с первым и обоими наблюдениями по одному дому. |
| `def` | `_practice_entries` | 309 | Раскрывает сохранённые элементы, сохраняя безопасное извлечение полей на обеих СУБД. |
| `def` | `_practice_note_masks` | 327 | Возвращает маску недель с записью текущей версии, без выдачи текста заметок. |
| `def` | `_practice_zone` | 344 | Использует часовой пояс плана, затем место рождения и UTC. |
| `async def` | `weekly_report_engagement` | 355 | Сравнивает четыре недели по завершившимся сверкам сохранённых планов. |
| `async def` | `repeat_report_engagement` | 396 | Считает повторы по сохранённым датам и состояниям без получения текстов результатов. |
| `def` | `_solar_review_days` | 440 | Выбирает прошедшие сверки, на дату которых отчёт уже был доступен. |
| `async def` | `solar_report_engagement` | 457 | Считает использование двенадцати сверок по отчётам, читая только отметки. |
| `async def` | `monthly_report_engagement` | 505 | Считает месячные шаги и итоги по датам и признакам заполнения. |
| `async def` | `annual_followup_engagement` | 585 | Считает годовые итоги и назначенные сверки без загрузки личных записей. |

## `app/services/admin/secrets.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `encrypt_json` | 13 | — |
| `def` | `decrypt_json` | 20 | — |
| `def` | `mask_secret` | 34 | — |
| `def` | `mask_encrypted_secret` | 44 | — |
| `def` | `mask_mapping` | 54 | — |
| `def` | `mask_encrypted_json` | 66 | — |

## `app/services/ai/__init__.py`

пакет AI-сервисов ASTRO AI.

## `app/services/ai/base.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AIReportRequest` | 12 | — |
| `class` | `AIGenerationResult` | 24 | — |
| `class` | `AIReportResponse` | 40 | — |
| `def` | `content_text` | 62 | — |
| `class` | `AIProvider` | 67 | — |
| `async def` | `generate_text` | 72 | — |
| `def` | `estimate_tokens` | 81 | — |
| `def` | `estimate_cost` | 86 | — |
| `def` | `validate_config` | 91 | — |
| `async def` | `generate_report` | 95 | — |

## `app/services/ai/cache.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AIReportCacheService` | 21 | — |
| `def` | `__init__` | 25 | — |
| `def` | `build_fingerprint` | 29 | — |
| `async def` | `get_valid` | 75 | — |
| `async def` | `store_success` | 99 | — |
| `def` | `_json_bytes` | 153 | — |
| `def` | `_normalize` | 157 | — |
| `def` | `_compact_astro` | 171 | — |
| `def` | `_sanitize_payload` | 197 | — |

## `app/services/ai/decision.py`

локальный decision engine для выбора AI-режима.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AIExecutionContext` | 30 | входные признаки для решения о внешнем AI-вызове. |
| `def` | `from_settings` | 46 | собрать контекст из runtime settings без секретов. |
| `class` | `AIExecutionDecision` | 75 | безопасное решение о том, использовать ли внешний AI. |
| `def` | `to_dict` | 85 | вернуть JSON-ready metadata без секретов и prompt-текста. |
| `class` | `AIExecutionDecisionService` | 98 | применяет fail-closed правила AI-cost минимизации. |
| `def` | `decide` | 111 | вернуть итоговое решение с explainable reason codes. |
| `def` | `summarize_matrix` | 166 | построить компактную матрицу решений для docs/CI. |
| `def` | `_local` | 189 | собрать zero-cost локальное решение. |
| `def` | `_blocked` | 202 | собрать fail-closed решение, где AI нельзя запускать. |

## `app/services/ai/mock_provider.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MockAIProvider` | 91 | — |
| `async def` | `generate_text` | 96 | — |
| `async def` | `generate_report` | 117 | — |
| `def` | `estimate_cost` | 137 | — |
| `def` | `_common` | 141 | — |
| `def` | `_build_report` | 152 | — |
| `def` | `calculation_details` | 204 | Выводит расчёт и его ограничения одинаково для локальных и внешних текстов. |
| `def` | `_calculated_sections` | 212 | Показывает рассчитанные факты отдельно от вопросов для саморефлексии. |
| `def` | `_date_only_sections` | 298 | Показывает устойчивые знаки с понятным указанием границ расчёта. |
| `def` | `_reflection_lines` | 316 | Формирует общую рубрику символических вопросов по карте. |
| `def` | `_mini` | 329 | Связывает рассчитанные положения с наблюдениями и недельной пробой. |
| `def` | `_career` | 354 | Собирает локальный карьерный разбор и финальный блок о назначении отчёта. |
| `def` | `_finance` | 358 | Связывает денежные главы с положениями из карты рождения. |
| `def` | `_relationship` | 415 | Подбирает практику для близости, поддержки, речи и границ. |
| `def` | `_child` | 470 | Предлагает взрослому наблюдения, которые можно проверить вместе с ребёнком. |
| `def` | `_solar` | 516 | Использует карту выбранного солнечного возвращения для глав года. |
| `def` | `_vip` | 571 | Объединяет несколько тем карты в один годовой план. |

## `app/services/ai/openai_provider.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `OpenAIProvider` | 20 | — |
| `def` | `validate_config` | 24 | — |
| `def` | `estimate_cost` | 32 | — |
| `async def` | `generate_text` | 43 | — |
| `async def` | `generate_report` | 124 | — |

## `app/services/ai/redaction.py`

безопасная редакция текста перед внешним AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `RedactionFinding` | 19 | один найденный чувствительный фрагмент без самого секрета. |
| `def` | `to_dict` | 27 | вернуть безопасные metadata для логов и тестов. |
| `class` | `RedactionResult` | 34 | результат редакции текста перед prompt-ом AI. |
| `def` | `changed` | 42 | показывает, были ли заменены чувствительные данные. |
| `def` | `redaction_counts` | 48 | посчитать замены по типу без раскрытия значений. |
| `def` | `to_metadata` | 56 | компактные безопасные metadata для AI raw payload. |
| `class` | `RedactionRule` | 68 | одно regex-правило безопасной замены. |
| `class` | `AITextRedactor` | 76 | удаляет PII/секреты из текста перед внешним AI. |
| `def` | `__init__` | 87 | подготовить правила и лимит prompt-текста. |
| `def` | `redact_text` | 93 | заменить чувствительные фрагменты в одной строке. |
| `def` | `redact_payload` | 103 | безопасно отредактировать JSON-like payload. |
| `def` | `walk` | 113 | рекурсивно обработать строки внутри payload. |
| `def` | `safe_for_external_ai` | 134 | проверить, что текст не содержит известных секретов. |
| `def` | `_count_findings` | 140 | посчитать finding-и по типам без раскрытия текста. |
| `def` | `_apply_rule` | 148 | применить одно правило и сохранить безопасные позиции. |
| `def` | `replace` | 153 | callback замены без сохранения исходного секрета. |
| `def` | `_build_rules` | 162 | собрать regex-правила для PII и секретов. |

## `app/services/ai/report_generator.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportGenerator` | 31 | — |
| `def` | `__init__` | 33 | — |
| `def` | `get_provider_decision` | 38 | выбрать provider через единый fail-closed decision engine. |
| `def` | `get_provider` | 48 | совместимый wrapper для старых тестов и кода. |
| `async def` | `generate` | 54 | — |
| `def` | `_birth_profile_text` | 321 | — |
| `def` | `_safe_external_metadata` | 332 | — |

## `app/services/analysis/__init__.py`

пакет analysis объединяет offline/online анализ сообщений, доменных сущностей и локальной базы знаний.

## `app/services/analysis/ai_mode_matrix.py`

offline матрица проверки режимов анализа с AI и без AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AIModeMatrixCase` | 17 | один сценарий проверки AI/offline поведения. |
| `class` | `AIModeMatrixService` | 35 | строит и проверяет матрицу AI-режимов без сетевых вызовов. |
| `def` | `__init__` | 38 | внедрение decision service упрощает unit-тесты. |
| `def` | `default_cases` | 43 | вернуть базовые сценарии, обязательные для CI/docs. |
| `def` | `evaluate_cases` | 142 | применить decision engine ко всем сценариям. |
| `def` | `assert_all_passed` | 180 | вернуть строки или бросить AssertionError при расхождении. |

## `app/services/analysis/ai_toggle_comparison.py`

сравнение поведения анализа с выключенным и разрешённым AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AIToggleComparisonCase` | 19 | один пользовательский пример для сравнения AI off/on. |
| `def` | `to_dict` | 28 | вернуть кейс в JSON-ready виде без персональных данных. |
| `class` | `AIToggleComparisonResult` | 41 | результат сравнения offline и AI-requested веток. |
| `def` | `to_dict` | 61 | сериализовать сравнение для docs и CI. |
| `class` | `AIToggleComparisonService` | 84 | строит безопасную матрицу поведения с AI и без AI. |
| `def` | `__init__` | 93 | внедрение оркестратора позволяет тестировать без сети. |
| `def` | `default_cases` | 98 | вернуть обязательные пользовательские примеры. |
| `async def` | `compare_case` | 112 | сравнить один кейс при `allow_external_ai=false/true`. |
| `async def` | `compare_default_cases` | 152 | проверить стандартную матрицу AI off/on. |
| `def` | `_matches_expected` | 158 | мягко проверить ожидаемый intent fragment. |
| `def` | `_preview` | 166 | обрезать пользовательский текст для безопасного отчёта. |
| `def` | `_notes` | 173 | сформировать человекочитаемые выводы сравнения. |

## `app/services/analysis/analysis_contracts.py`

контрактные проверки offline/online анализа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnalysisContractCase` | 22 | один обязательный сценарий анализа ответа. |
| `def` | `to_dict` | 43 | вернуть JSON-ready описание кейса для документации. |
| `class` | `AnalysisContractIssue` | 63 | finding одного контрактного кейса. |
| `def` | `to_dict` | 71 | вернуть безопасный finding без полного пользовательского текста. |
| `class` | `AnalysisContractCaseResult` | 83 | результат проверки одного сценария. |
| `def` | `to_dict` | 98 | вернуть JSON-ready результат для docs и CI. |
| `class` | `AnalysisContractSuiteReport` | 117 | общий отчёт по контрактам анализа. |
| `def` | `to_dict` | 129 | вернуть машинный отчёт без runtime-объектов. |
| `class` | `AnalysisContractSuiteService` | 144 | прогоняет обязательные контракты анализатора. |
| `def` | `__init__` | 153 | внедрение зависимостей позволяет тестировать без сети. |
| `def` | `default_cases` | 164 | вернуть обязательные сценарии поддержки и эксплуатации. |
| `async def` | `run_default_suite` | 257 | запустить стандартный набор контрактов. |
| `async def` | `run_cases` | 262 | проверить переданный набор сценариев. |
| `async def` | `_run_case` | 288 | выполнить один сценарий через AnswerOrchestrator. |
| `def` | `_evaluate_plan` | 316 | проверить инварианты плана ответа. |
| `def` | `_check_substrings` | 363 | проверить, что поле содержит хотя бы один ожидаемый фрагмент. |
| `def` | `_check_actions` | 386 | проверить обязательные UI-actions сценария. |
| `def` | `_check_text_keywords` | 402 | проверить наличие смысловых слов в ответе. |
| `def` | `_issue` | 419 | создать короткий finding без лишнего boilerplate. |

## `app/services/analysis/analysis_trace.py`

трассировка решения анализатора ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnalysisTraceStep` | 22 | один безопасный шаг трассировки анализа. |
| `def` | `to_dict` | 30 | вернуть JSON-ready представление шага без секретов. |
| `class` | `AnalysisTraceReport` | 42 | итоговая трассировка одного сообщения или кейса. |
| `def` | `to_dict` | 59 | сериализовать отчёт для docs, admin tools и тестов. |
| `class` | `AnalysisTraceService` | 79 | объясняет offline/online решение без live-вызовов по умолчанию. |
| `def` | `__init__` | 88 | внедрение зависимостей упрощает тесты без сети. |
| `async def` | `trace_message` | 101 | построить трассировку анализа пользовательского текста. |
| `def` | `_preview` | 218 | безопасно обрезает текст для логов и документации. |

## `app/services/analysis/answer_matrix.py`

матрицы готовых сценариев ответа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnswerScenario` | 18 | один готовый сценарий ответа для канала/intent/status. |
| `def` | `to_dict` | 36 | сериализовать сценарий без ORM-объектов и секретов. |
| `class` | `AnswerMatrixReport` | 58 | сводка большой сценарной матрицы для документации. |
| `def` | `to_dict` | 69 | вернуть JSON-ready отчёт о покрытии матрицы. |
| `class` | `AnswerScenarioMatrixService` | 83 | локальная матрица сценариев ответа без OpenAI. |
| `def` | `__init__` | 96 | подключить каталог ответов для текстов сценариев. |
| `def` | `select_scenario` | 101 | выбрать безопасный сценарий по intent и статусам. |
| `def` | `build_matrix` | 152 | построить репрезентативную матрицу сценариев для docs/CI. |
| `def` | `audit_matrix` | 172 | проверить, что все оси матрицы непустые и представлены. |
| `def` | `_family_from_intent` | 198 | свести конкретный intent к семейству сценариев. |
| `def` | `_response_key_for_family` | 227 | подобрать существующий ключ ответа под семейство. |
| `def` | `_actions_for_family` | 247 | задать безопасные UI-actions для семейства intent. |
| `def` | `_slug` | 261 | безопасно нормализовать строку для scenario_id. |
| `class` | `AnswerMatrixCase` | 268 | один golden-сценарий для проверки локального анализа. |
| `class` | `AnswerMatrixCaseResult` | 282 | результат одного golden-сценария без секретов. |
| `def` | `to_dict` | 290 | сериализовать результат для CLI и JSON-отчёта. |
| `class` | `AnswerMatrixSummary` | 310 | сводка golden-matrix проверки всего набора кейсов. |
| `def` | `ok` | 319 | true, если все golden-сценарии прошли. |
| `def` | `to_dict` | 324 | вернуть JSON-ready структуру для scripts и docs. |
| `class` | `PlannerProtocol` | 336 | минимальный контракт планировщика для тестов без Telegram. |
| `async def` | `plan_for_request` | 339 | построить сценарный план для одного запроса. |
| `class` | `AnswerMatrixService` | 367 | выполняет golden-matrix проверку offline/online анализа. |
| `def` | `__init__` | 370 | внедряем планировщик для тестов и CLI без сети. |
| `async def` | `run` | 375 | выполнить все golden-сценарии и вернуть сводку. |
| `def` | `_failure_reasons` | 396 | проверить один сценарий против ожидаемых инвариантов. |

## `app/services/analysis/answer_orchestrator.py`

оркестратор ответа ASTRO AI поверх анализа и базы знаний.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnswerRequest` | 21 | вход для построения ответа пользователю или оператору. |
| `class` | `AnswerDeliveryPlan` | 34 | безопасный план ответа без секретов и ORM-объектов. |
| `def` | `to_dict` | 50 | вернуть JSON-ready структуру для API, тестов и логов. |
| `class` | `AnswerOrchestrator` | 69 | строит финальный ответ после локального/AI анализа. |
| `def` | `__init__` | 77 | внедрение сервисов упрощает тестирование без сети. |
| `async def` | `build_plan` | 89 | построить безопасный план доставки ответа. |
| `def` | `_normalize_request` | 159 | принимает dataclass или dict и отбрасывает небезопасные поля. |
| `def` | `_safe_context` | 175 | пропускает только ID и stage-поля, безопасные для логов. |
| `def` | `_ui_actions` | 182 | выбирает кнопки/действия по intent, тексту и сигналам анализа. |
| `def` | `_audit_tags` | 222 | формирует короткие теги для admin log без персональных данных. |
| `def` | `_needs_support` | 234 | решает, нужен ли оператор после локального анализа. |

## `app/services/analysis/answer_quality.py`

локальный контроль качества ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnswerQualityIssue` | 20 | одна проблема качества или безопасности ответа. |
| `def` | `to_dict` | 28 | вернуть JSON-ready представление finding для отчётов. |
| `class` | `AnswerQualityReport` | 35 | итоговая оценка качества одного ответа или каталога. |
| `def` | `passed` | 44 | True, если нет error/critical findings. |
| `def` | `should_block_auto_send` | 50 | True, если ответ нельзя отправлять автоматически. |
| `def` | `to_dict` | 55 | вернуть безопасный JSON для логов, docs и тестов. |
| `class` | `AnswerQualityService` | 68 | offline-first валидатор ответов и локального каталога. |
| `def` | `evaluate_answer` | 92 | проверить один ответ перед автоматической отправкой. |
| `def` | `evaluate_catalog` | 127 | проверить сообщения каталога и ссылки intent->response_key. |
| `def` | `_check_secrets` | 157 | найти признаки секретов и токенов в тексте. |
| `def` | `_check_forbidden_claims` | 165 | найти запрещённые обещания и фатальные формулировки. |
| `def` | `_mask` | 174 | замаскировать найденное значение перед записью в отчёт. |
| `def` | `_report` | 182 | посчитать итоговый статус и score по списку findings. |

## `app/services/analysis/answer_trace.py`

трассировка ответа ASTRO AI без раскрытия секретов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnswerTraceStep` | 21 | один безопасный шаг объяснения в цепочке ответа. |
| `def` | `to_dict` | 29 | вернуть JSON-ready шаг без ORM-объектов и секретов. |
| `class` | `AnswerTraceReport` | 41 | полный безопасный trace выбранного ответа. |
| `def` | `ai_used` | 51 | удобный флаг, был ли задействован внешний AI. |
| `def` | `passed` | 57 | trace считается успешным, если ответ можно отправить. |
| `def` | `to_dict` | 62 | вернуть безопасную структуру для docs, API и тестов. |
| `def` | `to_markdown` | 75 | собрать компактный Markdown для runbook-документации. |
| `class` | `AnswerTraceService` | 98 | строит explainable trace поверх AnswerOrchestrator. |
| `def` | `__init__` | 121 | внедрение оркестратора позволяет тестировать trace без сети. |
| `async def` | `trace` | 127 | выполнить ответный pipeline и вернуть безопасную трассировку. |
| `async def` | `trace_many` | 141 | построить несколько trace-отчётов последовательно и предсказуемо. |
| `def` | `_normalize_request` | 149 | привести вход к AnswerRequest и очистить контекст. |
| `def` | `_build_steps` | 172 | собрать человекочитаемые шаги из безопасного delivery plan. |
| `def` | `_safe_context` | 250 | пропустить только безопасные ключи контекста. |
| `def` | `_safe_payload` | 256 | оставить только типы и ID, не копируя персональные поля. |
| `def` | `_redacted_preview` | 262 | вернуть короткий фрагмент текста с маскированием секретов. |
| `def` | `_fingerprint` | 271 | посчитать короткий fingerprint без сохранения исходного текста. |

## `app/services/analysis/base.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnalysisContext` | 10 | контекст анализа сообщения без персональных секретов. |
| `class` | `AnalysisResult` | 26 | единый результат анализа с ИИ и без ИИ. |
| `def` | `is_unknown` | 46 | быстрый флаг, что локальные правила не нашли intent. |

## `app/services/analysis/cache_control.py`

управление runtime-кэшами локального анализа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `clear_analysis_runtime_caches` | 14 | очистить большие in-memory индексы локального анализа. |

## `app/services/analysis/catalog_audit.py`

аудит полноты локального каталога ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CatalogTopicRequirement` | 19 | одно требование к покрытию темы в каталоге ответов. |
| `class` | `CatalogAuditFinding` | 29 | диагностическое замечание аудита каталога. |
| `class` | `ResponseCatalogAuditReport` | 39 | итог аудита локальной базы ответов без секретов. |
| `def` | `is_ready` | 53 | флаг готовности каталога для MVP quality gate. |
| `def` | `to_dict` | 58 | вернуть JSON-ready отчёт для CLI, тестов и админки. |
| `class` | `ResponseCatalogAuditService` | 75 | проверяет полноту и техническую целостность базы ответов. |
| `def` | `__init__` | 97 | принимает каталог для тестов или загружает production JSON. |
| `def` | `audit` | 102 | выполнить полный offline-аудит каталога. |
| `def` | `_searchable_text` | 135 | объединяет тексты, ключи, intent names и regex в один индекс. |
| `def` | `_count_hits` | 146 | считает, сколько обязательных слов темы найдено в каталоге. |
| `def` | `_duplicates` | 152 | возвращает повторяющиеся значения в стабильном порядке. |
| `def` | `_invalid_patterns` | 164 | проверяет компиляцию всех regex-паттернов каталога. |
| `def` | `_findings` | 171 | превращает технические ошибки в понятные рекомендации. |

## `app/services/analysis/composite.py`

единый offline/online анализатор ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CompositeAnalysisRequest` | 24 | нормализованный запрос на любой тип анализа. |
| `class` | `CompositeAnalysisResult` | 41 | общий JSON-ready результат анализа для UI, API и тестов. |
| `def` | `to_dict` | 57 | вернуть результат без ORM-объектов и секретов. |
| `class` | `CompositeAnalysisService` | 76 | координирует анализ сообщений, базы знаний и доменных сущностей. |
| `def` | `__init__` | 85 | внедрение зависимостей делает анализатор удобным для тестов без сети. |
| `async def` | `analyze` | 101 | выполнить выбранный или автоматический сценарий анализа. |
| `def` | `_normalize_request` | 112 | принять dataclass или словарь без доверия к пользовательскому вводу. |
| `def` | `_resolve_kind` | 126 | выбрать безопасный pipeline для auto-режима. |
| `async def` | `_analyze_message` | 138 | проанализировать пользовательский текст через локальный intent-router. |
| `async def` | `_analyze_knowledge` | 166 | ответить через локальную базу знаний и опциональное AI-резюме. |
| `async def` | `_analyze_domain` | 196 | проанализировать заказ/платёж/отчёт/систему локальными правилами. |
| `def` | `_external_ai_allowed` | 217 | центральная защита от случайного OpenAI-вызова. |
| `def` | `_looks_like_question_for_knowledge` | 223 | отличить FAQ/справку от обычного короткого сообщения. |
| `def` | `_safe_metadata` | 250 | пропустить только безопасные поля контекста. |
| `def` | `_int_or_none` | 257 | мягко привести ID к int, не падая на мусорном вводе. |

## `app/services/analysis/domain_analyzer.py`

доменный offline/online анализатор ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DomainSignal` | 22 | один локальный диагностический сигнал анализа. |
| `class` | `DomainAnalysisInput` | 33 | входные данные для анализа любой сущности MVP. |
| `class` | `DomainAnalysisReport` | 46 | нормализованный отчёт анализа для UI, логов и тестов. |
| `def` | `to_dict` | 60 | возвращает JSON-ready словарь без секретов. |
| `class` | `DomainAnalysisService` | 77 | анализирует данные проекта в offline-first режиме. |
| `def` | `__init__` | 107 | provider внедряется в тестах; по умолчанию создаётся лениво. |
| `async def` | `analyze` | 112 | выполняет offline-анализ и опциональное AI-резюме. |
| `def` | `_normalize_input` | 180 | приводит разные входные формы к одному dataclass. |
| `def` | `_offline_signals` | 191 | выбирает набор локальных правил по типу сущности. |
| `def` | `_signals_for_bot` | 216 | проверяет runtime-конфигурацию Telegram-бота. |
| `def` | `_signals_for_user` | 230 | проверяет пользовательский профиль и приватность. |
| `def` | `_signals_for_order` | 242 | проверяет заказ, суммы, связи и lifecycle отчёта. |
| `def` | `_signals_for_payment` | 263 | проверяет платёж, provider и webhook-инварианты. |
| `def` | `_signals_for_report` | 294 | проверяет готовность, качество и безопасность отчёта. |
| `def` | `_signals_for_ai_generation` | 318 | проверяет AI/caching-cost события без обращения к OpenAI. |
| `def` | `_signals_for_system` | 335 | проверяет health/smoke payload системы. |
| `def` | `_bot_consistency_signals` | 348 | проверяет, что связанные сущности принадлежат тому же bot_id. |
| `def` | `_external_ai_allowed` | 361 | единая fail-closed проверка перед AI-резюме. |
| `async def` | `_ai_summary` | 366 | создаёт необязательное пояснение AI поверх локальных сигналов. |
| `def` | `_safe_metadata` | 385 | оставляет только безопасные поля для логов и AI. |
| `def` | `_status` | 395 | нормализует severity-список в общий статус. |
| `def` | `_score` | 405 | считает простой health score для сортировки проблем. |
| `def` | `_summary` | 412 | строит короткое человекочитаемое резюме. |
| `def` | `_decimal` | 420 | безопасно приводит сумму к Decimal для локальных проверок. |
| `def` | `_signal` | 430 | фабрика сигналов, чтобы сообщения были единообразными. |

## `app/services/analysis/dynamic_answer_builder.py`

динамический локальный конструктор ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DynamicAnswer` | 19 | результат локальной сборки ответа без OpenAI. |
| `def` | `to_metadata` | 31 | вернуть безопасные metadata для логов и тестов. |
| `class` | `EntityMatch` | 43 | найденная сущность в пользовательском тексте. |
| `class` | `DynamicAnswerBuilder` | 52 | строит локальный ответ из распознанных сущностей. |
| `def` | `build` | 126 | попробовать собрать ответ из локальных сущностей. |
| `def` | `_collect_matches` | 158 | найти все узнаваемые сущности по локальным словарям. |
| `def` | `_match_dictionary` | 173 | сопоставить текст с одним словарём терминов. |
| `def` | `_resolve_topic` | 189 | выбрать главную тему ответа по сущностям и контексту. |
| `def` | `_confidence` | 214 | оценить уверенность без машинного обучения и сетевых вызовов. |
| `def` | `_entities` | 222 | оставить по одной самой понятной сущности каждого типа. |
| `def` | `_answer_text` | 231 | собрать финальный текст ответа по теме и сущностям. |
| `def` | `_suggest_actions` | 284 | выбрать безопасные UI-действия для динамического ответа. |
| `def` | `_normalize` | 300 | привести ввод к безопасной короткой форме для поиска. |
| `def` | `_term_in_text` | 307 | проверить термин с учётом русских словоформ и границ. |

## `app/services/analysis/incident_analyzer.py`

локальный анализатор инцидентов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `IncidentRule` | 31 | одно локальное правило распознавания инцидента. |
| `class` | `IncidentSignal` | 44 | один найденный сигнал в логах или output команды. |
| `def` | `to_dict` | 55 | сериализовать сигнал без секретов и сырых payloads. |
| `class` | `IncidentAnalysisRequest` | 70 | вход для диагностики одной команды, лога или validation output. |
| `class` | `IncidentAnalysisReport` | 80 | итог диагностики инцидента в безопасном JSON-ready формате. |
| `def` | `to_dict` | 93 | вернуть словарь для docs, tests, API и admin diagnostics. |
| `class` | `IncidentAnalyzerService` | 109 | диагностирует runtime/CI/Docker ошибки offline-first правилами. |
| `def` | `analyze` | 265 | выполнить локальную диагностику текста, команды или словаря. |
| `def` | `_normalize_request` | 291 | привести вход из CLI/API/test к dataclass без доверия к данным. |
| `def` | `_match_rules` | 305 | применить правила и собрать уникальные сигналы. |
| `def` | `_evidence_for_rule` | 330 | найти короткие безопасные строки evidence для одного правила. |
| `def` | `_candidate_lines` | 346 | разбить output на компактные строки для evidence. |
| `def` | `_shorten` | 357 | ограничить длину evidence, чтобы не хранить длинные payloads. |
| `def` | `_sanitize` | 365 | удалить секреты из логов до анализа и сериализации. |
| `def` | `_safe_context` | 374 | оставить только безопасные context-поля для metadata. |
| `def` | `_max_severity` | 381 | вычислить максимальную серьёзность найденных сигналов. |
| `def` | `_summary` | 391 | собрать человекочитаемое summary диагностики. |
| `def` | `_ai_skipped_reason` | 400 | объяснить, почему OpenAI не нужен для диагностики. |

## `app/services/analysis/knowledge_base.py`

локальная база знаний ASTRO AI для ответов без OpenAI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ExternalSummaryProvider` | 79 | минимальный контракт внешнего AI-резюме для тестов и адаптеров. |
| `async def` | `summarize` | 82 | вернуть краткое пояснение, не меняя локальное решение. |
| `class` | `KnowledgeBaseHit` | 87 | один найденный ответ локальной базы знаний. |
| `class` | `KnowledgeBaseAnswer` | 99 | итог поиска по базе знаний без обязательного OpenAI. |
| `class` | `CatalogCoverageReport` | 112 | отчёт о полноте локального каталога ответов. |
| `class` | `KnowledgeBaseRule` | 125 | Держит шаблоны правила и токены для оценки совпадений. |
| `class` | `KnowledgeBaseIndex` | 134 | кэшированный индекс ответов, токенов и regex-правил каталога. |
| `def` | `_trim_knowledge_index_cache` | 150 | не даёт тестам накопить десятки больших regex-index объектов. |
| `def` | `_knowledge_cache_key` | 157 | формирует ключ кэша индекса по объекту и размеру каталога. |
| `def` | `_build_index` | 163 | строит token/regex индекс один раз для большого каталога. |
| `class` | `LocalKnowledgeBaseService` | 223 | поиск и аудит локальной базы ответов. |
| `def` | `__init__` | 231 | подготовить каталог, intent router и ссылочные множества. |
| `def` | `_get_index` | 237 | Собирает индекс мягкого поиска только при первом обращении. |
| `async def` | `prepare_search` | 245 | Подготавливает мягкий поиск в фоне при запуске Telegram. |
| `def` | `search` | 250 | найти наиболее близкие локальные ответы без OpenAI. |
| `def` | `_ranked_rule_candidates` | 323 | выбрать regex/intents кандидаты через самые редкие токены. |
| `def` | `_ranked_message_candidates` | 344 | выбрать message candidates через редкие токены. |
| `async def` | `answer` | 359 | вернуть безопасный ответ, с AI-резюме только при явном разрешении. |
| `def` | `audit_coverage` | 404 | проверить, покрывает ли каталог ключевые темы MVP. |
| `def` | `_external_ai_allowed` | 428 | единая защита от случайного сетевого AI-вызова. |
| `def` | `_safe_pattern_match` | 439 | отсекает regex-совпадения, начавшиеся внутри слова. |
| `def` | `_normalize_full_index` | 457 | нормализовать большой служебный индекс без обрезки. |
| `def` | `_normalize` | 463 | привести текст к виду, удобному для regex и token-search. |
| `def` | `_tokens` | 469 | получить значимые поисковые токены длиной от трёх символов. |
| `def` | `_remember_best` | 479 | хранить лучший вариант ответа для одного response_key. |

## `app/services/analysis/message_analyzer.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MessageAnalysisService` | 21 | безопасный анализатор произвольного текста пользователя. |
| `def` | `__init__` | 30 | подготавливает regex-router, мягкий поиск и optional AI provider. |
| `async def` | `analyze_text` | 51 | анализирует текст без автоматического обращения в OpenAI. |
| `def` | `_unknown_result` | 172 | собирает единый offline fallback без дублирования логики. |
| `def` | `_external_ai_allowed` | 199 | единая проверка, чтобы случайно не сделать live-вызов. |
| `def` | `_suggest_actions` | 204 | сопоставляет локальный intent с безопасными UI-действиями. |
| `def` | `_system_prompt` | 217 | — |
| `def` | `_user_prompt` | 225 | собрать prompt для внешнего AI только после редакции PII. |
| `def` | `_safe_context` | 242 | оставляет только служебные поля, безопасные для логов/AI. |
| `def` | `_parse_ai_payload` | 253 | мягко читает JSON, а при ошибке возвращает текст как ответ. |
| `def` | `_prepare_telegram_analyzer` | 269 | Запускает одну сборку локального анализатора для Telegram. |
| `async def` | `get_telegram_analyzer` | 278 | Уводит первое чтение каталога и подготовку правил в рабочий поток. |
| `def` | `clear_telegram_analyzer` | 284 | Освобождает ссылку на анализатор при сбросе кэшей. |

## `app/services/analysis/readiness.py`

self-check готовности offline/online анализа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnalysisReadinessCase` | 24 | один контрольный пример для offline-answer проверки. |
| `def` | `to_dict` | 33 | сериализует кейс без персональных данных. |
| `class` | `AnalysisReadinessFinding` | 46 | одна проблема готовности анализа или локального каталога. |
| `def` | `to_dict` | 54 | вернуть finding в JSON-ready формате. |
| `class` | `AnalysisReadinessReport` | 66 | итог self-check анализа для docs, CI и админской диагностики. |
| `def` | `to_dict` | 82 | сериализует отчёт без секретов и PII. |
| `class` | `AnalysisReadinessService` | 101 | проверяет, что анализатор готов работать с AI и без AI. |
| `def` | `__init__` | 110 | внедряет зависимости для быстрых unit-тестов без сети. |
| `async def` | `build_report` | 125 | выполнить полный локальный self-check анализа. |
| `def` | `_check_catalog_counts` | 188 | проверяет минимальный размер локального каталога ответов. |
| `async def` | `_run_cases` | 198 | прогоняет контрольные фразы через AnswerOrchestrator без AI. |
| `def` | `default_readiness_cases` | 243 | базовые фразы, которые система обязана закрывать без OpenAI. |

## `app/services/analysis/response_database_completeness.py`

аудит полноты локальной базы ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CompletenessTopicResult` | 18 | результат проверки одной группы терминов каталога. |
| `def` | `passed` | 27 | тема считается покрытой, если нет пропусков. |
| `def` | `to_dict` | 32 | сериализовать тему для JSON-документации. |
| `class` | `ResponseDatabaseCompletenessReport` | 45 | итоговый отчёт полноты локального каталога. |
| `def` | `passed` | 54 | общий статус аудита полноты. |
| `def` | `covered_topics` | 60 | количество полностью покрытых тематических групп. |
| `def` | `to_dict` | 65 | вернуть JSON-ready payload отчёта. |
| `class` | `ResponseDatabaseCompletenessService` | 79 | измеряет практическую широту response catalog. |
| `def` | `__init__` | 182 | каталог можно внедрить для unit-тестов. |
| `def` | `evaluate` | 187 | проверить все обязательные тематические группы. |
| `def` | `_catalog_index` | 202 | собрать один нормализованный текстовый индекс каталога. |
| `def` | `_evaluate_topic` | 214 | проверить одну тему через substring-поиск. |

## `app/services/analysis/scenario_matrix.py`

полная матрица готовых сценариев ответа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AnswerScenario` | 48 | один готовый сценарий ответа без секретов и PII. |
| `def` | `to_dict` | 66 | сериализует сценарий для JSON-документации и тестов. |
| `class` | `AnswerScenarioMatrixReport` | 88 | агрегированный отчёт по полноте сценарной матрицы. |
| `def` | `passed` | 100 | true, если обязательные оси сценариев присутствуют. |
| `def` | `to_dict` | 105 | вернуть JSON-ready отчёт без ORM и секретов. |
| `class` | `AnswerScenarioMatrixService` | 120 | строит и выбирает локальные сценарии ответов. |
| `def` | `__init__` | 128 | подключает каталог ответов, чтобы брать готовые тексты. |
| `def` | `build_matrix` | 133 | построить полную локальную матрицу сценариев. |
| `def` | `select_scenario` | 143 | выбрать наиболее подходящий сценарий без генеративного AI. |
| `def` | `audit_matrix` | 165 | проверить наличие всех обязательных осей сценариев. |
| `def` | `_iter_matrix` | 193 | лениво перебирает все комбинации сценарной матрицы. |
| `def` | `_make_scenario` | 205 | создать один сценарий из осей и безопасных правил. |
| `def` | `_intent_family` | 253 | свести конкретный intent к устойчивой семье сценариев. |
| `def` | `_response_key` | 282 | подобрать ключ каталога от частного к общему. |
| `def` | `_fallback_text` | 312 | локальный fallback, если точного ключа нет в JSON-каталоге. |
| `def` | `_actions_for` | 323 | выбрать действия UI без изменения состояния системы. |

## `app/services/analysis/scenario_planner.py`

сценарный планировщик ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ScenarioStep` | 19 | один следующий шаг для UI, Telegram или оператора. |
| `def` | `to_dict` | 30 | вернуть шаг в JSON-ready формате без секретов. |
| `class` | `ScenarioPlan` | 45 | полный план обработки одного обращения. |
| `def` | `next_step` | 57 | главный шаг с минимальным priority. |
| `def` | `needs_human_support` | 63 | true, если хотя бы один шаг требует оператора. |
| `def` | `to_dict` | 68 | сериализовать план для API, smoke scripts и тестов. |
| `class` | `ScenarioPlanner` | 84 | строит операционный сценарий после анализа обращения. |
| `def` | `__init__` | 92 | внедрение оркестратора позволяет тестировать без сети. |
| `async def` | `plan_for_request` | 97 | выполнить анализ и сразу построить сценарный план. |
| `def` | `plan_from_delivery` | 103 | построить сценарий из готового плана ответа. |
| `def` | `plan_from_domain_report` | 120 | построить сценарий исправления по доменному отчёту. |
| `def` | `_steps_from_delivery` | 145 | перевести UI-actions и intent в конкретные шаги. |
| `def` | `_step_for_action` | 168 | локальная таблица action -> понятный следующий шаг. |
| `def` | `_step_for_signal` | 243 | переводит локальный diagnostic signal в remediation step. |

## `app/services/analysis/system_quality_manifest.py`

итоговый quality-manifest проекта ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `QualityGateStatus` | 24 | описание одной обязательной проверки качества. |
| `def` | `to_dict` | 33 | сериализовать quality gate для JSON/Markdown. |
| `class` | `RequirementTrace` | 46 | трассировка требования пользователя к файлам и проверкам. |
| `def` | `to_dict` | 54 | вернуть trace без секретов и runtime-объектов. |
| `class` | `SystemQualityManifest` | 66 | итоговый отчёт о качестве проекта без live API-вызовов. |
| `def` | `to_dict` | 88 | сериализовать manifest для docs/system_quality_manifest.json. |
| `class` | `SystemQualityManifestService` | 113 | строит self-contained manifest без Docker и live API. |
| `def` | `__init__` | 121 | принимает корень проекта, чтобы тесты могли использовать tmp fixtures. |
| `async def` | `build_manifest` | 126 | собрать manifest из файловой системы, настроек и readiness-check. |
| `def` | `_count_files` | 156 | посчитать файлы в нескольких папках, если они существуют. |
| `def` | `_docs_index` | 166 | вернуть список ключевых документов, которые должны быть в релизе. |
| `def` | `_quality_gates` | 183 | описать команды, которые должны проходить перед релизом. |
| `def` | `_requirement_traces` | 200 | связать повторяющиеся требования пользователя с проверяемыми артефактами. |
| `def` | `_readiness_payload` | 238 | прочитать готовый readiness JSON или построить fallback. |

## `app/services/astro/__init__.py`

## `app/services/astro/base.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AstroChartData` | 11 | — |
| `def` | `to_dict` | 23 | — |
| `class` | `AstroCalculator` | 28 | — |
| `async def` | `calculate_birth_chart` | 31 | — |
| `async def` | `calculate_solar_return` | 36 | — |
| `async def` | `calculate_relationship_context` | 41 | — |
| `async def` | `calculate_child_context` | 46 | — |
| `async def` | `build_report_context` | 51 | — |
| `async def` | `calculate` | 55 | — |

## `app/services/astro/calculator.py`

## `app/services/astro/chart.py`

Геометрия натальной карты, домов и угловых аспектов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `zodiac_position` | 18 | Классифицирует долготу по тропическому зодиаку. |
| `def` | `ascendant_longitude` | 28 | Находит восточное пересечение эклиптики и геометрического горизонта. |
| `def` | `whole_sign_houses` | 44 | Назначает первый дом знаку асцендента целиком, затем отсчитывает остальные. |
| `def` | `angular_separation` | 54 | Возвращает меньший угол между двумя долготами. |
| `def` | `longitude_aspect` | 59 | Возвращает ближайший мажорный аспект с явно заданными орбами. |
| `def` | `natal_aspects` | 69 | Сводит рассчитанные натальные аспекты от наиболее точного. |

## `app/services/astro/daily_practice_journal.py`

Сохраняет дневное наблюдение и его исходную практику для Mini App и Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DailyPracticeNoteConflict` | 18 | Запись обновлена после открытия редактора. |
| `class` | `DailyPracticeWeek` | 23 | Хранит календарные границы, наблюдения и переходы для одной анкеты. |
| `def` | `available_days` | 38 | Считает прошедшие дни недели, начиная с доступной даты анкеты. |
| `def` | `review_month` | 43 | Выбирает месяц последней записи этой календарной недели. |
| `async def` | `daily_practice_week` | 48 | Читает местную календарную неделю и даты соседних недель с наблюдениями. |
| `async def` | `save_daily_practice_note` | 81 | Обновляет запись под блокировкой анкеты, взятой вызывающим кодом. |

## `app/services/astro/ephemeris.py`

Локальные эфемериды для отчёта по дате и местному времени рождения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_birth_zone` | 43 | Использует сохранённую зону или однозначно находит её по городу. |
| `def` | `_birth_date` | 57 | Читает дату анкеты независимо от наличия точного времени. |
| `def` | `birth_time_utc` | 65 | Переводит местное время рождения в UTC с историческими правилами IANA. |
| `def` | `birth_profile_context` | 84 | Передаёт расчётам географию анкеты и сохранённый выбор смещения. |
| `def` | `validate_birth_chart` | 95 | Проверяет, позволяет ли анкета рассчитать полную карту или карту по дате. |
| `def` | `_date_only_chart` | 103 | Оставляет только знаки, устойчивые на протяжении местной даты рождения. |
| `def` | `_astronomy_time` | 147 | Готовит точное время UTC для астрономической библиотеки. |
| `def` | `_positions` | 155 | Собирает долготы десяти объектов в одной системе координат. |
| `def` | `birth_coordinates` | 160 | Получает координаты сохранённого или однозначно найденного города. |
| `def` | `_chart` | 174 | Возвращает положения, аспекты и, при наличии места, Асцендент и дома. |
| `def` | `_solar_time` | 192 | Ищет возврат Солнца к натальной долготе в интервале вокруг дня рождения. |
| `def` | `solar_return` | 199 | Рассчитывает следующее или выбранное солнечное возвращение. |
| `def` | `_transits` | 225 | Сопоставляет натальные долготы с положениями на 00:00 UTC дня отчёта. |
| `def` | `solar_cycle_calendar` | 238 | Считает транзиты между двумя солнечными возвращениями по сохранённой карте. |
| `def` | `natal_ephemeris` | 245 | Рассчитывает натальную карту и нужные выбранному продукту данные. |
| `def` | `compare_birth_times` | 297 | Сравнивает три физических момента вокруг выбранного местного времени. |
| `def` | `_chart_time_comparison` | 305 | Сравнивает карты вокруг разрешённого момента и использует готовый центральный снимок. |
| `def` | `_transit_observation` | 333 | Готовит упражнение и проверяемый момент для карточки и дневника. |
| `def` | `personal_transit_observation` | 346 | Восстанавливает упражнение по сохранённому моменту и точной карте анкеты. |
| `def` | `weekly_transits` | 358 | Сравнивает движение планет за выбранный период с натальной картой. |
| `def` | `monthly_transit_highlights` | 391 | Показывает короткий список точных транзитов для личного обзора. |
| `def` | `report_chart_data` | 413 | Сохраняет для PDF рассчитанные положения без копии исходной анкеты. |
| `def` | `chart_for_pdf` | 419 | Сохраняет все рассчитанные аспекты для тематических практик и читалки. |

## `app/services/astro/geocoding.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `geocode_birth_city` | 18 | — |

## `app/services/astro/interpretation.py`

Подбор вопросов по рассчитанной карте и теме продукта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `aspect_observation` | 198 | Связывает короткую пробу с измеримыми наблюдениями для обеих точек. |
| `def` | `placement_practice` | 213 | Связывает упражнение с существующим положением, сохраняя его источник. |
| `def` | `solar_house_focus` | 231 | Возвращает тему дома Солнца только при рассчитанном горизонте. |
| `def` | `aspect_practice` | 242 | Берёт наиболее точный рассчитанный аспект между точками по теме. |
| `def` | `reflection_questions` | 255 | Выбирает упражнения из совпавших астрологических ориентиров. |
| `def` | `mini_observations` | 266 | Задаёт три вопроса и подписывает только доступные положения карты. |
| `def` | `mini_week_trial` | 288 | Подбирает один приём старта и одинаковый замер для двух похожих задач. |

## `app/services/astro/local_birth_time.py`

Проверка местных даты и времени по историческим правилам IANA.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `BirthTimeOption` | 11 | Смещение и подпись для выбора при повторе местного времени. |
| `class` | `BirthTimeSelectionError` | 18 | Возвращает поле для исправления и допустимые смещения, если они известны. |
| `def` | `__init__` | 21 | Сохраняет допустимые варианты и поле анкеты. |
| `def` | `load_birth_zone` | 28 | Загружает исторические правила часового пояса города. |
| `def` | `format_utc_offset` | 36 | Форматирует смещение, включая секунды у некоторых исторических зон. |
| `def` | `birth_day_utc` | 45 | Возвращает границы местной даты и обнаруживает целиком пропущенный день. |
| `def` | `resolve_birth_time` | 57 | Сверяет оба варианта местного времени обратным переводом из UTC. |

## `app/services/astro/locations.py`

Поиск места рождения в локальном наборе GeoNames с уточнением страны и региона.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `_City` | 84 | Поля для поиска и расчёта без хранения исходных списков псевдонимов. |
| `class` | `_Directory` | 97 | Сопоставляет идентификаторы и нормализованные названия GeoNames. |
| `class` | `BirthPlace` | 106 | Одна запись справочника с географическими координатами и зоной IANA. |
| `def` | `label` | 119 | Формирует подпись, по которой можно различить одноимённые города. |
| `def` | `telegram_label` | 126 | Сохраняет координаты в длине кнопки при совпадающей подписи. |
| `def` | `_coordinates_label` | 134 | Различает места с одинаковым названием в одном регионе. |
| `class` | `PlaceSelectionError` | 139 | Предлагает варианты справочника, когда город нужно уточнить. |
| `def` | `__init__` | 142 | Прикрепляет к ошибке только варианты для исходного запроса. |
| `def` | `_regions` | 149 | Читает локальный снимок административных регионов GeoNames. |
| `def` | `_normalize` | 154 | Приводит названия и сокращения к сопоставимому виду. |
| `def` | `_qualifier` | 160 | Нормализует распространённые русские обозначения региона. |
| `def` | `_load_directory` | 169 | Читает набор cities500 один раз и строит индекс по точным названиям. |
| `def` | `_build_directory` | 181 | Собирает исходный справочник на машине сборки или при обычном запуске. |
| `def` | `_directory` | 217 | Не дублирует загрузку большого справочника при одновременных запросах. |
| `def` | `warm_birth_place_index` | 223 | Готовит офлайн-поиск к первому запросу анкеты. |
| `def` | `_to_place` | 228 | Формирует результат, сохраняя точные координаты и зону выбранной записи. |
| `def` | `birth_place_by_id` | 238 | Получает выбранный город по неизменяемому идентификатору справочника. |
| `def` | `find_birth_places` | 245 | Ищет точное название или псевдоним и учитывает уточнения после запятой. |
| `def` | `select_birth_place` | 280 | Выбирает однозначное место или возвращает варианты для уточнения. |

## `app/services/astro/mock_calculator.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MockAstroCalculator` | 21 | — |
| `async def` | `calculate_birth_chart` | 23 | — |
| `async def` | `calculate_solar_return` | 42 | — |
| `async def` | `calculate_relationship_context` | 57 | — |
| `async def` | `calculate_child_context` | 70 | — |
| `async def` | `build_report_context` | 85 | — |
| `async def` | `calculate` | 107 | — |
| `def` | `_input` | 111 | — |
| `def` | `_chart` | 125 | — |
| `def` | `_stringify` | 154 | — |

## `app/services/astro/numerology.py`

Рассчитывает числа по дате рождения и предлагает практики для наблюдения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_reduce` | 236 | Складывает цифры, сохраняя мастер-числа при расчёте жизненного пути. |
| `def` | `_cycle_formula` | 243 | Показывает исходные числа, их сумму и итог сведения. |
| `def` | `_number_with_formula` | 249 | Возвращает число периода и видимый читателю расчёт. |
| `def` | `_personal_year_practice` | 256 | Связывает формулу конкретного года с шагом и вопросом для сверки. |
| `def` | `personal_year_cycle` | 264 | Выстраивает последовательность от 1 до 9 вокруг календарного года анкеты. |
| `def` | `personal_practice_zone` | 277 | Использует UTC, когда в анкете нет действующего часового пояса. |
| `def` | `personal_month_practice` | 285 | Считает одну месячную практику по тем же правилам, что и годовой план. |
| `def` | `recent_day_practices` | 301 | Рассчитывает практики с сегодняшнего дня и за шесть предыдущих дней в поясе анкеты. |
| `def` | `numerology_snapshot` | 322 | Сохраняет число дня рождения, жизненный путь и месяцы по часовому поясу анкеты. |
| `def` | `personal_month_plan` | 369 | Возвращает текущий месяц и практики, включая открытый исторический период. |
| `def` | `month_review_day` | 388 | Возвращает последний календарный день выбранного месяца. |
| `def` | `_pair_month` | 394 | Подбирает вопрос участника пары по числу его личного месяца. |
| `def` | `following_month_ordinals` | 405 | Проверяет три исходных периода и возвращает ещё девять пар года и индекса месяца. |
| `def` | `saved_report_year_formulas` | 423 | Берёт опубликованные формулы года из исходных месяцев одного участника. |
| `def` | `personal_month_from_year` | 435 | Считает число месяца по сохранённому числу личного года, без даты рождения. |
| `def` | `pair_following_months` | 451 | Продолжает прежний план из трёх месяцев без обращения к анкетам. |
| `def` | `pair_numerology_snapshot` | 473 | Сохраняет двенадцать месяцев с исходными формулами обеих анкет. |
| `def` | `person` | 485 | Оставляет расчёт жизненного пути и личного года. |

## `app/services/astro/personal_month_journal.py`

Читает и сохраняет личный дневник для Telegram и Mini App.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PersonalMonthNoteConflict` | 30 | Другой редактор уже сохранил свою версию этой записи. |
| `def` | `_local_day` | 34 | Определяет сегодня в часовом поясе анкеты. |
| `def` | `month_note_practice` | 39 | Возвращает исходный расчёт записи при наличии предусмотренных полей. |
| `def` | `month_note_practice_text` | 50 | Форматирует сохранённое упражнение для сообщения или выгрузки. |
| `async def` | `recent_daily_note_months` | 61 | Добавляет месяцы с дневными записями в список редактора личного месяца. |
| `async def` | `personal_month_daily_notes` | 74 | Читает наблюдения только за выбранный месяц по местным датам анкеты. |
| `def` | `personal_month_daily_excerpt` | 90 | Подписывает цитату по дате в том же формате, что использовал редактор Mini App. |
| `def` | `personal_month_daily_draft` | 96 | Составляет итог для просмотра и привязывает подтверждение к обеим редакциям. |
| `def` | `_month_reference_view` | 109 | Показывает заметку вместе с упражнением, сохранённым при записи. |
| `async def` | `personal_month_comparison_source` | 122 | Открывает именно тот предыдущий месяц, который выбрал владелец. |
| `async def` | `personal_month_references` | 140 | Находит последнюю запись и последнее наблюдение по той же теме у одной анкеты. |
| `async def` | `personal_year_review` | 172 | Связывает годы цикла с месяцами, где у владельца уже есть наблюдения. |
| `async def` | `personal_year_month_comparison` | 228 | Сравнивает две месячные записи выбранного года той же анкеты. |
| `async def` | `save_personal_month_note` | 262 | Сохраняет запись после проверки версии под блокировкой анкеты. |

## `app/services/astro/personal_month_reminders.py`

Планирует одну добровольную сверку личного месяца для владельца анкеты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_delivery_enabled` | 26 | Проверяет, включены ли напоминания и отправка в Telegram. |
| `async def` | `personal_month_reminder_view` | 31 | Показывает состояние одной даты сверки по часовому поясу анкеты. |
| `async def` | `set_personal_month_reminder` | 51 | Меняет согласие под блокировкой анкеты, сохраняя отметку попытки. |
| `async def` | `_target` | 73 | Проверяет согласие, владельца и дневник под теми же блокировками, что запись итога. |
| `async def` | `_claim` | 100 | Фиксирует попытку до обращения к Telegram, в том числе при двух обходах очереди. |
| `async def` | `deliver_personal_month_reminders` | 112 | Отправляет одну сверку за месяц только после согласия владельца анкеты. |

## `app/services/astro/personal_year_reflections.py`

Сохраняет итог года и следующий шаг в личном дневнике анкеты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PersonalYearReflectionConflict` | 16 | Итог уже изменился в другом редакторе. |
| `def` | `year_reflection_view` | 20 | Возвращает сохранённый текст и формулу, на которой был основан итог. |
| `async def` | `personal_year_reflections` | 26 | Читает итоги только выбранной анкеты для архива или выгрузки. |
| `async def` | `save_personal_year_reflection` | 36 | Сохраняет оба поля под блокировкой анкеты и проверяет редакцию владельца. |
| `def` | `year_reflection_export_text` | 64 | Выгружает итог и следующий шаг вместе с исходной формулой по выбору владельца. |

## `app/services/astro/planet_stations.py`

Календарь видимого движения и смены тропических знаков.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PlanetStation` | 22 | Момент, в который начинается ретроградное или прямое движение. |
| `def` | `direction` | 30 | Называет направление движения после события. |
| `class` | `PlanetSignChange` | 36 | Пересечение границы знаков при видимом движении с Земли. |
| `class` | `StationCalendar` | 47 | Видимое движение в 30-дневном окне по UTC. |
| `def` | `_sign_crossings` | 57 | Находит границы между отсчётами, включая переходы до и после разворота. |
| `def` | `_month_motion` | 91 | Переиспользует отсчёты долготы для разворотов и переходов в знаки. |
| `def` | `longitude` | 99 | Вычисляет геоцентрическую долготу выбранного тела на момент UTC. |
| `def` | `station_calendar` | 114 | Подбирает события от заданного момента до конца следующих 30 суток. |

## `app/services/astro/positions.py`

Геоцентрические долготы и видимое движение небесных тел.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `planet_calculation` | 18 | Плутон в Astronomy Engine 2.1.19 публикует сегмент кэша до конца его заполнения. |
| `class` | `LongitudeStation` | 24 | Экстремум долготы и направление движения после него. |
| `def` | `planet_longitude` | 32 | Возвращает видимую геоцентрическую долготу планеты. |
| `def` | `_planet_longitudes` | 39 | Возвращает долготы планет и Плутона на один момент. |
| `def` | `body_longitudes` | 44 | Возвращает долготы в градусах в плоскости эклиптики даты. |
| `def` | `unwrap_longitude` | 53 | Переносит долготу на ближайший к опорному оборот. |
| `def` | `next_moon_sign_boundary` | 58 | Возвращает момент перехода Луны и долготу границы в пределах интервала. |
| `def` | `distance` | 62 | Сохраняет непрерывность угла на переходе через нулевую долготу. |
| `def` | `longitude_track` | 70 | Снимает долготу по суткам и уточняет развороты до минуты расчётного времени. |
| `def` | `planet_retrograde_status` | 101 | Определяет видимое направление движения по долготе вокруг момента расчёта. |

## `app/services/astro/relationship.py`

Сравнивает две рассчитанные карты и подбирает темы для разговора.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `pair_exercise_cards` | 130 | Берёт из отчёта только название упражнения и собирает карточку из общей программы. |
| `def` | `_pair_perspectives` | 139 | Даёт каждому свой вопрос по позиции из его карты и предлагает совместную пробу. |
| `def` | `_comparison_basis` | 155 | Описывает сохранённую строку сравнения для карточки упражнения. |
| `def` | `pair_practice_evidence` | 163 | Привязывает каждое сохранённое упражнение к его строке и долготам из снимка. |
| `def` | `_comparison_practices` | 193 | Превращает до трёх разных сопоставлений в практику с наблюдаемым итогом. |
| `def` | `compare_birth_charts` | 216 | Возвращает вторую карту и проверяемые сопоставления для PDF. |

## `app/services/astro/sky.py`

Положения небесных тел, ближайшие лунные фазы и смена знака Луны.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `LunarEvent` | 54 | Одна основная фаза и момент её наступления в UTC. |
| `class` | `MoonSignChange` | 63 | Момент входа Луны в следующий сектор тропического зодиака. |
| `class` | `LunarDay` | 71 | Снимок Луны на местный полдень, если календарная дата существовала. |
| `class` | `LunarMonth` | 82 | Дневные снимки, основные фазы и смены знака Луны за местный месяц. |
| `class` | `SkyPosition` | 91 | Долгота и знак небесного тела, признак ретроградности для планет и Плутона. |
| `class` | `Twilight` | 101 | Переходы через заданную высоту центра Солнца за местные сутки. |
| `class` | `PlanetDay` | 110 | Местные восходы и заходы за сутки, включая дни без пересечений. |
| `class` | `Daylight` | 120 | События у горизонта и световой день за местные сутки. |
| `class` | `HorizonPosition` | 135 | Направление от севера и угловая высота центра объекта в градусах. |
| `class` | `SkySnapshot` | 144 | Геоцентрический снимок на один момент и ближайшие основные фазы. |
| `def` | `parse_sky_day` | 162 | Проверяет календарную дату для снимка неба и личных транзитов. |
| `def` | `sky_event_query` | 173 | Формирует ссылку на общие положения по минуте события в UTC. |
| `def` | `sky_aspect_comparison_query` | 183 | Открывает два снимка и выделяет именно точки рассчитанного аспекта. |
| `def` | `_astronomy_time` | 200 | Переводит момент UTC в представление Astronomy Engine. |
| `def` | `_moon_phase` | 205 | Определяет четверть цикла, освещённость и расстояние между центрами. |
| `def` | `_moon_quarters` | 213 | Последовательно вычисляет основные фазы, начиная с заданного момента. |
| `def` | `_next_moon_sign_change` | 222 | Ищет ближайшее пересечение границы знака по долготе Луны. |
| `def` | `lunar_month` | 232 | Считает снимки на полдень и распределяет точные фазы по местным месяцам. |
| `def` | `_horizon_crossings` | 269 | Ищет все пересечения одной направленности, в том числе за длинные местные сутки. |
| `def` | `_planet_day` | 289 | Собирает пересечения горизонта и отмечает объекты без восхода и захода. |
| `def` | `daylight_for_place` | 310 | Считает события у открытого горизонта по координатам и местной дате. |
| `def` | `_daylight_for_local_day` | 317 | Переиспользует дневной расчёт при смене времени снимка в том же городе. |
| `def` | `_horizon_positions` | 357 | Считает положения для наблюдателя в городе без учёта преломления света. |
| `def` | `sky_snapshot` | 371 | Считает снимок на один момент и местный горизонт, если задан город. |

## `app/services/astro/sky_year.py`

Годовой календарь астрономических событий по UTC.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SkyYearEvent` | 50 | Расчётный момент события годового календаря. |
| `class` | `LocalSolarEvent` | 60 | Местный максимум, доля закрытого диска и положение Солнца над горизонтом. |
| `class` | `LocalSolarCalendar` | 70 | Солнечные затмения для координат выбранного города. |
| `class` | `SkyYear` | 79 | Все события календарного года по UTC, упорядоченные по времени. |
| `def` | `_opposition_distance` | 88 | Возвращает возрастающее отклонение от 180° вблизи противостояния. |
| `def` | `_planet_oppositions` | 93 | Находит противостояния в пределах года по видимым геоцентрическим долготам. |
| `def` | `_inner_planet_elongations` | 110 | Находит наибольшие видимые углы между Меркурием или Венерой и Солнцем. |
| `def` | `sky_year` | 130 | Считает смены сезонов, максимумы затмений и события для наблюдения планет. |
| `def` | `local_solar_calendar` | 160 | Ищет солнечные затмения, хотя бы часть которых видна по расчёту для города. |

## `app/services/astro/solar_options.py`

Проверка и фиксация параметров солнечного возвращения при оформлении заказа.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SolarSelection` | 19 | Выбор пользователя до поиска города и преобразования в параметры заказа. |
| `def` | `solar_year_limits` | 27 | Поддерживает завершённые циклы и ближайшие десять календарных лет. |
| `def` | `validate_solar_year` | 32 | Проверяет год цикла относительно возраста анкеты и доступного горизонта. |
| `def` | `_selected_solar_return` | 40 | Находит момент возвращения и карту, используя координаты будущего заказа. |
| `def` | `resolve_solar_options` | 79 | Фиксирует выбранный год, координаты и зону в параметрах будущего отчёта. |
| `def` | `_solar_location_card` | 85 | Показывает местное время и тему дома Солнца без выдачи полного отчёта. |
| `def` | `compare_solar_locations` | 97 | Сравнивает выбранное место и место рождения на одном солнечном возвращении. |

## `app/services/astro/timezone.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `infer_timezone` | 6 | — |

## `app/services/astro/transit_calendar.py`

Календари аспектов к точкам натальной карты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `closest_current_aspect` | 83 | Ищет ближайший мажорный аспект к пяти точкам карты на один момент. |
| `def` | `_station_tracks` | 100 | Объединяет суточные отсчёты и развороты для поиска транзитов. |
| `def` | `_aspect_crossings` | 106 | Уточняет пересечения долготы с углами аспектов до минуты расчётного времени. |
| `def` | `_body_longitude` | 141 | Переиспользует геоцентрическую долготу тела на точный момент UTC между календарями. |
| `def` | `_body_crossings` | 149 | Сопоставляет долготу планеты с выбранными точками карты. |
| `def` | `build_transit_calendar` | 156 | Подбирает до трёх рассчитанных дат для каждого квартала соляра. |
| `def` | `local_time` | 169 | Переводит рассчитанный момент в часовой пояс соляра. |
| `def` | `_local_midnight` | 201 | Переводит начало местного дня в момент UTC для расчёта. |
| `def` | `build_weekly_calendar` | 207 | Выбирает до четырёх моментов точных аспектов в разные дни недели. |
| `def` | `build_month_highlights` | 212 | Возвращает до трёх точных аспектов на разные дни выбранного месяца. |
| `def` | `_personal_events` | 217 | Выбирает до четырёх ближайших точных аспектов на разные местные даты. |
| `def` | `_closest_long_aspect` | 247 | Ищет ближайший подход к точному углу в периоде без пересечений. |
| `def` | `personal_calendar_periods` | 271 | Группирует ближайшие даты по неделям или по трём периодам в 28 дней. |
| `def` | `build_finance_calendar` | 291 | Выбирает до одной даты для каждого из четырёх периодов ближайших 30 дней. |

## `app/services/astro/transit_practice.py`

Короткие наблюдения для аспектов к личным точкам карты.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `transit_practice` | 117 | Подбирает действие и критерий наблюдения по натальной точке и типу аспекта. |
| `def` | `transit_practice_text` | 123 | Готовит общий текст карточки для Telegram и календаря. |

## `app/services/bot_flow.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TelegramUserData` | 39 | — |
| `class` | `BirthProfileInput` | 51 | — |
| `async def` | `birth_profile_fields` | 62 | Проверяет анкету и приводит место и время к параметрам записи или предпросмотра. |
| `class` | `MiniReportResult` | 101 | — |
| `def` | `birth_profile` | 109 | — |
| `def` | `mini_report` | 114 | — |
| `class` | `ProductOrderResult` | 120 | — |
| `class` | `BotFlowService` | 130 | — |
| `def` | `__init__` | 134 | — |
| `async def` | `upsert_user` | 143 | — |
| `async def` | `create_birth_profile` | 156 | — |
| `async def` | `create_birth_profile_and_mini_report` | 169 | — |
| `async def` | `generate_free_mini_report` | 192 | — |
| `async def` | `list_paid_products` | 208 | — |
| `async def` | `create_order_and_payment` | 213 | — |
| `async def` | `list_user_reports` | 299 | — |

## `app/services/bots/__init__.py`

## `app/services/bots/appearance.py`

Оформление Telegram, Mini App и сайта для одного бота.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `Appearance` | 17 | Изображение и подписи для предпросмотра в панели управления. |
| `async def` | `interface_theme` | 35 | Возвращает разрешённую тему, включая случай повреждённой настройки. |
| `async def` | `save_theme` | 46 | Сохраняет только выбор оформления в транзакции администратора. |
| `def` | `welcome_art` | 62 | Сохраняет исходную открытку для классической темы и при отсутствии файла. |

## `app/services/bots/bot_manager.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TelegramUpdateHandlingResult` | 38 | — |
| `class` | `BotManager` | 48 | — |
| `def` | `__init__` | 58 | — |
| `async def` | `refresh` | 71 | — |
| `def` | `polling_active` | 92 | Показывает, что задача получения обновлений этого бота ещё выполняется. |
| `async def` | `start_polling` | 97 | — |
| `async def` | `_run_polling_for_bot` | 128 | Повторяет запуск, когда первоначальный запрос к Telegram временно недоступен. |
| `async def` | `shutdown` | 148 | — |
| `async def` | `stop` | 150 | Дожидается обработчиков или прерывает паузу перед повторным подключением. |
| `async def` | `stop_bot` | 172 | — |
| `async def` | `handle_webhook_update` | 180 | — |
| `async def` | `process_update` | 208 | — |
| `async def` | `send_message` | 274 | — |
| `async def` | `send_document` | 285 | — |
| `async def` | `set_webhook_prepared_only` | 297 | — |
| `async def` | `_get_or_load_bot` | 311 | — |
| `async def` | `_store_runtime_error` | 319 | — |
| `def` | `_create_aiogram_bot` | 325 | — |
| `def` | `_build_dispatcher` | 348 | — |

## `app/services/bots/bot_registry.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `RegisteredBot` | 19 | — |
| `def` | `safe_log_label` | 36 | — |
| `class` | `BotRegistry` | 41 | — |
| `def` | `__init__` | 51 | — |
| `async def` | `load_active_bots` | 59 | — |
| `async def` | `load_bot` | 71 | — |
| `def` | `clear` | 80 | — |
| `def` | `register` | 87 | — |
| `def` | `get_by_id` | 96 | — |
| `def` | `get_by_slug` | 100 | — |
| `def` | `get_by_telegram_username` | 104 | — |
| `def` | `get_by_webhook_secret` | 109 | — |
| `def` | `get_by_webhook_path` | 115 | — |
| `def` | `unregister` | 124 | — |
| `async def` | `_to_registered_bot` | 134 | — |

## `app/services/bots/session_factory.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ExistingSessionFactory` | 8 | — |
| `def` | `__init__` | 16 | — |
| `def` | `__call__` | 20 | — |
| `async def` | `__aenter__` | 24 | — |
| `async def` | `__aexit__` | 28 | — |

## `app/services/bots/telegram_settings.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `normalize_username` | 21 | — |
| `def` | `mask_token` | 29 | — |
| `def` | `mask_secret` | 38 | — |
| `def` | `generate_webhook_secret` | 47 | — |
| `async def` | `get_bot_setting` | 52 | — |
| `async def` | `set_bot_setting` | 61 | — |
| `async def` | `get_bot_webhook_secret` | 73 | — |
| `async def` | `set_bot_webhook_secret` | 87 | — |
| `async def` | `get_bot_runtime_error` | 99 | — |
| `async def` | `set_bot_runtime_error` | 105 | — |
| `async def` | `mark_bot_update_processed` | 110 | — |
| `async def` | `get_bot_last_update_at` | 120 | — |
| `class` | `TelegramRuntimeInfo` | 127 | — |
| `async def` | `build_telegram_runtime_info` | 144 | — |

## `app/services/bots/token_crypto.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TokenCrypto` | 11 | — |
| `def` | `__init__` | 15 | — |
| `def` | `encrypt` | 24 | — |
| `def` | `decrypt` | 30 | — |

## `app/services/content/__init__.py`

файл `app/services/content/__init__.py` описывает часть проекта ASTRO AI.

## `app/services/content/local_intent.py`

быстрый локальный regex-router готовых ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `LocalIntent` | 20 | результат локальной классификации пользовательского текста. |
| `class` | `IndexedIntent` | 29 | одно regex-правило с исходным порядком и строками patterns. |
| `class` | `RouterIndex` | 39 | компактный индекс для быстрого выбора regex-кандидатов. |
| `def` | `_trim_router_cache` | 90 | ограничивает память router-index при перезагрузке каталога. |
| `def` | `_catalog_cache_key` | 97 | строит ключ кэша по объекту и размеру каталога. |
| `def` | `_build_router_index` | 103 | строит token-index regex-правил с сохранением порядка. |
| `class` | `LocalIntentRouter` | 144 | deterministic router локальной базы ответов. |
| `def` | `__init__` | 152 | подключает каталог и общий token-index regex-правил. |
| `def` | `classify` | 158 | классифицирует текст без OpenAI и внешних API. |
| `def` | `_candidate_indexes` | 179 | выбирает вероятные правила через редкие токены. |
| `def` | `_unknown` | 202 | возвращает локальный fallback для непонятного текста. |
| `def` | `_safe_pattern_match` | 212 | защищает router от ложных совпадений внутри слова. |
| `def` | `_normalize` | 228 | нормализует ввод для regex-поиска без потери смысла. |
| `def` | `_tokens` | 235 | извлекает значимые токены из текста или regex-строки. |
| `def` | `_token_variants` | 246 | добавляет префиксы, чтобы regex-основы ловили словоформы. |

## `app/services/content/response_catalog.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `run_catalog_lookup` | 25 | Оставляет цикл Telegram и общий пул I/O свободными во время поиска ответа. |
| `def` | `compile_catalog_pattern` | 35 | Компилирует правило для общего кэша точного и мягкого поиска. |
| `def` | `_catalog_pattern_error` | 44 | Хранит результат проверки шаблона без хранения скомпилированного regex. |
| `def` | `invalid_catalog_patterns` | 53 | Проверяет каждый шаблон один раз и сообщает об ошибке у каждого правила. |
| `class` | `ResponseMessage` | 87 | — |
| `class` | `IntentRuleExport` | 94 | — |
| `class` | `ResponseCatalog` | 101 | — |
| `def` | `__init__` | 109 | — |
| `def` | `load` | 115 | — |
| `def` | `get` | 137 | — |
| `def` | `export_payload` | 145 | — |
| `def` | `get_catalog` | 164 | — |
| `def` | `get_response_catalog` | 185 | совместимый alias для явного получения каталога ответов. |
| `def` | `get_response` | 189 | — |

## `app/services/payments/__init__.py`

файл `app/services/payments/__init__.py` описывает часть проекта ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `__getattr__` | 13 | — |

## `app/services/payments/base.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentCreateRequest` | 14 | — |
| `class` | `PaymentProviderResult` | 29 | — |
| `class` | `PaymentWebhookEvent` | 47 | — |
| `class` | `PaymentRefundResult` | 70 | — |
| `class` | `PaymentProvider` | 82 | — |
| `async def` | `create_payment` | 87 | — |
| `async def` | `check_payment` | 91 | — |
| `async def` | `parse_webhook` | 101 | — |
| `async def` | `verify_webhook_signature` | 110 | — |
| `async def` | `refund_payment` | 119 | — |
| `def` | `normalize_status` | 134 | — |
| `def` | `get_public_payment_url` | 149 | — |

## `app/services/payments/checkout_terms.py`

Публикация условий покупки и проверка согласия перед выставлением счёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PurchaseTermsError` | 6 | Передаёт покупателю действующий адрес условий для нового подтверждения. |
| `def` | `__init__` | 9 | Сохраняет сообщение для формы и текущий адрес документа. |
| `def` | `purchase_terms_url` | 15 | Возвращает публичный HTTPS-адрес из настроек продавца. |
| `def` | `purchase_terms_required` | 29 | Определяет, требуется ли согласие в выбранной среде. |
| `def` | `require_purchase_terms` | 34 | Проверяет согласие с текущим адресом и требует условия для боевого счёта. |

## `app/services/payments/completion.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentCompletionResult` | 18 | — |
| `class` | `PaymentCompletionService` | 25 | — |
| `def` | `__init__` | 29 | — |
| `async def` | `complete_mock_payment` | 33 | — |

## `app/services/payments/cryptopay.py`

Выставляет и сверяет фиатные счета Crypto Pay для веб-витрины.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CryptoPayProvider` | 19 | Принимает оплату через основное приложение Crypto Pay. |
| `def` | `enabled` | 28 | Проверяет ключ и разрешение для выбранной сети провайдера. |
| `async def` | `check_connection` | 32 | Проверяет доступ к приложению без выставления счёта. |
| `async def` | `create_payment` | 37 | Фиксирует цену в валюте заказа и проверяет параметры полученного счёта. |
| `async def` | `parse_webhook` | 75 | Проверяет подпись уведомления по исходному телу и запрашивает счёт в API. |
| `async def` | `verify_webhook_signature` | 93 | Сверяет подпись по исходным байтам JSON и ключу приложения. |
| `async def` | `check_invoice` | 104 | Сверяет сохранённый счёт и возвращает состояние, подтверждённое провайдером. |
| `def` | `_invoice_details` | 125 | Извлекает покупку и исходную фиатную сумму из данных Crypto Pay. |
| `async def` | `_call` | 141 | Отправляет запрос на фиксированный адрес выбранной сети. |

## `app/services/payments/cryptopay_testnet.py`

Тестовая сеть Crypto Pay с монетами JET.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CryptoPayTestnetProvider` | 9 | Проводит проверку на отдельном тестовом сервере Crypto Pay. |
| `def` | `enabled` | 18 | Разрешает только тестовый ключ и тестовую инфраструктуру. |

## `app/services/payments/flow.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentFlowError` | 10 | — |
| `class` | `PaymentFlowService` | 15 | — |
| `def` | `__init__` | 17 | — |
| `async def` | `succeed_mock_payment` | 21 | — |

## `app/services/payments/manager.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentProviderManager` | 29 | — |
| `def` | `__init__` | 31 | — |
| `def` | `_normalize_provider_name` | 45 | — |
| `def` | `_ensure_provider_allowed` | 49 | — |
| `def` | `get_provider` | 58 | — |
| `async def` | `get_provider_for_bot` | 67 | — |
| `async def` | `get_setting_for_bot` | 73 | — |
| `def` | `decrypt_setting` | 85 | — |
| `async def` | `get_provider_settings` | 102 | — |
| `async def` | `create_payment` | 108 | — |
| `async def` | `create_payment_for_setting` | 133 | — |
| `async def` | `_create_payment_with_provider` | 163 | — |
| `async def` | `persist_payment` | 203 | — |

## `app/services/payments/mock_flow.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MockPaymentSuccessResult` | 15 | — |
| `def` | `report_created_or_ready` | 22 | — |
| `def` | `__getattr__` | 26 | — |
| `class` | `MockPaymentFlowService` | 32 | — |
| `def` | `__init__` | 36 | — |
| `async def` | `succeed` | 40 | — |
| `async def` | `succeed_with_report` | 58 | — |

## `app/services/payments/mock_provider.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MockPaymentProvider` | 12 | — |
| `async def` | `create_payment` | 16 | — |
| `async def` | `parse_webhook` | 42 | — |
| `def` | `_int_or_none` | 60 | — |
| `def` | `_decimal_or_none` | 68 | — |

## `app/services/payments/payment_provider_manager.py`

## `app/services/payments/processing.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PaymentSuccessResult` | 31 | — |
| `class` | `PaymentProcessingResult` | 41 | — |
| `class` | `PaymentProcessingError` | 52 | — |
| `class` | `PaymentProcessingService` | 57 | — |
| `def` | `__init__` | 59 | — |
| `async def` | `succeed_mock_payment` | 63 | — |
| `async def` | `succeed_provider_payment` | 91 | — |
| `async def` | `process_event` | 118 | — |
| `def` | `_validate_event_against_order` | 201 | — |
| `async def` | `_log_system_event` | 236 | — |
| `async def` | `_send_if_enabled` | 265 | — |

## `app/services/payments/prodamus_provider.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ProdamusProvider` | 16 | — |
| `async def` | `create_payment` | 20 | — |
| `def` | `create_signature` | 60 | — |
| `async def` | `verify_webhook_signature` | 65 | — |
| `async def` | `parse_webhook` | 75 | — |
| `def` | `normalize_status` | 101 | — |
| `def` | `_money` | 113 | — |
| `def` | `_safe_payload` | 118 | — |
| `def` | `_int_or_none` | 129 | — |
| `def` | `_decimal_or_none` | 137 | — |

## `app/services/payments/security.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_stringify` | 11 | — |
| `def` | `canonical_json` | 22 | — |
| `def` | `hmac_sha256_hex` | 29 | — |
| `def` | `secure_compare` | 40 | — |
| `def` | `lowercase_headers` | 49 | — |

## `app/services/payments/stars_checkout.py`

Выставление счетов и проверка подтверждений Telegram Stars.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TelegramCheckoutOptions` | 37 | Описывает кассу, которую можно предложить покупателю в чате. |
| `def` | `can_buy` | 44 | Проверяет, что для платного отчёта можно оформить текущий способ оплаты. |
| `def` | `stars_charge_id` | 51 | Читает исходный идентификатор списания, включая старые квитанции. |
| `def` | `stars_api_enabled` | 63 | Разрешает работу с выбранной средой Telegram без смешивания тестовых и боевых платежей. |
| `def` | `stars_prices` | 76 | Читает целочисленные цены в звёздах из настроек продавца. |
| `async def` | `active_stars` | 87 | Возвращает настройки только разрешённой кассы Telegram Stars. |
| `def` | `_stars_bot_ready` | 108 | Проверяет реквизиты бота и публикацию условий в выбранной среде Stars. |
| `async def` | `available_star_prices` | 114 | Предлагает цены только в действующей кассе Stars. |
| `async def` | `telegram_checkout_options` | 122 | Согласует кнопки каталога и оформление со Stars либо тестовой кассой. |
| `def` | `saved_stars_invoice` | 141 | Возвращает исходный счёт после сверки его суммы, валюты и идентификатора. |
| `async def` | `resumable_telegram_payments` | 157 | Находит текущие неоплаченные счета владельца, доступные в его среде Telegram. |
| `async def` | `prepare_stars_invoice` | 189 | Переиспользует ожидающий счёт для той же анкеты, цены и параметров отчёта. |
| `async def` | `validate_stars_receipt` | 263 | Сверяет плательщика, заказ и сумму с сохранённым счётом. |

## `app/services/payments/stars_refunds.py`

Подтверждённые возвраты Telegram Stars по исходной квитанции.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `stars_refund_available` | 21 | Показывает, можно ли вернуть оплату этим ботом в текущей среде. |
| `async def` | `_record_refund` | 30 | Фиксирует внешний возврат один раз и сохраняет исходный идентификатор списания. |
| `async def` | `record_stars_refund_notice` | 47 | Принимает сервисное сообщение только для того же плательщика, счёта и списания. |
| `async def` | `request_stars_refund` | 66 | Возвращает звёзды тому же покупателю и сохраняет результат только по ответу Telegram. |

## `app/services/payments/telegram_stars_provider.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TelegramStarsProvider` | 15 | — |
| `async def` | `create_payment` | 20 | — |
| `def` | `create_invoice_payload` | 52 | — |
| `def` | `parse_invoice_payload` | 68 | — |
| `async def` | `verify_webhook_signature` | 79 | — |
| `async def` | `parse_webhook` | 90 | — |
| `def` | `normalize_status` | 113 | — |
| `def` | `unpack_invoice_identity` | 118 | Читает идентификаторы счёта. Проверка подписи выполняется вызывающим кодом. |
| `def` | `_stars_amount` | 135 | — |
| `def` | `_successful_payment` | 143 | — |
| `def` | `_int_or_none` | 153 | — |
| `def` | `_decimal_or_none` | 161 | — |

## `app/services/payments/web_checkout.py`

Создание заказов и счетов для отдельной веб-витрины.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `WebPaymentMethod` | 52 | Способ оплаты и режим, разрешённые для веб-витрины продавца. |
| `class` | `WebPlaceSelection` | 60 | Указывает, для какого поля требуется уточнить населённый пункт. |
| `def` | `__init__` | 63 | Сохраняет варианты города для соответствующей строки формы. |
| `async def` | `available_web_methods` | 69 | Читает включённые для сайта способы отдельно от кассы Telegram. |
| `async def` | `web_customer` | 115 | Привязывает браузер к отдельному покупателю по хешу случайного cookie. |
| `async def` | `create_web_order` | 143 | Фиксирует одну анкету и сумму при повторной отправке той же формы. |
| `async def` | `_create_order_profile` | 213 | Связывает ошибки места и времени с первой или второй анкетой формы. |
| `def` | `_same_order_profile` | 234 | Сверяет анкету полностью с учётом округления координат при записи. |
| `async def` | `prepare_web_invoice` | 247 | Под блокировкой заказа возвращает ранее созданный счёт или создаёт один новый. |
| `async def` | `confirm_simulated_web_payment` | 278 | Имитирует подтверждение только для локального тестового счёта. |

## `app/services/payments/yookassa_provider.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `yookassa_remote_enabled` | 20 | Разрешает отдельное подключение к тестовому магазину в тестовом окружении. |
| `class` | `YooKassaProvider` | 28 | — |
| `async def` | `create_payment` | 32 | — |
| `async def` | `verify_webhook_signature` | 149 | — |
| `async def` | `parse_webhook` | 166 | — |
| `async def` | `check_connection` | 201 | Сверяет учётные данные и режим магазина запросом без выставления счёта. |
| `async def` | `_confirm_shop` | 212 | Проверяет идентификатор, среду и доступность магазина по API ЮKassa. |
| `async def` | `confirm_webhook_object` | 226 | Сверяет уведомление с объектом из авторизованного API магазина ЮKassa. |
| `def` | `normalize_status` | 271 | — |
| `def` | `_money` | 285 | — |
| `def` | `_int_or_none` | 290 | — |
| `def` | `_decimal_or_none` | 298 | — |

## `app/services/payments/yoomoney.py`

Перевод из кошелька ЮMoney на кошелёк продавца через форму Quickpay.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `wallet_issue` | 24 | Объясняет причину недоступности перевода без раскрытия реквизитов. |
| `def` | `receiver_tag` | 42 | Отличает кошельки без записи номера получателя в данные заказа. |
| `def` | `wallet_form` | 47 | Формирует поля только для оплачиваемого заказа владельца в текущем кошельке. |
| `def` | `_rubles` | 73 | Принимает положительную конечную сумму в рублях с точностью до копейки. |
| `class` | `YooMoneyProvider` | 80 | Создаёт метку формы и принимает только подписанные уведомления о зачислении. |
| `async def` | `create_payment` | 85 | Выдаёт непрогнозируемую метку без персональных данных для одного веб-заказа. |
| `async def` | `verify_webhook_signature` | 109 | Проверяет sign по канонической строке параметров ЮMoney, включая новые поля. |
| `async def` | `parse_webhook` | 128 | Сверяет вид перевода, валюту и списанную сумму. Не сохраняет данные отправителя. |
| `async def` | `refund_payment` | 168 | Возврат перевода в личный кошелёк требует отдельной сверки. |

## `app/services/pdf/__init__.py`

## `app/services/pdf/generator.py`

## `app/services/prompts/__init__.py`

## `app/services/prompts/service.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ResolvedPrompt` | 72 | — |
| `class` | `SafeFormatDict` | 85 | — |
| `def` | `__missing__` | 87 | — |
| `class` | `PromptService` | 92 | — |
| `def` | `__init__` | 94 | — |
| `async def` | `create_version` | 98 | — |
| `async def` | `update_prompt` | 129 | — |
| `async def` | `activate` | 160 | — |
| `async def` | `deactivate` | 176 | — |
| `async def` | `copy_global_to_bot` | 185 | — |
| `async def` | `resolve_active` | 202 | — |
| `async def` | `resolve_prompt` | 206 | — |
| `def` | `builtin_prompt` | 223 | — |
| `def` | `render_user_prompt` | 237 | — |

## `app/services/reports/__init__.py`

файл `app/services/reports/__init__.py` описывает часть проекта ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `__getattr__` | 8 | — |

## `app/services/reports/aspect_notes.py`

Сохраняет результаты практик по точным аспектам без замены других наблюдений.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `AspectNoteInput` | 21 | Принимает действие, дату сверки, итог и открытую пользователем версию. |
| `def` | `aspect_practice_keys` | 30 | Разрешает запись только для рассчитанных аспектов с упражнением. |
| `def` | `aspect_review_summary` | 35 | Показывает назначенную сверку без текста личного упражнения. |
| `async def` | `pending_aspect_reviews` | 46 | Подбирает назначенные сверки для покупок, доступных в исходном канале. |
| `def` | `_entry` | 102 | Возвращает только поля личного упражнения, включая версию. |
| `async def` | `read_aspect_notes` | 113 | Выбирает записи владельца, которые ещё соответствуют его сохранённой карте. |
| `async def` | `save_aspect_note` | 123 | Меняет только выбранную запись под блокировкой её заказа. |

## `app/services/reports/aspect_reminders.py`

Планирует добровольные напоминания о практике по аспекту.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_valid_aspect` | 14 | Проверяет, что эта практика ещё есть в сохранённой карте. |
| `async def` | `deliver_aspect_reminders` | 26 | Проверяет и отправляет добровольные напоминания о практике аспекта. |

## `app/services/reports/calculation_facts.py`

Показывает, на каких расчётах основан сохранённый отчёт.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `moon_transition_description` | 12 | Объясняет сохранённую смену знака местным временем без вывода знака рождения. |
| `def` | `with_report_text_origin` | 34 | Фиксирует способ подготовки текста в отчёте, включая ответ из кэша. |
| `def` | `report_calculation_at` | 46 | Восстанавливает зафиксированный местный момент расчёта отчёта. |
| `def` | `report_transit_at` | 58 | Возвращает сохранённый момент среза транзитов в UTC. |
| `def` | `report_solar_at` | 67 | Читает момент соляра вместе со смещением из сохранённой карты. |
| `def` | `report_solar_sky` | 79 | Возвращает минуту UTC из сохранённого соляра для просмотра неба. |
| `def` | `report_birth_at` | 85 | Читает момент рождения из точной сохранённой карты или её центрального снимка. |
| `def` | `report_birth_sky` | 107 | Готовит отдельную ссылку на общие положения неба для каждой точной карты рождения. |
| `def` | `report_solar_evidence` | 117 | Показывает, какой расчёт дал момент возвращения и тему солнечного дома. |
| `def` | `report_sky_comparison` | 143 | Открывает общие положения на момент расчёта по сохранённым данным отчёта. |
| `def` | `_chart_method` | 154 | Объясняет доступную точность для конкретной карты. |
| `def` | `_timing_facts` | 170 | Различает периоды финансового календаря, среза транзитов и соляра. |
| `def` | `report_calculation_facts` | 190 | Берёт сведения из сохранённой карты без обращения к анкете или генератору. |

## `app/services/reports/calendar_export.py`

Собирает приватные выгрузки iCalendar для сверок и точных транзитов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CalendarEvent` | 27 | Поля одного события до экранирования и переноса строк. |
| `def` | `_escape` | 39 | Экранирует текстовые свойства события по формату iCalendar. |
| `def` | `_fold` | 45 | Делит длинные строки по 75 байт без разрыва кодовой точки. |
| `def` | `_calendar_stamp` | 60 | Форматирует момент изменения календарного события в UTC. |
| `def` | `render_calendar` | 66 | Записывает даты сверок и точные моменты в UTC, присваивая событиям непрозрачные UID. |
| `def` | `aspect_reviews_ical` | 92 | Экспортирует сроки с переходом к записи, сохраняя личные поля в отчёте. |
| `def` | `trial_review_calendar_event` | 113 | Сохраняет один UID для отдельной сверки и общего файла. |
| `def` | `trial_reviews_ical` | 125 | Экспортирует открытые даты проб и ссылки с проверкой владельца. |
| `def` | `personal_transits_ical` | 137 | Выгружает точные события из уже рассчитанного периода. |
| `def` | `sky_year_ical` | 165 | Сохраняет те же моменты, которые показаны в годовом календаре. |
| `def` | `planet_stations_ical` | 183 | Сохраняет развороты с одинаковыми UID в перекрывающихся окнах. |
| `def` | `public_calendar_attachment` | 196 | Выдаёт публичный календарь, доступный для загрузчика Telegram Web. |
| `def` | `private_calendar_attachment` | 205 | Выдаёт файл без сохранения в общем кэше. |

## `app/services/reports/career.py`

Упражнения для сравнения двух рабочих ролей и проверки следующего шага.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `career_chapters` | 48 | Подбирает вопросы по доступным точкам и связывает их с наблюдаемым опытом. |

## `app/services/reports/catalog.py`

Назначение и содержание отчётов для витрины, Telegram и админки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `validate_partner_input` | 30 | Разрешает вторую анкету только в расчётном отчёте об отношениях. |
| `def` | `_birth_time_example` | 42 | Сравнивает три расчёта на одной демонстрационной анкете без сохранения данных. |
| `class` | `FinanceMethodExample` | 62 | Связывает упражнение из демо-отчёта с моментом на карте неба. |
| `def` | `finance_method_example` | 71 | Показывает расчётный пример только при включённых эфемеридах. |
| `def` | `_finance_method_example` | 77 | Берёт вопрос и точный аспект из календаря вымышленной анкеты. |
| `def` | `_finance_personalization_example` | 101 | Сравнивает первый шаг стандартного отчёта по двум вымышленным датам рождения. |
| `def` | `_finance_period_example` | 127 | Показывает два соседних календаря отчёта по одной и той же карте рождения. |
| `def` | `moon_method_comparison_params` | 150 | Даёт две даты для сравнения Луны в полдень по UTC. |
| `def` | `report_methodology` | 156 | Объясняет покупателю, какие данные использует отчёт в текущем режиме. |
| `def` | `is_child_profile` | 212 | Определяет, исполнилось ли владельцу анкеты 18 лет. |
| `def` | `birth_profile_requirement` | 219 | Возвращает условие, которое должно быть видно до выставления счёта. |
| `def` | `birth_profile_error` | 230 | Подсказывает, какие данные надо добавить для выбранного отчёта. |
| `def` | `validate_birth_input_for_product` | 240 | Проверяет анкету и возвращает параметры для фиксации в заказе. |
| `class` | `ReportEdition` | 260 | Описывает разделы и результат, который получит читатель. |
| `def` | `checkout_contents_variants` | 374 | Даёт формулировки состава, которые доступны в расчётном режиме. |
| `def` | `checkout_report_contents` | 379 | Выбирает состав платного отчёта для указанных анкет. |

## `app/services/reports/celestial.py`

Декоративные иллюстрации звёздного неба для печатных отчётов и экранов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_star` | 16 | Рисует четырёхлучевую звезду с яркой серединой. |
| `def` | `_stars` | 25 | Распределяет слабые и яркие звёзды по фону иллюстрации. |
| `def` | `_constellation` | 40 | Соединяет звёзды в ломаную линию с двумя боковыми ветвями. |
| `def` | `points` | 47 | Записывает вершины ломаной в координатах рисунка. |
| `def` | `_orbit` | 68 | Рисует газовый гигант, разделяя кольца на ближнюю и дальнюю части. |
| `def` | `_eclipse` | 145 | Рисует затмение над горами с вытянутыми экваториальными лучами короны. |
| `def` | `_atlas` | 219 | Рисует небесный глобус с меридианами, орбитой и двумя созвездиями. |
| `def` | `celestial_art` | 291 | Генерирует иллюстрацию, используя в разметке только хеш входных данных. |
| `def` | `closing_art` | 313 | Создаёт небольшую светлую виньетку для заключительной страницы отчёта. |

## `app/services/reports/celestial_deep.py`

Иллюстрации туманности, лунных фаз и кометы для персональных отчётов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_nebula` | 9 | Рисует эмиссионную туманность из светящихся облаков, пылевых жил и звёзд. |
| `def` | `_lunar` | 68 | Рисует последовательность фаз с единым рисунком кратеров на всех дисках. |
| `def` | `_comet` | 139 | Рисует комету с двумя хвостами из ионизованного газа и тёплой пыли. |
| `def` | `art_for` | 199 | Возвращает содержимое выбранной декоративной иллюстрации без внешнего SVG. |

## `app/services/reports/celestial_scenes.py`

Самостоятельные гравюры с небесными объектами и космическими пейзажами.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_background` | 9 | Закладывает тон неба и рассыпает звёзды в верхней полусфере. |
| `def` | `_dawn` | 20 | Рисует переливающуюся завесу северного сияния над силуэтами елей. |
| `def` | `_mars` | 57 | Рисует терракотовые скалы, пылевое небо и спутник в долине Марса. |
| `def` | `_binary` | 87 | Рисует двойную звезду с холодным и горячим дисками и мостом плазмы. |
| `def` | `_blueprint` | 123 | Рисует механический телескоп с трубой, оптическими осями и градусной шкалой. |
| `def` | `_zodiac` | 155 | Рисует бумажную планисферу с двенадцатью секторами и звёздными фигурами. |
| `def` | `_ocean` | 198 | Рисует морской горизонт и мерцание лунной дорожки на тёмной воде. |
| `def` | `_saturn` | 231 | Рисует слои колец, облачные пояса и тень на диске Сатурна. |
| `def` | `_orion` | 273 | Выделяет три звезды пояса на схематичном рисунке Ориона. |
| `def` | `_corona` | 313 | Создаёт текстуру солнечного диска и дуги выступов над краем. |
| `def` | `_galaxy` | 353 | Рассыпает звёзды по спиральным рукавам и уплотняет свет в центре. |
| `def` | `_jupiter` | 386 | Рисует Большое красное пятно, облачные пояса и четыре галилеевых спутника. |
| `def` | `_pleiades` | 436 | Рисует скопление ярких звёзд в облаке отражённого света. |
| `def` | `_cassiopeia` | 474 | Выделяет пять звёзд в характерной W-образной схеме Кассиопеи. |
| `def` | `_neptune` | 507 | Рисует холодный диск Нептуна, светлые облака и Тритон. |
| `def` | `art_for` | 552 | Выбирает космическую композицию для печатной страницы. |

## `app/services/reports/chart_export.py`

Выгружает положения из сохранённой карты для сверки и работы с таблицами.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_spreadsheet_text` | 12 | Оставляет произвольную подпись текстом при импорте в таблицу. |
| `def` | `report_positions_csv` | 17 | Использует пригодные точки карты и сохраняет исходную точность долгот. |
| `def` | `report_positions_attachment` | 39 | Отдаёт сверочную таблицу после проверки покупки в маршруте. |

## `app/services/reports/chart_figure.py`

Раскладка схемы эклиптики по рассчитанным координатам отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_point` | 37 | Переводит долготу в координаты на круге с заданной ориентацией. |
| `def` | `_label_angles` | 43 | Раздвигает подписи близких точек, оставляя маркеры на исходных долготах. |
| `def` | `_wheel` | 64 | Раскладывает границы знаков, точки и линии между ними. |
| `def` | `_chart_rows` | 87 | Готовит одинаковую легенду для схемы в PDF и онлайн-отчёте. |
| `def` | `_house_guide` | 99 | Восстанавливает схему целых знаков по сохранённому асценденту. |
| `def` | `chart_figures` | 124 | Готовит схему и таблицу из сохранённых фактов. |
| `def` | `_valid_degree` | 153 | Принимает только конечные числа внутри диапазона угла. |
| `def` | `_birth_time_point` | 158 | Форматирует долготу без округления через границу знака. |
| `def` | `_birth_time_comparison_view` | 168 | Готовит три колонки сохранённого сравнения для страницы карты. |
| `def` | `_pair_markers` | 218 | Раскладывает пять сохранённых долгот одной карты на общем круге. |
| `def` | `relationship_wheel` | 239 | Показывает сопоставление двух карт по сохранённым долготам и аспектам. |
| `def` | `_saved_aspects` | 271 | Пропускает повреждённые аспекты или ссылки на точки вне сохранённой карты. |
| `def` | `_aspect_key` | 287 | Сохраняет адрес аспекта при смене порядка точек или оформления отчёта. |
| `def` | `report_aspect_observations` | 293 | Выбирает до трёх разных пар точек для темы отчёта из сохранённой карты. |
| `def` | `has_natal_chart` | 329 | Проверяет наличие сохранённой карты для кнопки мини-разбора. |
| `def` | `chart_review` | 337 | Выбирает пригодные точки и аспекты из сохранённого отчёта без нового расчёта. |

## `app/services/reports/chart_note_export.py`

Собирает текстовый файл личных наблюдений из доступных карт.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `chart_notes_attachment` | 19 | Выдаёт полный текст выбранных записей с адресом в исходном канале. |

## `app/services/reports/chart_note_search.py`

Ищет записи владельца по домам и аспектам в сохранённых картах.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_normalized` | 25 | Учитывает Unicode, регистр и русские варианты е и ё. |
| `def` | `_owned_orders` | 30 | Ограничивает отчёты обоих типов одной покупкой и владельцем. |
| `def` | `_candidates` | 46 | Выбирает поля заметки без повторной передачи сохранённых карт. |
| `def` | `_after_notes` | 65 | Продолжает страницу после позиции в порядке отчёта, вида и ключа. |
| `def` | `_chart_topics` | 76 | Разбирает одну карту и получает только адресуемые записи и их подписи. |
| `def` | `_excerpt` | 97 | Ограничивает текст в списке, полный вариант открывается в читалке. |
| `async def` | `iter_chart_notes` | 102 | Перебирает подходящие записи небольшими порциями и сохраняет полный текст. |
| `async def` | `search_chart_notes` | 154 | Ищет в обоих видах заметок и отдаёт до 12 фрагментов за запрос. |

## `app/services/reports/child_comparison_examples.py`

Примеры записей для сравнения четырёх похожих эпизодов.

## `app/services/reports/child_observations.py`

Подбирает недельное упражнение для взрослого по возрасту ребёнка.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `validate_child_focus` | 249 | Проверяет, что ситуация относится к детскому отчёту и есть в каталоге. |
| `def` | `child_observation_sheet` | 255 | Возвращает пример для возраста на дату подготовки отчёта. |
| `def` | `_observation_sheet_for_age` | 271 | Подбирает упражнение из тех же возрастных правил для отчёта и витрины. |
| `def` | `child_observation_examples` | 298 | Показывает публичные упражнения для всех возрастов без анкеты ребёнка. |
| `def` | `child_observation_practice` | 314 | Превращает сохранённый лист отчёта в подсказки для заметки первой недели. |
| `def` | `child_comparison_example` | 344 | Размечает сохранённые строки, сохраняя доступ к отчётам прежних выпусков. |

## `app/services/reports/finance_calendar.py`

Финансовые даты отчёта и расчёт на текущие 30 дней.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `finance_calendar_payload` | 33 | Читает сохранённые даты и вопросы, включая отчёты без новых критериев. |
| `def` | `_finance_calendar_view` | 42 | Готовит карточки дат и связывает недели только с исходным планом. |
| `def` | `_current_finance_basis` | 86 | Извлекает только четыре долготы и исходную зону оплаченного отчёта. |
| `def` | `current_finance_available` | 110 | Подсказывает, можно ли предложить пересчёт без новой анкеты. |
| `async def` | `current_finance_calendar` | 115 | Рассчитывает вопросы на местные 30 дней по неизменной карте из PDF. |
| `def` | `finance_review_overview` | 141 | Показывает сохранённые наблюдения и ближайшую ещё не записанную дату. |
| `def` | `finance_review_on` | 165 | Находит дату только среди сохранённых карточек этого отчёта. |
| `def` | `finance_calendar_response` | 170 | Выгружает напоминания на даты из отчёта, привязывая их к личному плану. |
| `def` | `_finance_event` | 179 | Уточняет назначение события и сохраняет UID ранее опубликованной сверки. |
| `async def` | `current_finance_calendar_response` | 210 | Экспортирует показанный период без записей и иных полей владельца. |

## `app/services/reports/finance_focus.py`

Задачи покупателя и четырёхнедельные практики финансового отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `validate_finance_focus` | 91 | Проверяет необязательную задачу до создания счёта. |
| `def` | `finance_trial_event` | 97 | Выбирает одно сохранённое событие для задания и набора показателей. |
| `def` | `finance_calendar_focus` | 103 | Возвращает вид замера для события, на котором основано первое упражнение. |
| `def` | `date_only_spending_rule` | 109 | Выбирает проверку расходов по устойчивому знаку Венеры в расчёте по дате. |

## `app/services/reports/finance_followup_reminders.py`

Напоминает владельцу о сохранённой финансовой сверке.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_source` | 19 | Читает дату и редакцию недели только для открытого собственного шага. |
| `def` | `_valid_exercise` | 28 | Разрешает напоминания только о финансовом упражнении. |
| `async def` | `_current_revision` | 33 | Блокирует отчёт как редактор недели и заново читает сохранённую сверку. |
| `async def` | `finance_followup_reminder_view` | 56 | Показывает согласие рядом с актуальной сохранённой сверкой. |
| `async def` | `set_finance_followup_reminder` | 70 | Меняет согласие только для актуальной версии открытой сверки. |
| `async def` | `deliver_finance_followup_reminders` | 82 | Доставляет добровольные напоминания о дате собственного финансового шага. |

## `app/services/reports/finance_measurements.py`

Разбирает показания финансового эксперимента и сравнивает две попытки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `FinanceMetric` | 9 | Фиксирует единицу и точность показателя из рабочего листа. |
| `def` | `hint` | 17 | Даёт понятный пример допустимого ввода. |
| `def` | `metric_label` | 35 | Добавляет единицу к подписи поля, когда она нужна. |
| `def` | `_number` | 40 | Читает неотрицательное число с русской запятой и группами цифр. |
| `def` | `measurement_values` | 50 | Проверяет показатели и соотношение ответивших и заинтересованных. |
| `def` | `normalize_measurements` | 63 | Сохраняет однозначные десятичные строки в блоке недельной записи. |
| `def` | `_shown` | 68 | Форматирует замер или разницу с явным знаком без лишних нулей. |
| `def` | `_row` | 83 | Даёт значения рядом и выводит разницу только для полной пары. |
| `def` | `compare_measurements` | 92 | Сравнивает исходные показатели и производные величины для двух попыток. |

## `app/services/reports/finance_notes.py`

Сохраняет личный итог к новому упражнению из календаря.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_entry` | 23 | Показывает автору текущий текст и редакцию. |
| `async def` | `finance_calendar_with_notes` | 28 | Дополняет текущий диапазон сохранёнными итогами его упражнений. |
| `async def` | `attach_finance_notes` | 38 | Читает записи диапазона и по одной более ранней записи каждой темы. |
| `async def` | `finance_note_history` | 66 | Показывает даты сохранённых итогов без загрузки их текстов. |
| `def` | `finance_note_comparison_topics` | 74 | Находит темы, по которым покупатель сохранил минимум два итога. |
| `async def` | `compare_finance_notes` | 82 | Читает два итога одной темы конкретного отчёта и сортирует их по дате. |
| `async def` | `editable_finance_event` | 103 | Разрешает запись только к новому упражнению из рассчитанного диапазона. |
| `async def` | `save_finance_note` | 114 | Меняет итог под блокировкой отчёта и сверяет показанную редакцию. |

## `app/services/reports/finance_trial.py`

Продолжает финансовый замер из бесплатной пробы в оплаченном плане.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `saved_finance_trials` | 15 | Выбирает активные финансовые пробы владельца в каталоге текущего бота. |
| `async def` | `owned_saved_finance_trial` | 23 | Находит финансовую пробу среди сохранённых записей её владельца. |
| `def` | `saved_finance_exercise` | 30 | Берёт неизменяемую задачу и схему замера, оставляя заметки в личной пробе. |
| `async def` | `finance_trial_for_order` | 47 | Проверяет владельца, программу, анкету и явно выбранное продолжение. |
| `async def` | `checkout_trial_context` | 63 | Проверяет источник покупки для Stars и тестовой кассы. |

## `app/services/reports/finance_worksheet.py`

Фиксирует измеримые проверки для финансового PDF и его личного плана.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `finance_trial_worksheet` | 75 | Выбирает одну версию листа и готовит подписи к двум недельным заметкам. |
| `def` | `vip_finance_worksheet` | 100 | Привязывает финансовый замер VIP к первому шагу и общему итогу. |

## `app/services/reports/first_step_feedback.py`

Помогает начать работу с выданным отчётом и сохраняет краткий ответ.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `first_step_available` | 32 | Оставляет вопрос в готовых оплаченных отчётах с личным планом. |
| `def` | `_first_step_example` | 38 | Выбирает готовый пример для программы и выбранной задачи. |
| `async def` | `first_step_feedback` | 47 | Готовит вопрос, сохранённый выбор и конкретную подсказку. |
| `async def` | `save_first_step_feedback` | 62 | Обновляет единственный ответ после проверки и блокировки заказа. |

## `app/services/reports/generation.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportGenerationService` | 17 | — |
| `def` | `__init__` | 21 | — |
| `async def` | `generate_for_order` | 25 | — |
| `async def` | `generate_free_mini_report` | 46 | — |
| `async def` | `generate_full_report_for_order` | 70 | — |
| `async def` | `try_send_pdf_to_user` | 81 | — |

## `app/services/reports/house_notes.py`

Читает и сохраняет личные наблюдения по домам.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `house_reading_key` | 21 | Даёт один адрес для закладки, записи и возврата из библиотеки. |
| `async def` | `pending_house_reviews` | 27 | Возвращает адреса незавершённых наблюдений без их текста. |
| `def` | `house_note_entry` | 78 | Возвращает текст и версию записи для личной читалки. |
| `async def` | `read_house_notes` | 88 | Отдаёт наблюдения только для домов доступных карт. |
| `async def` | `save_house_note` | 98 | Сохраняет под блокировкой заказа и возвращает актуальную запись при конфликте. |

## `app/services/reports/house_reminders.py`

Планирует одно добровольное напоминание о повторном наблюдении.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_valid_house` | 14 | Сверяет адрес наблюдения с домами в сохранённом расчёте. |
| `async def` | `deliver_house_reminders` | 32 | Проверяет и отправляет добровольные напоминания о сверках по домам. |

## `app/services/reports/interactive_practice.py`

Определяет план для готового отчёта и выводит состояние работы с ним.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PracticeVersionChanged` | 82 | Отклоняет запись для версии упражнений, которая уже была заменена. |
| `class` | `PracticeResultChanged` | 86 | Защищает запись, которую пользователь отредактировал в другом окне. |
| `class` | `PracticeReminderUnavailable` | 90 | Для текущего плана ещё нельзя включить напоминания. |
| `class` | `PracticeReminderOrderUnavailable` | 94 | Оплаченный отчёт ещё недоступен для отправки напоминаний. |
| `class` | `InteractivePractice` | 99 | Хранит подготовленные упражнения и версию, к которой относятся отметки. |
| `def` | `has_report_practice` | 118 | Проверяет, доступен ли план для готового PDF. |
| `def` | `interactive_practice` | 123 | Использует версию из PDF либо дополнительную практику для старого отчёта. |
| `async def` | `issued_practice` | 186 | Восстанавливает детское упражнение для уже оплаченного раннего отчёта. |
| `def` | `restored_child_sheet` | 207 | Возвращает сверку для раннего отчёта по возрасту на дату его выпуска. |
| `async def` | `load_report_practice` | 222 | Проверяет покупку и загружает один план для чата и Mini App. |
| `def` | `current_practice_entries` | 246 | Берёт только записи редакции плана, которую видит покупатель. |
| `def` | `next_practice_pair_checkin` | 252 | Показывает дату сверки договорённости в очереди владельца. |
| `def` | `pending_practice_repeat` | 263 | Возвращает открытый повтор к показанной версии упражнения. |
| `def` | `practice_repeat_key` | 271 | Берёт постоянный ключ или первую доступную редакцию прежней записи. |
| `def` | `find_practice_repeat` | 276 | Ищет точную сверку среди текущего и завершённых повторов владельца. |
| `def` | `update_practice_repeat` | 284 | Меняет выбранный повтор под блокировкой отчёта и сохраняет исходный итог недели. |
| `def` | `next_practice_finance_review` | 333 | Готовит быстрый переход в ближайшую финансовую сверку для витрины и библиотеки. |
| `def` | `next_practice_finance_followup` | 343 | Поднимает в очередь только дату собственного шага, пока его итог открыт. |
| `def` | `_child_support_key` | 350 | Связывает итог с версией плана, выбранным способом и датой. |
| `def` | `child_support_outcome` | 356 | Показывает итог выбранной сверки и ранее проверенные варианты. |
| `def` | `next_practice_child_support` | 385 | Возвращает выбранную дату, пока взрослый не сохранил итог повтора. |
| `def` | `pending_finance_repeat_week` | 391 | Определяет неделю повтора, пока хотя бы у одного исходного показателя нет пары. |
| `def` | `finance_repeat_target` | 410 | Даёт номер недели и сохранённую дату незавершённого повторного замера. |
| `def` | `practice_payload` | 420 | Связывает шаги, расписание и ближайшую незавершённую неделю. |
| `async def` | `add_practice_month_continuation` | 487 | Добавляет переход из итогов в доступный месяц того же оплаченного отчёта. |
| `async def` | `practice_view` | 518 | Готовит закрытое представление плана вместе с продолжением из итогов. |
| `def` | `practice_summary` | 547 | Готовит следующий шаг и дату сверки без чтения личных записей. |
| `def` | `practice_review_day` | 560 | Возвращает последний день выбранной недели практики. |
| `def` | `render_practice_calendar` | 565 | Собирает одно событие или весь сохранённый план без личных записей. |
| `def` | `practice_calendar_response` | 593 | Выдаёт календарь практики как приватное вложение. |
| `def` | `practice_checkin_calendar` | 605 | Выгружает полную дату сверки с переходом к упражнению владельца. |
| `async def` | `render_practice_results` | 639 | Собирает записи плана и все сохранённые итоги финансового календаря. |
| `async def` | `practice_results_response` | 707 | Выдаёт итоги практики приватным текстовым файлом. |
| `def` | `render_practice_repeat` | 720 | Выгружает повтор сделанного упражнения отдельным календарным событием. |
| `def` | `practice_repeat_response` | 753 | Проверяет параметры и отдаёт один повтор в календарном формате. |
| `def` | `progress_for_update` | 766 | Фиксирует текущий план при первой записи и проверяет версию формы. |
| `def` | `record_practice_activity` | 784 | Фиксирует первое действие и один возврат через сутки в пределах недели. |
| `def` | `schedule_practice` | 796 | Сохраняет новую дату начала и учитывает только состоявшееся изменение. |
| `async def` | `set_practice_reminder` | 803 | Сохраняет согласие владельца для текущего расписания под блокировкой отчёта. |
| `def` | `mark_practice_week` | 827 | Ставит или снимает отметку конкретной недели. |
| `def` | `save_practice_result` | 836 | Сохраняет запись под блокировкой отчёта и защищает её версию от перезаписи. |
| `async def` | `save_paid_practice_result` | 872 | Сохраняет запись недели и отзывает согласие после парной сверки. |
| `async def` | `save_pair_checkin_day` | 905 | Переносит только дату открытой сверки и отзывает напоминание для прежнего срока. |
| `def` | `save_finance_measurement` | 937 | Заменяет только числовой блок в той же записи оплаченной недели. |
| `def` | `save_finance_followup` | 957 | Сохраняет сверку рядом с замером, защищая остальной итог недели. |
| `def` | `save_child_support_outcome` | 976 | Сохраняет наблюдение к той же дате и выбранному способу поддержки. |

## `app/services/reports/international.py`

Собирает локальные языковые редакции из проверенных числовых полей снимка.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `vocabulary` | 19 | Загружает проверенные подписи и упражнения для одного языка. |
| `def` | `report_font` | 26 | Встраивает локальное подмножество Noto для печати без доступа к сети. |
| `def` | `edition` | 35 | Формирует главы по снимку заказа, сохраняя точность анкеты и фокус продукта. |
| `def` | `add` | 47 | Разбивает строки на страницы до печати с учётом места для заголовка. |
| `def` | `chart` | 52 | Отделяет положение на карте от вопросов для самостоятельного разбора. |
| `def` | `aspects` | 80 | Сопоставляет углы, орбисы и вопросы без интерпретации пропущенных полей. |
| `def` | `exercise` | 92 | Собирает вариант практики и лист для двух записей. |
| `def` | `edition_text` | 173 | Сохраняет тот же разбор в формате читалки и краткой выдачи бота. |

## `app/services/reports/mini_practice.py`

Связывает недельное упражнение мини-разбора с личной записью и календарём.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_start_minutes` | 64 | Читает отдельно записанные минуты, оставляя старые текстовые заметки как есть. |
| `def` | `_timing_payload` | 70 | Готовит два замера и сравнение для обоих личных интерфейсов. |
| `def` | `mini_practice_callback` | 89 | Открывает упражнение по сохранённому мини-разбору. |
| `class` | `MiniPractice` | 96 | Объединяет готовый мини-разбор, его анкету и текущую запись. |
| `def` | `review_on` | 107 | Возвращает тот же день для упражнения, календаря и напоминания. |
| `def` | `today` | 111 | Берёт местную дату той же анкеты, по которой началась практика. |
| `def` | `can_repeat` | 115 | Разрешает новую попытку в другой день после итога или конца недели. |
| `def` | `archived_entries` | 121 | Сохраняет порядок архива от новой попытки к старой. |
| `def` | `payload` | 126 | Показывает заметки, замеры и дату итоговой сверки личному интерфейсу. |
| `def` | `reminder` | 147 | Показывает согласие и возможность поставить одно напоминание. |
| `def` | `mini_practice_finished` | 164 | Проверяет, что пользователь записал итог, в том числе до дня сверки. |
| `def` | `_mini_plan_key` | 170 | Сохраняет ключ первой недели и добавляет дату к ключу повторов. |
| `def` | `mini_practice_plan` | 178 | Оставляет формулировку из выданного текста и фиксирует её при старте. |
| `def` | `mini_attempt_history` | 189 | Возвращает личные ответы за выбранную страницу архива. |
| `def` | `_archived_attempt` | 199 | Показывает даты, заметки и замеры закрытой попытки без служебных ключей. |
| `def` | `mini_attempt_at` | 211 | Находит попытку, на которую указывает ссылка из календаря или чата. |
| `async def` | `load_mini_practice` | 219 | Проверяет право на мини-разбор и сериализует запись, если она нужна. |
| `def` | `start_mini_practice` | 251 | Сохраняет первый местный день упражнения при явном старте. |
| `def` | `repeat_mini_practice` | 261 | Под блокировкой закрывает текущие ответы и начинает одну новую попытку. |
| `def` | `save_mini_practice` | 281 | Сохраняет поля одной недели из чата или Mini App с проверкой редакции. |
| `def` | `set_mini_practice_reminder` | 310 | Сохраняет явное согласие или отключает его под блокировкой отчёта. |
| `def` | `mini_practice_calendar` | 325 | Выгружает только день итоговой сверки и ссылку на личный чат. |

## `app/services/reports/month_focus.py`

Задания личного месяца для выбранной темы финансов и детского разбора.

## `app/services/reports/month_journal.py`

Дневник по личным месяцам из сохранённой версии отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportMonthNoteConflict` | 93 | Сохранённая запись изменилась после открытия черновика. |
| `class` | `ReportMonthReviews` | 98 | Содержит даты и темы для перехода к очередной сверке и прошлым шагам. |
| `def` | `report_month_snapshot` | 109 | Читает расчёты дневника и различает исходный PDF и дополнительный план. |
| `def` | `report_months` | 120 | Оставляет сохранённые месяцы отчёта и вопросы в порядке публикации. |
| `def` | `_birthday_trial` | 137 | Готовит недельную пробу по упражнениям из сохранённого расчёта. |
| `def` | `_year_practice` | 170 | Берёт упражнение года выпуска из сохранённого расчёта. |
| `def` | `_report_month_calculations` | 186 | Выводит сохранённые формулы года и месяца в порядке участников. |
| `def` | `published_report_months` | 200 | Восстанавливает доступные месяцы из сохранённых чисел отчёта. |
| `def` | `has_report_year` | 258 | Распознаёт план из двенадцати последовательных месяцев. |
| `def` | `previous_months_by_number` | 267 | Связывает повтор упражнения с ближайшим предыдущим месяцем по тому же числу. |
| `def` | `report_month_end` | 281 | Назначает сверку на последний календарный день месяца. |
| `def` | `pair_month_invitation` | 287 | Собирает приглашение с датой и вопросами из отчёта для отправки партнёру. |
| `def` | `report_month_zone` | 297 | Выбирает сохранённую зону расчёта и сохраняет поддержку прежних отчётов в UTC. |
| `def` | `report_month_local_day` | 308 | Переводит момент в местные сутки расчёта. |
| `def` | `parse_report_month_review_date` | 315 | Проверяет календарный день из формы дневника. |
| `def` | `_current_month` | 325 | Определяет текущий календарный месяц отчёта. |
| `def` | `_review_summary` | 331 | Описывает переход к месяцу без содержимого заметки. |
| `def` | `_year_review_due` | 338 | Назначает итог на последний день плана по часовому поясу отчёта. |
| `def` | `_next_month` | 346 | Берёт первую незаписанную сверку за текущий или будущий месяц. |
| `async def` | `month_for_pair_agreement` | 352 | Находит ближайший доступный месяц без шага и итога для продолжения парной сверки. |
| `async def` | `month_for_child_support` | 362 | Находит месяц для сохранённого решения из текущей сверки поддержки. |
| `def` | `month_for_career_checkin` | 371 | Находит именно тот месяц отчёта, к которому относится указанная дата. |
| `async def` | `_available_report_month` | 380 | Выбирает текущий или будущий месяц без сохранённого шага и итога. |
| `def` | `_unfinished_months` | 392 | Находит прошлые шаги без итога, начиная с последнего месяца. |
| `async def` | `report_month_reviews` | 398 | Читает только номера и признаки записей по доступным владельцу отчётам. |
| `def` | `year_followup_review` | 467 | Описывает переход к назначенной сверке без раскрытия текста шага. |
| `async def` | `custom_month_review_dates` | 472 | Читает выбранные даты отчёта без загрузки заметок. |
| `async def` | `report_month_calendar` | 480 | Выгружает даты сверок и защищённые ссылки без содержимого анкет и дневника. |
| `async def` | `_year_followup_calendar_event` | 505 | Готовит событие без имени, текста шага и результата. |
| `async def` | `report_year_followup_calendar` | 528 | Отдаёт владельцу отдельный календарный файл назначенной сверки. |
| `def` | `month_journal_purchase` | 538 | Разрешает дневник после выдачи или подтверждённой оплаты при сбое PDF. |
| `async def` | `paid_report_for_month_journal` | 545 | Находит оплаченный отчёт в границах владельца. |
| `def` | `_month_plan_profile` | 558 | Проверяет принадлежность анкеты и сохранённую календарную зону. |
| `def` | `can_add_report_month_plan` | 568 | Показывает предложение только для старого готового отчёта с исходными анкетами. |
| `async def` | `add_report_month_plan` | 581 | По явному запросу владельца один раз фиксирует план с текущего местного месяца. |
| `def` | `_link_previous_notes` | 615 | Связывает месяц с последней записью и с предыдущей сверкой по тем же числам. |
| `def` | `_finance_reference` | 634 | Берёт сравнимые показатели и выбранный шаг из сохранённой финансовой сверки. |
| `async def` | `_practice_references` | 650 | Читает текущую версию недельного плана для сверки в месячном дневнике. |
| `def` | `_three_month_reviews` | 706 | Разбивает год отчёта на тройки и находит следующую актуальную запись. |
| `def` | `_three_month_question` | 723 | Даёт вопрос для сверки по теме отчёта, учитывая вариант финансовой практики. |
| `def` | `_year_review` | 733 | Собирает годовой итог из заметок того же отчёта и ссылки на их источники. |
| `async def` | `_personal_month_references` | 777 | Сопоставляет личные записи по владельцу, анкете, месяцу и сохранённым формулам. |
| `async def` | `report_personal_year_step` | 815 | Читает следующий шаг владельца, если его исходная формула совпадает с отчётом. |
| `def` | `reusable_personal_observation` | 839 | Даёт сверенный черновик итога, пока у выбранного месяца нет своего наблюдения. |
| `def` | `report_daily_observations_available` | 848 | Определяет, есть ли личный исходный месяц для сверки дневных записей. |
| `async def` | `report_daily_observations` | 854 | Сверяет одну личную покупку и один месяц с дневником той же анкеты. |
| `def` | `reusable_daily_observation` | 895 | Копирует выбранную версию наблюдения в свободный итог. |
| `async def` | `report_month_journal` | 902 | Добавляет ответы и выбирает запрошенный, текущий либо первый незаполненный месяц. |
| `def` | `reusable_career_month_checkin` | 1042 | Проверяет сохранённую редакцию решения и пустой план месяца. |
| `def` | `reusable_report_month_step` | 1048 | Находит шаг из шаблона или исходной записи, пока поле нового шага свободно. |
| `def` | `render_report_month_notes` | 1083 | Собирает только сохранённые записи рядом с их упражнениями и вопросами. |
| `def` | `report_month_notes_response` | 1138 | Отдаёт архив заметок как приватное вложение UTF-8. |
| `async def` | `save_report_month_note` | 1148 | Сохраняет шаг и итог одной версией после блокировки отчёта. |
| `async def` | `save_report_review_note` | 1193 | Сохраняет вывод по кварталу или году под блокировкой оплаченного отчёта. |
| `async def` | `save_report_year_followup` | 1229 | Сохраняет одну сверку года под блокировкой купленного отчёта. |

## `app/services/reports/month_practice.py`

Задания личного месяца по теме купленного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_report_months` | 170 | Подбирает упражнение по числу и предлагает повторный замер при возвращении темы. |
| `def` | `report_numerology` | 196 | Фиксирует исходные три месяца и продолжение в той же версии отчёта. |
| `def` | `individual_following_months` | 214 | Восстанавливает продолжение старого отчёта по сохранённому числу года. |

## `app/services/reports/month_reminders.py`

Доставляет добровольные напоминания о незаполненных месяцах отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DueMonthReminder` | 29 | Связывает дату сверки с упражнением и подтверждённым получателем. |
| `def` | `_delivery_enabled` | 40 | Использует общий переключатель уведомлений и настройки доставщика Telegram. |
| `def` | `_report_zone` | 45 | Возвращает часовой пояс, в котором опубликованы месяцы отчёта. |
| `async def` | `month_reminder_payload` | 51 | Показывает согласие и возможность включения для оплаченного заказа из Telegram. |
| `async def` | `set_month_reminder` | 75 | Сохраняет согласие под блокировкой отчёта, оставляя отметку уже отправленного дня. |
| `def` | `_due_day` | 96 | Возвращает местный день в дневном окне отправки. |
| `async def` | `_target` | 105 | До отправки проверяет владельца, оплату, согласие и отсутствие записи. |
| `async def` | `_claim` | 134 | Фиксирует одну попытку транзакционно перед обращением к Telegram. |
| `async def` | `deliver_month_reminders` | 148 | Посылает до одного напоминания на отчёт и местный месяц. |

## `app/services/reports/order_history.py`

Читает состояние покупок и доступность PDF для владельца заказа.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `can_restore_pdf` | 24 | Разрешает повторную сборку после сбоя PDF из проверенного текста. |
| `def` | `existing_report_pdf` | 29 | Возвращает существующий файл внутри хранилища отчётов. |
| `def` | `can_rebuild_unavailable_pdf` | 44 | Разрешает собрать пропавший выданный файл или повторить неудачную вёрстку. |
| `def` | `can_read_saved_report` | 49 | Разрешает читать сохранённый отчёт после оплаты, включая случай сбоя вёрстки. |
| `def` | `can_resume_generation` | 56 | Позволяет возобновить прерванную подготовку подтверждённого заказа. |
| `def` | `has_successful_payment` | 66 | Проверяет существование подтверждённой оплаты того же заказа и бота. |
| `def` | `latest_payment_status` | 73 | Возвращает статус последней попытки оплаты заказа в запросе витрины. |
| `async def` | `buyer_orders` | 81 | Читает страницу заказов или выбранный заказ без текста отчёта и реквизитов. |

## `app/services/reports/order_report_service.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportGenerationError` | 38 | — |
| `class` | `OrderReportService` | 54 | — |
| `def` | `__init__` | 62 | — |
| `async def` | `generate_for_order` | 70 | — |
| `async def` | `restore_paid_pdf` | 77 | Повторно собирает PDF оплаченного заказа под блокировкой заказа. |
| `async def` | `enqueue_paid_report` | 98 | Создаёт заявку на отчёт под блокировкой заказа до сохранения квитанции. |
| `async def` | `finish_paid_report` | 111 | Готовит отчёт по уже сохранённой квитанции и сохраняет ошибку отдельно от оплаты. |
| `async def` | `generate` | 147 | — |
| `async def` | `_rerender_pdf_from_saved_text` | 341 | — |
| `async def` | `_mark_order_completed` | 380 | — |
| `def` | `_profile_payload` | 389 | — |
| `def` | `_generation_input_payload` | 408 | — |
| `def` | `_jsonable` | 415 | — |

## `app/services/reports/paid_recovery.py`

Возобновляет подготовку заказов, оставшихся в очереди после остановки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `recover_queued_paid_reports` | 25 | Берёт давние заявки и пропускает заказы, занятые другими процессами. |
| `async def` | `run_paid_report_recovery` | 76 | Проверяет очередь при запуске и после каждого интервала. |

## `app/services/reports/pair_checkin_reminders.py`

Напоминает покупателю о сохранённой сверке договорённости.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_source` | 19 | Читает срок и редакцию именно той договорённости, которая ещё открыта. |
| `def` | `_valid_exercise` | 28 | Ограничивает очередь сверками оплаченного отчёта об отношениях. |
| `async def` | `_current_revision` | 33 | Перечитывает срок и итог под той же блокировкой, что редактор недели. |
| `async def` | `pair_checkin_reminder_view` | 59 | Показывает согласие только покупателю, у которого бот может напомнить. |
| `async def` | `set_pair_checkin_reminder` | 72 | Включает напоминание о текущем общем шаге или отзывает согласие. |
| `async def` | `deliver_pair_checkin_reminders` | 82 | Доставляет одно напоминание владельцу без ответов и данных второй анкеты. |

## `app/services/reports/pair_conversation.py`

Лист для совместного разговора по одной теме из парного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `pair_conversation` | 20 | Связывает лист с тем же упражнением, что и вторая неделя плана. |
| `def` | `conversation_for_practice` | 48 | Обновляет подсказку и формат черновика, не меняя сохранённую тему разговора. |

## `app/services/reports/pair_worked_examples.py`

Показывает, как перенести выбранную тему разговора в конкретную пробу и сверку.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PairExample` | 8 | Связывает два взгляда, общий шаг и два наблюдения о результате. |
| `def` | `pair_worked_example` | 148 | Возвращает заполненный вымышленный лист для PDF, читалки и плана. |

## `app/services/reports/pdf_generator.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_publish_pdf` | 22 | Публикует файл только после записи всех байтов в том же каталоге. |
| `class` | `_ChromiumRenderer` | 35 | Переиспользует Chromium и ограничивает число одновременно открытых контекстов. |
| `def` | `__init__` | 38 | Готовит состояние пула для ленивого запуска браузера. |
| `async def` | `render` | 46 | Печатает документ и повторяет печать при разрыве соединения с Chromium. |
| `async def` | `_get_browser` | 61 | Возвращает работающий браузер или ждёт общий запуск. |
| `async def` | `_start_browser` | 71 | Запускает браузер и драйвер после освобождения предыдущего экземпляра. |
| `async def` | `_print` | 84 | Печатает HTML и планирует закрытие контекста, включая отменённый запрос. |
| `async def` | `_close_context` | 107 | Закрывает контекст после завершения его создания. |
| `async def` | `_stop_runtime` | 115 | Освобождает браузер и драйвер Playwright. |
| `async def` | `close` | 130 | Дожидается запуска и освобождает оставшиеся ресурсы. |
| `async def` | `pdf_rendering_runtime` | 142 | Жизненный цикл браузера одного цикла событий сервера или пакетного запуска. |
| `class` | `PDFGenerator` | 159 | Собирает PDF через Chromium и поддерживает явный минимальный режим для тестов. |
| `def` | `__init__` | 162 | — |
| `async def` | `generate_from_html` | 167 | — |
| `async def` | `_generate_with_playwright` | 185 | Печатает HTML в изолированном контексте и сохраняет готовый PDF. |
| `def` | `_renderer_name` | 192 | — |
| `def` | `_timeout_seconds` | 204 | — |
| `def` | `_write_minimal_pdf` | 217 | — |

## `app/services/reports/practice_exercises.py`

Собирает пошаговые упражнения из листов, сохранённых в купленном отчёте.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PracticeExercise` | 36 | Один лист с вопросами и неделей, в итог которой попадают ответы. |
| `def` | `version` | 48 | Связывает черновик с текстом именно этого листа. |
| `def` | `practice_exercises` | 53 | Даёт листы наблюдений и числовые формы из подходящего отчёта. |
| `def` | `career_exercise` | 87 | Собирает лист выбранной недели из одинаковых полей обеих проб. |
| `def` | `vip_goal_exercise` | 111 | Объединяет годовую цель, время, расходы и договорённость в одном листе. |
| `def` | `solar_quarter_exercise` | 125 | Раскладывает первый квартальный шаг соляра на короткую запись и сверку. |
| `def` | `relationship_exercise` | 139 | Сохраняет одинаковые подписи в личном плане и пошаговом чате. |
| `def` | `request_review_view` | 155 | Возвращает сверку просьбы и заполненные поля из личного листа второй недели. |
| `def` | `pair_conversation_exercise` | 170 | Использует те же подписи полей в Telegram и редакторе личного плана. |
| `def` | `_legacy_exercise_block` | 182 | Читает старый веб-шаблон с отдельными полями по порядку. |
| `def` | `_saved_answers` | 199 | Читает заполненный лист, включая старые записи из веб-формы без маркера. |
| `def` | `child_observation_exercise` | 207 | Использует одну разметку эпизодов при сохранении и повторной сверке. |
| `def` | `support_exercise` | 221 | Собирает поля четвёртой недели детского отчёта. |
| `def` | `_saved_checkin_day` | 234 | Читает полную дату, которая при повторном открытии относится к тому же дню. |
| `def` | `_checkin_date_and_criterion` | 246 | Разделяет полную дату сверки и необязательный видимый признак результата. |
| `def` | `parse_pair_checkin_day` | 255 | Требует полную дату, которую можно снова открыть из календаря. |
| `def` | `career_checkin` | 262 | Берёт решение из заполненного листа четвёртой недели карьерного отчёта. |
| `def` | `child_support_checkin` | 276 | Выделяет выбранную поддержку и дату из сохранённой сверки четвёртой недели. |
| `def` | `child_support_result_exercise` | 290 | Открывает отдельный итог для выбранного способа поддержки и полной даты. |
| `def` | `child_support_view` | 305 | Возвращает два набора сохранённых эпизодов и решение первой недели. |
| `def` | `pair_checkin_view` | 324 | Выделяет исходную договорённость и полную дату из сохранённого разговора. |
| `def` | `pair_agreement_finished` | 343 | Закрывает сверку после двух наблюдений или сохранённого общего итога. |
| `def` | `_pair_agreement_complete` | 351 | Сохраняет завершённый статус как для совместного, так и для раздельного итога. |
| `def` | `_pair_agreement_answers` | 356 | Читает раздельные ответы и общий итог из двух прежних форматов. |
| `def` | `pair_agreement_view` | 366 | Связывает наблюдение каждого участника с его записью из второго занятия. |
| `def` | `pair_checkin_edit_revision` | 390 | Разрешает выбор даты, пока есть шаг и сверка остаётся открытой. |
| `def` | `pending_pair_checkin` | 399 | Возвращает срок открытой сверки и редакцию исходного разговора. |
| `def` | `replace_pair_checkin_day` | 406 | Меняет только дату в исходном рабочем листе, в том числе старого формата. |
| `def` | `exercise_answers` | 428 | Находит только целый блок этого упражнения в обычном тексте итога. |
| `def` | `split_exercise_note` | 444 | Разделяет свободный текст и поля только при однозначном блоке упражнения. |
| `def` | `render_exercise_note` | 458 | Записывает поля в обычный итог, сохраняя окружающий текст. |
| `def` | `finance_measurement_exercises` | 470 | Использует те же показатели в обычной и повторной проверке. |
| `def` | `finance_control_exercise` | 486 | Открывает контрольный замер после повторного и сохраняет доступ к введённым цифрам. |
| `def` | `_finance_followup` | 497 | Готовит шаг, показатель, дату и фактический результат повторной проверки. |
| `def` | `merge_finance_measurement` | 511 | Меняет только блок замера и позволяет удалить его пустыми полями. |
| `def` | `replace_exercise_answers` | 516 | Заменяет только поля одного листа и убирает полностью очищенный блок. |
| `def` | `finance_followup_exercise` | 528 | Находит лист сверки на неделе повторного замера. |
| `def` | `finance_followup_checkin` | 534 | Возвращает только открытую сверку с шагом и сохранённой полной датой. |
| `def` | `_finance_followup_date` | 542 | Оставляет календарную дату, пока для выбранного шага открыт результат. |
| `def` | `_finance_phase` | 550 | Возвращает форму замера и допустимые показатели из сохранённого блока. |
| `def` | `finance_measurement_view` | 562 | Готовит две формы и сравнение из сохранённых записей недель. |

## `app/services/reports/practice_links.py`

Ссылки к упражнениям и дневнику купленного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `PersonalTransitLink` | 62 | Отмечает точный транзит в исходном диапазоне личного календаря. |
| `class` | `PracticeLink` | 72 | Адрес плана и способ, которым покупатель к нему возвращается. |
| `def` | `week_url` | 84 | Открывает выбранную неделю в браузере заказа или личном чате. |
| `def` | `result_url` | 90 | Открывает редактор недели в браузере покупки или карточку недели в Telegram. |
| `def` | `repeat_url` | 96 | Открывает назначенный повтор или его сохранённый итог. |
| `def` | `report_month_url` | 104 | Открывает упражнение конкретного месяца из PDF. |
| `def` | `report_birthday_url` | 111 | Открывает пробу по числу дня рождения в первом месяце отчёта. |
| `def` | `report_year_practice_url` | 117 | Открывает годовое упражнение в первом месяце купленного отчёта. |
| `def` | `report_quarter_review_url` | 123 | Открывает трёхмесячную сверку в блоке выбранного месяца. |
| `def` | `report_year_review_url` | 129 | Открывает годовой итог по последнему месяцу плана. |
| `def` | `report_year_followup_url` | 135 | Открывает форму результата следующего шага из календаря. |
| `def` | `aspect_url` | 141 | Ведёт из PDF к тому же аспекту на исходном канале покупки. |
| `def` | `finance_dates_url` | 149 | Открывает карточку финансовых дат в личном плане. |
| `def` | `finance_event_url` | 155 | Открывает одну сохранённую дату в личном плане. |
| `def` | `current_finance_event_url` | 163 | Возвращает к выбранному упражнению в периоде календарного файла. |
| `def` | `conversation_url` | 173 | Открывает лист разговора в личном плане покупателя. |
| `def` | `exercise_url` | 177 | Открывает лист упражнения в браузере покупки или в личном чате. |
| `def` | `journal_period_url` | 195 | Открывает один период в браузере заказа или через бота. |
| `def` | `journal_quarter_url` | 203 | Открывает итоги конкретного квартала в дневнике владельца. |
| `def` | `month_report_callback` | 211 | Формирует кнопку для текущего или выбранного месяца отчёта. |
| `def` | `practice_report_callback` | 216 | Открывает ближайшее или выбранное упражнение купленного отчёта. |
| `def` | `practice_schedule_callback` | 221 | Открывает расписание купленного четырёхнедельного плана. |
| `def` | `practice_review_callback` | 226 | Открывает сохранённые итоги купленного плана. |
| `def` | `practice_queue_callback` | 231 | Открывает страницу ближайших сверок покупателя. |
| `def` | `practice_exercise_callback` | 237 | Открывает конкретный лист задания из плана купленного отчёта. |
| `def` | `finance_review_callback` | 242 | Открывает список дат или одну финансовую сверку в личном чате. |
| `def` | `current_finance_callback` | 248 | Открывает новый расчёт по выданной карте. |
| `def` | `solar_journal_callback` | 253 | Открывает годовой дневник или выбранную сверку в личном чате. |
| `def` | `_public_base` | 259 | Принимает настроенный публичный адрес без авторизационных данных и параметров. |
| `def` | `miniapp_public_base` | 274 | Проверяет адрес до показа кнопки на клавиатуре. |
| `def` | `miniapp_home_url` | 279 | Открывает главную страницу Mini App на проверенном адресе. |
| `def` | `miniapp_practice_url` | 285 | Открывает библиотеку Mini App с выбранным планом после входа Telegram. |
| `def` | `miniapp_orders_url` | 305 | Открывает историю покупок или конкретный заказ после входа через Telegram. |
| `def` | `miniapp_report_picker_url` | 314 | Открывает подбор программы, при входе учитывает выбранную анкету. |
| `def` | `miniapp_sky_url` | 323 | Открывает снимок, календарь или сравнение времени рождения в Mini App. |
| `def` | `miniapp_transit_observation_url` | 332 | Открывает в личном дневнике упражнение на минуту расчёта в чате. |
| `def` | `miniapp_saved_trials_url` | 340 | Открывает личные сохранённые пробы в Mini App. |
| `def` | `miniapp_mini_chart_url` | 347 | Открывает в подписанном Mini App карту сохранённого мини-разбора. |
| `def` | `miniapp_month_plan_url` | 353 | Открывает план нужной анкеты и месяца после входа в Telegram. |
| `def` | `miniapp_day_practice_url` | 359 | Ведёт к наблюдению дня по той же анкете. |
| `def` | `personal_month_callback` | 365 | Открывает месяц личной анкеты в Telegram. |
| `def` | `personal_month_day_draft_callback` | 370 | Открывает предпросмотр добавления дневного наблюдения к итогу его месяца. |
| `def` | `miniapp_report_trial_url` | 375 | Передаёт программу, анкеты и финансовую задачу в личный Mini App. |
| `def` | `_telegram_username` | 393 | Возвращает только имя, пригодное для публичной ссылки на бота. |
| `def` | `telegram_house_review_url` | 398 | Открывает наблюдение из календаря через проверку покупки в личном чате. |
| `def` | `_safe_telegram_username` | 406 | Удаляет начальный знак @ и проверяет допустимые символы. |
| `def` | `telegram_report_trial_url` | 412 | Передаёт в личный чат программу и при выборе задачу финансового примера. |
| `def` | `telegram_trial_review_url` | 423 | Формирует календарный переход в личный чат для проверки владельца пробы. |
| `def` | `telegram_order_resume_url` | 431 | Создаёт ссылку в чат, где бот проверит владельца сохранённого заказа. |
| `def` | `telegram_transit_url` | 438 | Формирует короткую ссылку из календаря в чат с ботом. |
| `def` | `parse_transit_start` | 446 | Проверяет ссылку до обращения к анкете и эфемеридам. |
| `def` | `miniapp_transit_url` | 456 | Открывает личный календарь подписанной анкеты на нужном событии. |
| `def` | `report_sky_event_url` | 467 | Выбирает адрес расчёта неба по исходному каналу покупки. |
| `def` | `report_sky_query_url` | 478 | Открывает расчёт в публичной читалке по настроенному HTTPS-адресу. |
| `def` | `parse_sky_start` | 487 | Читает только допустимую минуту UTC из ссылки отчёта. |
| `def` | `telegram_month_plan_url` | 497 | Ведёт к упражнению через личный чат с ботом. |
| `def` | `miniapp_solar_journal_url` | 505 | Открывает проверенный отчёт на экране годового дневника. |
| `def` | `miniapp_child_observations_url` | 513 | Открывает лист наблюдений в плане детского отчёта. |
| `def` | `telegram_practice_link` | 518 | Открывает основной план в чате и добавляет доступные разделы Mini App. |
| `def` | `_web_journal_base` | 536 | Допускает адрес витрины по HTTPS и локальную тестовую ссылку. |
| `def` | `web_trial_review_url` | 546 | Возвращает ссылку из календаря на заметку, закрытую cookie владельца. |
| `def` | `report_practice_link` | 553 | Возвращает адрес на исходном канале покупки, когда он настроен. |

## `app/services/reports/practice_plan.py`

Готовит тематический план действий с результатом для дневника.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_finance_event_basis` | 146 | Подписывает дату и аспект, использованные при выборе проверки. |
| `def` | `_finance_trial` | 152 | Восстанавливает две исходные недели проверки для VIP и прежних планов. |
| `def` | `_natal_practice` | 162 | Выбирает действие по устойчивому или точно рассчитанному знаку Меркурия. |
| `def` | `_solar_practice` | 172 | Привязывает проверку квартала к дому Солнца в выбранном соляре. |
| `def` | `_pair_practice` | 185 | Берёт первый вопрос и проверяемое сопоставление из двух карт. |
| `def` | `saved_practice_steps` | 210 | Читает четыре недели в том виде, в котором они сохранены с отчётом. |
| `def` | `practice_plan` | 220 | Собирает четыре шага и подставляет связанные с ними результаты расчёта. |

## `app/services/reports/practice_queue.py`

Собирает ближайшие сверки отчётов и бесплатных проб.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `sort_practice_queue` | 31 | Сначала показывает назначенные даты, сохраняя порядок для одинаковых сроков. |
| `def` | `trial_reviews_in_queue` | 39 | Показывает сохранённые пробы рядом с другими назначенными сверками. |
| `def` | `practice_queue_query` | 47 | Берёт готовый отчёт или сохранённый расчёт оплаченного заказа вместе с прогрессом. |
| `async def` | `collect_practice_queue` | 68 | Показывает одну открытую сверку каждого вида и при необходимости первый шаг. |
| `async def` | `telegram_practice_queue` | 138 | Подбирает сверки среди заказов и сохранённых проб этого аккаунта и бота. |

## `app/services/reports/practice_reminders.py`

Планирует добровольные напоминания в личном чате Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DueReminder` | 44 | Идентифицирует владельца и одну сверку в её местный день. |
| `def` | `due_practice_week` | 57 | Выбирает невыполненную неделю только в её день после девяти утра. |
| `async def` | `_current_target` | 78 | Перепроверяет заказ, согласие и план под блокировкой отчёта. |
| `async def` | `_claim` | 103 | Сохраняет отметку прежде, чем станет возможен вызов Telegram. |
| `def` | `_plan_button` | 120 | Открывает нужную неделю прямо из личного напоминания. |
| `async def` | `deliver_practice_reminders` | 135 | Обрабатывает сверки, которые пришлись на местный сегодняшний день. |
| `async def` | `run_practice_reminders` | 190 | Проверяет наступившие даты раз в минуту до остановки приложения. |

## `app/services/reports/practice_repeat_reminders.py`

Напоминает о конкретном повторе недели при сохранённом согласии.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `repeat_reminder_key` | 20 | Возвращает постоянный ключ повтора, помещающийся в строку согласия. |
| `def` | `_valid_key` | 25 | Выделяет согласия на повтор платного плана в общей таблице. |
| `def` | `_open_repeat_callback` | 30 | Направляет кнопку сообщения к конкретному повтору. |
| `async def` | `_current_revision` | 35 | Читает дату и редакцию под той же блокировкой, что редактирование плана. |
| `async def` | `repeat_reminder_view` | 59 | Показывает согласие рядом с текущей датой повтора в купленном плане. |
| `async def` | `set_repeat_reminder` | 69 | Включает напоминание только для актуального повтора Telegram-покупки. |
| `async def` | `deliver_practice_repeat_reminders` | 82 | Доставляет одно добровольное напоминание на сохранённую дату повтора. |

## `app/services/reports/quality_checker.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `QualityCheckResult` | 13 | — |
| `def` | `calculated_references` | 63 | Готовит подписи из сохранённого расчёта для натальной карты и карты соляра. |
| `def` | `resolve_calculated_references` | 84 | Проверяет ссылки модели и подставляет рассчитанные значения в читательский текст. |
| `class` | `ReportQualityChecker` | 102 | — |
| `def` | `check` | 104 | — |
| `def` | `_normalize` | 149 | — |

## `app/services/reports/quarter_examples.py`

Заполненные примеры трёхмесячной сверки по темам отчётов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `quarter_review_example` | 146 | Выбирает вымышленный пример по программе и сохранённой теме отчёта. |

## `app/services/reports/relationship_practice.py`

Готовит личную просьбу или сверку договорённости для отчёта об отношениях.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `pair_agreement_for_practice` | 15 | Обновляет поля сверки в личном плане, сохраняя тему из выданного отчёта. |
| `def` | `request_review` | 30 | Готовит вопросы четвёртой недели для сверки личной просьбы. |
| `def` | `relationship_practice` | 58 | Берёт направление из сохранённого упражнения и добавляет вопросы для записи. |

## `app/services/reports/relationship_request_examples.py`

Хранит вымышленные примеры личной просьбы и её последующей сверки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `RequestExample` | 7 | Связывает четыре поля разговора с тремя полями его итога. |

## `app/services/reports/reminder_recipient.py`

Проверяет владельца и заказ перед напоминанием в Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReminderRecipient` | 20 | Содержит только сведения для проверки разрешённого получателя. |
| `async def` | `report_reminder_recipient` | 29 | Блокирует владельца и отчёт в том же порядке, что и команды дневника. |

## `app/services/reports/renderer.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportRenderer` | 66 | — |
| `def` | `__init__` | 68 | — |
| `def` | `render_html` | 82 | — |
| `def` | `report_file_path` | 241 | Возвращает путь к PDF и позволяет найти его HTML даже после сбоя рендера. |
| `async def` | `render_pdf` | 245 | — |
| `def` | `_load_css` | 279 | — |
| `def` | `build_sections` | 291 | Разделяет сохранённый разбор на главы для PDF и чтения в Mini App. |
| `def` | `flush` | 299 | — |
| `def` | `reading_chapters` | 353 | Собирает главы и видимые покупателю выписки только из сохранённого отчёта. |
| `def` | `_reading_month_continuation` | 563 | Группирует последующие пробы по три и оставляет прежние главы на своих местах. |
| `def` | `_reading_pair_chapters` | 572 | Открывает в читалке совместные упражнения из сохранённых карт. |
| `def` | `_reading_life_path` | 620 | Добавляет сохранённый жизненный путь и его формулу в читалку. |
| `def` | `_reading_birthdays` | 632 | Показывает сохранённое число и упражнение без пересчёта по анкете. |
| `def` | `_make_insight` | 642 | Показывает связь с картой в обзоре, если она дана в разделе. |
| `def` | `_build_insight_cards` | 652 | выбирает краткие фрагменты с заголовками исходных разделов. |
| `def` | `_build_recommendations` | 662 | — |
| `def` | `_build_checklist` | 697 | — |
| `def` | `_build_upsell` | 711 | Готовит следующий шаг с учётом программы и доступной точности карты. |
| `def` | `_date_ru` | 723 | — |
| `def` | `_time_ru` | 739 | — |

## `app/services/reports/report_renderer.py`

## `app/services/reports/report_review_reminders.py`

Управляет согласиями и доставкой напоминаний о записях в карте отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_delivery_enabled` | 37 | Использует общий переключатель Telegram-напоминаний. |
| `def` | `_order_allows_reminders` | 42 | Ограничивает доставку покупкой через Telegram. |
| `def` | `_in_window` | 47 | Проверяет календарный день и время отправки в сохранённой зоне. |
| `class` | `ReportReviewReminders` | 54 | Сохраняет согласие на дату и обрабатывает одну попытку отправки. |
| `def` | `_button` | 71 | Ведёт к той же записи в приватной читалке. |
| `def` | `_view` | 80 | Показывает срок и состояние отправки в часовом поясе отчёта. |
| `async def` | `views` | 105 | Загружает статусы всех открытых сверок отчёта одним запросом. |
| `async def` | `view_one` | 120 | Читает согласие на сверку одной редакции упражнения. |
| `async def` | `_scheduled` | 127 | Возвращает версию актуальной сверки, если её итог открыт. |
| `async def` | `set` | 138 | Меняет согласие под блокировкой заказа только для актуальной даты. |
| `async def` | `_target` | 163 | Перечитывает согласие и покупку под теми же блокировками, что читалка. |
| `async def` | `claim` | 205 | Резервирует попытку до сети, чтобы один срок не дал два сообщения. |
| `async def` | `deliver` | 218 | Доставляет напоминания со свежей проверкой после резервирования. |

## `app/services/reports/report_theme.py`

## `app/services/reports/samples.py`

Публичные образцы PDF и их фрагменты с вымышленными анкетами.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `finance_sample_focus` | 36 | Распознаёт задачу финансового примера независимо от точности анкеты. |
| `def` | `child_sample_focus` | 42 | Распознаёт ситуацию детского примера для обеих анкет. |
| `def` | `sample_product_code` | 48 | Относит публичный пример к программе, которая доступна в каталоге. |
| `def` | `sample_release_path` | 60 | Хранит версии по полному хешу и позволяет найти короткую ссылку читалки. |
| `def` | `sample_directory` | 66 | Выбирает установленный комплект с собственным индексом и контрольными суммами. |
| `def` | `report_sample_asset_file` | 75 | Читает опубликованную версию или файл, на который уже ссылается читалка. |
| `def` | `report_sample_file` | 104 | Возвращает только подготовленный образец каталога. |
| `def` | `report_sample_url` | 109 | Возвращает адрес образца, доступного до заполнения анкеты. |
| `def` | `report_sample_worksheet_file` | 115 | Находит опубликованный лист пробы для того же варианта PDF. |
| `def` | `report_sample_worksheet_url` | 122 | Даёт открытый адрес рабочего листа по вымышленной анкете. |
| `def` | `_sample_readings` | 129 | Кэширует фрагменты до следующего обновления файла. |
| `def` | `_sample_record` | 138 | Читает описание опубликованного PDF с учётом замены файла индекса. |
| `def` | `report_sample_reading` | 149 | Возвращает фрагмент опубликованного образца каталога. |
| `def` | `report_sample_pages` | 157 | Читает проверенное число страниц опубликованного образца. |
| `def` | `date_only_sample_code` | 164 | Находит опубликованный пример для анкеты без времени рождения. |
| `def` | `report_sample_view` | 170 | Возвращает ссылки витрины на PDF и фрагменты того же документа. |
| `def` | `date_only_sample_view` | 178 | Находит пример, рассчитанный без времени рождения. |
| `def` | `finance_sample_views` | 184 | Показывает доступные образцы каждой финансовой задачи. |
| `def` | `child_sample_views` | 189 | Показывает полные образцы для выбранной ситуации детского разбора. |
| `def` | `_sample_focus_views` | 194 | Подбирает примеры для каждой задачи с известным и неизвестным временем рождения. |

## `app/services/reports/saved_trials.py`

Подписывает просмотренное упражнение и готовит сохранённую пробу для читалки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_trial_signature` | 39 | Отделяет подпись бесплатной пробы от других подписей приложения. |
| `def` | `_encode_trial_payload` | 44 | Сериализует пробу одинаково для подписи и проверки повторного сохранения. |
| `def` | `issue_trial_save_token` | 49 | Связывает показанное упражнение и его настройки с владельцем. |
| `def` | `verify_trial_save_token` | 57 | Проверяет целостность и владельца пробы перед записью в БД. |
| `async def` | `persist_trial_snapshot` | 78 | Сохраняет проверенный снимок под блокировкой владельца либо возвращает исходную запись. |
| `def` | `saved_trial_payload` | 98 | В списке отдаёт только подписи и признак заполненной заметки. |
| `def` | `update_saved_trial_review` | 120 | Меняет версию события при переносе даты, завершении или повторном открытии сверки. |
| `async def` | `pending_trial_reviews` | 128 | Читает даты и заголовки открытых сверок без загрузки личных записей. |
| `def` | `saved_finance_measurement_sheet` | 159 | Восстанавливает первый замер из схемы именно этой бесплатной пробы. |
| `def` | `normalized_trial_note` | 169 | Готовит числовой блок пробы в формате оплаченного финансового листа. |
| `class` | `SavedTrialMeasurementsChanged` | 178 | Сохраняет актуальные значения для сравнения с черновиком. |
| `def` | `__init__` | 181 | Передаёт редактору свежие значения, с которыми конфликтует черновик. |
| `def` | `update_saved_finance_measurements` | 187 | Меняет отредактированные поля, сохраняя свободную заметку и независимые правки. |
| `def` | `_relationship_trial_sheet` | 206 | Возвращает лист разговора из сохранённой версии оплаченного отчёта. |
| `def` | `_structured_trial_sheet` | 218 | Находит тот же рабочий лист в оплаченной программе. |
| `async def` | `matching_trial_notes` | 229 | Выбирает исходную пробу заказа или последнюю подходящую запись для прежних заказов. |

## `app/services/reports/snapshot.py`

Фиксирует расчёты и практические материалы, которые попадут в PDF.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `report_snapshot` | 24 | Одинаково комплектует оплаченный отчёт и предпросмотр. |
| `def` | `pair_report_snapshot` | 83 | Добавляет к личному отчёту расчёты пары и фиксирует совместный план. |

## `app/services/reports/solar_goal_example.py`

Связывает вымышленную годовую цель с датами практик из планера.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SolarGoalCase` | 12 | Описывает одну проверяемую цель и учебные записи к ней. |
| `def` | `build_solar_goal_example` | 110 | Подставляет местные даты четырёх сверок в пример для дома Солнца. |

## `app/services/reports/solar_goal_measurements.py`

Сохраняет и сравнивает две пары замеров по одному показателю.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SolarMeasurementConflict` | 20 | Отклоняет изменение замера по устаревшей версии. |
| `def` | `_number` | 24 | Разбирает локальный ввод, сохраняя различие между нулём и пропуском. |
| `def` | `_decimal_text` | 34 | Форматирует точное число без незначащих нулей. |
| `def` | `solar_measurement_view` | 44 | Показывает записанные значения и сравнение двух полных пар. |
| `async def` | `load_solar_measurements` | 58 | Читает сохранённые листы только выбранного отчёта. |
| `def` | `solar_measurement_review` | 66 | Описывает незавершённый лист без имени показателя и значений. |
| `async def` | `next_solar_measurements` | 81 | Находит самый ранний открытый лист для каждого доступного планера. |
| `async def` | `save_solar_measurement` | 103 | Сохраняет лист после блокировки отчёта и проверки редакции. |

## `app/services/reports/solar_journal.py`

Связывает годовой планер с личными записями владельца отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `SolarNoteConflict` | 33 | Отклоняет устаревшую запись, когда она отличается от сохранённой. |
| `async def` | `load_solar_journal` | 37 | Открывает оплаченный планер владельцу и блокирует отчёт перед записью. |
| `def` | `_solar_cycle_chart` | 57 | Читает год возврата и натальные положения только из снимка отчёта. |
| `def` | `_solar_cycle_priority_template` | 69 | Подставляет цель и признак результата в стандартный блок приоритета. |
| `def` | `solar_cycle_priority_draft` | 81 | Добавляет приоритет к свободной заметке, сохраняя её текст. |
| `async def` | `solar_trial_priority` | 90 | Предлагает цель из пробы для той же анкеты, даты возврата и города соляра. |
| `async def` | `related_solar_cycles` | 111 | Связывает соседние оплаченные циклы одной анкеты, не раскрывая другие заказы. |
| `async def` | `compare_solar_cycle_period` | 171 | Сопоставляет одинаковый номер периода с уже проверенным предыдущим циклом. |
| `def` | `card` | 186 | Сохраняет исходные даты и упражнение из снимка выбранного цикла. |
| `def` | `_next_unwritten_period` | 204 | Выбирает первую незаполненную сверку текущего или будущего периода. |
| `def` | `_journal_review` | 209 | Находит записи для сравнения и ближайший период без личного ответа. |
| `def` | `_quarter_recaps` | 220 | Собирает хронологию приоритета и готовые наблюдения по каждому кварталу. |
| `async def` | `next_solar_reviews` | 248 | Читает только номера записанных периодов для уже доступных владельцу планеров. |
| `async def` | `solar_journal_payload` | 277 | Показывает зафиксированные упражнения, отметку текущего периода и личные записи. |
| `def` | `solar_notes_response` | 329 | Готовит текстовый архив сохранённых ответов в порядке периодов. |
| `async def` | `save_solar_note` | 358 | Редактирует заметку после блокировки родительского отчёта вызывающим кодом. |

## `app/services/reports/solar_note_content.py`

Читает приоритеты и наблюдения из заметок годового дневника.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `solar_next_cycle_goal` | 26 | Читает явно заполненную строку «Что беру в следующий цикл». |
| `def` | `_read_priority_block` | 35 | Распознаёт только полностью размеченный блок, сохраняя произвольный текст. |
| `def` | `read_solar_priority` | 49 | Находит последний целый блок приоритета в записи. |
| `def` | `merge_chat_solar_priority` | 57 | Заменяет блок приоритета из чата, сохраняя остальной итог периода. |
| `def` | `solar_note_observation` | 80 | Возвращает наблюдения, пропуская приоритеты и незаполненный шаблон квартала. |

## `app/services/reports/solar_reminders.py`

Доставляет добровольные напоминания к незаполненным сверкам соляра.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DueSolarReminder` | 27 | Описывает конкретную дату, период и владельца напоминания. |
| `def` | `solar_reminders_available` | 38 | Проверяет, включены ли напоминания и доставка в Telegram. |
| `async def` | `paid_solar_reminder_order` | 43 | Разрешает подписку для завершённой покупки через Telegram. |
| `async def` | `set_solar_reminder` | 52 | Меняет согласие, сохраняя прежние попытки отправки. |
| `def` | `_due_period` | 77 | Ищет сверку на местную календарную дату после девяти утра. |
| `async def` | `_target` | 92 | Перепроверяет согласие, период и наличие записи под блокировками. |
| `async def` | `_claim` | 115 | Отмечает попытку в БД перед вызовом Telegram. |
| `async def` | `deliver_solar_reminders` | 131 | Отправляет уведомления для актуальных дат по часовому поясу владельца. |

## `app/services/reports/solar_review.py`

Сохраняет сверки соляра и экспортирует их в личный календарь.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `solar_quarter_overview` | 60 | Связывает сохранённые кварталы с тремя периодами и датой их общей сверки. |
| `def` | `solar_review_schedule` | 97 | Выбирает дату около середины квартала и привязывает её к действию. |
| `def` | `solar_month_planner` | 121 | Разбивает местные даты каждого квартала на три периода с личной сверкой. |
| `def` | `_legacy_solar_parameters` | 159 | Читает исходные значения прежнего отчёта той же версии эфемерид. |
| `def` | `has_solar_reviews` | 179 | Определяет доступность выгрузки по готовому PDF без пересчёта на витрине. |
| `async def` | `get_solar_reviews` | 191 | Читает зафиксированные даты либо восстанавливает их из сохранённой карты. |
| `def` | `get_solar_months` | 207 | Возвращает планер, зафиксированный для готового отчёта о соляре. |
| `async def` | `rebuild_solar_planner_snapshot` | 220 | Восстанавливает недостающий планер по сохранённому расчёту раннего PDF. |
| `def` | `_quarter_review_event` | 231 | Сохраняет идентичность квартальной сверки в обеих выгрузках. |
| `def` | `solar_reviews_ical` | 244 | Пишет четыре события на весь день со стабильными непрозрачными UID. |
| `def` | `solar_reviews_response` | 257 | Отдаёт календарь как вложение с приватными заголовками. |
| `def` | `solar_months_response` | 272 | Выгружает двенадцать сверок с общими UID для совпавших квартальных дат. |

## `app/services/reports/solar_roadmap.py`

Связывает двенадцать периодов соляра с последовательными практическими действиями.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `with_solar_roadmap` | 33 | Добавляет шаги к прежнему планеру и сохраняет формулировки уже выданного отчёта. |

## `app/services/reports/themes.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `validate_cover_theme` | 40 | Принимает только доступное оформление или выбор по умолчанию. |
| `class` | `ReportTheme` | 47 | — |
| `def` | `build_theme` | 62 | — |

## `app/services/reports/transit_details.py`

Читает сохранённый момент аспекта для PDF и личных календарей.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `transit_details` | 10 | Показывает время только при наличии сохранённого момента со смещением UTC. |
| `def` | `_longitude_note` | 39 | Подписывает две сохранённые долготы, согласующиеся с заявленным углом. |

## `app/services/reports/trial.py`

Готовит одно упражнение из программы выбранного отчёта до покупки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `TrialCalculation` | 34 | Хранит показанные формулы личного месяца и момент события из пробы. |
| `class` | `TrialMonthPractice` | 42 | Одно задание из дневника личных месяцев полного отчёта. |
| `class` | `TrialWorksheet` | 51 | Поля и шаблон записи из того же листа, который входит в полный отчёт. |
| `class` | `ReportTrial` | 62 | Содержимое одной карточки с посильным действием и критерием. |
| `def` | `solar_trial_context` | 73 | Возвращает подпись города и местного времени для пробы и готовой карты. |
| `def` | `build_report_trial` | 79 | Использует расчёт и упражнения PDF без заказа, полного календаря соляра или генерации текста. |
| `def` | `trial_from_report_snapshot` | 116 | Берёт короткую пробу и поля для записи из того же расчёта, что и полный отчёт. |

## `app/services/reports/trial_focus.py`

Связывает тему бесплатной пробы с настройкой соответствующего отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `trial_focus_label` | 14 | Возвращает подпись темы, доступной именно для этой программы. |
| `def` | `trial_focus_fields` | 20 | Передаёт выбранную тему в расчёт пробы или ссылку к ней. |

## `app/services/reports/trial_pdf.py`

Собирает рабочий лист по снимку бесплатной пробы.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_web_trial_signature` | 27 | Привязывает подпись листа к витрине, программе и текущему браузеру. |
| `def` | `issue_web_trial_worksheet_token` | 33 | Подписывает показанную пробу, не включая исходную анкету или cookie. |
| `def` | `verify_web_trial_worksheet_token` | 46 | Восстанавливает только лист, подписанный для той же страницы и сессии. |
| `def` | `trial_worksheet_html` | 55 | Берёт только показанное упражнение, общие расчёты и пустые поля для наблюдений. |
| `async def` | `render_trial_worksheet` | 70 | Печатает лист в общей очереди Chromium и возвращает байты без временного файла. |

## `app/services/reports/trial_reminders.py`

Доставляет добровольные напоминания о бесплатной сверке в личный чат.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_delivery_enabled` | 24 | Использует те же переключатели, что и рабочий цикл напоминаний. |
| `async def` | `_profile_zone` | 29 | Проверяет принадлежность анкеты и возвращает её часовой пояс. |
| `def` | `_view` | 37 | Описывает согласие, срок и результат доставки для экрана сверки. |
| `def` | `_can_enable` | 50 | Проверяет наличие личного чата и прямой ссылки на сверку. |
| `async def` | `trial_reminder_view` | 56 | Читает напоминание для одной открытой сверки владельца. |
| `async def` | `set_trial_reminder` | 67 | Меняет согласие на дату текущей незавершённой сверки под блокировкой владельца. |
| `async def` | `cancel_trial_reminder` | 91 | Отзывает согласие для прежней даты, сохраняя отметку о возможной отправке. |
| `def` | `_in_window` | 99 | Проверяет календарный день и часы доставки в сохранённой зоне. |
| `async def` | `_target` | 105 | Перечитывает сверку после блокировки владельца, как это делают её редакторы. |
| `async def` | `_claim` | 127 | Фиксирует попытку до сети, чтобы неопределённый ответ Telegram не привёл к дублю. |
| `async def` | `deliver_trial_reminders` | 139 | Отправляет одно сообщение владельцу в день открытой сверки с согласием. |

## `app/services/reports/vip_start.py`

Подбирает варианты первого шага из купленного плана VIP.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `vip_start` | 11 | Связывает три тематических упражнения и вопрос личного месяца. |

## `app/services/reports/web_trials.py`

Сохраняет показанные пробы покупателя веб-витрины.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_saved_worksheet` | 24 | Создаёт рабочий лист с теми подписями, которые были показаны в пробе. |
| `def` | `web_trial_form` | 37 | Возвращает редактируемые поля, свободную заметку и нетронутый спорный черновик. |
| `def` | `write_web_trial_note` | 62 | Собирает существующий формат заметки из отдельных полей формы. |
| `def` | `trial_resume_fields` | 82 | Оставляет поля анкеты и отчёта для повторного открытия формы. |
| `def` | `web_trial_key` | 88 | Связывает показанную пробу с данными, по которым она была рассчитана. |
| `def` | `web_trial_records` | 93 | Ограничивает запрос пробами этого браузерного покупателя. |
| `async def` | `find_web_trial` | 98 | Ищет пробу в аккаунте покупателя и при записи блокирует её версию. |
| `async def` | `web_trial_page` | 108 | Возвращает последние пробы и курсор перехода к более ранним. |
| `async def` | `save_web_trial` | 121 | Сохраняет один просмотр упражнения и его анкеты при повторной отправке формы. |

## `app/services/reports/year_followup_reminders.py`

Управляет добровольными уведомлениями о сверке годового шага.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_valid_period` | 17 | Проверяет формат месяца перед обращением к сохранённому плану. |
| `def` | `_open_followup` | 22 | Открывает сверку в личном чате без зависимости от адреса Mini App. |
| `async def` | `_current_revision` | 27 | Перечитывает открытый шаг под блокировкой отчёта, которую держит вызывающая сторона. |
| `async def` | `_telegram_order` | 46 | Ограничивает настройку заказом Telegram с доступным дневником. |
| `async def` | `year_followup_reminder_view` | 55 | Показывает срок и согласие рядом с открытой сверкой. |
| `async def` | `set_year_followup_reminder` | 65 | Принимает согласие только для версии сверки, показанной владельцу. |
| `async def` | `deliver_year_followup_reminders` | 81 | Доставляет добровольные напоминания в назначенный местный день. |

## `app/services/runtime_index.py`

Необязательный индекс справочников для серверов с ограниченной памятью.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `fingerprint` | 18 | Проверяет соответствие индекса каталогу, алгоритму поиска и версии GeoNames. |
| `def` | `bucket` | 36 | Выбирает одинаковую часть индекса на машинах сборки и запуска. |
| `def` | `runtime_index` | 42 | Открывает явно выбранный локальный архив на всё время жизни процесса. |
| `class` | `Lookup` | 57 | Читает только блоки с запрошенными названиями или идентификаторами городов. |
| `def` | `__init__` | 60 | Запоминает формат записи и ограничивает число блоков в памяти. |
| `def` | `read` | 65 | Распаковывает небольшой блок без извлечения файлов на диск. |
| `def` | `__getitem__` | 71 | Возвращает запись, используя полный ключ для различения совпавших хешей. |
| `def` | `get` | 77 | Сохраняет поведение словаря при отсутствии города. |

## `app/services/settings/__init__.py`

## `app/services/settings/report_settings.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ReportSettingsService` | 11 | — |
| `def` | `__init__` | 13 | — |
| `async def` | `get_or_create` | 17 | — |

## `app/services/telegram/__init__.py`

файл `app/services/telegram/__init__.py` описывает часть проекта ASTRO AI.

## `app/services/telegram/api_session.py`

Выбор официального сервера Telegram для Bot API.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `telegram_session_options` | 6 | Подключает отдельную сессию только при выборе Telegram Test Environment. |

## `app/services/telegram/delivery.py`

## `app/services/telegram/dry_run.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DryRunTelegramSession` | 15 | — |
| `def` | `__init__` | 23 | — |
| `async def` | `close` | 29 | — |
| `async def` | `stream_content` | 33 | — |
| `async def` | `make_request` | 46 | — |
| `def` | `_message` | 71 | — |
| `async def` | `close_bot_safely` | 85 | — |

## `app/services/telegram/report_actions.py`

Кнопки перехода от готового PDF к личной практике в Telegram.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `report_action_buttons` | 24 | Добавляет личный план и годовой дневник в чате. |
| `def` | `report_delivery_keyboard` | 38 | Прикрепляет переходы к чтению и упражнениям к личной выдаче PDF. |
| `def` | `report_reading_button` | 57 | Открывает сохранённый текст покупателя в читалке Mini App. |
| `def` | `report_month_button` | 76 | Даёт доступ к месяцам по сохранённому расчёту прямо в чате. |
| `def` | `report_finance_button` | 84 | Показывает финансовые даты только для готового отчёта с расчётом. |
| `def` | `report_exercise_button` | 92 | Даёт перейти к первому пошаговому листу прямо от сообщения с PDF. |

## `app/services/telegram_delivery.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_delivery_error` | 38 | Убирает токен до обрезки и скрывает персональные данные в сообщении администратору. |
| `def` | `_pending_paid_pdfs` | 46 | Возвращает готовую очередь с наступившим сроком отправки. |
| `def` | `_failed_to_connect` | 56 | Отличает сбой до установления соединения от потери ответа после запроса. |
| `class` | `TelegramDeliveryResult` | 63 | — |
| `async def` | `run_telegram_pdf_delivery` | 77 | Проверяет очередь документов при запуске и затем по расписанию. |
| `class` | `TelegramDeliveryService` | 88 | — |
| `def` | `__init__` | 92 | — |
| `async def` | `send_message` | 98 | — |
| `async def` | `send_document` | 167 | — |
| `async def` | `complete_paid_report` | 280 | Сохраняет оплату и очередь PDF одной транзакцией, затем начинает отправку. |
| `async def` | `deliver_pending_pdf` | 295 | Резервирует одну попытку и сохраняет резерв до запроса в Telegram. |
| `async def` | `recover_pending_pdfs` | 331 | Достаёт небольшую партию доступных отправок активных ботов. |
| `async def` | `resend_report` | 351 | Посылает отчёт явно или использует уже начатую очередь доставки. |
| `async def` | `_send_saved_report` | 364 | Находит сохранённый файл и отправляет его владельцу. |
| `async def` | `notify_payment_success` | 393 | — |
| `async def` | `notify_report_ready` | 407 | — |
| `async def` | `notify_generation_failed` | 411 | — |
| `async def` | `send_report_pdf` | 425 | — |
| `async def` | `send_report_pdf_with_bot` | 440 | — |
| `async def` | `send_report_pdf_from_db_token` | 464 | — |
| `def` | `_resolve_pdf_path` | 469 | — |
| `def` | `_normalize_path` | 475 | — |
| `class` | `_TokenResult` | 491 | — |
| `async def` | `_get_token` | 497 | — |
| `async def` | `_log_and_result` | 515 | — |

## `app/utils/__init__.py`

## `app/utils/dates.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `normalize_birth_input` | 113 | Приводит цифры и пробелы к обычной записи, удаляет невидимые метки копирования. |
| `class` | `ValidationError` | 120 | — |
| `class` | `BirthInputError` | 125 | Сообщение об ошибке даты или времени с именем поля формы. |
| `def` | `__init__` | 130 | Позволяет указать поле второй анкеты на витрине. |
| `class` | `DateParseError` | 138 | — |
| `class` | `TimeParseError` | 143 | — |
| `def` | `split_birth_datetime` | 148 | Отделяет часы, вставленные вместе с датой, перед проверкой каждого поля. |
| `def` | `_possible_birth_date` | 180 | Подтверждает дату или наличие допустимых вариантов для уточнения. |
| `def` | `_merge_birth_times` | 189 | Сверяет два значения и сохраняет запись с явно указанным смещением. |
| `def` | `_labeled_birth_details` | 203 | Разносит подписанные строки в любом порядке и обнаруживает повторы. |
| `def` | `split_birth_details` | 229 | Читает дату с местом и, если указано, время из одной строки. |
| `def` | `split_birth_form_fields` | 257 | Разносит вставленные данные по полям и просит уточнить противоречия. |
| `def` | `utc_now` | 278 | — |
| `def` | `to_timezone` | 283 | — |
| `def` | `age_on` | 288 | Возвращает возраст в полных годах на указанную дату. |
| `def` | `parse_practice_date` | 293 | Читает календарную дату старта, включая будущие и относительные дни. |
| `def` | `_numeric_birth_date` | 315 | Проверяет возможные даты и предлагает точный выбор при неоднозначной записи. |
| `def` | `parse_birth_date` | 346 | — |
| `def` | `_hour_with_period` | 399 | Уточняет час по указанию части суток или по AM/PM. |
| `def` | `_clock_number` | 422 | Читает одно число часов или минут, записанное цифрами или словами. |
| `def` | `_spoken_clock_time` | 438 | Возвращает точное время или предлагает два значения разговорной записи. |
| `def` | `_spoken_clock_parts` | 459 | Читает часы и минуты из фразы вроде «восемь часов сорок пять минут». |
| `def` | `_relative_clock_time` | 481 | Разбирает половину, четверть и заданное число минут до следующего часа. |
| `def` | `_clean_birth_clock` | 508 | Убирает подпись поля и завершающую пунктуацию перед разбором часов. |
| `def` | `parse_birth_time_with_offset` | 527 | Читает местное время и явное смещение для последующей сверки с городом. |
| `def` | `parse_birth_time` | 553 | разбирает часы и минуты без смещения, если город для проверки не указан. |
| `def` | `validate_name` | 599 | — |
| `def` | `validate_city` | 609 | — |
| `def` | `format_date_ru` | 619 | — |
| `def` | `format_time_ru` | 626 | — |

## `app/utils/files.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `ensure_dir` | 7 | — |
| `def` | `unique_filename` | 14 | — |

## `app/utils/money.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `format_money` | 6 | — |

## `app/utils/security.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `sha256_hex` | 7 | — |
| `def` | `verify_secret` | 12 | — |
| `def` | `mask_secret` | 17 | — |

## `app/workers/__init__.py`

## `app/workers/celery_app.py`

## `app/workers/tasks.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `generate_report_task` | 7 | — |
| `def` | `send_report_to_user_task` | 18 | — |

## `migrations/env.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_is_async_url` | 23 | — |
| `def` | `run_migrations_offline` | 28 | — |
| `def` | `do_run_migrations` | 42 | — |
| `async def` | `run_async_migrations` | 49 | — |
| `def` | `run_sync_migrations` | 63 | — |
| `def` | `run_migrations_online` | 77 | — |

## `migrations/versions/0001_initial_multi_bot_schema.py`

initial multi-bot schema

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `timestamp_columns` | 18 | — |
| `def` | `upgrade` | 26 | — |
| `def` | `downgrade` | 270 | — |

## `migrations/versions/0002_stage3_report_settings_fields.py`

stage3 report settings fields

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 18 | — |
| `def` | `downgrade` | 27 | — |

## `migrations/versions/0003_stage6_ai_report_quality.py`

stage6 ai report quality fields

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 18 | — |
| `def` | `downgrade` | 51 | — |

## `migrations/versions/0004_ai_cost_cache_and_audit.py`

ai cost cache and audit fields

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 18 | — |
| `def` | `downgrade` | 57 | — |

## `migrations/versions/0005_order_solar_options.py`

Фиксирует год и место солнечного возвращения в заказе.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 13 | Добавляет параметры соляра с пустым значением для старых заказов. |
| `def` | `downgrade` | 19 | Удаляет поле параметров соляра. |

## `migrations/versions/0006_external_web_shop.py`

Добавляет независимых покупателей и заказы внешней веб-витрины.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Оставляет Telegram-привязку у старых пользователей и добавляет веб-сессии. |
| `def` | `downgrade` | 25 | Возвращает прежнюю схему, если в базе ещё нет покупателей веб-витрины. |

## `migrations/versions/0007_birth_utc_offset.py`

Сохраняет выбранное смещение UTC для неоднозначного рождения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет смещение в секундах, сохраняя прежние анкеты. |
| `def` | `downgrade` | 17 | Удаляет столбец смещения из анкет. |

## `migrations/versions/0008_report_chart_data.py`

Хранит рассчитанную карту вместе с отчётом.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет карту для новых отчётов, сохраняя прежние документы. |
| `def` | `downgrade` | 17 | Убирает данные карты из таблицы отчётов. |

## `migrations/versions/0009_telegram_pdf_delivery.py`

Хранит состояние автоматической отправки оплаченного PDF.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет место для состояния отправки новых заказов. |
| `def` | `downgrade` | 17 | Убирает состояние отправки из таблицы отчётов. |

## `migrations/versions/0010_order_cover_theme.py`

Сохраняет выбранное покупателем оформление в заказе.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет поле темы для новых заказов. |
| `def` | `downgrade` | 17 | Удаляет поле темы из таблицы заказов. |

## `migrations/versions/0011_order_partner_profile.py`

Сохраняет вторую анкету в заказе парного разбора.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет необязательную ссылку на вторую анкету. |
| `def` | `downgrade` | 22 | Удаляет ссылку на вторую анкету из заказов. |

## `migrations/versions/0012_order_purchase_terms.py`

Сохраняет согласие с условиями покупки в заказе.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет адрес редакции условий и время согласия. |
| `def` | `downgrade` | 18 | Удаляет поля подтверждения условий из заказов. |

## `migrations/versions/0013_month_notes.py`

Добавляет приватные заметки для сохранённых анкет рождения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт одну запись на анкету и месяц с каскадным удалением. |
| `def` | `downgrade` | 23 | Удаляет таблицу заметок при откате версии. |

## `migrations/versions/0014_report_practice_progress.py`

Добавляет прогресс по сохранённым планам отчётов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу дат и отметок, связанных с готовыми отчётами. |
| `def` | `downgrade` | 24 | Удаляет только таблицу прогресса при откате версии. |

## `migrations/versions/0015_additional_practice.py`

Хранит начатые дополнительные планы для ранее выпущенных отчётов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет снимок упражнений, не меняя существующие отметки. |
| `def` | `downgrade` | 17 | Удаляет поле дополнительных упражнений при откате ревизии. |

## `migrations/versions/0016_practice_week_results.py`

Добавляет личные записи к неделям плана.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет поле для результатов, сохраняя прежний прогресс. |
| `def` | `downgrade` | 19 | Удаляет поле результатов при откате ревизии. |

## `migrations/versions/0017_practice_engagement.py`

Фиксирует начало и повторную работу с упражнениями.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет даты активности без предположений о прошлых действиях. |
| `def` | `downgrade` | 22 | Удаляет даты, сохраняя упражнения, отметки и записи пользователя. |

## `migrations/versions/0018_practice_reminders.py`

Добавляет добровольные напоминания и журнал попыток отправки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт отключённую по умолчанию настройку и уникальные отметки доставки. |
| `def` | `downgrade` | 25 | Убирает только настройки и журнал напоминаний. |

## `migrations/versions/0019_finance_focus.py`

Сохраняет необязательную задачу для финансового отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет задачу в заказ, сохраняя прежние заказы без выбора. |
| `def` | `downgrade` | 17 | Удаляет поле задачи из заказа. Выпущенный PDF сохраняет свой план. |

## `migrations/versions/0020_solar_journal.py`

Добавляет личные записи к годовым отчётам.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт журнал с одной запиской на период готового отчёта. |
| `def` | `downgrade` | 24 | Удаляет журнал соляра. |

## `migrations/versions/0021_solar_reminders.py`

Добавляет согласие и отметки отправки напоминаний для соляра.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт настройки уведомлений с привязкой к отчёту. |
| `def` | `downgrade` | 26 | Удаляет отдельные настройки напоминаний соляра. |

## `migrations/versions/0022_telegram_pdf_retry.py`

Добавляет счётчик и расписание повторной отправки PDF.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Сохраняет сроки доставки и индексирует только готовые PDF в очереди. |
| `def` | `downgrade` | 23 | Удаляет только поля расписания, сохраняя состояние доставки. |

## `migrations/versions/0023_daily_practice_notes.py`

Создаёт отдельные приватные наблюдения для ежедневной практики.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет одну запись на анкету и день с каскадным удалением. |
| `def` | `downgrade` | 24 | Удаляет таблицу дневных практик при откате схемы. |

## `migrations/versions/0024_report_month_notes.py`

Добавляет приватные заметки к личным месяцам в оплаченных отчётах.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт отдельную запись на отчёт и месяц. |
| `def` | `downgrade` | 23 | Удаляет таблицу записей к месяцам отчётов при откате. |

## `migrations/versions/0025_child_focus.py`

Фиксирует ситуацию для детского разбора перед оплатой.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет необязательный выбор ситуации к новым и существующим заказам. |
| `def` | `downgrade` | 17 | Удаляет поле выбора из заказа при откате схемы. |

## `migrations/versions/0026_month_reminders.py`

Добавляет отдельные напоминания о месячных упражнениях.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт пустую таблицу согласий без включения уведомлений для старых отчётов. |
| `def` | `downgrade` | 25 | Удаляет настройки месячных напоминаний при откате схемы. |

## `migrations/versions/0027_saved_report_trials.py`

Добавляет отдельный журнал бесплатных персональных проб.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт записи и индекс списка по владельцу. |
| `def` | `downgrade` | 31 | Удаляет таблицу проб при откате миграции. |

## `migrations/versions/0028_solar_review_status.py`

Уточняет, за какие периоды сохранены итоги, по содержимому существующих заметок.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_without_observation_pattern` | 18 | Сопоставляет блоки планирования в SQL при применении и выгрузке миграции. |
| `def` | `upgrade` | 34 | Добавляет признак итога с сохранением текста и редакции заметки. |
| `def` | `downgrade` | 46 | Удаляет добавленный признак и сохраняет текст заметок. |

## `migrations/versions/0029_report_reading_bookmarks.py`

Хранит закладки на главы независимо от устройства.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу закладок для существующих и новых отчётов. |
| `def` | `downgrade` | 21 | Удаляет таблицу закладок. |

## `migrations/versions/0030_report_house_notes.py`

Добавляет наблюдения по домам сохранённых карт.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт хранилище записей с привязкой к отчёту и дому. |
| `def` | `downgrade` | 24 | Удаляет хранилище записей по домам. |

## `migrations/versions/0031_report_reading_positions.py`

Добавляет синхронизацию последней открытой главы отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт место чтения с привязкой к одному отчёту. |
| `def` | `downgrade` | 21 | Удаляет сохранённые места чтения. |

## `migrations/versions/0032_reading_position_time.py`

Добавляет время чтения для порядка отчётов в библиотеке.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет время открытия, если оно известно приложению. |
| `def` | `downgrade` | 17 | Удаляет время открытия, сохраняя главы. |

## `migrations/versions/0033_report_month_intention.py`

Добавляет шаг месяца к существующей записи дневника.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет отдельное поле, сохраняя итоги и редакции старых записей. |
| `def` | `downgrade` | 17 | Возвращает прежнюю схему дневника месяца. |

## `migrations/versions/0034_month_activity_times.py`

Добавляет даты первого сохранения шага месяца и его итога.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет даты, оставляя время прежних записей неизвестным. |
| `def` | `downgrade` | 18 | Удаляет даты, сохраняя шаги, итоги и версии записей. |

## `migrations/versions/0035_personal_month_reminders.py`

Добавляет разовые напоминания о бесплатной сверке личного месяца.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет пустую таблицу добровольных напоминаний. |
| `def` | `downgrade` | 25 | Удаляет таблицу разовых напоминаний. |

## `migrations/versions/0036_house_review_date.py`

Добавляет необязательную дату повторной проверки наблюдения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Сохраняет старые записи без назначенной даты. |
| `def` | `downgrade` | 17 | Удаляет поле даты сверки, сохраняя оба наблюдения. |

## `migrations/versions/0037_house_review_reminders.py`

Добавляет добровольные напоминания о повторном наблюдении.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт пустое хранилище согласия и отметок доставки. |
| `def` | `downgrade` | 26 | Удаляет расписание напоминаний и сохраняет записи наблюдений. |

## `migrations/versions/0038_saved_trial_reviews.py`

Добавляет дату и результат сверки сохранённой бесплатной пробы.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет необязательные поля к существующему журналу проб. |
| `def` | `downgrade` | 18 | Убирает сведения о сверках из сохранённых проб. |

## `migrations/versions/0039_trial_review_reminders.py`

Добавляет добровольные напоминания для сохранённых бесплатных проб.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт пустую таблицу согласий и попыток без изменения сохранённых проб. |
| `def` | `downgrade` | 25 | Удаляет таблицу согласий и попыток, сохраняя журнал проб. |

## `migrations/versions/0040_report_aspect_notes.py`

Добавляет личные записи по отдельным практикам оплаченного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу с независимой записью для каждого аспекта. |
| `def` | `downgrade` | 25 | Удаляет только новые записи об аспектах. |

## `migrations/versions/0041_report_aspect_reminders.py`

Добавляет согласия на Telegram-напоминание о практике аспекта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт расписание со служебными отметками для защиты от повтора. |
| `def` | `downgrade` | 26 | Удаляет расписание напоминаний, сохраняя личные записи. |

## `migrations/versions/0042_report_reading_activity.py`

Добавляет два времени для подсчёта повторных открытий читалки.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт одну строку активности на оплаченный отчёт. |
| `def` | `downgrade` | 22 | Удаляет только две даты активности читалки. |

## `migrations/versions/0043_report_checkin_reminders.py`

Добавляет добровольные напоминания о сверках по упражнениям.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Фиксирует редакцию записи и одну попытку на дату сверки. |
| `def` | `downgrade` | 28 | Удаляет только согласия и отметки напоминаний по упражнениям. |

## `migrations/versions/0044_report_month_review_date.py`

Добавляет выбранную владельцем дату сверки месяца.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет необязательный срок без изменения сохранённых записей. |
| `def` | `downgrade` | 18 | Возвращает стандартный календарь с последним днём месяца. |

## `migrations/versions/0045_report_finance_notes.py`

Добавляет итоги новых упражнений финансового календаря.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт отдельную таблицу личных записей к календарным датам. |
| `def` | `downgrade` | 25 | Удаляет таблицу итогов при откате этой миграции. |

## `migrations/versions/0046_child_support_results.py`

Хранит повторные наблюдения отдельно от исходной недели детского отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет необязательную историю сверок к прогрессу владельца. |
| `def` | `downgrade` | 17 | Удаляет историю повторных сверок при откате миграции. |

## `migrations/versions/0047_practice_repeat_reviews.py`

Хранит даты повторов и результаты отдельно от исходных итогов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет историю повторов без изменения прежних записей. |
| `def` | `downgrade` | 17 | Удаляет данные повторов при откате миграции. |

## `migrations/versions/0048_month_note_practice.py`

Хранит формулу и упражнение, по которым началась месячная запись.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет исходное упражнение для будущих записей. |
| `def` | `downgrade` | 17 | Удаляет сохранённые упражнения, сохраняя тексты заметок. |

## `migrations/versions/0049_report_quarter_notes.py`

Добавляет личные выводы по трёхмесячным периодам отчётов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт отдельное хранилище выводов. |
| `def` | `downgrade` | 24 | Удаляет таблицу выводов при откате миграции. |

## `migrations/versions/0050_personal_year_reflections.py`

Добавляет личные итоги календарного года отдельно от месячных заметок.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт отдельную таблицу итогов личного года. |
| `def` | `downgrade` | 26 | Удаляет добавленное хранилище при откате миграции. |

## `migrations/versions/0051_report_first_step_feedback.py`

Хранит один ответ владельца о первом шаге в выданном отчёте.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу текущих ответов владельцев отчётов. |
| `def` | `downgrade` | 22 | Удаляет добавленную таблицу ответов при откате миграции. |

## `migrations/versions/0052_solar_goal_measurements.py`

Добавляет личные числовые сверки к периодам годового дневника.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу исходных и повторных замеров. |
| `def` | `downgrade` | 28 | Удаляет добавленную таблицу замеров при откате. |

## `migrations/versions/0053_report_year_notes.py`

Добавляет личный итог годового плана оплаченного отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу годовых итогов для существующих и новых отчётов. |
| `def` | `downgrade` | 23 | Удаляет таблицу годовых итогов при откате миграции. |

## `migrations/versions/0054_report_year_followups.py`

Добавляет назначенную сверку шага из годового итога отчёта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт отдельную таблицу, сохраняя данные годовых итогов. |
| `def` | `downgrade` | 24 | Удаляет таблицу сверок при откате миграции. |

## `migrations/versions/0055_year_followup_calendar.py`

Сохраняет идентификатор и версию события сверки годового шага.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет реквизиты выгрузки, сохраняя даты, шаги и результаты сверок. |
| `def` | `downgrade` | 20 | Откатывает реквизиты календаря, оставляя записи сверок. |

## `migrations/versions/0056_year_followup_reminders.py`

Добавляет добровольные напоминания о годовом шаге.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Создаёт таблицу согласий и попыток без подписки существующих владельцев. |
| `def` | `downgrade` | 27 | Удаляет только данные напоминаний при откате схемы. |

## `migrations/versions/0057_trial_review_calendar.py`

Хранит версию календарного события сохранённой пробы.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет версию и время изменения, сохраняя назначенные сверки и заметки. |
| `def` | `downgrade` | 19 | Удаляет реквизиты события без изменения записей пользователей. |

## `migrations/versions/0058_order_finance_trial.py`

Фиксирует выбранное продолжение бесплатной финансовой пробы в заказе.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 13 | Добавляет необязательный снимок упражнения рядом с параметрами заказа. |
| `def` | `downgrade` | 19 | Удаляет параметр продолжения, сохраняя заказы и отчёты. |

## `migrations/versions/0059_order_source_trial.py`

Фиксирует исходную сохранённую пробу при оформлении заказа.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Добавляет необязательный идентификатор без копирования личной записи. |
| `def` | `downgrade` | 17 | Удаляет указатель на пробу и сохраняет заказы. |

## `migrations/versions/0060_interface_language.py`

Сохраняет ручной выбор языка пользователя в пределах одного бота.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Без обновления старых строк оставляет автоматическое определение по умолчанию. |
| `def` | `downgrade` | 17 | Возвращает автоматический выбор языка. |

## `migrations/versions/0061_report_language.py`

Фиксирует язык в момент создания заказа.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `upgrade` | 12 | Сохраняет прежний язык ранее созданных заказов. |
| `def` | `downgrade` | 17 | Удаляет выбор языка из заказа, не изменяя сохранённые отчёты. |

## `migrations/versions/__init__.py`

## `scripts/__init__.py`

## `scripts/analysis_contract_suite.py`

генерирует контрактный отчёт analysis/answer pipeline.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `build_payload` | 28 | собрать JSON-отчёт по offline и AI-allowed контрактам. |
| `def` | `build_markdown` | 43 | собрать Markdown-документ из контрактного JSON. |
| `def` | `write_reports` | 88 | записать JSON и Markdown отчёты. |
| `async def` | `amain` | 95 | async CLI entrypoint для генерации/проверки contract suite. |
| `def` | `main` | 129 | синхронная точка входа для shell quality gates. |

## `scripts/analysis_eval_suite.py`

офлайн-evaluation набор для анализа сообщений ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `EvalCase` | 30 | один кейс оценки локального анализатора. |
| `def` | `ensure_eval_file` | 66 | создать eval JSON, если его ещё нет, и вернуть кейсы. |
| `async def` | `run_eval` | 93 | выполнить evaluation через реальный ScenarioPlanner без сети. |
| `def` | `render_report` | 117 | сформировать Markdown-отчёт по offline evaluation. |
| `def` | `main` | 152 | CLI entrypoint для evaluation и CI quality gate. |

## `scripts/analysis_readiness_report.py`

генерирует отчёт готовности offline/online анализа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `build_payload` | 28 | собрать машинный self-check анализатора без live API. |
| `def` | `build_markdown` | 35 | собрать человекочитаемый Markdown из JSON-отчёта. |
| `def` | `write_reports` | 93 | записать JSON и Markdown readiness-report. |
| `async def` | `amain` | 100 | async CLI entrypoint для генерации и проверки отчёта. |
| `def` | `main` | 133 | синхронная точка входа, удобная для shell scripts. |

## `scripts/analysis_smoke_matrix.py`

smoke-matrix для offline-first анализа ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `MatrixCase` | 29 | один проверочный сценарий для локального анализа. |
| `async def` | `run_matrix` | 50 | выполнить матрицу и вернуть результаты без секретов. |
| `def` | `_case_ok` | 70 | проверить результат кейса без обращения к сети. |
| `def` | `main` | 85 | CLI entrypoint для локальной matrix-проверки. |

## `scripts/analysis_trace_demo.py`

генерирует демонстрационные трассировки анализа без OpenAI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `build_payload` | 35 | построить JSON payload с offline-трассировками. |
| `def` | `render_markdown` | 59 | отрисовать примеры трассировки в markdown. |
| `def` | `main` | 104 | CLI-точка входа для генерации/проверки трассировок. |

## `scripts/answer_matrix_check.py`

CLI-проверка golden-matrix локальных ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `_run` | 24 | выполнить матрицу и вернуть JSON-ready payload. |
| `def` | `main` | 30 | точка входа для validate_local и ручной диагностики. |

## `scripts/answer_quality_audit.py`

CLI-аудит качества локальных ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 30 | собрать машинный отчёт по качеству каталога. |
| `def` | `build_markdown` | 53 | превратить JSON-аудит в читаемый Markdown-документ. |
| `def` | `write_reports` | 103 | записать JSON и Markdown отчёты. |
| `def` | `main` | 110 | CLI entrypoint для генерации или проверки audit-файлов. |

## `scripts/build_ai_mode_matrix.py`

генерирует документацию по режимам AI/offline анализа.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 26 | собрать payload матрицы из локального сервиса. |
| `def` | `build_markdown` | 38 | сделать человекочитаемый Markdown для docs. |
| `def` | `main` | 77 | CLI entrypoint для генерации или проверки матрицы. |

## `scripts/build_ai_redaction_examples.py`

генерирует примеры redaction перед внешним AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 46 | собрать JSON-примеры редакции без live API. |
| `def` | `render_markdown` | 70 | отрисовать политику redaction в Markdown. |
| `def` | `main` | 115 | CLI entrypoint для генерации/check redaction docs. |

## `scripts/build_ai_toggle_comparison.py`

генерирует отчёт сравнения анализа с AI off/on.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `configure_safe_env` | 28 | гарантирует offline-first режим для генерации docs. |
| `async def` | `build_payload` | 39 | собрать JSON payload сравнения AI off/on. |
| `def` | `render_markdown` | 60 | собрать человекочитаемый отчёт сравнения AI off/on. |
| `def` | `write_outputs` | 96 | записать JSON и Markdown outputs. |
| `async def` | `async_main` | 104 | async entrypoint для build/check режима. |
| `def` | `main` | 130 | sync wrapper для CLI. |

## `scripts/build_answer_matrix.py`

генерирует документацию сценарной матрицы ответов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 26 | собрать payload с полным счётчиком и компактными примерами. |
| `def` | `render_markdown` | 38 | превратить payload матрицы в обзорный Markdown. |
| `def` | `main` | 81 | CLI entrypoint для генерации и проверки матрицы. |

## `scripts/build_answer_trace_examples.py`

генерирует примеры трассировки ответов ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `build_payload` | 34 | построить JSON payload trace-примеров без внешних API. |
| `def` | `build_markdown` | 63 | собрать Markdown-документ для docs/ANSWER_TRACE_EXAMPLES.md. |
| `def` | `write_outputs` | 110 | записать JSON и Markdown trace-документы. |
| `async def` | `amain` | 117 | async CLI entrypoint для генерации/проверки trace docs. |
| `def` | `main` | 143 | синхронная точка входа для shell quality gates. |

## `scripts/build_api_reference.py`

строит статический справочник HTTP routes без импорта приложения.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `RouteRecord` | 31 | одна найденная route-декорация. |
| `def` | `to_dict` | 40 | сериализовать route record для JSON. |
| `def` | `_literal_path` | 52 | извлечь строковый path из первого аргумента decorator call. |
| `def` | `_decorator_method` | 63 | распознать `router.get('/path')` decorator. |
| `def` | `extract_routes_from_file` | 77 | извлечь HTTP routes из одного Python-файла. |
| `def` | `build_payload` | 102 | собрать полный payload API-reference. |
| `def` | `render_markdown` | 120 | отрисовать route table в Markdown. |
| `def` | `write_outputs` | 142 | записать JSON и Markdown справочник. |
| `def` | `main` | 150 | CLI entrypoint для API reference. |

## `scripts/build_code_reference.py`

собирает справочник по коду из русских docstring-комментариев.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DocumentedSymbol` | 23 | одна задокументированная сущность Python-кода. |
| `class` | `ModuleReference` | 33 | описание одного Python-файла для справочника. |
| `def` | `first_sentence` | 41 | берёт первую осмысленную строку docstring для компактного индекса. |
| `def` | `iter_python_files` | 53 | возвращает исходники, которые должны попасть в справочник. |
| `def` | `collect_module` | 66 | читает AST файла и извлекает docstring модулей/классов/функций. |
| `def` | `render_reference` | 91 | формирует markdown-справочник, пригодный для ревью и CI. |
| `def` | `build_payload` | 130 | собирает актуальный markdown-текст справочника. |
| `def` | `main` | 136 | CLI-точка входа для генерации или проверки справочника. |

## `scripts/build_incident_playbook.py`

строит incident playbook из локального анализатора логов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 39 | собрать JSON-ready playbook из правил и демонстрационных кейсов. |
| `def` | `render_markdown` | 69 | сформировать Markdown-документацию incident analysis. |
| `def` | `main` | 110 | CLI-точка генерации или проверки incident playbook. |

## `scripts/build_international_samples.py`

Печатает локализованные образцы и листы практики по вымышленным анкетам.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `sample_data` | 24 | Рассчитывает тот же синтетический профиль, что и русская версия. |
| `async def` | `generate` | 46 | Собирает комплект отдельно от каталога, который уже обслуживает клиентов. |

## `scripts/build_report_samples.py`

Собирает образцы по вымышленным анкетам и сверяет ссылки с PDF.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `render_samples` | 67 | Готовит образцы штатными расчётами и печатает весь комплект в одном браузере. |
| `async def` | `_render_samples` | 74 | Собирает проверенные PDF и фрагменты читалки для выбранных примеров. |
| `def` | `text` | 146 | Убирает переносы и лишние пробелы HTML. |
| `def` | `selector` | 151 | Проверяет отдельное имя класса в XPath. |
| `def` | `chapter_title` | 156 | Читает заголовок отдельно от ссылки на содержание. |
| `def` | `find` | 162 | Находит выбранную карточку или главу исходного отчёта. |
| `def` | `chapter` | 171 | Возвращает заголовок и видимый текст фрагмента. |
| `def` | `titled_entries` | 181 | Переносит видимые блоки задания в читалку примера. |
| `def` | `finance_calendar_preview` | 187 | Показывает дату, расчёт и вопрос каждой карточки финансового календаря. |
| `def` | `solar_calendar_preview` | 197 | Переносит все квартальные сверки, даже если они на разных страницах. |
| `def` | `natal_house_preview` | 204 | Переносит обзор домов первой карты и практику по Солнцу. |
| `def` | `sample_chapters` | 216 | Выбирает характерные разделы и одну числовую практику программы. |
| `def` | `compact` | 429 | Сопоставляет текст HTML и PDF при разных переносах строк. |
| `def` | `chapter_page` | 434 | Привязывает ссылку к самому фрагменту, учитывая повтор заголовка в оглавлении. |
| `def` | `sample_entry_page` | 453 | Проверяет страницу карточки по заголовку и её тексту на той же странице. |
| `def` | `verify_sample_navigation` | 472 | Проверяет двусторонние переходы и названия закладок внутри файла. |
| `def` | `bookmarks` | 474 | Обходит закладки вместе с их дочерними главами. |
| `def` | `build_index` | 586 | Сверяет каждый фрагмент с печатным текстом и прописывает номер страницы. |
| `def` | `main` | 648 | Собирает и проверяет комплект в указанной папке предпросмотра. |

## `scripts/build_response_database_completeness.py`

генерирует аудит полноты локальной базы ответов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 27 | собрать JSON payload аудита полноты. |
| `def` | `render_markdown` | 33 | собрать Markdown-отчёт по полноте базы. |
| `def` | `write_outputs` | 69 | записать Markdown/JSON аудит. |
| `def` | `main` | 77 | CLI entrypoint для генерации/проверки completeness-аудита. |

## `scripts/build_runtime_index.py`

Готовит переносимый архив справочников до развёртывания на небольшом сервере.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_encode` | 16 | Кодирует данные без исполняемых объектов и преобразования чисел в строки. |
| `def` | `_write_blocks` | 21 | Разбивает справочник на небольшие словари с независимым сжатием. |
| `def` | `_write_places` | 31 | Сохраняет все города, неоднозначные псевдонимы и варианты названий регионов. |
| `def` | `_write_answers` | 40 | Сохраняет каждую реплику и правило отдельной строкой в исходном порядке. |
| `def` | `build` | 51 | Заменяет архив только после завершения сборки и проверки целостности. |

## `scripts/build_system_quality_manifest.py`

генерирует Stage 7.14 system quality manifest.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `async def` | `build_payload` | 28 | собрать manifest payload через сервис приложения. |
| `def` | `build_markdown` | 34 | превратить manifest в читаемый Markdown без секретов. |
| `async def` | `main_async` | 81 | CLI entrypoint с режимом генерации и check. |
| `def` | `main` | 104 | синхронная обёртка для asyncio CLI. |

## `scripts/build_test_coverage_matrix.py`

строит матрицу соответствия исходников и тестов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `ModuleCoverageEvidence` | 53 | строка матрицы покрытия для одного Python-модуля. |
| `def` | `to_dict` | 62 | сериализовать строку матрицы в JSON. |
| `def` | `iter_source_modules` | 74 | собрать app/*.py исходники, исключая кэш и пустые init не надо. |
| `def` | `iter_test_files` | 80 | собрать тестовые файлы проекта в стабильном порядке. |
| `def` | `_read_tests` | 88 | загрузить содержимое тестов один раз для быстрого поиска. |
| `def` | `_module_tokens` | 97 | построить поисковые токены для прямого evidence. |
| `def` | `_category` | 106 | определить доменную категорию модуля по пути. |
| `def` | `_matching_tests_for_tokens` | 116 | найти тесты, где прямо упоминается модуль или его токены. |
| `def` | `_domain_tests` | 126 | найти доменные тесты по категории модуля. |
| `def` | `build_matrix` | 138 | построить JSON-ready матрицу тестового evidence. |
| `def` | `render_markdown` | 170 | отрисовать матрицу evidence в markdown для ревью. |
| `def` | `write_outputs` | 214 | сохранить JSON и Markdown представления матрицы. |
| `def` | `main` | 221 | CLI-точка входа для генерации/проверки матрицы. |

## `scripts/catalog_quality_audit.py`

проверяет полноту и техническую пригодность локального каталога ответов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CatalogAuditResult` | 28 | итог аудита локальной базы ответов без секретов и PII. |
| `def` | `to_dict` | 40 | сериализует результат для CI, README и админской диагностики. |
| `def` | `_duplicates` | 55 | возвращает отсортированные повторяющиеся значения списка. |
| `def` | `_normalize_for_topic_audit` | 67 | нормализует большой текстовый индекс без сборки runtime token-index. |
| `def` | `audit_catalog` | 75 | выполнить полный audit JSON-каталога и regex-правил. |
| `def` | `main` | 130 | CLI-точка входа для local validation и CI. |

## `scripts/comment_audit.py`

CLI-проверка русских docstring-комментариев во всех Python-исходниках.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `has_russian_text` | 13 | определяет, есть ли в docstring кириллица. |
| `def` | `iter_python_files` | 19 | собирает Python-файлы проекта, исключая __pycache__. |
| `def` | `audit_file` | 33 | проверяет module/class/function docstrings одного файла. |
| `def` | `main` | 47 | запускает аудит и возвращает ненулевой код при ошибках. |

## `scripts/documentation_audit.py`

проверяет полноту Markdown-документации ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_doc_text` | 44 | прочитать документ из docs/ или корневой README. |
| `def` | `build_payload` | 53 | собрать findings по документации проекта. |
| `def` | `build_markdown` | 80 | собрать Markdown-отчёт документационного аудита. |
| `def` | `write_outputs` | 106 | записать JSON и Markdown audit-файлы. |
| `def` | `main` | 113 | CLI entrypoint для documentation audit. |

## `scripts/documentation_completeness_audit.py`

проверяет полноту документации проекта.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `DocumentationFinding` | 50 | одна проблема или предупреждение документационного аудита. |
| `def` | `to_dict` | 57 | преобразовать finding в JSON. |
| `def` | `_has_russian_text` | 63 | определить, есть ли в документе кириллица. |
| `def` | `_markdown_docs` | 69 | собрать markdown-документы, кроме скрытых директорий. |
| `def` | `_json_docs` | 75 | собрать JSON-документы, которые должны быть валидным JSON. |
| `def` | `build_audit` | 81 | построить отчёт полноты документации. |
| `def` | `render_markdown` | 125 | отрисовать отчёт аудита документации в markdown. |
| `def` | `main` | 158 | CLI-точка входа для генерации или проверки аудита. |

## `scripts/dynamic_answer_demo.py`

генерирует примеры динамических offline-ответов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `build_payload` | 36 | собрать машинно-читаемый набор примеров. |
| `def` | `build_markdown` | 68 | собрать человекочитаемую документацию по динамическому builder. |
| `def` | `main` | 112 | CLI-точка генерации или проверки docs artefacts. |

## `scripts/expand_response_catalog_stage711.py`

детерминированно расширяет локальную базу ответов Stage 7.11.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_slug` | 76 | привести русский/латинский текст к безопасному ключу. |
| `def` | `_add` | 86 | добавить сообщение и intent, если ключа ещё нет. |
| `def` | `expand_payload` | 97 | выполнить все Stage 7.11 расширения каталога. |
| `def` | `main` | 143 | CLI-точка входа расширения JSON-каталога. |

## `scripts/expand_response_database_stage7_11.py`

расширяет локальную БД ответов Stage 7.11 без OpenAI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `GeneratedMessage` | 23 | одна подготовленная фраза для локального каталога. |
| `class` | `GeneratedIntent` | 31 | одно regex-правило, привязанное к подготовленному ответу. |
| `def` | `_slug` | 183 | привести служебный код к безопасному ключу каталога. |
| `def` | `_message` | 189 | создать сообщение с единым prefix Stage 7.11. |
| `def` | `_intent` | 195 | создать intent с уникальным именем и tuple regex-паттернов. |
| `def` | `build_stage711_entries` | 201 | собрать все новые prepared messages и intent rules Stage 7.11. |
| `def` | `load_payload` | 404 | загрузить существующий JSON-каталог ответов. |
| `def` | `apply_expansion` | 410 | добавить Stage 7.11 записи идемпотентно и сохранить JSON. |
| `def` | `main` | 455 | CLI-точка входа для расширения response catalog. |

## `scripts/expand_response_database_stage7_12.py`

расширяет локальную БД ответов Stage 7.12.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `class` | `CatalogMessage` | 24 | одно локальное сообщение Stage 7.12. |
| `class` | `CatalogIntent` | 32 | одно локальное intent-правило Stage 7.12. |
| `def` | `_slug` | 103 | привести фрагмент ключа к безопасному slug. |
| `def` | `_message` | 109 | создать сообщение Stage 7.12 с единым prefix. |
| `def` | `_intent` | 115 | создать intent Stage 7.12 с tuple patterns. |
| `def` | `build_entries` | 121 | построить новые ответы и regex-правила Stage 7.12. |
| `def` | `load_payload` | 194 | прочитать текущий JSON-каталог. |
| `def` | `apply_entries` | 200 | идемпотентно добавить entries и вернуть факт изменений. |
| `def` | `main` | 226 | CLI entrypoint для расширения локальной БД ответов. |

## `scripts/expand_response_database_stage7_13.py`

расширяет локальную базу ответов Stage 7.13.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_load_payload` | 68 | загрузить JSON-каталог как обычный dict. |
| `def` | `_message_text` | 74 | собрать безопасный prepared-response без секретов. |
| `def` | `_patterns` | 92 | создать regex-patterns через re.escape, чтобы избежать битых правил. |
| `def` | `expand_payload` | 104 | добавить Stage 7.13 сообщения и intent-правила идемпотентно. |
| `def` | `main` | 145 | CLI entrypoint для расширения локальной базы ответов. |

## `scripts/expand_response_database_stage7_14.py`

расширяет локальную БД ответов Stage 7.14.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_load_payload` | 134 | загрузить существующий JSON-каталог. |
| `def` | `_escape_words` | 140 | экранировать слова для безопасных regex-patterns. |
| `def` | `_add_message` | 146 | добавить сообщение только если ключ ещё не занят. |
| `def` | `_add_intent` | 152 | добавить intent rule идемпотентно. |
| `def` | `_product_mood_text` | 161 | собрать ответ для продуктового пользовательского состояния. |
| `def` | `_ops_text` | 171 | собрать безопасный operational troubleshooting ответ. |
| `def` | `_astro_text` | 181 | собрать локальное объяснение астрологического термина. |
| `def` | `expand_payload` | 190 | добавить Stage 7.14 контент в payload каталога. |
| `def` | `main` | 302 | CLI entrypoint для расширения Stage 7.14 БД ответов. |

## `scripts/expand_response_database_stage7_15.py`

расширяет локальную БД ответов Stage 7.15.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_load_payload` | 154 | загрузить JSON-каталог из docs. |
| `def` | `_add_message` | 160 | добавить prepared message без дублей. |
| `def` | `_add_intent` | 166 | добавить intent rule без дублей. |
| `def` | `_rx` | 175 | собрать безопасный regex из ключевых слов. |
| `def` | `expand_payload` | 181 | добавить Stage 7.15 ответы и intent rules. |
| `def` | `main` | 313 | CLI entrypoint для Stage 7.15 expansion. |

## `scripts/expand_response_database_stage7_16.py`

расширяет локальную БД ответов Stage 7.16.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_load_payload` | 152 | загрузить response_catalog.json. |
| `def` | `_rx` | 158 | собрать простой regex из безопасно экранированных частей. |
| `def` | `_add_message` | 164 | добавить сообщение без перезаписи ручных правок. |
| `def` | `_add_intent` | 170 | добавить intent rule, если такого имени ещё нет. |
| `def` | `expand_payload` | 179 | добавить Stage 7.16 knowledge blocks в каталог. |
| `def` | `main` | 260 | CLI entrypoint расширения/проверки каталога Stage 7.16. |

## `scripts/export_response_catalog.py`

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `main` | 18 | — |

## `scripts/project_qa_manifest.py`

собирает статический QA-манифест проекта ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_load_json` | 39 | безопасно загрузить JSON или вернуть пустой dict. |
| `def` | `_count_tests` | 47 | посчитать тестовые функции через AST без запуска pytest. |
| `def` | `_count_python_files` | 62 | посчитать Python-файлы, которые входят в comment audit. |
| `def` | `build_payload` | 69 | собрать QA-метрики из локальных файлов проекта. |
| `def` | `build_markdown` | 131 | собрать человекочитаемый QA-манифест. |
| `def` | `write_outputs` | 168 | записать JSON и Markdown QA-манифест. |
| `def` | `main` | 175 | CLI entrypoint для генерации/проверки QA-манифеста. |

## `scripts/publish_report_samples.py`

Публикует проверенные образцы PDF одним переключением индекса.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `read_sample_index` | 15 | Читает индекс предпросмотра или опубликованной витрины. |
| `def` | `_write_file` | 28 | Подменяет файл только после записи всего содержимого. |
| `def` | `write_sample_index` | 41 | Атомарно заменяет индекс опубликованных образцов. |
| `def` | `_publication_slot` | 48 | Исключает одновременную публикацию, блокировку снимает ОС при выходе. |
| `class` | `_SampleFile` | 68 | Хранит содержимое и контрольную сумму отчёта или рабочего листа. |
| `def` | `_read_sample_files` | 76 | Сверяет контрольные суммы опубликованных файлов с записью в индексе. |
| `def` | `_save_version` | 96 | Сохраняет версию по хешу и проверяет уже существующую копию. |
| `def` | `publish_samples` | 109 | Проверяет выбранные файлы, закрепляет прежние версии и открывает новые фрагменты. |
| `def` | `main` | 131 | Публикует указанные образцы и сообщает о сбое до смены индекса. |

## `scripts/pytest_hard_exit_plugin.py`

pytest-плагин для быстрого завершения chunked test process.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `pytest_terminal_summary` | 17 | завершить дочерний pytest-процесс сразу после summary. |

## `scripts/response_catalog_audit.py`

CLI quality gate для полноты локального каталога ответов.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `main` | 17 | запускает аудит каталога и печатает машинно-читаемый отчёт. |

## `scripts/run_pytest_chunks.py`

совместимый wrapper для старого имени chunked pytest runner.

## `scripts/run_tests_chunked.py`

запускает pytest чанками без накопления памяти.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `_base_env` | 23 | вернуть безопасные test env defaults без live API. |
| `def` | `discover_test_files` | 43 | вернуть test-файлы в стабильном порядке. |
| `def` | `collect_tests` | 51 | собрать pytest node-id без выполнения тестов. |
| `def` | `_chunks` | 70 | разбить список тестов на непустые чанки. |
| `def` | `_pytest_command` | 76 | собрать команду pytest для одного чанка. |
| `def` | `run_one_chunk` | 101 | выполнить один pytest-чанк и вернуть exit code. |
| `def` | `run_chunks` | 146 | выполнить все тесты чанками и вернуть общий exit code. |
| `def` | `main` | 183 | CLI-точка входа для local validation и coverage gate. |

## `scripts/seed.py`

## `scripts/static_docker_check.py`

файл `scripts/static_docker_check.py` описывает часть проекта ASTRO AI.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `fail` | 19 | — |
| `def` | `require` | 25 | — |
| `def` | `contains` | 31 | — |
| `def` | `check_dockerfile` | 36 | — |
| `def` | `check_build_context` | 54 | Проверяет исключения локальных секретов, файлов заказов и окружений из сборки. |
| `def` | `check_compose` | 62 | — |
| `def` | `check_env_templates` | 83 | — |
| `def` | `check_stage7_assets` | 118 | — |
| `def` | `main` | 138 | — |

## `scripts/validate_migrations_sqlite.py`

проверяет Alembic и seed на SQLite test DB с test-only shims при необходимости.

| Тип | Имя | Строка | Назначение |
|---|---:|---:|---|
| `def` | `configure_environment` | 30 | выставляет безопасный test env без live Telegram/payment/OpenAI. |
| `def` | `run_migrations_twice` | 57 | применяет Alembic дважды, чтобы проверить идемпотентность. |
| `def` | `run_seed_twice` | 65 | запускает seed дважды и проверяет отсутствие дублей на уровне ошибок. |
| `async def` | `verify` | 73 | Закрывает соединения до удаления временного каталога на Windows. |
| `def` | `main` | 84 | основной entrypoint проверки миграций и seed. |
