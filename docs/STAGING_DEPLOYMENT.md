# Публикация Astro AI на HTTPS

Витрина, Telegram Mini App и входящие уведомления работают на одном домене. Админка доступна через SSH-туннель на отдельном порту. Приложение запускается службой systemd и подключается к существующей PostgreSQL через роль проекта.

## 1. Приложение и данные

Понадобятся утверждённый сервер Linux с Python 3.12, Nginx и Certbot, домен или поддомен, а также действующая PostgreSQL с отдельной базой Astro AI. Для проверки используйте отдельную тестовую базу. На сервере Nginx откройте 80 и 443, а SSH предоставьте оператору по правилам сервера. Порты 8000 и 8443 остаются на loopback.

Разместите исходники в `/srv/astro_ai_bot`. У пользователя `astro` должны быть права на чтение исходников и запись в `storage`. Для первой установки создайте закрытый `/srv/astro_ai_bot/.env` из шаблона `.env.production.example` или `.env.staging.example`. Укажите значения для своего окружения. Для существующей установки редактируйте её текущий `.env`.

- В `DATABASE_URL` укажите существующие адрес, порт, имя базы и роль Astro AI. Сверьте версию PostgreSQL, имя базы и владельца до миграции. Для рабочей базы проверьте резервную копию перед обновлением.
- Укажите собственные `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_SESSION_SECRET` и `TELEGRAM_WEBHOOK_SECRET`. При переносе сохраните действующий ключ шифрования, чтобы читать уже сохранённые настройки ботов и платёжных провайдеров. Для сетевых служб используйте адреса выбранного сервера. Имена `postgres` и `redis` в шаблоне относятся к Compose.
- Замените домен в `BASE_URL`, `MINIAPP_PUBLIC_URL`, `TELEGRAM_WEBHOOK_BASE_URL` и `PAYMENT_WEBHOOK_BASE_URL`. Для внешней веб-витрины задайте `WEB_SHOP_ENABLED=true`.
- Пока проверяются каталог и выдача PDF, используйте `ALLOW_LIVE_PAYMENT_CALLS=false`, `ALLOW_LIVE_AI_CALLS=false` и отдельного тестового бота. Для обычной публикации через Telegram используйте `TELEGRAM_API_TEST_ENVIRONMENT=false`. Настройки шлюзов включайте по одной после проверки нужной среды и реквизитов.
- Для расчётов включите `ASTRO_EPHEMERIS_ENABLED=true` и используйте `PDF_ENGINE=playwright`. В рабочей среде оставьте `SEED_DEMO_DATA=false` и `STAGING_SMOKE_ENABLED=false`. Первого бота и его каталог из шести программ настройте в админке или перенесите из утверждённой базы.

Выполните из каталога приложения на выбранном сервере.

```bash
cd /srv/astro_ai_bot
sudo install -d -m 0750 -o astro -g astro .venv storage
sudo -u astro -H python3.12 -m venv .venv
sudo -u astro -H .venv/bin/python -m pip install -r requirements.txt
sudo .venv/bin/python -m playwright install-deps chromium
sudo -u astro -H .venv/bin/python -m playwright install chromium
sudo -u astro -H .venv/bin/alembic upgrade head
sudo install -m 0644 deploy/systemd/astro-ai-bot.service.example /etc/systemd/system/astro-ai-bot.service
sudo systemctl daemon-reload
sudo systemctl enable --now astro-ai-bot
curl -fsS http://127.0.0.1:8000/health/db
```

## 2. Домен, сертификат и маршруты

Направьте DNS домена на утверждённый сервер. В `deploy/nginx/astro_ai_bot.conf.example` замените `astro.example.com` во всех блоках и путях к сертификату. Если сертификата ещё нет, сначала подключите в Nginx только блок `listen 80` из шаблона и создайте каталог для проверки домена.

```bash
sudo install -d -m 0755 /var/www/astro-acme/.well-known/acme-challenge
sudo nginx -t
sudo systemctl reload nginx
sudo certbot certonly --webroot -w /var/www/astro-acme -d astro.example.com
```

Затем подключите весь исправленный шаблон, выполните `sudo nginx -t` и `sudo systemctl reload nginx`. Проверьте запуск автоматического продления Certbot и задайте перезагрузку Nginx после успешного обновления сертификата. [Документация Certbot](https://eff-certbot.readthedocs.io/en/stable/using.html#webroot)

Порт 443 принимает только маршруты Mini App, витрины, их файлов оформления и входящих уведомлений. Для Telegram webhook используйте `/telegram/webhook/<bot_id>` и секрет в заголовке `X-Telegram-Bot-Api-Secret-Token`. При работе через webhook задайте `BOT_WEBHOOK_ENABLED=true` и `BOT_POLLING_ENABLED=false`. При работе через polling используйте обратные значения и удалите webhook у этого бота. Для фактической связи с Telegram включите `ALLOW_LIVE_TELEGRAM_CALLS=true` и добавьте токен выбранного бота в закрытой админке. Переключайте способ получения запросов после готовности новой установки.

URL уведомлений ЮKassa, Prodamus и Crypto Pay берите из настроек платёжных провайдеров. Квитанция Stars приходит как обновление Telegram. Для Mainnet и Testnet Crypto Pay предусмотрены разные маршруты. В Telegram укажите Mini App на URL `https://astro.example.com/miniapp/<bot_id>`.

Оформление профиля бота выпуска задаётся в BotFather. В комплекте есть аватар `avatar.jpg`, тексты профиля `description.txt` и готовый список для `/setcommands` в `commands.txt`. Изображение `welcome.jpg` используется в сообщении после `/start`. [Настройки профиля бота](https://core.telegram.org/bots/features#about-text-description-and-profile-media)

## 3. Работа оператора

Откройте SSH-туннель со своего компьютера, подставив SSH-адрес выбранного сервера.

```bash
ssh -N -L 127.0.0.1:8443:127.0.0.1:8443 operator@server.example.com
```

В другом терминале проверьте TLS и страницу входа через туннель.

```bash
curl -fsS --resolve astro.example.com:8443:127.0.0.1 https://astro.example.com:8443/admin/login
```

Для работы в Chrome на Windows откройте отдельный профиль оператора через PowerShell. Укажите путь своего Chrome, если он отличается. Имя в URL должно совпадать с сертификатом.

```powershell
$astroChrome = Join-Path ${env:ProgramFiles} 'Google\Chrome\Application\chrome.exe'
$astroOperatorProfile = Join-Path $env:TEMP 'astro-ai-operator'
& $astroChrome "--user-data-dir=$astroOperatorProfile" '--host-resolver-rules=MAP astro.example.com 127.0.0.1' 'https://astro.example.com:8443/admin/login'
```

## 4. Приёмка и обновление

- Замените `1` на идентификатор активного бота. С внешней сети проверьте `/miniapp/1`, `/miniapp/1/catalog`, `/miniapp/1/sky` и `/shop/1` при включённой витрине. Пример `/report-assets/samples/finance_report.pdf` открывается до оплаты. Для публичных `/admin/login`, `/api/health`, `/openapi.json` и `/dev/` ожидается 404. В личном разделе Mini App без подписи Telegram ожидается 401.
- Проверьте в Telegram `/start`, сохранение анкеты в Mini App и покупку тестового отчёта с выбранной обложкой. Подтвердите один тестовый платёж дважды. Сверьте в админке выбранную тему, один готовый PDF и одну отправку в соответствующий чат. Для внешней витрины скачайте PDF из браузера заказа и отдельно проверьте отказ из другой сессии.
- Повторите подтверждение параллельно из двух соединений к PostgreSQL в тестовой среде. Оба ответа должны ссылаться на один отчёт, в журнале должна остаться одна автоматическая отправка. Если ответ Telegram о доставке потерян, покупатель может открыть готовый файл в «Моих отчётах».
- На вкладке «Небо» протестируйте сохранение заметки в личном дневнике, повторное открытие, редактирование и удаление. Без подписи Telegram чтение и запись должны возвращать 401, для чужой анкеты ожидается 404. При одновременном редактировании проверьте, что устаревший черновик не затирает сохранённую запись.
- В дневнике скачайте дату проверки в календарь. Маршрут `/miniapp/1/calendar/practice.ics?day=2026-12-08` должен возвращать файл `text/calendar` с событием на выбранный день. Для загрузки используются заголовок вложения и разрешение для `https://web.telegram.org`. [Загрузка файлов в Mini App](https://core.telegram.org/bots/webapps#downloadfileparams)
- Создайте отдельного вымышленного покупателя и запустите анонимизацию в закрытой админке. Проверьте, что старый браузер получает 404 на странице заказа и PDF, серверные PDF и HTML удалены, а позднее подтверждение оплаты не восстанавливает отчёт. Для нового заказа в том же браузере должна появиться новая запись покупателя.
- Если соединение с Telegram не установилось до отправки, бот делает ещё одну попытку. При повторном сбое файл остаётся в очереди, и очередное подтверждение того же платежа возобновляет доставку.
- При временном сбое Chromium повтор исходной квитанции Stars должен восстановить PDF из сохранённого текста и отправить готовый файл один раз.
- Перед включением боевых счетов укажите в настройках бота публичный HTTPS-адрес утверждённых продавцом условий покупки. Проверьте `/terms`, ссылку в Mini App и чекбокс на витрине. Счёт должен появляться после согласия, а в заказе в админке должны быть видны редакция и время. Для новой редакции задайте новый адрес документа и повторите проверку.
- После покупки в Telegram Test Environment проверьте `/paysupport`. В закрытой админке подтвердите возврат того же тестового платежа Stars. Проверьте статус возврата и закрытие повторной выдачи в Telegram и Mini App. Попытка повторить уже подтверждённый возврат не должна отправлять новый запрос в Telegram.
- После подключения конкретного платёжного провайдера повторите приёмку на его тестовом магазине или тестовой сети. Для ЮMoney используйте ключ тестового магазина, `APP_ENV=test`, `YOOKASSA_TEST_SHOP_CALLS=true` и `ALLOW_LIVE_PAYMENT_CALLS=false`. Сначала запустите проверку настроек ЮKassa в админке, затем подтвердите тестовый платёж на витрине и скачайте PDF. Параметры Stars и Crypto Pay приведены в программе отчётов. Для перехода в боевую среду используйте учётную запись Astro AI. [Режимы оплаты](report-product-spec.md#где-оплачивает-пользователь)
- Состояние службы проверяйте через `systemctl status astro-ai-bot` и `journalctl -u astro-ai-bot -n 100`. При обновлении сохраняйте предыдущий выпуск кода и подходящую резервную копию базы. Миграции выполняйте отдельным шагом, затем перезапускайте сервис. Откат приложения согласуйте с версией схемы базы. Подробности в `ROLLBACK.md`.
