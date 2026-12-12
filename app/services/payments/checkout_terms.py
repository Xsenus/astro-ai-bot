"""Публикация условий покупки и проверка согласия перед выставлением счёта."""

from urllib.parse import urlsplit


class PurchaseTermsError(ValueError):
    """Передаёт покупателю действующий адрес условий для нового подтверждения."""

    def __init__(self, message: str, url: str | None):
        """Сохраняет сообщение для формы и текущий адрес документа."""
        super().__init__(message)
        self.url = url


def purchase_terms_url(configured: str | None) -> str | None:
    """Возвращает публичный HTTPS-адрес из настроек продавца."""
    url = (configured or "").strip()
    if not url or len(url) > 500 or any(char.isspace() or ord(char) < 32 or char == "\\" for char in url):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.hostname and parsed.username is None and parsed.password is None and parsed.port != 0:
            return url
    except ValueError:
        return None
    return None


def purchase_terms_required(configured: str | None, *, live_payment: bool) -> bool:
    """Определяет, требуется ли согласие в выбранной среде."""
    return live_payment or bool((configured or "").strip())


def require_purchase_terms(
    configured: str | None, accepted: str | None, *, live_payment: bool,
) -> str | None:
    """Проверяет согласие с текущим адресом и требует условия для боевого счёта."""
    published = purchase_terms_url(configured)
    if not published and purchase_terms_required(configured, live_payment=live_payment):
        raise PurchaseTermsError("Условия покупки пока недоступны. Попробуй позже.", None)
    if published and accepted != published:
        raise PurchaseTermsError("Открой актуальные условия покупки и подтверди согласие.", published)
    return published
