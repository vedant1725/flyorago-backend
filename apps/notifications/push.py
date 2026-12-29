import json
import threading
import urllib.request
import urllib.error


EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


def _send_push_worker(user_id: int, title: str, body: str, data: dict):
    try:
        from .models import DevicePushToken

        tokens = list(
            DevicePushToken.objects.filter(user_id=user_id, is_active=True)
            .values_list("token", flat=True)
        )
        if not tokens:
            return

        messages = [
            {
                "to": token,
                "sound": "default",
                "title": title,
                "body": body,
                "priority": "high",
                "channelId": "flyora_shuttle_channel",
                "data": data or {},
            }
            for token in tokens
            if token and (token.startswith("ExponentPushToken[") or token.startswith("ExpoPushToken["))
        ]
        if not messages:
            return

        req = urllib.request.Request(
            EXPO_PUSH_URL,
            data=json.dumps(messages).encode("utf-8"),
            headers={
                "Accept": "application/json",
                "Accept-Encoding": "gzip, deflate",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            parsed = json.loads(raw) if raw else {}
            results = parsed.get("data", [])
            if isinstance(results, list):
                for idx, item in enumerate(results):
                    if (
                        isinstance(item, dict)
                        and item.get("status") == "error"
                        and item.get("details", {}).get("error") == "DeviceNotRegistered"
                        and idx < len(messages)
                    ):
                        DevicePushToken.objects.filter(token=messages[idx]["to"]).update(is_active=False)
    except Exception:
        # Never break notification save or booking flows if push network fails
        pass


def send_expo_push_async(user_id: int, title: str, body: str, data: dict = None):
    if not user_id:
        return
    t = threading.Thread(
        target=_send_push_worker,
        args=(user_id, title, body, data or {}),
        daemon=True,
    )
    t.start()
