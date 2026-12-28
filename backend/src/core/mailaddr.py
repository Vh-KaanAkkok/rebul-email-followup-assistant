"""E-posta adresi ve domain ayrıştırıcı — Trupt_kopya'dan uyarlandı."""
from __future__ import annotations

import re

_ANGLE_RE = re.compile(r"<([^<>]+)>")
_GENERIC_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "hotmail.com.tr",
    "yahoo.com", "yahoo.com.tr", "icloud.com", "live.com", "yandex.com", "yandex.com.tr",
    "mail.ru", "windowslive.com", "msn.com",
})


def extract_email(addr: str | None) -> str:
    if not addr:
        return ""
    m = _ANGLE_RE.search(addr)
    candidate = (m.group(1) if m else addr).strip().strip("<>").strip()
    if "@" not in candidate:
        return ""
    candidate = re.split(r"[\s,;]", candidate)[0].strip().strip(">.").lower()
    return candidate if "@" in candidate else ""


def email_domain(addr: str | None) -> str:
    email = extract_email(addr)
    if not email:
        return ""
    return email.rsplit("@", 1)[-1].lower()


def domain_matches(domain: str, allowed: set[str]) -> bool:
    if not domain:
        return False
    return any(domain == d or domain.endswith("." + d) for d in allowed if d)


def is_generic_domain(domain: str) -> bool:
    return domain.lower() in _GENERIC_DOMAINS


def account_key_from_domain(domain: str) -> str:
    """Kurumsal domain'den normalize hesap anahtarı üretir (örn. zara.com -> zara)."""
    if not domain or is_generic_domain(domain):
        return ""
    parts = domain.lower().split(".")
    if len(parts) >= 3 and parts[-2] in {"com", "co", "org", "net", "gov"}:
        return parts[-3]
    if len(parts) >= 2:
        return parts[-2]
    return parts[0]
