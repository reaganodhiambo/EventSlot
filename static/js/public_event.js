(function () {
  const root = document.getElementById('publicEventApp');
  if (!root) return;

  const token = root.dataset.token;
  const registerUrl = root.dataset.registerUrl;
  const availabilityUrl = root.dataset.availabilityUrl;
  let isOpen = root.dataset.isOpen === 'true';

  const modal = document.getElementById('modal');
  const form = document.getElementById('registrationForm');
  const errorBox = document.getElementById('formError');
  const submitBtn = document.getElementById('submitButton');
  const slotInput = document.getElementById('slotNumber');
  const modalTitle = document.getElementById('modalTitle');
  const closeModalBtn = document.getElementById('closeModal');
  const autoButton = document.getElementById('autoButton');
  const availableCountEl = document.getElementById('availableCount');
  const registeredCountEl = document.getElementById('registeredCount');
  const statusBadgeEl = document.getElementById('eventStatusBadge');
  const toastEl = document.getElementById('toast');
  const slotSearchInput = document.getElementById('slotSearchInput');
  const filterAllBtn = document.getElementById('filterAllSlots');
  const filterAvailBtn = document.getElementById('filterAvailableSlots');

  const slotCards = new Map();
  document.querySelectorAll('.slot-card').forEach((card) => {
    slotCards.set(Number(card.dataset.number), card);
  });

  let showAvailableOnly = false;
  let toastTimer = null;

  function showToast(message) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.remove('hidden');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastEl.classList.add('hidden');
    }, 3500);
  }

  function applySlotFilters() {
    const query = slotSearchInput ? slotSearchInput.value.trim() : '';
    slotCards.forEach((card, num) => {
      const isAvailable = card.dataset.status === 'available';
      const matchesStatus = !showAvailableOnly || isAvailable;
      const matchesQuery = !query || String(num).includes(query);
      card.classList.toggle('hidden', !(matchesStatus && matchesQuery));
    });
  }

  if (slotSearchInput) {
    slotSearchInput.addEventListener('input', applySlotFilters);
  }

  if (filterAllBtn && filterAvailBtn) {
    filterAllBtn.addEventListener('click', () => {
      showAvailableOnly = false;
      filterAllBtn.classList.add('bg-indigo-600', 'text-white');
      filterAllBtn.classList.remove('bg-slate-100', 'text-slate-700');
      filterAvailBtn.classList.remove('bg-indigo-600', 'text-white');
      filterAvailBtn.classList.add('bg-slate-100', 'text-slate-700');
      applySlotFilters();
    });
    filterAvailBtn.addEventListener('click', () => {
      showAvailableOnly = true;
      filterAvailBtn.classList.add('bg-indigo-600', 'text-white');
      filterAvailBtn.classList.remove('bg-slate-100', 'text-slate-700');
      filterAllBtn.classList.remove('bg-indigo-600', 'text-white');
      filterAllBtn.classList.add('bg-slate-100', 'text-slate-700');
      applySlotFilters();
    });
  }

  function openModal(number) {
    if (!isOpen) {
      showToast('Registration is currently closed for this event.');
      return;
    }
    slotInput.value = number || '';
    modalTitle.textContent = number ? `Reserve number #${number}` : 'Automatic assignment';
    errorBox.classList.add('hidden');
    errorBox.textContent = '';
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    const firstInput = form.querySelector('input[name="full_name"]');
    if (firstInput) firstInput.focus();
  }

  function closeModal() {
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  slotCards.forEach((card, num) => {
    card.addEventListener('click', () => {
      if (card.disabled) return;
      openModal(num);
    });
  });

  if (autoButton) {
    autoButton.addEventListener('click', () => openModal(''));
  }
  if (closeModalBtn) {
    closeModalBtn.addEventListener('click', closeModal);
  }
  if (modal) {
    modal.addEventListener('click', (e) => {
      if (e.target === modal) closeModal();
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && modal && !modal.classList.contains('hidden')) {
      closeModal();
    }
  });

  if (form) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      submitBtn.disabled = true;
      submitBtn.textContent = 'Reserving...';
      errorBox.classList.add('hidden');

      const data = new FormData(form);
      try {
        const response = await fetch(registerUrl || `/events/${token}/register/`, {
          method: 'POST',
          body: data,
          headers: { 'X-CSRFToken': data.get('csrfmiddlewaretoken') },
        });
        const result = await response.json();
        if (!response.ok) {
          const fieldErrors = Object.values(result.errors || {})
            .flat()
            .map((v) => v.message)
            .join(' ');
          errorBox.textContent = result.message || fieldErrors || 'Unable to complete registration.';
          errorBox.classList.remove('hidden');
          submitBtn.disabled = false;
          submitBtn.textContent = 'Complete Registration';
          refreshAvailability();
          return;
        }
        window.location.href = result.redirect_url;
      } catch (_err) {
        errorBox.textContent = 'Network error while reserving your slot. Please try again.';
        errorBox.classList.remove('hidden');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Complete Registration';
      }
    });
  }

  const AVAILABLE_CLASS =
    'slot-card aspect-square rounded-xl border border-emerald-200 bg-emerald-50 text-emerald-700 text-sm font-bold transition hover:-translate-y-0.5 hover:border-emerald-400 hover:bg-emerald-100';
  const TAKEN_CLASS =
    'slot-card aspect-square cursor-not-allowed rounded-xl border border-slate-200 bg-slate-100 text-slate-400 text-sm font-bold';

  async function refreshAvailability() {
    if (document.hidden) return;
    try {
      const response = await fetch(availabilityUrl || `/events/${token}/availability/`, {
        headers: { Accept: 'application/json' },
      });
      if (!response.ok) return;
      const data = await response.json();

      isOpen = Boolean(data.is_open);
      if (availableCountEl) availableCountEl.textContent = data.available;
      if (registeredCountEl) registeredCountEl.textContent = data.registered;
      if (statusBadgeEl && data.event_status) {
        statusBadgeEl.textContent =
          data.event_status.charAt(0).toUpperCase() + data.event_status.slice(1);
      }

      if (autoButton) {
        autoButton.disabled = !isOpen || data.available === 0;
        autoButton.classList.toggle('opacity-50', autoButton.disabled);
        autoButton.classList.toggle('cursor-not-allowed', autoButton.disabled);
      }

      const selectedNumber = slotInput ? Number(slotInput.value) : null;
      for (const slot of data.slots || []) {
        const card = slotCards.get(slot.number);
        if (!card) continue;
        const prevStatus = card.dataset.status;
        card.dataset.status = slot.status;
        if (slot.status === 'taken' || !isOpen) {
          card.disabled = true;
          card.className = slot.status === 'taken' ? TAKEN_CLASS : `${TAKEN_CLASS} opacity-60`;
          if (prevStatus === 'available' && slot.status === 'taken' && selectedNumber === slot.number) {
            showToast(`Slot #${slot.number} was just reserved by someone else.`);
          }
        } else {
          card.disabled = false;
          card.className = AVAILABLE_CLASS;
        }
      }
      applySlotFilters();
    } catch (_err) {
      // Ignore transient network errors during background polling
    }
  }

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshAvailability();
  });

  setInterval(refreshAvailability, 5000);
})();
