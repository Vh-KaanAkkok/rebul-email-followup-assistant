"""E-posta analiz çıktısı için tek tip Pydantic sözleşmesi.

Hem Azure OpenAI GPT-5.4 çıktısı hem çevrimdışı test yedeği bu kesin şemayı döner;
böylece alan adı uyuşmazlığı veya eksik bayrak hatası yapısal olarak önlenir.
"""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, StrictInt


class ExplicitDeadlineComponents(BaseModel):
    year: StrictInt
    month: StrictInt
    day: StrictInt
    hour: StrictInt
    minute: StrictInt
    source_phrase: str = Field(min_length=1)


class TopicAnalysis(BaseModel):
    matched_case_id: str | None = None
    matched_action_id: str | None = None
    link_reason: str = "Yeni İş Vakası"
    account_key: str = "internal"
    account_display: str = "İç Operasyon"
    counterparty_type: Literal["EXTERNAL_CUSTOMER", "EXTERNAL_VENDOR", "INTERNAL"] = "INTERNAL"
    case_title: str = "Yeni E-posta Takibi"
    codes: list[str] = Field(default_factory=list)
    action_description: str = ""
    action_type: Literal[
        "CUSTOMER_REQUEST",
        "DATA_REQUEST",
        "INTERNAL_FOLLOWUP",
        "APPROVAL",
        "COMMITMENT",
        "GENERAL",
    ] = "GENERAL"
    ball_in_court: Literal["ME", "INTERNAL", "EXTERNAL"] = "ME"
    waiting_on: str = ""
    urgency: Literal["CRITICAL", "HIGH", "NORMAL", "LOW"] = "NORMAL"
    explicit_deadline: ExplicitDeadlineComponents | None = None
    explicit_deadline_iso: str | None = Field(default=None, exclude=True)
    requires_action: bool = True
    is_info_risk: bool = False
    is_interim_reply: bool = False
    closes_action: bool = False
    dissatisfaction: bool = False
    high_volume_or_quality: bool = False
    is_data_request: bool = False
    is_risk_delay: bool = False
    is_vip: bool = False
    source_quote: str = ""


class CounterpartyNoteProposal(BaseModel):
    category: Literal["SENSITIVITY", "POSITIVE_APPROACH", "KEY_FACT"] = "SENSITIVITY"
    insight_text: str
    source_quote: str = ""


class MailAnalysisResult(BaseModel):
    analyzed_by: str = "azure-gpt-5.4"
    is_ooo: bool = False
    ooo_delegate: str | None = None
    is_newsletter: bool = False
    topics: list[TopicAnalysis] = Field(default_factory=list)
    counterparty_note: CounterpartyNoteProposal | None = None
