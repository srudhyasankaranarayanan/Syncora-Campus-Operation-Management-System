/* SYNCORA Full-Stack REST API Sync Client */
(function () {
  const SYNC_KEYS = [
    'latecomers',
    'hallBookings',
    'gatePasses',
    'events',
    'complaints',
    'inquiries',
    'notifications'
  ];

  async function loadStateFromBackend() {
    if (window.location.protocol !== 'http:' && window.location.protocol !== 'https:') return;
    try {
      const res = await fetch('/api/state', { headers: { Accept: 'application/json' } });
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.ok && data.state) {
        let hydrated = false;
        SYNC_KEYS.forEach((k) => {
          if (Array.isArray(data.state[k]) && data.state[k].length > 0) {
            state[k] = data.state[k];
            hydrated = true;
          }
        });
        state.backendOnline = true;
        if (!hydrated) {
          await syncStateToBackend();
        }
        if (typeof renderNotifications === 'function') renderNotifications();
        if (state.currentUser && typeof renderActiveModule === 'function') renderActiveModule();
      }
    } catch (err) {
      console.warn('SYNCORA backend offline — running in local mode:', err);
    }
  }

  async function syncStateToBackend() {
    if (!state.backendOnline) return;
    try {
      const payload = {};
      SYNC_KEYS.forEach((k) => {
        if (Array.isArray(state[k])) payload[k] = state[k];
      });
      await fetch('/api/state', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
    } catch (err) {
      console.warn('SYNCORA sync failed:', err);
    }
  }

  window.syncStateToBackend = syncStateToBackend;
  window.addEventListener('DOMContentLoaded', loadStateFromBackend);
})();
