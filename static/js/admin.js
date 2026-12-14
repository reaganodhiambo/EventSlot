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

  // Escape closes open modals and sidebar
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      setSidebarOpen(false);
      hideCancelModal();
      hideWalkinModal();
      hideQrModal();
    }
  });
})();
