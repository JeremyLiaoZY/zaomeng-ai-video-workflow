(function () {
  "use strict";

  const MODE_META = {
    agent: {
      label: "Agent 模式",
      model: "造梦舱智能路由",
      placeholder: "说出你现在有什么，或直接说“我没有想法”。系统会先判断该走故事、广告、短视频、动画还是已有项目续作。",
      action: "编译创作路线",
    },
    image: {
      label: "图片生成",
      model: "GPT Image 2",
      placeholder: "描述要生成的资产。可引用当前项目人物、场景、道具或色板；默认先形成可审核的图片任务草案。",
      action: "编译图片任务",
    },
    video: {
      label: "视频生成",
      model: "Seedance 2.0",
      placeholder: "描述这一条视频要发生什么。镜头、动作、表演、摄影、声音和连续性会在提交前被整理成正式任务草案。",
      action: "编译视频任务",
    },
  };

  let ctx = null;

  function initialState() {
    return {
      mode: "video",
      ratio: "9:16",
      resolution: "720P",
      duration: "7s",
      referenceMode: "全能参考",
      selectedReferenceIds: [],
      prompt: "",
      pickerOpen: false,
      moreOpen: false,
      draft: null,
      projectKey: "",
    };
  }

  function createState() {
    return ctx.state.create;
  }

  function resetForSnapshot() {
    const create = createState();
    const projectKey = ctx.state.snapshot?.project_key || "";
    if (create.projectKey === projectKey) return;
    create.projectKey = projectKey;
    create.selectedReferenceIds = [];
    create.draft = null;
    create.pickerOpen = false;
    create.moreOpen = false;
  }

  function visualReferences() {
    const assetReferences = (ctx.state.snapshot?.assets || [])
      .filter((asset) => asset.media_exists && !asset.hidden_from_library && !asset.is_text_asset)
      .map((asset) => ({
        id: "asset:" + asset.id,
        sourceId: asset.id,
        kind: "image",
        name: asset.reference_name || asset.name || asset.asset_id,
        detail: (asset.type_label || asset.type || "项目资产") + " · " + (asset.variant || "基础"),
        url: asset.media_url,
        path: asset.path || "",
      }));
    const mediaReferences = (ctx.state.snapshot?.media_library || [])
      .filter((item) => item.media_exists && item.media_url)
      .map((item) => ({
        id: "media:" + item.id,
        sourceId: item.id,
        kind: "video",
        name: item.name || item.id || "项目视频",
        detail: "项目视频 · " + (item.variant || item.status || "已登记"),
        url: item.media_url,
        path: item.path || "",
      }));
    return [...assetReferences, ...mediaReferences];
  }

  function selectedReferences() {
    const selected = new Set(createState().selectedReferenceIds);
    return visualReferences().filter((item) => selected.has(item.id));
  }

  function referenceMedia(reference, className = "") {
    if (reference.kind === "video") {
      return '<video class="' + className + '" src="' + ctx.escapeHtml(reference.url) + '" muted preload="metadata" aria-label="' + ctx.escapeHtml(reference.name) + '"></video>';
    }
    return '<img class="' + className + '" src="' + ctx.escapeHtml(reference.url) + '" alt="' + ctx.escapeHtml(reference.name) + '">';
  }

  function renderSelectedReferences() {
    const references = selectedReferences();
    if (!references.length) {
      return '<span class="create-reference-empty">未选择参考素材。只有当前项目中真实存在的图片或视频会出现在这里。</span>';
    }
    return references.map((reference, index) => '<article class="create-reference-card" title="' + ctx.escapeHtml(reference.name + " · " + reference.path) + '">' +
      referenceMedia(reference) +
      '<span class="create-reference-index">#' + (index + 1) + '</span>' +
      '<button class="create-reference-remove" data-create-remove-ref="' + ctx.escapeHtml(reference.id) + '" title="移除参考" aria-label="移除' + ctx.escapeHtml(reference.name) + '">×</button>' +
      '</article>').join("");
  }

  function renderPicker() {
    const references = visualReferences();
    const selected = new Set(createState().selectedReferenceIds);
    return '<div class="create-picker ' + (createState().pickerOpen ? "open" : "") + '" data-create-picker role="dialog" aria-modal="true" aria-label="选择项目参考素材">' +
      '<section class="create-picker-panel">' +
      '<header class="create-picker-head"><div><strong>选择当前项目素材</strong><small>已选 ' + selected.size + ' / 12；这里只显示真实存在的项目媒体</small></div><button class="btn" data-create-close-picker>完成</button></header>' +
      '<div class="create-picker-grid">' + (references.length ? references.map((reference) => {
        const isSelected = selected.has(reference.id);
        return '<button class="create-picker-card ' + (isSelected ? "selected" : "") + '" data-create-toggle-ref="' + ctx.escapeHtml(reference.id) + '" aria-pressed="' + String(isSelected) + '">' +
          referenceMedia(reference) +
          (isSelected ? '<span class="create-picker-check">✓</span>' : "") +
          '<span class="create-picker-copy"><strong>' + ctx.escapeHtml(reference.name) + '</strong><span>' + ctx.escapeHtml(reference.detail) + '</span></span></button>';
      }).join("") : '<div class="create-empty-picker">当前项目还没有可引用的真实图片或视频。请先在资产库导入并通过相应审核。</div>') + '</div></section></div>';
  }

  function modeOptions() {
    return Object.entries(MODE_META).map(([key, meta]) => '<button class="create-mode-button ' + (createState().mode === key ? "active" : "") + '" data-create-mode="' + key + '">' + meta.label + '</button>').join("");
  }

  function parameterControls() {
    const create = createState();
    const meta = MODE_META[create.mode];
    if (create.mode === "agent") {
      return '<button class="create-param-button subtle" data-create-more>更多创作类型</button>' +
        '<span class="create-select">' + ctx.escapeHtml(meta.model) + '</span>';
    }
    const ratios = ["9:16", "16:9", "1:1", "4:3", "3:4"];
    const resolutions = create.mode === "image" ? ["1K", "2K", "4K"] : ["720P", "1080P"];
    const durations = ["4s", "5s", "7s", "10s", "12s", "15s"];
    const referenceModes = ["全能参考", "首帧参考", "尾帧参考", "视频编辑"];
    return '<select class="create-select" data-create-model aria-label="生成模型"><option>' + ctx.escapeHtml(meta.model) + '</option></select>' +
      '<select class="create-select" data-create-ratio aria-label="画幅">' + ratios.map((value) => '<option' + (create.ratio === value ? " selected" : "") + '>' + value + '</option>').join("") + '</select>' +
      '<select class="create-select" data-create-resolution aria-label="清晰度">' + resolutions.map((value) => '<option' + (create.resolution === value ? " selected" : "") + '>' + value + '</option>').join("") + '</select>' +
      (create.mode === "video" ? '<select class="create-select" data-create-duration aria-label="建议时长">' + durations.map((value) => '<option' + (create.duration === value ? " selected" : "") + '>' + value + '</option>').join("") + '</select>' : "") +
      '<select class="create-select" data-create-reference-mode aria-label="参考模式">' + referenceModes.map((value) => '<option' + (create.referenceMode === value ? " selected" : "") + '>' + value + '</option>').join("") + '</select>' +
      '<button class="create-param-button subtle" data-create-more>更多创作类型</button>';
  }

  function moreMenu() {
    return '<div class="create-more-menu ' + (createState().moreOpen ? "open" : "") + '">' +
      ['音乐生成', '配音生成', '数字人', '动作模仿'].map((label) => '<button class="create-more-item" disabled><span>' + label + '</span><small>未配置</small></button>').join("") +
      '</div>';
  }

  function draftPanel() {
    const draft = createState().draft;
    const nextView = ctx.state.snapshot
      ? (draft?.mode === "video" ? "videos" : draft?.mode === "image" ? "shots" : "overview")
      : "overview";
    const nextLabel = ctx.state.snapshot ? "打开对应工作区" : "返回首次启动";
    return '<section class="create-draft ' + (draft ? "open" : "") + '" aria-live="polite">' +
      (draft ? '<div><div class="create-draft-kicker">LOCAL TASK DRAFT</div><h2 class="create-draft-title">' + ctx.escapeHtml(draft.title) + '</h2><pre class="create-draft-body">' + ctx.escapeHtml(draft.body) + '</pre></div>' +
      '<div class="create-draft-actions"><div class="create-draft-status">未调用模型<br>未产生费用<br>未生成媒体<br>等待人工提交</div><button class="btn primary" data-create-copy>复制任务草案</button><button class="btn" data-view="' + nextView + '">' + nextLabel + '</button><button class="btn" data-create-close-draft>收起预览</button></div>' : "") + '</section>';
  }

  function render() {
    const create = createState();
    const meta = MODE_META[create.mode];
    const hasProject = Boolean(ctx.state.snapshot);
    const projectName = ctx.state.snapshot?.project_name || "未绑定项目";
    ctx.$("main-content").innerHTML = '<div class="create-center"><div class="create-stage">' +
      '<header class="create-hero"><div class="create-eyebrow"><span class="create-eyebrow-dot"></span><span>' + ctx.escapeHtml(projectName) + ' · 生成中心</span></div>' +
      '<h1 class="create-title">今天要创作什么？</h1><p class="create-subtitle">' + (hasProject ? "从一句想法到可审核任务。引用当前工程资产，默认使用 GPT Image 2 与 Seedance 2.0。" : "先把一句想法整理成不花钱的本地任务草案；创建工程后再绑定真实资产与审核记录。") + '</p>' +
      '<nav class="create-mode-switch" aria-label="创作类型">' + modeOptions() + '</nav></header>' +
      '<div class="create-workspace"><section class="create-composer">' +
      '<div class="create-reference-strip"><button class="create-add-reference" data-create-open-picker' + (hasProject ? "" : " disabled") + '><strong>＋</strong><span>' + (hasProject ? "项目参考" : "创建项目后可用") + '</span></button>' + renderSelectedReferences() + '</div>' +
      '<textarea class="create-prompt" data-create-prompt placeholder="' + ctx.escapeHtml(meta.placeholder) + '">' + ctx.escapeHtml(create.prompt) + '</textarea>' +
      '<div class="create-parameters">' + parameterControls() + '<button class="create-select create-submit" data-create-compile>' + ctx.escapeHtml(meta.action) + '</button></div>' + moreMenu() + '</section>' +
      '<div class="create-truth-note"><span><strong>真实边界：</strong>此页先编译本地任务，不会自动花费额度。</span><span>' + (hasProject ? "参考素材 " + selectedReferences().length + " / 12 · 平台上传后再映射 @引用序号" : "当前未绑定工程 · 草案不会写入任何项目文件") + '</span></div>' +
      draftPanel() + '</div></div>' + renderPicker() + '</div>';
  }

  function renderTree() {
    ctx.$("tree-title").textContent = "生成中心";
    ctx.$("tree-count").textContent = "";
    ctx.$("tree-toggle-all").hidden = true;
    ctx.$("tree-body").innerHTML = "";
  }

  function renderInspector() {
    ctx.$("inspect-status").className = "status-pill pending";
    ctx.$("inspect-status").textContent = "待提交";
    ctx.$("inspector-tabs").innerHTML = "";
    ctx.$("inspector-body").innerHTML = "";
  }

  function currentPrompt() {
    return document.querySelector("[data-create-prompt]")?.value.trim() || createState().prompt.trim();
  }

  function referenceLines() {
    const references = selectedReferences();
    if (!references.length) return "- 无；本任务不提前编造 @图片N、@视频N 或 @音频N。";
    return references.map((reference, index) => '- #' + (index + 1) + ' [' + (reference.kind === "video" ? "视频" : "图片") + '] ' + reference.name + '\n  本地来源：' + reference.path + '\n  平台引用：提交并确认上传顺序后再映射').join("\n");
  }

  function compileDraft() {
    const create = createState();
    const prompt = currentPrompt();
    create.prompt = prompt;
    if (!prompt) {
      ctx.setSaveNotice("先写一句创作目标，再编译任务草案", "pending");
      document.querySelector("[data-create-prompt]")?.focus();
      return;
    }
    const meta = MODE_META[create.mode];
    const common = '项目：' + (ctx.state.snapshot?.project_name || "未绑定项目（本地草案）") + '\n模式：' + meta.label + '\n目标模型：' + meta.model;
    let body = "";
    if (create.mode === "agent") {
      body = common + '\n\n用户输入：\n' + prompt + '\n\n路由要求：\n- 先判断输入属于无想法、模糊想法、故事、产品、参考素材或已有项目续作。\n- 只调用完成当前目标所需的最小技能集。\n- 先输出专业主推荐；遇到真正方向分岔时提供 A/B/C/D，D 为其他/自定义/组合。\n- 不越过项目审核门，不虚构生成、授权、费用或发布结果。';
    } else if (create.mode === "image") {
      body = common + '\n画幅：' + create.ratio + '\n清晰度：' + create.resolution + '\n参考模式：' + create.referenceMode + '\n\n真实参考素材：\n' + referenceLines() + '\n\n图片目标：\n' + prompt + '\n\n提交前检查：\n- 主体身份、场景空间、材质、光线与画面洁净度明确。\n- 多视图只提取同一角色设计，不把拼贴误生为多人。\n- 本草案未调用 GPT Image 2，第三次视觉审核仍失败时转人工。';
    } else {
      body = common + '\n画幅：' + create.ratio + '\n清晰度：' + create.resolution + '\n建议时长：' + create.duration + '\n参考模式：' + create.referenceMode + '\n任务路由：MULTIMODAL_REFERENCE（提交前按真实素材复核）\n\n真实参考素材：\n' + referenceLines() + '\n\n可见内容目标：\n' + prompt + '\n\n提交前编译要求：\n- 先在导演分析中解决信息顺序、镜头骨架、连续性与风险。\n- 正式 Seedance 提示词只保留可见动作、表演、摄影、光线、声音和结束状态。\n- 不写“承接上一条”或“参考上一帧”等生产管理语言，除非真实视频或边界帧已提供。\n- 本草案未调用 Seedance 2.0，也未产生视频。';
    }
    create.draft = { mode: create.mode, title: meta.label + " · 待提交任务", body };
    render();
    requestAnimationFrame(() => document.querySelector(".create-draft")?.scrollIntoView({ behavior: "smooth", block: "nearest" }));
  }

  function toggleReference(referenceId) {
    const create = createState();
    const current = create.selectedReferenceIds.indexOf(referenceId);
    if (current >= 0) create.selectedReferenceIds.splice(current, 1);
    else if (create.selectedReferenceIds.length < 12) create.selectedReferenceIds.push(referenceId);
    else {
      ctx.setSaveNotice("一次最多选择 12 个真实参考素材", "pending");
      return;
    }
    render();
  }

  async function copyDraft() {
    const body = createState().draft?.body || "";
    if (!body) return;
    await navigator.clipboard.writeText(body);
    ctx.setSaveNotice("任务草案已复制", "approved");
  }

  function handleClick(event) {
    if (ctx.state.view !== "create") return;
    const control = event.target.closest("[data-create-mode], [data-create-open-picker], [data-create-close-picker], [data-create-toggle-ref], [data-create-remove-ref], [data-create-more], [data-create-compile], [data-create-copy], [data-create-close-draft], [data-create-picker]");
    if (!control) return;
    if (control.matches("[data-create-picker]") && event.target !== control) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const create = createState();
    if (control.dataset.createMode) {
      create.prompt = currentPrompt();
      create.mode = control.dataset.createMode;
      create.resolution = create.mode === "image" ? "2K" : "720P";
      create.draft = null;
      render();
    } else if (control.hasAttribute("data-create-open-picker")) {
      create.prompt = currentPrompt();
      create.pickerOpen = true;
      render();
    } else if (control.hasAttribute("data-create-close-picker") || control.matches("[data-create-picker]")) {
      create.pickerOpen = false;
      render();
    } else if (control.dataset.createToggleRef) {
      toggleReference(control.dataset.createToggleRef);
    } else if (control.dataset.createRemoveRef) {
      toggleReference(control.dataset.createRemoveRef);
    } else if (control.hasAttribute("data-create-more")) {
      create.prompt = currentPrompt();
      create.moreOpen = !create.moreOpen;
      render();
    } else if (control.hasAttribute("data-create-compile")) {
      compileDraft();
    } else if (control.hasAttribute("data-create-copy")) {
      copyDraft().catch(() => ctx.setSaveNotice("复制失败，请手动选择草案文本", "rejected"));
    } else if (control.hasAttribute("data-create-close-draft")) {
      create.draft = null;
      render();
    }
  }

  function handleChange(event) {
    if (ctx.state.view !== "create") return;
    const create = createState();
    if (event.target.matches("[data-create-ratio]")) create.ratio = event.target.value;
    else if (event.target.matches("[data-create-resolution]")) create.resolution = event.target.value;
    else if (event.target.matches("[data-create-duration]")) create.duration = event.target.value;
    else if (event.target.matches("[data-create-reference-mode]")) create.referenceMode = event.target.value;
    else return;
    create.draft = null;
  }

  function handleInput(event) {
    if (ctx.state.view === "create" && event.target.matches("[data-create-prompt]")) createState().prompt = event.target.value;
  }

  function configure(context) {
    if (ctx) return;
    ctx = context;
    document.addEventListener("click", handleClick, true);
    document.addEventListener("change", handleChange, true);
    document.addEventListener("input", handleInput, true);
  }

  window.ZaomengCreate = {
    configure,
    initialState,
    resetForSnapshot,
    render,
    renderTree,
    renderInspector,
  };
})();
