import base64
import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, List, Optional
from urllib.parse import urlparse

from django.conf import settings

logger = logging.getLogger(__name__)

_EXT_MAP = {
    'jpeg': 'jpg',
    'jpg': 'jpg',
    'png': 'png',
    'webp': 'webp',
    'gif': 'gif',
}

_DATA_URI_RE = re.compile(r'^data:image/([a-zA-Z0-9.+-]+);base64,(.+)$', re.DOTALL)
_MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB safety limit per image


def is_image_ref(value: Any) -> bool:
    """Return True if value looks like an image URL, media path, or image data URI."""
    if not isinstance(value, str):
        return False
    v = value.strip()
    if not v or len(v) < 5:
        return False
    return (
        v.startswith('http://')
        or v.startswith('https://')
        or v.startswith('/media/')
        or v.startswith('media/')
        or v.startswith('data:image/')
    )


def parse_raw_image_items(raw: Any) -> List[str]:
    """Normalize a raw field (list, JSON list string, or single string) into string items."""
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if isinstance(x, str) and str(x).strip()]
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return []
        if s.startswith('['):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    return [str(x).strip() for x in parsed if isinstance(x, str) and str(x).strip()]
            except Exception:
                return []
        return [s]
    return []


def _has_real_cloudinary_config() -> bool:
    try:
        import cloudinary
        cfg = cloudinary.config()
        cloud_name = (getattr(cfg, 'cloud_name', None) or '').strip()
        api_key = (getattr(cfg, 'api_key', None) or '').strip()
        placeholder_clouds = {'', 'dummy_cloud', 'your-cloudinary-cloud-name'}
        placeholder_keys = {'', 'dummy_api_key', 'your-cloudinary-api-key'}
        return cloud_name not in placeholder_clouds and api_key not in placeholder_keys
    except Exception:
        return False


def _canonical_media_key(url: str) -> str:
    """Normalize local /media/... URLs across hosts (127.0.0.1 vs LAN IP) for deduplication."""
    u = url.strip()
    if u.startswith('http://') or u.startswith('https://'):
        try:
            parsed = urlparse(u)
            if parsed.path.startswith('/media/'):
                return parsed.path
        except Exception:
            pass
    if u.startswith('media/'):
        return f"/{u}"
    return u


def persist_image_item(item: Any, subdir: str = 'parcel_images') -> Optional[str]:
    """
    Persist a base64 image data URI to Cloudinary (if configured) or MEDIA_ROOT,
    returning a short canonical URL (/media/<subdir>/<sha256>.<ext> or https://...).
    Existing URLs (/media/..., http://..., https://...) are returned normalized.
    """
    if not isinstance(item, str):
        return None
    s = item.strip()
    if not s:
        return None

    if s.startswith('http://') or s.startswith('https://'):
        canonical = _canonical_media_key(s)
        if canonical.startswith('/media/'):
            return canonical if len(canonical) < 500 else None
        return s if len(s) < 1000 else None
    if s.startswith('/media/'):
        return s if len(s) < 500 else None
    if s.startswith('media/'):
        return f"/{s}" if len(s) < 500 else None

    match = _DATA_URI_RE.match(s)
    if not match:
        return None

    raw_ext = match.group(1).lower().split('+')[0]
    ext = _EXT_MAP.get(raw_ext, 'jpg')
    b64_payload = re.sub(r'\s+', '', match.group(2))

    # Try Cloudinary first only when real credentials exist
    if _has_real_cloudinary_config():
        try:
            import cloudinary.uploader
            upload_res = cloudinary.uploader.upload(s, folder=f"flyorago/{subdir}")
            secure_url = upload_res.get('secure_url')
            if secure_url:
                return secure_url
        except Exception as exc:
            logger.warning("Cloudinary upload fallback to local media: %s", exc)

    try:
        binary = base64.b64decode(b64_payload, validate=False)
    except Exception:
        return None

    if not binary or len(binary) > _MAX_IMAGE_BYTES:
        return None

    content_hash = hashlib.sha256(binary).hexdigest()[:32]
    target_dir = Path(settings.MEDIA_ROOT) / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{content_hash}.{ext}"
    file_path = target_dir / filename
    if not file_path.exists():
        with open(file_path, 'wb') as f:
            f.write(binary)

    return f"/media/{subdir}/{filename}"


def persist_image_list(raw: Any, subdir: str = 'parcel_images', max_items: int = 8) -> List[str]:
    """Convert any raw list/JSON/single image input into deduplicated persisted URLs."""
    items = parse_raw_image_items(raw)
    saved: List[str] = []
    seen_keys = set()
    for item in items:
        if len(saved) >= max_items:
            break
        url = persist_image_item(item, subdir=subdir)
        if url:
            key = _canonical_media_key(url)
            if key not in seen_keys:
                seen_keys.add(key)
                saved.append(url)
    return saved


def resolve_media_url(url: Any, request=None) -> Optional[str]:
    """Resolve /media/... relative paths (or stale host /media/ URLs) against active request host."""
    if not isinstance(url, str):
        return None
    u = url.strip()
    if not u:
        return None
    canonical = _canonical_media_key(u)
    if canonical.startswith('/media/'):
        if request is not None:
            try:
                return request.build_absolute_uri(canonical)
            except Exception:
                return canonical
        return canonical
    return u


def extract_valid_image_urls(raw: Any, request=None) -> List[str]:
    """Extract and resolve ONLY real image URLs (skipping emojis/labels and blocking raw Base64 bloat in list APIs)."""
    items = parse_raw_image_items(raw)
    urls: List[str] = []
    seen_keys = set()
    for item in items:
        if item.startswith('http://') or item.startswith('https://') or item.startswith('/media/') or item.startswith('media/'):
            key = _canonical_media_key(item)
            resolved = resolve_media_url(item, request=request)
            if resolved and key not in seen_keys:
                seen_keys.add(key)
                urls.append(resolved)
        elif item.startswith('data:image/'):
            # Safety fallback: persist legacy inline data URI once so API never returns multi-MB Base64
            persisted = persist_image_item(item, subdir='parcel_images')
            if persisted:
                key = _canonical_media_key(persisted)
                resolved = resolve_media_url(persisted, request=request)
                if resolved and key not in seen_keys:
                    seen_keys.add(key)
                    urls.append(resolved)
    return urls


def get_user_avatar_url(user: Any, request=None) -> str:
    """Safely resolve a user's saved profile avatar URL (empty string if unset)."""
    if not user:
        return ''
    try:
        profile = getattr(user, 'profile', None)
    except Exception:
        profile = None
    raw_avatar = getattr(profile, 'avatar', None) if profile else None
    if not raw_avatar or not isinstance(raw_avatar, str):
        return ''
    trimmed = raw_avatar.strip()
    if trimmed.startswith('data:image/') and profile:
        # Auto-heal legacy inline base64 stored directly in Profile.avatar
        persisted = persist_image_item(trimmed, subdir='avatars')
        if persisted:
            try:
                profile.avatar = persisted
                profile.save(update_fields=['avatar'])
            except Exception:
                pass
            trimmed = persisted
    return resolve_media_url(trimmed, request=request) or ''
