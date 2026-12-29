import requests
from django.core.cache import cache
from rest_framework import permissions
from rest_framework.views import APIView
from common.responses import success_response, failure_response

COUNTRIES_CACHE_KEY = "flyora_live_countries_v1"
FX_CACHE_KEY = "flyora_live_fx_usd_v1"

COUNTRIES_API_URL = (
    "https://countriesnow.space/api/v0.1/countries/info"
    "?returns=currency,dialCode,unicodeFlag"
)
FX_API_URL = "https://open.er-api.com/v6/latest/USD"

# Standard currency symbols for clean formatting (falls back to ISO code if unlisted)
SYMBOL_MAP = {
    "USD": "$",
    "INR": "₹",
    "EUR": "€",
    "GBP": "£",
    "AED": "AED ",
    "BDT": "৳",
    "PKR": "Rs ",
    "NPR": "Rs ",
    "LKR": "Rs ",
    "ZAR": "R ",
    "NGN": "₦",
    "KES": "KSh ",
    "JPY": "¥",
    "CNY": "¥",
    "KRW": "₩",
    "CAD": "CA$",
    "AUD": "A$",
    "SGD": "S$",
    "NZD": "NZ$",
    "CHF": "CHF ",
    "SAR": "SAR ",
    "QAR": "QAR ",
    "KWD": "KWD ",
    "BRL": "R$ ",
    "TRY": "₺",
    "PHP": "₱",
    "VND": "₫",
    "THB": "฿",
    "MYR": "RM ",
    "IDR": "Rp ",
    "RUB": "₽",
}


def get_symbol(code: str) -> str:
    c = (code or "USD").upper()
    return SYMBOL_MAP.get(c, f"{c} ")


def fetch_live_countries():
    cached = cache.get(COUNTRIES_CACHE_KEY)
    if cached:
        return cached

    resp = requests.get(COUNTRIES_API_URL, timeout=10)
    resp.raise_for_status()
    payload = resp.json()
    raw_list = payload.get("data") or []

    countries = []
    for item in raw_list:
        name = (item.get("name") or "").strip()
        raw_dial = str(item.get("dialCode") or "").strip()
        currency = (item.get("currency") or "").strip().upper()
        flag = item.get("unicodeFlag") or "🌐"
        if not name or not raw_dial:
            continue
        # Some entries have multiple dial codes separated by comma/space; take primary
        primary_dial = raw_dial.split(",")[0].strip().lstrip("+")
        if not primary_dial.isdigit():
            continue
        dial_code = f"+{primary_dial}"
        countries.append(
            {
                "name": name,
                "dialCode": dial_code,
                "currency": currency or "USD",
                "currencySymbol": get_symbol(currency or "USD"),
                "flag": flag,
            }
        )

    countries.sort(key=lambda c: c["name"])
    if countries:
        cache.set(COUNTRIES_CACHE_KEY, countries, timeout=60 * 60 * 24)
    return countries


def fetch_live_fx_rates():
    cached = cache.get(FX_CACHE_KEY)
    if cached:
        return cached

    resp = requests.get(FX_API_URL, timeout=8)
    resp.raise_for_status()
    data = resp.json()
    rates = data.get("rates") or {}
    if rates:
        cache.set(FX_CACHE_KEY, rates, timeout=60 * 60)
    return rates


class GlobalCountriesView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        try:
            countries = fetch_live_countries()
            return success_response(data=countries, message="Global countries retrieved")
        except Exception as e:
            return failure_response(f"Failed to load countries: {e}", status_code=502)


class CurrencyResolveView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        dial_code = (request.query_params.get("dial_code") or "").strip()
        phone = (request.query_params.get("phone") or "").strip()
        explicit_currency = (request.query_params.get("currency") or "").strip().upper()

        matched_country = None
        resolved_currency = explicit_currency or "USD"

        try:
            countries = fetch_live_countries()
            if not explicit_currency:
                if dial_code:
                    clean_dial = f"+{dial_code.lstrip('+')}"
                    matched_country = next(
                        (c for c in countries if c["dialCode"] == clean_dial), None
                    )
                elif phone.startswith("+"):
                    sorted_c = sorted(countries, key=lambda c: len(c["dialCode"]), reverse=True)
                    matched_country = next(
                        (c for c in sorted_c if phone.startswith(c["dialCode"])), None
                    )
                if matched_country:
                    resolved_currency = matched_country["currency"]
        except Exception:
            pass

        rates = {}
        try:
            rates = fetch_live_fx_rates()
        except Exception:
            pass

        return success_response(
            data={
                "currency": resolved_currency,
                "symbol": get_symbol(resolved_currency),
                "country": matched_country,
                "rates": rates,
            },
            message="Currency and live FX rates resolved",
        )
