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

  const cards = () => Array.from(form.querySelectorAll("[data-cascade-unified-card]"));
  const inputs = () => Array.from(form.querySelectorAll("[data-cascade-unified-input]"));
  const orderInput = form.querySelector("[data-cascade-unified-order]");
  const priorityInput = form.querySelector("[data-cascade-unified-priority]");
  const counter = document.querySelector("[data-cascade-unified-count]");
  const summary = form.querySelector("[data-cascade-unified-summary]");
  const submit = form.querySelector("[data-cascade-unified-submit]");
  const manualWrap = form.querySelector("[data-cascade-manual-wrap]");
  const manualSelect = form.querySelector("[data-cascade-manual-select]");
  const modeInputs = Array.from(form.querySelectorAll('input[name="mode"]'));

  let selectionOrder = (form.dataset.selectionOrder || "")
    .split(",")
    .map(value => value.trim())
    .filter(Boolean);

  const inputById = id => inputs().find(input => input.value === id);
  const cardById = id => cards().find(card => card.dataset.channelId === id);
  const titleById = id => cardById(id)?.dataset.channelTitle || id;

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
    modeInputs.forEach(input => {
      input.closest("label")?.classList.toggle("is-active", input.checked);
    });
    if (manualWrap instanceof HTMLElement) {
      manualWrap.classList.toggle("is-visible", selectedMode === "manual");
    }
  };

  const refresh = () => {
    const checkedIds = inputs().filter(input => input.checked).map(input => input.value);
    selectionOrder = selectionOrder.filter(id => checkedIds.includes(id));
    checkedIds.forEach(id => {
      if (!selectionOrder.includes(id)) selectionOrder.push(id);
    });

    const selectedCount = selectionOrder.length;

    inputs().forEach(input => {
      const permanent = input.dataset.permanentDisabled === "1";
      input.disabled = permanent;
    });

    cards().forEach(card => {
      const input = card.querySelector("[data-cascade-unified-input]");
      const state = card.querySelector("[data-cascade-unified-state]");
      const id = card.dataset.channelId || "";
      if (!(input instanceof HTMLInputElement) || !(state instanceof HTMLElement)) return;

      const rank = selectionOrder.indexOf(id);
      card.classList.toggle("is-selected", rank >= 0);
      card.classList.toggle(
        "is-replace-ready",
        rank < 0 &&
          selectedCount >= 4 &&
          !card.classList.contains("is-locked") &&
          !card.classList.contains("is-reserved")
      );

      if (rank >= 0) {
        state.innerHTML = "<b>" + String(rank + 1) + "</b>";
      } else if (card.classList.contains("is-reserved")) {
        state.textContent = "РЕЗЕРВ";
      } else if (card.classList.contains("is-locked")) {
        state.textContent = card.dataset.lockLabel || "НЕДОСТУПЕН";
      } else if (selectedCount >= 4) {
        state.textContent = "ЗАМЕНИТ №4";
      } else {
        state.textContent = "ДОСТУПЕН";
      }

      const up = card.querySelector('[data-unified-move="up"]');
      const down = card.querySelector('[data-unified-move="down"]');
      if (up instanceof HTMLButtonElement) up.disabled = rank <= 0;
      if (down instanceof HTMLButtonElement) down.disabled = rank < 0 || rank >= selectedCount - 1;
    });

    const ordered = selectionOrder.join(",");
    if (orderInput instanceof HTMLInputElement) orderInput.value = ordered;
    if (priorityInput instanceof HTMLInputElement) priorityInput.value = ordered;
    if (counter) counter.textContent = "Выбрано " + selectedCount + "/4";
    if (summary) {
      summary.textContent = selectedCount
        ? selectionOrder.map((id, index) => (index + 1) + ". " + titleById(id)).join(" · ")
        : "—";
    }
    if (submit instanceof HTMLButtonElement) submit.disabled = selectedCount !== 4;

    syncManual();
    syncMode();
  };

  inputs().forEach(input => {
    if (input.disabled) input.dataset.permanentDisabled = "1";
    input.addEventListener("change", () => {
      if (input.checked) {
        if (!selectionOrder.includes(input.value)) {
          if (selectionOrder.length >= 4) {
            const replacedId = selectionOrder[selectionOrder.length - 1];
            const replacedInput = inputById(replacedId);
            if (replacedInput instanceof HTMLInputElement) replacedInput.checked = false;
            selectionOrder = selectionOrder.slice(0, 3);
          }
          selectionOrder.push(input.value);
        }
      } else {
        selectionOrder = selectionOrder.filter(id => id !== input.value);
      }
      refresh();
    });
  });

  form.addEventListener("click", event => {
    const button = event.target instanceof Element ? event.target.closest("[data-unified-move]") : null;
    if (!(button instanceof HTMLButtonElement)) return;
    const card = button.closest("[data-cascade-unified-card]");
    const id = card?.dataset.channelId || "";
    const index = selectionOrder.indexOf(id);
    if (index < 0) return;

    const direction = button.dataset.unifiedMove || "";
    const target = direction === "up" ? index - 1 : index + 1;
    if (target < 0 || target >= selectionOrder.length) return;
    [selectionOrder[index], selectionOrder[target]] = [selectionOrder[target], selectionOrder[index]];
    refresh();
  });

  modeInputs.forEach(input => input.addEventListener("change", refresh));
  refresh();
})();
