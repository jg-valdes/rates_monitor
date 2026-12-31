"""Tests for rates/services/monthly_notice.py."""

import datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from rates.models import (
    CubIndexValue,
    CurrencyPair,
    PaymentObligation,
    PaymentSeries,
    PaymentTransaction,
    PropertyPurchasePlan,
)
from rates.services.cub_fetcher import CubFetchError, CubPreview
from rates.services.monthly_notice import build_monthly_notice, send_monthly_notice
from tests.factories import CurrencyPairFactory, ExchangeRateFactory

pytestmark = pytest.mark.django_db

TODAY = datetime.date(2027, 1, 2)
JANUARY = datetime.date(2027, 1, 1)
DECEMBER = datetime.date(2026, 12, 1)


@pytest.fixture(autouse=True)
def cub_lookup():
    """No test reaches the network; by default the month's CUB is not published."""
    with (
        patch(
            "rates.services.monthly_notice.fetch_current_cub", side_effect=CubFetchError("down")
        ) as lookup,
        patch("rates.services.monthly_notice.fetch_cub_history", return_value=[]),
    ):
        yield lookup


@pytest.fixture(autouse=True)
def stored_rates():
    CurrencyPair.objects.all().delete()
    for code, rate in (("USD-BRL", 5.0), ("UYU-BRL", 0.125)):
        ExchangeRateFactory(pair=CurrencyPairFactory(code=code), date=TODAY, rate=rate)


def _cub(month, value):
    return CubIndexValue.objects.create(
        reference_month=month, applicable_month=month, value=Decimal(value)
    )


def _preview(month, value):
    return CubPreview(month, month, Decimal(value), None, "https://example.com")


@pytest.fixture
def obligation():
    """R$ 1.000 installment due 10/01/2027, with a base CUB of 2.000 from December."""
    plan = PropertyPurchasePlan.objects.create(
        name="Apto_101",
        contract_date=DECEMBER,
        base_cub=_cub(DECEMBER, "2000.00"),
        base_cub_value=Decimal("2000.00"),
    )
    series = PaymentSeries.objects.create(
        plan=plan,
        kind=PaymentSeries.Kind.MONTHLY,
        first_due_date=datetime.date(2027, 1, 10),
        occurrence_count=1,
        interval_months=1,
        base_amount=Decimal("1000.00"),
    )
    return PaymentObligation.objects.create(
        series=series,
        sequence=1,
        due_date=datetime.date(2027, 1, 10),
        base_amount=Decimal("1000.00"),
    )


def test_uses_confirmed_cub_without_looking_it_up(obligation, cub_lookup):
    _cub(JANUARY, "2200.00")
    message = build_monthly_notice(TODAY)
    assert "Cuota de enero 2027" in message
    assert "USD-BRL: `5,0000` (02/01)" in message
    assert "UYU-BRL: `0,125000` (02/01)" in message
    assert "Cuota mensual #1, vence 10/01: `R$ 1.100,00`" in message
    assert "`US$ 220,00` · `$U 8.800,00`" in message
    assert "CUB 01/2027: `R$ 2.200,00`" in message
    assert "sin confirmar" not in message
    cub_lookup.assert_not_called()


def test_published_cub_improves_the_estimate_but_is_not_saved(obligation, cub_lookup):
    cub_lookup.side_effect = None
    cub_lookup.return_value = [_preview(JANUARY, "2100.00")]
    message = build_monthly_notice(TODAY)
    assert "Total a pagar: R$ 1.050,00" in message
    assert "CUB 01/2027: `R$ 2.100,00`, sin confirmar" in message
    assert not CubIndexValue.objects.filter(applicable_month=JANUARY).exists()
    obligation.refresh_from_db()
    assert obligation.adjusted_amount is None


@pytest.mark.parametrize(
    "lookup",
    [
        {"side_effect": CubFetchError("down")},
        {"side_effect": ValueError("page layout changed")},
        {"side_effect": None, "return_value": [_preview(DECEMBER, "2000.00")]},
    ],
)
def test_falls_back_to_latest_stored_cub(obligation, cub_lookup, lookup):
    cub_lookup.configure_mock(**lookup)
    message = build_monthly_notice(TODAY)
    assert "Total a pagar: R$ 1.000,00" in message
    assert "Estimado con el CUB de 12/2026: el de 01/2027 aún no está disponible" in message


def test_uses_the_history_when_the_card_already_shows_next_month(obligation, cub_lookup):
    cub_lookup.side_effect = None
    cub_lookup.return_value = [_preview(datetime.date(2027, 2, 1), "2300.00")]
    with patch(
        "rates.services.monthly_notice.fetch_cub_history",
        return_value=[_preview(JANUARY, "2100.00")],
    ):
        message = build_monthly_notice(TODAY)
    assert "CUB 01/2027: `R$ 2.100,00`, sin confirmar" in message


def test_partial_payment_reports_what_remains(obligation):
    PaymentTransaction.objects.create(
        obligation=obligation, paid_on=TODAY, amount=Decimal("400.00")
    )
    message = build_monthly_notice(TODAY)
    assert "`R$ 600,00` (ya pagaste `R$ 400,00`)" in message
    assert "Total a pagar: R$ 600,00" in message


def test_paid_month_has_no_total(obligation):
    PaymentTransaction.objects.create(
        obligation=obligation, paid_on=TODAY, amount=Decimal("1000.00")
    )
    message = build_monthly_notice(TODAY)
    assert "✅ Cuota mensual #1: pagada" in message
    assert "Total a pagar" not in message


def test_month_without_obligations(obligation):
    assert "Sin cuotas con vencimiento este mes." in build_monthly_notice(datetime.date(2027, 2, 1))


def test_plan_name_is_escaped_for_markdown(obligation):
    assert "Apto\\_101" in build_monthly_notice(TODAY)


def test_without_plan_or_rates(cub_lookup):
    CurrencyPair.objects.all().delete()
    message = build_monthly_notice(TODAY)
    assert "Sin cotizaciones guardadas" in message
    assert "Crea tu plan en Vivienda" in message
    cub_lookup.assert_not_called()


def test_missing_rates_omit_the_conversion(obligation):
    CurrencyPair.objects.all().delete()
    message = build_monthly_notice(TODAY)
    assert "Total a pagar: R$ 1.000,00" in message
    assert "≈" not in message


def test_send_returns_telegram_result():
    with patch("rates.services.monthly_notice.send_telegram", return_value=False) as send:
        assert send_monthly_notice(TODAY) is False
    assert "Cuota de enero 2027" in send.call_args.args[0]
