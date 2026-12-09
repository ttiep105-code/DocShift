/**
 * DocShift — Frontend Logic
 * Quản lý chọn tệp, kéo thả, chuyển đổi qua FastAPI, tải xuống và lịch sử phiên.
 */

(() => {
  "use strict";

  const MAX_FILE_SIZE_MB = 50;
  const MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024;
  const MAX_FILES = 20;

  const MODE_CONFIG = {
    "pdf-to-word": {
      title: "Chuyển đổi PDF sang Word",
      subtitle:
        "Biến tệp PDF thành tài liệu Word (.docx) có thể chỉnh sửa dễ dàng, giữ nguyên bố cục, bảng biểu và hình ảnh.",
      dropTitle: "Kéo thả tệp PDF vào đây",
      dropHint: `hoặc nhấn để chọn tệp từ máy tính • Hỗ trợ .pdf (tối đa ${MAX_FILE_SIZE_MB} MB / tệp, chọn nhiều tệp cùng lúc)`,
      accept: ".pdf,application/pdf",
      allowedExts: [".pdf"],
      btnText: "Chuyển đổi sang Word",
      directionLabel: "PDF → Word",
    },
    "word-to-pdf": {
      title: "Chuyển đổi Word sang PDF",
      subtitle:
        "Xuất tài liệu Word (.docx, .doc) sang định dạng PDF sắc nét, dễ dàng chia sẻ và in ấn trên mọi thiết bị.",
      dropTitle: "Kéo thả tệp Word vào đây",
      dropHint: `hoặc nhấn để chọn tệp từ máy tính • Hỗ trợ .docx, .doc (tối đa ${MAX_FILE_SIZE_MB} MB / tệp, chọn nhiều tệp cùng lúc)`,
      accept:
        ".docx,.doc,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/msword",
      allowedExts: [".docx", ".doc"],
      btnText: "Chuyển đổi sang PDF",
      directionLabel: "Word → PDF",
    },
  };

  // State
  let currentMode = "pdf-to-word";
  let selectedFiles = [];
  let isConverting = false;
  let lastResultUrl = null;
  let sessionHistory = [];

  // DOM Elements
  const body = document.body;
  const htmlEl = document.documentElement;
  const themeToggleBtn = document.getElementById("themeToggleBtn");
  const engineStatusPill = document.getElementById("engineStatusPill");
  const engineStatusText = document.getElementById("engineStatusText");

  const heroTitle = document.getElementById("heroTitle");
  const heroSubtitle = document.getElementById("heroSubtitle");
  const modeTabs = document.querySelectorAll(".mode-tab");

  const fileInput = document.getElementById("fileInput");
  const dropzone = document.getElementById("dropzone");
  const dropzoneTitle = document.getElementById("dropzoneTitle");
  const dropzoneHint = document.getElementById("dropzoneHint");
  const browseBtn = document.getElementById("browseBtn");

  const fileQueueSection = document.getElementById("fileQueueSection");
  const fileCountBadge = document.getElementById("fileCountBadge");
  const fileList = document.getElementById("fileList");
  const addMoreBtn = document.getElementById("addMoreBtn");
  const clearAllBtn = document.getElementById("clearAllBtn");

  const progressWrap = document.getElementById("progressWrap");
  const progressLabel = document.getElementById("progressLabel");
  const progressPercent = document.getElementById("progressPercent");
  const progressBar = document.getElementById("progressBar");

  const convertBtn = document.getElementById("convertBtn");
  const convertSpinner = document.getElementById("convertSpinner");
  const convertBtnText = document.getElementById("convertBtnText");

  const resultBanner = document.getElementById("resultBanner");
  const resultTitle = document.getElementById("resultTitle");
  const resultMeta = document.getElementById("resultMeta");
  const redownloadBtn = document.getElementById("redownloadBtn");
  const convertAnotherBtn = document.getElementById("convertAnotherBtn");

  const historySection = document.getElementById("historySection");
  const historyList = document.getElementById("historyList");
  const clearHistoryBtn = document.getElementById("clearHistoryBtn");

  const toastContainer = document.getElementById("toastContainer");

  // Utilities
  function formatBytes(bytes) {
    if (bytes === 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(1024));
    return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
  }

  function getFileExt(name) {
    const idx = name.lastIndexOf(".");
    return idx >= 0 ? name.slice(idx).toLowerCase() : "";
  }

  function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 0.25s ease";
      setTimeout(() => toast.remove(), 260);
    }, 3800);
  }

  function parseFilenameFromDisposition(disposition, fallback) {
    if (!disposition) return fallback;
    const utf8Match = disposition.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
      try {
        return decodeURIComponent(utf8Match[1].trim());
      } catch {
        // fallback below
      }
    }
    const asciiMatch = disposition.match(/filename\s*=\s*"?([^";]+)"?/i);
    if (asciiMatch && asciiMatch[1]) {
      return asciiMatch[1].trim();
    }
    return fallback;
  }

  // Theme
  function initTheme() {
    const saved = localStorage.getItem("docshift-theme");
    const prefersDark =
      window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = saved || (prefersDark ? "dark" : "light");
    htmlEl.setAttribute("data-theme", theme);
  }

  themeToggleBtn.addEventListener("click", () => {
    const current = htmlEl.getAttribute("data-theme");
    const next = current === "dark" ? "light" : "dark";
    htmlEl.setAttribute("data-theme", next);
    localStorage.setItem("docshift-theme", next);
  });

  // Health Check
  async function checkServerHealth() {
    try {
      const res = await fetch("/api/health");
      if (!res.ok) throw new Error("Server error");
      const data = await res.json();
      const engines = data.engines || {};
      const w2p = (engines.word_to_pdf || [])[0] || "Chưa có";
      const p2w = (engines.pdf_to_word || [])[0] || "Chưa có";

      if (engines.ready) {
        engineStatusPill.classList.add("ready");
        engineStatusPill.classList.remove("error");
        engineStatusText.textContent = "Máy chủ sẵn sàng";
        engineStatusPill.title = `PDF→Word: ${p2w} | Word→PDF: ${w2p}`;
      } else {
        engineStatusPill.classList.add("error");
        engineStatusText.textContent = "Thiếu thư viện chuyển đổi";
      }
    } catch {
      engineStatusPill.classList.add("error");
      engineStatusText.textContent = "Chưa kết nối máy chủ";
    }
  }

  // Mode Switching
  function setMode(mode) {
    if (isConverting || mode === currentMode) return;
    currentMode = mode;
    body.setAttribute("data-mode", mode);

    const cfg = MODE_CONFIG[mode];
    heroTitle.textContent = cfg.title;
    heroSubtitle.textContent = cfg.subtitle;
    dropzoneTitle.textContent = cfg.dropTitle;
    dropzoneHint.textContent = cfg.dropHint;
    fileInput.accept = cfg.accept;
    convertBtnText.textContent = cfg.btnText;

    modeTabs.forEach((tab) => {
      const active = tab.dataset.mode === mode;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });

    // Clear queue and result banner when switching direction
    selectedFiles = [];
    resultBanner.classList.add("hidden");
    renderFileList();
  }

  modeTabs.forEach((tab) => {
    tab.addEventListener("click", () => setMode(tab.dataset.mode));
  });

  // File Selection
  function addFiles(fileListInput) {
    const cfg = MODE_CONFIG[currentMode];
    const incoming = Array.from(fileListInput || []);
    if (!incoming.length) return;

    let addedCount = 0;
    for (const file of incoming) {
      if (selectedFiles.length >= MAX_FILES) {
        showToast(`Chỉ hỗ trợ tối đa ${MAX_FILES} tệp trong một lần chuyển đổi.`, "warning");
        break;
      }

      const ext = getFileExt(file.name);
      if (!cfg.allowedExts.includes(ext)) {
        showToast(
          `Bỏ qua "${file.name}" vì không đúng định dạng (${cfg.allowedExts.join(", ")}).`,
          "warning"
        );
        continue;
      }

      if (file.size === 0) {
        showToast(`Tệp "${file.name}" bị rỗng.`, "warning");
        continue;
      }

      if (file.size > MAX_FILE_SIZE_BYTES) {
        showToast(
          `Tệp "${file.name}" vượt quá giới hạn ${MAX_FILE_SIZE_MB} MB.`,
          "warning"
        );
        continue;
      }

      const duplicate = selectedFiles.some(
        (f) => f.name === file.name && f.size === file.size && f.lastModified === file.lastModified
      );
      if (!duplicate) {
        selectedFiles.push(file);
        addedCount++;
      }
    }

    if (addedCount > 0) {
      resultBanner.classList.add("hidden");
      renderFileList();
    }
    fileInput.value = "";
  }

  function renderFileList() {
    fileList.innerHTML = "";
    fileCountBadge.textContent = String(selectedFiles.length);

    if (selectedFiles.length === 0) {
      fileQueueSection.classList.add("hidden");
      dropzone.classList.remove("hidden");
      return;
    }

    dropzone.classList.add("hidden");
    fileQueueSection.classList.remove("hidden");

    selectedFiles.forEach((file, index) => {
      const li = document.createElement("li");
      li.className = "file-item";

      const isPdf = getFileExt(file.name) === ".pdf";
      const chipLabel = isPdf ? "PDF" : "DOC";
      const chipClass = isPdf ? "pdf" : "word";

      li.innerHTML = `
        <div class="file-item-left">
          <div class="file-type-chip ${chipClass}">${chipLabel}</div>
          <div class="file-meta">
            <div class="file-name" title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</div>
            <div class="file-size">${formatBytes(file.size)}</div>
          </div>
        </div>
        <button type="button" class="remove-file-btn" data-index="${index}" aria-label="Xóa tệp" title="Xóa tệp">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="18" y1="6" x2="6" y2="18"></line>
            <line x1="6" y1="6" x2="18" y2="18"></line>
          </svg>
        </button>
      `;

      fileList.appendChild(li);
    });
  }

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  fileList.addEventListener("click", (e) => {
    const btn = e.target.closest(".remove-file-btn");
    if (!btn || isConverting) return;
    const idx = Number(btn.dataset.index);
    if (!Number.isNaN(idx)) {
      selectedFiles.splice(idx, 1);
      renderFileList();
    }
  });

  browseBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    fileInput.click();
  });

  dropzone.addEventListener("click", () => {
    if (!isConverting) fileInput.click();
  });

  dropzone.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && !isConverting) {
      e.preventDefault();
      fileInput.click();
    }
  });

  addMoreBtn.addEventListener("click", () => {
    if (!isConverting) fileInput.click();
  });

  clearAllBtn.addEventListener("click", () => {
    if (isConverting) return;
    selectedFiles = [];
    resultBanner.classList.add("hidden");
    renderFileList();
  });

  fileInput.addEventListener("change", (e) => {
    addFiles(e.target.files);
  });

  // Drag & Drop (entire dropzone + window prevention)
  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.add("drag-over");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.remove("drag-over");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    if (isConverting) return;
    if (e.dataTransfer && e.dataTransfer.files) {
      addFiles(e.dataTransfer.files);
    }
  });

  // Allow dropping onto the card even when queue is visible
  fileQueueSection.addEventListener("dragover", (e) => {
    e.preventDefault();
  });
  fileQueueSection.addEventListener("drop", (e) => {
    e.preventDefault();
    if (!isConverting && e.dataTransfer && e.dataTransfer.files) {
      addFiles(e.dataTransfer.files);
    }
  });

  // Conversion
  function setConvertingState(active) {
    isConverting = active;
    convertBtn.disabled = active;
    addMoreBtn.disabled = active;
    clearAllBtn.disabled = active;
    convertSpinner.classList.toggle("hidden", !active);

    if (active) {
      convertBtnText.textContent = "Đang chuyển đổi...";
      progressWrap.classList.remove("hidden");
      progressBar.classList.remove("indeterminate");
      progressBar.style.width = "0%";
      progressPercent.textContent = "0%";
      progressLabel.textContent = "Đang tải tệp lên...";
    } else {
      convertBtnText.textContent = MODE_CONFIG[currentMode].btnText;
      progressWrap.classList.add("hidden");
      progressBar.classList.remove("indeterminate");
    }
  }

  function triggerDownload(blobUrl, filename) {
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  convertBtn.addEventListener("click", () => {
    if (isConverting || selectedFiles.length === 0) return;

    setConvertingState(true);
    resultBanner.classList.add("hidden");

    const formData = new FormData();
    formData.append("mode", currentMode);
    selectedFiles.forEach((file) => formData.append("files", file));

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/convert", true);
    xhr.responseType = "blob";

    xhr.upload.addEventListener("progress", (e) => {
      if (e.lengthComputable) {
        const pct = Math.min(99, Math.round((e.loaded / e.total) * 100));
        progressBar.style.width = `${pct}%`;
        progressPercent.textContent = `${pct}%`;
        if (pct >= 99) {
          progressLabel.textContent = "Đang chuyển đổi tài liệu...";
          progressPercent.textContent = "Đang xử lý";
          progressBar.classList.add("indeterminate");
        }
      }
    });

    xhr.addEventListener("load", async () => {
      setConvertingState(false);

      if (xhr.status >= 200 && xhr.status < 300) {
        const blob = xhr.response;
        const disposition = xhr.getResponseHeader("Content-Disposition");
        const engine = xhr.getResponseHeader("X-Conversion-Engine") || "DocShift";
        const elapsed = xhr.getResponseHeader("X-Conversion-Time") || "";

        const defaultName =
          selectedFiles.length === 1
            ? selectedFiles[0].name.replace(/\.[^.]+$/, "") +
              (currentMode === "pdf-to-word" ? ".docx" : ".pdf")
            : "DocShift_converted.zip";

        const outputFilename = parseFilenameFromDisposition(disposition, defaultName);
        const blobUrl = URL.createObjectURL(blob);
        lastResultUrl = blobUrl;

        // Auto download
        triggerDownload(blobUrl, outputFilename);

        // Update result banner
        resultTitle.textContent =
          selectedFiles.length === 1
            ? `Đã chuyển đổi "${outputFilename}"`
            : `Đã chuyển đổi ${selectedFiles.length} tệp thành công!`;
        resultMeta.textContent = `Công cụ: ${engine}${elapsed ? ` • Thời gian: ${elapsed}s` : ""} • Dung lượng: ${formatBytes(blob.size)}`;
        redownloadBtn.href = blobUrl;
        redownloadBtn.download = outputFilename;
        resultBanner.classList.remove("hidden");

        // Add to session history
        addHistoryItem({
          filename: outputFilename,
          direction: MODE_CONFIG[currentMode].directionLabel,
          size: formatBytes(blob.size),
          engine,
          elapsed,
          time: new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" }),
          url: blobUrl,
        });

        showToast("Chuyển đổi hoàn tất! Tệp đang được tải xuống.", "success");
      } else {
        let errorMessage = `Lỗi máy chủ (${xhr.status}).`;
        try {
          const text = await xhr.response.text();
          const parsed = JSON.parse(text);
          if (parsed && parsed.detail) {
            errorMessage = parsed.detail;
          }
        } catch {
          // keep default message
        }
        showToast(errorMessage, "error");
      }
    });

    xhr.addEventListener("error", () => {
      setConvertingState(false);
      showToast("Không thể kết nối tới máy chủ. Hãy đảm bảo backend đang chạy.", "error");
    });

    xhr.send(formData);
  });

  convertAnotherBtn.addEventListener("click", () => {
    selectedFiles = [];
    resultBanner.classList.add("hidden");
    renderFileList();
  });

  // Session History
  function addHistoryItem(item) {
    sessionHistory.unshift(item);
    if (sessionHistory.length > 15) {
      const removed = sessionHistory.pop();
      if (removed && removed.url && removed.url !== lastResultUrl) {
        URL.revokeObjectURL(removed.url);
      }
    }
    renderHistory();
  }

  function renderHistory() {
    if (sessionHistory.length === 0) {
      historySection.classList.add("hidden");
      return;
    }

    historySection.classList.remove("hidden");
    historyList.innerHTML = "";

    sessionHistory.forEach((item) => {
      const li = document.createElement("li");
      li.className = "history-item";
      li.innerHTML = `
        <div class="history-main">
          <div class="history-name" title="${escapeHtml(item.filename)}">${escapeHtml(item.filename)}</div>
          <div class="history-sub">
            ${escapeHtml(item.direction)} • ${escapeHtml(item.size)} • ${escapeHtml(item.engine)}${item.elapsed ? ` • ${escapeHtml(item.elapsed)}s` : ""} • ${escapeHtml(item.time)}
          </div>
        </div>
        <a href="${item.url}" download="${escapeHtml(item.filename)}" class="btn btn-ghost btn-sm">
          Tải lại
        </a>
      `;
      historyList.appendChild(li);
    });
  }

  clearHistoryBtn.addEventListener("click", () => {
    sessionHistory.forEach((item) => {
      if (item.url && item.url !== lastResultUrl) {
        URL.revokeObjectURL(item.url);
      }
    });
    sessionHistory = [];
    renderHistory();
  });

  // Init
  initTheme();
  checkServerHealth();
})();
