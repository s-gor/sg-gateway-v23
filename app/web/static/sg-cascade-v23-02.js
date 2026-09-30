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
      if (meta instanceof HTMLElement) meta.hidden = false;

      const name = firstValue(data, ["name", "gateway_b.name", "gateway.name", "server.name", "metadata.name"]) || "Gateway B";
      const host = firstValue(data, ["public_host", "host", "gateway_b.host", "gateway.host", "server.host", "endpoint.host", "metadata.host"]) || "—";
      const rawChannels = data && typeof data === "object" ? (data.channels ?? data.gateway_b?.channels ?? data.cascade?.channels) : null;
      const channelCount = Array.isArray(rawChannels) ? rawChannels.length : (rawChannels && typeof rawChannels === "object" ? Object.keys(rawChannels).length : 4);
      const ipv4 = Boolean(data?.ipv4 || data?.ipv4_ready || data?.gateway_b?.ipv4 || data?.families?.ipv4);
      const ipv6 = Boolean(data?.ipv6 || data?.ipv6_ready || data?.gateway_b?.ipv6 || data?.families?.ipv6);
      const family = ipv4 && ipv6 ? "IPv4 + IPv6" : (ipv6 ? "IPv6" : "IPv4");

      if (nameOut) nameOut.textContent = name;
      if (hostOut) hostOut.textContent = host;
      if (channelsOut) channelsOut.textContent = `${channelCount || 4} Cascade`;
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
