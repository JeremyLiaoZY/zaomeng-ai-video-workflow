(function () {
  "use strict";

  const MODE_INFO = {
    workflow: { label: "制作流", note: "五阶段主链与审核状态" },
    assets: { label: "资产关系", note: "真实资产到视频任务的引用" },
    shots: { label: "镜头调度", note: "分镜、资产与生成单元" },
  };
  const NODE_WIDTH = { stage: 266, asset: 252, shot: 278, video: 264 };
  const NODE_HEIGHT = { stage: 150, asset: 196, shot: 184, video: 154 };
  let ctx = null;
  let saveTimer = 0;

  function initialState() {
    return {
      mode: "workflow",
      revision: 0,
      modeStates: {},
      currentGraph: null,
      selectedNodeId: "",
      selectedEdgeId: "",
      connectingFrom: "",
      dirty: false,
      saveState: "saved",
      interaction: null,
      suppressClick: false,
      projectKey: "",
      initialFitModes: {},
    };
  }

  function canvasState() {
    return ctx.state.canvas;
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function defaultModeState() {
    return { viewport: { x: 80, y: 80, zoom: 1 }, nodes: {}, manual_edges: [] };
  }

  function resetForSnapshot() {
    const canvas = canvasState();
    const layout = ctx.state.snapshot?.canvas_layout || {};
    canvas.projectKey = ctx.state.snapshot?.project_key || "";
    canvas.revision = Number(layout.revision || 0);
    canvas.modeStates = clone(layout.modes || {});
    Object.keys(MODE_INFO).forEach((mode) => {
      if (!canvas.modeStates[mode]) canvas.modeStates[mode] = defaultModeState();
    });
    canvas.currentGraph = null;
    canvas.selectedNodeId = "";
    canvas.selectedEdgeId = "";
    canvas.connectingFrom = "";
    canvas.dirty = false;
    canvas.saveState = "saved";
    canvas.interaction = null;
    canvas.initialFitModes = {};
  }

  function modeState(mode = canvasState().mode) {
    const canvas = canvasState();
    if (!canvas.modeStates[mode]) canvas.modeStates[mode] = defaultModeState();
    return canvas.modeStates[mode];
  }

  function statusFromReview(review, available = true) {
    if (!available) return { tone: "pending", label: "待进入" };
    const human = String(review?.human_review || review?.human?.status || "");
    const explicitSemantic = review && Object.prototype.hasOwnProperty.call(review, "semantic_ai_review");
    const semantic = String(explicitSemantic ? review.semantic_ai_review : (review?.ai_review || review?.ai?.status || ""));
    const validation = String(review?.validation_pass || "");
    if (human === "approved") return { tone: "approved", label: "人工通过" };
    if (human.includes("reject")) return { tone: "rejected", label: "人工退回" };
    if (["approved", "pass", "passed"].includes(semantic)) return { tone: "pending", label: "AI通过·待人工" };
    if (["rejected", "failed", "blocked", "rework_required", "stale"].includes(semantic)) return { tone: "rejected", label: "AI退回" };
    if (["approved", "pass", "passed"].includes(validation)) return { tone: "pending", label: "结构通过·待AI审" };
    if (["rejected", "failed", "blocked", "rework_required", "stale"].includes(validation)) return { tone: "rejected", label: "结构验证未通过" };
    return { tone: "pending", label: "待审核" };
  }

  function statusFromAsset(asset) {
    const human = asset.review?.human?.status;
    const ai = asset.review?.ai?.status;
    if (human === "approved" || asset.status === "approved") return { tone: "approved", label: "已批准" };
    if (human === "rejected" || ai === "rejected" || asset.status === "rejected") return { tone: "rejected", label: "已退回" };
    if (ai === "approved") return { tone: "pending", label: "AI通过" };
    if (asset.media_exists) return { tone: "pending", label: "待审核" };
    return { tone: "pending", label: "待生成" };
  }

  function addPositions(graph, useLayout) {
    const saved = useLayout ? modeState().nodes : {};
    graph.nodes.forEach((node) => {
      const position = saved[node.id];
      if (position) {
        node.x = Number(position.x);
        node.y = Number(position.y);
      }
      node.width = node.width || NODE_WIDTH[node.kind] || 252;
      node.height = node.height || NODE_HEIGHT[node.kind] || 160;
    });
    const nodeIds = new Set(graph.nodes.map((node) => node.id));
    const manual = modeState().manual_edges
      .filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target))
      .map((edge) => ({ ...edge, kind: "manual", derived: false }));
    const seen = new Set();
    graph.edges = [...graph.edges, ...manual].filter((edge) => {
      if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target) || edge.source === edge.target || seen.has(edge.id)) return false;
      seen.add(edge.id);
      return true;
    });
    graph.nodeMap = new Map(graph.nodes.map((node) => [node.id, node]));
    return graph;
  }

  function buildWorkflowGraph(useLayout = true) {
    const stages = ctx.state.snapshot.stage_summary || [];
    const nodes = stages.map((stage, index) => {
      const status = statusFromReview(stage.review, stage.available);
      return {
        id: "stage:" + stage.id,
        kind: "stage",
        index: String(index + 1).padStart(2, "0"),
        title: stage.label,
        subtitle: stage.available ? "项目产物已登记" : "尚未形成可读产物",
        copy: stage.description,
        badge: status.label,
        tone: status.tone,
        unavailable: !stage.available,
        x: index < 3 ? 120 + index * 330 : 780 - (index - 3) * 330,
        y: index < 3 ? 120 : 350,
        open: { view: stage.view || "overview", tab: stage.tab || "" },
        source: stage.id,
      };
    });
    const edges = nodes.slice(1).map((node, index) => ({
      id: "sequence:" + nodes[index].id + ":" + node.id,
      source: nodes[index].id,
      target: node.id,
      kind: "sequence",
      derived: true,
    }));
    return addPositions({ nodes, edges }, useLayout);
  }

  function visibleAssets() {
    return (ctx.state.snapshot.assets || []).filter((asset) => !asset.hidden_from_library);
  }

  function buildAssetGraph(useLayout = true) {
    const typeOrder = ["character", "scene", "prop", "palette", "voice", "composition"];
    const groups = new Map(typeOrder.map((type) => [type, []]));
    visibleAssets().forEach((asset) => {
      if (!groups.has(asset.type)) groups.set(asset.type, []);
      groups.get(asset.type).push(asset);
    });
    const nodes = [];
    const assetNodeByKey = new Map();
    const assetNodeByAssetId = new Map();
    [...groups.entries()].forEach(([type, assets], column) => {
      let nextY = 50;
      assets.forEach((asset, row) => {
        const status = statusFromAsset(asset);
        const id = "asset:" + asset.id;
        const nodeHeight = asset.media_exists ? 276 : 168;
        const node = {
          id,
          kind: "asset",
          index: String(row + 1).padStart(2, "0"),
          title: asset.reference_name || asset.name,
          subtitle: (asset.type_label || type) + " · " + (asset.variant || "基础"),
          copy: asset.usage_context || (asset.details || []).join("；") || asset.path,
          badge: status.label,
          tone: status.tone,
          image: asset.media_exists ? asset.media_url : "",
          x: 60 + column * 310,
          y: nextY,
          height: nodeHeight,
          relatedAssetId: asset.id,
          source: asset.path,
          open: { view: asset.is_text_asset ? "characters" : "assets", assetId: asset.id },
        };
        nodes.push(node);
        nextY += nodeHeight + 36;
        assetNodeByKey.set(asset.id, id);
        if (!assetNodeByAssetId.has(asset.asset_id) || asset.media_exists) assetNodeByAssetId.set(asset.asset_id, id);
      });
    });

    const edges = [];
    visibleAssets().forEach((asset) => {
      const target = assetNodeByKey.get(asset.id);
      (Array.isArray(asset.dependencies) ? asset.dependencies : []).forEach((dependency) => {
        const source = assetNodeByAssetId.get(String(dependency));
        if (source && target) edges.push({ id: "dependency:" + source + ":" + target, source, target, kind: "reference", derived: true });
      });
    });

    const videos = ctx.state.snapshot.video_manifest?.items || [];
    const videoX = 60 + Math.max(2, groups.size) * 310;
    videos.forEach((video, index) => {
      const id = "video:" + (video.unit_id || index + 1);
      nodes.push({
        id,
        kind: "video",
        index: video.unit_id || "V" + (index + 1),
        title: (video.unit_id || "视频任务") + " · " + (video.coverage || "生成单元"),
        subtitle: (video.target_model || "Seedance 2.0") + " · " + (video.internal_shot_count || 0) + "镜",
        copy: video.prompt_content || video.prompt_source || "等待提示词",
        badge: video.status === "approved" ? "已采用" : video.status === "planned" ? "待生成" : (video.status || "待处理"),
        tone: video.status === "approved" ? "approved" : "pending",
        x: videoX,
        y: 50 + index * 210,
        source: video.prompt_source,
        open: { view: "videos", videoUnitId: video.unit_id },
      });
      (video.reference_asset_keys || []).forEach((assetKey) => {
        const source = assetNodeByKey.get(assetKey);
        if (source) edges.push({ id: "reference:" + source + ":" + id, source, target: id, kind: "reference", derived: true });
      });
    });
    return addPositions({ nodes, edges }, useLayout);
  }

  function explicitAssetMatches(text, asset) {
    const source = String(text || "").toLocaleLowerCase();
    const candidates = [asset.asset_id, asset.reference_name, asset.name]
      .map((value) => String(value || "").trim().toLocaleLowerCase())
      .filter((value) => value.length >= 4);
    return candidates.some((value) => source.includes(value));
  }

  function buildShotGraph(useLayout = true) {
    const shots = ctx.state.snapshot.generation_unit?.shot_plan || ctx.state.snapshot.storyboard?.shot_plan || [];
    const nodes = shots.map((shot, index) => {
      const row = Math.floor(index / 4);
      const column = index % 4;
      const displayColumn = row % 2 ? 3 - column : column;
      return {
        id: "shot:" + shot.shot_number,
        kind: "shot",
        index: shot.shot_id || "S" + String(shot.shot_number).padStart(2, "0"),
        title: shot.shot_purpose || shot.action || "镜头" + shot.shot_number,
        subtitle: [shot.duration_note, shot.shot_size, shot.camera_angle].filter(Boolean).join(" · ") || "导演分镜",
        copy: shot.performance || shot.composition || shot.action || "等待镜头执行信息",
        badge: "已规划",
        tone: "approved",
        x: 80 + displayColumn * 330,
        y: 70 + row * 270,
        source: "02_shots · " + (shot.shot_id || shot.shot_number),
        relatedShot: Number(shot.shot_number),
        open: { view: "script", tab: "storyboard", shot: Number(shot.shot_number) },
      };
    });
    const edges = nodes.slice(1).map((node, index) => ({
      id: "sequence:" + nodes[index].id + ":" + node.id,
      source: nodes[index].id,
      target: node.id,
      kind: "sequence",
      derived: true,
    }));

    const matchedAssets = new Map();
    shots.forEach((shot) => {
      visibleAssets().forEach((asset) => {
        if (!explicitAssetMatches(shot.asset_references, asset)) return;
        matchedAssets.set(asset.id, asset);
        edges.push({
          id: "shot-reference:asset:" + asset.id + ":shot:" + shot.shot_number,
          source: "asset:" + asset.id,
          target: "shot:" + shot.shot_number,
          kind: "reference",
          derived: true,
        });
      });
    });
    const shotRows = Math.ceil(Math.max(1, shots.length) / 4);
    [...matchedAssets.values()].forEach((asset, index) => {
      const status = statusFromAsset(asset);
      const nodeHeight = asset.media_exists ? 276 : 168;
      nodes.push({
        id: "asset:" + asset.id,
        kind: "asset",
        index: "A" + String(index + 1).padStart(2, "0"),
        title: asset.reference_name || asset.name,
        subtitle: (asset.type_label || "资产") + " · " + (asset.variant || "基础"),
        copy: "正式分镜中的显式资产引用",
        badge: status.label,
        tone: status.tone,
        image: asset.media_exists ? asset.media_url : "",
        x: 80 + (index % 5) * 290,
        y: 100 + shotRows * 270 + Math.floor(index / 5) * 312,
        height: nodeHeight,
        source: asset.path,
        relatedAssetId: asset.id,
        open: { view: "assets", assetId: asset.id },
      });
    });

    const assetRows = Math.ceil(Math.max(1, matchedAssets.size) / 5);
    const videoY = 130 + shotRows * 270 + assetRows * 312;
    (ctx.state.snapshot.video_manifest?.items || []).forEach((video, index) => {
      const id = "video:" + (video.unit_id || index + 1);
      nodes.push({
        id,
        kind: "video",
        index: video.unit_id || "V" + (index + 1),
        title: (video.unit_id || "视频任务") + " · " + (video.coverage || "生成单元"),
        subtitle: (video.target_model || "Seedance 2.0") + " · " + (video.duration_seconds || "待定") + "秒",
        copy: video.prompt_content || video.prompt_source || "等待视频提示词",
        badge: video.status === "approved" ? "已采用" : "待生成",
        tone: video.status === "approved" ? "approved" : "pending",
        x: 80 + (index % 4) * 310,
        y: videoY + Math.floor(index / 4) * 200,
        source: video.prompt_source,
        open: { view: "videos", videoUnitId: video.unit_id },
      });
      (video.shot_ids || []).forEach((shotId) => {
        const source = "shot:" + Number(shotId);
        if (nodes.some((node) => node.id === source)) {
          edges.push({ id: "unit:" + source + ":" + id, source, target: id, kind: "sequence", derived: true });
        }
      });
    });
    return addPositions({ nodes, edges }, useLayout);
  }

  function buildGraph(useLayout = true) {
    if (canvasState().mode === "assets") return buildAssetGraph(useLayout);
    if (canvasState().mode === "shots") return buildShotGraph(useLayout);
    return buildWorkflowGraph(useLayout);
  }

  function nodeMarkup(node) {
    const e = ctx.escapeHtml;
    const preview = node.image ? '<img class="canvas-node-preview" src="' + e(node.image) + '" alt="" draggable="false">' : "";
    return '<article class="canvas-node kind-' + e(node.kind) + (node.unavailable ? ' unavailable' : '') + (canvasState().selectedNodeId === node.id ? ' selected' : '') + (canvasState().connectingFrom === node.id ? ' connecting' : '') + '" data-canvas-node="' + e(node.id) + '" tabindex="0" style="left:' + node.x + 'px;top:' + node.y + 'px">' +
      '<button class="canvas-port input" data-canvas-port="input" data-canvas-node-id="' + e(node.id) + '" title="把连线接到这里" aria-label="输入连接点"></button>' +
      '<button class="canvas-port output" data-canvas-port="output" data-canvas-node-id="' + e(node.id) + '" title="从这里创建人工连线" aria-label="输出连接点"></button>' +
      '<div class="canvas-node-head"><span class="canvas-node-index">' + e(node.index) + '</span><span class="canvas-node-title">' + e(node.title) + '</span><span class="canvas-node-badge ' + e(node.tone) + '">' + e(node.badge) + '</span></div>' +
      '<div class="canvas-node-body">' + preview + '<div class="canvas-node-sub">' + e(node.subtitle) + '</div><div class="canvas-node-copy">' + e(ctx.clampText(node.copy, 170)) + '</div><div class="canvas-node-foot"><span>' + e(node.kind === "stage" ? "阶段" : node.kind === "asset" ? "资产" : node.kind === "shot" ? "镜头" : "视频任务") + '</span><span>双击打开</span></div></div></article>';
  }

  function toolbarMarkup() {
    const canvas = canvasState();
    const stateClass = canvas.dirty ? "dirty" : canvas.saveState === "saved" ? "saved" : "";
    const stateText = canvas.saveState === "saving" ? "保存中" : canvas.dirty ? "未保存" : canvas.saveState === "error" ? "保存失败" : "已保存";
    const manualSelected = modeState().manual_edges.some((edge) => edge.id === canvas.selectedEdgeId);
    return '<div class="canvas-toolbar"><div class="canvas-mode-tabs">' + Object.entries(MODE_INFO).map(([key, item]) => '<button class="canvas-mode-tab ' + (canvas.mode === key ? 'active' : '') + '" data-canvas-mode="' + key + '">' + item.label + '</button>').join("") + '</div>' +
      '<span class="canvas-toolbar-divider"></span><button class="btn icon" data-canvas-action="zoom-out" title="缩小">−</button><span class="canvas-zoom-label">' + Math.round(modeState().viewport.zoom * 100) + '%</span><button class="btn icon" data-canvas-action="zoom-in" title="放大">+</button><button class="btn" data-canvas-action="fit">适应内容</button><button class="btn" data-canvas-action="arrange">自动排版</button><button class="btn danger" data-canvas-action="delete-edge"' + (manualSelected ? '' : ' disabled') + '>删除人工线</button><span class="canvas-toolbar-spacer"></span><span class="canvas-save-state ' + stateClass + '">' + stateText + '</span><button class="btn primary" data-canvas-action="save">保存画布</button></div>';
  }

  function render() {
    const graph = buildGraph(true);
    canvasState().currentGraph = graph;
    if (!graph.nodeMap.has(canvasState().selectedNodeId)) canvasState().selectedNodeId = "";
    const empty = graph.nodes.length ? "" : '<div class="canvas-empty">当前模式还没有可映射的真实项目数据。画布不会为了好看而虚构节点，请先完成对应阶段或登记资产。</div>';
    ctx.$("main-content").innerHTML = '<section class="canvas-shell">' + toolbarMarkup() + '<div id="production-canvas" class="canvas-viewport" aria-label="造梦舱生产画布"><div id="canvas-world" class="canvas-world"><svg id="canvas-edges" class="canvas-edge-layer" aria-hidden="true"></svg>' + graph.nodes.map(nodeMarkup).join("") + '</div>' + empty + '<div class="canvas-hint">拖动节点 · 拖动空白平移 · 滚轮缩放 · 从右端口连到左端口</div><div id="canvas-minimap" class="canvas-minimap"></div></div></section>';
    applyViewport();
    renderEdges();
    renderMinimap();
    const mode = canvasState().mode;
    if (!canvasState().initialFitModes[mode]) {
      canvasState().initialFitModes[mode] = true;
      const current = modeState(mode);
      const viewport = current.viewport || {};
      const hasSavedLayout = Object.keys(current.nodes || {}).length > 0 ||
        (current.manual_edges || []).length > 0 ||
        Number(viewport.x) !== 80 || Number(viewport.y) !== 80 || Number(viewport.zoom) !== 1;
      if (!hasSavedLayout && graph.nodes.length && mode === "workflow") fitGraph(false);
    }
  }

  function edgePath(edge) {
    const graph = canvasState().currentGraph;
    const source = graph.nodeMap.get(edge.source);
    const target = graph.nodeMap.get(edge.target);
    if (!source || !target) return "";
    if (Math.abs(target.y - source.y) < 48) {
      const forward = target.x >= source.x;
      const sx = forward ? source.x + source.width : source.x;
      const sy = source.y + source.height / 2;
      const tx = forward ? target.x : target.x + target.width;
      const ty = target.y + target.height / 2;
      const direction = forward ? 1 : -1;
      const bend = Math.max(72, Math.abs(tx - sx) * 0.42);
      return "M " + sx + " " + sy + " C " + (sx + bend * direction) + " " + sy + ", " + (tx - bend * direction) + " " + ty + ", " + tx + " " + ty;
    }
    if (target.x > source.x + source.width + 24 && Math.abs(target.y - source.y) < source.height) {
      const sx = source.x + source.width;
      const sy = source.y + source.height / 2;
      const tx = target.x;
      const ty = target.y + target.height / 2;
      const bend = Math.max(72, Math.abs(tx - sx) * 0.42);
      return "M " + sx + " " + sy + " C " + (sx + bend) + " " + sy + ", " + (tx - bend) + " " + ty + ", " + tx + " " + ty;
    }
    const sx = source.x + source.width / 2;
    const sy = source.y + source.height;
    const tx = target.x + target.width / 2;
    const ty = target.y;
    const bend = Math.max(64, Math.abs(ty - sy) * 0.52);
    return "M " + sx + " " + sy + " C " + sx + " " + (sy + bend) + ", " + tx + " " + (ty - bend) + ", " + tx + " " + ty;
  }

  function renderEdges() {
    const layer = ctx.$("canvas-edges");
    if (!layer) return;
    const e = ctx.escapeHtml;
    const paths = canvasState().currentGraph.edges.map((edge) => {
      const path = edgePath(edge);
      const selected = edge.id === canvasState().selectedEdgeId ? " selected" : "";
      return '<path class="canvas-edge-hit" data-canvas-edge="' + e(edge.id) + '" d="' + path + '"></path><path class="canvas-edge ' + e(edge.kind) + selected + '" d="' + path + '" marker-end="url(#canvas-arrow-' + e(edge.kind) + ')"></path>';
    }).join("");
    layer.innerHTML = '<defs><marker id="canvas-arrow-sequence" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#4db8a8"></path></marker><marker id="canvas-arrow-reference" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#7894a4"></path></marker><marker id="canvas-arrow-manual" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#d19a47"></path></marker></defs>' + paths;
  }

  function graphBounds() {
    const nodes = canvasState().currentGraph?.nodes || [];
    if (!nodes.length) return { minX: 0, minY: 0, maxX: 1000, maxY: 700, width: 1000, height: 700 };
    const minX = Math.min(...nodes.map((node) => node.x)) - 80;
    const minY = Math.min(...nodes.map((node) => node.y)) - 80;
    const maxX = Math.max(...nodes.map((node) => node.x + node.width)) + 80;
    const maxY = Math.max(...nodes.map((node) => node.y + node.height)) + 80;
    return { minX, minY, maxX, maxY, width: maxX - minX, height: maxY - minY };
  }

  function renderMinimap() {
    const target = ctx.$("canvas-minimap");
    const viewport = ctx.$("production-canvas");
    if (!target || !viewport) return;
    const bounds = graphBounds();
    const scale = Math.min(174 / bounds.width, 106 / bounds.height);
    const offsetX = 8 - bounds.minX * scale;
    const offsetY = 8 - bounds.minY * scale;
    const shapes = canvasState().currentGraph.nodes.map((node) => '<rect class="canvas-minimap-node ' + (node.kind === "video" ? 'video' : '') + '" x="' + (node.x * scale + offsetX) + '" y="' + (node.y * scale + offsetY) + '" width="' + Math.max(3, node.width * scale) + '" height="' + Math.max(2, node.height * scale) + '" rx="1"></rect>').join("");
    const view = modeState().viewport;
    const visibleX = -view.x / view.zoom;
    const visibleY = -view.y / view.zoom;
    const visibleW = viewport.clientWidth / view.zoom;
    const visibleH = viewport.clientHeight / view.zoom;
    target.innerHTML = '<svg viewBox="0 0 190 122" role="img" aria-label="画布缩略图">' + shapes + '<rect class="canvas-minimap-viewport" x="' + (visibleX * scale + offsetX) + '" y="' + (visibleY * scale + offsetY) + '" width="' + Math.max(6, visibleW * scale) + '" height="' + Math.max(5, visibleH * scale) + '"></rect></svg>';
  }

  function applyViewport() {
    const world = ctx.$("canvas-world");
    const view = modeState().viewport;
    if (world) world.style.transform = "translate(" + view.x + "px," + view.y + "px) scale(" + view.zoom + ")";
    const zoom = document.querySelector(".canvas-zoom-label");
    if (zoom) zoom.textContent = Math.round(view.zoom * 100) + "%";
    renderMinimap();
  }

  function markDirty() {
    const canvas = canvasState();
    canvas.dirty = true;
    canvas.saveState = "dirty";
    const label = document.querySelector(".canvas-save-state");
    if (label) {
      label.className = "canvas-save-state dirty";
      label.textContent = "未保存";
    }
  }

  function scheduleSave() {
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(() => save().catch(() => {}), 700);
  }

  async function save() {
    const canvas = canvasState();
    if (!canvas.dirty || canvas.saveState === "saving") return;
    canvas.saveState = "saving";
    const label = document.querySelector(".canvas-save-state");
    if (label) { label.className = "canvas-save-state"; label.textContent = "保存中"; }
    const current = modeState();
    const response = await fetch("/api/projects/" + encodeURIComponent(ctx.state.snapshot.project_key) + "/canvas-layout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: canvas.mode,
        expected_revision: canvas.revision,
        viewport: current.viewport,
        nodes: current.nodes,
        manual_edges: current.manual_edges,
      }),
    });
    const result = await response.json();
    if (!result.ok) {
      canvas.saveState = "error";
      if (label) { label.className = "canvas-save-state dirty"; label.textContent = result.error === "canvas_layout_conflict" ? "版本冲突" : "保存失败"; }
      ctx.setSaveNotice(result.error === "canvas_layout_conflict" ? "画布已在其他窗口更新，请刷新后再调整" : (result.error || "画布保存失败"), "rejected");
      throw new Error(result.error || "canvas save failed");
    }
    canvas.revision = Number(result.canvas_layout.revision || canvas.revision + 1);
    canvas.modeStates = clone(result.canvas_layout.modes || canvas.modeStates);
    ctx.state.snapshot.canvas_layout = result.canvas_layout;
    canvas.dirty = false;
    canvas.saveState = "saved";
    if (label) { label.className = "canvas-save-state saved"; label.textContent = "已保存"; }
    ctx.setSaveNotice("画布布局已保存，不修改项目真源", "approved");
  }

  function fitGraph(persist = true) {
    const viewport = ctx.$("production-canvas");
    if (!viewport) return;
    const bounds = graphBounds();
    const zoom = Math.max(.2, Math.min(1.25, Math.min((viewport.clientWidth - 90) / bounds.width, (viewport.clientHeight - 90) / bounds.height)));
    modeState().viewport = {
      x: (viewport.clientWidth - bounds.width * zoom) / 2 - bounds.minX * zoom,
      y: (viewport.clientHeight - bounds.height * zoom) / 2 - bounds.minY * zoom,
      zoom,
    };
    applyViewport();
    if (persist) {
      markDirty();
      scheduleSave();
    }
  }

  function zoomAt(factor, clientX, clientY) {
    const viewport = ctx.$("production-canvas");
    if (!viewport) return;
    const rect = viewport.getBoundingClientRect();
    const view = modeState().viewport;
    const next = Math.max(.2, Math.min(2.5, view.zoom * factor));
    const px = (clientX ?? rect.left + rect.width / 2) - rect.left;
    const py = (clientY ?? rect.top + rect.height / 2) - rect.top;
    const worldX = (px - view.x) / view.zoom;
    const worldY = (py - view.y) / view.zoom;
    view.x = px - worldX * next;
    view.y = py - worldY * next;
    view.zoom = next;
    markDirty();
    applyViewport();
    scheduleSave();
  }

  function autoArrange() {
    const graph = buildGraph(false);
    canvasState().currentGraph = graph;
    modeState().nodes = Object.fromEntries(graph.nodes.map((node) => [node.id, { x: node.x, y: node.y }]));
    canvasState().selectedNodeId = "";
    canvasState().selectedEdgeId = "";
    markDirty();
    render();
    fitGraph();
  }

  function connect(targetId) {
    const canvas = canvasState();
    const source = canvas.connectingFrom;
    if (!source) {
      ctx.setSaveNotice("请先点击来源节点右侧的连接点", "pending");
      return;
    }
    if (source === targetId) return;
    const current = modeState();
    const duplicate = current.manual_edges.some((edge) => edge.source === source && edge.target === targetId);
    if (!duplicate) {
      current.manual_edges.push({
        id: "manual:" + Date.now().toString(36) + ":" + Math.random().toString(36).slice(2, 8),
        source,
        target: targetId,
        kind: "manual",
      });
      markDirty();
    }
    canvas.connectingFrom = "";
    render();
    scheduleSave();
  }

  function deleteSelectedManualEdge() {
    const canvas = canvasState();
    const current = modeState();
    const before = current.manual_edges.length;
    current.manual_edges = current.manual_edges.filter((edge) => edge.id !== canvas.selectedEdgeId);
    if (current.manual_edges.length === before) return;
    canvas.selectedEdgeId = "";
    markDirty();
    render();
    scheduleSave();
  }

  function renderTree() {
    const body = ctx.$("tree-body");
    ctx.$("tree-title").textContent = "生产画布";
    ctx.$("tree-count").textContent = canvasState().currentGraph?.nodes.length || buildGraph(true).nodes.length;
    ctx.$("tree-toggle-all").hidden = true;
    const counts = {
      workflow: (ctx.state.snapshot.stage_summary || []).length,
      assets: visibleAssets().length + (ctx.state.snapshot.video_manifest?.items || []).length,
      shots: (ctx.state.snapshot.generation_unit?.shot_plan || []).length,
    };
    body.innerHTML = Object.entries(MODE_INFO).map(([key, info]) => '<button class="tree-item canvas-tree-mode ' + (canvasState().mode === key ? 'active' : '') + '" data-canvas-mode="' + key + '"><span><strong>' + info.label + '</strong><small>' + info.note + '</small></span><span>' + counts[key] + '</span></button>').join("");
  }

  function selectedNode() {
    return canvasState().currentGraph?.nodeMap.get(canvasState().selectedNodeId) || null;
  }

  function renderInspector() {
    const canvas = canvasState();
    const node = selectedNode();
    const edge = canvas.currentGraph?.edges.find((item) => item.id === canvas.selectedEdgeId);
    ctx.$("inspector-tabs").innerHTML = '<button class="tab active">节点</button><button class="tab">关系</button><button class="tab">真源</button>';
    if (edge && !node) {
      const source = canvas.currentGraph.nodeMap.get(edge.source);
      const target = canvas.currentGraph.nodeMap.get(edge.target);
      ctx.$("inspect-status").className = "status-pill " + (edge.kind === "manual" ? "pending" : "approved");
      ctx.$("inspect-status").textContent = edge.kind === "manual" ? "人工连线" : "真源关系";
      ctx.$("inspector-body").innerHTML = '<div class="canvas-inspector-node"><div class="canvas-inspector-kicker">RELATION</div><h2 class="canvas-inspector-title">' + ctx.escapeHtml(source?.title || edge.source) + '</h2><div class="detail-row">指向<br><strong>' + ctx.escapeHtml(target?.title || edge.target) + '</strong></div><div class="detail-row">' + (edge.kind === "manual" ? "这条线只表达画布上的人工工作关系，不会改写资产或分镜真源。" : "这条线由项目中的阶段、资产引用或镜头顺序自动推导，不在画布里删除。") + '</div>' + (edge.kind === "manual" ? '<button class="btn danger" data-canvas-action="delete-edge">删除人工线</button>' : '') + '</div>';
      return;
    }
    if (!node) {
      ctx.$("inspect-status").className = "status-pill";
      ctx.$("inspect-status").textContent = "未选择";
      ctx.$("inspector-body").innerHTML = '<div class="empty-state">选择一个节点查看真实来源与上下游关系。画布只编排现有数据，不会因为拖动或连线修改剧本、分镜或资产。</div>';
      return;
    }
    const relations = canvas.currentGraph.edges.filter((item) => item.source === node.id || item.target === node.id);
    const relationRows = relations.map((relation) => {
      const outgoing = relation.source === node.id;
      const other = canvas.currentGraph.nodeMap.get(outgoing ? relation.target : relation.source);
      return '<div class="canvas-relation-row">' + (outgoing ? "下游" : "上游") + ' · ' + ctx.escapeHtml(other?.title || (outgoing ? relation.target : relation.source)) + '<br><small>' + (relation.kind === "manual" ? "人工画布关系" : relation.kind === "sequence" ? "生产/镜头顺序" : "真实引用关系") + '</small></div>';
    }).join("");
    ctx.$("inspect-status").className = "status-pill " + node.tone;
    ctx.$("inspect-status").textContent = node.badge;
    ctx.$("inspector-body").innerHTML = '<div class="canvas-inspector-node">' + (node.image ? '<img class="preview" src="' + ctx.escapeHtml(node.image) + '" alt="">' : '') + '<div class="canvas-inspector-kicker">' + ctx.escapeHtml(node.kind.toUpperCase()) + '</div><h2 class="canvas-inspector-title">' + ctx.escapeHtml(node.title) + '</h2><div class="inspect-sub">' + ctx.escapeHtml(node.subtitle) + '</div><div class="detail-row">' + ctx.escapeHtml(node.copy || "当前节点没有更多说明") + '</div><div class="section-label">真实来源</div><div class="detail-row queue-path">' + ctx.escapeHtml(node.source || "由当前项目快照推导") + '</div><div class="section-label">上下游关系</div><div class="canvas-relation-list">' + (relationRows || '<div class="detail-row">当前没有已登记关系。</div>') + '</div><button class="btn primary" data-canvas-open="' + ctx.escapeHtml(node.id) + '">打开对应工作区</button></div>';
  }

  function openNode(nodeId) {
    const node = canvasState().currentGraph?.nodeMap.get(nodeId);
    if (!node?.open) return;
    if (ctx.standalone) {
      const params = new URLSearchParams({
        view: node.open.view || "overview",
        project: ctx.state.snapshot.project_key,
      });
      window.open("/?" + params.toString(), "_blank", "noopener");
      return;
    }
    if (node.open.assetId) ctx.state.selectedAssetId = node.open.assetId;
    if (node.open.shot) ctx.state.selectedShot = Number(node.open.shot);
    if (node.open.videoUnitId) ctx.state.selectedVideoUnitId = node.open.videoUnitId;
    if (node.open.tab) ctx.state.scriptTab = node.open.tab;
    ctx.state.view = node.open.view || "overview";
    ctx.state.inspectorTab = node.open.view === "script" || node.open.view === "videos" ? "refs" : "prompt";
    ctx.renderApp();
  }

  function selectNode(nodeId) {
    canvasState().selectedNodeId = nodeId;
    canvasState().selectedEdgeId = "";
    document.querySelectorAll(".canvas-node.selected").forEach((item) => item.classList.remove("selected"));
    document.querySelector('[data-canvas-node="' + CSS.escape(nodeId) + '"]')?.classList.add("selected");
    renderInspector();
  }

  function handleClick(event) {
    const modeButton = event.target.closest("[data-canvas-mode]");
    if (modeButton && ctx.state.view === "canvas") {
      event.preventDefault();
      event.stopImmediatePropagation();
      canvasState().mode = modeButton.dataset.canvasMode;
      canvasState().selectedNodeId = "";
      canvasState().selectedEdgeId = "";
      canvasState().connectingFrom = "";
      render();
      renderTree();
      renderInspector();
      return;
    }
    if (ctx.state.view !== "canvas") return;
    const canvasElement = event.target.closest("#production-canvas, [data-canvas-action], [data-canvas-open]");
    if (!canvasElement) return;
    const action = event.target.closest("[data-canvas-action]")?.dataset.canvasAction;
    const open = event.target.closest("[data-canvas-open]");
    const port = event.target.closest("[data-canvas-port]");
    const edge = event.target.closest("[data-canvas-edge]");
    const node = event.target.closest("[data-canvas-node]");
    if (action) {
      if (action === "zoom-in") zoomAt(1.18);
      else if (action === "zoom-out") zoomAt(1 / 1.18);
      else if (action === "fit") fitGraph();
      else if (action === "arrange") autoArrange();
      else if (action === "save") save().catch(() => {});
      else if (action === "delete-edge") deleteSelectedManualEdge();
    } else if (open) {
      openNode(open.dataset.canvasOpen);
    } else if (port) {
      if (port.dataset.canvasPort === "output") {
        canvasState().connectingFrom = port.dataset.canvasNodeId;
        canvasState().selectedNodeId = port.dataset.canvasNodeId;
        render();
        renderInspector();
      } else {
        connect(port.dataset.canvasNodeId);
      }
    } else if (edge) {
      canvasState().selectedEdgeId = edge.dataset.canvasEdge;
      canvasState().selectedNodeId = "";
      renderEdges();
      renderInspector();
    } else if (node && !canvasState().suppressClick) {
      selectNode(node.dataset.canvasNode);
    }
    canvasState().suppressClick = false;
    event.preventDefault();
    event.stopImmediatePropagation();
  }

  function handleDoubleClick(event) {
    if (ctx.state.view !== "canvas") return;
    const node = event.target.closest("[data-canvas-node]");
    if (!node) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    openNode(node.dataset.canvasNode);
  }

  function handlePointerDown(event) {
    if (ctx.state.view !== "canvas" || event.button !== 0) return;
    const viewport = event.target.closest("#production-canvas");
    if (!viewport || event.target.closest("button")) return;
    const node = event.target.closest("[data-canvas-node]");
    const canvas = canvasState();
    if (node) {
      const graphNode = canvas.currentGraph.nodeMap.get(node.dataset.canvasNode);
      if (!graphNode) return;
      canvas.interaction = {
        type: "node",
        pointerId: event.pointerId,
        nodeId: graphNode.id,
        startX: event.clientX,
        startY: event.clientY,
        originX: graphNode.x,
        originY: graphNode.y,
        moved: false,
      };
      viewport.classList.add("dragging-node");
      selectNode(graphNode.id);
    } else {
      const view = modeState().viewport;
      canvas.interaction = {
        type: "pan",
        pointerId: event.pointerId,
        startX: event.clientX,
        startY: event.clientY,
        originX: view.x,
        originY: view.y,
        moved: false,
      };
      viewport.classList.add("panning");
    }
    viewport.setPointerCapture?.(event.pointerId);
    event.preventDefault();
    event.stopImmediatePropagation();
  }

  function handlePointerMove(event) {
    const canvas = canvasState();
    const interaction = canvas.interaction;
    if (!interaction || interaction.pointerId !== event.pointerId) return;
    const dx = event.clientX - interaction.startX;
    const dy = event.clientY - interaction.startY;
    if (Math.abs(dx) + Math.abs(dy) > 4) interaction.moved = true;
    if (interaction.type === "pan") {
      modeState().viewport.x = interaction.originX + dx;
      modeState().viewport.y = interaction.originY + dy;
      applyViewport();
    } else {
      const node = canvas.currentGraph.nodeMap.get(interaction.nodeId);
      if (!node) return;
      node.x = Math.max(-100000, Math.min(100000, interaction.originX + dx / modeState().viewport.zoom));
      node.y = Math.max(-100000, Math.min(100000, interaction.originY + dy / modeState().viewport.zoom));
      modeState().nodes[node.id] = { x: node.x, y: node.y };
      const element = document.querySelector('[data-canvas-node="' + CSS.escape(node.id) + '"]');
      if (element) { element.style.left = node.x + "px"; element.style.top = node.y + "px"; }
      renderEdges();
      renderMinimap();
    }
    event.preventDefault();
  }

  function handlePointerUp(event) {
    const canvas = canvasState();
    const interaction = canvas.interaction;
    if (!interaction || interaction.pointerId !== event.pointerId) return;
    ctx.$("production-canvas")?.classList.remove("panning", "dragging-node");
    canvas.interaction = null;
    if (interaction.moved) {
      canvas.suppressClick = interaction.type === "node";
      markDirty();
      scheduleSave();
    }
  }

  function handleWheel(event) {
    if (ctx.state.view !== "canvas" || !event.target.closest("#production-canvas")) return;
    event.preventDefault();
    zoomAt(event.deltaY < 0 ? 1.1 : 1 / 1.1, event.clientX, event.clientY);
  }

  function configure(context) {
    if (ctx) return;
    ctx = context;
    document.addEventListener("click", handleClick, true);
    document.addEventListener("dblclick", handleDoubleClick, true);
    document.addEventListener("pointerdown", handlePointerDown, true);
    document.addEventListener("pointermove", handlePointerMove, true);
    document.addEventListener("pointerup", handlePointerUp, true);
    document.addEventListener("pointercancel", handlePointerUp, true);
    document.addEventListener("wheel", handleWheel, { capture: true, passive: false });
    window.addEventListener("resize", () => {
      if (ctx.state.view === "canvas") renderMinimap();
    });
  }

  window.ZaomengCanvas = {
    configure,
    initialState,
    resetForSnapshot,
    render,
    renderTree,
    renderInspector,
  };
})();
