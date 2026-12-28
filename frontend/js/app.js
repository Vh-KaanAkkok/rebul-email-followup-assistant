/* Rebul Mail Asistanı — Sade, Tek Odaklı Mobil Uyumlu Arayüz */
const API = "/api/v1";
let token = localStorage.getItem("rebul_token") || "";
let currentUser = null;
let currentAsOf = "2026-12-26T12:00:00+00:00";
let currentPeriod = "MORNING";
let caseFilter = "ACTIVE";
let isReplayMode = false;
let lastData = null;
let activeCaseDetail = null;
let activeCaseTab = "overview";

const $ = (id) => document.getElementById(id);

function escHtml(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3000);
}

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${API}${path}`, { ...opts, headers });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(err.detail || "İstek başarısız");
  }
  return resp.json();
}

function fmtShortDate(iso) {
  if (!iso) return "";
  return iso.slice(0, 16).replace("T", " ");
}

async function login(email, password) {
  const data = await api("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
  token = data.access_token;
  currentUser = data.user;
  localStorage.setItem("rebul_token", token);
  enterApp();
}

function enterApp() {
  $("loginView").classList.add("hidden");
  $("appShell").classList.remove("hidden");
  $("userLabel").textContent = currentUser.full_name;
  isReplayMode = false;
  $("replayBanner").classList.add("hidden");
  loadDashboard();
}

async function loadDashboard() {
  const data = await api(`/dashboard?as_of=${encodeURIComponent(currentAsOf)}&period=${currentPeriod}`);
  lastData = data;
  const cpSel = $("checkpointSelect");
  if (!cpSel.options.length && data.checkpoints) {
    cpSel.innerHTML = data.checkpoints
      .map((c) => `<option value="${escHtml(c.id)}">${escHtml(c.label)}</option>`)
      .join("");
    cpSel.value = "cp_current";
  }
  renderAll(data.blocks, data.cases);
}

function renderAll(blocks, cases) {
  const urgent = blocks.urgent_risks || [];
  const waiting = blocks.waiting_on_others || [];
  const mine = (blocks.daily_briefing && blocks.daily_briefing.expected_from_me) || [];
  const tmr = blocks.tomorrow_priorities || [];
  const aging = blocks.aging_forgotten || [];
  const done = blocks.completed_today || [];

  // Bugün başlığı — tek sakin cümle
  const firstName = (currentUser?.full_name || "").split(" ")[0];
  $("todayGreeting").textContent = firstName ? `Merhaba ${firstName}` : "Bugün";
  $("todaySubline").textContent = `${urgent.length} öncelikli konu · ${waiting.length} yanıt beklenen · ${mine.length} sizden beklenen`;

  // 1) Öncelikli & Acil (sadece tek satır başlık + kısa neden, tıklayınca detay)
  $("cntUrgent").textContent = urgent.length;
  $("listUrgent").innerHTML = urgent.length
    ? urgent.map((u) => `
      <div class="row" data-open-case="${escHtml(u.case_id)}">
        <div class="row-main">
          <div class="row-top">
            <span class="dot dot-crit"></span>
            <span class="row-title">${escHtml(u.title)}</span>
          </div>
          <div class="row-sub">${escHtml(u.reason)}</div>
        </div>
        <div class="row-action">
          ${u.source_message_id ? `<button class="btn btn-sm btn-subtle" data-open-mail="${escHtml(u.source_message_id)}" data-quote="${escHtml(u.source_quote || "")}">Kaynak</button>` : ""}
        </div>
      </div>`).join("")
    : `<div class="empty">Şu an acil bir konu yok.</div>`;

  // 2) Yanıt Beklenenler (sessizlik vs işlemde tek sade etiket + tek ✓ kapatma)
  $("cntWaiting").textContent = waiting.length;
  $("listWaiting").innerHTML = waiting.length
    ? waiting.map((w) => `
      <div class="row" data-open-case="${escHtml(w.case_id)}">
        <div class="row-main">
          <div class="row-top">
            <span class="dot ${w.state === "ACKNOWLEDGED_IN_PROGRESS" ? "dot-info" : "dot-warn"}"></span>
            <span class="row-title">${escHtml(w.case_title)}</span>
          </div>
          <div class="row-meta">
            <span>${escHtml(w.waiting_on || w.ball_in_court)}</span>
            <span class="tag ${w.state === "ACKNOWLEDGED_IN_PROGRESS" ? "tag-info" : "tag-warn"}">${escHtml(w.silence_label || w.state)}</span>
            <span>Hedef: ${escHtml(fmtShortDate(w.deadline_at))}</span>
          </div>
        </div>
        <div class="row-action">
          <button class="btn btn-sm btn-subtle" title="Halloldu / Kapat" data-close-action="${escHtml(w.action_id)}">✓</button>
        </div>
      </div>`).join("")
    : `<div class="empty">Karşı taraftan yanıt beklenen iş yok.</div>`;

  // 3) Sizden Beklenenler
  $("cntMine").textContent = mine.length;
  $("listMine").innerHTML = mine.length
    ? mine.map((m) => `
      <div class="row" data-open-case="${escHtml(m.case_id)}">
        <div class="row-main">
          <div class="row-top">
            <span class="dot ${m.is_red_line ? "dot-crit" : "dot-info"}"></span>
            <span class="row-title">${escHtml(m.case_title)}</span>
          </div>
          <div class="row-sub">${escHtml(m.description)}</div>
          <div class="row-meta"><span>Hedef: ${escHtml(fmtShortDate(m.deadline_at))}</span></div>
        </div>
        <div class="row-action">
          <button class="btn btn-sm btn-subtle" title="Tamamlandı" data-close-action="${escHtml(m.action_id)}">✓</button>
        </div>
      </div>`).join("")
    : `<div class="empty">Sizden beklenen açık iş yok.</div>`;

  // Sekme 2: Brifing
  $("briefingMeta").textContent = blocks.daily_briefing ? blocks.daily_briefing.headline : "";
  $("cntTomorrow").textContent = tmr.length;
  $("listTomorrow").innerHTML = tmr.length
    ? tmr.map((t) => `
      <div class="row" data-open-case="${escHtml(t.case_id)}">
        <div class="row-main">
          <div class="row-title">${escHtml(t.case_title)}</div>
          <div class="row-meta"><span>Hedef: ${escHtml(fmtShortDate(t.deadline_at))}</span><span>Top: ${escHtml(t.ball_in_court)}</span></div>
        </div>
      </div>`).join("")
    : `<div class="empty">Yarın için planlanmış kritik bir iş yok.</div>`;

  $("cntAging").textContent = aging.length;
  $("listAging").innerHTML = aging.length
    ? aging.map((a) => `
      <div class="row" data-open-case="${escHtml(a.case_id)}">
        <div class="row-main">
          <div class="row-title">${escHtml(a.case_title)}</div>
          <div class="row-meta"><span>${escHtml(a.age_days)} gündür bekliyor</span><span>${escHtml(a.account_display)}</span></div>
        </div>
        <div class="row-action">
          <button class="btn btn-sm btn-subtle" data-close-action="${escHtml(a.action_id)}">Kapat</button>
        </div>
      </div>`).join("")
    : `<div class="empty">Gözden kaçmış eski e-posta yok.</div>`;

  $("cntDone").textContent = done.length;
  $("listDone").innerHTML = done.length
    ? done.map((d) => `
      <div class="row" data-open-case="${escHtml(d.case_id)}">
        <div class="row-main">
          <div class="row-top"><span class="dot dot-ok"></span><span class="row-title">${escHtml(d.case_title)}</span></div>
          <div class="row-sub">${escHtml(d.closed_reason)}</div>
        </div>
      </div>`).join("")
    : `<div class="empty">Bugün kapatılan iş yok.</div>`;

  // Sekme 3: Vakalar
  renderCasesList(cases || []);
}

function renderCasesList(cases) {
  const filtered = caseFilter === "ALL" ? cases : cases.filter((c) => c.status === caseFilter);
  $("listCases").innerHTML = filtered.length
    ? filtered.map((c) => `
      <div class="row" data-open-case="${escHtml(c.id)}">
        <div class="row-main">
          <div class="row-top">
            <span class="dot ${c.urgency === "CRITICAL" ? "dot-crit" : c.status === "ACTIVE" ? "dot-ok" : ""}"></span>
            <span class="row-title">${escHtml(c.title)}</span>
          </div>
          <div class="row-meta">
            <span>${escHtml(c.account_display)}</span>
            ${(c.extracted_codes || []).map((k) => `<span class="tag">${escHtml(k)}</span>`).join("")}
            ${c.has_manual_check_warning ? `<span class="tag tag-warn">Ek/Link kontrolü</span>` : ""}
          </div>
        </div>
        <span class="muted small">${escHtml(c.status)}</span>
      </div>`).join("")
    : `<div class="empty">Bu filtrede vaka yok.</div>`;
}

// Vaka Detay Çekmecesi (3 temiz alt sekme)
async function openCase(caseId, tab = "overview") {
  if (isReplayMode) {
    showToast("Replay modundasınız; detay için güncel görünüme dönün.");
    return;
  }
  activeCaseDetail = await api(`/cases/${caseId}`);
  activeCaseTab = tab;
  const c = activeCaseDetail.case;
  $("caseAccountLine").textContent = `${c.account_display} · ${c.status}`;
  $("caseTitle").textContent = c.title;
  document.querySelectorAll(".dtab").forEach((b) => b.classList.toggle("active", b.dataset.dtab === tab));
  renderCaseDrawerBody();
  $("caseDrawer").classList.remove("hidden");
}

function renderCaseDrawerBody() {
  const d = activeCaseDetail;
  if (!d) return;
  const c = d.case;
  const body = $("caseDrawerBody");

  if (activeCaseTab === "overview") {
    body.innerHTML = `
      ${c.has_manual_check_warning ? `<div class="notice">${escHtml(c.manual_check_note)}</div>` : ""}
      <div class="stack">
        ${d.actions.map((a) => `
          <div class="soft-box">
            <div class="row-top" style="justify-content:space-between">
              <strong>${escHtml(a.description)}</strong>
              <span class="tag">${escHtml(a.state)}</span>
            </div>
            <div class="row-meta" style="margin-top:6px">
              <span>Top: ${escHtml(a.ball_in_court)}</span>
              <span>Hedef: ${escHtml(fmtShortDate(a.deadline_at))}</span>
              <span>Aşama: ${escHtml(a.checkpoint_stage)}/3</span>
            </div>
            ${a.source_quote ? `<div class="quote" data-open-mail="${escHtml(a.source_message_id)}" data-quote="${escHtml(a.source_quote)}">"${escHtml(a.source_quote.slice(0, 150))}"</div>` : ""}
            ${a.state !== "CLOSED" ? `<div style="margin-top:10px;display:flex;gap:8px">
              <button class="btn btn-sm btn-primary" data-close-action="${escHtml(a.id)}">Tamamlandı / Kapat</button>
            </div>` : `<p class="muted small" style="margin:6px 0 0">${escHtml(a.closed_reason || "")}</p>`}
          </div>`).join("") || `<div class="empty">Açık aksiyon yok.</div>`}
      </div>
      ${d.alerts.filter((a) => a.status === "ACTIVE").length ? `
        <div class="soft-box">
          <h4>Aktif Uyarılar</h4>
          ${d.alerts.filter((a) => a.status === "ACTIVE").map((a) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px">
              <span class="small">${escHtml(a.reason)}</span>
              <button class="btn btn-sm btn-subtle" data-dismiss-alert="${escHtml(a.id)}">Gereksiz</button>
            </div>`).join("")}
        </div>` : ""}
    `;
    return;
  }

  if (activeCaseTab === "drafts") {
    body.innerHTML = `
      <div class="hitl-note">Otomatik gönderim kapalıdır. Taslağı düzenleyip panoya kopyalayabilirsiniz.</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn btn-sm btn-primary" data-gen-draft="${escHtml(c.id)}" data-kind="QUICK_ACK">Hızlı Teyit</button>
        <button class="btn btn-sm btn-subtle" data-gen-draft="${escHtml(c.id)}" data-kind="CUSTOMER_REPLY">Müşteri Yanıtı</button>
        <button class="btn btn-sm btn-subtle" data-gen-draft="${escHtml(c.id)}" data-kind="INTERNAL_REMINDER">İç Hatırlatma</button>
      </div>
      ${d.drafts.map((drf) => `
        <div class="soft-box stack">
          <div class="small"><strong>${escHtml(drf.subject)}</strong></div>
          <div class="quote" ${drf.rationale_source_message_id ? `data-open-mail="${escHtml(drf.rationale_source_message_id)}"` : ""}>${escHtml(drf.rationale_text)}</div>
          <textarea class="draft-area" id="draftBody_${escHtml(drf.id)}">${escHtml(drf.body)}</textarea>
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span class="muted small">${escHtml(drf.status)}</span>
            <button class="btn btn-sm btn-primary" data-copy-draft="${escHtml(drf.id)}">Onayla ve Kopyala</button>
          </div>
        </div>`).join("") || `<div class="empty">Yukarıdan tek tıkla taslak hazırlayabilirsiniz.</div>`}
    `;
    return;
  }

  // history: Yazışmalar & Kişisel Muhatap Notları
  body.innerHTML = `
    ${d.counterparty_notes.length ? `
      <div class="soft-box stack">
        <h4>Kişisel Muhatap Notları</h4>
        ${d.counterparty_notes.map((n) => `
          <div>
            <div class="small"><strong>${escHtml(n.category)}</strong> — ${escHtml(n.insight_text)}</div>
            ${n.source_message_id ? `<div class="quote" data-open-mail="${escHtml(n.source_message_id)}" data-quote="${escHtml(n.source_quote || "")}">Kaynak (${escHtml((n.source_date || "").slice(0, 10))})</div>` : ""}
            <button class="link-btn small muted" style="margin-top:4px" data-delete-note="${escHtml(n.id)}">Bu notu kaldır</button>
          </div>`).join("<hr style='border:none;border-top:1px solid var(--line)'/>")}
      </div>` : ""}
    <div class="stack">
      ${d.messages.map((m) => `
        <div class="soft-box" style="cursor:pointer" data-open-mail="${escHtml(m.id)}">
          <div class="row-top" style="justify-content:space-between">
            <strong class="small">${escHtml(m.subject)}</strong>
            <span class="muted small">${escHtml(fmtShortDate(m.sent_at))}</span>
          </div>
          <div class="muted small">${escHtml(m.sender)} · ${escHtml(m.link_reason)}</div>
          <p class="small" style="margin:6px 0 0">${escHtml(m.body_clean.slice(0, 220))}</p>
          ${(m.attachments || []).map((a) => `<span class="tag" style="display:inline-block;margin-top:6px">${escHtml(a.file_name)}${a.ocr_used ? " (OCR)" : ""}</span>`).join(" ")}
        </div>`).join("")}
    </div>
  `;
}

async function openMail(msgId, quote = "") {
  const { message: m } = await api(`/messages/${msgId}`);
  $("mailSubject").textContent = m.subject;
  let htmlBody = escHtml(m.body_clean);
  if (quote && quote.length >= 8) {
    const qEsc = escHtml(quote);
    htmlBody = htmlBody.replace(qEsc, `<mark class="highlight-quote">${qEsc}</mark>`);
  }
  $("mailBody").innerHTML = `
    <div class="muted small"><strong>${escHtml(m.sender)}</strong> · ${escHtml(fmtShortDate(m.sent_at))} · ${escHtml(m.folder)}</div>
    ${m.manual_check_warning ? `<div class="notice">${escHtml(m.manual_check_warning)}</div>` : ""}
    <div class="soft-box" style="white-space:pre-wrap">${htmlBody}</div>
    ${(m.attachments || []).map((a) => `
      <div class="soft-box">
        <div class="small"><strong>${escHtml(a.file_name)}</strong> <span class="tag">${escHtml(a.status)}</span></div>
        ${a.extracted_text ? `<pre class="small muted" style="white-space:pre-wrap;margin:6px 0 0">${escHtml(a.extracted_text.slice(0, 600))}</pre>` : ""}
      </div>`).join("")}
  `;
  $("mailDrawer").classList.remove("hidden");
}

async function loadChat() {
  const { messages } = await api("/chat/history");
  const box = $("chatMessages");
  box.innerHTML = messages.map((m) => {
    let extra = "";
    if (m.citations && m.citations.length) {
      extra += m.citations.slice(0, 3).map((c) => `<div class="quote" data-open-mail="${escHtml(c.message_id)}" data-quote="${escHtml(c.quote || "")}">Kaynak e-postayı aç</div>`).join("");
    }
    if (m.pending_clarification?.options) {
      extra += `<div style="display:flex;flex-direction:column;gap:6px;margin-top:8px">` +
        m.pending_clarification.options.map((o) => `<button class="btn btn-sm btn-primary" data-confirm-case="${escHtml(o.case_id)}" data-confirm-msg="${escHtml(m.pending_clarification.original_message)}">${escHtml(o.title)}</button>`).join("") +
        `</div>`;
    }
    return `<div class="bubble ${m.role === "user" ? "bubble-user" : "bubble-bot"}">${escHtml(m.content)}${extra}</div>`;
  }).join("") || `<div class="empty">Soru sorun veya telefonla hallolan bir işi kapatın.</div>`;
  box.scrollTop = box.scrollHeight;
}

// Olay yönetimi
document.addEventListener("click", async (e) => {
  // Açılır menüyü dışarı tıklayınca kapat
  if (!e.target.closest(".menu-wrap")) $("moreMenu").classList.add("hidden");

  const closeId = e.target.closest("[data-close-drawer]")?.dataset.closeDrawer;
  if (closeId) return $(closeId).classList.add("hidden");

  const dtab = e.target.closest("[data-dtab]");
  if (dtab) {
    activeCaseTab = dtab.dataset.dtab;
    document.querySelectorAll(".dtab").forEach((b) => b.classList.toggle("active", b === dtab));
    return renderCaseDrawerBody();
  }

  const tabBtn = e.target.closest("[data-tab]");
  if (tabBtn) {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === tabBtn));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tabBtn.dataset.tab}`));
    return;
  }

  const perBtn = e.target.closest("[data-period]");
  if (perBtn) {
    currentPeriod = perBtn.dataset.period;
    document.querySelectorAll("[data-period]").forEach((b) => b.classList.toggle("active", b === perBtn));
    return loadDashboard();
  }

  const filBtn = e.target.closest("[data-filter]");
  if (filBtn) {
    caseFilter = filBtn.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("active", b === filBtn));
    return renderCasesList(lastData?.cases || []);
  }

  // Satır içi butonlar satır tıklamasını tetiklemesin
  const actionEl = e.target.closest("[data-open-mail],[data-close-action],[data-dismiss-alert],[data-gen-draft],[data-copy-draft],[data-delete-note],[data-inject],[data-prompt],[data-confirm-case]");
  try {
    if (actionEl) {
      e.stopPropagation();
      if (actionEl.dataset.openMail) return await openMail(actionEl.dataset.openMail, actionEl.dataset.quote || "");
      if (actionEl.dataset.closeAction) {
        await api(`/actions/${actionEl.dataset.closeAction}`, { method: "PATCH", body: JSON.stringify({ state: "CLOSED", closed_reason: "Kullanıcı kapattı (e-posta dışı)" }) });
        showToast("Kapatıldı.");
        await loadDashboard();
        if (activeCaseDetail && !$("caseDrawer").classList.contains("hidden")) await openCase(activeCaseDetail.case.id, activeCaseTab);
        return;
      }
      if (actionEl.dataset.dismissAlert) {
        await api("/feedback", { method: "POST", body: JSON.stringify({ target_type: "ALERT", target_id: actionEl.dataset.dismissAlert, feedback_kind: "UNNECESSARY_ALERT" }) });
        showToast("Uyarı kaldırıldı.");
        await loadDashboard();
        if (activeCaseDetail) await openCase(activeCaseDetail.case.id, "overview");
        return;
      }
      if (actionEl.dataset.genDraft) {
        await api("/drafts/generate", { method: "POST", body: JSON.stringify({ case_id: actionEl.dataset.genDraft, draft_kind: actionEl.dataset.kind }) });
        showToast("Taslak hazırlandı.");
        return await openCase(actionEl.dataset.genDraft, "drafts");
      }
      if (actionEl.dataset.copyDraft) {
        const id = actionEl.dataset.copyDraft;
        const bodyText = $(`draftBody_${id}`).value;
        await api(`/drafts/${id}`, { method: "PATCH", body: JSON.stringify({ body: bodyText, status: "APPROVED_COPIED" }) });
        await navigator.clipboard?.writeText(bodyText).catch(() => {});
        showToast("Panoya kopyalandı (otomatik gönderilmedi).");
        return;
      }
      if (actionEl.dataset.deleteNote) {
        await api(`/notes/${actionEl.dataset.deleteNote}`, { method: "DELETE" });
        showToast("Not kalıcı olarak kaldırıldı.");
        return await openCase(activeCaseDetail.case.id, "history");
      }
      if (actionEl.dataset.inject) {
        const res = await api("/demo/live-inject", { method: "POST", body: JSON.stringify({ preset: actionEl.dataset.inject, as_of: currentAsOf }) });
        $("demoDrawer").classList.add("hidden");
        isReplayMode = false;
        $("replayBanner").classList.add("hidden");
        await loadDashboard();
        showToast("Yeni e-posta işlendi.");
        if (res.ingestion.case_ids?.length) await openCase(res.ingestion.case_ids[0], "drafts");
        return;
      }
      if (actionEl.dataset.prompt) {
        $("chatInput").value = actionEl.dataset.prompt;
        $("chatForm").requestSubmit();
        return;
      }
      if (actionEl.dataset.confirmCase) {
        await api("/chat", { method: "POST", body: JSON.stringify({ message: actionEl.dataset.confirmMsg, confirm_action_id: actionEl.dataset.confirmCase, as_of: currentAsOf }) });
        await loadChat();
        return await loadDashboard();
      }
    }

    const rowCase = e.target.closest("[data-open-case]");
    if (rowCase) return await openCase(rowCase.dataset.openCase, "overview");
  } catch (err) {
    showToast(err.message);
  }
});

$("loginForm").onsubmit = async (e) => {
  e.preventDefault();
  try { await login($("demoUserSelect").value, $("passwordInput").value); }
  catch (err) { showToast(err.message); }
};

$("moreMenuBtn").onclick = () => $("moreMenu").classList.toggle("hidden");
$("openDemoToolsBtn").onclick = () => { $("moreMenu").classList.add("hidden"); $("demoDrawer").classList.remove("hidden"); };
$("openSettingsBtn").onclick = async () => {
  $("moreMenu").classList.add("hidden");
  const p = await api("/profile");
  $("setVips").value = (p.vip_accounts || []).join(", ");
  $("setDataSla").value = p.sla_data_request_hours;
  $("setInternalSla").value = p.sla_internal_followup_hours;
  $("setExclFolders").value = (p.exclude_folders || []).join(", ");
  $("settingsDrawer").classList.remove("hidden");
};
$("logoutBtn").onclick = () => { token = ""; localStorage.removeItem("rebul_token"); location.reload(); };

$("pollMailBtn").onclick = async () => {
  try {
    const res = await api("/ingest/graph-sync", { method: "POST" });
    showToast(`${res.fetched} e-posta tarandı.`);
    await loadDashboard();
  } catch (err) {
    showToast(err.message);
  }
};

$("chatToggleBtn").onclick = () => { $("chatDrawer").classList.remove("hidden"); loadChat(); };
$("chatForm").onsubmit = async (e) => {
  e.preventDefault();
  const msg = $("chatInput").value.trim();
  if (!msg) return;
  $("chatInput").value = "";
  await api("/chat", { method: "POST", body: JSON.stringify({ message: msg, as_of: currentAsOf }) });
  await loadChat();
  await loadDashboard();
};

$("replayBtn").onclick = async () => {
  const res = await api("/demo/replay", { method: "POST", body: JSON.stringify({ checkpoint_id: $("checkpointSelect").value, period: currentPeriod }) });
  isReplayMode = true;
  $("demoDrawer").classList.add("hidden");
  $("replayBannerText").textContent = `Replay: ${fmtShortDate(res.as_of)} (${res.messages_visible} e-posta · sıfır gelecek sızıntısı)`;
  $("replayBanner").classList.remove("hidden");
  renderAll(
    {
      urgent_risks: res.briefing.urgent_risks,
      waiting_on_others: res.briefing.waiting_on_others,
      completed_today: res.briefing.completed_today,
      daily_briefing: { headline: res.briefing.headline, expected_from_me: res.briefing.expected_from_me },
      tomorrow_priorities: res.briefing.tomorrow_priorities,
      aging_forgotten: res.briefing.aging_forgotten,
    },
    res.cases
  );
};

$("exitReplayBtn").onclick = () => {
  isReplayMode = false;
  $("replayBanner").classList.add("hidden");
  loadDashboard();
};

$("settingsForm").onsubmit = async (e) => {
  e.preventDefault();
  const split = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);
  await api("/profile", {
    method: "PATCH",
    body: JSON.stringify({
      vip_accounts: split($("setVips").value),
      sla_data_request_hours: Number($("setDataSla").value),
      sla_internal_followup_hours: Number($("setInternalSla").value),
      exclude_folders: split($("setExclFolders").value),
    }),
  });
  $("settingsDrawer").classList.add("hidden");
  showToast("Ayarlar kaydedildi.");
  loadDashboard();
};

(async function init() {
  if (token) {
    try {
      currentUser = await api("/auth/me");
      enterApp();
    } catch {
      token = "";
      localStorage.removeItem("rebul_token");
    }
  }
})();
