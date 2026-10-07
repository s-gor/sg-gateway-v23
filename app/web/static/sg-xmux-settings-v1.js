(() => {
  const configureFingerprintMenu = () => {
    const fingerprint = document.querySelector(
      '[data-fingerprint-panel] select[name="fingerprint"]'
    );
    if (!fingerprint || fingerprint.dataset.sgPickerReady === '1') return;

    const field = fingerprint.closest('.xps2-field-mode');
    if (!field) return;

    fingerprint.dataset.sgPickerReady = '1';

    const selectStyles = getComputedStyle(fingerprint);
    const picker = document.createElement('div');
    picker.className = 'xray-fingerprint-picker';
    picker.style.setProperty('--xray-picker-bg', selectStyles.backgroundColor);
    picker.style.setProperty('--xray-picker-color', selectStyles.color);
    picker.style.setProperty('--xray-picker-border', selectStyles.borderColor);
    picker.style.setProperty('--xray-picker-radius', selectStyles.borderRadius);

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'xray-fingerprint-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');

    const triggerText = document.createElement('span');
    triggerText.className = 'xray-fingerprint-trigger-text';
    const triggerArrow = document.createElement('span');
    triggerArrow.className = 'xray-fingerprint-trigger-arrow';
    triggerArrow.setAttribute('aria-hidden', 'true');
    triggerArrow.textContent = '⌄';
    trigger.append(triggerText, triggerArrow);

    const menu = document.createElement('div');
    menu.id = 'xray-fingerprint-menu';
    menu.className = 'xray-fingerprint-menu';
    menu.setAttribute('role', 'listbox');
    menu.hidden = true;
    trigger.setAttribute('aria-controls', menu.id);

    const optionButtons = [];
    const addOption = (option) => {
      const optionButton = document.createElement('button');
      optionButton.type = 'button';
      optionButton.className = 'xray-fingerprint-option';
      optionButton.dataset.value = option.value;
      optionButton.textContent = option.textContent.trim();
      optionButton.setAttribute('role', 'option');
      optionButton.disabled = option.disabled;
      menu.append(optionButton);
      optionButtons.push(optionButton);

      optionButton.addEventListener('click', () => {
        fingerprint.value = optionButton.dataset.value;
        fingerprint.dispatchEvent(new Event('input', { bubbles: true }));
        fingerprint.dispatchEvent(new Event('change', { bubbles: true }));
        closeMenu(true);
      });
    };

    [...fingerprint.children].forEach((item) => {
      if (item.tagName === 'OPTGROUP') {
        const groupLabel = document.createElement('div');
        groupLabel.className = 'xray-fingerprint-group';
        groupLabel.textContent = item.label;
        menu.append(groupLabel);
        [...item.children].forEach(addOption);
      } else if (item.tagName === 'OPTION') {
        addOption(item);
      }
    });

    const syncSelection = () => {
      triggerText.textContent = fingerprint.selectedOptions[0]?.textContent.trim() || '';
      optionButtons.forEach((optionButton) => {
        const selected = optionButton.dataset.value === fingerprint.value;
        optionButton.classList.toggle('is-selected', selected);
        optionButton.setAttribute('aria-selected', String(selected));
      });
    };

    const focusSelected = () => {
      const selected = optionButtons.find(
        (optionButton) => optionButton.dataset.value === fingerprint.value
      );
      (selected || optionButtons.find((optionButton) => !optionButton.disabled))?.focus();
    };

    const positionMenu = () => {
      const rect = trigger.getBoundingClientRect();
      const viewportGap = 12;
      const preferredHeight = 340;
      const spaceBelow = window.innerHeight - rect.bottom - viewportGap;
      const spaceAbove = rect.top - viewportGap;
      const openUp = spaceBelow < preferredHeight && spaceAbove > spaceBelow;
      const availableSpace = openUp ? spaceAbove : spaceBelow;
      const availableHeight = Math.max(96, Math.min(preferredHeight, availableSpace));
      menu.classList.toggle('opens-up', openUp);
      menu.style.maxHeight = `${availableHeight}px`;
    };

    const repositionOpenMenu = () => {
      if (!menu.hidden) positionMenu();
    };

    const openMenu = () => {
      menu.hidden = false;
      positionMenu();
      picker.classList.add('is-open');
      trigger.setAttribute('aria-expanded', 'true');
      window.requestAnimationFrame(focusSelected);
    };

    function closeMenu(returnFocus = false) {
      menu.hidden = true;
      menu.classList.remove('opens-up');
      menu.style.removeProperty('max-height');
      picker.classList.remove('is-open');
      trigger.setAttribute('aria-expanded', 'false');
      if (returnFocus) trigger.focus();
    }

    trigger.addEventListener('click', () => {
      if (menu.hidden) openMenu();
      else closeMenu();
    });
    trigger.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        openMenu();
      }
    });
    menu.addEventListener('keydown', (event) => {
      const enabledOptions = optionButtons.filter((optionButton) => !optionButton.disabled);
      const currentIndex = enabledOptions.indexOf(document.activeElement);
      if (event.key === 'Escape') {
        event.preventDefault();
        closeMenu(true);
        return;
      }
      if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      let nextIndex = currentIndex;
      if (event.key === 'Home') nextIndex = 0;
      else if (event.key === 'End') nextIndex = enabledOptions.length - 1;
      else if (event.key === 'ArrowDown') nextIndex = (currentIndex + 1) % enabledOptions.length;
      else nextIndex = (currentIndex - 1 + enabledOptions.length) % enabledOptions.length;
      enabledOptions[nextIndex]?.focus();
    });
    document.addEventListener('click', (event) => {
      if (!picker.contains(event.target)) closeMenu();
    });
    window.addEventListener('resize', repositionOpenMenu);
    window.addEventListener('scroll', repositionOpenMenu, true);
    fingerprint.addEventListener('change', syncSelection);

    fingerprint.hidden = true;
    field.append(picker);
    picker.append(trigger, menu);
    syncSelection();
  };

  const ready = () => {
    configureFingerprintMenu();

    const form = document.querySelector('[data-xmux-form]');
    if (form) {
      const details = form.querySelector('[data-xmux-extra]');
      const jsonInput = form.querySelector('[data-xmux-json]');
      const dialog = document.querySelector('[data-xmux-dialog]');
      const dialogTitle = dialog?.querySelector('[data-xmux-dialog-title]');
      const dialogPanels = dialog ? [...dialog.querySelectorAll('[data-xmux-dialog-panel]')] : [];
      const manualPreview = dialog?.querySelector('[data-xmux-manual-preview]');
      const modeTitles = {
        auto: 'Стандартный',
        reduced: 'Для РФ — быстрая ротация',
        expert: 'Ручной',
      };

      if (details) details.open = false;

      const closeDialog = () => {
        if (!dialog) return;
        if (typeof dialog.close === 'function' && dialog.open) {
          dialog.close();
        } else {
          dialog.removeAttribute('open');
        }
      };

      const syncManualPreview = () => {
        if (!manualPreview || !jsonInput) return;
        const raw = jsonInput.value.trim() || '{}';
        try {
          manualPreview.textContent = JSON.stringify(JSON.parse(raw), null, 2);
        } catch (_error) {
          manualPreview.textContent = raw;
        }
      };

      const showModeDetails = (mode) => {
        if (!dialog) return;
        dialogPanels.forEach((panel) => {
          panel.hidden = panel.dataset.xmuxDialogPanel !== mode;
        });
        if (dialogTitle) dialogTitle.textContent = modeTitles[mode] || 'XMUX';
        if (mode === 'expert') syncManualPreview();
        if (typeof dialog.showModal === 'function') {
          if (!dialog.open) dialog.showModal();
        } else {
          dialog.setAttribute('open', '');
        }
      };

      form.querySelectorAll('input[name="xhttp_xmux_mode"]').forEach((input) => {
        input.addEventListener('change', () => {
          showModeDetails(input.value);
        });
        input.closest('.xmux1-mode')?.addEventListener('click', () => {
          // A checked radio does not emit change when its label is clicked again.
          // Still show its parameter window every time the user presses the mode.
          if (input.checked) showModeDetails(input.value);
        });
      });

      dialog?.querySelectorAll('[data-xmux-dialog-close]').forEach((button) => {
        button.addEventListener('click', closeDialog);
      });
      dialog?.addEventListener('click', (event) => {
        if (event.target === dialog) closeDialog();
      });
      jsonInput?.addEventListener('input', syncManualPreview);
    }

  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', ready, { once: true });
  } else {
    ready();
  }
})();
