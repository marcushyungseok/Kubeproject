(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const KEY = "career-coach-v1";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const store = {
    load() { try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch { return null; } },
    save(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch {} },
    clear() { try { localStorage.removeItem(KEY); } catch {} },
  };

  let status = { online: false, stages: ["마음 열기", "흥미 찾기", "강점과 가치", "진로 가설", "실행 계획"], modes: [] };
  let state = store.load() || fresh();
  let busy = false;

  function fresh() { return { mode: "explore", profile: {}, history: [], stage: 1, ready: false, report: null }; }
  const persist = () => store.save(state);

  // ---------- 테마
  const themeKey = "career-coach-theme";
  try { const t = localStorage.getItem(themeKey); if (t) document.documentElement.dataset.theme = t; } catch {}
  $("#themeBtn").addEventListener("click", () => {
    const cur = document.documentElement.dataset.theme
      || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem(themeKey, next); } catch {}
  });

  // ---------- 화면 전환
  function go(id) {
    $$("[data-screen]").forEach((s) => (s.hidden = s.id !== id));
    window.scrollTo({ top: 0 });
    $("#main").focus({ preventScroll: true });
    if (id === "chat") enterChat();
    if (id === "report") enterReport();
    if (id === "profile") fillProfile();
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-go]");
    if (b) go(b.dataset.go);
  });

  // ---------- 처음 화면
  function renderModes() {
    const desc = { explore: "흥미·강점으로 진로와 학과, 학년별 계획 세우기", jeongsi: "성적과 관심 학과로 가·나·다군 원서 조합 짜기" };
    $("#modeList").innerHTML = status.modes.map((m) => `
      <button type="button" class="mode" data-mode="${esc(m.id)}" aria-pressed="${state.mode === m.id}" ${m.enabled ? "" : "disabled"}>
        <span><b>${esc(m.label)}</b><small>${esc(desc[m.id] || "")}</small></span>
        <span class="tag">${m.enabled ? "중학생·고등학생" : "준비 중"}</span>
      </button>`).join("");
    $$("#modeList .mode").forEach((b) => b.addEventListener("click", () => {
      state.mode = b.dataset.mode; persist(); renderModes();
    }));
  }

  // ---------- 프로필
  function bindChips() {
    $$("[data-single]").forEach((group) => group.addEventListener("click", (e) => {
      const c = e.target.closest(".chip"); if (!c) return;
      const on = c.getAttribute("aria-pressed") !== "true";
      $$(".chip", group).forEach((x) => x.setAttribute("aria-pressed", "false"));
      c.setAttribute("aria-pressed", String(on));
    }));
    $$("[data-multi]").forEach((group) => group.addEventListener("click", (e) => {
      const c = e.target.closest(".chip"); if (!c) return;
      c.setAttribute("aria-pressed", String(c.getAttribute("aria-pressed") !== "true"));
    }));
    $$(".chips .chip").forEach((c) => c.setAttribute("aria-pressed", "false"));
  }
  function fillProfile() {
    const p = state.profile || {};
    const f = $("#profileForm");
    ["nickname", "hobbies", "worry"].forEach((k) => (f.elements[k].value = p[k] || ""));
    $$("[data-single]").forEach((g) => $$(".chip", g).forEach((c) => c.setAttribute("aria-pressed", String(p[g.dataset.single] === c.textContent))));
    $$("[data-multi]").forEach((g) => $$(".chip", g).forEach((c) => c.setAttribute("aria-pressed", String((p[g.dataset.multi] || []).includes(c.textContent)))));
  }
  $("#profileForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = e.target;
    const p = { nickname: f.elements.nickname.value.trim(), hobbies: f.elements.hobbies.value.trim(), worry: f.elements.worry.value.trim() };
    $$("[data-single]").forEach((g) => { const on = $('.chip[aria-pressed="true"]', g); p[g.dataset.single] = on ? on.textContent : ""; });
    $$("[data-multi]").forEach((g) => { p[g.dataset.multi] = $$('.chip[aria-pressed="true"]', g).map((c) => c.textContent); });
    if (!p.grade) {
      const err = $("#profileError"); err.textContent = "학년을 골라 주세요. 학년에 맞춰 계획을 세워 드려요."; err.hidden = false;
      $('[data-single="grade"] .chip').focus(); return;
    }
    $("#profileError").hidden = true;
    const changed = JSON.stringify(p) !== JSON.stringify(state.profile);
    if (changed) state = { ...fresh(), mode: state.mode, profile: p };
    persist();
    go("chat");
  });

  // ---------- 상담
  function parse(raw) {
    const re = /<<\s*(choices|stage|ready)\s*:?\s*([^>]*)>>/g;
    let choices = [], stage = null, ready = false, m;
    while ((m = re.exec(raw))) {
      if (m[1] === "choices") choices = m[2].split("|").map((s) => s.trim()).filter(Boolean).slice(0, 4);
      else if (m[1] === "stage") { const n = parseInt(m[2], 10); if (n) stage = n; }
      else ready = true;
    }
    let text = raw.replace(re, "");
    const cut = text.lastIndexOf("<<"); // 스트리밍 중 덜 받은 표시 숨김
    if (cut !== -1 && text.indexOf(">>", cut) === -1) text = text.slice(0, cut);
    return { text: text.trim(), choices, stage, ready };
  }

  function bubble(role, text) {
    const d = document.createElement("div");
    d.className = "msg " + (role === "user" ? "me" : "teacher");
    if (role !== "user") d.innerHTML = '<span class="who">AI 진로 선생님</span><span class="t"></span>';
    else d.innerHTML = '<span class="t"></span>';
    $(".t", d).textContent = text;
    $("#log").appendChild(d);
    return d;
  }
  const scrollDown = () => window.scrollTo({ top: document.body.scrollHeight, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });

  function renderStage() {
    const n = Math.min(Math.max(state.stage || 1, 1), 5);
    $("#stageBar").innerHTML = status.stages.map((_, i) => `<li class="${i + 1 < n ? "done" : i + 1 === n ? "now" : ""}"></li>`).join("");
    $("#stageLabel").textContent = `${n}/5 단계 · ${status.stages[n - 1]}`;
  }
  function renderQuick(choices) {
    $("#quick").innerHTML = "";
    choices.forEach((c) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "chip"; b.textContent = c;
      b.addEventListener("click", () => (c === "리포트 만들기" ? makeReport() : send(c)));
      $("#quick").appendChild(b);
    });
  }
  function renderComposer() {
    $("#readyBox").hidden = !state.ready;
    const userTurns = state.history.filter((m) => m.role === "user").length;
    $("#earlyReport").hidden = state.ready || userTurns < 4;
    $("#sendBtn").disabled = busy;
  }

  function enterChat() {
    $("#log").innerHTML = "";
    state.history.forEach((m) => bubble(m.role, m.role === "user" ? m.content : parse(m.content).text));
    const last = [...state.history].reverse().find((m) => m.role === "assistant");
    renderQuick(last && state.history[state.history.length - 1] === last ? parse(last.content).choices : []);
    renderStage(); renderComposer();
    if (!state.history.length) ask();
    else scrollDown();
  }

  async function ask() {
    busy = true; renderComposer(); renderQuick([]);
    const el = bubble("assistant", ""); const t = $(".t", el); t.classList.add("typing");
    let raw = "";
    try {
      const res = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: state.profile, history: state.history, mode: state.mode }),
      });
      if (!res.ok || !res.body) throw new Error(String(res.status));
      const reader = res.body.getReader(); const dec = new TextDecoder();
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        raw += dec.decode(value, { stream: true });
        t.textContent = parse(raw).text;
        scrollDown();
      }
    } catch {
      raw = raw || "연결이 잠시 끊겼어요. 방금 한 말을 다시 보내 주세요.";
    }
    t.classList.remove("typing");
    const p = parse(raw);
    t.textContent = p.text;
    state.history.push({ role: "assistant", content: raw });
    if (p.stage) state.stage = Math.min(p.stage, (state.stage || 1) + 1);
    if (p.choices.includes("리포트 만들기")) state.ready = true;
    if (p.ready) state.ready = true;
    persist();
    busy = false;
    renderStage(); renderQuick(p.choices); renderComposer(); scrollDown();
    if (matchMedia("(pointer: fine)").matches) $("#msg").focus({ preventScroll: true });
  }

  function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    state.history.push({ role: "user", content: text });
    state.ready = false; persist();
    bubble("user", text); $("#msg").value = ""; autosize();
    ask();
  }
  $("#sendForm").addEventListener("submit", (e) => { e.preventDefault(); send($("#msg").value); });
  $("#msg").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && matchMedia("(pointer: fine)").matches) { e.preventDefault(); send($("#msg").value); }
  });
  const autosize = () => { const m = $("#msg"); m.style.height = "auto"; m.style.height = Math.min(m.scrollHeight, 140) + "px"; };
  $("#msg").addEventListener("input", autosize);
  $("#makeReportBtn").addEventListener("click", () => makeReport());
  $("#earlyReport").addEventListener("click", () => makeReport());

  // ---------- 리포트
  function makeReport() { state.report = null; persist(); go("report"); }
  $("#retryReport").addEventListener("click", () => enterReport());

  async function enterReport() {
    if (state.report) return renderReport(state.report);
    $("#reportBody").hidden = true; $("#reportError").hidden = true; $("#reportLoading").hidden = false;
    try {
      const res = await fetch("/api/report", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: state.profile, history: state.history, mode: state.mode }),
      });
      if (!res.ok) throw new Error(String(res.status));
      state.report = await res.json(); persist();
      renderReport(state.report);
    } catch {
      $("#reportError").hidden = false;
    } finally {
      $("#reportLoading").hidden = true;
    }
  }

  const list = (arr) => (arr || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const pills = (arr) => `<div class="pill-row">${(arr || []).map((x) => `<span class="pill">${esc(x)}</span>`).join("")}</div>`;

  function renderReport(r) {
    const name = esc(state.profile.nickname || "학생");
    const ps = r.parent_summary || {};
    $("#reportBody").innerHTML = `
      <div class="tabs" role="tablist" aria-label="리포트 보기">
        <button class="tab" role="tab" id="tab-s" aria-controls="panel-s" aria-selected="true">학생용 리포트</button>
        <button class="tab" role="tab" id="tab-p" aria-controls="panel-p" aria-selected="false" tabindex="-1">부모님께 드리는 요약</button>
      </div>

      <div id="panel-s" role="tabpanel" aria-labelledby="tab-s" data-panel>
        <div class="r-hero"><small>${name}님의 진로 리포트 · ${esc(state.profile.grade || "")}</small>
          <h2>${esc(r.headline)}</h2><p>${esc(r.summary)}</p></div>

        <div class="card"><h3>나의 흥미 유형</h3>
          <div class="code">${esc(r.holland?.code)}</div><p>${esc(r.holland?.explanation)}</p></div>

        <div class="card"><h3>나의 강점</h3>${pills(r.strengths)}
          <h3 style="margin-top:16px">내가 중요하게 여기는 것</h3>${pills(r.values)}</div>

        <div class="card"><h3>추천 진로 가설</h3>
          ${(r.careers || []).map((c) => `<div class="career"><h4>${esc(c.title)}</h4>
            <p class="why">${esc(c.why)}</p>
            <p class="kv"><b>관련 학과</b>${esc((c.majors || []).join(", "))}</p>
            <p class="kv"><b>추천 과목</b>${esc((c.subjects || []).join(", "))}</p></div>`).join("")}</div>

        <div class="card"><h3>학기별 로드맵</h3><ol class="timeline">
          ${(r.roadmap || []).map((x) => `<li><b>${esc(x.period)}</b><ul>${list(x.actions)}</ul></li>`).join("")}</ol></div>

        <div class="card"><h3>이번 주에 해볼 일</h3><ul class="check">
          ${(r.this_week || []).map((x, i) => `<li><label><input type="checkbox" id="w${i}"> <span>${esc(x)}</span></label></li>`).join("")}</ul></div>
      </div>

      <div id="panel-p" role="tabpanel" aria-labelledby="tab-p" data-panel hidden>
        <div class="card parent"><h3>${name}의 진로 상담 요약</h3><p>${esc(ps.overview)}</p></div>
        <div class="card parent"><h3>가정에서 도와주실 수 있는 것</h3><ul>${list(ps.how_to_support)}</ul></div>
        <div class="card parent"><h3>아이에게 이렇게 물어봐 주세요</h3>${(ps.conversation_starters || []).map((q) => `<p class="q">“${esc(q)}”</p>`).join("")}</div>
        <div class="card parent"><h3>조심해 주세요</h3><p>${esc(ps.watch_out)}</p></div>
        <div class="card parent"><h3>추천 진로 가설</h3><p>${esc((r.careers || []).map((c) => c.title).join(" · "))}</p></div>
      </div>

      <p class="notice">AI 선생님의 리포트는 대화를 바탕으로 한 참고 자료예요. 진로는 경험하면서 바뀔 수 있고, 대학 입시 정보는 각 대학 모집요강으로 꼭 확인해 주세요.${r.offline ? " (지금은 데모 모드라 예시 리포트가 보여요.)" : ""}</p>

      <div class="r-actions">
        <button class="btn" type="button" id="printBtn">PDF로 저장</button>
        <button class="btn" type="button" id="copyBtn">부모님 요약 복사</button>
        <button class="btn ghost" type="button" id="backChat">상담 이어가기</button>
        <button class="btn ghost" type="button" id="restart">새 상담 시작</button>
      </div>`;
    $("#reportBody").hidden = false; $("#reportError").hidden = true; $("#reportLoading").hidden = true;

    const tabs = $$(".tab");
    const select = (tab) => {
      tabs.forEach((t) => { const on = t === tab; t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1; $("#" + t.getAttribute("aria-controls")).hidden = !on; });
      tab.focus();
    };
    tabs.forEach((t, i) => {
      t.addEventListener("click", () => select(t));
      t.addEventListener("keydown", (e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") select(tabs[(i + 1) % 2]); });
    });
    $("#printBtn").addEventListener("click", () => window.print());
    $("#copyBtn").addEventListener("click", async () => {
      const txt = [`[${state.profile.nickname || "학생"} 진로 상담 요약]`, ps.overview, "",
        "가정에서 도와주실 것", ...(ps.how_to_support || []).map((x) => "- " + x), "",
        "아이에게 건넬 질문", ...(ps.conversation_starters || []).map((x) => "- " + x), "",
        "조심할 점: " + (ps.watch_out || ""), "추천 진로 가설: " + (r.careers || []).map((c) => c.title).join(", ")].join("\n");
      try { await navigator.clipboard.writeText(txt); toast("부모님 요약을 복사했어요"); } catch { toast("복사하지 못했어요"); }
    });
    $("#backChat").addEventListener("click", () => go("chat"));
    $("#restart").addEventListener("click", () => {
      if (!confirm("지금 상담 내용을 지우고 새로 시작할까요?")) return;
      state = fresh(); store.clear(); go("profile");
    });
  }

  function toast(msg) {
    const d = document.createElement("div"); d.className = "toast"; d.setAttribute("role", "status"); d.textContent = msg;
    document.body.appendChild(d); setTimeout(() => d.remove(), 2200);
  }

  // ---------- 시작
  bindChips();
  fetch("/api/status").then((r) => r.json()).then((s) => {
    status = s; $("#modeBadge").hidden = s.online; renderModes();
  }).catch(() => renderModes());
  const screen = location.hash.slice(1);
  if (["profile", "chat", "report"].includes(screen) && state.profile.grade) go(screen);
})();
