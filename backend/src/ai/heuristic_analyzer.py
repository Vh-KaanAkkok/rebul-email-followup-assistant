"""Çevrimdışı / test amaçlı deterministik analiz yedeği.

YALNIZCA `LLM_PROVIDER=heuristic` seçiliyken veya Azure GPT-5.4 yapılandırılmamış /
erişilemez durumdayken devreye girer. Üretim ve canlı Azure ortamında birincil analiz
tamamen `MailAnalyzer` içindeki Azure GPT-5.4 tarafından yapılır.

Not: Burada sabit marka adı listesi (Zara, M&S vb.) TUTULMAZ; kurum eşlemesi yalnızca
kullanıcının profilindeki `vip_accounts`, mevcut Vakalar ve e-posta domain'inden yapılır.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from src.core.config import settings
from src.core.textfold import tr_fold
from src.core.time_utils import normalize_datetime, parse_iso
from src.domain.analysis_models import (
    CounterpartyNoteProposal,
    ExplicitDeadlineComponents,
    MailAnalysisResult,
    TopicAnalysis,
)

_CODE_RE = re.compile(r"\b(?:PO|SO|SKU|REF|LOT|ORD|FRM)[-\s#]?[A-Z0-9]{3,12}\b", re.IGNORECASE)
_QTY_RE = re.compile(r"\b(\d{1,3}(?:[.,]\d{3})+|\d{4,})\s*(?:adet|pcs|units|koli|eur|usd|€|\$|tl|try)\b", re.IGNORECASE)
_QUALITY_RE = re.compile(
    r"(özel\s+kalite|ozel\s+kalite|reg[üu]lasyon|ifra|msds|cps?r|s[ıi]zd[ıi]rmazl[ıi]k|leakage|quality\s+spec|special\s+quality)",
    re.IGNORECASE,
)
_DISSATISFACTION_RE = re.compile(
    r"(kabul\s+edilemez|iptal\s+edece|memnun\s+de[ğg]il|[şs]ikayet|3\.\s*kez|ucuncu\s+kez|üçüncü\s+kez"
    r"|hala\s+d[öo]n[üu][şs]\s+alamad|[üu]st\s+y[öo]netime|hayal\s+k[ıi]r[ıi]kl[ıi][ğg][ıi]"
    r"|unacceptable|disappointed|escalat|still\s+waiting|third\s+time|cancel\s+the\s+order|no\s+response\s+yet|frustrat)",
    re.IGNORECASE,
)
_DATA_REQUEST_RE = re.compile(
    r"(maliyet\s+dosyas|maliyet\s+tablo|cost\s+sheet|cost\s+breakdown|sipari[şs]\s+adet|order\s+quantit"
    r"|fiyat\s+g[üu]ncelleme|sistem\s+entegrasyon|veri\s+talebi|bug[üu]n\s+(?:i[çc]inde|payla[şs]|iletebilir)|same\s+day|today\s+eod)",
    re.IGNORECASE,
)
_INTERIM_REPLY_RE = re.compile(
    r"(mailini\s+ald[ıi]m|mailinizi\s+ald[ıi]m|ald[ıi]k[,\s]+bak[ıi]yoruz|inceliyoruz|inceliyorum"
    r"|kontrol\s+ediyoruz|haber\s+verece[ğg]im|d[öo]n[üu][şs]\s+yapaca[ğg][ıi]m|received.*looking\s+into"
    r"|will\s+get\s+back|checking\s+with\s+the\s+team|not\s+ald[ıi]m)",
    re.IGNORECASE,
)
_CLOSURE_RE = re.compile(
    r"(onayland[ıi]|tamamland[ıi]|teslim\s+al[ıi]nd[ıi]|kargoland[ıi]|g[öo]nderildi|payla[şs][ıi]yorum\s+ekte"
    r"|maliyet\s+onay[ıi]\s+tamam|approved|completed|delivered|dispatched|signed\s+off|te[şs]ekk[üu]rler[,\s]+teslim)",
    re.IGNORECASE,
)
_COMMITMENT_RE = re.compile(
    r"(payla[şs]aca[ğg][ıi]m|iletece[ğg]im|iletiyorum|g[öo]nderece[ğg]im|kargoluyoruz|d[öo]nece[ğg]im"
    r"|will\s+send|will\s+share|will\s+deliver|by\s+(?:tomorrow|friday|wednesday|thursday|monday|tuesday))",
    re.IGNORECASE,
)
_POSITIVE_REACTION_RE = re.compile(
    r"(harika\s+oldu|[çc]ok\s+te[şs]ekk[üu]r|memnun\s+kald[ıi]k|m[üu]kemmel\s+destek|h[ıi]zl[ıi]\s+d[öo]n[üu][şs]\s+i[çc]in\s+te[şs]ekk[üu]r"
    r"|really\s+appreciate|thank\s+you\s+for\s+the\s+clear\s+timeline|great\s+job|very\s+happy\s+with)",
    re.IGNORECASE,
)
_VENDOR_HINT_RE = re.compile(
    r"(ambalaj|packaging|tedarik|supplier|lojistik|logistics|nakliye|freight|kargo|cam\s+[şs]i[şs]e|esans\s+tedarik)",
    re.IGNORECASE,
)
_RISK_DELAY_RE = re.compile(
    r"(gecikme|gecikecek|ar[ıi]za|fire|termin\s+kay|yeti[şs]meyecek|bloke|eksik\s+malzeme|delay|shortage|breakdown|line\s+stop)",
    re.IGNORECASE,
)
_NUMBERED_ITEM_RE = re.compile(r"(?:^|\n|\s)(?:\(?([1-5])\)|([1-5])\.)\s+(.+?)(?=(?:\s+(?:\(?[2-5]\)|[2-5]\.)\s+)|\Z)", re.DOTALL)
_WEEKDAY_MAP = {
    "pazartesi": 0, "monday": 0,
    "sali": 1, "salı": 1, "tuesday": 1,
    "carsamba": 2, "çarşamba": 2, "wednesday": 2,
    "persembe": 3, "perşembe": 3, "thursday": 3,
    "cuma": 4, "friday": 4,
}


def extract_codes(text: str) -> list[str]:
    return sorted({re.sub(r"\s+", "-", m.group(0).upper()) for m in _CODE_RE.finditer(text or "")})


def extract_explicit_deadline(text: str, base_dt: datetime) -> datetime | None:
    fold = tr_fold(text)
    local_tz = ZoneInfo(settings.TIMEZONE)
    base_dt = normalize_datetime(base_dt).astimezone(local_tz)
    hour, minute = 17, 0
    m_time = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if m_time:
        hour, minute = int(m_time.group(1)), int(m_time.group(2))
    elif "oglene" in fold or "noon" in fold:
        hour, minute = 12, 0

    m_iso = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", text)
    if m_iso:
        try:
            local_dt = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)), hour, minute, tzinfo=local_tz)
            return local_dt.astimezone(UTC)
        except ValueError:
            pass
    m_tr = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b", text)
    if m_tr:
        try:
            local_dt = datetime(int(m_tr.group(3)), int(m_tr.group(2)), int(m_tr.group(1)), hour, minute, tzinfo=local_tz)
            return local_dt.astimezone(UTC)
        except ValueError:
            pass

    if "bugun" in fold or "today" in fold or "ayni gun" in fold:
        target = base_dt.replace(hour=max(hour, min(base_dt.hour + 2, 18)), minute=minute, second=0, microsecond=0)
        target = target if target > base_dt else base_dt + timedelta(hours=4)
        return target.astimezone(UTC)
    if "yarin" in fold or "tomorrow" in fold:
        target = (base_dt + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return target.astimezone(UTC)

    for word, wd in _WEEKDAY_MAP.items():
        if re.search(rf"\b{word}\b", fold):
            days_ahead = (wd - base_dt.weekday()) % 7
            if days_ahead == 0 and hour <= base_dt.hour:
                days_ahead = 7
            target = (base_dt + timedelta(days=days_ahead)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            return target.astimezone(UTC)
    return None


def resolve_explicit_deadline(
    deadline: ExplicitDeadlineComponents,
    *,
    sent_at: str,
    timezone_name: str,
    source_text: str,
) -> datetime:
    """Validate LLM date components and convert the local deadline to UTC."""
    local_timezone = ZoneInfo(timezone_name)
    sent_at_utc = parse_iso(sent_at)
    normalized_phrase = re.sub(r"\s+", " ", tr_fold(deadline.source_phrase)).strip()
    normalized_source = re.sub(r"\s+", " ", tr_fold(source_text))
    if not normalized_phrase or normalized_phrase not in normalized_source:
        raise ValueError("The source_phrase does not appear in the email text.")

    local_naive = datetime(
        deadline.year,
        deadline.month,
        deadline.day,
        deadline.hour,
        deadline.minute,
    )
    local_deadline = local_naive.replace(tzinfo=local_timezone)
    deadline_utc = local_deadline.astimezone(UTC)

    if deadline_utc.astimezone(local_timezone).replace(tzinfo=None) != local_naive:
        raise ValueError("The local deadline falls in a nonexistent clock-time interval.")
    if deadline_utc <= sent_at_utc:
        raise ValueError("The deadline is not later than the email's sent_at time.")

    source_phrase = tr_fold(deadline.source_phrase)
    for weekday_name, weekday_number in _WEEKDAY_MAP.items():
        if re.search(rf"\b{re.escape(weekday_name)}\b", source_phrase):
            if local_naive.weekday() != weekday_number:
                raise ValueError("The date does not match the weekday in source_phrase.")
            break

    return deadline_utc


def _first_sentence(text: str, pattern: re.Pattern | None = None) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", text or "") if s.strip()]
    if pattern:
        for s in sentences:
            if pattern.search(s):
                return s[:280]
    return (sentences[0] if sentences else (text or ""))[:280]


def _detect_account_from_user_context(
    text: str,
    vip_accounts: list[str],
    existing_cases: list[dict[str, Any]],
) -> tuple[str, str] | None:
    """Yalnızca kullanıcının profilindeki VIP listesi ve mevcut Vakalar üzerinden eşler (hard-coded marka yok)."""
    fold = tr_fold(text)
    candidates: list[tuple[str, str, str]] = []
    for v in vip_accounts:
        vf = tr_fold(v).strip()
        if len(vf) >= 3:
            key = re.sub(r"[^a-z0-9]+", "_", vf).strip("_")
            candidates.append((vf, key, v))
            # "Marks & Spencer" -> "marks" veya baş harfler gibi kısaltma yok; doğrudan kullanıcı profil adı
            if "&" in vf:
                candidates.append((vf.replace(" & ", " and "), key, v))
    for c in existing_cases:
        if c["account_key"] and c["account_key"] != "internal":
            candidates.append((tr_fold(c["account_display"]), c["account_key"], c["account_display"]))
            candidates.append((c["account_key"].replace("_", " "), c["account_key"], c["account_display"]))

    for needle, key, disp in sorted(candidates, key=lambda item: len(item[0]), reverse=True):
        if len(needle) >= 3 and needle in fold:
            return key, disp
    return None


def _match_case_fallback(
    *,
    msg: dict[str, Any],
    acc_key: str,
    codes: list[str],
    seg_text: str,
    all_cases: list[dict[str, Any]],
    conversation_case_ids: list[str],
    is_multi_topic: bool,
) -> tuple[str | None, str]:
    if codes:
        code_set = set(codes)
        for c in all_cases:
            hit = code_set & set(c["extracted_codes"])
            if hit:
                return c["id"], f"Sipariş/ürün kodu eşleşmesi ({', '.join(sorted(hit))})"
    if not is_multi_topic and conversation_case_ids:
        return conversation_case_ids[0], "Outlook yazışma zinciri (conversationId)"

    stop = {"mail", "rica", "tesekkur", "merhaba", "selam", "ekte", "konu", "bilgi", "please", "thanks", "hello", "attached", "urgent"}
    seg_tokens = {w for w in re.findall(r"[a-z0-9]{4,}", tr_fold(seg_text)) if w not in stop}
    best_id: str | None = None
    best_overlap = 0
    for c in all_cases:
        if acc_key == "internal" or c["account_key"] != acc_key:
            continue
        if codes and c["extracted_codes"] and not (set(codes) & set(c["extracted_codes"])):
            continue
        c_tokens = {w for w in re.findall(r"[a-z0-9]{4,}", tr_fold(f"{c['title']} {c['summary']}")) if len(w) >= 4}
        overlap = len(seg_tokens & c_tokens)
        if overlap >= 2 and overlap > best_overlap:
            best_overlap = overlap
            best_id = c["id"]
    if best_id:
        return best_id, "Muhatap ve konu bağlam eşleşmesi"
    return None, "Yeni İş Vakası"


def heuristic_analyze_email(
    *,
    profile: dict[str, Any],
    msg: dict[str, Any],
    combined_text: str,
    all_cases: list[dict[str, Any]],
    conversation_case_ids: list[str],
) -> MailAnalysisResult:
    """Azure GPT-5.4 yapılandırılmadığında çalışan deterministik yedek çözümleyici."""
    sent_dt = parse_iso(msg["sent_at"])
    user_first = tr_fold(profile["user_email"].split("@")[0].split(".")[0])

    raw_segments = [m.group(3).strip() for m in _NUMBERED_ITEM_RE.finditer(msg["body_clean"]) if len(m.group(3).strip()) >= 12]
    if len(raw_segments) < 2:
        raw_segments = [combined_text]

    topics: list[TopicAnalysis] = []
    for idx, seg in enumerate(raw_segments):
        full_seg = f"{msg['subject']}\n{combined_text}" if len(raw_segments) == 1 else (f"{msg['subject']}\n{seg}" if idx == 0 else seg)
        codes = extract_codes(full_seg)
        mentioned = _detect_account_from_user_context(full_seg, profile["vip_accounts"], all_cases)

        if mentioned:
            acc_key, acc_display = mentioned
            cp_type = "EXTERNAL_VENDOR" if (_VENDOR_HINT_RE.search(full_seg) and msg["counterparty_type"] == "EXTERNAL_VENDOR") else "EXTERNAL_CUSTOMER"
        elif msg["account_key"] and msg["account_key"] != "internal":
            acc_key = msg["account_key"]
            acc_display = acc_key.replace("_", " ").title()
            cp_type = msg["counterparty_type"]
        else:
            acc_key = "internal"
            acc_display = "İç Operasyon"
            cp_type = "INTERNAL"

        matched_case_id, link_reason = _match_case_fallback(
            msg=msg,
            acc_key=acc_key,
            codes=codes,
            seg_text=full_seg,
            all_cases=all_cases,
            conversation_case_ids=conversation_case_ids,
            is_multi_topic=(len(raw_segments) >= 2),
        )

        dissatisfaction = bool(_DISSATISFACTION_RE.search(seg))
        high_vol_or_qual = bool(_QTY_RE.search(full_seg) or _QUALITY_RE.search(full_seg))
        is_data_req = bool(_DATA_REQUEST_RE.search(full_seg))
        is_interim = bool(_INTERIM_REPLY_RE.search(seg)) and not bool(_CLOSURE_RE.search(seg))
        closes_action = bool(_CLOSURE_RE.search(seg)) and not is_interim and not dissatisfaction
        is_risk_delay = bool(_RISK_DELAY_RE.search(seg))
        explicit_dl = extract_explicit_deadline(seg, sent_dt)

        direct_mention = bool(user_first and len(user_first) >= 3 and (f"@{user_first}" in tr_fold(seg) or (user_first in tr_fold(seg) and "?" in seg)))
        if msg["recipient_role"] == "CC" and not direct_mention:
            requires_action = False
            is_info_risk = dissatisfaction or is_risk_delay
        else:
            requires_action = not closes_action
            is_info_risk = False

        if msg["direction"] == "OUTBOUND":
            if _COMMITMENT_RE.search(seg) and not ("?" in seg or "bekliyoruz" in tr_fold(seg) or "rica" in tr_fold(seg)):
                ball, action_type, waiting_on = "ME", "COMMITMENT", profile["user_email"]
            else:
                ball = "INTERNAL" if msg["counterparty_type"] == "INTERNAL" else "EXTERNAL"
                action_type = "INTERNAL_FOLLOWUP" if ball == "INTERNAL" else "CUSTOMER_REQUEST"
                waiting_on = ", ".join(msg["to_recipients"][:2])
        else:
            ball = "ME"
            action_type = "DATA_REQUEST" if is_data_req else ("INTERNAL_FOLLOWUP" if msg["counterparty_type"] == "INTERNAL" else "CUSTOMER_REQUEST")
            waiting_on = msg["sender"]

        quote = _first_sentence(
            seg,
            _DISSATISFACTION_RE if dissatisfaction else (_RISK_DELAY_RE if is_risk_delay else (_DATA_REQUEST_RE if is_data_req else None)),
        )
        title_code = f" {codes[0]}" if codes else ""
        if len(raw_segments) >= 2:
            case_title = f"{acc_display}{title_code} — {seg.split(chr(10))[0][:70]}"
        else:
            clean_subj = re.sub(r"^(?:re|fw|fwd|ynt|yan[ıi]t)\s*:\s*", "", msg["subject"], flags=re.IGNORECASE).strip()
            case_title = f"{acc_display}{title_code} — {clean_subj}" if acc_display.lower() not in clean_subj.lower() else clean_subj

        topics.append(
            TopicAnalysis(
                matched_case_id=matched_case_id,
                link_reason=link_reason,
                account_key=acc_key,
                account_display=acc_display,
                counterparty_type=cp_type,  # type: ignore[arg-type]
                case_title=case_title[:120],
                codes=codes,
                action_description=seg.split("\n")[0][:180] if len(raw_segments) >= 2 else f"{msg['subject'][:140]} — {quote[:120]}",
                action_type=action_type,  # type: ignore[arg-type]
                ball_in_court=ball,  # type: ignore[arg-type]
                waiting_on=waiting_on,
                urgency="CRITICAL" if dissatisfaction else ("HIGH" if (is_data_req or high_vol_or_qual or is_risk_delay) else "NORMAL"),
                explicit_deadline_iso=explicit_dl.isoformat() if explicit_dl else None,
                requires_action=requires_action,
                is_info_risk=is_info_risk,
                is_interim_reply=is_interim,
                closes_action=closes_action,
                dissatisfaction=dissatisfaction,
                high_volume_or_quality=high_vol_or_qual,
                is_data_request=is_data_req,
                is_risk_delay=is_risk_delay,
                source_quote=quote,
            )
        )

    note: CounterpartyNoteProposal | None = None
    if msg["direction"] == "INBOUND" and msg["counterparty_type"] != "INTERNAL":
        if _DISSATISFACTION_RE.search(msg["body_clean"]):
            q = _first_sentence(msg["body_clean"], _DISSATISFACTION_RE)
            insight = (
                "Net tarih veya zamanında dönüş verilmediğinde hassasiyet gösteriyor; yanıtlarda kesin saat/tarih paylaşılması önerilir."
                if any(k in tr_fold(msg["body_clean"]) for k in ("tarih", "date", "timeline", "donus", "response", "waiting", "3. kez"))
                else f"Gecikme/kalite konusunda yüksek hassasiyet bildirdi: \"{q[:140]}\""
            )
            note = CounterpartyNoteProposal(category="SENSITIVITY", insight_text=insight, source_quote=q)
        elif _POSITIVE_REACTION_RE.search(msg["body_clean"]):
            q = _first_sentence(msg["body_clean"], _POSITIVE_REACTION_RE)
            note = CounterpartyNoteProposal(
                category="POSITIVE_APPROACH",
                insight_text=f"Net tarihli/proaktif çözüm paylaşımına çok olumlu dönüş verdi: \"{q[:140]}\"",
                source_quote=q,
            )

    return MailAnalysisResult(analyzed_by="heuristic-fallback", topics=topics, counterparty_note=note)
