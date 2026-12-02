const state = {
  roots: [],
  level1Id: null,
  level2Id: null,
  level3Id: null,
  logs: [],
  logFilter: "all",
  activeReviewEntryId: null,
};

const SOURCE_LABELS = {
  nl_search_api: "국립중앙도서관 소장자료 API",
  nl_saseo_api: "국립중앙도서관 사서추천도서 API",
  sample: "기본 큐레이션 데이터",
};

const el = {
  themeToggleBtn: document.getElementById("themeToggleBtn"),
  themeIcon: document.getElementById("themeIcon"),
  themeLabel: document.getElementById("themeLabel"),
  toggleSettingsBtn: document.getElementById("toggleSettingsBtn"),
  settingsPanel: document.getElementById("settingsPanel"),
  apiStatusBadge: document.getElementById("apiStatusBadge"),
  configForm: document.getElementById("configForm"),
  apiKeyInput: document.getElementById("apiKeyInput"),
  apiModeSelect: document.getElementById("apiModeSelect"),
  clearKeyBtn: document.getElementById("clearKeyBtn"),
  level1Buttons: document.getElementById("level1Buttons"),
  level2Block: document.getElementById("level2Block"),
  level2Buttons: document.getElementById("level2Buttons"),
  level3Block: document.getElementById("level3Block"),
  level3Buttons: document.getElementById("level3Buttons"),
  selectionSummaryText: document.getElementById("selectionSummaryText"),
  recommendBtn: document.getElementById("recommendBtn"),
  errorBanner: document.getElementById("errorBanner"),
  noticeBanner: document.getElementById("noticeBanner"),
  resultCard: document.getElementById("resultCard"),
  resultGenreBadge: document.getElementById("resultGenreBadge"),
  resultSourceBadge: document.getElementById("resultSourceBadge"),
  resultTitle: document.getElementById("resultTitle"),
  resultMeta: document.getElementById("resultMeta"),
  resultDesc: document.getElementById("resultDesc"),
  resultExtra: document.getElementById("resultExtra"),
  resultDetailLink: document.getElementById("resultDetailLink"),
  logCountBadge: document.getElementById("logCountBadge"),
  logList: document.getElementById("logList"),
};

function findNodeById(id, nodes = state.roots) {
  for (const node of nodes) {
    if (node.id === id) return node;
    if (node.children?.length) {
      const found = findNodeById(id, node.children);
      if (found) return found;
    }
  }
  return null;
}

function getEffectiveGenreId() {
  return state.level3Id || state.level2Id || state.level1Id;
}

function showError(msg) {
  if (!msg) {
    el.errorBanner.classList.add("hidden");
    el.errorBanner.textContent = "";
    return;
  }
  el.errorBanner.textContent = msg;
  el.errorBanner.classList.remove("hidden");
}

function showNotice(msg) {
  if (!msg) {
    el.noticeBanner.classList.add("hidden");
    el.noticeBanner.textContent = "";
    return;
  }
  el.noticeBanner.textContent = msg;
  el.noticeBanner.classList.remove("hidden");
}

function createChip(label, isActive, onClick, isAllOption = false) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `chip${isActive ? " active" : ""}${isAllOption ? " chip-all" : ""}`;
  btn.textContent = label;
  btn.addEventListener("click", onClick);
  return btn;
}

function renderGenreSelectors() {
  el.level1Buttons.innerHTML = "";
  for (const root of state.roots) {
    el.level1Buttons.appendChild(
      createChip(root.name, state.level1Id === root.id, () => {
        state.level1Id = root.id;
        state.level2Id = null;
        state.level3Id = null;
        renderGenreSelectors();
      })
    );
  }

  const l1Node = state.level1Id ? findNodeById(state.level1Id) : null;
  if (!l1Node) {
    el.level2Block.classList.add("hidden");
    el.level3Block.classList.add("hidden");
  } else {
    el.level2Block.classList.remove("hidden");
    el.level2Buttons.innerHTML = "";
    el.level2Buttons.appendChild(
      createChip(
        `${l1Node.name} 전체 랜덤`,
        state.level2Id === null,
        () => {
          state.level2Id = null;
          state.level3Id = null;
          renderGenreSelectors();
        },
        true
      )
    );
    for (const child of l1Node.children) {
      el.level2Buttons.appendChild(
        createChip(child.name, state.level2Id === child.id, () => {
          state.level2Id = child.id;
          state.level3Id = null;
          renderGenreSelectors();
        })
      );
    }

    const l2Node = state.level2Id ? findNodeById(state.level2Id) : null;
    if (l2Node && l2Node.children && l2Node.children.length > 0) {
      el.level3Block.classList.remove("hidden");
      el.level3Buttons.innerHTML = "";
      el.level3Buttons.appendChild(
        createChip(
          `${l2Node.name} 전체 랜덤`,
          state.level3Id === null,
          () => {
            state.level3Id = null;
            renderGenreSelectors();
          },
          true
        )
      );
      for (const leaf of l2Node.children) {
        el.level3Buttons.appendChild(
          createChip(leaf.name, state.level3Id === leaf.id, () => {
            state.level3Id = leaf.id;
            renderGenreSelectors();
          })
        );
      }
    } else {
      el.level3Block.classList.add("hidden");
    }
  }

  const effectiveId = getEffectiveGenreId();
  if (!effectiveId) {
    el.selectionSummaryText.textContent = "대분류(문학 또는 비문학)를 먼저 선택해 주세요.";
    el.recommendBtn.disabled = true;
  } else {
    const node = findNodeById(effectiveId);
    const pathText = node.path.join(" > ");
    el.selectionSummaryText.textContent = node.is_leaf
      ? `${pathText} 장르에서 랜덤 추천`
      : `${pathText} (하위 모든 장르 중 랜덤 추천)`;
    el.recommendBtn.disabled = false;
  }
}

function renderResult(data) {
  const { book, fallback_reason } = data;
  showError("");
  showNotice(fallback_reason || "");

  el.resultGenreBadge.textContent = (book.genre_path || []).join(" > ");
  el.resultSourceBadge.textContent = SOURCE_LABELS[book.source] || book.source;
  el.resultTitle.textContent = book.title;
  const yearText = book.publish_year ? ` · ${book.publish_year}` : "";
  el.resultMeta.textContent = `${book.author} · ${book.publisher}${yearText}`;
  el.resultDesc.textContent = book.description || "등록된 책 소개가 없습니다.";

  const extras = [];
  if (book.isbn) extras.push(`ISBN: ${book.isbn}`);
  if (book.class_no) extras.push(`분류번호(KDC): ${book.class_no}`);
  if (book.call_no) extras.push(`청구기호: ${book.call_no}`);
  el.resultExtra.textContent = extras.join("  |  ");

  if (book.detail_url) {
    el.resultDetailLink.href = book.detail_url;
    el.resultDetailLink.classList.remove("hidden");
  } else {
    el.resultDetailLink.classList.add("hidden");
  }

  el.resultCard.classList.remove("hidden");
}

function formatDate(iso) {
  if (!iso) return "";
  return iso.replace("T", " ").slice(0, 16);
}

function renderLogs() {
  const total = state.logs.length;
  const readCount = state.logs.filter((e) => e.is_read).length;
  el.logCountBadge.textContent = `총 ${total}권 (완독 ${readCount}권)`;

  const filtered = state.logs.filter((entry) => {
    if (state.logFilter === "unread") return !entry.is_read;
    if (state.logFilter === "read") return entry.is_read;
    return true;
  });

  el.logList.innerHTML = "";
  if (filtered.length === 0) {
    const p = document.createElement("p");
    p.className = "empty-state";
    p.textContent =
      total === 0
        ? "아직 추천받은 책이 없습니다. 왼쪽에서 조건을 골라 책을 추천받아 보세요."
        : "해당 상태의 도서가 없습니다.";
    el.logList.appendChild(p);
    return;
  }

  for (const entry of filtered) {
    const item = document.createElement("div");
    item.className = `log-item${entry.is_read ? " is-read" : ""}`;

    const head = document.createElement("div");
    head.className = "log-item-head";

    const info = document.createElement("div");
    const title = document.createElement("h3");
    title.className = "log-title";
    title.textContent = entry.title;

    const sub = document.createElement("p");
    sub.className = "log-sub";
    const matchedPath = (entry.matched_genre_path || []).join(" > ");
    const selectedPath = (entry.selected_genre_path || []).join(" > ");
    const conditionNote =
      selectedPath && selectedPath !== matchedPath
        ? `선택: ${selectedPath} → 추천: ${matchedPath}`
        : matchedPath;
    sub.textContent = `${entry.author} · ${conditionNote} · ${formatDate(entry.recommended_at)}`;

    info.appendChild(title);
    info.appendChild(sub);

    const statusBadge = document.createElement("span");
    statusBadge.className = `badge ${entry.is_read ? "badge-read" : ""}`;
    statusBadge.textContent = entry.is_read ? "완독 · 추천 제외" : "읽기 전";

    head.appendChild(info);
    head.appendChild(statusBadge);
    item.appendChild(head);

    if (entry.is_read) {
      const reviewBox = document.createElement("p");
      reviewBox.className = "log-review";
      const readAt = entry.read_at ? ` (${formatDate(entry.read_at)} 완독)` : "";
      reviewBox.textContent = entry.review
        ? `감상평: ${entry.review}${readAt}`
        : `완독 표시됨${readAt}`;
      item.appendChild(reviewBox);
    } else if (state.activeReviewEntryId === entry.id) {
      const form = document.createElement("form");
      form.className = "review-form";

      const input = document.createElement("input");
      input.type = "text";
      input.className = "review-input";
      input.placeholder = "짧은 감상평을 남기세요 (선택사항)";

      const saveBtn = document.createElement("button");
      saveBtn.type = "submit";
      saveBtn.className = "btn btn-primary btn-sm";
      saveBtn.textContent = "완독 저장";

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn btn-ghost btn-sm";
      cancelBtn.textContent = "취소";
      cancelBtn.addEventListener("click", () => {
        state.activeReviewEntryId = null;
        renderLogs();
      });

      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        await submitMarkAsRead(entry.id, input.value);
      });

      form.appendChild(input);
      form.appendChild(saveBtn);
      form.appendChild(cancelBtn);
      item.appendChild(form);
    } else {
      const actionWrap = document.createElement("div");
      actionWrap.style.marginTop = "10px";
      const markBtn = document.createElement("button");
      markBtn.type = "button";
      markBtn.className = "btn btn-secondary btn-sm";
      markBtn.textContent = "다 읽었어요 · 감상평 남기기";
      markBtn.addEventListener("click", () => {
        state.activeReviewEntryId = entry.id;
        renderLogs();
      });
      actionWrap.appendChild(markBtn);
      item.appendChild(actionWrap);
    }

    el.logList.appendChild(item);
  }
}

async function loadGenres() {
  const res = await fetch("/api/genres");
  const data = await res.json();
  state.roots = data.roots || [];
  renderGenreSelectors();
}

async function loadLogs() {
  const res = await fetch("/api/logs");
  const data = await res.json();
  state.logs = data.entries || [];
  renderLogs();
}

async function loadConfig() {
  const res = await fetch("/api/config");
  const data = await res.json();
  el.apiModeSelect.value = data.api_mode || "auto";
  if (data.has_api_key) {
    el.apiStatusBadge.textContent = `인증키 설정됨 (${data.masked_api_key})`;
    el.apiStatusBadge.className = "badge badge-accent";
  } else {
    el.apiStatusBadge.textContent = "API 키 미설정 (기본 샘플 모드)";
    el.apiStatusBadge.className = "badge";
  }
}

async function requestRecommendation() {
  const genreId = getEffectiveGenreId();
  if (!genreId) return;

  el.recommendBtn.disabled = true;
  el.recommendBtn.textContent = "추천 도서 찾는 중...";
  showError("");
  showNotice("");

  try {
    const res = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ genre_id: genreId }),
    });
    const data = await res.json();
    if (!res.ok) {
      showError(data.error || "도서 추천 중 오류가 발생했습니다.");
      return;
    }
    renderResult(data);
    await loadLogs();
  } catch (err) {
    showError("서버와 통신하지 못했습니다.");
  } finally {
    el.recommendBtn.disabled = false;
    el.recommendBtn.textContent = "랜덤 책 추천받기";
  }
}

async function submitMarkAsRead(entryId, review) {
  const res = await fetch(`/api/logs/${entryId}/read`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ review }),
  });
  if (res.ok) {
    state.activeReviewEntryId = null;
    await loadLogs();
  }
}

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("theme", next);
  if (el.themeIcon && el.themeLabel) {
    el.themeIcon.textContent = next === "dark" ? "☀️" : "🌙";
    el.themeLabel.textContent = next === "dark" ? "라이트 모드" : "다크 모드";
  }
}

function initTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(current);
}

el.themeToggleBtn.addEventListener("click", () => {
  const current = document.documentElement.getAttribute("data-theme");
  applyTheme(current === "dark" ? "light" : "dark");
});

el.toggleSettingsBtn.addEventListener("click", () => {
  el.settingsPanel.classList.toggle("hidden");
});

el.configForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      nl_api_key: el.apiKeyInput.value,
      api_mode: el.apiModeSelect.value,
      keep_existing_key: true,
    }),
  });
  if (res.ok) {
    el.apiKeyInput.value = "";
    await loadConfig();
    showNotice("API 설정이 저장되었습니다.");
  }
});

el.clearKeyBtn.addEventListener("click", async () => {
  const res = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      nl_api_key: "",
      api_mode: el.apiModeSelect.value,
      keep_existing_key: false,
    }),
  });
  if (res.ok) {
    el.apiKeyInput.value = "";
    await loadConfig();
    showNotice("저장된 API 키를 삭제했습니다.");
  }
});

el.recommendBtn.addEventListener("click", requestRecommendation);

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.logFilter = btn.dataset.filter;
    renderLogs();
  });
});

initTheme();
Promise.all([loadGenres(), loadLogs(), loadConfig()]);
