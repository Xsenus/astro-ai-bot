<!-- Русский комментарий: этот документ входит в пакет документации ASTRO AI. Он описывает операционные, security или staging-процедуры; английские команды оставлены как есть, чтобы их можно было копировать на сервер. -->

# Production readiness checklist

- [ ] Docker validation passed
- [ ] staging domain connected
- [ ] HTTPS enabled
- [ ] production secrets generated
- [ ] default admin password changed
- [ ] SECRET_KEY changed
- [ ] ADMIN_SESSION_SECRET changed
- [ ] TOKEN_ENCRYPTION_KEY changed
- [ ] database backup configured
- [ ] logs configured
- [ ] monitoring configured
- [ ] Telegram token validated
- [ ] Telegram webhook validated
- [ ] YooKassa sandbox validated
- [ ] Prodamus sandbox validated
- [ ] Telegram Stars test validated
- [ ] OpenAI live test validated
- [ ] PDF generation validated
- [ ] privacy policy added
- [ ] terms added
- [ ] data deletion flow validated
- [ ] personal data handling reviewed
- [ ] child data handling reviewed
- [ ] rate limiting reviewed
- [ ] admin access restricted
- [ ] backup restore tested
- [ ] rollback tested

## Приёмка Astro AI

- «Выдача PDF» в админке показывает заказы без подтверждённой квитанции, задержки подготовки, ошибки PDF и состояние очереди Telegram. Список фильтруется по боту и этапу. Карточка отчёта проверяет, доступен ли файл в хранилище. Состояние обработчика относится к процессу, который обслужил запрос. Отметка «Адрес задан» подтверждает конфигурацию Mini App.

- На тестовом боте в Telegram два подтверждения заказа №35 дали один финансовый PDF. Подписанный вход и сохранение анкеты в Mini App проверены отдельно.
- Тестовая конфигурация Nginx пропускает витрину, каталог, образцы и канонические уведомления. Публичный доступ к админке закрыт. Постоянный домен и условия продавца ещё предстоит разместить на выбранном сервере.
- Для приёмки провайдеров нужны настройки Telegram Test Environment с ценами в XTR, реквизиты тестового магазина ЮKassa и отдельный ключ Crypto Pay Testnet. После настройки проведите покупку и возврат, где провайдер поддерживает возврат, и сверьте факт выдачи PDF. СБП через ЮKassa проверяйте отдельно с рабочим магазином.
- По обращению через `/delete_my_data` оператор проверяет запрос и запускает анонимизацию. В тесте витрины старый браузер теряет доступ, серверные PDF и HTML удаляются, повторная квитанция сохраняет финансовый статус без восстановления отчёта. Отдельно проверьте порядок хранения резервных копий и обработки обращений для выбранного продавца.

[Развёртывание и порядок приёмки](STAGING_DEPLOYMENT.md)
