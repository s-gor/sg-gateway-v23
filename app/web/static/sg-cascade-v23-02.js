(() => {
  const importForm = document.querySelector("[data-config-import-form]");
  if (importForm instanceof HTMLFormElement) {
    const fileInput = importForm.querySelector(".cs-file-input");
    const preview = importForm.querySelector("[data-config-preview]");
    const title = importForm.querySelector("[data-config-preview-title]");
    const subtitle = importForm.querySelector("[data-config-preview-subtitle]");
    const meta = importForm.querySelector("[data-config-preview-meta]");
    const nameOut = importForm.querySelector("[data-config-preview-name]");
    const hostOut = importForm.querySelector("[data-config-preview-host]");
    const channelsOut = importForm.querySelector("[data-config-preview-channels]");
    const familyOut = importForm.querySelector("[data-config-preview-family]");
    const nameInput = importForm.querySelector("[data-config-name-input]");

    const firstValue = (source, paths) => {
      for (const path of paths) {
        let value = source;
        for (const part of path.split(".")) value = value && typeof value === "object" ? value[part] : undefined;
        if (typeof value === "string" && value.trim()) return value.trim();
      }
      return "";
    };

    const setPreview = (file, data) => {
      if (!(preview instanceof HTMLElement)) return;
      preview.classList.add("is-selected");
      if (title) title.textContent = "Config выбран";
      if (subtitle) subtitle.textContent = file.name;
      const name = firstValue(data, ["exit_name", "name", "gateway_b.name", "gateway.name", "server.name", "metadata.name"]) || "Gateway B";
      const host = firstValue(data, ["exit_address", "public_host", "host", "gateway_b.host", "gateway.host", "server.host", "endpoint.host", "metadata.host"]) || "—";
      const rawChannels = data && typeof data === "object" ? (data.channels ?? data.gateway_b?.channels ?? data.cascade?.channels) : null;
      const channelCount = Array.isArray(rawChannels) ? rawChannels.length : (rawChannels && typeof rawChannels === "object" ? Object.keys(rawChannels).length : 0);
      const ipv4 = Boolean(data?.ipv4 || data?.ipv4_ready || data?.gateway_b?.ipv4 || data?.families?.ipv4);
      const ipv6 = Boolean(data?.ipv6 || data?.ipv6_ready || data?.gateway_b?.ipv6 || data?.families?.ipv6);
      const family = ipv4 && ipv6 ? "IPv4 + IPv6" : (ipv6 ? "IPv6" : "IPv4");

      if (nameOut) nameOut.textContent = name;
      if (hostOut) hostOut.textContent = host;
      if (channelsOut) channelsOut.textContent = `${channelCount} в файле · не проверены`;
      if (familyOut) familyOut.textContent = family;
      if (nameInput instanceof HTMLInputElement) nameInput.value = name;
    };

    if (fileInput instanceof HTMLInputElement) {
      fileInput.addEventListener("change", () => {
        const file = fileInput.files?.[0];
        if (!file) return;
        file.text().then(text => {
          let data = {};
          try { data = JSON.parse(text); } catch (_) {}
          setPreview(file, data);
        }).catch(() => setPreview(file, {}));
      });
    }
  }

  const list = document.querySelector("[data-cascade-priority-list]");
  const input = document.querySelector("[data-cascade-priority-input]");
  if (!(list instanceof HTMLElement) || !(input instanceof HTMLInputElement)) return;

  const items = () => Array.from(list.querySelectorAll("[data-priority-channel]"));

  const sync = () => {
    const rows = items();
    rows.forEach((row, index) => {
      const rank = row.querySelector(".cs-priority-rank");
      if (rank) rank.textContent = String(index + 1);
    });
    input.value = rows.map(row => row.dataset.priorityChannel || "").filter(Boolean).join(", ");
  };

  const move = (row, direction) => {
    if (!(row instanceof HTMLElement)) return;
    if (direction === "up" && row.previousElementSibling) {
      list.insertBefore(row, row.previousElementSibling);
    } else if (direction === "down" && row.nextElementSibling) {
      list.insertBefore(row.nextElementSibling, row);
    }
    sync();
  };

  list.addEventListener("click", event => {
    const button = event.target instanceof Element ? event.target.closest("[data-priority-move]") : null;
    if (!(button instanceof HTMLButtonElement)) return;
    const row = button.closest("[data-priority-channel]");
    move(row, button.dataset.priorityMove || "");
  });

  let dragged = null;
  list.addEventListener("dragstart", event => {
    const row = event.target instanceof Element ? event.target.closest("[data-priority-channel]") : null;
    if (!(row instanceof HTMLElement)) return;
    dragged = row;
    row.classList.add("dragging");
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", row.dataset.priorityChannel || "");
    }
  });

  list.addEventListener("dragover", event => {
    if (!(dragged instanceof HTMLElement)) return;
    event.preventDefault();
    const target = event.target instanceof Element ? event.target.closest("[data-priority-channel]") : null;
    if (!(target instanceof HTMLElement) || target === dragged) return;
    const rect = target.getBoundingClientRect();
    const after = event.clientY > rect.top + rect.height / 2;
    list.insertBefore(dragged, after ? target.nextElementSibling : target);
  });

  list.addEventListener("dragend", () => {
    if (dragged instanceof HTMLElement) dragged.classList.remove("dragging");
    dragged = null;
    sync();
  });

  sync();
})();


(() => {
  const form = document.querySelector("[data-cascade-select-form]");
  if (!form) return;

  const inputs = () => Array.from(form.querySelectorAll("[data-cascade-select-input]"));
  const cards = () => Array.from(form.querySelectorAll("[data-cascade-select-card]"));
  const counter = document.querySelector("[data-cascade-select-count]");
  const summary = form.querySelector("[data-cascade-selected-summary]");
  const submit = form.querySelector("[data-cascade-select-submit]");
  const orderInput = form.querySelector("[data-cascade-selection-order]");
  let selectionOrder = (form.dataset.selectionOrder || "").split(",").map(x => x.trim()).filter(Boolean);

  const names = {
    reality_tcp: "Reality TCP",
    xhttp_reality: "XHTTP Reality",
    awg31: "AmneziaWG 3.1",
    mieru: "Mieru",
    xhttp_tls: "XHTTP TLS",
    hysteria2: "Hysteria 2",
    anytls: "AnyTLS",
    tuic: "TUIC",
    naiveproxy: "NaiveProxy",
    sgnet: "SG-Net"
  };

  const refresh = () => {
    const checked = inputs().filter(input => input.checked);
    const checkedIds = checked.map(input => input.value);
    selectionOrder = selectionOrder.filter(id => checkedIds.includes(id));
    checkedIds.forEach(id => {
      if (!selectionOrder.includes(id)) selectionOrder.push(id);
    });
    const selectedIds = selectionOrder.slice();

    inputs().forEach(input => {
      input.disabled = input.dataset.permanentDisabled === "1" || (!input.checked && checked.length >= 4);
    });

    cards().forEach(card => {
      const input = card.querySelector("[data-cascade-select-input]");
      if (!input) return;
      card.classList.toggle("is-selected", input.checked);
      card.classList.toggle("is-cap-blocked", !input.checked && checked.length >= 4 && !card.classList.contains("is-locked") && !card.classList.contains("is-reserved"));
      const state = card.querySelector(".cs-select10-state");
      if (!state) return;
      if (input.checked) {
        const rank = selectedIds.indexOf(input.value) + 1;
        state.innerHTML = "<b data-selected-rank>" + rank + "</b>";
      } else if (card.classList.contains("is-reserved")) {
        state.textContent = "РЕЗЕРВ";
      } else if (card.classList.contains("is-locked")) {
        state.textContent = card.dataset.lockLabel || "НЕДОСТУПЕН";
      } else if (checked.length >= 4) {
        state.textContent = "ЛИМИТ 4";
      } else {
        state.textContent = "ДОСТУПЕН";
      }
    });

    if (counter) counter.textContent = "Выбрано " + checked.length + "/4";
    if (summary) summary.textContent = checked.length ? selectedIds.map(id => names[id] || id).join(" · ") : "—";
    if (orderInput) orderInput.value = selectedIds.join(",");
    if (submit) submit.disabled = checked.length !== 4;
  };

  inputs().forEach(input => {
    if (input.disabled) {
      input.dataset.permanentDisabled = "1";
    }
    input.addEventListener("change", () => {
      if (input.checked) {
        selectionOrder = selectionOrder.filter(id => id !== input.value);
        selectionOrder.push(input.value);
      } else {
        selectionOrder = selectionOrder.filter(id => id !== input.value);
      }
      refresh();
    });
  });
  refresh();
})();


(() => {
  const form = document.querySelector("[data-cascade-unified-form]");
  if (!(form instanceof HTMLFormElement)) return;

  const selectedList = form.querySelector("[data-cascade-selected-list]");
  const availableList = form.querySelector("[data-cascade-available-list]");
  const selectedZone = form.querySelector("[data-cascade-selected-zone]");
  const availableZone = form.querySelector("[data-cascade-available-zone]");
  if (!(selectedList instanceof HTMLElement) || !(availableList instanceof HTMLElement)) return;

  const cards = () => Array.from(form.querySelectorAll("[data-cascade-unified-card]"));
  const inputs = () => Array.from(form.querySelectorAll("[data-cascade-unified-input]"));
  const orderInput = form.querySelector("[data-cascade-unified-order]");
  const priorityInput = form.querySelector("[data-cascade-unified-priority]");
  const counter = document.querySelector("[data-cascade-unified-count]");
  const selectedZoneCount = form.querySelector("[data-cascade-selected-zone-count]");
  const submit = form.querySelector("[data-cascade-unified-submit]");
  const manualWrap = document.querySelector("[data-cascade-manual-wrap]");
  const manualSelect = document.querySelector("[data-cascade-manual-select]");
  const modeInputs = Array.from(document.querySelectorAll('input[form="cascade-mode"][name="mode"]'));

  let selectionOrder = (form.dataset.selectionOrder || "")
    .split(",")
    .map(value => value.trim())
    .filter(Boolean);
  let draggingId = "";
  let suppressClickUntil = 0;

  const inputById = id => inputs().find(input => input.value === id);
  const cardById = id => cards().find(card => card.dataset.channelId === id);
  const titleById = id => cardById(id)?.dataset.channelTitle || id;
  const isSelectable = card => card instanceof HTMLElement && card.dataset.available === "1";

  const syncManual = () => {
    if (!(manualSelect instanceof HTMLSelectElement)) return;
    const current = manualSelect.value;
    manualSelect.innerHTML = '<option value="">—</option>';
    selectionOrder.forEach(id => {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = titleById(id);
      option.selected = id === current;
      manualSelect.appendChild(option);
    });
    if (current && !selectionOrder.includes(current)) manualSelect.value = "";
  };

  const syncMode = () => {
    const selectedMode = modeInputs.find(input => input.checked)?.value || "auto";
    modeInputs.forEach(input => input.closest("label")?.classList.toggle("is-active", input.checked));
    if (manualWrap instanceof HTMLElement) {
      manualWrap.classList.toggle("is-visible", selectedMode === "manual");
    }
  };

  const render = () => {
    const known = new Set(cards().map(card => card.dataset.channelId || ""));
    selectionOrder = selectionOrder.filter(id => known.has(id)).slice(0, 4);

    inputs().forEach(input => {
      const selected = selectionOrder.includes(input.value);
      input.checked = selected;
    });

    selectionOrder.forEach((id, index) => {
      const card = cardById(id);
      if (!(card instanceof HTMLElement)) return;
      card.classList.add("is-selected");
      card.classList.remove("is-drag-over");
      const rank = card.querySelector("[data-cascade-rank]");
      if (rank) rank.textContent = String(index + 1);
      selectedList.appendChild(card);
    });

    cards()
      .filter(card => !selectionOrder.includes(card.dataset.channelId || ""))
      .sort((a, b) => Number(a.dataset.catalogIndex || 0) - Number(b.dataset.catalogIndex || 0))
      .forEach(card => {
        card.classList.remove("is-selected", "is-drag-over");
        const rank = card.querySelector("[data-cascade-rank]");
        if (rank) rank.textContent = String(Number(card.dataset.catalogIndex || 0) + 1).padStart(2, "0");
        availableList.appendChild(card);
      });

    const count = selectionOrder.length;
    if (counter) counter.innerHTML = "Выбрано <b>" + count + "/4</b>";
    if (selectedZoneCount) selectedZoneCount.textContent = count + "/4";
    if (orderInput instanceof HTMLInputElement) orderInput.value = selectionOrder.join(",");
    if (priorityInput instanceof HTMLInputElement) priorityInput.value = selectionOrder.join(",");
    if (submit instanceof HTMLButtonElement) submit.disabled = count !== 4;

    syncManual();
    syncMode();
  };

  const selectedDropIndex = event => {
    const targetCard = event.target instanceof Element ? event.target.closest("[data-cascade-unified-card]") : null;
    if (targetCard instanceof HTMLElement && selectedList.contains(targetCard)) {
      const id = targetCard.dataset.channelId || "";
      const index = selectionOrder.indexOf(id);
      if (index >= 0) {
        const rect = targetCard.getBoundingClientRect();
        return event.clientY > rect.top + rect.height / 2 ? index + 1 : index;
      }
    }
    return selectionOrder.length;
  };

  const moveToSelected = (id, index) => {
    const card = cardById(id);
    if (!isSelectable(card)) return;
    const existing = selectionOrder.indexOf(id);
    if (existing >= 0) {
      selectionOrder.splice(existing, 1);
      if (existing < index) index -= 1;
      index = Math.max(0, Math.min(index, selectionOrder.length));
      selectionOrder.splice(index, 0, id);
      render();
      return;
    }

    index = Math.max(0, Math.min(index, selectionOrder.length));
    if (selectionOrder.length >= 4) {
      const replaceIndex = Math.min(index, 3);
      selectionOrder.splice(replaceIndex, 1, id);
    } else {
      selectionOrder.splice(index, 0, id);
    }
    render();
  };

  const moveToAvailable = id => {
    if (!selectionOrder.includes(id)) return;
    selectionOrder = selectionOrder.filter(item => item !== id);
    render();
  };

  cards().forEach(card => {
    if (!isSelectable(card)) return;
    card.addEventListener("dragstart", event => {
      draggingId = card.dataset.channelId || "";
      card.classList.add("is-dragging");
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", draggingId);
      }
    });
    card.addEventListener("dragend", () => {
      card.classList.remove("is-dragging");
      cards().forEach(item => item.classList.remove("is-drag-over"));
      draggingId = "";
    });
    card.addEventListener("click", event => {
      if (Date.now() < suppressClickUntil) return;
      if (event.target instanceof Element && event.target.closest("button,select,input,label")) return;
      const id = card.dataset.channelId || "";
      if (!id) return;
      if (selectionOrder.includes(id)) {
        moveToAvailable(id);
      } else if (selectionOrder.length < 4) {
        moveToSelected(id, selectionOrder.length);
      } else {
        moveToSelected(id, 3);
      }
    });
  });

  if (selectedZone instanceof HTMLElement) {
    selectedZone.addEventListener("dragover", event => {
      if (!draggingId) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
      const target = event.target instanceof Element ? event.target.closest("[data-cascade-unified-card]") : null;
      cards().forEach(item => item.classList.remove("is-drag-over"));
      if (target instanceof HTMLElement && selectedList.contains(target)) target.classList.add("is-drag-over");
      selectedZone.classList.add("is-drop-active");
    });
    selectedZone.addEventListener("dragleave", event => {
      if (event.relatedTarget instanceof Node && selectedZone.contains(event.relatedTarget)) return;
      selectedZone.classList.remove("is-drop-active");
    });
    selectedZone.addEventListener("drop", event => {
      event.preventDefault();
      const id = draggingId || event.dataTransfer?.getData("text/plain") || "";
      selectedZone.classList.remove("is-drop-active");
      cards().forEach(item => item.classList.remove("is-drag-over"));
      if (!id) return;
      moveToSelected(id, selectedDropIndex(event));
      suppressClickUntil = Date.now() + 250;
    });
  }

  if (availableZone instanceof HTMLElement) {
    availableZone.addEventListener("dragover", event => {
      if (!draggingId || !selectionOrder.includes(draggingId)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
      availableZone.classList.add("is-drop-active");
    });
    availableZone.addEventListener("dragleave", event => {
      if (event.relatedTarget instanceof Node && availableZone.contains(event.relatedTarget)) return;
      availableZone.classList.remove("is-drop-active");
    });
    availableZone.addEventListener("drop", event => {
      event.preventDefault();
      const id = draggingId || event.dataTransfer?.getData("text/plain") || "";
      availableZone.classList.remove("is-drop-active");
      if (!id) return;
      moveToAvailable(id);
      suppressClickUntil = Date.now() + 250;
    });
  }

  modeInputs.forEach(input => input.addEventListener("change", syncMode));
  render();
})();

(() => {
  const page = document.querySelector("[data-cascade-role='exit']");
  if (!(page instanceof HTMLElement)) return;

  const statePill = document.querySelector("[data-cascade-live-state]");
  const activePill = document.querySelector("[data-cascade-live-active]");
  const nameOut = document.querySelector("[data-cascade-live-name]");
  const ipOut = document.querySelector("[data-cascade-live-ip]");
  const activeOut = document.querySelector("[data-cascade-live-active-title]");
  const ageOut = document.querySelector("[data-cascade-live-age]");
  const ageLabel = document.querySelector("[data-cascade-age-label]");
  const grid = document.querySelector("[data-cascade-peer-grid]");
  const peerMeta = document.querySelector("[data-cascade-peer-meta]");
  const peerEmpty = document.querySelector("[data-cascade-peer-empty]");
  const nodeName = document.querySelector("[data-cascade-live-node-name]");
  const nodeDetail = document.querySelector("[data-cascade-live-node-detail]");

  const render = data => {
    const connected = Boolean(data?.connected);
    const stateReceived = Boolean(data?.state_received);
    const activeId = String(data?.active_channel || "");
    const activeTitle = connected ? String(data?.active_title || "") : "";
    const name = String(data?.gateway_a || "Gateway A");
    const ip = String(data?.gateway_a_address || "");
    const age = data?.age_seconds == null ? null : Number(data.age_seconds);
    const statusLabel = String(data?.status_label || (connected ? "подключён" : (stateReceived ? "нет связи" : "ожидание")));
    const activeLabel = String(data?.active_label || "Активный");

    if (statePill) {
      statePill.textContent = "Gateway A · " + statusLabel;
      statePill.classList.toggle("is-on", connected);
    }
    if (activePill) {
      activePill.textContent = activeLabel + " · " + (activeTitle || "—");
      activePill.classList.toggle("is-on", Boolean(activeTitle));
    }
    if (nameOut) nameOut.textContent = name;
    if (ipOut) ipOut.textContent = ip || "—";
    if (activeOut) activeOut.textContent = activeTitle || "—";
    if (ageOut) ageOut.textContent = age === null || !Number.isFinite(age) ? "—" : age + " сек назад";
    if (ageLabel) ageLabel.textContent = String(data?.age_label || "Последнее сообщение");
    if (nodeName) nodeName.textContent = name;
    if (nodeDetail) {
      nodeDetail.textContent = connected
        ? statusLabel + " · IP " + (ip || "—") + " · " + (activeTitle || "канал не определён")
        : (stateReceived ? statusLabel + " · IP " + (ip || "—") : "входной сервер · ожидание");
    }

    const rows = Array.isArray(data?.channels) ? data.channels : [];
    if (grid instanceof HTMLElement) {
      const signature = JSON.stringify(rows.map(row => [row.id, row.title, row.ready, row.active]));
      if (grid.dataset.signature !== signature) {
        const cards = rows.map(row => {
          const card = document.createElement("article");
          const active = connected && row.id === activeId;
          const ready = Boolean(row.ready);
          card.className = "xps2-choice cs-channel " + (active ? "state-active" : ready ? "state-ready" : "state-unchecked");
          card.dataset.cascadePeerCard = String(row.id);
          card.dataset.cascadePeerReady = ready ? "1" : "0";
          const line = document.createElement("span");
          line.className = "xps2-choice-topline";
          line.textContent = "ПРИОРИТЕТ";
          const title = document.createElement("strong");
          title.textContent = String(row.title || row.id);
          const desc = document.createElement("p");
          desc.textContent = active ? "Последний активный канал, сообщённый Gateway A." : ready ? "Gateway A сообщил: канал готов как резервный." : "Выбран Gateway A; ожидается подтверждение готовности.";
          const status = document.createElement("span");
          status.className = "xps2-choice-status" + (active || ready ? " active" : "");
          status.setAttribute("data-cascade-peer-card-status", "");
          status.textContent = active ? "Активный" : ready ? "Готов" : "Выбран";
          card.append(line, title, desc, status);
          return card;
        });
        grid.replaceChildren(...cards);
        grid.dataset.signature = signature;
      }
      grid.hidden = rows.length === 0;
      if (peerMeta) peerMeta.hidden = rows.length === 0;
      if (peerEmpty) peerEmpty.hidden = rows.length !== 0;
    }

    document.querySelectorAll("[data-cascade-live-channel]").forEach(row => {
      if (!(row instanceof HTMLElement)) return;
      const id = row.dataset.cascadeLiveChannel || "";
      const ready = row.dataset.cascadeLiveReady === "1";
      const isActive = connected && id === activeId;
      row.classList.toggle("is-active", isActive);
      row.classList.toggle("is-ready", !isActive && ready);
      const status = row.querySelector("[data-cascade-live-channel-status]");
      if (status) {
        const dot = status.querySelector("i");
        status.textContent = isActive ? "АКТИВЕН" : (row.dataset.cascadeLiveBaseStatus || "НЕ ГОТОВ");
        if (dot) status.prepend(dot);
      }
    });
  };

  let peerBusy = false;
  const refresh = async () => {
    if (peerBusy || document.hidden) return;
    peerBusy = true;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch("/cascade/peer-live", {
        method: "GET",
        credentials: "same-origin",
        cache: "no-store",
        headers: {"Accept": "application/json"},
        signal: controller.signal,
      });
      if (!response.ok) return;
      render(await response.json());
    } catch (_) {
    } finally {
      window.clearTimeout(timeout);
      peerBusy = false;
    }
  };

  refresh();
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  window.setInterval(refresh, 15000);
})();



/* RUN33 · Gateway A 2x5 drag matrix: first four left positions are selected. */
(() => {
  const form = document.querySelector("[data-cascade-role='client'] [data-cascade-grid-form]")
    || document.querySelector("[data-cascade-grid-form]");
  if (!(form instanceof HTMLFormElement)) return;

  const grid = form.querySelector(".cs-ten-channel-grid");
  if (!(grid instanceof HTMLElement)) return;

  const orderInput = form.querySelector("[data-cascade-grid-order]");
  const priorityInput = form.querySelector("[data-cascade-grid-priority]");
  const saveButton = document.querySelector("[data-cascade-grid-submit]");
  const storageKey = "sg-cascade-a-2x5-order:" + location.host;
  let dragged = null;

  const cards = () => Array.from(grid.querySelectorAll("[data-cascade-grid-card]"));
  const cardId = card => card instanceof HTMLElement ? (card.dataset.channelId || "") : "";
  const selectable = card => card instanceof HTMLElement && card.dataset.available === "1";

  const statusText = (card, selected) => {
    if (card.classList.contains("is-active")) return "АКТИВЕН";
    if (selected) return "ВЫБРАН";
    if (card.classList.contains("is-reserved")) return "РЕЗЕРВ";
    if (!selectable(card)) return "НЕТ CONFIG";
    if (card.classList.contains("is-ready")) return "ГОТОВ";
    return "ДОСТУПЕН";
  };

  const applySelectionFromPositions = () => {
    const all = cards();
    all.forEach((card, index) => {
      const input = card.querySelector("[data-cascade-grid-input]");
      if (!(input instanceof HTMLInputElement)) return;
      const selected = index < 4 && selectable(card);
      input.checked = selected;
      card.classList.toggle("is-selected", selected);

      const status = card.querySelector("[data-cascade-selector-status]");
      if (status instanceof HTMLElement) {
        const dot = status.querySelector("i");
        status.textContent = statusText(card, selected);
        if (dot) status.prepend(dot);
      }
    });

    const ids = all.slice(0, 4).filter(selectable).map(cardId).filter(Boolean);
    if (orderInput instanceof HTMLInputElement) orderInput.value = ids.join(",");
    if (priorityInput instanceof HTMLInputElement) priorityInput.value = ids.join(",");
    if (saveButton instanceof HTMLButtonElement) saveButton.disabled = ids.length !== 4;
    return ids;
  };

  const saveLayout = () => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(cards().map(cardId).filter(Boolean)));
    } catch (_) {}
  };

  const restoreLayout = () => {
    let saved = null;
    try {
      saved = JSON.parse(localStorage.getItem(storageKey) || "null");
    } catch (_) {}
    if (!Array.isArray(saved)) return;

    const current = cards();
    const byId = new Map(current.map(card => [cardId(card), card]));
    if (saved.length !== current.length || saved.some(id => !byId.has(id))) return;
    saved.forEach(id => {
      const card = byId.get(id);
      if (card instanceof HTMLElement) grid.appendChild(card);
    });
  };

  cards().forEach(card => {
    card.setAttribute("draggable", "true");

    card.addEventListener("dragstart", event => {
      dragged = card;
      card.classList.add("is-dragging");
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", cardId(card));
      }
    });

    card.addEventListener("dragover", event => {
      if (!(dragged instanceof HTMLElement) || dragged === card) return;
      event.preventDefault();
      const rect = card.getBoundingClientRect();
      const after = event.clientY > rect.top + rect.height / 2;
      grid.insertBefore(dragged, after ? card.nextSibling : card);
      applySelectionFromPositions();
    });

    card.addEventListener("drop", event => {
      event.preventDefault();
      applySelectionFromPositions();
      saveLayout();
    });

    card.addEventListener("dragend", () => {
      card.classList.remove("is-dragging");
      dragged = null;
      applySelectionFromPositions();
      saveLayout();
    });
  });

  form.querySelectorAll("[data-cascade-grid-input]").forEach(input => {
    input.addEventListener("change", () => applySelectionFromPositions());
  });

  form.addEventListener("submit", event => {
    const ids = applySelectionFromPositions();
    if (ids.length !== 4) {
      event.preventDefault();
      return;
    }
    if (orderInput instanceof HTMLInputElement) orderInput.value = ids.join(",");
    if (priorityInput instanceof HTMLInputElement) priorityInput.value = ids.join(",");
  });

  restoreLayout();
  applySelectionFromPositions();
})();


(() => {
  "use strict";

  const CARD_SELECTOR = "[data-cascade-readiness-card]";
  const BUTTON_SELECTOR = "[data-cascade-readiness-refresh]";
  let busy = false;

  const currentCard = () => document.querySelector(CARD_SELECTOR);

  async function refreshReadiness(manual = false) {
    if (busy || document.hidden) return;
    const card = currentCard();
    if (!(card instanceof HTMLElement)) return;

    const button = card.querySelector(BUTTON_SELECTOR);
    busy = true;
    if (button instanceof HTMLButtonElement) {
      button.disabled = true;
      button.classList.add("is-loading");
    }

    try {
      const url = new URL(window.location.href);
      url.searchParams.set("_cascade", String(Date.now()));

      const response = await fetch(url.toString(), {
        method: "GET",
        headers: {"X-Requested-With": "SG-Cascade-Refresh"},
        cache: "no-store",
        credentials: "same-origin",
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);

      const html = await response.text();
      const doc = new DOMParser().parseFromString(html, "text/html");
      const fresh = doc.querySelector(CARD_SELECTOR);
      const live = currentCard();
      if (!(fresh instanceof HTMLElement) || !(live instanceof HTMLElement)) {
        throw new Error("Cascade readiness card not found");
      }

      live.innerHTML = fresh.innerHTML;
      if (manual) {
        const activeButton = currentCard()?.querySelector(BUTTON_SELECTOR);
        if (activeButton instanceof HTMLButtonElement) {
          activeButton.classList.add("is-refreshed");
          window.setTimeout(() => activeButton.classList.remove("is-refreshed"), 650);
        }
      }
    } catch (error) {
      console.warn("SG-Gateway Cascade readiness refresh:", error);
    } finally {
      const activeButton = currentCard()?.querySelector(BUTTON_SELECTOR);
      if (activeButton instanceof HTMLButtonElement) {
        activeButton.disabled = false;
        activeButton.classList.remove("is-loading");
      }
      busy = false;
    }
  }

  document.addEventListener("click", event => {
    const button = event.target instanceof Element ? event.target.closest(BUTTON_SELECTOR) : null;
    if (!(button instanceof HTMLButtonElement)) return;
    event.preventDefault();
    refreshReadiness(true);
  });

  // Full-page readiness refresh is manual only; live JSON status remains automatic.
})();

/* SG_GATEWAY_RUN32_OPTIMIZED:BEGIN */
(() => {
  "use strict";

  const FORM_SELECTOR = "[data-cascade-grid-form]";
  const CARD_SELECTOR = "[data-cascade-grid-card]";
  const INPUT_SELECTOR = "[data-cascade-grid-input]";
  const STATUS_CLASS = "cs-grid12-ajax-status";
  const LIVE_URL = "/cascade/live-state";

  const currentForm = () => document.querySelector(FORM_SELECTOR);
  if (!(currentForm() instanceof HTMLFormElement)) return;

  let submitBusy = false;
  let liveBusy = false;
  let mutationEpoch = 0;

  const channelId = card =>
    card instanceof HTMLElement ? String(card.dataset.channelId || "") : "";

  function statusHost() {
    const form = currentForm();
    if (!(form instanceof HTMLFormElement)) return null;
    return form.closest(".cs-client-story-panel")?.querySelector(".cs-grid12-commandbar")
      || form.parentElement;
  }

  function showStatus(text, kind = "ok") {
    const host = statusHost();
    if (!(host instanceof HTMLElement)) return;

    let output = host.querySelector("." + STATUS_CLASS);
    if (!(output instanceof HTMLElement)) {
      output = document.createElement("span");
      output.className = STATUS_CLASS;
      host.appendChild(output);
    }

    output.textContent = String(text || "");
    output.classList.toggle("is-error", kind === "error");

    const previous = Number(output.dataset.timer || 0);
    if (previous) window.clearTimeout(previous);

    const timer = window.setTimeout(() => {
      output.textContent = "";
      output.classList.remove("is-error");
    }, kind === "error" ? 15000 : 3200);
    output.dataset.timer = String(timer);
  }

  function stateMap(state) {
    const map = new Map();
    const channels = Array.isArray(state?.channels) ? state.channels : [];
    channels.forEach(item => {
      if (!item || typeof item !== "object") return;
      const id = String(item.id || "");
      if (id) map.set(id, item);
    });
    return map;
  }

  function applyState(state) {
    const form = currentForm();
    if (!(form instanceof HTMLFormElement) || !state || typeof state !== "object") return;

    const available = new Set(
      Array.isArray(state.available_channels)
        ? state.available_channels.map(value => String(value || "")).filter(Boolean)
        : []
    );
    const byId = stateMap(state);

    form.querySelectorAll(CARD_SELECTOR).forEach(card => {
      if (!(card instanceof HTMLElement)) return;
      const id = channelId(card);
      const item = byId.get(id) || null;
      const reserved = card.classList.contains("is-reserved");
      const isAvailable = !reserved && available.has(id);
      const isActive = Boolean(item?.active) || String(state.active_channel || "") === id;
      const isReady = !isActive && Boolean(item?.ready);

      card.dataset.available = isAvailable ? "1" : "0";
      card.classList.toggle("is-active", isActive);
      card.classList.toggle("is-ready", isReady);
      card.classList.toggle("is-locked", !isAvailable && !reserved);

      const input = card.querySelector(INPUT_SELECTOR);
      if (input instanceof HTMLInputElement) {
        // Preserve the user's four current choices during live polling.
        input.disabled = reserved || !isAvailable;
      }
    });
  }

  async function fetchJson(url, options = {}, timeoutMs = 8000) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(url, {
        credentials: "same-origin",
        cache: "no-store",
        ...options,
        signal: controller.signal,
      });

      let payload = null;
      try {
        payload = await response.json();
      } catch (_) {
        throw new Error("Сервер вернул некорректный ответ");
      }

      if (!response.ok || !payload?.ok) {
        throw new Error(String(payload?.error || ("HTTP " + response.status)));
      }
      return payload;
    } catch (error) {
      if (controller.signal.aborted) {
        throw new Error("Сервер не подтвердил операцию вовремя. Обновите состояние перед повторной попыткой.");
      }
      throw error;
    } finally {
      window.clearTimeout(timer);
    }
  }

  async function handleSubmit(event) {
    const form = currentForm();
    if (!(form instanceof HTMLFormElement) || event.target !== form) return;

    const submitter = event.submitter instanceof HTMLButtonElement
      ? event.submitter
      : null;
    const action = submitter?.getAttribute("formaction")
      || form.getAttribute("action")
      || window.location.href;

    const isRefresh = /\/cascade\/refresh-channels(?:$|[?#])/.test(action);
    const isSave = /\/cascade\/mode(?:$|[?#])/.test(action);
    if (!isRefresh && !isSave) return;

    event.preventDefault();
    if (submitBusy) return;

    submitBusy = true;
    mutationEpoch += 1;
    const oldText = submitter?.textContent || "";

    if (submitter) {
      submitter.disabled = true;
      submitter.classList.add("is-loading");
      submitter.textContent = isRefresh ? "Обновляю…" : "Сохраняю…";
    }

    const body = new FormData(form);
    form.inert = true;
    try {
      const payload = await fetchJson(action, {
        method: "POST",
        body,
        headers: {
          "Accept": "application/json",
          "X-Requested-With": "SG-Cascade-Ajax",
        },
      }, 600000);

      applyState(payload.state);
      showStatus(payload.message || (isRefresh ? "Gateway B обновлён" : "Сохранено"));
    } catch (error) {
      console.error("SG-Gateway Cascade AJAX:", error);
      showStatus(
        error instanceof Error ? error.message : "Операция Cascade не выполнена",
        "error"
      );
    } finally {
      if (submitter) {
        submitter.disabled = false;
        submitter.classList.remove("is-loading");
        submitter.textContent = oldText;
      }
      form.inert = false;
      submitBusy = false;
    }
  }

  async function refreshLiveState() {
    if (liveBusy || submitBusy || document.hidden || !(currentForm() instanceof HTMLFormElement)) return;

    liveBusy = true;
    const epoch = mutationEpoch;
    try {
      const payload = await fetchJson(LIVE_URL, {
        method: "GET",
        headers: {"Accept": "application/json"},
      });
      if (!submitBusy && epoch === mutationEpoch) applyState(payload.state);
    } catch (error) {
      console.warn("SG-Gateway Cascade live state:", error);
    } finally {
      liveBusy = false;
    }
  }

  currentForm().addEventListener("submit", handleSubmit);
  refreshLiveState();
  window.setInterval(refreshLiveState, 15000);
})();
/* SG_GATEWAY_RUN32_OPTIMIZED:END */

