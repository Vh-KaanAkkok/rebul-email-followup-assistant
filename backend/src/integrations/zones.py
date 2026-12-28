"""E-posta temizleme, alıntı/imza ayrıştırma, OOO/bülten ve harici bulut linki tespiti.

Trupt_kopya'daki `zones.py` ve `reply.py::_strip_quoted_thread` mantığını temel alır.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_QUOTE_HEADER_LABELS = (
    r"From", r"Gönderen", r"Gonderen", r"Kimden",
    r"Sent", r"Tarih", r"Date",
    r"To", r"Kime", r"Cc", r"Bilgi",
    r"Subject", r"Konu",
)
_QUOTE_HEADER_RE = re.compile(
    r"^[ \t>]*(?:" + "|".join(_QUOTE_HEADER_LABELS) + r")[ \t]*:",
    re.IGNORECASE | re.MULTILINE,
)
_QUOTE_SEPARATOR_RE = re.compile(
    r"^[ \t>]*(?:-{2,}\s*(?:Original Message|Özgün İleti|Orijinal İleti|Forwarded message)\s*-{2,}"
    r"|_{5,}"
    r"|On .{1,120} wrote\s*:)",
    re.IGNORECASE | re.MULTILINE,
)
_DISCLAIMER_RE = re.compile(
    r"(bu\s+(?:e[-\s]?posta|elektronik\s+posta|mesaj|ileti)\b.{0,80}?(?:gizli|mahrem|yaln[ıi]zca|sadece|yasal)"
    r"|gizlilik\s+(?:bildirimi|uyar[ıi]s[ıi]|notu)|yasal\s+uyar[ıi]"
    r"|this\s+(?:e[-\s]?mail|message)\b.{0,80}?confidential|disclaimer\b)",
    re.IGNORECASE,
)
_SIG_SEP_RE = re.compile(r"^[ \t]*-{2,}[ \t]*$")
_CLOSING_RE = re.compile(
    r"^[ \t]*(sayg[ıi]lar[ıi]m[ıi]zla|sayg[ıi]lar[ıi]mla|iyi\s+(?:çal[ıi][şs]malar|günler|ak[şs]amlar)"
    r"|best\s+regards|kind\s+regards|warm\s+regards|regards|sincerely)[ \t]*[,.]?[ \t]*$",
    re.IGNORECASE,
)
_OOO_RE = re.compile(
    r"(out\s+of\s+(?:the\s+)?office|automatic\s+reply|auto-?reply|otomatik\s+yan[ıi]t"
    r"|ofis\s+d[ıi][şs][ıi]nday[ıi]m|izindeyim|y[ıi]ll[ıi]k\s+izinde|currently\s+on\s+(?:annual\s+)?leave)",
    re.IGNORECASE,
)
_NEWSLETTER_RE = re.compile(
    r"(unsubscribe|abonelikten\s+[çc][ıi]k|e-?b[üu]lten|newsletter|no-?reply@|noreply@|donotreply@"
    r"|view\s+in\s+browser|taray[ıi]c[ıi]da\s+g[öo]r[üu]nt[üu]le)",
    re.IGNORECASE,
)
_CLOUD_LINK_RE = re.compile(
    r"https?://[^\s<>\"']*(?:sharepoint\.com|onedrive\.live\.com|1drv\.ms|drive\.google\.com|dropbox\.com)[^\s<>\"']*",
    re.IGNORECASE,
)
_DELEGATE_RE = re.compile(
    r"(?:acil\s+durumlarda|yerime|vekil|in\s+my\s+absence|please\s+contact)\s+([^\n.,;]{3,60})",
    re.IGNORECASE,
)


@dataclass(slots=True)
class CleanedEmail:
    body_clean: str
    signature_text: str
    quoted_text: str
    is_ooo: bool
    ooo_delegate: str | None
    is_newsletter: bool
    external_links: list[str]


def strip_quoted_thread(body: str | None) -> tuple[str, str]:
    """Reply/forward zincirindeki eski mesajları yeni içerikten ayırır (UC-10)."""
    if not body:
        return "", ""
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    cut_at = len(text)

    m = _QUOTE_SEPARATOR_RE.search(text)
    if m and m.start() > 20:
        cut_at = min(cut_at, m.start())

    lines = text.split("\n")
    offsets: list[int] = []
    pos = 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln) + 1

    for i, ln in enumerate(lines):
        if offsets[i] <= 20:
            continue
        if not _QUOTE_HEADER_RE.match(ln):
            continue
        labels = set()
        for j in range(i, min(i + 6, len(lines))):
            jm = _QUOTE_HEADER_RE.match(lines[j])
            if jm:
                labels.add(jm.group(0).strip(" \t>:").lower())
        if len(labels) >= 2:
            cut_at = min(cut_at, offsets[i])
            break

    # '>' ile başlayan art arda alıntı satırları
    for i, ln in enumerate(lines):
        if offsets[i] > 20 and ln.lstrip().startswith(">"):
            if i + 1 < len(lines) and lines[i + 1].lstrip().startswith(">"):
                cut_at = min(cut_at, offsets[i])
                break

    return text[:cut_at].strip(), text[cut_at:].strip()


def clean_email_body(subject: str, body: str, sender: str = "") -> CleanedEmail:
    fresh, quoted = strip_quoted_thread(body)
    lines = fresh.split("\n")

    # Yasal uyarıyı kes
    disc_idx = len(lines)
    for i, ln in enumerate(lines):
        if _DISCLAIMER_RE.search(ln):
            disc_idx = i
            break
    lines = lines[:disc_idx]

    # İmza ayrımı (son 14 satır içinde -- veya kapanış selamı)
    sig_idx: int | None = None
    start_scan = max(1, len(lines) - 14)
    for i in range(start_scan, len(lines)):
        if _SIG_SEP_RE.match(lines[i]) or _CLOSING_RE.match(lines[i]):
            sig_idx = i
            break

    if sig_idx is not None:
        main_body = "\n".join(lines[:sig_idx]).strip()
        sig_text = "\n".join(lines[sig_idx:]).strip()
    else:
        main_body = "\n".join(lines).strip()
        sig_text = ""

    # Eğer kapanış selamından önce hiç içerik kalmadıysa tamamını koru
    if not main_body:
        main_body = fresh.strip()
        sig_text = ""

    check_text = f"{subject}\n{main_body}"
    is_ooo = bool(_OOO_RE.search(check_text))
    ooo_delegate = None
    if is_ooo:
        dm = _DELEGATE_RE.search(main_body)
        if dm:
            ooo_delegate = dm.group(1).strip()

    is_newsletter = (not is_ooo) and bool(_NEWSLETTER_RE.search(f"{sender}\n{fresh}"))
    external_links = sorted(set(_CLOUD_LINK_RE.findall(fresh)))

    return CleanedEmail(
        body_clean=main_body,
        signature_text=sig_text,
        quoted_text=quoted,
        is_ooo=is_ooo,
        ooo_delegate=ooo_delegate,
        is_newsletter=is_newsletter,
        external_links=external_links,
    )
