import urllib.request
import urllib.parse
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions

logger = logging.getLogger(__name__)

# In-memory cache for non-empty location queries (max 1000 recent queries)
_QUERY_CACHE = {}
_EXECUTOR = ThreadPoolExecutor(max_workers=6)


def get_address_city_district(addr):
    return (
        addr.get('city')
        or addr.get('town')
        or addr.get('village')
        or addr.get('suburb')
        or addr.get('county')
        or addr.get('state_district')
        or ''
    )


def _fetch_google_places(query: str) -> list:
    items = []
    api_key = os.environ.get('GOOGLE_PLACES_API_KEY', '').strip()
    if not api_key:
        return items

    try:
        payload = json.dumps({
            'input': query,
            'includedRegionCodes': ['IN'],
            'languageCode': 'en',
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://places.googleapis.com/v1/places:autocomplete',
            data=payload,
            headers={
                'Content-Type': 'application/json',
                'X-Goog-Api-Key': api_key,
                'X-Goog-FieldMask': (
                    'suggestions.placePrediction.placeId,'
                    'suggestions.placePrediction.text,'
                    'suggestions.placePrediction.structuredFormat,'
                    'suggestions.placePrediction.types'
                ),
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            for s in data.get('suggestions', []):
                pred = s.get('placePrediction') or {}
                sf = pred.get('structuredFormat') or {}
                main_text = ((sf.get('mainText') or {}).get('text') or '').strip()
                secondary_text = ((sf.get('secondaryText') or {}).get('text') or '').strip()
                full_text = ((pred.get('text') or {}).get('text') or '').strip()
                primary = main_text or full_text
                if not primary:
                    continue

                # Strip trailing ", India" for cleaner display
                clean_sec = re.sub(r',?\s*India$', '', secondary_text, flags=re.IGNORECASE).strip()
                formatted = f"{primary}, {clean_sec}" if clean_sec else primary

                parts = [p.strip() for p in clean_sec.split(',') if p.strip()]
                state = parts[-1] if parts else 'India'
                city = parts[0] if parts else primary
                pincode_match = re.search(r'\b\d{6}\b', full_text)
                pincode = pincode_match.group(0) if pincode_match else ''

                types = pred.get('types') or []
                loc_type = 'airport' if 'airport' in types else ('village' if 'sublocality' in types else 'locality')

                items.append({
                    'id': f"g-{pred.get('placeId', len(items))}",
                    'name': primary,
                    'secondary': clean_sec or 'India',
                    'formatted': formatted,
                    'city': city,
                    'state': state,
                    'pincode': pincode,
                    'type': loc_type,
                    'source': 'google',
                })
    except Exception as ge:
        logger.warning(f"Google Places API note: {ge}")
    return items


def _fetch_photon(query: str) -> list:
    items = []
    try:
        encoded = urllib.parse.quote(query)
        photon_url = (
            f"https://photon.komoot.io/api/?q={encoded}"
            f"&limit=10&lang=en&bbox=68.1,6.5,97.4,35.5"
        )
        req = urllib.request.Request(
            photon_url,
            headers={'User-Agent': 'FlyoraGo-Location-Service/1.0'}
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            pdata = json.loads(resp.read().decode('utf-8'))
            for f in pdata.get('features', []):
                props = f.get('properties', {})
                country_code = str(props.get('countrycode') or '').upper()
                country = str(props.get('country') or '').lower()
                if country_code and country_code != 'IN':
                    continue
                if not country_code and country and 'india' not in country:
                    continue

                pname = (props.get('name') or '').strip()
                if not pname:
                    continue

                pcity = (
                    props.get('city')
                    or props.get('town')
                    or props.get('village')
                    or props.get('district')
                    or props.get('county')
                    or ''
                ).strip()
                pstate = (props.get('state') or 'India').strip()
                ppostcode = str(props.get('postcode') or '').strip()

                secondary_parts = [
                    p for p in [pcity if pcity.lower() != pname.lower() else None, pstate, ppostcode] if p
                ]
                secondary = ', '.join(secondary_parts)
                formatted = f"{pname}, {secondary}" if secondary else pname

                items.append({
                    'id': f"phot-{props.get('osm_id', len(items))}",
                    'name': pname,
                    'secondary': secondary,
                    'formatted': formatted,
                    'city': pcity or pname,
                    'state': pstate,
                    'pincode': ppostcode,
                    'type': props.get('osm_value') or 'area',
                    'source': 'photon',
                })
    except Exception as pe:
        logger.warning(f"Photon geocoder note: {pe}")
    return items


def _fetch_indiapost(query: str) -> list:
    items = []
    cleaned = query.strip()
    is_pincode = bool(re.fullmatch(r'\d{6}', cleaned))
    if not is_pincode and len(cleaned) < 3:
        return items
    if cleaned.isdigit() and not is_pincode:
        return items

    try:
        encoded = urllib.parse.quote(cleaned)
        url = (
            f"https://api.postalpincode.in/pincode/{encoded}"
            if is_pincode
            else f"https://api.postalpincode.in/postoffice/{encoded}"
        )
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'FlyoraGo-Location-Service/1.0'}
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
            if not isinstance(payload, list) or not payload:
                return items
            post_offices = payload[0].get('PostOffice') or []
            for idx, po in enumerate(post_offices[:12]):
                po_name = (po.get('Name') or '').strip()
                block = (po.get('Block') or '').strip()
                district = (po.get('District') or '').strip()
                state = (po.get('State') or 'India').strip()
                pincode = str(po.get('Pincode') or '').strip()
                if not po_name:
                    continue

                area_part = block if (block and block.lower() not in ('na', 'n/a', po_name.lower())) else None
                dist_part = district if (district and district.lower() != po_name.lower()) else None
                secondary_parts = [p for p in [area_part, dist_part, state, pincode] if p]
                secondary = ', '.join(secondary_parts)
                formatted = f"{po_name}, {secondary}" if secondary else po_name

                items.append({
                    'id': f"ip-{pincode}-{idx}",
                    'name': po_name,
                    'secondary': secondary,
                    'formatted': formatted,
                    'city': district or po_name,
                    'state': state,
                    'pincode': pincode,
                    'type': 'village',
                    'source': 'indiapost',
                })
    except Exception as ie:
        logger.warning(f"IndiaPost geocoder note: {ie}")
    return items


def _fetch_nominatim(query: str) -> list:
    items = []
    try:
        encoded = urllib.parse.quote(query)
        url = (
            f"https://nominatim.openstreetmap.org/search"
            f"?format=json&countrycodes=in&addressdetails=1&limit=8&q={encoded}"
        )
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'FlyoraGo-Location-Service/1.0 (contact@flyorago.com)'}
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            for item in data:
                addr = item.get('address', {})
                name = (item.get('name') or addr.get('suburb') or addr.get('village') or addr.get('city') or query).strip()
                city = get_address_city_district(addr).strip()
                state = (addr.get('state') or 'India').strip()
                pincode = str(addr.get('postcode') or '').strip()

                secondary_parts = [
                    p for p in [city if city.lower() != name.lower() else None, state, pincode] if p
                ]
                secondary = ', '.join(secondary_parts)
                formatted = f"{name}, {secondary}" if secondary else name

                items.append({
                    'id': f"nom-{item.get('place_id', len(items))}",
                    'name': name,
                    'secondary': secondary,
                    'formatted': formatted,
                    'city': city or name,
                    'state': state,
                    'pincode': pincode,
                    'type': item.get('type') or 'locality',
                    'source': 'nominatim',
                })
    except Exception as e:
        logger.warning(f"Nominatim geocoder note: {e}")
    return items


class LocationSearchView(APIView):
    """
    Free All-India Hybrid Location Search API.
    Runs Photon (prefix autocomplete), India Post (1.5L+ villages/pincodes),
    and Nominatim (fallback/landmarks) in parallel for every corner of India.
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        query = request.query_params.get('q', '').strip()
        if not query or len(query) < 2:
            return Response({'status': 'success', 'data': []})

        cache_key = query.lower()
        if cache_key in _QUERY_CACHE:
            return Response({'status': 'success', 'data': _QUERY_CACHE[cache_key]})

        fut_google = _EXECUTOR.submit(_fetch_google_places, query)
        fut_photon = _EXECUTOR.submit(_fetch_photon, query)
        fut_indiapost = _EXECUTOR.submit(_fetch_indiapost, query)
        fut_nominatim = _EXECUTOR.submit(_fetch_nominatim, query)

        google_res = fut_google.result()
        photon_res = fut_photon.result()
        indiapost_res = fut_indiapost.result()
        nominatim_res = fut_nominatim.result()

        is_pincode = bool(re.fullmatch(r'\d{6}', query))
        ordered_batches = (
            [google_res, indiapost_res, photon_res, nominatim_res]
            if is_pincode
            else [google_res, photon_res, indiapost_res, nominatim_res]
        )

        results = []
        seen = set()
        q_lower = cache_key

        for batch in ordered_batches:
            for item in batch:
                dedup_key = f"{item['name'].lower()}|{item['state'].lower()}|{item['pincode']}"
                fmt_key = item['formatted'].lower()
                if dedup_key in seen or fmt_key in seen:
                    continue
                seen.add(dedup_key)
                seen.add(fmt_key)
                results.append(item)

        # Prioritize exact prefix matches at the top
        results.sort(
            key=lambda x: (
                0 if x['name'].lower().startswith(q_lower) else 1,
                0 if x.get('pincode') else 1,
            )
        )
        results = results[:15]

        # Never cache empty results so transient network hiccups don't stick
        if results:
            if len(_QUERY_CACHE) > 1000:
                _QUERY_CACHE.clear()
            _QUERY_CACHE[cache_key] = results

        return Response({'status': 'success', 'data': results})
