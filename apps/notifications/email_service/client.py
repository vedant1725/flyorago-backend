from email.message import EmailMessage
import email.utils
import json
import logging
import smtplib
import time
import urllib.error
import urllib.request
from django.conf import settings

logger = logging.getLogger(__name__)


def _parse_sender(from_header: str) -> tuple[str, str]:
    """Parse 'Display Name <addr@domain.com>' into (name, email)."""
    name, addr = email.utils.parseaddr(from_header or "")
    clean_addr = (addr or from_header or "no-reply@flyorago.tech").strip()
    clean_name = (name or "FlyoraGo").strip()
    return clean_name, clean_addr


def _post_json_with_retry(
    url: str,
    headers: dict,
    payload: dict,
    provider_name: str,
    id_field: str,
):
    """Send JSON POST request with exponential backoff retry for transient errors."""
    payload_bytes = json.dumps(payload).encode("utf-8")
    max_attempts = 3
    backoff_seconds = 1.0
    error_msg = "Unknown error"

    for attempt in range(1, max_attempts + 1):
        try:
            req = urllib.request.Request(url, data=payload_bytes, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as response:
                response_body = response.read().decode("utf-8")
                if response.status in (200, 201, 202):
                    resp_json = json.loads(response_body) if response_body else {}
                    msg_id = resp_json.get(id_field)
                    logger.info(
                        "%s email delivered to %s, Message ID: %s",
                        provider_name,
                        payload.get("to"),
                        msg_id,
                    )
                    return True, msg_id, None
                error_msg = f"HTTP {response.status}: {response_body}"
        except urllib.error.HTTPError as http_err:
            try:
                err_body = http_err.read().decode("utf-8")
            except Exception:
                err_body = str(http_err)
            error_msg = f"HTTPError {http_err.code}: {err_body}"
            # Do not retry permanent 4xx errors (except 429 rate limit)
            if 400 <= http_err.code < 500 and http_err.code != 429:
                logger.error("%s permanent error (%s): %s", provider_name, http_err.code, err_body)
                return False, None, error_msg
        except Exception as exc:
            error_msg = f"Network exception: {str(exc)}"

        logger.warning("%s send attempt %s/%s failed: %s", provider_name, attempt, max_attempts, error_msg)
        if attempt < max_attempts:
            time.sleep(backoff_seconds)
            backoff_seconds *= 2.0

    return False, None, f"Failed after {max_attempts} attempts. Last error: {error_msg}"


class BrevoEmailClient:
    """
    Production Brevo Transactional Email HTTP API Client for FlyoraGo.
    Uses Brevo v3 SMTP/Email REST API over HTTPS (300 emails/day free tier).
    """

    API_URL = "https://api.brevo.com/v3/smtp/email"

    @classmethod
    def send_email(
        cls,
        recipient: str,
        subject: str,
        html_content: str,
        text_content: str = None,
        reply_to: str = None,
    ):
        api_key = getattr(settings, "BREVO_API_KEY", "").strip()
        from_email = getattr(settings, "EMAIL_FROM", "FlyoraGo <no-reply@flyorago.tech>")
        reply_email = reply_to or getattr(settings, "EMAIL_REPLY_TO", "support@flyorago.tech")
        test_mode = getattr(settings, "EMAIL_TEST_MODE", False)

        if test_mode:
            logger.info("[TEST_MODE] Brevo email to %s with subject '%s' simulated.", recipient, subject)
            return True, "test_msg_id_simulated", None

        if not api_key:
            logger.warning("BREVO_API_KEY is not configured in settings. Email send skipped.")
            return False, None, "BREVO_API_KEY missing"

        sender_name, sender_email = _parse_sender(from_email)
        _, reply_addr = _parse_sender(reply_email)

        payload = {
            "sender": {"name": sender_name, "email": sender_email},
            "to": [{"email": recipient}],
            "subject": subject,
            "htmlContent": html_content,
            "replyTo": {"email": reply_addr},
        }
        if text_content:
            payload["textContent"] = text_content

        headers = {
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "FlyoraGo-EmailEngine/1.0",
        }
        return _post_json_with_retry(cls.API_URL, headers, payload, "Brevo", "messageId")


class BrevoSMTPClient:
    """
    Brevo SMTP Relay Client for FlyoraGo using smtp-relay.brevo.com:587 (TLS).
    Supports Brevo SMTP keys (xsmtpsib-...) with BREVO_SMTP_USER login.
    """

    @classmethod
    def send_email(
        cls,
        recipient: str,
        subject: str,
        html_content: str,
        text_content: str = None,
        reply_to: str = None,
    ):
        smtp_host = getattr(settings, "BREVO_SMTP_HOST", "smtp-relay.brevo.com").strip()
        smtp_port = int(getattr(settings, "BREVO_SMTP_PORT", 587))
        smtp_user = getattr(settings, "BREVO_SMTP_USER", "").strip()
        smtp_password = getattr(settings, "BREVO_SMTP_PASSWORD", "").strip()
        from_email = getattr(settings, "EMAIL_FROM", "FlyoraGo <no-reply@flyorago.tech>")
        reply_email = reply_to or getattr(settings, "EMAIL_REPLY_TO", "support@flyorago.tech")
        test_mode = getattr(settings, "EMAIL_TEST_MODE", False)

        if test_mode:
            logger.info("[TEST_MODE] Brevo SMTP email to %s with subject '%s' simulated.", recipient, subject)
            return True, "test_msg_id_simulated", None

        if not smtp_user or not smtp_password:
            logger.warning("BREVO_SMTP_USER or BREVO_SMTP_PASSWORD missing. Email send skipped.")
            return False, None, "BREVO_SMTP_USER or BREVO_SMTP_PASSWORD missing"

        sender_name, sender_email = _parse_sender(from_email)
        _, reply_addr = _parse_sender(reply_email)

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = email.utils.formataddr((sender_name, sender_email))
        msg["To"] = recipient
        msg["Reply-To"] = reply_addr
        msg_id = email.utils.make_msgid(domain=sender_email.split("@")[-1] or "flyorago.me")
        msg["Message-ID"] = msg_id

        msg.set_content(text_content or "Please view this message in an HTML-capable email client.")
        if html_content:
            msg.add_alternative(html_content, subtype="html")

        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
            logger.info("Brevo SMTP email delivered to %s, Message ID: %s", recipient, msg_id)
            return True, msg_id, None
        except Exception as exc:
            err = f"SMTP error: {str(exc)}"
            logger.error("Brevo SMTP send failed for %s: %s", recipient, err)
            return False, None, err


class ResendEmailClient:
    """
    Production Resend HTTP API Client for FlyoraGo.
    Uses Resend HTTP endpoint directly with Bearer authentication and exponential backoff retry.
    """

    API_URL = "https://api.resend.com/emails"

    @classmethod
    def send_email(
        cls,
        recipient: str,
        subject: str,
        html_content: str,
        text_content: str = None,
        reply_to: str = None,
    ):
        api_key = getattr(settings, "RESEND_API_KEY", "").strip()
        from_email = getattr(settings, "EMAIL_FROM", "FlyoraGo <no-reply@flyorago.tech>")
        reply_email = reply_to or getattr(settings, "EMAIL_REPLY_TO", "support@flyorago.tech")
        test_mode = getattr(settings, "EMAIL_TEST_MODE", False)

        if test_mode:
            logger.info("[TEST_MODE] Resend email to %s with subject '%s' simulated.", recipient, subject)
            return True, "test_msg_id_simulated", None

        if not api_key:
            logger.warning("RESEND_API_KEY is not configured in settings. Email send skipped.")
            return False, None, "RESEND_API_KEY missing"

        payload = {
            "from": from_email,
            "to": [recipient],
            "subject": subject,
            "html": html_content,
            "reply_to": reply_email,
        }
        if text_content:
            payload["text"] = text_content

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "FlyoraGo-EmailEngine/1.0",
        }
        return _post_json_with_retry(cls.API_URL, headers, payload, "Resend", "id")


def get_email_client():
    """Return (provider_label, client_class) based on EMAIL_PROVIDER and configured credentials."""
    provider = getattr(settings, "EMAIL_PROVIDER", "auto").strip().lower()
    brevo_key = getattr(settings, "BREVO_API_KEY", "").strip()
    brevo_smtp_user = getattr(settings, "BREVO_SMTP_USER", "").strip()
    brevo_smtp_password = getattr(settings, "BREVO_SMTP_PASSWORD", "").strip()
    resend_key = getattr(settings, "RESEND_API_KEY", "").strip()

    if provider == "brevo_smtp":
        return "Brevo-SMTP", BrevoSMTPClient
    if provider == "brevo":
        if not brevo_key and brevo_smtp_user and brevo_smtp_password:
            return "Brevo-SMTP", BrevoSMTPClient
        return "Brevo", BrevoEmailClient
    if provider == "resend":
        return "Resend", ResendEmailClient
    if brevo_key:
        return "Brevo", BrevoEmailClient
    if brevo_smtp_user and brevo_smtp_password:
        return "Brevo-SMTP", BrevoSMTPClient
    if resend_key:
        return "Resend", ResendEmailClient
    return "Brevo", BrevoEmailClient
