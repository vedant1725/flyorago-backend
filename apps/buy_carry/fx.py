import json
import urllib.request
from decimal import Decimal, ROUND_HALF_UP
from django.core.cache import cache

FX_CACHE_KEY = 'buy_carry_fx_rates_to_inr_v1'
FX_CACHE_TTL = 3600  # 1 hour

# Safe fallback rates (1 unit of currency -> INR) if external API is unreachable
FALLBACK_RATES_TO_INR = {
    'INR': Decimal('1.00'),
    'USD': Decimal('86.50'),
    'AED': Decimal('23.55'),
    'GBP': Decimal('109.20'),
    'EUR': Decimal('91.40'),
    'CAD': Decimal('60.80'),
    'AUD': Decimal('54.90'),
    'SGD': Decimal('64.20'),
    'JPY': Decimal('0.56'),
}

COUNTRY_CURRENCY_MAP = {
    'USA': 'USD',
    'United States': 'USD',
    'UAE': 'AED',
    'Dubai': 'AED',
    'UK': 'GBP',
    'United Kingdom': 'GBP',
    'Canada': 'CAD',
    'Australia': 'AUD',
    'Germany': 'EUR',
    'France': 'EUR',
    'Europe': 'EUR',
    'Singapore': 'SGD',
    'Japan': 'JPY',
    'India': 'INR',
}


def get_live_rates_to_inr() -> dict[str, float]:
    """Return dict mapping currency code -> INR value of 1 unit, cached for 1 hour."""
    cached = cache.get(FX_CACHE_KEY)
    if cached:
        return cached

    rates = {k: float(v) for k, v in FALLBACK_RATES_TO_INR.items()}
    try:
        req = urllib.request.Request(
            'https://open.er-api.com/v6/latest/INR',
            headers={'User-Agent': 'FlyoraGo/1.0'},
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
            api_rates = payload.get('rates', {})
            for code, val in api_rates.items():
                if code == 'INR':
                    rates['INR'] = 1.0
                elif val:
                    # api_rates[code] is how much `code` 1 INR buys; invert for 1 `code` -> INR
                    rates[code] = round(1.0 / float(val), 4)
        cache.set(FX_CACHE_KEY, rates, FX_CACHE_TTL)
    except Exception:
        # Use fallback silently without failing requests
        pass
    return rates


def convert_to_inr(amount: Decimal, currency: str) -> Decimal:
    rates = get_live_rates_to_inr()
    rate = Decimal(str(rates.get(currency.upper(), FALLBACK_RATES_TO_INR.get(currency.upper(), Decimal('1.00')))))
    return (Decimal(str(amount)) * rate).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
