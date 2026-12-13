"""Представление настроек и доступности способов оплаты для оператора."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.bot import Bot, BotPaymentSetting
from app.repositories.products import ProductRepository
from app.services.admin.secrets import decrypt_json
from app.services.payments.checkout_terms import purchase_terms_required, purchase_terms_url
from app.services.payments.stars_checkout import STARS, available_star_prices, stars_prices
from app.services.payments.web_checkout import METHODS, available_web_methods
from app.services.payments.yookassa_provider import YOOKASSA_METHODS, yookassa_remote_enabled
from app.services.payments.yoomoney import YOOMONEY, wallet_issue
from app.services.reports.catalog import REPORT_EDITIONS

PROVIDER_TITLES = {
    "mock": "Имитация оплаты",
    "telegram_stars": "Telegram Stars",
    "yookassa": "ЮKassa",
    YOOMONEY: "ЮMoney напрямую",
    "prodamus": "Prodamus",
    "crypto_pay": "Crypto Pay",
    "crypto_pay_testnet": "Crypto Pay Testnet",
}

EDITABLE_FIELDS = (
    "enabled", "test_mode", "success_mode", "base_url", "shop_id", "return_url",
    "payment_method", "payment_page_url", "web_checkout_enabled", "web_payment_methods",
)


@dataclass(frozen=True)
class PaymentAvailability:
    """Показывает фактический режим способа и необходимую настройку."""

    label: str
    provider: str
    status: str
    detail: str
    available: bool = False


def payment_editor(setting: BotPaymentSetting | None) -> dict:
    """Передаёт форме параметры и признаки сохранённых секретов."""
    config = decrypt_json(setting.settings_encrypted) if setting else {}
    fields = {key: config[key] for key in EDITABLE_FIELDS if key in config}
    if "web_payment_methods" in fields and not isinstance(fields["web_payment_methods"], list):
        fields["web_payment_methods"] = []
    return {
        **fields,
        "is_active": bool(setting and setting.is_active),
        "has_secret": bool(config.get("secret_key")),
        "has_receiver": bool(config.get("receiver")),
        "has_payload_secret": bool(config.get("payload_secret")),
        "has_webhook_secret": bool(setting and setting.webhook_secret_encrypted),
        "prices_xtr": stars_prices(config),
    }


async def payment_availability(
    session: AsyncSession, bot: Bot, stored: list[BotPaymentSetting],
) -> tuple[PaymentAvailability, ...]:
    """Сверяет методы с теми же правилами, которые применяет касса."""
    configs = {row.provider: decrypt_json(row.settings_encrypted) for row in stored}
    products = await ProductRepository(session).list_for_bot(bot.id, include_free=False)
    codes = {product.code for product in products if product.code in REPORT_EDITIONS}
    has_web_products = any(
        product.currency == "RUB" and product.code in codes for product in products
    )
    enabled_prices = await available_star_prices(session, bot)
    stars_config = configs.get(STARS, {})
    counted = len(codes.intersection(stars_prices(stars_config)))
    valid_terms = purchase_terms_url(bot.terms_url)
    stars_terms_missing = not valid_terms and purchase_terms_required(
        bot.terms_url, live_payment=not settings.telegram_api_test_environment,
    )
    stars_ready = bool(codes.intersection(enabled_prices))
    if stars_ready:
        stars_status = (
            "Тестовый сервер" if settings.telegram_api_test_environment else "Рабочий режим"
        )
        detail = f"Цены заданы для {counted} из {len(codes)} платных отчётов."
    else:
        stars_status = "Требуется настройка"
        row = next((item for item in stored if item.provider == STARS), None)
        if not bot.telegram_token_encrypted:
            detail = "Сохрани токен в настройках бота."
        elif not counted:
            detail = "Задай хотя бы одну цену в XTR для активного отчёта."
        elif not row or not row.is_active or not stars_config.get("enabled", True):
            detail = "Выбери Telegram Stars провайдером бота и включи приём."
        elif stars_config.get("test_mode") is not settings.telegram_api_test_environment:
            detail = "Выбери среду Stars, в которой зарегистрирован токен бота."
        elif stars_terms_missing:
            detail = "Опубликуй HTTPS-адрес условий покупки в настройках бота."
        else:
            detail = "Проверь разрешение на вызовы Telegram и настройки оплаты на сервере."
    rows = [PaymentAvailability("Telegram Stars", STARS, stars_status, detail, stars_ready)]

    available = await available_web_methods(session, bot.id)
    for key, label in METHODS.items():
        provider = "yookassa" if key in YOOKASSA_METHODS else key
        method = available.get(key)
        if method and has_web_products:
            is_local = provider == "yookassa" and not yookassa_remote_enabled(method.test_mode)
            mode = "Тестовый режим" if method.test_mode else "Рабочий режим"
            rows.append(PaymentAvailability(
                label, provider, "Локальная имитация" if is_local else mode,
                "Предлагается на веб-витрине.", True,
            ))
            continue

        config = configs.get(provider, {})
        test_mode = bool(config.get("test_mode", True))
        selected = config.get("web_payment_methods", ("sbp", "yoo_money")) or ()
        if method:
            hint = "Добавь на витрину активный отчёт с ценой в рублях."
        elif not settings.web_shop_enabled:
            hint = "Включи внешнюю витрину в настройках сервера."
        elif not config or config.get("web_checkout_enabled") is not True:
            hint = "Включи провайдера для веб-витрины."
        elif key == "sbp" and test_mode and yookassa_remote_enabled(test_mode):
            hint = (
                "Для СБП через ЮKassa нужен рабочий магазин. "
                "Для теста выбери доступную в магазине карту или ЮMoney."
            )
        elif provider == "yookassa" and key not in selected:
            hint = f"Выбери способ «{label}» в настройках ЮKassa."
        elif provider == "yookassa" and (not config.get("shop_id") or not config.get("secret_key")):
            hint = "Добавь ID и ключ магазина ЮKassa."
        elif provider == YOOMONEY:
            has_secret = any(row.webhook_secret_encrypted for row in stored if row.provider == provider)
            hint = wallet_issue({**config, "webhook_secret": has_secret}) or (
                "Опубликуй HTTPS-адрес условий покупки в настройках бота."
            )
        elif not config.get("secret_key"):
            hint = "Добавь ключ приложения Crypto Pay для этой сети."
        elif settings.allow_live_payment_calls and not config.get("test_mode", provider == "crypto_pay_testnet") and not valid_terms:
            hint = "Опубликуй HTTPS-адрес условий покупки в настройках бота."
        else:
            hint = "Проверь режим провайдера и разрешение на платёжные вызовы на сервере."
        rows.append(PaymentAvailability(label, provider, "Требуется настройка", hint))
    return tuple(rows)


def global_miniapp_configured() -> bool:
    """Проверяет наличие общего HTTPS-адреса Mini App в настройках приложения."""
    try:
        address = urlsplit(settings.miniapp_public_url)
    except ValueError:
        return False
    return address.scheme == "https" and bool(address.hostname)
