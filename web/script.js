// ============ DOM ============
const form = document.getElementById("review-form");
const submitBtn = document.getElementById("submit-btn");

const formView = document.getElementById("form-view");
const statusView = document.getElementById("status-view");
const reportView = document.getElementById("report-view");
const errorView = document.getElementById("error-view");

const statusStep = document.getElementById("status-step");
const statusTitle = document.getElementById("status-title");
const stepsList = document.getElementById("steps-list");

const reportScore = document.getElementById("report-score");
const reportStatus = document.getElementById("report-status");
const reportFiles = document.getElementById("report-files");
const heroProject = document.getElementById("hero-project");
const reportContent = document.getElementById("report-content");
const categoryGrid = document.getElementById("category-grid");
const ringFill = document.getElementById("ring-fill");

const downloadMd = document.getElementById("download-md");
const downloadJson = document.getElementById("download-json");
const downloadPdf = document.getElementById("download-pdf");
const downloadCard = document.getElementById("download-card");
const downloadComparisonPdf = document.getElementById("download-comparison-pdf");

const cardPreview = document.getElementById("card-preview");
const cardImg = document.getElementById("card-img");

const newReviewBtn = document.getElementById("new-review-btn");
const retryBtn = document.getElementById("retry-btn");
const errorMessage = document.getElementById("error-message");

const generateFixesBtn = document.getElementById("generate-fixes-btn");
const fixPanel = document.getElementById("fix-pack-panel");
const fixTitle = document.getElementById("fix-pack-title");
const fixStep = document.getElementById("fix-pack-step");
const fixSummary = document.getElementById("fix-pack-summary");
const fixFiles = document.getElementById("fix-pack-files");
const downloadFixes = document.getElementById("download-fixes");

const compareBtn = document.getElementById("compare-btn");
const compareFileInput = document.getElementById("compare-file-input");
const comparePanel = document.getElementById("compare-panel");
const compareTitle = document.getElementById("compare-title");
const compareStep = document.getElementById("compare-step");
const compareSummaryBox = document.getElementById("compare-summary-box");
const compareDelta = document.getElementById("compare-delta");
const compareResolved = document.getElementById("compare-resolved");
const comparePersisting = document.getElementById("compare-persisting");
const compareNew = document.getElementById("compare-new");
const comparisonContent = document.getElementById("comparison-content");
const downloadComparison = document.getElementById("download-comparison");

const recentSection = document.getElementById("recent-section");
const recentList = document.getElementById("recent-list");

const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("project");
const dropzoneFilename = document.getElementById("dropzone-filename");

let currentJobId = null;

// ============ CONSTANTS ============
const STEP_ORDER = ["extracting", "scanning", "bundling", "calling claude", "writing report"];
const STEP_TITLES = {
  queued: "Queued...",
  extracting: "Extracting upload...",
  scanning: "Scanning project files...",
  bundling: "Building review bundle...",
  "calling claude": "Claude is reviewing your SaaS...",
  "dispatching specialists": "Dispatching 5 specialist agents...",
  synthesizing: "Synthesizing specialist findings...",
  "writing report": "Writing report...",
  done: "Done!",
  error: "Review failed",
};

const CATEGORY_LABELS = {
  authentication: "Authentication",
  tenant_isolation: "Tenant Isolation",
  database_performance: "Database Perf.",
  security: "Security",
  api_architecture: "API Architecture",
  logging_monitoring: "Logging & Monitoring",
  billing: "Billing",
  deployment: "Deployment",
};

const CATEGORY_WEIGHTS = {
  authentication: 15,
  tenant_isolation: 20,
  database_performance: 15,
  security: 20,
  api_architecture: 10,
  logging_monitoring: 10,
  billing: 5,
  deployment: 5,
};

const RING_CIRCUMFERENCE = 553; // 2π × 88 (matches the SVG r=88)

// ============ HELPERS ============
function show(view) {
  for (const v of [formView, statusView, reportView, errorView]) {
    v.hidden = (v !== view);
  }
}

function titleForStep(step) {
  if (STEP_TITLES[step]) return STEP_TITLES[step];
  if (step && step.startsWith("specialists ")) return "Specialist agents reviewing in parallel...";
  return step;
}

function scoreColor(score) {
  if (score >= 90) return "#3fb950";
  if (score >= 75) return "#95c540";
  if (score >= 60) return "#d29922";
  if (score >= 40) return "#f7a263";
  return "#f85149";
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function animateCount(el, target, duration = 1100) {
  const start = performance.now();
  function tick(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3); // ease-out cubic
    el.textContent = Math.round(target * eased);
    if (t < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

function updateStepIndicator(currentStep) {
  if (!stepsList) return;
  const idx = STEP_ORDER.indexOf(currentStep);
  for (const li of stepsList.children) {
    const step = li.dataset.step;
    li.classList.remove("done", "active");
    const stepIdx = STEP_ORDER.indexOf(step);
    if (idx === -1) continue;
    if (stepIdx < idx) li.classList.add("done");
    else if (stepIdx === idx) li.classList.add("active");
  }
  if (currentStep === "done") {
    for (const li of stepsList.children) {
      li.classList.remove("active");
      li.classList.add("done");
    }
  }
}

// ============ DROPZONE ============
fileInput.addEventListener("change", () => {
  if (fileInput.files && fileInput.files[0]) {
    dropzoneFilename.textContent = fileInput.files[0].name;
    dropzoneFilename.hidden = false;
  }
});

["dragenter", "dragover"].forEach((evt) => {
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    e.stopPropagation();
    dropzone.classList.add("is-dragover");
  });
});

["dragleave", "drop"].forEach((evt) => {
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    e.stopPropagation();
    dropzone.classList.remove("is-dragover");
  });
});

dropzone.addEventListener("drop", (e) => {
  const dt = e.dataTransfer;
  if (dt && dt.files && dt.files[0]) {
    fileInput.files = dt.files;
    dropzoneFilename.textContent = dt.files[0].name;
    dropzoneFilename.hidden = false;
  }
});

function resetForm() {
  form.reset();
  dropzoneFilename.hidden = true;
  submitBtn.disabled = false;
  submitBtn.querySelector(".btn-primary-label").textContent = "Roast my SaaS";
  show(formView);
}

// ============ SUBMIT ============
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  submitBtn.disabled = true;
  submitBtn.querySelector(".btn-primary-label").textContent = "Uploading...";

  const formData = new FormData(form);

  try {
    const res = await fetch("/api/reviews", { method: "POST", body: formData });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    const { job_id } = await res.json();
    show(statusView);
    updateStepIndicator("");
    pollJob(job_id);
  } catch (err) {
    showError(err.message);
  } finally {
    submitBtn.disabled = false;
    submitBtn.querySelector(".btn-primary-label").textContent = "Roast my SaaS";
  }
});

async function pollJob(jobId) {
  let lastStep = "";
  while (true) {
    let job;
    try {
      const res = await fetch(`/api/reviews/${jobId}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      job = await res.json();
    } catch (err) {
      showError(err.message);
      return;
    }

    if (job.step !== lastStep) {
      lastStep = job.step;
      statusStep.textContent = job.step;
      statusTitle.textContent = titleForStep(job.step);
      updateStepIndicator(job.step);
    }

    if (job.status === "done") {
      await renderReport(jobId, job);
      return;
    }
    if (job.status === "error") {
      showError(job.error || "Unknown error");
      return;
    }

    await new Promise((r) => setTimeout(r, 2000));
  }
}

// ============ REPORT ============
async function renderReport(jobId, job) {
  currentJobId = jobId;
  heroProject.textContent = job.project_name || "—";
  reportStatus.textContent = job.launch_status || "—";
  reportFiles.textContent = job.files_included;

  // Score ring + animated count
  const score = job.score || 0;
  const color = scoreColor(score);
  reportScore.style.color = color;
  ringFill.style.stroke = color;
  // Stroke offset: full circumference at 0, no offset at 100
  ringFill.style.strokeDashoffset = RING_CIRCUMFERENCE * (1 - score / 100);
  animateCount(reportScore, score);

  // Status pill color
  reportStatus.style.background = color + "22";
  reportStatus.style.color = color;

  // Download links
  downloadMd.href = `/api/reviews/${jobId}/download`;
  downloadJson.href = `/api/reviews/${jobId}/report.json`;
  downloadPdf.href = `/api/reviews/${jobId}/report.pdf`;
  downloadCard.href = `/api/reviews/${jobId}/card.png`;

  // Reset fix pack panel
  fixPanel.hidden = true;
  fixFiles.hidden = true;
  fixFiles.innerHTML = "";
  fixSummary.hidden = true;
  downloadFixes.hidden = true;
  generateFixesBtn.disabled = false;
  generateFixesBtn.textContent = "⚡ Generate fix pack";

  // Reset compare panel
  comparePanel.hidden = true;
  compareSummaryBox.hidden = true;
  comparisonContent.hidden = true;
  compareBtn.disabled = false;
  compareBtn.textContent = "📊 Compare to previous…";

  // Inline score card preview
  cardImg.src = `/api/reviews/${jobId}/card.png?t=${Date.now()}`;
  cardPreview.hidden = false;

  // Category breakdown
  categoryGrid.innerHTML = "";
  try {
    const reportRes = await fetch(`/api/reviews/${jobId}/report.json`);
    const report = await reportRes.json();
    const scores = report.category_scores || {};
    for (const [key, value] of Object.entries(scores)) {
      const weight = CATEGORY_WEIGHTS[key] || 10;
      const pct = (value / weight) * 100;
      const catColor = scoreColor((value / weight) * 100);
      const card = document.createElement("div");
      card.className = "cat-card";
      card.innerHTML = `
        <div class="cat-head">
          <div class="cat-name">${CATEGORY_LABELS[key] || key}</div>
          <div class="cat-score">${value}<span style="color:var(--text-dim)">/${weight}</span></div>
        </div>
        <div class="cat-bar">
          <div class="cat-fill" style="width: 0%; background: ${catColor}"></div>
        </div>
      `;
      categoryGrid.appendChild(card);
      // Trigger animation
      requestAnimationFrame(() => {
        card.querySelector(".cat-fill").style.width = `${pct}%`;
      });
    }
  } catch (err) { /* leave grid empty */ }

  try {
    const md = await fetch(`/api/reviews/${jobId}/report.md`).then((r) => r.text());
    reportContent.innerHTML = marked.parse(md);
  } catch (err) {
    reportContent.textContent = "(Failed to load markdown report)";
  }

  show(reportView);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

// ============ FIX PACK ============
generateFixesBtn.addEventListener("click", async () => {
  if (!currentJobId) return;
  generateFixesBtn.disabled = true;
  generateFixesBtn.textContent = "Generating...";
  fixPanel.hidden = false;
  fixTitle.textContent = "Generating fix pack...";
  fixStep.textContent = "starting";
  fixFiles.hidden = true;
  fixSummary.hidden = true;
  downloadFixes.hidden = true;
  fixPanel.scrollIntoView({ behavior: "smooth", block: "center" });

  try {
    const res = await fetch(`/api/reviews/${currentJobId}/fixes`, { method: "POST" });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    await pollFixJob(currentJobId);
  } catch (err) {
    fixTitle.textContent = "Fix generation failed";
    fixStep.textContent = err.message;
    generateFixesBtn.disabled = false;
    generateFixesBtn.textContent = "⚡ Try again";
  }
});

async function pollFixJob(jobId) {
  while (true) {
    const res = await fetch(`/api/reviews/${jobId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const job = await res.json();

    fixStep.textContent = job.fix_step || job.fix_status;

    if (job.fix_status === "done") {
      fixTitle.textContent = `Fix pack ready — ${job.fix_count} files`;
      if (job.fix_summary) {
        fixSummary.textContent = job.fix_summary;
        fixSummary.hidden = false;
      }
      fixFiles.innerHTML = (job.fix_files || []).map((f) => `<li>${escapeHtml(f)}</li>`).join("");
      fixFiles.hidden = false;
      downloadFixes.href = `/api/reviews/${jobId}/fixes/download`;
      downloadFixes.hidden = false;
      generateFixesBtn.disabled = false;
      generateFixesBtn.textContent = "⚡ Regenerate";
      return;
    }
    if (job.fix_status === "error") {
      fixTitle.textContent = "Fix generation failed";
      fixStep.textContent = job.fix_error || "unknown error";
      generateFixesBtn.disabled = false;
      generateFixesBtn.textContent = "⚡ Try again";
      return;
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
}

// ============ COMPARE ============
compareBtn.addEventListener("click", () => {
  if (!currentJobId) return;
  compareFileInput.value = "";
  compareFileInput.click();
});

compareFileInput.addEventListener("change", async () => {
  const file = compareFileInput.files && compareFileInput.files[0];
  if (!file || !currentJobId) return;

  compareBtn.disabled = true;
  compareBtn.textContent = "Comparing...";
  comparePanel.hidden = false;
  compareTitle.textContent = "Comparing reports...";
  compareStep.textContent = "uploading";
  compareSummaryBox.hidden = true;
  comparisonContent.hidden = true;
  comparePanel.scrollIntoView({ behavior: "smooth", block: "center" });

  const formData = new FormData();
  formData.append("previous", file);

  try {
    const res = await fetch(`/api/reviews/${currentJobId}/compare`, { method: "POST", body: formData });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    await pollCompareJob(currentJobId);
  } catch (err) {
    compareTitle.textContent = "Comparison failed";
    compareStep.textContent = err.message;
    compareBtn.disabled = false;
    compareBtn.textContent = "📊 Try again";
  }
});

async function pollCompareJob(jobId) {
  while (true) {
    const res = await fetch(`/api/reviews/${jobId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const job = await res.json();

    compareStep.textContent = job.compare_step || job.compare_status;

    if (job.compare_status === "done") {
      const s = job.compare_summary || {};
      const sign = s.delta > 0 ? "+" : "";
      compareTitle.textContent = "Comparison ready";
      compareDelta.textContent = `${s.previous_score} → ${s.current_score} (${sign}${s.delta})`;
      compareDelta.style.color = scoreColor(s.current_score);
      compareResolved.textContent = s.resolved;
      comparePersisting.textContent = s.persisting;
      compareNew.textContent = s.new;
      compareSummaryBox.hidden = false;
      downloadComparison.href = `/api/reviews/${jobId}/comparison.md`;
      downloadComparisonPdf.href = `/api/reviews/${jobId}/comparison.pdf`;
      try {
        const md = await fetch(`/api/reviews/${jobId}/comparison.md`).then((r) => r.text());
        comparisonContent.innerHTML = marked.parse(md);
        comparisonContent.hidden = false;
      } catch (e) { /* leave hidden */ }
      compareBtn.disabled = false;
      compareBtn.textContent = "📊 Compare to another…";
      return;
    }
    if (job.compare_status === "error") {
      compareTitle.textContent = "Comparison failed";
      compareStep.textContent = job.compare_error || "unknown error";
      compareBtn.disabled = false;
      compareBtn.textContent = "📊 Try again";
      return;
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
}

// ============ ERROR ============
function showError(message) {
  errorMessage.textContent = message;
  show(errorView);
}

newReviewBtn.addEventListener("click", () => {
  resetForm();
  loadRecentReviews();
});

retryBtn.addEventListener("click", () => {
  resetForm();
  loadRecentReviews();
});

// ============ RECENT ============
async function loadRecentReviews() {
  try {
    const res = await fetch("/api/reviews");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    renderRecentReviews(data.jobs || []);
  } catch (err) {
    recentSection.hidden = true;
  }
}

function renderRecentReviews(jobs) {
  if (!jobs.length) {
    recentSection.hidden = true;
    return;
  }
  recentSection.hidden = false;
  recentList.innerHTML = "";
  for (const job of jobs.slice(0, 10)) {
    const li = document.createElement("li");

    const name = document.createElement("div");
    name.className = "row-name";
    name.textContent = job.project_name || "(unnamed)";

    const mode = document.createElement("div");
    mode.className = "row-mode";
    mode.textContent = job.multi_agent ? `${job.mode}·multi` : job.mode;

    const score = document.createElement("div");
    score.className = "row-score";
    if (job.status === "done" && job.score != null) {
      score.textContent = `${job.score}/100`;
      score.style.color = scoreColor(job.score);
    } else if (job.status === "error") {
      score.textContent = "error";
      score.classList.add("row-status-error");
    } else {
      score.textContent = job.status;
      score.style.color = "var(--text-dim)";
    }

    const time = document.createElement("div");
    time.className = "row-time";
    time.textContent = formatRelative(job.created_at);

    li.appendChild(name);
    li.appendChild(mode);
    li.appendChild(score);
    li.appendChild(time);
    li.addEventListener("click", () => openJob(job.id));
    recentList.appendChild(li);
  }
}

function formatRelative(iso) {
  if (!iso) return "";
  const then = new Date(iso);
  const diffSec = Math.floor((Date.now() - then.getTime()) / 1000);
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return then.toISOString().slice(0, 10);
}

async function openJob(jobId) {
  try {
    const res = await fetch(`/api/reviews/${jobId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const job = await res.json();
    if (job.status === "done") {
      await renderReport(jobId, job);
    } else if (job.status === "error") {
      showError(job.error || "Unknown error");
    } else {
      show(statusView);
      statusTitle.textContent = titleForStep(job.step);
      statusStep.textContent = job.step;
      updateStepIndicator(job.step);
      pollJob(jobId);
    }
  } catch (err) {
    showError(err.message);
  }
}

// Initial load
loadRecentReviews();
