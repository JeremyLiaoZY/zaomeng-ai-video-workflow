(() => {
  "use strict";

  const state = { snapshot: null, selectedId: null };
  const $ = (id) => document.getElementById(id);
  const escapeHtml = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

  const labels = {
    candidate: "待审批",
    approved: "已批准",
    rejected: "已拒绝",
    changes_requested: "需修改",
    applied: "已应用",
    rolled_back: "已回滚",
    structural: "结构测试",
    semantic: "语义测试",
    real_project: "真实项目",
    skill: "稳定 Skill",
    knowledge: "可更新知识",
    source_registry: "来源注册表",
    experiment: "实验假设",
    high: "高",
    medium: "中",
    low: "低",
    ready: "可审批",
    validating: "验证中",
    draft: "待补证",
  };

  function notice(message, error = false) {
    const element = $("notice");
    element.textContent = message;
    element.className = "notice show" + (error ? " error" : "");
    window.clearTimeout(notice.timer);
    notice.timer = window.setTimeout(() => { element.className = "notice"; }, 3200);
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || "请求失败");
    return payload;
  }

  function statusClass(value) {
    return ["approved", "rejected", "changes_requested", "applied"].includes(value) ? value : "candidate";
  }

  function renderSummary() {
    const summary = state.snapshot.summary;
    const items = [
      [summary.candidate_count, "结构化候选"],
      [summary.pending_count, "等待人工裁决"],
      [summary.current_approval_count, "当前有效批准"],
      [summary.stale_approval_count, "批准待重新绑定"],
      [summary.version_count, "版本/回滚记录"],
      [summary.legacy_pending_proposal_count, "旧提案待迁移"],
    ];
    $("summary-grid").innerHTML = items.map(([value, label]) =>
      `<div class="summary-item"><strong>${escapeHtml(value)}</strong><span>${escapeHtml(label)}</span></div>`
    ).join("");
  }

  function renderCandidates() {
    const candidates = state.snapshot.candidates || [];
    $("candidate-count").textContent = candidates.length;
    if (!state.selectedId && candidates.length) state.selectedId = candidates[0].candidate_id;
    $("candidate-list").innerHTML = candidates.length ? candidates.map((item) => {
      const status = item.effective_status || "candidate";
      const assessment = item.assessment || {};
      const approvalCurrent = item.approval_binding?.approval_is_current;
      const displayStatus = item.approval_binding?.legacy_or_stale_approval ? "changes_requested" : status;
      const displayLabel = item.approval_binding?.legacy_or_stale_approval ? "批准待重绑" : labels[status] || status;
      return `<button class="candidate-card${item.candidate_id === state.selectedId ? " active" : ""}" data-candidate-id="${escapeHtml(item.candidate_id)}">
        <div class="candidate-card-head">
          <strong>${escapeHtml(item.title)}</strong>
          <span class="status ${statusClass(displayStatus)}">${escapeHtml(displayLabel)}</span>
        </div>
        <div class="candidate-meta">
          <span>${escapeHtml(labels[item.proposed_home] || item.proposed_home)}</span>
          <span>优先级 ${escapeHtml(labels[assessment.priority?.level] || assessment.priority?.level || "-")}</span>
          <span>就绪 ${escapeHtml(assessment.readiness?.score ?? "-")}%</span>
          <span>风险 ${escapeHtml(assessment.risk?.level || "-")}</span>
          ${approvalCurrent ? "<span>证据已绑定</span>" : ""}
        </div>
      </button>`;
    }).join("") : `<div class="empty-state"><strong>没有结构化候选</strong><span>旧 signals/proposals 仍保留，不会被自动迁移或删除。</span></div>`;
  }

  function refLane(label, items, formatter) {
    if (!items?.length) return `<div class="lane"><span class="lane-label">${escapeHtml(label)}</span><span class="lane-body">未提供</span><span class="lane-note">缺口可见</span></div>`;
    return items.map((item, index) => `<div class="lane">
      <span class="lane-label">${escapeHtml(label)} ${items.length > 1 ? index + 1 : ""}</span>
      <span class="lane-body">${formatter(item)}</span>
      <span class="lane-note">${escapeHtml(item.status || item.kind || "")}</span>
    </div>`).join("");
  }

  function renderDetail() {
    const candidate = (state.snapshot.candidates || []).find((item) => item.candidate_id === state.selectedId);
    if (!candidate) {
      $("detail-panel").innerHTML = `<div class="empty-state"><strong>选择一个候选</strong><span>查看其证据、方案、测试与人工裁决。</span></div>`;
      return;
    }
    const decision = candidate.latest_decision;
    const tests = candidate.tests || [];
    const assessment = candidate.assessment || {};
    const binding = candidate.approval_binding || {};
    const ready = Boolean(binding.ready_to_approve);
    const currentApproval = Boolean(binding.approval_is_current);
    const decisionRecord = decision ? `
      <div class="decision-record">
        <div class="decision-record-head">
          <span class="status ${statusClass(decision.decision)}">${escapeHtml(labels[decision.decision] || decision.decision)}</span>
          <span class="binding-state ${currentApproval ? "current" : "stale"}">${currentApproval ? "与当前证据一致" : "历史记录 / 需重绑"}</span>
        </div>
        <p>${escapeHtml(decision.note)}</p>
        <small>${escapeHtml(decision.actor)} · ${escapeHtml(decision.decided_at)}</small>
      </div>` : "";
    const approval = `
      <div class="approval-box">
        <label for="decision-note">人工裁决说明</label>
        <textarea id="decision-note" placeholder="说明批准、拒绝或要求修改的原因；此操作只记录裁决，不直接修改规则。"></textarea>
        <div class="approval-actions">
          <button class="button warn" data-decision="changes_requested">要求修改</button>
          <button class="button danger" data-decision="rejected">拒绝</button>
          <button class="button primary" data-decision="approved" ${ready && !currentApproval ? "" : "disabled"} title="${escapeHtml(currentApproval ? "当前候选已经基于这组证据批准" : ready ? "批准会绑定当前候选与证据哈希" : "补齐三层证据后才能批准")}">${currentApproval ? "当前已批准" : "绑定证据并批准"}</button>
        </div>
        <p class="approval-hint">${ready ? "批准只对当前候选版本与当前三层证据有效；证据或候选改变后会自动失效。" : "批准暂不可用。先处理上方“下一阻断项”；拒绝和要求修改仍可记录。"}</p>
      </div>`;
    $("detail-panel").innerHTML = `
      <div class="detail-title">
        <div>
          <span class="eyebrow">${escapeHtml(candidate.candidate_id)}</span>
          <h2>${escapeHtml(candidate.title)}</h2>
          <p>${escapeHtml(candidate.hypothesis)}</p>
        </div>
        <div class="score-block"><strong>${escapeHtml(assessment.priority?.score ?? "-")}</strong><span>需求优先级 · 不授予批准</span></div>
      </div>
      <div class="blocker-card ${ready ? "ready" : ""}">
        <span class="eyebrow">${ready ? "NEXT CONTROLLED STEP" : "NEXT BLOCKER"}</span>
        <strong>${escapeHtml(candidate.next_blocker || "等待系统判断")}</strong>
      </div>
      <div class="detail-section">
        <h3>三项独立判断</h3>
        <div class="metric-strip">
          <div class="metric-card">
            <small>需求优先级</small>
            <strong>${escapeHtml(labels[assessment.priority?.level] || assessment.priority?.level || "-")} · ${escapeHtml(assessment.priority?.score ?? "-")}</strong>
            <span>频率、影响、复用价值</span>
          </div>
          <div class="metric-card ${ready ? "ready" : ""}">
            <small>证据就绪度</small>
            <strong>${escapeHtml(labels[assessment.readiness?.level] || assessment.readiness?.level || "-")} · ${escapeHtml(assessment.readiness?.score ?? "-")}%</strong>
            <span>来源、样本、方案、三层测试</span>
          </div>
          <div class="metric-card risk">
            <small>变更风险</small>
            <strong>${escapeHtml(assessment.risk?.level || "-")} · ${escapeHtml(assessment.risk?.score ?? "-")}/5</strong>
            <span>${escapeHtml(assessment.risk?.gate || "-")} 审核门</span>
          </div>
        </div>
      </div>
      <div class="detail-section">
        <h3>分流与控制边界</h3>
        <div class="fact-grid">
          <div class="fact"><small>建议归属</small><span>${escapeHtml(labels[candidate.proposed_home] || candidate.proposed_home)}</span></div>
          <div class="fact"><small>批准绑定</small><span>${currentApproval ? "当前候选 + 当前证据" : binding.legacy_or_stale_approval ? "历史批准，需重新绑定" : "尚未批准"}</span></div>
          <div class="fact"><small>目标文件</small><span>${escapeHtml((candidate.target_files || []).join("、") || "未指定")}</span></div>
          <div class="fact"><small>自动应用</small><span>${candidate.automatic_application_allowed ? "允许" : "禁止"}</span></div>
        </div>
      </div>
      <div class="detail-section">
        <h3>多方案比较</h3>
        <div class="lane-list">${refLane("方案", candidate.alternatives, (item) => escapeHtml(item.summary || item.id || JSON.stringify(item)))}</div>
      </div>
      <div class="detail-section">
        <h3>证据链</h3>
        <div class="lane-list">
          ${refLane("用户信号", candidate.signal_refs, (item) => escapeHtml(item.summary || item))}
          ${refLane("内部样本", candidate.sample_refs, (item) => escapeHtml(item.path || item.summary || item))}
          ${refLane("外部来源", candidate.source_refs, (item) => escapeHtml(
            typeof item === "string"
              ? item
              : item.source_id || item.path || item.title || item.summary || JSON.stringify(item)
          ))}
        </div>
      </div>
      <div class="detail-section">
        <h3>分层测试</h3>
        <div class="lane-list">${tests.map((test) => `<div class="lane">
          <span class="lane-label">${escapeHtml(labels[test.layer] || test.layer)}</span>
          <span class="lane-body">${escapeHtml(test.evidence || "未提供证据")}</span>
          <span class="status ${test.status === "passed" ? "approved" : "candidate"}">${escapeHtml(test.status || "planned")}</span>
        </div>`).join("")}</div>
      </div>
      <div class="detail-section">
        <h3>人工裁决</h3>
        ${decisionRecord}
        ${approval}
      </div>`;
  }

  function sourceFreshness(source) {
    const verifiedAt = Date.parse(`${source.verified_at || ""}T00:00:00Z`);
    const generatedAt = Date.parse(state.snapshot.generated_at || "");
    const limit = Number(source.recheck_after_days || 0);
    if (!Number.isFinite(verifiedAt) || !Number.isFinite(generatedAt) || !limit) {
      return { label: "时效未知", stale: true };
    }
    const age = Math.floor((generatedAt - verifiedAt) / 86400000);
    return age > limit
      ? { label: `已过复核期 ${age - limit} 天`, stale: true }
      : { label: `${Math.max(0, limit - age)} 天内需复核`, stale: false };
  }

  function safeExternalUrl(value) {
    try {
      const parsed = new URL(String(value || ""));
      return ["http:", "https:"].includes(parsed.protocol) ? parsed.href : "#";
    } catch (_error) {
      return "#";
    }
  }

  function renderSources() {
    const sources = state.snapshot.source_registry?.sources || [];
    $("source-list").innerHTML = sources.length ? sources.map((source) => {
      const freshness = sourceFreshness(source);
      return `
      <article class="source-card">
        <a href="${escapeHtml(safeExternalUrl(source.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.title)}</a>
        <p>${escapeHtml(source.source_id)} · 核验 ${escapeHtml(source.verified_at)}</p>
        <div class="source-tags">
          <span>${escapeHtml(source.authority)}</span>
          <span class="${source.volatility === "volatile" ? "volatile" : ""}">${escapeHtml(source.volatility)}</span>
          <span>${escapeHtml(source.domain)}</span>
          <span class="${freshness.stale ? "stale" : "fresh"}">${escapeHtml(freshness.label)}</span>
        </div>
      </article>`;
    }).join("") : `<div class="empty-state"><span>尚无来源登记</span></div>`;
  }

  function renderVersions() {
    const versions = state.snapshot.versions || [];
    $("version-list").innerHTML = versions.length ? versions.map((version) => `
      <article class="version-card">
        <span class="status ${statusClass(version.status)}">${escapeHtml(labels[version.status] || version.status)}</span>
        <p>${escapeHtml(version.version_id)}<br>${escapeHtml(version.change_set_id || version.rolled_back_version_id || "")}</p>
      </article>`).join("") : `<div class="empty-state"><strong>尚未应用规则版本</strong><span>批准不等于应用；版本只在精确变更集通过测试后出现。</span></div>`;
  }

  function render() {
    renderSummary();
    renderCandidates();
    renderDetail();
    renderSources();
    renderVersions();
  }

  async function load() {
    $("refresh-btn").disabled = true;
    try {
      state.snapshot = await api("/api/evolution/status");
      if (!state.snapshot.candidates?.some((item) => item.candidate_id === state.selectedId)) state.selectedId = null;
      render();
    } finally {
      $("refresh-btn").disabled = false;
    }
  }

  async function decide(decision) {
    const candidate = (state.snapshot.candidates || []).find((item) => item.candidate_id === state.selectedId);
    const note = $("decision-note")?.value.trim();
    if (!note) {
      notice("请先填写人工裁决说明。", true);
      $("decision-note")?.focus();
      return;
    }
    await api("/api/evolution/decisions", {
      method: "POST",
      body: JSON.stringify({
        candidate_id: state.selectedId,
        decision,
        note,
        candidate_revision_sha256: candidate?.approval_binding?.candidate_revision_sha256 || "",
        evidence_bundle_sha256: candidate?.approval_binding?.evidence_bundle_sha256 || "",
      }),
    });
    notice("裁决已记录；没有自动修改任何规则。");
    await load();
  }

  document.addEventListener("click", (event) => {
    const candidate = event.target.closest("[data-candidate-id]");
    if (candidate) {
      state.selectedId = candidate.dataset.candidateId;
      render();
      return;
    }
    const decision = event.target.closest("[data-decision]");
    if (decision) decide(decision.dataset.decision).catch((error) => notice(error.message, true));
  });
  $("refresh-btn").addEventListener("click", () => load().catch((error) => notice(error.message, true)));
  load().catch((error) => {
    $("detail-panel").innerHTML = `<div class="empty-state"><strong>演化数据读取失败</strong><span>${escapeHtml(error.message)}</span></div>`;
    notice(error.message, true);
  });
})();
