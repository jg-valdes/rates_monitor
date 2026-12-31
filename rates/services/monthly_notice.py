"""
Monthly Telegram notice: the refreshed rates and what is due this month.

This module never saves CUB values. When the month's CUB is published but not yet
confirmed in Vivienda, it is used only for the estimate and the message says so.
"""

import datetime
import logging
from decimal import Decimal

from django.conf import settings
from django.utils import timezone, translation
from django.utils.formats import date_format

from rates.models import (
    CubIndexValue,
    CurrencyPair,
    ExchangeRate,
    PaymentObligation,
    PropertyPurchasePlan,
)
from rates.services.alerts import send_telegram
from rates.services.cub_fetcher import CubPreview, fetch_cub_history, fetch_current_cub
from rates.services.payment_calculations import (
    active_payment_total,
    calculate_obligation,
    month_start,
    payment_status,
)

logger = logging.getLogger(__name__)

_SEPARATOR = "━━━━━━━━━━━━━━━"


def _number(value, decimals: int = 2) -> str:
    """Format as 1.234,56."""
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def _escape(text: str) -> str:
    """Escape the characters that Telegram's legacy Markdown treats as formatting."""
    for char in "_*`[":
        text = text.replace(char, f"\\{char}")
    return text


def _latest_rates() -> dict[str, ExchangeRate]:
    latest = {}
    for pair in CurrencyPair.objects.filter(active=True):
        rate = ExchangeRate.objects.filter(pair=pair).order_by("-date").first()
        if rate and rate.rate:
            latest[pair.code] = rate
    return latest


def _detect_cub(month: datetime.date) -> CubPreview | None:
    """Look the month's CUB up online. Any failure only makes the estimate less exact."""
    lookups = (
        lambda: fetch_current_cub(settings.CUB_CURRENT_SOURCE_URL, settings.CUB_SHEET_URL, month),
        # The monthly card moves on to the next month before this one ends.
        lambda: fetch_cub_history(settings.CUB_SOURCE_URL),
    )
    for lookup in lookups:
        try:
            found = lookup()
        except Exception:
            logger.warning("monthly_notice: CUB lookup failed", exc_info=True)
            continue
        for item in found:
            if item.applicable_month == month:
                return item
    return None


def _rate_lines(rates: dict[str, ExchangeRate]) -> list[str]:
    if not rates:
        return ["💱 Sin cotizaciones guardadas"]
    return [
        f"💱 {code}: `{_number(item.rate, 4 if item.rate >= 1 else 6)}` ({item.date:%d/%m})"
        for code, item in rates.items()
    ]


def _conversion_line(total: Decimal, rates: dict[str, ExchangeRate]) -> str | None:
    parts = [
        f"`{symbol} {_number(total / Decimal(str(rates[code].rate)))}`"
        for code, symbol in (("USD-BRL", "US$"), ("UYU-BRL", "$U"))
        if code in rates
    ]
    return f"≈ {' · '.join(parts)}" if parts else None


def _plan_lines(plan, today, rates, detected) -> list[str]:
    month = month_start(today)
    stored = (
        CubIndexValue.objects.filter(series=plan.cub_series, applicable_month__lte=month)
        .order_by("-applicable_month")
        .first()
        or plan.base_cub
    )
    exact = stored if stored.applicable_month == month else None
    obligations = (
        PaymentObligation.objects.filter(
            series__plan=plan, due_date__year=month.year, due_date__month=month.month
        )
        .select_related("series", "locked_cub")
        .prefetch_related("transactions")
    )

    lines = [_SEPARATOR, f"📍 {_escape(plan.name)}"]
    total = Decimal("0.00")
    sources = set()
    for obligation in obligations:
        calculation = calculate_obligation(
            obligation, plan, exact_cub=exact, latest_cub=detected or stored
        )
        paid = active_payment_total(obligation.transactions.all())
        label = f"{obligation.series.get_kind_display()} #{obligation.sequence}"
        if payment_status(obligation, paid, calculation["expected"], today) == "PAID":
            lines.append(f"✅ {label}: pagada")
            continue
        remaining = calculation["expected"] - paid
        total += remaining
        sources.add(calculation["source"])
        partial = f" (ya pagaste `R$ {_number(paid)}`)" if paid else ""
        lines.append(
            f"• {label}, vence {obligation.due_date:%d/%m}: `R$ {_number(remaining)}`{partial}"
        )

    if not obligations:
        return [*lines, "Sin cuotas con vencimiento este mes."]
    if not sources:
        return lines

    lines.append(f"💰 *Total a pagar: R$ {_number(total)}*")
    conversion = _conversion_line(total, rates)
    if conversion:
        lines.append(conversion)
    if "PROVISIONAL" in sources and detected:
        lines.append(
            f"📐 CUB {month:%m/%Y}: `R$ {_number(detected.value)}`, sin confirmar. "
            "Revísalo en Vivienda."
        )
    elif "PROVISIONAL" in sources:
        lines.append(
            f"📐 Estimado con el CUB de {stored.applicable_month:%m/%Y}: "
            f"el de {month:%m/%Y} aún no está disponible."
        )
    elif "CUB" in sources and exact:
        lines.append(f"📐 CUB {month:%m/%Y}: `R$ {_number(exact.value)}`")
    return lines


def build_monthly_notice(today: datetime.date | None = None) -> str:
    today = today or timezone.localdate()
    month = month_start(today)
    rates = _latest_rates()
    plans = list(
        PropertyPurchasePlan.objects.filter(archived_at__isnull=True).select_related("base_cub")
    )
    detected = None
    if plans and not CubIndexValue.objects.filter(applicable_month=month).exists():
        detected = _detect_cub(month)

    with translation.override("es"):
        lines = [f"🏠 *Cuota de {date_format(today, 'F Y')}*", *_rate_lines(rates)]
        for plan in plans:
            lines.extend(_plan_lines(plan, today, rates, detected))
    if not plans:
        lines.extend([_SEPARATOR, "Crea tu plan en Vivienda para ver el estimado de la cuota."])
    return "\n".join(lines)


def send_monthly_notice(today: datetime.date | None = None) -> bool:
    """Send the notice. Returns False when Telegram is not configured."""
    return send_telegram(build_monthly_notice(today))
