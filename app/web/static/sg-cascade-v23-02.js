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
      const name = firstValue(data, ["name", "gateway_b.name", "gateway.name", "server.name", "metadata.name"]) || "Gateway B";
      const host = firstValue(data, ["public_host", "host", "gateway_b.host", "gateway.host", "server.host", "endpoint.host", "metadata.host"]) || "—";
      const rawChannels = data && typeof data === "object" ? (data.channels ?? data.gateway_b?.channels ?? data.cascade?.channels) : null;
      const channelCount = Array.isArray(rawChannels) ? rawChannels.length : (rawChannels && typeof rawChannels === "object" ? Object.keys(rawChannels).length : 4);
      const ipv4 = Boolean(data?.ipv4 || data?.ipv4_ready || data?.gateway_b?.ipv4 || data?.families?.ipv4);
      const ipv6 = Boolean(data?.ipv6 || data?.ipv6_ready || data?.gateway_b?.ipv6 || data?.families?.ipv6);
      const family = ipv4 && ipv6 ? "IPv4 + IPv6" : (ipv6 ? "IPv6" : "IPv4");

      if (nameOut) nameOut.textContent = name;
      if (hostOut) hostOut.textContent = host;
      if (channelsOut) channelsOut.textContent = `${channelCount || 4}/4 готовы`;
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
  const nodeName = document.querySelector("[data-cascade-live-node-name]");
  const nodeDetail = document.querySelector("[data-cascade-live-node-detail]");

  const render = data => {
    const connected = Boolean(data?.connected);
    const stateReceived = Boolean(data?.state_received);
    const activeId = String(data?.active_channel || "");
    const activeTitle = connected ? String(data?.active_title || "") : "";
    const name = String(data?.gateway_a || "Gateway A");
    const ip = String(data?.gateway_a_address || "");
    const age = Number.isFinite(Number(data?.age_seconds)) ? Number(data.age_seconds) : null;

    if (statePill) {
      statePill.textContent = "Gateway A · " + (connected ? "подключён" : (stateReceived ? "нет связи" : "ожидание"));
      statePill.classList.toggle("is-on", connected);
    }
    if (activePill) {
      activePill.textContent = "Активный · " + (activeTitle || "—");
      activePill.classList.toggle("is-on", Boolean(activeTitle));
    }
    if (nameOut) nameOut.textContent = name;
    if (ipOut) ipOut.textContent = ip || "—";
    if (activeOut) activeOut.textContent = activeTitle || "—";
    if (ageOut) ageOut.textContent = age === null ? "—" : age + " сек назад";
    if (nodeName) nodeName.textContent = name;
    if (nodeDetail) {
      nodeDetail.textContent = connected
        ? "подключён · IP " + (ip || "—") + " · " + (activeTitle || "канал не определён")
        : (stateReceived ? "нет связи · IP " + (ip || "—") : "входной сервер · ожидание");
    }

    document.querySelectorAll("[data-cascade-peer-card]").forEach(card => {
      if (!(card instanceof HTMLElement)) return;
      const id = card.dataset.cascadePeerCard || "";
      const ready = card.dataset.cascadePeerReady === "1";
      const isActive = connected && id === activeId;
      card.classList.toggle("state-active", isActive);
      card.classList.toggle("state-ready", !isActive && ready);
      card.classList.toggle("state-unchecked", !isActive && !ready);
      const status = card.querySelector("[data-cascade-peer-card-status]");
      if (status) {
        status.textContent = isActive ? "Активный" : (ready ? "Готов" : "Выбран");
        status.classList.toggle("active", isActive || ready);
      }
    });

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

  const refresh = async () => {
    try {
      const response = await fetch("/cascade/peer-live", {
        method: "GET",
        credentials: "same-origin",
        cache: "no-store",
        headers: {"Accept": "application/json"}
      });
      if (!response.ok) return;
      render(await response.json());
    } catch (_) {}
  };

  refresh();
  window.setInterval(refresh, 5000);
})();



/* SG-CASCADE-GRID12-RUN22 */
(() => {
  const form = document.querySelector("[data-cascade-grid-form]");
  if (!(form instanceof HTMLFormElement)) return;

  const slots = () =>
    Array.from(form.querySelectorAll("[data-cascade-grid-slot]"))
      .sort((a, b) => Number(a.dataset.slotIndex || 0) - Number(b.dataset.slotIndex || 0));
  const cards = () => Array.from(form.querySelectorAll("[data-cascade-grid-card]"));
  const inputs = () => Array.from(form.querySelectorAll("[data-cascade-grid-input]"));
  const orderInput = form.querySelector("[data-cascade-grid-order]");
  const priorityInput = form.querySelector("[data-cascade-grid-priority]");
  const submit = document.querySelector("[data-cascade-grid-submit]");
  const defaultSelected = ["awg31", "reality_tcp", "xhttp_reality", "mieru"];
  const storageKey = "sg-cascade-grid12-v1:" + location.host;

  let dragged = null;
  let draggedFrom = null;
  let suppressClickUntil = 0;

  const cardId = card => card instanceof HTMLElement ? (card.dataset.channelId || "") : "";
  const cardById = id => cards().find(card => cardId(card) === id);
  const inputById = id => inputs().find(input => input.value === id);
  const selectable = card => card instanceof HTMLElement && card.dataset.available === "1";

  const orderedCards = () =>
    slots().map(slot => slot.querySelector("[data-cascade-grid-card]")).filter(Boolean);

  const selectedCards = () =>
    orderedCards().filter(card => {
      const input = card.querySelector("[data-cascade-grid-input]");
      return input instanceof HTMLInputElement && input.checked;
    });

  const saveLayout = () => {
    const layout = slots().map(slot => {
      const card = slot.querySelector("[data-cascade-grid-card]");
      return card instanceof HTMLElement ? cardId(card) : "";
    });
    try {
      localStorage.setItem(storageKey, JSON.stringify(layout));
    } catch (_) {}
  };

  const restoreLayout = () => {
    let layout = null;
    try {
      layout = JSON.parse(localStorage.getItem(storageKey) || "null");
    } catch (_) {}
    if (!Array.isArray(layout) || layout.length !== 12) return;

    const current = cards().map(cardId).filter(Boolean).sort();
    const stored = layout.filter(Boolean).slice().sort();
    if (current.length !== stored.length || current.some((id, index) => id !== stored[index])) return;

    const allSlots = slots();
    layout.forEach((id, index) => {
      if (!id) return;
      const card = cardById(id);
      if (card instanceof HTMLElement && allSlots[index] instanceof HTMLElement) {
        allSlots[index].appendChild(card);
      }
    });
  };

  const ensureFourSelected = () => {
    const enabledChecked = inputs().filter(input => input.checked && !input.disabled);
    if (enabledChecked.length === 4) return;

    inputs().forEach(input => {
      if (!input.disabled) input.checked = false;
    });
    defaultSelected.forEach(id => {
      const input = inputById(id);
      if (input instanceof HTMLInputElement && !input.disabled) input.checked = true;
    });
  };

  const sync = () => {
    const selected = selectedCards().slice(0, 4);
    const selectedSet = new Set(selected);

    cards().forEach(card => {
      const input = card.querySelector("[data-cascade-grid-input]");
      if (!(input instanceof HTMLInputElement)) return;
      card.classList.toggle("is-selected", input.checked);
      const rank = card.querySelector("[data-cascade-grid-rank]");
      if (rank) {
        const index = selected.indexOf(card);
        rank.textContent = index >= 0 ? String(index + 1) : "";
      }
    });

    const ids = selected.map(cardId).filter(Boolean);
    if (orderInput instanceof HTMLInputElement) orderInput.value = ids.join(",");
    if (priorityInput instanceof HTMLInputElement) priorityInput.value = ids.join(",");
    if (submit instanceof HTMLButtonElement) submit.disabled = ids.length !== 4;

    // Keep only the first four checked if stale DOM/state ever contains extras.
    inputs().forEach(input => {
      const card = input.closest("[data-cascade-grid-card]");
      if (input.checked && card instanceof HTMLElement && !selectedSet.has(card)) input.checked = false;
    });
  };

  const selectCard = card => {
    if (!selectable(card)) return;
    const input = card.querySelector("[data-cascade-grid-input]");
    if (!(input instanceof HTMLInputElement)) return;

    if (input.checked) {
      // Keep exactly four selected: selection is changed by choosing another card.
      return;
    }

    const selected = selectedCards();
    if (selected.length >= 4) {
      const last = selected[selected.length - 1];
      const lastInput = last?.querySelector("[data-cascade-grid-input]");
      if (lastInput instanceof HTMLInputElement) lastInput.checked = false;
    }
    input.checked = true;
    sync();
  };

  inputs().forEach(input => {
    input.addEventListener("change", () => {
      if (!(input instanceof HTMLInputElement) || input.disabled) return;
      const card = input.closest("[data-cascade-grid-card]");
      if (!(card instanceof HTMLElement)) return;

      if (input.checked) {
        const selected = selectedCards().filter(item => item !== card);
        if (selected.length >= 4) {
          const last = selected[selected.length - 1];
          const lastInput = last?.querySelector("[data-cascade-grid-input]");
          if (lastInput instanceof HTMLInputElement) lastInput.checked = false;
        }
      } else {
        // Keep the contract at exactly four selected channels.
        input.checked = true;
      }
      sync();
    });
  });

  cards().forEach(card => {
    card.addEventListener("dragstart", event => {
      dragged = card;
      draggedFrom = card.parentElement;
      card.classList.add("is-dragging");
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", cardId(card));
      }
    });

    card.addEventListener("dragend", () => {
      card.classList.remove("is-dragging");
      slots().forEach(slot => slot.classList.remove("is-drop-active"));
      dragged = null;
      draggedFrom = null;
      suppressClickUntil = Date.now() + 250;
      saveLayout();
      sync();
    });

    card.addEventListener("click", event => {
      if (Date.now() < suppressClickUntil) return;
      if (event.target instanceof Element && event.target.closest("button,input,select,label")) return;
      selectCard(card);
    });
  });

  slots().forEach(slot => {
    slot.addEventListener("dragover", event => {
      if (!(dragged instanceof HTMLElement)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
      slot.classList.add("is-drop-active");
    });

    slot.addEventListener("dragleave", event => {
      if (event.relatedTarget instanceof Node && slot.contains(event.relatedTarget)) return;
      slot.classList.remove("is-drop-active");
    });

    slot.addEventListener("drop", event => {
      if (!(dragged instanceof HTMLElement)) return;
      event.preventDefault();
      slot.classList.remove("is-drop-active");
      if (slot === draggedFrom) return;

      const target = slot.querySelector("[data-cascade-grid-card]");
      if (target instanceof HTMLElement && draggedFrom instanceof HTMLElement) {
        draggedFrom.appendChild(target);
      }
      slot.appendChild(dragged);

      saveLayout();
      sync();
      suppressClickUntil = Date.now() + 250;
    });
  });

  restoreLayout();
  ensureFourSelected();
  sync();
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

  window.setInterval(() => refreshReadiness(false), 15000);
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
    }, 3200);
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

  async function fetchJson(url, options = {}) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 8000);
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
    const oldText = submitter?.textContent || "";

    if (submitter) {
      submitter.disabled = true;
      submitter.classList.add("is-loading");
      submitter.textContent = isRefresh ? "Обновляю…" : "Сохраняю…";
    }

    try {
      const payload = await fetchJson(action, {
        method: "POST",
        body: new FormData(form),
        headers: {
          "Accept": "application/json",
          "X-Requested-With": "SG-Cascade-Ajax",
        },
      });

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
      submitBusy = false;
    }
  }

  async function refreshLiveState() {
    if (liveBusy || document.hidden || !(currentForm() instanceof HTMLFormElement)) return;

    liveBusy = true;
    try {
      const payload = await fetchJson(LIVE_URL, {
        method: "GET",
        headers: {"Accept": "application/json"},
      });
      applyState(payload.state);
    } catch (error) {
      console.warn("SG-Gateway Cascade live state:", error);
    } finally {
      liveBusy = false;
    }
  }

  currentForm().addEventListener("submit", handleSubmit);
  refreshLiveState();
  window.setInterval(refreshLiveState, 5000);
})();
/* SG_GATEWAY_RUN32_OPTIMIZED:END */

