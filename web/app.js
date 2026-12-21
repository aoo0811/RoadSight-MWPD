const API_BASE = "/api/v1";

const WEATHER_LABELS = {
  unknown: "Unspecified",
  day: "Day",
  twilight: "Twilight",
  night: "Night",
  rain: "Rain",
};

const RISK_LABELS = {
  none: "No Risk",
  low: "Low Risk",
  medium: "Medium Risk",
  high: "High Risk",
};

const REVIEW_LABELS = {
  pending: "Pending Review",
  confirmed: "Confirmed",
  corrected: "Corrected",
  rejected: "False Positive",
};

const VIEW_META = {
  dashboard: {
    eyebrow: "ROAD ANOMALY MANAGEMENT",
    title: "Dashboard",
    subtitle: "Review inspection volume, risk distribution, and recent records.",
  },
  detect: {
    eyebrow: "MULTI-WEATHER ROAD INSPECTION",
    title: "Road Inspection",
    subtitle: "Upload road images, photos, or videos to detect suspected potholes and generate visual risk alerts.",
  },
  records: {
    eyebrow: "INSPECTION RECORDS",
    title: "Inspection Records",
    subtitle: "Browse historical results, confirm valid potholes, or mark false detections.",
  },
  export: {
    eyebrow: "ROAD ANOMALY EXPORT",
    title: "Data Export",
    subtitle: "Generate maintenance lists by capture condition, risk level, and review status.",
  },
};

const state = {
  view: "dashboard",
  stats: null,
  result: null,
  mediaMode: "image",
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
  return WEATHER_LABELS[value] || value || "Unspecified";
}

function riskLabel(value) {
  return RISK_LABELS[value] || value || "Unknown";
}

function reviewLabel(value) {
  return REVIEW_LABELS[value] || value || "Unknown";
}

function formatTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", {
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

function annotatedUrlFor(record) {
  const revision = [
    record.review_status,
    record.pothole_count,
    record.model_pothole_count,
    record.manual_added_count,
    record.false_positive_removed_count,
    record.risk_level,
  ].join("-");
  return `${record.annotated_url}?v=${encodeURIComponent(revision)}`;
}

function annotatedUrlForFrame(record, frame) {
  if (frame.is_representative) {
    return annotatedUrlFor(record);
  }
  return frame.annotated_url;
}

function formatVideoTimestamp(value) {
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds < 0) return "00:00";
  const whole = Math.floor(seconds);
  const minutes = Math.floor(whole / 60);
  return `${String(minutes).padStart(2, "0")}:${String(whole % 60).padStart(2, "0")}`;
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
    throw new Error("Unable to connect to the backend. Make sure FastAPI is running.");
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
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
  pill.lastChild.textContent = online ? " Backend connected" : " Backend offline";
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
      <strong>Checking model</strong>
      <small>Loading model status</small>
    </div>
  `;

  try {
    const status = await fetchJson("/model/status");
    const names = status.available
      ? (status.class_names || []).join(", ")
      : "Model unavailable";
    container.innerHTML = `
      <span class="status-dot ${status.available ? "" : "offline"}"></span>
      <div>
        <strong>${status.available ? "Real model loaded" : "Model failed to load"}</strong>
        <small>${escapeHtml(names || "—")}<br />Input ${escapeHtml(status.input_size ?? "—")} × ${escapeHtml(status.input_size ?? "—")}</small>
      </div>
    `;
  } catch (error) {
    container.innerHTML = `
      <span class="status-dot offline"></span>
      <div>
        <strong>Model status unknown</strong>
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
    const [stats, recentResponse, roadSummary] = await Promise.all([
      fetchJson("/inspections/stats"),
      fetchResponse("/inspections?limit=5&offset=0"),
      fetchJson("/inspections/road-summary"),
    ]);
    const recent = await recentResponse.json();
    state.stats = stats;

    qs("#dashboard-kpis").innerHTML = [
      kpiCard("Total inspections", stats.total, "All saved records"),
      kpiCard("High-risk records", stats.high_risk, "Review first", "warn"),
      kpiCard("Pending review", stats.pending_review, "Confirm potholes or mark false positives"),
      kpiCard("Detected potholes", stats.pothole_total, "Total across all records"),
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
    qs("#dashboard-updated").textContent = `Updated ${formatTime(new Date().toISOString())}`;

    const roadBody = qs("#road-summary-body");
    roadBody.innerHTML = roadSummary.map((item) => `
      <tr>
        <td><strong>${escapeHtml(item.road_name)}</strong></td>
        <td>${item.total_records}</td>
        <td>${item.pothole_records}</td>
        <td>${item.repair_candidate_records}</td>
        <td>${item.pending_records}</td>
        <td>${item.final_pothole_total}</td>
        <td>${badge(item.highest_risk)}</td>
        <td>${escapeHtml(item.recommendation)}</td>
      </tr>
    `).join("");
    qs("#road-summary-empty").hidden = roadSummary.length > 0;

    const recentContainer = qs("#recent-records");
    if (!recent.length) {
      recentContainer.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">⌗</div>
          <strong>No inspection records yet</strong>
          <span>Upload your first road image and the result will appear here.</span>
        </div>
      `;
      return;
    }

    recentContainer.innerHTML = recent.map((record) => `
      <button class="mini-record" data-mini-id="${escapeHtml(record.id)}" type="button">
        <img src="${escapeHtml(annotatedUrlFor(record))}" alt="${escapeHtml(record.original_filename)} detection result thumbnail" />
        <div class="mini-record-body">
          <strong>${escapeHtml(record.original_filename)}</strong>
          <small>${escapeHtml(record.road_name || "Unassigned road")} · ${escapeHtml(weatherLabel(record.weather_condition))}</small>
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
        <strong>Failed to load dashboard</strong>
        <span>${escapeHtml(error.message)}</span>
      </div>
    `;
  }
}

/* Detection */
const imageInput = qs("#image-input");
const dropzone = qs("#dropzone");
const uploadPreview = qs("#upload-preview");
const videoPreview = qs("#upload-video-preview");
const detectError = qs("#detect-error");
const detectButton = qs("#detect-button");

function clearDetectionResult() {
  state.result = null;
  qs("#result-section").hidden = true;
  qs("#result-detection-body").innerHTML = "";
  qs("#result-kpis").innerHTML = "";
  qs("#verdict-text").textContent = "";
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
    state.mediaMode = "image";
    dropzone.classList.remove("has-file");
    qs("#file-chip").hidden = true;
    uploadPreview.hidden = true;
    videoPreview.hidden = true;
    videoPreview.removeAttribute("src");
    return;
  }

  const lowerName = file.name.toLowerCase();
  const videoExtensions = [".mp4", ".mov", ".avi", ".mkv"];
  const imageExtensions = [".jpg", ".jpeg", ".png"];
  const isVideo = videoExtensions.some((extension) => lowerName.endsWith(extension));
  const allowedExtensions = isVideo ? videoExtensions : imageExtensions;
  if (!allowedExtensions.some((extension) => lowerName.endsWith(extension))) {
    setDetectError(
      "Supported formats: JPG, JPEG, PNG images or MP4, MOV, AVI, MKV videos.",
    );
    imageInput.value = "";
    return;
  }
  state.mediaMode = isVideo ? "video" : "image";
  const maxBytes = (isVideo ? 100 : 10) * 1024 * 1024;
  if (file.size > maxBytes) {
    setDetectError(
      isVideo
        ? "The video exceeds the 100 MB limit. Choose a smaller video."
        : "The image exceeds the 10 MB limit. Choose a smaller image.",
    );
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
  if (isVideo) {
    uploadPreview.hidden = true;
    videoPreview.src = state.previewUrl;
    videoPreview.hidden = false;
  } else {
    videoPreview.hidden = true;
    videoPreview.removeAttribute("src");
    uploadPreview.src = state.previewUrl;
    uploadPreview.hidden = false;
  }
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
    Current visual risk level:
    <strong>${escapeHtml(riskLabel(result.risk_level))}</strong>.
    This result is for visual prioritization only and does not represent actual pothole depth or engineering severity.
  `;
}

function renderDetectionResult(result) {
  state.result = result;
  const section = qs("#result-section");
  section.hidden = false;

  qs("#mock-notice").hidden = result.model_name !== "mock";
  qs("#result-record-id").textContent = `Record ${result.id}`;
  const sourceLabel = result.media_type === "video"
    ? `Video · ${result.sampled_frames} sampled frames`
    : "Single image";
  qs("#result-kpis").innerHTML = [
    kpiCard(
      "Potholes",
      `${result.pothole_count}`,
      result.media_type === "video" ? "Representative frame" : "Current image",
    ),
    kpiCard("Overall risk", riskLabel(result.risk_level), "Visual risk alert", result.risk_level === "high" ? "danger" : result.risk_level === "medium" ? "warn" : ""),
    kpiCard("Road / section", result.road_name || "Not provided", sourceLabel),
    kpiCard("Review status", reviewLabel(result.review_status), "Manage in Inspection Records"),
  ].join("");

  const riskBanner = qs("#risk-banner");
  riskBanner.className = `risk-banner ${result.risk_level}`;
  riskBanner.innerHTML = riskBannerHtml(result);
  qs("#verdict-title").textContent = result.pothole_count > 0
    ? "Suspected potholes found — manual review recommended"
    : "No obvious potholes found";
  qs("#verdict-text").textContent = result.conclusion;
  qs("#result-original-image").src = result.original_url;
  qs("#result-annotated-image").src = result.annotated_url;
  qs("#result-detection-count").textContent = `${result.detections.length} detection box(es)`;

  const body = qs("#result-detection-body");
  if (!result.detections.length) {
    body.innerHTML = `
      <tr>
        <td colspan="9" style="padding:28px;text-align:center;color:#7b8ea3">
          No potholes were detected in this image. The record has still been saved.
        </td>
      </tr>
    `;
  } else {
    body.innerHTML = result.detections.map((item, index) => `
      <tr>
        <td>${index + 1}</td>
        <td>Pothole</td>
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

}

qs("#detect-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  setDetectError("");

  // 新请求开始前先清掉旧结果，失败时不会继续显示上一张图片。
  clearDetectionResult();

  if (!state.selectedFile) {
    setDetectError(
      state.mediaMode === "video"
        ? "Select a road video first."
        : "Select a road image first.",
    );
    return;
  }

  const formData = new FormData();
  formData.append(
    state.mediaMode === "video" ? "video" : "image",
    state.selectedFile,
    state.selectedFile.name,
  );
  formData.append("weather_condition", qs("#weather-select").value);
  formData.append("road_name", qs("#road-name-input").value.trim());

  detectButton.disabled = true;
  detectButton.textContent = state.mediaMode === "video" ? "Sampling video frames…" : "Detecting…";
  setLoading(true);
  try {
    const endpoint = state.mediaMode === "video" ? "/inspections/video" : "/inspections";
    const result = await fetchJson(endpoint, {
      method: "POST",
      body: formData,
    });
    renderDetectionResult(result);
    showToast(`Detection complete: ${result.pothole_count} pothole(s) found.`);
  } catch (error) {
    setDetectError(error.message);
    showToast(error.message, true);
  } finally {
    detectButton.disabled = false;
    detectButton.textContent = "Run detection";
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
    kpiCard("Total inspections", stats.total, "All saved records"),
    kpiCard("High-risk records", stats.high_risk, "Review first", "warn"),
    kpiCard("Pending review", stats.pending_review, "Confirm or mark false positives"),
    kpiCard("Detected potholes", stats.pothole_total, "Total across all records"),
  ].join("");
}

function renderRecordRows(records) {
  const body = qs("#records-body");
  body.innerHTML = records.map((record) => `
    <tr data-record-id="${escapeHtml(record.id)}" tabindex="0" aria-label="View ${escapeHtml(record.original_filename)}">
      <td><img class="record-thumb" src="${escapeHtml(annotatedUrlFor(record))}" alt="" /></td>
      <td>
        <div class="record-file" title="${escapeHtml(record.original_filename)}">${escapeHtml(record.original_filename)}</div>
        <div class="record-time">${escapeHtml(record.road_name || "Unassigned road")} · ${record.media_type === "video" ? `Video/${record.sampled_frames} frames` : "Image"} · ${escapeHtml(formatTime(record.created_at))}</div>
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

    qs("#records-total").textContent = `${total} total`;
    qs("#records-page-label").textContent = `Page ${state.page} / ${totalPages}`;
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
          <strong>No matching records</strong>
          <span>Adjust the filters or upload a road image first.</span>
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
      <strong>Failed to load inspection records</strong>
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
        <strong>Failed to load record details</strong>
        <span>${escapeHtml(error.message)}</span>
      </div>
    `;
  }
}

function renderRecordDetail(record, options = {}) {
  const sourceLabel = record.media_type === "video"
    ? `Video · ${record.sampled_frames} sampled frames`
    : "Image";
  const activeImageTab = options.activeImageTab === "annotated"
    ? "annotated"
    : "original";
  const annotatedUrl = annotatedUrlFor(record);
  const detailImageUrl = activeImageTab === "annotated"
    ? annotatedUrl
    : record.original_url;
  const videoFrames = record.media_type === "video" && Array.isArray(record.frames)
    ? record.frames
    : [];
  const representativeFrameIndex = Math.max(
    0,
    videoFrames.findIndex((frame) => frame.is_representative),
  );
  const requestedFrameIndex = Number.isInteger(options.preferredFrameIndex)
    ? options.preferredFrameIndex
    : representativeFrameIndex;
  let selectedFrameIndex = Math.min(
    Math.max(0, requestedFrameIndex),
    Math.max(0, videoFrames.length - 1),
  );
  let activeImageTabState = activeImageTab;

  function frameImageUrl(frame, tab = activeImageTabState) {
    if (!frame) return detailImageUrl;
    return tab === "annotated"
      ? annotatedUrlForFrame(record, frame)
      : frame.original_url;
  }

  function frameStatusLabel(frame) {
    const countLabel = frame.pothole_count > 0
      ? `${frame.pothole_count} suspected pothole(s)`
      : "No potholes found";
    return `${formatVideoTimestamp(frame.timestamp_sec)} · ${countLabel} · ${riskLabel(frame.risk_level)}`;
  }

  const initialFrame = videoFrames[selectedFrameIndex];
  const initialImageUrl = initialFrame
    ? frameImageUrl(initialFrame, activeImageTab)
    : detailImageUrl;
  const summaryMetrics = videoFrames.length
    ? [
        ["Sampled frames", `${record.sampled_frames}`],
        ["Frames with potholes", `${record.positive_frames}`],
        ["Overall risk", riskLabel(record.risk_level)],
        ["Capture condition", weatherLabel(record.weather_condition)],
      ]
    : [
        ["Potholes", `${record.pothole_count}`],
        ["Overall risk", riskLabel(record.risk_level)],
        ["Capture condition", weatherLabel(record.weather_condition)],
        ["Media type", sourceLabel],
      ];
  const checkedConfirmed = record.review_status === "confirmed" ? "checked" : "";
  const checkedRejected = record.review_status === "rejected" ? "checked" : "";
  const annotationOpen = Boolean(options.openAnnotation);
  const hasCorrections = (
    record.manual_added_count > 0
    || record.false_positive_removed_count > 0
    || record.review_status === "corrected"
  );
  const correctionSummary = hasCorrections ? `
    <div class="correction-summary" aria-label="Manual correction summary">
      <div class="correction-node">
        <span>Model original</span>
        <strong>${record.model_pothole_count}</strong>
      </div>
      <div class="correction-node added">
        <span>Manual added</span>
        <strong>${record.manual_added_count}</strong>
      </div>
      <div class="correction-node removed">
        <span>False positives</span>
        <strong>${record.false_positive_removed_count}</strong>
      </div>
      <div class="correction-node final">
        <span>Final</span>
        <strong>${record.pothole_count}</strong>
      </div>
    </div>
  ` : "";
  const videoGallery = videoFrames.length ? `
    <div class="video-gallery" id="video-gallery" tabindex="0" aria-label="Sampled video frame gallery">
      <div class="video-gallery-head">
        <div class="video-gallery-title">
          <span class="panel-kicker">VIDEO FRAMES</span>
          <strong>Sampled video frames</strong>
        </div>
        <span class="video-frame-counter" id="video-frame-counter">
          Frame ${selectedFrameIndex + 1} / ${videoFrames.length}
        </span>
      </div>
      <div class="video-frame-stage">
        <button class="frame-nav prev" id="video-frame-prev" type="button" aria-label="Previous frame" ${selectedFrameIndex === 0 ? "disabled" : ""}>‹</button>
        <img
          class="detail-image"
          id="detail-image"
          src="${escapeHtml(initialImageUrl)}"
          alt="${escapeHtml(record.original_filename)} frame ${selectedFrameIndex + 1}"
        />
        <button class="frame-nav next" id="video-frame-next" type="button" aria-label="Next frame" ${selectedFrameIndex === videoFrames.length - 1 ? "disabled" : ""}>›</button>
        <span class="video-frame-caption" id="video-frame-caption">
          ${escapeHtml(frameStatusLabel(videoFrames[selectedFrameIndex]))}
        </span>
      </div>
      <div class="video-frame-strip" id="video-frame-strip">
        ${videoFrames.map((frame, index) => `
          <button
            class="frame-thumb ${index === selectedFrameIndex ? "active" : ""}"
            data-frame-index="${index}"
            type="button"
            aria-label="View frame ${index + 1}"
          >
            <img
              src="${escapeHtml(annotatedUrlForFrame(record, frame))}"
              alt="Frame ${index + 1} detection thumbnail"
              loading="lazy"
            />
            <span class="frame-thumb-meta">
              <span>${escapeHtml(formatVideoTimestamp(frame.timestamp_sec))}</span>
              <span class="${frame.pothole_count > 0 ? "has-pothole" : "clear"}">
                ${frame.pothole_count > 0 ? `${frame.pothole_count}` : "Clear"}
              </span>
            </span>
          </button>
        `).join("")}
      </div>
      <p class="video-gallery-note">
        All sampled frames from this video are kept in this single record. Use the arrow buttons, keyboard arrow keys, or thumbnails to switch frames.
      </p>
    </div>
  ` : `
    <img class="detail-image" id="detail-image" src="${escapeHtml(detailImageUrl)}" alt="Inspection record image" />
  `;

  qs("#record-detail").innerHTML = `
    <div class="detail-head">
      <div>
        <h3>${escapeHtml(record.original_filename)}</h3>
        <p>${escapeHtml(record.road_name || "No road name provided")} · ${escapeHtml(sourceLabel)} · ${escapeHtml(formatTime(record.created_at))}</p>
      </div>
      <div>${badge(record.review_status, "review")}</div>
    </div>

    <div class="detail-overview">
      <div class="detail-media">
        <div class="detail-image-tabs">
          <button class="tab-button ${activeImageTab === "original" ? "active" : ""}" data-image-tab="original" type="button">${videoFrames.length ? "Original frame" : "Original image"}</button>
          <button class="tab-button ${activeImageTab === "annotated" ? "active" : ""}" data-image-tab="annotated" type="button">${videoFrames.length ? "Annotated frame" : "Annotated result"}</button>
        </div>
        ${videoGallery}
      </div>
      <div class="detail-info">
        <div class="detail-summary">
          ${summaryMetrics.map(([label, value]) => `
            <div class="detail-metric">
              <span>${escapeHtml(label)}</span>
              <strong>${escapeHtml(value)}</strong>
            </div>
          `).join("")}
        </div>

        <div class="verdict-panel detail-verdict">
          <div>
            <span class="panel-kicker">FINAL RESULT</span>
            <h3>${record.pothole_count > 0 ? "Suspected potholes found" : "No obvious potholes found"}</h3>
            <p>${escapeHtml(record.conclusion)}</p>
          </div>
        </div>
        ${correctionSummary}
      </div>
    </div>

    <div class="annotation-toolbar">
      <div class="annotation-toolbar-copy">
        <span class="annotation-toolbar-icon" aria-hidden="true">✎</span>
        <div>
          <h4>${videoFrames.length ? "Edit boxes on the representative frame" : "Edit detection boxes"}</h4>
          <p>${videoFrames.length
            ? "Manual editing currently applies to the representative frame; other sampled frames remain viewable. Saving will redraw the result and update this record."
            : "Drag on the original image to add a missed pothole, or click a false-positive box and delete it. Each change automatically redraws the result and updates the conclusion."}</p>
        </div>
      </div>
      <button class="secondary-button" id="annotation-toggle" type="button">
        ${annotationOpen ? "Close annotation tool" : "Open annotation tool"}
      </button>
    </div>
    <div class="annotation-editor" id="annotation-editor" ${annotationOpen ? "" : "hidden"}>
      <div class="annotation-stage" id="annotation-stage">
        <img id="annotation-image" src="${escapeHtml(record.original_url)}" alt="Base image for manual box editing" draggable="false" />
        <svg id="annotation-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-label="Detection box overlay"></svg>
      </div>
      <div class="annotation-guide">
        <span><b>1</b> Drag on an empty area to add a missed pothole</span>
        <span><b>2</b> Click a model box to remove a false positive</span>
        <span><b>3</b> The system redraws the result and updates the conclusion</span>
      </div>
      <div class="annotation-actions">
        <span id="annotation-selected">No detection box selected</span>
        <button class="danger-button" id="delete-detection" type="button" disabled>
          Delete selected box
        </button>
      </div>
      <div class="annotation-box-list" id="annotation-box-list"></div>
    </div>

    <div class="review-layout">
      <form class="review-form" id="review-form">
        <h4>Manual review</h4>
        ${record.review_status === "corrected" ? `
          <p class="review-hint">This record was updated from your manual box corrections. Save it as Confirmed if the result is correct, or mark the entire record as a False Positive.</p>
        ` : ""}
        <div class="review-options">
          <label class="review-option">
            <input name="review_action" type="radio" value="confirmed" ${checkedConfirmed || (!checkedRejected ? "checked" : "")} />
            <span>Confirm final result</span>
          </label>
          <label class="review-option">
            <input name="review_action" type="radio" value="rejected" ${checkedRejected} />
            <span>Mark as false positive</span>
          </label>
        </div>
        <div class="field">
          <label for="review-note">Review note</label>
          <textarea id="review-note" placeholder="e.g. Confirmed on site.">${escapeHtml(record.review_note || "")}</textarea>
        </div>
        <div class="review-actions">
          <button class="primary-button" type="submit">Save review</button>
        </div>
      </form>

      <div class="delete-form">
        <div class="delete-box">
          <span>Deleting removes the database record, original image, annotated image, and sampled frames.</span>
          <button class="danger-button" id="delete-record" type="button">Delete record</button>
        </div>
      </div>
    </div>
  `;

  const detailImageElement = qs("#detail-image");

  function updateFrameGallery() {
    if (!videoFrames.length) return;
    const frame = videoFrames[selectedFrameIndex];
    detailImageElement.src = frameImageUrl(frame);
    detailImageElement.alt = `${record.original_filename} frame ${selectedFrameIndex + 1}`;
    qs("#video-frame-counter").textContent = `Frame ${selectedFrameIndex + 1} / ${videoFrames.length}`;
    qs("#video-frame-caption").textContent = frameStatusLabel(frame);
    qs("#video-frame-prev").disabled = selectedFrameIndex === 0;
    qs("#video-frame-next").disabled = selectedFrameIndex === videoFrames.length - 1;
    qsa("[data-frame-index]", qs("#video-frame-strip")).forEach((button) => {
      const isActive = Number(button.dataset.frameIndex) === selectedFrameIndex;
      button.classList.toggle("active", isActive);
      if (isActive) {
        const strip = qs("#video-frame-strip");
        const buttonRect = button.getBoundingClientRect();
        const stripRect = strip.getBoundingClientRect();
        if (buttonRect.left < stripRect.left) {
          strip.scrollBy({
            left: buttonRect.left - stripRect.left - 8,
            behavior: "smooth",
          });
        } else if (buttonRect.right > stripRect.right) {
          strip.scrollBy({
            left: buttonRect.right - stripRect.right + 8,
            behavior: "smooth",
          });
        }
      }
    });
  }

  function selectVideoFrame(index) {
    if (!videoFrames.length) return;
    selectedFrameIndex = Math.min(
      Math.max(0, index),
      videoFrames.length - 1,
    );
    updateFrameGallery();
  }

  qsa("[data-image-tab]", qs("#record-detail")).forEach((button) => {
    button.addEventListener("click", () => {
      qsa("[data-image-tab]", qs("#record-detail")).forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
      activeImageTabState = button.dataset.imageTab;
      if (videoFrames.length) {
        updateFrameGallery();
      } else {
        detailImageElement.src = activeImageTabState === "annotated"
          ? annotatedUrl
          : record.original_url;
      }
    });
  });

  if (videoFrames.length) {
    qs("#video-frame-prev").addEventListener("click", () => {
      selectVideoFrame(selectedFrameIndex - 1);
    });
    qs("#video-frame-next").addEventListener("click", () => {
      selectVideoFrame(selectedFrameIndex + 1);
    });
    qsa("[data-frame-index]", qs("#video-frame-strip")).forEach((button) => {
      button.addEventListener("click", () => {
        selectVideoFrame(Number(button.dataset.frameIndex));
      });
    });
    qs("#video-gallery").addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        selectVideoFrame(selectedFrameIndex - 1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        selectVideoFrame(selectedFrameIndex + 1);
      }
    });
    updateFrameGallery();
  }

  const annotationToggle = qs("#annotation-toggle");
  const annotationEditor = qs("#annotation-editor");
  const annotationSvg = qs("#annotation-svg");
  const deleteDetectionButton = qs("#delete-detection");
  const selectedLabel = qs("#annotation-selected");
  const boxList = qs("#annotation-box-list");
  const riskColors = {
    none: "#64748b",
    low: "#16a34a",
    medium: "#f97316",
    high: "#dc2626",
  };
  let selectedDetectionId = null;
  let drawing = null;
  let draftRect = null;

  async function updateRecordAfterEdit(updatedRecord) {
    const index = state.records.findIndex((item) => item.id === updatedRecord.id);
    if (index >= 0) state.records[index] = updatedRecord;
    state.selectedRecord = updatedRecord;
    renderRecordRows(state.records);
    updateSelectedRow();
    renderRecordDetail(updatedRecord, {
      activeImageTab: "annotated",
      openAnnotation: true,
    });
    try {
      const stats = await fetchJson("/inspections/stats");
      state.stats = stats;
      renderRecordKpis(stats);
    } catch (_error) {
      // 画框结果已保存；统计刷新失败不影响当前修正结果。
    }
  }

  function selectDetection(detectionId) {
    selectedDetectionId = detectionId;
    qsa("rect[data-box-id]", annotationSvg).forEach((rect) => {
      rect.classList.toggle("selected", rect.dataset.boxId === detectionId);
    });
    qsa("[data-box-row-id]", boxList).forEach((row) => {
      row.classList.toggle("selected", row.dataset.boxRowId === detectionId);
    });
    const detection = record.detections.find((item) => item.id === detectionId);
    deleteDetectionButton.disabled = !detection;
    selectedLabel.textContent = detection
      ? `Selected: ${detection.source === "manual" ? "Manual box" : "Model box"} · ${riskLabel(detection.risk_level)} · ${detection.risk_score} pts`
      : "No detection box selected";
  }

  function drawAnnotationBoxes() {
    annotationSvg.innerHTML = "";
    for (const detection of record.detections) {
      const box = detection.bbox;
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", String(box.x1 * 100));
      rect.setAttribute("y", String(box.y1 * 100));
      rect.setAttribute("width", String((box.x2 - box.x1) * 100));
      rect.setAttribute("height", String((box.y2 - box.y1) * 100));
      rect.setAttribute("rx", "0.6");
      rect.setAttribute("vector-effect", "non-scaling-stroke");
      rect.setAttribute("data-box-id", detection.id);
      rect.setAttribute(
        "style",
        `--box-color:${riskColors[detection.risk_level] || "#64748b"};`,
      );
      rect.classList.add("annotation-box", detection.risk_level);
      if (detection.source === "manual") rect.classList.add("manual");
      if (detection.id === selectedDetectionId) rect.classList.add("selected");
      rect.addEventListener("click", (event) => {
        event.stopPropagation();
        selectDetection(detection.id);
      });
      annotationSvg.appendChild(rect);
    }

    boxList.innerHTML = record.detections.map((detection, index) => `
      <button
        class="annotation-box-row ${detection.id === selectedDetectionId ? "selected" : ""}"
        data-box-row-id="${escapeHtml(detection.id)}"
        type="button"
      >
        <span class="box-order">${index + 1}</span>
        <span>${detection.source === "manual" ? "Manual box" : "Model box"}</span>
        <span>${escapeHtml(riskLabel(detection.risk_level))}</span>
        <span>${escapeHtml(detection.risk_score)} pts</span>
      </button>
    `).join("");
    qsa("[data-box-row-id]", boxList).forEach((button) => {
      button.addEventListener("click", () => selectDetection(button.dataset.boxRowId));
    });
    deleteDetectionButton.disabled = !selectedDetectionId;
    const selected = record.detections.find((item) => item.id === selectedDetectionId);
    selectedLabel.textContent = selected
      ? `Selected: ${selected.source === "manual" ? "Manual box" : "Model box"} · ${riskLabel(selected.risk_level)} · ${selected.risk_score} pts`
      : "No detection box selected";
  }

  function pointerToSvg(event) {
    const bounds = annotationSvg.getBoundingClientRect();
    return {
      x: Math.min(100, Math.max(0, ((event.clientX - bounds.left) / bounds.width) * 100)),
      y: Math.min(100, Math.max(0, ((event.clientY - bounds.top) / bounds.height) * 100)),
    };
  }

  if (annotationOpen) drawAnnotationBoxes();

  annotationToggle.addEventListener("click", () => {
    const opening = annotationEditor.hidden;
    annotationEditor.hidden = !opening;
    annotationToggle.textContent = opening ? "Close annotation tool" : "Open annotation tool";
    if (opening) {
      selectedDetectionId = null;
      drawAnnotationBoxes();
    }
  });

  annotationSvg.addEventListener("pointerdown", (event) => {
    if (event.target instanceof SVGElement && event.target.dataset.boxId) return;
    const point = pointerToSvg(event);
    drawing = { start: point, current: point, pointerId: event.pointerId };
    annotationSvg.setPointerCapture(event.pointerId);
    draftRect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    draftRect.classList.add("annotation-draft");
    draftRect.setAttribute("vector-effect", "non-scaling-stroke");
    annotationSvg.appendChild(draftRect);
  });

  annotationSvg.addEventListener("pointermove", (event) => {
    if (!drawing || !draftRect) return;
    drawing.current = pointerToSvg(event);
    const x = Math.min(drawing.start.x, drawing.current.x);
    const y = Math.min(drawing.start.y, drawing.current.y);
    const width = Math.abs(drawing.current.x - drawing.start.x);
    const height = Math.abs(drawing.current.y - drawing.start.y);
    draftRect.setAttribute("x", String(x));
    draftRect.setAttribute("y", String(y));
    draftRect.setAttribute("width", String(width));
    draftRect.setAttribute("height", String(height));
  });

  annotationSvg.addEventListener("pointerup", async (event) => {
    if (!drawing) return;
    const currentDrawing = drawing;
    drawing = null;
    if (draftRect) {
      draftRect.remove();
      draftRect = null;
    }
    const x1 = Math.min(currentDrawing.start.x, currentDrawing.current.x) / 100;
    const y1 = Math.min(currentDrawing.start.y, currentDrawing.current.y) / 100;
    const x2 = Math.max(currentDrawing.start.x, currentDrawing.current.x) / 100;
    const y2 = Math.max(currentDrawing.start.y, currentDrawing.current.y) / 100;
    if (x2 - x1 < 0.01 || y2 - y1 < 0.01) return;

    setLoading(true);
    try {
      const updated = await fetchJson(
        `/inspections/${encodeURIComponent(record.id)}/detections`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            bbox: {
              x1: Number(x1.toFixed(5)),
              y1: Number(y1.toFixed(5)),
              x2: Number(x2.toFixed(5)),
              y2: Number(y2.toFixed(5)),
            },
          }),
        },
      );
      showToast("Manual detection box added and the result image regenerated.");
      await updateRecordAfterEdit(updated);
    } catch (error) {
      showToast(`Failed to add detection box: ${error.message}`, true);
    } finally {
      setLoading(false);
    }
  });

  annotationSvg.addEventListener("pointercancel", () => {
    drawing = null;
    if (draftRect) draftRect.remove();
    draftRect = null;
  });

  deleteDetectionButton.addEventListener("click", async () => {
    if (!selectedDetectionId) return;
    setLoading(true);
    try {
      const updated = await fetchJson(
        `/inspections/${encodeURIComponent(record.id)}/detections/${encodeURIComponent(selectedDetectionId)}`,
        { method: "DELETE" },
      );
      showToast("Detection box deleted and the result image regenerated.");
      await updateRecordAfterEdit(updated);
    } catch (error) {
      showToast(`Failed to delete detection box: ${error.message}`, true);
    } finally {
      setLoading(false);
    }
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
      showToast("Review saved.");
      await loadRecords(state.page, true);
    } catch (error) {
      showToast(`Failed to save review: ${error.message}`, true);
    } finally {
      setLoading(false);
    }
  });

  qs("#delete-record").addEventListener("click", async () => {
    if (!window.confirm(`Delete record "${record.original_filename}"?`)) return;
    setLoading(true);
    try {
      await fetchResponse(`/inspections/${encodeURIComponent(record.id)}`, { method: "DELETE" });
      showToast("Inspection record deleted.");
      if (state.records.length === 1 && state.page > 1) state.page -= 1;
      state.selectedRecordId = null;
      await loadRecords(state.page);
    } catch (error) {
      showToast(`Failed to delete record: ${error.message}`, true);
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
  const reviewedInspections = new Set(
    rows
      .filter((row) => ["confirmed", "corrected"].includes(row.review_status))
      .map((row) => row.inspection_id),
  );

  qs("#export-kpis").innerHTML = [
    kpiCard("Inspection records", uniqueInspections.size, "Unique inspection tasks"),
    kpiCard("Pothole rows", rows.length, "One row per pothole"),
    kpiCard("High-risk potholes", highRiskRows.length, "Handle first", "warn"),
    kpiCard("Reviewed records", reviewedInspections.size, "Confirmed and corrected"),
  ].join("");

  qs("#export-caption").textContent = `Previewing up to 100 rows; ${rows.length} total`;
  qs("#export-empty").hidden = rows.length > 0;
  qs("#export-preview-body").innerHTML = rows.slice(0, 100).map((row) => `
    <tr>
      <td>${escapeHtml(String(row.inspection_id).slice(0, 8))}</td>
      <td>${escapeHtml(row.original_filename)}</td>
      <td>${escapeHtml(row.road_name || "—")}</td>
      <td>${row.media_type === "video" ? `Video/${escapeHtml(row.sampled_frames)} frames` : "Image"}</td>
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
    showToast(`Failed to load export data: ${error.message}`, true);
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
  showToast(`Downloading CSV with ${state.exportRows.length} data row(s).`);
});

qs("#download-road-summary").addEventListener("click", async () => {
  setLoading(true);
  try {
    const response = await fetchResponse("/export/road-summary.csv");
    const blob = await response.blob();
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);
    const stamp = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
    link.href = url;
    link.download = `mwpd_road_summary_${stamp}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast("Downloading road summary CSV.");
  } catch (error) {
    showToast(`Failed to download road summary: ${error.message}`, true);
  } finally {
    setLoading(false);
  }
});

/* Navigation and startup */
qsa(".nav-item").forEach((button) => {
  button.addEventListener("click", () => activateView(button.dataset.view));
});

qsa("[data-jump]").forEach((button) => {
  button.addEventListener("click", () => activateView(button.dataset.jump));
});

qs("#result-review-link").addEventListener("click", () => {
  if (!state.result) return;
  state.page = 1;
  state.selectedRecordId = state.result.id;
  recordsFilterForm.reset();
  activateView("records");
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
