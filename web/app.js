const API_BASE = "/api/v1";

const WEATHER_LABELS = {
  unknown: "未指定",
  day: "白天",
  twilight: "黄昏",
  night: "夜间",
  rain: "雨天",
};

const RISK_LABELS = {
  none: "未发现",
  low: "低风险",
  medium: "中风险",
  high: "高风险",
};

const REVIEW_LABELS = {
  pending: "待审核",
  confirmed: "已确认",
  rejected: "误检",
};

const VIEW_META = {
  dashboard: {
    eyebrow: "ROAD ANOMALY MANAGEMENT",
    title: "项目总览",
    subtitle: "查看检测规模、风险分布和最近记录。",
  },
  detect: {
    eyebrow: "MULTI-WEATHER POTHOLE DETECTION",
    title: "图片检测",
    subtitle: "上传道路图片，自动定位疑似坑洞并生成视觉风险提示。",
  },
  records: {
    eyebrow: "INSPECTION RECORDS",
    title: "检测记录",
    subtitle: "分页查看历史结果，人工确认有效坑洞或标记误检。",
  },
  export: {
    eyebrow: "ROAD ANOMALY EXPORT",
    title: "数据导出",
    subtitle: "按拍摄环境、风险等级和审核状态生成维护清单。",
  },
};

const state = {
  view: "dashboard",
  stats: null,
  result: null,
  selectedFile: null,
  previewUrl: null,
  records: [],
  selectedRecordId: null,
  selectedRecord: null,
  page: 1,
  pageSize: 50,
  totalRecords: 0,
  exportRows: [],
  exportBlob: null,
};

const qs = (selector, root = document) => root.querySelector(selector);
const qsa = (selector, root = document) => [...root.querySelectorAll(selector)];

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function weatherLabel(value) {
  return WEATHER_LABELS[value] || value || "未指定";
}

function riskLabel(value) {
  return RISK_LABELS[value] || value || "未知";
}

function reviewLabel(value) {
  return REVIEW_LABELS[value] || value || "未知";
}

function formatTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function formatFileSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function badge(value, kind = "risk") {
  const label = kind === "review" ? reviewLabel(value) : riskLabel(value);
  return `<span class="badge ${escapeHtml(value)}">${escapeHtml(label)}</span>`;
}

function showToast(message, isError = false) {
  const toast = qs("#toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("show");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("show"), 3200);
}

function setLoading(visible) {
  qs("#loading-overlay").hidden = !visible;
}

async function fetchResponse(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, options);
  } catch (_error) {
    updateConnection(false);
    throw new Error("无法连接后端服务，请确认 FastAPI 已启动");
  }

  if (!response.ok) {
    let detail = `请求失败（${response.status}）`;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string"
        ? body.detail
        : JSON.stringify(body.detail ?? body);
    } catch (_error) {
      try {
        detail = await response.text() || detail;
      } catch (_ignored) {
        // Keep the status-based error message.
      }
    }
    throw new Error(detail);
  }

  updateConnection(true);
  return response;
}

async function fetchJson(path, options = {}) {
  const response = await fetchResponse(path, options);
  return response.json();
}

function updateConnection(online) {
  const pill = qs("#connection-pill");
  pill.classList.toggle("offline", !online);
  pill.lastChild.textContent = online ? " 后端已连接" : " 后端未连接";
}

async function checkHealth() {
  try {
    await fetchJson("/health");
    updateConnection(true);
  } catch (_error) {
    updateConnection(false);
  }
}

async function loadModelStatus() {
  const container = qs("#model-status");
  container.innerHTML = `
    <span class="status-dot loading"></span>
    <div>
      <strong>模型检查中</strong>
      <small>正在读取模型状态</small>
    </div>
  `;

  try {
    const status = await fetchJson("/model/status");
    const names = status.available
      ? (status.class_names || []).join(", ")
      : "模型不可用";
    container.innerHTML = `
      <span class="status-dot ${status.available ? "" : "offline"}"></span>
      <div>
        <strong>${status.available ? "真实模型已加载" : "模型加载失败"}</strong>
        <small>${escapeHtml(names || "—")}<br />输入 ${escapeHtml(status.input_size ?? "—")} × ${escapeHtml(status.input_size ?? "—")}</small>
      </div>
    `;
  } catch (error) {
    container.innerHTML = `
      <span class="status-dot offline"></span>
      <div>
        <strong>模型状态未知</strong>
        <small>${escapeHtml(error.message)}</small>
      </div>
    `;
  }
}

function activateView(view) {
  if (!VIEW_META[view]) return;
  state.view = view;

  qsa(".nav-item").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });
  qsa(".view").forEach((section) => {
    section.classList.toggle("active", section.id === `view-${view}`);
  });

  const meta = VIEW_META[view];
  qs("#page-eyebrow").textContent = meta.eyebrow;
  qs("#page-title").textContent = meta.title;
  qs("#page-subtitle").textContent = meta.subtitle;
  qs(".sidebar").classList.remove("open");

  if (view === "dashboard") loadDashboard();
  if (view === "records") loadRecords(state.page, true);
  if (view === "export") loadExportPreview();
}

function kpiCard(label, value, hint, tone = "") {
  return `
    <article class="kpi-card ${tone}">
      <div class="kpi-label">${escapeHtml(label)}</div>
      <div class="kpi-value">${escapeHtml(value)}</div>
      <div class="kpi-hint">${escapeHtml(hint)}</div>
    </article>
  `;
}

function renderBars(containerId, distribution, labels, order, colorKey = false) {
  const container = qs(`#${containerId}`);
  const max = Math.max(1, ...order.map((key) => Number(distribution?.[key] || 0)));
  container.innerHTML = order.map((key) => {
    const value = Number(distribution?.[key] || 0);
    const width = value === 0 ? 0 : Math.max(8, (value / max) * 100);
    const colorClass = colorKey ? key : "";
    return `
      <div class="bar-row">
        <span class="bar-label">${escapeHtml(labels[key] || key)}</span>
        <div class="bar-track">
          <div class="bar-fill ${escapeHtml(colorClass)}" style="width:${width}%"></div>
        </div>
        <span class="bar-value">${value}</span>
      </div>
    `;
  }).join("");
}

async function loadDashboard() {
  try {
    const [stats, recentResponse] = await Promise.all([
      fetchJson("/inspections/stats"),
      fetchResponse("/inspections?limit=5&offset=0"),
    ]);
    const recent = await recentResponse.json();
    state.stats = stats;

    qs("#dashboard-kpis").innerHTML = [
      kpiCard("累计检测", stats.total, "全部已保存记录"),
      kpiCard("高风险记录", stats.high_risk, "建议优先复核", "warn"),
      kpiCard("待人工审核", stats.pending_review, "确认有效坑洞或误检"),
      kpiCard("识别坑洞", stats.pothole_total, "所有图片合计"),
    ].join("");

    renderBars(
      "risk-chart",
      stats.risk_distribution,
      RISK_LABELS,
      ["high", "medium", "low", "none"],
      true,
    );
    renderBars(
      "weather-chart",
      stats.weather_distribution,
      WEATHER_LABELS,
      ["day", "twilight", "night", "rain", "unknown"],
    );
    qs("#dashboard-updated").textContent = `更新于 ${formatTime(new Date().toISOString())}`;

    const recentContainer = qs("#recent-records");
    if (!recent.length) {
      recentContainer.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">⌗</div>
          <strong>还没有检测记录</strong>
          <span>上传第一张道路图片后，结果会显示在这里。</span>
        </div>
      `;
      return;
    }

    recentContainer.innerHTML = recent.map((record) => `
      <button class="mini-record" data-mini-id="${escapeHtml(record.id)}" type="button">
        <img src="${escapeHtml(record.annotated_url)}" alt="${escapeHtml(record.original_filename)} 检测结果缩略图" />
        <div class="mini-record-body">
          <strong>${escapeHtml(record.original_filename)}</strong>
          <small>${escapeHtml(formatTime(record.created_at))} · ${escapeHtml(weatherLabel(record.weather_condition))}</small>
          <div class="mini-record-foot">
            ${badge(record.risk_level)}
            ${badge(record.review_status, "review")}
          </div>
        </div>
      </button>
    `).join("");
  } catch (error) {
    qs("#dashboard-kpis").innerHTML = `
      <div class="empty-state" style="grid-column:1/-1">
        <div class="empty-icon">!</div>
        <strong>项目总览加载失败</strong>
        <span>${escapeHtml(error.message)}</span>
      </div>
    `;
  }
}

/* Detection */
const imageInput = qs("#image-input");
const dropzone = qs("#dropzone");
const uploadPreview = qs("#upload-preview");
const detectError = qs("#detect-error");
const detectButton = qs("#detect-button");

function clearDetectionResult() {
  state.result = null;
  qs("#result-section").hidden = true;
  qs("#result-detection-body").innerHTML = "";
  qs("#result-kpis").innerHTML = "";
  qs("#result-technical").innerHTML = "";
  qs("#result-original-image").removeAttribute("src");
  qs("#result-annotated-image").removeAttribute("src");
}

function setDetectError(message = "") {
  detectError.textContent = message;
  detectError.hidden = !message;
}

function selectFile(file) {
  setDetectError();
  clearDetectionResult();

  if (!file) {
    state.selectedFile = null;
    dropzone.classList.remove("has-file");
    qs("#file-chip").hidden = true;
    uploadPreview.hidden = true;
    return;
  }

  const allowedExtensions = [".jpg", ".jpeg", ".png"];
  const lowerName = file.name.toLowerCase();
  if (!allowedExtensions.some((extension) => lowerName.endsWith(extension))) {
    setDetectError("只支持 JPG、JPEG 和 PNG 图片。");
    imageInput.value = "";
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    setDetectError("图片超过 10 MB 限制，请选择更小的图片。");
    imageInput.value = "";
    return;
  }

  state.selectedFile = file;
  const fileChip = qs("#file-chip");
  fileChip.textContent = `${file.name} · ${formatFileSize(file.size)}`;
  fileChip.hidden = false;
  dropzone.classList.add("has-file");

  if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
  state.previewUrl = URL.createObjectURL(file);
  uploadPreview.src = state.previewUrl;
  uploadPreview.hidden = false;
}

imageInput.addEventListener("change", () => {
  selectFile(imageInput.files[0]);
});

["dragenter", "dragover"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragging");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragging");
  });
});

dropzone.addEventListener("drop", (event) => {
  const file = event.dataTransfer.files[0];
  if (file) selectFile(file);
});

function riskBannerHtml(result) {
  return `
    当前图片风险等级为
    <strong>${escapeHtml(riskLabel(result.risk_level))}</strong>。
    该结果仅用于视觉排序，不代表真实坑洞深度或工程严重程度。
  `;
}

function renderDetectionResult(result) {
  state.result = result;
  const section = qs("#result-section");
  section.hidden = false;

  qs("#mock-notice").hidden = result.model_name !== "mock";
  qs("#result-record-id").textContent = `记录 ${result.id}`;
  qs("#result-kpis").innerHTML = [
    kpiCard("坑洞数量", `${result.pothole_count} 个`, "当前图片"),
    kpiCard("整体风险", riskLabel(result.risk_level), "视觉风险提示", result.risk_level === "high" ? "danger" : result.risk_level === "medium" ? "warn" : ""),
    kpiCard("图片尺寸", `${result.image_width} × ${result.image_height}`, "原始分辨率"),
    kpiCard("审核状态", reviewLabel(result.review_status), "可在检测记录中处理"),
  ].join("");

  const riskBanner = qs("#risk-banner");
  riskBanner.className = `risk-banner ${result.risk_level}`;
  riskBanner.innerHTML = riskBannerHtml(result);
  qs("#result-original-image").src = result.original_url;
  qs("#result-annotated-image").src = result.annotated_url;
  qs("#result-detection-count").textContent = `${result.detections.length} 个检测框`;

  const body = qs("#result-detection-body");
  if (!result.detections.length) {
    body.innerHTML = `
      <tr>
        <td colspan="9" style="padding:28px;text-align:center;color:#7b8ea3">
          当前图片未检测到坑洞，记录仍已保存。
        </td>
      </tr>
    `;
  } else {
    body.innerHTML = result.detections.map((item, index) => `
      <tr>
        <td>${index + 1}</td>
        <td>坑洞</td>
        <td>${Number(item.confidence).toFixed(3)}</td>
        <td>${escapeHtml(item.risk_score)}</td>
        <td>${badge(item.risk_level)}</td>
        <td>${Number(item.bbox.x1).toFixed(4)}</td>
        <td>${Number(item.bbox.y1).toFixed(4)}</td>
        <td>${Number(item.bbox.x2).toFixed(4)}</td>
        <td>${Number(item.bbox.y2).toFixed(4)}</td>
      </tr>
    `).join("");
  }

  qs("#result-technical").innerHTML = [
    ["检测记录 ID", result.id],
    ["拍摄环境", weatherLabel(result.weather_condition)],
    ["模型", result.model_name],
    ["模型版本", result.model_version],
    ["审核状态", reviewLabel(result.review_status)],
    ["创建时间", formatTime(result.created_at)],
  ].map(([label, value]) => `
    <div class="detail-metric">
      <span>${escapeHtml(label)}</span>
      <strong title="${escapeHtml(value)}">${escapeHtml(value)}</strong>
    </div>
  `).join("");
}

qs("#detect-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  setDetectError("");

  // 新请求开始前先清掉旧结果，失败时不会继续显示上一张图片。
  clearDetectionResult();

  if (!state.selectedFile) {
    setDetectError("请先选择一张道路图片。");
    return;
  }

  const formData = new FormData();
  formData.append("image", state.selectedFile, state.selectedFile.name);
  formData.append("weather_condition", qs("#weather-select").value);

  detectButton.disabled = true;
  detectButton.textContent = "检测中…";
  setLoading(true);
  try {
    const result = await fetchJson("/inspections", {
      method: "POST",
      body: formData,
    });
    renderDetectionResult(result);
    showToast(`检测完成，共发现 ${result.pothole_count} 个坑洞。`);
  } catch (error) {
    setDetectError(error.message);
    showToast(error.message, true);
  } finally {
    detectButton.disabled = false;
    detectButton.textContent = "开始检测";
    setLoading(false);
  }
});

/* Records */
const recordsFilterForm = qs("#records-filter-form");

function recordsFilterParams() {
  const params = new URLSearchParams();
  const weather = qs("#records-weather").value;
  const risk = qs("#records-risk").value;
  const review = qs("#records-review").value;
  if (weather) params.set("weather_condition", weather);
  if (risk) params.set("risk_level", risk);
  if (review) params.set("review_status", review);
  return params;
}

function renderRecordKpis(stats) {
  qs("#records-kpis").innerHTML = [
    kpiCard("累计检测", stats.total, "全部已保存记录"),
    kpiCard("高风险记录", stats.high_risk, "建议优先复核", "warn"),
    kpiCard("待人工审核", stats.pending_review, "确认或标记误检"),
    kpiCard("识别坑洞", stats.pothole_total, "所有图片合计"),
  ].join("");
}

function renderRecordRows(records) {
  const body = qs("#records-body");
  body.innerHTML = records.map((record) => `
    <tr data-record-id="${escapeHtml(record.id)}" tabindex="0" aria-label="查看 ${escapeHtml(record.original_filename)}">
      <td><img class="record-thumb" src="${escapeHtml(record.annotated_url)}" alt="" /></td>
      <td>
        <div class="record-file" title="${escapeHtml(record.original_filename)}">${escapeHtml(record.original_filename)}</div>
        <div class="record-time">${escapeHtml(formatTime(record.created_at))}</div>
      </td>
      <td>${escapeHtml(weatherLabel(record.weather_condition))}</td>
      <td>${badge(record.risk_level)}</td>
      <td>${badge(record.review_status, "review")}</td>
    </tr>
  `).join("");

  qsa("tr[data-record-id]", body).forEach((row) => {
    const open = () => openRecord(row.dataset.recordId);
    row.addEventListener("click", open);
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
      }
    });
  });
}

function updateSelectedRow() {
  qsa("tr[data-record-id]").forEach((row) => {
    row.classList.toggle("selected", row.dataset.recordId === state.selectedRecordId);
  });
}

async function loadRecords(page = 1, preserveSelection = false) {
  const params = recordsFilterParams();
  const pageSize = state.pageSize;

  try {
    const probe = await fetchResponse(`/inspections?${new URLSearchParams({ ...Object.fromEntries(params), limit: "1", offset: "0" })}`);
    const total = Number(probe.headers.get("X-Total-Count") || 0);
    const totalPages = Math.max(1, Math.ceil(total / pageSize));
    state.page = Math.min(Math.max(1, page), totalPages);
    state.totalRecords = total;

    const stats = await fetchJson("/inspections/stats");
    state.stats = stats;
    renderRecordKpis(stats);

    const pageParams = new URLSearchParams({
      ...Object.fromEntries(params),
      limit: String(pageSize),
      offset: String((state.page - 1) * pageSize),
    });
    const response = await fetchResponse(`/inspections?${pageParams}`);
    const records = await response.json();
    state.records = records;

    qs("#records-total").textContent = `共 ${total} 条`;
    qs("#records-page-label").textContent = `第 ${state.page} / ${totalPages} 页`;
    qs("#records-prev").disabled = state.page <= 1;
    qs("#records-next").disabled = state.page >= totalPages;
    qs("#records-empty").hidden = records.length > 0;
    qs("#records-pagination").hidden = records.length === 0;
    renderRecordRows(records);

    if (!records.length) {
      state.selectedRecordId = null;
      state.selectedRecord = null;
      qs("#record-detail").innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">⌕</div>
          <strong>没有符合条件的记录</strong>
          <span>调整筛选条件，或先上传一张道路图片。</span>
        </div>
      `;
      return;
    }

    const selectionStillVisible = records.some((record) => record.id === state.selectedRecordId);
    if (!preserveSelection || !selectionStillVisible) {
      state.selectedRecordId = records[0].id;
    }
    await openRecord(state.selectedRecordId);
  } catch (error) {
    qs("#records-body").innerHTML = "";
    qs("#records-empty").hidden = false;
    qs("#records-empty").innerHTML = `
      <div class="empty-icon">!</div>
      <strong>检测记录加载失败</strong>
      <span>${escapeHtml(error.message)}</span>
    `;
    qs("#records-pagination").hidden = true;
  }
}

async function openRecord(recordId) {
  state.selectedRecordId = recordId;
  updateSelectedRow();

  try {
    const record = await fetchJson(`/inspections/${encodeURIComponent(recordId)}`);
    state.selectedRecord = record;
    renderRecordDetail(record);
  } catch (error) {
    qs("#record-detail").innerHTML = `
      <div class="empty-state">
        <div class="empty-icon">!</div>
        <strong>详情加载失败</strong>
        <span>${escapeHtml(error.message)}</span>
      </div>
    `;
  }
}

function renderRecordDetail(record) {
  const maxConfidence = record.detections.length
    ? Math.max(...record.detections.map((item) => Number(item.confidence)))
    : 0;
  const checkedConfirmed = record.review_status === "confirmed" ? "checked" : "";
  const checkedRejected = record.review_status === "rejected" ? "checked" : "";

  qs("#record-detail").innerHTML = `
    <div class="detail-head">
      <div>
        <h3>${escapeHtml(record.original_filename)}</h3>
        <p>${escapeHtml(formatTime(record.created_at))} · ${escapeHtml(record.id)}</p>
      </div>
      <div>${badge(record.review_status, "review")}</div>
    </div>

    <div class="detail-image-tabs">
      <button class="tab-button active" data-image-tab="original" type="button">原始图片</button>
      <button class="tab-button" data-image-tab="annotated" type="button">检测结果图</button>
    </div>
    <img class="detail-image" id="detail-image" src="${escapeHtml(record.original_url)}" alt="检测记录图片" />

    <div class="detail-summary">
      <div class="detail-metric"><span>坑洞数量</span><strong>${record.pothole_count} 个</strong></div>
      <div class="detail-metric"><span>整体风险</span><strong>${escapeHtml(riskLabel(record.risk_level))}</strong></div>
      <div class="detail-metric"><span>最高置信度</span><strong>${maxConfidence.toFixed(3)}</strong></div>
      <div class="detail-metric"><span>拍摄环境</span><strong>${escapeHtml(weatherLabel(record.weather_condition))}</strong></div>
    </div>

    <form class="review-form" id="review-form">
      <h4>人工复核</h4>
      <div class="review-options">
        <label class="review-option">
          <input name="review_action" type="radio" value="confirmed" ${checkedConfirmed || (!checkedRejected ? "checked" : "")} />
          <span>确认有效坑洞</span>
        </label>
        <label class="review-option">
          <input name="review_action" type="radio" value="rejected" ${checkedRejected} />
          <span>标记为误检</span>
        </label>
      </div>
      <div class="field">
        <label for="review-note">审核备注</label>
        <textarea id="review-note" placeholder="例如：现场确认存在坑洞。">${escapeHtml(record.review_note || "")}</textarea>
      </div>
      <div class="review-actions">
        <button class="primary-button" type="submit">保存审核结果</button>
      </div>
    </form>

    <div class="delete-form">
      <div class="delete-box">
        <span>删除后，数据库记录、原图和标注图都会被移除。</span>
        <button class="danger-button" id="delete-record" type="button">删除记录</button>
      </div>
    </div>
  `;

  qsa("[data-image-tab]", qs("#record-detail")).forEach((button) => {
    button.addEventListener("click", () => {
      qsa("[data-image-tab]", qs("#record-detail")).forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
      qs("#detail-image").src = button.dataset.imageTab === "annotated"
        ? record.annotated_url
        : record.original_url;
    });
  });

  qs("#review-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const action = new FormData(event.currentTarget).get("review_action");
    const note = qs("#review-note").value.trim();
    setLoading(true);
    try {
      await fetchJson(`/inspections/${encodeURIComponent(record.id)}/review`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ review_status: action, review_note: note || null }),
      });
      showToast("审核结果已保存。");
      await loadRecords(state.page, true);
    } catch (error) {
      showToast(`保存审核结果失败：${error.message}`, true);
    } finally {
      setLoading(false);
    }
  });

  qs("#delete-record").addEventListener("click", async () => {
    if (!window.confirm(`确认删除记录“${record.original_filename}”吗？`)) return;
    setLoading(true);
    try {
      await fetchResponse(`/inspections/${encodeURIComponent(record.id)}`, { method: "DELETE" });
      showToast("检测记录已删除。");
      if (state.records.length === 1 && state.page > 1) state.page -= 1;
      state.selectedRecordId = null;
      await loadRecords(state.page);
    } catch (error) {
      showToast(`删除记录失败：${error.message}`, true);
    } finally {
      setLoading(false);
    }
  });
}

recordsFilterForm.addEventListener("submit", (event) => {
  event.preventDefault();
  state.page = 1;
  state.selectedRecordId = null;
  loadRecords(1);
});

qs("#records-reset").addEventListener("click", () => {
  recordsFilterForm.reset();
  state.page = 1;
  state.selectedRecordId = null;
  loadRecords(1);
});

qs("#records-prev").addEventListener("click", () => loadRecords(state.page - 1));
qs("#records-next").addEventListener("click", () => loadRecords(state.page + 1));

/* Export */
function parseCsv(text) {
  const source = text.replace(/^\uFEFF/, "");
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;

  for (let index = 0; index < source.length; index += 1) {
    const char = source[index];
    if (quoted) {
      if (char === '"' && source[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (char === '"') {
        quoted = false;
      } else {
        field += char;
      }
    } else if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n") {
      row.push(field.replace(/\r$/, ""));
      if (row.some((cell) => cell !== "")) rows.push(row);
      row = [];
      field = "";
    } else {
      field += char;
    }
  }
  if (field !== "" || row.length) {
    row.push(field.replace(/\r$/, ""));
    if (row.some((cell) => cell !== "")) rows.push(row);
  }

  if (!rows.length) return [];
  const headers = rows[0];
  return rows.slice(1).map((values) => Object.fromEntries(
    headers.map((header, index) => [header, values[index] ?? ""]),
  ));
}

function exportFilterParams() {
  const params = new URLSearchParams();
  const weather = qs("#export-weather").value;
  const risk = qs("#export-risk").value;
  const review = qs("#export-review").value;
  if (weather) params.set("weather_condition", weather);
  if (risk) params.set("risk_level", risk);
  if (review) params.set("review_status", review);
  return params;
}

function renderExport(rows) {
  const uniqueInspections = new Set(rows.map((row) => row.inspection_id));
  const highRiskRows = rows.filter((row) => row.risk_level === "high");
  const confirmedInspections = new Set(
    rows
      .filter((row) => row.review_status === "confirmed")
      .map((row) => row.inspection_id),
  );

  qs("#export-kpis").innerHTML = [
    kpiCard("检测记录", uniqueInspections.size, "去重后的图片任务"),
    kpiCard("坑洞数据行", rows.length, "每行对应一个坑洞"),
    kpiCard("高风险坑洞", highRiskRows.length, "建议优先处理", "warn"),
    kpiCard("已确认记录", confirmedInspections.size, "按检测记录去重"),
  ].join("");

  qs("#export-caption").textContent = `最多预览前 100 行；共 ${rows.length} 行`;
  qs("#export-empty").hidden = rows.length > 0;
  qs("#export-preview-body").innerHTML = rows.slice(0, 100).map((row) => `
    <tr>
      <td>${escapeHtml(String(row.inspection_id).slice(0, 8))}</td>
      <td>${escapeHtml(row.original_filename)}</td>
      <td>${escapeHtml(weatherLabel(row.weather_condition))}</td>
      <td>${escapeHtml(row.pothole_count)}</td>
      <td>${badge(row.image_risk_level)}</td>
      <td>${badge(row.review_status, "review")}</td>
      <td>${Number(row.confidence).toFixed(3)}</td>
      <td>${escapeHtml(row.risk_score)}</td>
    </tr>
  `).join("");
  qs("#download-csv").disabled = rows.length === 0;
}

async function loadExportPreview() {
  const params = exportFilterParams();
  setLoading(true);
  try {
    const response = await fetchResponse(`/export.csv${params.size ? `?${params}` : ""}`);
    const blob = await response.blob();
    const rows = parseCsv(await blob.text());
    state.exportRows = rows;
    state.exportBlob = blob;
    renderExport(rows);
  } catch (error) {
    state.exportRows = [];
    state.exportBlob = null;
    renderExport([]);
    showToast(`导出数据获取失败：${error.message}`, true);
  } finally {
    setLoading(false);
  }
}

qs("#export-refresh").addEventListener("click", loadExportPreview);
["#export-weather", "#export-risk", "#export-review"].forEach((selector) => {
  qs(selector).addEventListener("change", loadExportPreview);
});

qs("#download-csv").addEventListener("click", () => {
  if (!state.exportBlob || !state.exportRows.length) return;
  const link = document.createElement("a");
  const url = URL.createObjectURL(state.exportBlob);
  const stamp = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
  link.href = url;
  link.download = `mwpd_detections_${stamp}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast(`已开始下载 ${state.exportRows.length} 行 CSV 数据。`);
});

/* Navigation and startup */
qsa(".nav-item").forEach((button) => {
  button.addEventListener("click", () => activateView(button.dataset.view));
});

qsa("[data-jump]").forEach((button) => {
  button.addEventListener("click", () => activateView(button.dataset.jump));
});

qs("#recent-records").addEventListener("click", (event) => {
  const button = event.target.closest("[data-mini-id]");
  if (!button) return;
  state.page = 1;
  state.selectedRecordId = button.dataset.miniId;
  recordsFilterForm.reset();
  activateView("records");
});

qs("#mobile-menu").addEventListener("click", () => {
  qs(".sidebar").classList.toggle("open");
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") qs(".sidebar").classList.remove("open");
});

async function initialize() {
  await checkHealth();
  await loadModelStatus();
  await loadDashboard();
}

initialize();
