// Zero-build, offline-safe bilingual (ZH default / EN) frontend for WebSwarm.

const I18N = {
  zh: {
    pageTitle: "WebSwarm · 递归多智能体 Web 搜索",
    langToggle: "EN",
    subtitle: "递归多智能体 Web 搜索",
    researchTask: "研究任务",
    queryPlaceholder: "输入深度推理、广度表格收集或深广交织的 Web 搜索任务...",
    optRecursive: "递归委派 (Recursive)",
    optProbing: "网页结构探测 (Web-Probing)",
    optExperience: "Scout 经验复用",
    forceModeLabel: "强制模式（消融实验）",
    modeDynamic: "动态路由（默认）",
    modeAllWide: "全部强制 wide (All-to-wide)",
    modeAllDeep: "全部强制 deep (All-to-deep)",
    modeForceEC: "强制 entity_collect",
    modeFlatAtom: "扁平 atom (单层 ReAct)",
    maxDepth: "最大深度",
    toolBudget: "工具预算",
    startBtn: "开始运行",
    cancelBtn: "取消",
    metaModel: "模型",
    metaSearch: "搜索",
    metaFetch: "抓取",
    runHistory: "运行历史",
    refreshTitle: "刷新",
    metricStatus: "状态",
    metricNodes: "节点数",
    metricDepth: "最大深度",
    metricTools: "Web 工具",
    metricTokens: "Token 消耗",
    metricDuration: "耗时",
    tabTree: "递归委派树",
    tabAnswer: "最终答案与表格",
    tabEvents: "实时事件流",
    copyMd: "复制 Markdown",
    copiedMd: "已复制",
    nodeInspector: "节点详情",
    selectNodeTitle: "请选择节点",
    selectNodeHint: "点击递归委派树中的任意节点，查看其局部目标、Web-Probing 拓扑报告、Scout 经验传递、工具调用轨迹与输出结果。",
    readyTitle: "准备就绪",
    readyDesc: "在左侧输入研究任务开始执行，或点击运行历史回放已保存的递归委派树。",
    waitingTreeTitle: "等待委派树生成",
    waitingTreeDesc: "Root 调度器正在初始化...",
    noRunSelected: "未选择运行记录",
    runLabel: "运行 ID",
    noAnswerYet: "Root 调度器调用 submit_answer 后，最终答案与表格将显示在此处。",
    noHistoryYet: "暂无历史运行记录。",
    nodesUnit: "节点",
    toolsUnit: "工具",
    badgeScout: "探路 Scout",
    badgeProbe: "探测",
    badgeExpInjected: "已注入经验",
    badgeExpExtracted: "已提炼经验",
    inspObjective: "局部目标",
    inspDepth: "深度",
    inspStatus: "状态",
    inspConfidence: "置信度",
    inspProbeReport: "Web-Probing 拓扑报告",
    inspExtractedExp: "提炼的兄弟经验（已广播给同构子节点）",
    inspInjectedExp: "注入的兄弟经验",
    inspNodeOutput: "节点输出",
    inspGaps: "未解决缺口",
    inspToolCalls: "Web 工具调用记录",
    inspSources: "参考来源",
    statusMap: {
      idle: "空闲",
      pending: "等待中",
      probing: "探测中",
      running: "运行中",
      completed: "已完成",
      failed: "失败",
      cancelled: "已取消",
    },
    confMap: { high: "高", medium: "中", low: "低" },
  },
  en: {
    pageTitle: "WebSwarm · Recursive Multi-Agent Web Search",
    langToggle: "中文",
    subtitle: "Recursive Multi-Agent Search",
    researchTask: "Research Task",
    queryPlaceholder: "Enter a deep reasoning, wide table-filling, or deep-and-wide web research task...",
    optRecursive: "Recursive Delegation",
    optProbing: "Web-Probing",
    optExperience: "Scout Experience",
    forceModeLabel: "Force Mode (Ablation)",
    modeDynamic: "Dynamic (Default)",
    modeAllWide: "All-to-wide",
    modeAllDeep: "All-to-deep",
    modeForceEC: "Force entity_collect",
    modeFlatAtom: "Flat atom (ReAct)",
    maxDepth: "Max Depth",
    toolBudget: "Tool Budget",
    startBtn: "Start WebSwarm",
    cancelBtn: "Cancel",
    metaModel: "Model",
    metaSearch: "Search",
    metaFetch: "Fetch",
    runHistory: "Run History",
    refreshTitle: "Refresh",
    metricStatus: "Status",
    metricNodes: "Nodes",
    metricDepth: "Max Depth",
    metricTools: "Web Tools",
    metricTokens: "Tokens",
    metricDuration: "Duration",
    tabTree: "Recursive Delegation Tree",
    tabAnswer: "Final Answer & Table",
    tabEvents: "Live Event Stream",
    copyMd: "Copy Markdown",
    copiedMd: "Copied!",
    nodeInspector: "Node Inspector",
    selectNodeTitle: "Select a node",
    selectNodeHint: "Click any node in the recursive delegation tree to inspect its local objective, Web-Probing topology report, sibling scout experience, tool traces, and answer.",
    readyTitle: "Ready to Orchestrate",
    readyDesc: "Submit a research task on the left or pick a previous run from history to inspect its recursive delegation tree.",
    waitingTreeTitle: "No Delegation Tree Yet",
    waitingTreeDesc: "Waiting for Root Orchestrator to start...",
    noRunSelected: "No run selected",
    runLabel: "Run",
    noAnswerYet: "Final answer will appear here once the Root Orchestrator calls submit_answer.",
    noHistoryYet: "No saved runs yet.",
    nodesUnit: "nodes",
    toolsUnit: "tools",
    badgeScout: "SCOUT",
    badgeProbe: "probe",
    badgeExpInjected: "+exp",
    badgeExpExtracted: "exp extracted",
    inspObjective: "Local Objective",
    inspDepth: "depth",
    inspStatus: "status",
    inspConfidence: "confidence",
    inspProbeReport: "Web-Probing Report",
    inspExtractedExp: "Extracted Sibling Experience (Broadcast to Siblings)",
    inspInjectedExp: "Injected Sibling Experience",
    inspNodeOutput: "Node Output",
    inspGaps: "Unresolved Gaps",
    inspToolCalls: "Web Tool Calls",
    inspSources: "Sources",
    statusMap: {
      idle: "IDLE",
      pending: "PENDING",
      probing: "PROBING",
      running: "RUNNING",
      completed: "COMPLETED",
      failed: "FAILED",
      cancelled: "CANCELLED",
    },
    confMap: { high: "high", medium: "medium", low: "low" },
  },
};

function getInitialLang() {
  try {
    const saved = localStorage.getItem("webswarm_lang");
    if (saved === "zh" || saved === "en") return saved;
  } catch (_) {}
  return "zh";
}

const state = {
  lang: getInitialLang(),
  runId: null,
  status: "idle",
  rootNodeId: null,
  nodes: {},
  selectedNodeId: null,
  finalAnswer: "",
  events: [],
  historyRuns: [],
  metrics: {
    total_nodes: 0,
    max_depth_reached: 0,
    total_tool_calls: 0,
    prompt_tokens: 0,
    completion_tokens: 0,
    duration_seconds: 0,
  },
  eventSource: null,
};

const $ = (id) => document.getElementById(id);
const t = (key) => (I18N[state.lang] && I18N[state.lang][key]) ?? I18N.zh[key] ?? key;
const tStatus = (s) => (I18N[state.lang].statusMap || {})[s] || String(s || "").toUpperCase();
const tConf = (c) => (I18N[state.lang].confMap || {})[c] || String(c || "");

function applyStaticI18n() {
  document.documentElement.lang = state.lang === "zh" ? "zh-CN" : "en";
  document.title = t("pageTitle");
  const toggleBtn = $("lang-toggle-btn");
  if (toggleBtn) toggleBtn.textContent = t("langToggle");

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    el.title = t(el.dataset.i18nTitle);
  });

  updateMetricsUI();
  renderTree();
  renderInspector();
  renderAnswer();
  renderHistory();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Lightweight built-in GFM Markdown + Table renderer (zero external CDN dependency)
function renderMarkdown(md) {
  if (!md) return "<p class='muted'>(empty)</p>";
  let text = String(md).trim();
  const outerFence = text.match(/^```(?:markdown|md)?\n([\s\S]*?)\n```$/i);
  if (outerFence) text = outerFence[1];

  const lines = text.split(/\r?\n/);
  const out = [];
  let i = 0;

  const inlineFormat = (s) =>
    escapeHtml(s)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\*([^*]+)\*/g, "<em>$1</em>")
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener" style="color:#38bdf8">$1</a>');

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim().startsWith("```")) {
      const codeLines = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      i++;
      out.push(`<pre><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
      continue;
    }

    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])
    ) {
      const parseRow = (r) =>
        r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
      const headers = parseRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") {
        rows.push(parseRow(lines[i]));
        i++;
      }
      const ths = headers.map((h) => `<th>${inlineFormat(h)}</th>`).join("");
      const trs = rows
        .map((r) => `<tr>${headers.map((_, idx) => `<td>${inlineFormat(r[idx] ?? "")}</td>`).join("")}</tr>`)
        .join("");
      out.push(`<table><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`);
      continue;
    }

    const hm = line.match(/^(#{1,4})\s+(.+)/);
    if (hm) {
      const lvl = hm[1].length;
      out.push(`<h${lvl}>${inlineFormat(hm[2])}</h${lvl}>`);
      i++;
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(`<li>${inlineFormat(lines[i].replace(/^\s*[-*]\s+/, ""))}</li>`);
        i++;
      }
      out.push(`<ul>${items.join("")}</ul>`);
      continue;
    }

    if (line.trim() === "") {
      i++;
      continue;
    }

    out.push(`<p>${inlineFormat(line)}</p>`);
    i++;
  }
  return out.join("\n");
}

function updateMetricsUI() {
  const pill = $("m-status");
  pill.textContent = tStatus(state.status);
  pill.className = `status-pill ${state.status}`;

  const nodeCount = Object.keys(state.nodes).length || state.metrics.total_nodes || 0;
  const maxDepth = Math.max(
    state.metrics.max_depth_reached || 0,
    ...Object.values(state.nodes).map((n) => n.depth || 0),
    0
  );
  const totalTools =
    state.metrics.total_tool_calls ||
    Object.values(state.nodes).reduce((acc, n) => acc + (n.tool_calls || 0), 0);
  const totalTokens = (state.metrics.prompt_tokens || 0) + (state.metrics.completion_tokens || 0);

  $("m-nodes").textContent = String(nodeCount);
  $("m-depth").textContent = String(maxDepth);
  $("m-tools").textContent = String(totalTools);
  $("m-tokens").textContent = totalTokens.toLocaleString();
  $("m-duration").textContent = `${Number(state.metrics.duration_seconds || 0).toFixed(1)}s`;
  $("cancel-btn").disabled = state.status !== "running";
}

function renderTreeNode(nodeId) {
  const n = state.nodes[nodeId];
  if (!n) return "";
  const selectedCls = state.selectedNodeId === nodeId ? "selected" : "";
  const scoutBadge = n.is_scout ? `<span class="badge scout">${escapeHtml(t("badgeScout"))}</span>` : "";
  const probeBadge =
    n.web_structure_hint && n.web_structure_hint.topology
      ? `<span class="badge probe">${escapeHtml(t("badgeProbe"))}: ${escapeHtml(n.web_structure_hint.topology)}</span>`
      : "";
  const expBadge = n.injected_experience
    ? `<span class="badge exp">${escapeHtml(t("badgeExpInjected"))}</span>`
    : n.extracted_experience
      ? `<span class="badge exp">${escapeHtml(t("badgeExpExtracted"))}</span>`
      : "";

  const childrenHtml = (n.children || [])
    .filter((cid) => Boolean(state.nodes[cid]))
    .map((cid) => renderTreeNode(cid))
    .join("");

  return `
    <li class="tree-item">
      <div class="tree-card mode-${escapeHtml(n.mode)} ${selectedCls}" data-node-id="${escapeHtml(nodeId)}">
        <div class="card-top">
          <span class="dot ${escapeHtml(n.status)}"></span>
          <span class="badge mode-${escapeHtml(n.mode)}">${escapeHtml(n.mode)}</span>
          <span class="card-label">${escapeHtml(n.label || n.node_id)}</span>
          ${scoutBadge}${probeBadge}${expBadge}
          <span class="card-meta">
            <span>d=${n.depth}</span>
            <span>${escapeHtml(t("toolsUnit"))}=${n.tool_calls || 0}</span>
            <span>${escapeHtml(tConf(n.confidence || "high"))}</span>
          </span>
        </div>
        <div class="card-task">${escapeHtml(n.task)}</div>
      </div>
      ${childrenHtml ? `<ul class="tree-branch">${childrenHtml}</ul>` : ""}
    </li>
  `;
}

function renderTree() {
  const canvas = $("tree-canvas");
  if (!state.rootNodeId || !state.nodes[state.rootNodeId]) {
    if (state.status === "running") {
      canvas.innerHTML = `<div class="empty-state"><h2>${escapeHtml(t("waitingTreeTitle"))}</h2><p>${escapeHtml(t("waitingTreeDesc"))}</p></div>`;
    } else {
      canvas.innerHTML = `<div class="empty-state"><h2>${escapeHtml(t("readyTitle"))}</h2><p>${escapeHtml(t("readyDesc"))}</p></div>`;
    }
    return;
  }
  canvas.innerHTML = `<div class="tree-root"><ul class="tree-branch">${renderTreeNode(state.rootNodeId)}</ul></div>`;
  canvas.querySelectorAll(".tree-card").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedNodeId = el.dataset.nodeId;
      renderTree();
      renderInspector();
    });
  });
}

function renderInspector() {
  const n = state.nodes[state.selectedNodeId];
  if (!n) {
    $("insp-title").textContent = t("selectNodeTitle");
    $("insp-mode").textContent = "-";
    $("insp-mode").className = "badge mode-root";
    $("insp-body").innerHTML = `<p class="muted">${escapeHtml(t("selectNodeHint"))}</p>`;
    return;
  }

  $("insp-title").textContent = n.label || n.node_id;
  $("insp-mode").textContent = n.mode;
  $("insp-mode").className = `badge mode-${n.mode}`;

  const blocks = [];
  blocks.push(`
    <div class="insp-block">
      <h4>${escapeHtml(t("inspObjective"))} (${escapeHtml(t("inspDepth"))}=${n.depth}, ${escapeHtml(t("inspStatus"))}=${escapeHtml(tStatus(n.status))}, ${escapeHtml(t("inspConfidence"))}=${escapeHtml(tConf(n.confidence))})</h4>
      <pre class="insp-pre">${escapeHtml(n.task)}</pre>
    </div>
  `);

  if (n.web_structure_hint) {
    blocks.push(`
      <div class="insp-block">
        <h4>${escapeHtml(t("inspProbeReport"))} (${escapeHtml(n.web_structure_hint.topology)})</h4>
        <pre class="insp-pre">${escapeHtml(n.web_structure_hint.raw_report || "")}</pre>
      </div>
    `);
  }

  if (n.extracted_experience) {
    blocks.push(`
      <div class="insp-block">
        <h4>${escapeHtml(t("inspExtractedExp"))}</h4>
        <pre class="insp-pre">${escapeHtml(n.extracted_experience)}</pre>
      </div>
    `);
  }

  if (n.injected_experience) {
    blocks.push(`
      <div class="insp-block">
        <h4>${escapeHtml(t("inspInjectedExp"))}</h4>
        <pre class="insp-pre">${escapeHtml(n.injected_experience)}</pre>
      </div>
    `);
  }

  if (n.answer) {
    blocks.push(`
      <div class="insp-block">
        <h4>${escapeHtml(t("inspNodeOutput"))}</h4>
        <pre class="insp-pre">${escapeHtml(n.answer)}</pre>
      </div>
    `);
  }

  if (n.gaps && n.gaps.length) {
    blocks.push(`
      <div class="insp-block">
        <h4>${escapeHtml(t("inspGaps"))}</h4>
        <pre class="insp-pre">${escapeHtml(n.gaps.join("\n"))}</pre>
      </div>
    `);
  }

  if (n.tool_traces && n.tool_traces.length) {
    const items = n.tool_traces
      .map(
        (tr) => `
        <div class="tool-item">
          <div><strong>${escapeHtml(tr.tool_name)}</strong> <span class="muted">(${tr.duration_ms}ms)</span></div>
          <pre class="insp-pre muted">${escapeHtml(JSON.stringify(tr.arguments))}</pre>
          <pre class="insp-pre">${escapeHtml(tr.output_preview)}</pre>
        </div>`
      )
      .join("");
    blocks.push(`<div class="insp-block"><h4>${escapeHtml(t("inspToolCalls"))} (${n.tool_traces.length})</h4>${items}</div>`);
  }

  if (n.sources && n.sources.length) {
    const links = n.sources
      .map((u) => `<div><a href="${escapeHtml(u)}" target="_blank" rel="noopener" style="color:#38bdf8">${escapeHtml(u)}</a></div>`)
      .join("");
    blocks.push(`<div class="insp-block"><h4>${escapeHtml(t("inspSources"))} (${n.sources.length})</h4>${links}</div>`);
  }

  $("insp-body").innerHTML = blocks.join("");
}

function renderAnswer() {
  $("answer-run-id").textContent = state.runId ? `${t("runLabel")}: ${state.runId}` : t("noRunSelected");
  const box = $("answer-content");
  if (!state.finalAnswer) {
    box.className = "markdown-body empty-state";
    box.innerHTML = `<p>${escapeHtml(t("noAnswerYet"))}</p>`;
    return;
  }
  box.className = "markdown-body";
  box.innerHTML = renderMarkdown(state.finalAnswer);
}

function renderHistory() {
  const list = $("history-list");
  if (!state.historyRuns.length) {
    list.innerHTML = `<p class="muted" style="font-size:12px">${escapeHtml(t("noHistoryYet"))}</p>`;
    return;
  }
  list.innerHTML = state.historyRuns
    .map(
      (r) => `
      <div class="history-item ${r.run_id === state.runId ? "active" : ""}" data-run-id="${escapeHtml(r.run_id)}">
        <div class="history-query">${escapeHtml(r.query)}</div>
        <div class="history-sub">
          <span>${escapeHtml(tStatus(r.status))}</span>
          <span>${(r.metrics && r.metrics.total_nodes) || 0} ${escapeHtml(t("nodesUnit"))} · ${(r.metrics && r.metrics.total_tool_calls) || 0} ${escapeHtml(t("toolsUnit"))}</span>
        </div>
      </div>`
    )
    .join("");

  list.querySelectorAll(".history-item").forEach((el) => {
    el.addEventListener("click", async () => {
      closeStream();
      await loadSnapshot(el.dataset.runId, true);
      renderHistory();
    });
  });
}

function appendEventLog(ev) {
  state.events.push(ev);
  const log = $("events-log");
  const row = document.createElement("div");
  row.className = "event-row";
  row.textContent = `[${(ev.timestamp || "").slice(11, 19)}] ${ev.type} ${ev.node_id || ""} ${JSON.stringify(ev.payload).slice(0, 220)}`;
  log.prepend(row);
}

function applyEvent(ev) {
  appendEventLog(ev);
  const p = ev.payload || {};

  if (ev.type === "run_started") {
    state.status = "running";
    state.rootNodeId = p.root_node_id || state.rootNodeId;
  } else if (ev.type === "node_created") {
    state.nodes[p.node_id] = {
      ...p,
      children: p.children || [],
      tool_traces: p.tool_traces || [],
    };
    if (p.parent_id && state.nodes[p.parent_id]) {
      const ch = state.nodes[p.parent_id].children;
      if (!ch.includes(p.node_id)) ch.push(p.node_id);
    }
    if (!state.rootNodeId && p.mode === "root") state.rootNodeId = p.node_id;
    if (!state.selectedNodeId) state.selectedNodeId = p.node_id;
  } else if (ev.type === "node_probing" && state.nodes[ev.node_id]) {
    state.nodes[ev.node_id].status = "probing";
  } else if (ev.type === "node_probed" && state.nodes[ev.node_id]) {
    state.nodes[ev.node_id].status = "running";
    state.nodes[ev.node_id].web_structure_hint = p;
  } else if (ev.type === "node_tool_call" && state.nodes[ev.node_id]) {
    const node = state.nodes[ev.node_id];
    node.tool_calls = (node.tool_calls || 0) + 1;
    node.tool_traces = node.tool_traces || [];
    node.tool_traces.push(p);
  } else if (ev.type === "experience_extracted" && state.nodes[ev.node_id]) {
    state.nodes[ev.node_id].extracted_experience = p.experience;
  } else if (ev.type === "node_completed" && state.nodes[ev.node_id]) {
    const node = state.nodes[ev.node_id];
    node.status = p.status || "completed";
    node.confidence = p.confidence || node.confidence;
    if (p.answer_preview && !node.answer) node.answer = p.answer_preview;
    if (p.gaps) node.gaps = p.gaps;
    if (p.error) node.error = p.error;
  } else if (ev.type === "run_completed") {
    state.status = p.status || "completed";
    state.finalAnswer = p.final_answer || p.error || "";
    if (p.metrics) state.metrics = p.metrics;
    loadSnapshot(state.runId, false);
    loadHistory();
  }

  updateMetricsUI();
  renderTree();
  renderInspector();
  renderAnswer();
}

function closeStream() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
}

function subscribeToRun(runId) {
  closeStream();
  const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);
  state.eventSource = es;
  const types = [
    "run_started",
    "node_created",
    "node_probing",
    "node_probed",
    "node_tool_call",
    "experience_extracted",
    "scout_circuit_breaker",
    "budget_short_circuit",
    "node_completed",
    "run_completed",
  ];
  types.forEach((evType) => {
    es.addEventListener(evType, (msg) => {
      try {
        applyEvent(JSON.parse(msg.data));
      } catch (e) {
        console.error(e);
      }
      if (evType === "run_completed") closeStream();
    });
  });
  es.onerror = () => closeStream();
}

async function loadSnapshot(runId, clearEvents = true) {
  if (!runId) return;
  const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}`);
  if (!resp.ok) return;
  const snap = await resp.json();
  state.runId = snap.run_id;
  state.status = snap.status;
  state.rootNodeId = snap.root_node_id;
  state.nodes = snap.nodes || {};
  state.finalAnswer = snap.final_answer || snap.error || "";
  state.metrics = snap.metrics || state.metrics;
  if (!state.selectedNodeId || !state.nodes[state.selectedNodeId]) {
    state.selectedNodeId = state.rootNodeId;
  }
  if (clearEvents) {
    state.events = [];
    $("events-log").innerHTML = "";
  }
  updateMetricsUI();
  renderTree();
  renderInspector();
  renderAnswer();
}

async function loadConfig() {
  const resp = await fetch("/api/config");
  if (!resp.ok) return;
  const cfg = await resp.json();
  $("meta-model").textContent = cfg.model;
  $("meta-search").textContent = cfg.search_provider;
  $("meta-fetch").textContent = cfg.fetch_provider;
  $("opt-max-depth").value = cfg.guardrails.max_depth;
  $("opt-max-tools").value = cfg.guardrails.max_tool_calls;
  $("opt-recursive").checked = cfg.ablations.enable_recursive;
  $("opt-probing").checked = cfg.ablations.enable_web_probing;
  $("opt-experience").checked = cfg.ablations.enable_experience;
  $("opt-force-mode").value = cfg.ablations.force_mode || "";
}

async function loadHistory() {
  const resp = await fetch("/api/runs");
  if (!resp.ok) return;
  state.historyRuns = await resp.json();
  renderHistory();
}

async function startRun() {
  const query = $("query-input").value.trim();
  if (!query) return;

  closeStream();
  state.nodes = {};
  state.rootNodeId = null;
  state.selectedNodeId = null;
  state.finalAnswer = "";
  state.events = [];
  $("events-log").innerHTML = "";
  state.status = "running";
  updateMetricsUI();
  renderTree();

  const payload = {
    query,
    enable_recursive: $("opt-recursive").checked,
    enable_web_probing: $("opt-probing").checked,
    enable_experience: $("opt-experience").checked,
    force_mode: $("opt-force-mode").value || "",
    max_depth: Number($("opt-max-depth").value) || 4,
    max_tool_calls: Number($("opt-max-tools").value) || 120,
  };

  const resp = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    state.status = "failed";
    updateMetricsUI();
    return;
  }
  const data = await resp.json();
  state.runId = data.run_id;
  subscribeToRun(data.run_id);
  loadHistory();
}

// Wire events
$("lang-toggle-btn").addEventListener("click", () => {
  state.lang = state.lang === "zh" ? "en" : "zh";
  try {
    localStorage.setItem("webswarm_lang", state.lang);
  } catch (_) {}
  applyStaticI18n();
});

$("run-btn").addEventListener("click", startRun);
$("cancel-btn").addEventListener("click", async () => {
  if (!state.runId) return;
  await fetch(`/api/runs/${encodeURIComponent(state.runId)}/cancel`, { method: "POST" });
});
$("refresh-history-btn").addEventListener("click", loadHistory);
$("copy-answer-btn").addEventListener("click", async () => {
  if (state.finalAnswer && navigator.clipboard) {
    await navigator.clipboard.writeText(state.finalAnswer);
    const btn = $("copy-answer-btn");
    btn.textContent = t("copiedMd");
    setTimeout(() => {
      btn.textContent = t("copyMd");
    }, 1400);
  }
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// Boot
applyStaticI18n();
loadConfig();
loadHistory();
