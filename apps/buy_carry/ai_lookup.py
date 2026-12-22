import html
import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

from .fx import get_live_rates_to_inr

COUNTRY_TO_GL = {
    'USA': ('us', 'USD'),
    'UAE': ('ae', 'AED'),
    'UK': ('uk', 'GBP'),
    'Canada': ('ca', 'CAD'),
    'Australia': ('au', 'AUD'),
    'Europe': ('de', 'EUR'),
    'Singapore': ('sg', 'SGD'),
    'Japan': ('jp', 'JPY'),
    'India': ('in', 'INR'),
}


def _detect_country_from_url(url: str) -> tuple[str, str]:
    lowered = url.lower()
    host = urllib.parse.urlparse(lowered).netloc
    if '.ae' in host or '/ae/' in lowered:
        return 'UAE', 'AED'
    if '.co.uk' in host or '/uk/' in lowered:
        return 'UK', 'GBP'
    if '.ca' in host or '/ca/' in lowered:
        return 'Canada', 'CAD'
    if '.com.au' in host or '/au/' in lowered:
        return 'Australia', 'AUD'
    if '.de' in host or '.fr' in host or '.eu' in host:
        return 'Europe', 'EUR'
    if '.sg' in host or '/sg/' in lowered:
        return 'Singapore', 'SGD'
    if '.co.jp' in host or '/jp/' in lowered:
        return 'Japan', 'JPY'
    return 'USA', 'USD'


def _extract_json_ld_product(raw_html: str) -> dict[str, Any]:
    scripts = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        raw_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    for block in scripts:
        try:
            data = json.loads(block.strip())
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if '@graph' in item and isinstance(item['@graph'], list):
                items.extend(item['@graph'])
            item_type = str(item.get('@type', '')).lower()
            if 'product' in item_type:
                offers = item.get('offers')
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                price = None
                currency = None
                if isinstance(offers, dict):
                    price = offers.get('price') or offers.get('lowPrice')
                    currency = offers.get('priceCurrency')
                if item.get('name') or price:
                    return {
                        'title': html.unescape(str(item.get('name', ''))).strip()[:160],
                        'price': str(price) if price is not None else '',
                        'currency': str(currency).upper() if currency else '',
                    }
    return {}


def _extract_meta_tags(raw_html: str) -> dict[str, str]:
    def _meta(prop: str) -> str:
        m = re.search(
            rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']',
            raw_html,
            flags=re.IGNORECASE,
        )
        return html.unescape(m.group(1)).strip() if m else ''

    title = _meta('og:title') or _meta('twitter:title')
    price = _meta('product:price:amount') or _meta('og:price:amount')
    currency = _meta('product:price:currency') or _meta('og:price:currency')
    return {
        'title': title[:160],
        'price': price,
        'currency': currency.upper() if currency else '',
    }


def _fetch_live_url_metadata(url: str) -> dict[str, str]:
    try:
        req = urllib.request.Request(
            url,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml',
                'Accept-Language': 'en-US,en;q=0.9',
            },
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            raw_bytes = resp.read(512 * 1024)
            raw_html = raw_bytes.decode('utf-8', errors='ignore')
        data = _extract_json_ld_product(raw_html)
        if not data.get('price'):
            meta = _extract_meta_tags(raw_html)
            data = {
                'title': data.get('title') or meta.get('title', ''),
                'price': data.get('price') or meta.get('price', ''),
                'currency': data.get('currency') or meta.get('currency', ''),
            }
        return data
    except Exception:
        return {}


def _fetch_serpapi_price(query: str, country: str) -> dict[str, Any]:
    api_key = os.environ.get('SERPAPI_API_KEY', '').strip()
    if not api_key:
        return {}
    gl, default_cur = COUNTRY_TO_GL.get(country, ('us', 'USD'))
    try:
        params = urllib.parse.urlencode({
            'engine': 'google_shopping',
            'q': query,
            'gl': gl,
            'hl': 'en',
            'api_key': api_key,
        })
        req = urllib.request.Request(
            f'https://serpapi.com/search.json?{params}',
            headers={'User-Agent': 'FlyoraGo/1.0'},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
        results = payload.get('shopping_results') or []
        if results:
            top = results[0]
            extracted_price = top.get('extracted_price')
            if extracted_price:
                return {
                    'title': str(top.get('title', query))[:160],
                    'price': str(extracted_price),
                    'currency': default_cur,
                    'source_store': top.get('source', ''),
                }
    except Exception:
        pass
    return {}


def lookup_product_details(query: str, requested_country: str = '') -> dict[str, Any]:
    is_url = query.startswith('http://') or query.startswith('https://')
    origin_country, currency = (
        (requested_country, COUNTRY_TO_GL[requested_country][1])
        if requested_country in COUNTRY_TO_GL
        else (_detect_country_from_url(query) if is_url else ('UAE', 'AED'))
    )

    title = query
    live_price = ''
    price_source = 'estimated'
    source_store = ''

    # 1. Try live URL JSON-LD / OpenGraph extraction
    if is_url:
        url_meta = _fetch_live_url_metadata(query)
        if url_meta.get('title'):
            title = url_meta['title']
        if url_meta.get('price'):
            cleaned_price = re.sub(r'[^\d.]', '', url_meta['price'])
            if cleaned_price:
                live_price = cleaned_price
                price_source = 'live_url'
        if url_meta.get('currency') and len(url_meta['currency']) == 3:
            currency = url_meta['currency']

        if title == query:
            parsed = urllib.parse.urlparse(query)
            slug_parts = [p for p in parsed.path.split('/') if p and len(p) > 2 and not p.startswith('dp') and not p.startswith('B0')]
            if slug_parts:
                title = re.sub(r'[-_]+', ' ', max(slug_parts, key=len)).strip().title()[:120]

    # 2. Try SerpApi Google Shopping if key is configured & we still need live price (or country changed)
    if not live_price or requested_country:
        serp = _fetch_serpapi_price(title, origin_country)
        if serp.get('price'):
            title = serp.get('title') or title
            live_price = serp['price']
            currency = serp.get('currency') or currency
            source_store = serp.get('source_store', '')
            price_source = 'serpapi'

    # 3. Category & fair reward estimation
    lowered = f'{query} {title}'.lower()
    category = 'OTHER'
    est_usd = 120
    suggested_reward_inr = 1800

    if any(k in lowered for k in ['iphone', 'macbook', 'ipad', 'laptop', 'sony', 'airpods', 'watch', 'camera', 'dyson', 'samsung', 'pixel']):
        category = 'ELECTRONICS'
        est_usd = 950 if any(k in lowered for k in ['macbook', 'iphone', 'laptop']) else 350
        suggested_reward_inr = 3500 if est_usd >= 800 else 2200
    elif any(k in lowered for k in ['sephora', 'perfume', 'skincare', 'serum', 'cream', 'lipstick', 'makeup', 'dior', 'chanel', 'tilbury']):
        category = 'COSMETICS'
        est_usd = 95
        suggested_reward_inr = 1500
    elif any(k in lowered for k in ['nike', 'adidas', 'jordan', 'shoe', 'bag', 'jacket', 'zara', 'gucci', 'coach']):
        category = 'FASHION'
        est_usd = 180
        suggested_reward_inr = 2000
    elif any(k in lowered for k in ['chocolate', 'lindt', 'snack', 'coffee', 'matcha', 'dates']):
        category = 'FOOD_SNACKS'
        est_usd = 45
        suggested_reward_inr = 1000
    elif any(k in lowered for k in ['rolex', 'duty', 'whisky', 'sunglass', 'rayban']):
        category = 'LUXURY'
        est_usd = 260
        suggested_reward_inr = 2500

    rates = get_live_rates_to_inr()
    inr_per_unit = rates.get(currency, 1.0)
    usd_to_inr = rates.get('USD', 86.5)

    if live_price:
        est_foreign = float(live_price)
        est_inr = round(est_foreign * inr_per_unit, 2)
    else:
        est_foreign = round((est_usd * usd_to_inr) / inr_per_unit, 2) if inr_per_unit else est_usd
        est_inr = round(est_usd * usd_to_inr, 2)

    return {
        'product_title': title,
        'product_url': query if is_url else '',
        'category': category,
        'origin_country': origin_country,
        'currency': currency,
        'estimated_item_price': str(est_foreign),
        'estimated_item_price_inr': est_inr,
        'suggested_reward_inr': str(suggested_reward_inr),
        'price_source': price_source,
        'source_store': source_store,
        'customs_note': 'Keep original store invoice & unsealed box for smooth airport customs.',
    }
