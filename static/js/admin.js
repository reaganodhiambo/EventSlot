(function () {
  const sidebar = document.getElementById('adminSidebar');
  const backdrop = document.getElementById('sidebarBackdrop');
  const openBtn = document.getElementById('openSidebarBtn');
  const closeBtn = document.getElementById('closeSidebarBtn');

  function setSidebarOpen(isOpen) {
    if (!sidebar || !backdrop) return;
    sidebar.classList.toggle('-translate-x-full', !isOpen);
    backdrop.classList.toggle('hidden', !isOpen);
    document.body.classList.toggle('overflow-hidden', isOpen);
  }

  if (openBtn) openBtn.addEventListener('click', () => setSidebarOpen(true));
  if (closeBtn) closeBtn.addEventListener('click', () => setSidebarOpen(false));
  if (backdrop) backdrop.addEventListener('click', () => setSidebarOpen(false));

  // Auto-dismiss flash alerts cleanly
  document.querySelectorAll('[data-dismiss-alert]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const box = btn.closest('[data-alert]');
      if (box) box.remove();
    });
  });

  // Copy public link buttons
  const copyBtn = document.getElementById('copyLink');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      const url = copyBtn.dataset.url;
      if (!url) return;
      try {
        await navigator.clipboard.writeText(url);
        const label = copyBtn.querySelector('[data-copy-label]');
        if (label) {
          const orig = label.textContent;
          label.textContent = 'Copied!';
          setTimeout(() => { label.textContent = orig; }, 2000);
        }
      } catch (_err) {
        window.prompt('Copy this event link:', url);
      }
    });
  }

  // Cancellation modal
  const cancelModal = document.getElementById('cancelModal');
  const cancelForm = document.getElementById('cancelModalForm');
  const cancelTarget = document.getElementById('cancelModalTarget');
  const closeCancelModal = document.getElementById('closeCancelModal');

  window.openCancelModal = function (actionUrl, name, slotNumber) {
    if (!cancelModal || !cancelForm) return;
    cancelForm.action = actionUrl;
    if (cancelTarget) {
      cancelTarget.textContent = `${name} (Slot #${slotNumber})`;
    }
    const reasonInput = cancelForm.querySelector('textarea[name="reason"]');
    if (reasonInput) reasonInput.value = '';
    cancelModal.classList.remove('hidden');
    cancelModal.classList.add('flex');
    if (reasonInput) reasonInput.focus();
  };

  function hideCancelModal() {
    if (!cancelModal) return;
    cancelModal.classList.add('hidden');
    cancelModal.classList.remove('flex');
  }

  if (closeCancelModal) closeCancelModal.addEventListener('click', hideCancelModal);
  if (cancelModal) {
    cancelModal.addEventListener('click', (e) => {
      if (e.target === cancelModal) hideCancelModal();
    });
  }

  // Walk-in registration modal on Event Detail
  const walkinModal = document.getElementById('walkinModal');
  const walkinSlotInput = document.getElementById('walkinSlotNumber');
  const walkinTitle = document.getElementById('walkinModalTitle');
  const openWalkinBtn = document.getElementById('openWalkinBtn');
  const closeWalkinBtn = document.getElementById('closeWalkinModal');

  window.openWalkinModal = function (slotNumber) {
    if (!walkinModal) return;
    if (walkinSlotInput) walkinSlotInput.value = slotNumber || '';
    if (walkinTitle) {
      walkinTitle.textContent = slotNumber
        ? `Register participant for #${slotNumber}`
        : 'Add walk-in participant (auto-assign)';
    }
    walkinModal.classList.remove('hidden');
    walkinModal.classList.add('flex');
  };

  function hideWalkinModal() {
    if (!walkinModal) return;
    walkinModal.classList.add('hidden');
    walkinModal.classList.remove('flex');
  }

  if (openWalkinBtn) openWalkinBtn.addEventListener('click', () => window.openWalkinModal(''));
  if (closeWalkinBtn) closeWalkinBtn.addEventListener('click', hideWalkinModal);
  if (walkinModal) {
    walkinModal.addEventListener('click', (e) => {
      if (e.target === walkinModal) hideWalkinModal();
    });
  }

  // QR share modal
  const qrModal = document.getElementById('qrModal');
  const openQrBtn = document.getElementById('openQrBtn');
  const closeQrBtn = document.getElementById('closeQrModal');
  function hideQrModal() {
    if (!qrModal) return;
    qrModal.classList.add('hidden');
    qrModal.classList.remove('flex');
  }
  if (openQrBtn && qrModal) {
    openQrBtn.addEventListener('click', () => {
      qrModal.classList.remove('hidden');
      qrModal.classList.add('flex');
    });
  }
  if (closeQrBtn) closeQrBtn.addEventListener('click', hideQrModal);
  if (qrModal) {
    qrModal.addEventListener('click', (e) => {
      if (e.target === qrModal) hideQrModal();
    });
  }

  // Slot inspector modal for shared/multi-person slots
  const slotInspectorModal = document.getElementById('slotInspectorModal');
  const slotInspectorTitle = document.getElementById('slotInspectorTitle');
  const slotInspectorList = document.getElementById('slotInspectorList');
  const slotInspectorAssignBtn = document.getElementById('slotInspectorAssignBtn');
  const closeSlotInspectorBtn = document.getElementById('closeSlotInspectorModal');
  const assignmentsEl = document.getElementById('slotAssignmentsData');
  let slotAssignments = {};
  if (assignmentsEl) {
    try {
      slotAssignments = JSON.parse(assignmentsEl.textContent || '{}');
    } catch (_e) {
      slotAssignments = {};
    }
  }
  let inspectedSlotNumber = '';

  function hideSlotInspectorModal() {
    if (!slotInspectorModal) return;
    slotInspectorModal.classList.add('hidden');
    slotInspectorModal.classList.remove('flex');
  }

  window.openSlotInspector = function (slotNumber) {
    if (!slotInspectorModal || !slotInspectorList) return;
    inspectedSlotNumber = String(slotNumber);
    const assignees = slotAssignments[inspectedSlotNumber] || [];
    if (slotInspectorTitle) {
      slotInspectorTitle.textContent = `Slot #${inspectedSlotNumber} (${assignees.length} assigned)`;
    }
    slotInspectorList.innerHTML = '';
    if (!assignees.length) {
      const empty = document.createElement('p');
      empty.className = 'text-sm text-slate-500';
      empty.textContent = 'No active assignments on this slot.';
      slotInspectorList.appendChild(empty);
    } else {
      assignees.forEach((person) => {
        const row = document.createElement('div');
        row.className = 'flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3';

        const info = document.createElement('div');
        info.className = 'min-w-0';
        const nameEl = document.createElement('p');
        nameEl.className = 'truncate text-sm font-semibold text-slate-900';
        nameEl.textContent = person.name;
        const emailEl = document.createElement('p');
        emailEl.className = 'truncate text-xs text-slate-500';
        emailEl.textContent = `${person.email} · ${person.phone}`;
        info.appendChild(nameEl);
        info.appendChild(emailEl);

        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'shrink-0 rounded-lg border border-red-200 bg-white px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50';
        cancelBtn.textContent = 'Cancel';
        cancelBtn.addEventListener('click', () => {
          hideSlotInspectorModal();
          window.openCancelModal(person.cancel_url, person.name, inspectedSlotNumber);
        });

        row.appendChild(info);
        row.appendChild(cancelBtn);
        slotInspectorList.appendChild(row);
      });
    }
    slotInspectorModal.classList.remove('hidden');
    slotInspectorModal.classList.add('flex');
  };

  if (slotInspectorAssignBtn) {
    slotInspectorAssignBtn.addEventListener('click', () => {
      hideSlotInspectorModal();
      window.openWalkinModal(inspectedSlotNumber);
    });
  }
  if (closeSlotInspectorBtn) closeSlotInspectorBtn.addEventListener('click', hideSlotInspectorModal);
  if (slotInspectorModal) {
    slotInspectorModal.addEventListener('click', (e) => {
      if (e.target === slotInspectorModal) hideSlotInspectorModal();
    });
  }

  // Escape closes open modals and sidebar
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      setSidebarOpen(false);
      hideCancelModal();
      hideWalkinModal();
      hideSlotInspectorModal();
      hideQrModal();
    }
  });
})();
