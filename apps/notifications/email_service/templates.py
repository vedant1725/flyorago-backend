"""
FlyoraGo Transactional Email Templates
Clean, executive, light-surface HTML table layout inspired by Stripe, Wise, and Linear
for universal compatibility across Gmail, Apple Mail, Outlook, and mobile clients.
"""

from django.conf import settings
from .sanitizer import sanitize_context, sanitize_value


def get_master_layout(
    title: str,
    badge_text: str,
    badge_type: str,
    body_html: str,
    ref_id: str = "",
    hero_title: str = "Account Notice",
    subtitle: str = "",
) -> str:
    site_url = getattr(settings, "SITE_URL", "https://flyorago.me")
    support_email = getattr(settings, "EMAIL_REPLY_TO", "support@flyorago.me")

    badge_configs = {
        "danger":  {"bg": "#FEF2F2", "border": "#FECACA", "text": "#B91C1C"},
        "success": {"bg": "#ECFDF5", "border": "#A7F3D0", "text": "#047857"},
        "info":    {"bg": "#F0FDFA", "border": "#CCFBF1", "text": "#0F766E"},
        "warning": {"bg": "#FFFBEB", "border": "#FDE68A", "text": "#B45309"},
        "neutral": {"bg": "#F1F5F9", "border": "#CBD5E1", "text": "#475569"},
    }
    cfg = badge_configs.get(badge_type, badge_configs["info"])
    actual_badge = (badge_text or "").strip()

    badge_html = ""
    if actual_badge:
        badge_html = f"""
        <span style="display: inline-block; background-color: {cfg['bg']}; border: 1px solid {cfg['border']}; border-radius: 999px; padding: 4px 11px; font-size: 11px; font-weight: 700; color: {cfg['text']}; letter-spacing: 0.4px; text-transform: uppercase;">
            {actual_badge}
        </span>
        """

    subtitle_html = ""
    if subtitle:
        subtitle_html = f"""
        <div style="margin-top: 6px; font-size: 14px; color: #526B78; line-height: 1.5; font-weight: 400;">
            {subtitle}
        </div>
        """

    html = f"""<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" lang="en">
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{title}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #F2F6F5; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #0F172A; -webkit-font-smoothing: antialiased;">

    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: #F2F6F5; padding: 36px 14px;">
        <tr>
            <td align="center">

                <!-- Main Card -->
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width: 560px; background-color: #FFFFFF; border: 1px solid #E2ECEA; border-radius: 18px; overflow: hidden; box-shadow: 0 4px 20px rgba(6, 39, 56, 0.06);">

                    <!-- Subtle Top Teal Accent Bar -->
                    <tr>
                        <td style="height: 4px; background: linear-gradient(90deg, #0CAEA0 0%, #089A8D 60%, #066B65 100%); font-size: 0; line-height: 0;">&nbsp;</td>
                    </tr>

                    <!-- Clean Brand Header -->
                    <tr>
                        <td style="padding: 24px 32px 18px 32px; border-bottom: 1px solid #EEF4F3;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                                <tr>
                                    <td valign="middle">
                                        <table role="presentation" cellspacing="0" cellpadding="0" border="0">
                                            <tr>
                                                <td style="width: 34px; height: 34px; background-color: #089A8D; border-radius: 9px; text-align: center; vertical-align: middle; color: #FFFFFF; font-size: 16px; font-weight: 800; line-height: 34px;">
                                                    &#9992;
                                                </td>
                                                <td style="padding-left: 10px; vertical-align: middle;">
                                                    <span style="font-size: 20px; font-weight: 800; color: #062738; letter-spacing: -0.5px;">flyora<span style="color: #089A8D;">go</span></span>
                                                </td>
                                            </tr>
                                        </table>
                                    </td>
                                    <td align="right" valign="middle">
                                        {badge_html}
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>

                    <!-- Clean Title Block -->
                    <tr>
                        <td style="padding: 26px 32px 6px 32px;">
                            <h1 style="margin: 0; font-size: 22px; font-weight: 800; color: #062738; letter-spacing: -0.4px; line-height: 1.25;">
                                {hero_title}
                            </h1>
                            {subtitle_html}
                        </td>
                    </tr>

                    <!-- Main Body Content -->
                    <tr>
                        <td style="padding: 16px 32px 26px 32px;">
                            {body_html}
                        </td>
                    </tr>

                    <!-- Clean Minimal Footer -->
                    <tr>
                        <td style="padding: 18px 32px 24px 32px; background-color: #FAFDFC; border-top: 1px solid #EEF4F3;">
                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                                <tr>
                                    <td style="font-size: 12px; color: #64748B; line-height: 1.6;">
                                        Need help? Reply or write to <a href="mailto:{support_email}" style="color: #089A8D; text-decoration: none; font-weight: 600;">{support_email}</a>
                                    </td>
                                </tr>
                                <tr>
                                    <td style="padding-top: 8px; font-size: 11px; color: #94A3B8; line-height: 1.5;">
                                        &copy; 2026 FlyoraGo &bull;
                                        <a href="{site_url}" style="color: #64748B; text-decoration: none;">flyorago.me</a> &bull;
                                        <a href="{site_url}/privacy" style="color: #64748B; text-decoration: none;">Privacy</a> &bull;
                                        <a href="{site_url}/terms" style="color: #64748B; text-decoration: none;">Terms</a>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>

                </table>
            </td>
        </tr>
    </table>

</body>
</html>
"""
    return html


# ─── REUSABLE COMPONENTS ───────────────────────────────────────────────────

def component_otp_box(label: str, otp: str, expiry_note: str = "Expires in 10 minutes") -> str:
    return f"""
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin: 22px 0; background-color: #F4FBF9; border: 1px solid #CBE8E3; border-radius: 14px;">
        <tr>
            <td align="center" style="padding: 24px 20px;">
                <div style="font-size: 11px; font-weight: 700; color: #067A70; text-transform: uppercase; letter-spacing: 1.4px; margin-bottom: 10px;">
                    {label}
                </div>
                <div style="font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; font-size: 36px; font-weight: 800; color: #062738; letter-spacing: 10px; line-height: 1.1; padding-left: 10px;">
                    {otp}
                </div>
                <div style="margin-top: 12px; font-size: 12px; color: #526B78; font-weight: 500;">
                    {expiry_note} &bull; Single-use code
                </div>
            </td>
        </tr>
    </table>
    """


def component_alert_box(title: str, text: str, alert_type: str = "info") -> str:
    styles = {
        "danger":  {"bg": "#FEF2F2", "border": "#FECACA", "title": "#991B1B", "text": "#7F1D1D"},
        "success": {"bg": "#ECFDF5", "border": "#A7F3D0", "title": "#065F46", "text": "#064E3B"},
        "info":    {"bg": "#F8FAFC", "border": "#E2E8F0", "title": "#1E293B", "text": "#475569"},
    }
    st = styles.get(alert_type, styles["info"])

    return f"""
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: {st['bg']}; border: 1px solid {st['border']}; border-radius: 12px; margin: 18px 0 4px 0;">
        <tr>
            <td style="padding: 14px 16px;">
                <div style="font-size: 13px; font-weight: 700; color: {st['title']}; margin-bottom: 4px;">
                    {title}
                </div>
                <div style="font-size: 13px; color: {st['text']}; line-height: 1.55;">
                    {text}
                </div>
            </td>
        </tr>
    </table>
    """


def component_status_card(title: str, rows: list) -> str:
    rows_html = ""
    total = len(rows)
    for idx, row in enumerate(rows):
        label, val_html = row[0], row[1]
        border_style = "border-bottom: 1px solid #E2ECEA;" if idx < total - 1 else ""

        rows_html += f"""
        <tr>
            <td style="padding: 12px 0; font-size: 13.5px; color: #64748B; font-weight: 600; {border_style}">
                {label}
            </td>
            <td align="right" style="padding: 12px 0; font-size: 13.5px; {border_style}">
                {val_html}
            </td>
        </tr>
        """

    return f"""
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: #F8FBFA; border: 1px solid #E2ECEA; border-radius: 12px; margin: 18px 0;">
        <tr>
            <td style="padding: 16px 20px;">
                <div style="font-size: 11px; font-weight: 700; color: #089A8D; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 6px;">
                    {title}
                </div>
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                    {rows_html}
                </table>
            </td>
        </tr>
    </table>
    """


def component_primary_button(text: str, url: str) -> str:
    return f"""
    <div style="margin: 24px 0 8px 0; text-align: center;">
        <a href="{url}" target="_blank" style="display: inline-block; background-color: #089A8D; color: #FFFFFF; text-decoration: none; font-size: 14.5px; font-weight: 700; padding: 13px 28px; border-radius: 10px;">
            {text} &rarr;
        </a>
    </div>
    """


# ─── EMAIL BUILDERS ────────────────────────────────────────────────────────

def build_account_restricted_email(context: dict) -> tuple:
    ctx = sanitize_context(context)
    email_or_name = ctx.get("firstName") or ctx.get("email") or "there"
    reason = ctx.get("blockReason", "Account temporarily restricted by system administration.")

    subject = "Important: Your FlyoraGo account has been restricted"

    body = f"""
    <div style="font-size: 15px; color: #334155; line-height: 1.6; margin-bottom: 14px;">
        Hi <strong style="color: #062738;">{email_or_name}</strong>,
    </div>
    <div style="font-size: 14.5px; color: #475569; line-height: 1.65;">
        Your FlyoraGo account has been temporarily restricted as a security precaution.
    </div>

    {component_alert_box("Restriction details", f"<strong>Reason:</strong> {reason}", "danger")}

    {component_status_card("Account status", [
        ("Current Status", '<span style="background: #FEF2F2; color: #B91C1C; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px;">RESTRICTED</span>'),
        ("Access Impact", '<span style="color: #0F172A; font-weight: 600;">Login &amp; marketplace actions paused</span>')
    ])}

    <div style="font-size: 13.5px; color: #64748B; line-height: 1.6;">
        If you believe this was a mistake, please reach out to our support team to review your account.
    </div>

    {component_primary_button("Contact Support", "mailto:support@flyorago.me")}
    """

    html = get_master_layout(
        title=subject,
        badge_text="Restricted",
        badge_type="danger",
        body_html=body,
        hero_title="Account Access Restricted",
    )
    text = f"Hi {email_or_name},\nYour FlyoraGo account has been restricted.\nReason: {reason}\nContact support@flyorago.me"
    return subject, html, text


def build_account_reactivated_email(context: dict) -> tuple:
    ctx = sanitize_context(context)
    email_or_name = ctx.get("firstName") or ctx.get("email") or "there"
    site_url = getattr(settings, "SITE_URL", "https://flyorago.me")

    subject = "Your FlyoraGo account has been reactivated"

    body = f"""
    <div style="font-size: 15px; color: #334155; line-height: 1.6; margin-bottom: 14px;">
        Hi <strong style="color: #062738;">{email_or_name}</strong>,
    </div>
    <div style="font-size: 14.5px; color: #475569; line-height: 1.65;">
        Your FlyoraGo account has been reviewed and restored to active status. You can now sign in and continue using all features.
    </div>

    {component_status_card("Account status", [
        ("Current Status", '<span style="background: #ECFDF5; color: #047857; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px;">ACTIVE</span>'),
        ("Access Level", '<span style="color: #0F172A; font-weight: 600;">Full Access Restored</span>')
    ])}

    {component_primary_button("Sign In to FlyoraGo", f"{site_url}/login")}
    """

    html = get_master_layout(
        title=subject,
        badge_text="Active",
        badge_type="success",
        body_html=body,
        hero_title="Account Reactivated",
    )
    text = f"Hi {email_or_name},\nYour FlyoraGo account has been reactivated.\nSign in: {site_url}/login"
    return subject, html, text


def build_welcome_email(context: dict) -> tuple:
    ctx = sanitize_context(context)
    email_or_name = ctx.get("firstName") or ctx.get("email") or "there"
    site_url = getattr(settings, "SITE_URL", "https://flyorago.me")

    subject = "Welcome to FlyoraGo"

    body = f"""
    <div style="font-size: 15px; color: #334155; line-height: 1.6; margin-bottom: 14px;">
        Hi <strong style="color: #062738;">{email_or_name}</strong>,
    </div>
    <div style="font-size: 14.5px; color: #475569; line-height: 1.65;">
        Welcome to FlyoraGo — the trusted peer-to-peer network connecting air travelers with parcel senders worldwide.
    </div>

    {component_status_card("What you can do", [
        ("For Travelers", '<span style="color: #0F172A; font-weight: 600;">Earn on spare luggage allowance</span>'),
        ("For Senders", '<span style="color: #0F172A; font-weight: 600;">Ship safely with KYC &amp; escrow</span>')
    ])}

    {component_primary_button("Explore FlyoraGo", site_url)}
    """

    html = get_master_layout(
        title=subject,
        badge_text="Welcome",
        badge_type="info",
        body_html=body,
        hero_title="Welcome to FlyoraGo",
    )
    text = f"Hi {email_or_name},\nWelcome to FlyoraGo! Your account has been created."
    return subject, html, text


def build_verification_otp_email(context: dict) -> tuple:
    ctx = sanitize_context(context)
    email_or_name = ctx.get("firstName") or ctx.get("email") or "there"
    otp = ctx.get("otp", "000000")

    subject = f"{otp} is your FlyoraGo verification code"

    body = f"""
    <div style="font-size: 15px; color: #334155; line-height: 1.6; margin-bottom: 12px;">
        Hi <strong style="color: #062738;">{email_or_name}</strong>,
    </div>
    <div style="font-size: 14.5px; color: #475569; line-height: 1.65;">
        Thanks for signing up for FlyoraGo. Enter this 6-digit verification code in the app to confirm your email address and activate your account:
    </div>

    {component_otp_box("Verification Code", otp, "Expires in 10 minutes")}

    <div style="font-size: 13px; color: #64748B; line-height: 1.6;">
        For your security, never share this code with anyone. FlyoraGo staff will never ask you for your OTP.
    </div>

    {component_alert_box(
        "Didn't create an account?",
        "You can safely ignore this email. No account will be activated without entering this verification code.",
        "info",
    )}
    """

    html = get_master_layout(
        title=subject,
        badge_text="Email Verification",
        badge_type="info",
        body_html=body,
        hero_title="Verify your email address",
        subtitle="Confirm your email to complete your FlyoraGo registration.",
    )
    text = (
        f"Hi {email_or_name},\n\n"
        f"Your FlyoraGo verification code is: {otp}\n"
        f"This code expires in 10 minutes. Do not share it with anyone.\n\n"
        f"If you did not create a FlyoraGo account, you can safely ignore this email."
    )
    return subject, html, text


def build_password_reset_otp_email(context: dict) -> tuple:
    ctx = sanitize_context(context)
    email_or_name = ctx.get("firstName") or ctx.get("email") or "there"
    otp = ctx.get("otp", "000000")

    subject = f"{otp} is your FlyoraGo password reset code"

    body = f"""
    <div style="font-size: 15px; color: #334155; line-height: 1.6; margin-bottom: 12px;">
        Hi <strong style="color: #062738;">{email_or_name}</strong>,
    </div>
    <div style="font-size: 14.5px; color: #475569; line-height: 1.65;">
        We received a request to reset the password for your FlyoraGo account. Enter the 6-digit code below on the password reset screen to choose a new password:
    </div>

    {component_otp_box("Password Reset Code", otp, "Expires in 10 minutes")}

    <div style="font-size: 13px; color: #64748B; line-height: 1.6;">
        &bull; Never share this code with anyone, including anyone claiming to be FlyoraGo support.<br />
        &bull; This code can only be used once and expires automatically after 10 minutes.
    </div>

    {component_alert_box(
        "Didn't request a password reset?",
        "You can safely ignore this email — your password has not been changed. If you notice repeated requests, consider updating your password from Account Settings.",
        "info",
    )}
    """

    html = get_master_layout(
        title=subject,
        badge_text="Password Reset",
        badge_type="warning",
        body_html=body,
        hero_title="Reset your password",
        subtitle="Use the one-time code below to secure your FlyoraGo account.",
    )
    text = (
        f"Hi {email_or_name},\n\n"
        f"We received a request to reset your FlyoraGo password.\n"
        f"Your 6-digit reset code is: {otp} (valid for 10 minutes).\n\n"
        f"Do not share this code with anyone.\n"
        f"If you did not request a password reset, you can safely ignore this email — your password has not been changed."
    )
    return subject, html, text


def build_kyc_status_email(context: dict) -> tuple:
    ctx = sanitize_context(context)
    email_or_name = ctx.get("firstName") or ctx.get("email") or "there"
    status = ctx.get("status", "PENDING").upper()
    reason = ctx.get("rejectionReason", "")
    site_url = getattr(settings, "SITE_URL", "https://flyorago.me")

    if status == "APPROVED":
        subject = "Your FlyoraGo KYC Verification is Approved"
        body = f"""
        <div style="font-size: 15px; color: #334155;">Hi <strong style="color: #062738;">{email_or_name}</strong>,</div>
        <div style="font-size: 14.5px; color: #475569; margin-top: 10px; line-height: 1.65;">Your identity verification has been approved. You now hold a Verified Traveler badge on FlyoraGo.</div>
        {component_status_card("KYC status", [("Verification Status", '<span style="background: #ECFDF5; color: #047857; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px;">APPROVED</span>')])}
        {component_primary_button("View Profile", f"{site_url}/profile")}
        """
        b_type = "success"
    elif status == "REJECTED":
        subject = "FlyoraGo KYC Verification Update"
        body = f"""
        <div style="font-size: 15px; color: #334155;">Hi <strong style="color: #062738;">{email_or_name}</strong>,</div>
        <div style="font-size: 14.5px; color: #475569; margin-top: 10px; line-height: 1.65;">We need clearer verification documents to approve your KYC.</div>
        {component_alert_box("Review notes", f"<strong>Reason:</strong> {reason or 'Document unreadable or invalid.'}", "danger")}
        {component_status_card("KYC status", [("Verification Status", '<span style="background: #FEF2F2; color: #B91C1C; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px;">REJECTED</span>')])}
        {component_primary_button("Resubmit Documents", f"{site_url}/kyc")}
        """
        b_type = "danger"
    else:
        subject = "Your FlyoraGo KYC Documents Received"
        body = f"""
        <div style="font-size: 15px; color: #334155;">Hi <strong style="color: #062738;">{email_or_name}</strong>,</div>
        <div style="font-size: 14.5px; color: #475569; margin-top: 10px; line-height: 1.65;">We have received your verification documents and are currently reviewing them.</div>
        {component_status_card("KYC status", [("Verification Status", '<span style="background: #F0FDFA; color: #0F766E; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px;">UNDER REVIEW</span>')])}
        """
        b_type = "info"

    html = get_master_layout(
        title=subject,
        badge_text=f"KYC {status}",
        badge_type=b_type,
        body_html=body,
        hero_title="KYC Verification Update",
    )
    text = f"Hi {email_or_name},\nYour KYC status is: {status}"
    return subject, html, text


def build_generic_event_email(
    title: str,
    recipient_name: str,
    message: str,
    details: list = None,
    cta_text: str = None,
    cta_url: str = None,
    badge: str = "NOTICE",
    badge_type: str = "info",
) -> tuple:
    t_s = sanitize_value(title)
    n_s = sanitize_value(recipient_name)
    m_s = sanitize_value(message)

    status_rows = []
    if details:
        for d in details:
            if isinstance(d, (list, tuple)):
                status_rows.append((d[0], f'<span style="color: #0F172A; font-weight: 600;">{d[1]}</span>'))
            elif isinstance(d, dict):
                status_rows.append((d.get("label", ""), f'<span style="color: #0F172A; font-weight: 600;">{d.get("value", "")}</span>'))

    card_html = component_status_card("Details", status_rows) if status_rows else ""
    btn_html = component_primary_button(cta_text or "Open FlyoraGo", cta_url or "https://flyorago.me") if (cta_text and cta_url) else ""

    body = f"""
    <div style="font-size: 15px; color: #334155; line-height: 1.6; margin-bottom: 12px;">
        Hi <strong style="color: #062738;">{n_s}</strong>,
    </div>
    <div style="font-size: 14.5px; color: #475569; line-height: 1.65; margin-bottom: 16px;">
        {m_s}
    </div>
    {card_html}
    {btn_html}
    """
    html = get_master_layout(
        title=t_s,
        badge_text=badge,
        badge_type=badge_type,
        body_html=body,
        hero_title=t_s,
    )
    text = f"Hi {n_s},\n{m_s}"
    return t_s, html, text
