/**
 * SmartVote Shared UI Utilities
 * Provides XSS-safe escaping, toast notifications, confirm dialogs,
 * loading state helpers, date formatting, and mobile nav controls.
 */
(function () {
  function ensureToastContainer() {
    let container = document.getElementById('sv-toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'sv-toast-container';
      container.className = 'toast-container';
      container.setAttribute('aria-live', 'polite');
      document.body.appendChild(container);
    }
    return container;
  }

  function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showToast(message, type = 'info', duration = 4200) {
    const container = ensureToastContainer();
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
      <div>${escapeHtml(message)}</div>
      <button type="button" aria-label="Close notification" style="background:none;border:none;cursor:pointer;font-size:1.1rem;line-height:1;color:#64748B;">&times;</button>
    `;
    toast.querySelector('button').addEventListener('click', () => toast.remove());
    container.appendChild(toast);
    if (duration > 0) {
      setTimeout(() => toast.remove(), duration);
    }
  }

  function showConfirmModal({ title, message, confirmText = 'Confirm', confirmClass = 'btn-primary' }) {
    return new Promise((resolve) => {
      let backdrop = document.getElementById('sv-confirm-modal');
      if (!backdrop) {
        backdrop = document.createElement('div');
        backdrop.id = 'sv-confirm-modal';
        backdrop.className = 'modal-backdrop';
        backdrop.innerHTML = `
          <div class="modal-dialog" role="dialog" aria-modal="true">
            <div class="modal-header">
              <h3 id="sv-confirm-title" style="margin:0;font-size:1.15rem;"></h3>
              <button type="button" id="sv-confirm-close" class="btn btn-ghost btn-sm">&times;</button>
            </div>
            <div class="modal-body">
              <p id="sv-confirm-message" style="margin:0;"></p>
            </div>
            <div class="modal-footer">
              <button type="button" id="sv-confirm-cancel" class="btn btn-outline">Cancel</button>
              <button type="button" id="sv-confirm-ok" class="btn"></button>
            </div>
          </div>
        `;
        document.body.appendChild(backdrop);
      }

      backdrop.querySelector('#sv-confirm-title').textContent = title || 'Please Confirm';
      backdrop.querySelector('#sv-confirm-message').textContent = message || 'Are you sure you want to continue?';
      const okBtn = backdrop.querySelector('#sv-confirm-ok');
      okBtn.textContent = confirmText;
      okBtn.className = `btn ${confirmClass}`;

      const cleanup = (result) => {
        backdrop.classList.remove('open');
        resolve(result);
      };

      okBtn.onclick = () => cleanup(true);
      backdrop.querySelector('#sv-confirm-cancel').onclick = () => cleanup(false);
      backdrop.querySelector('#sv-confirm-close').onclick = () => cleanup(false);
      backdrop.classList.add('open');
    });
  }

  function setButtonLoading(button, isLoading, loadingText = 'Processing...') {
    if (!button) return;
    if (isLoading) {
      button.dataset.originalText = button.innerHTML;
      button.disabled = true;
      button.innerHTML = `<span class="spinner" style="width:16px;height:16px;border-width:2px;"></span> ${escapeHtml(loadingText)}`;
    } else {
      button.disabled = false;
      if (button.dataset.originalText) {
        button.innerHTML = button.dataset.originalText;
      }
    }
  }

  function renderEmptyState(container, title, subtitle, actionHtml = '') {
    if (!container) return;
    container.innerHTML = `
      <div class="empty-state">
        <div class="icon-box navy" style="margin:0 auto 0.85rem;">&#128499;</div>
        <h3 style="margin-bottom:0.4rem;">${escapeHtml(title)}</h3>
        <p style="max-width:440px;margin:0 auto 1rem;">${escapeHtml(subtitle)}</p>
        ${actionHtml}
      </div>
    `;
  }

  function formatDate(isoString) {
    if (!isoString) return '—';
    const d = new Date(isoString);
    if (Number.isNaN(d.getTime())) return isoString;
    return d.toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  function statusBadge(status) {
    const s = String(status || 'draft').toLowerCase();
    const allowed = ['active', 'scheduled', 'completed', 'draft', 'cancelled'];
    const cls = allowed.includes(s) ? s : 'draft';
    return `<span class="badge badge-${cls}">${escapeHtml(s)}</span>`;
  }

  function initChrome() {
    const mobileBtn = document.querySelector('.mobile-menu-btn');
    const navbar = document.querySelector('.navbar');
    if (mobileBtn && navbar) {
      mobileBtn.addEventListener('click', () => navbar.classList.toggle('mobile-open'));
    }

    const sidebarToggle = document.querySelector('.sidebar-toggle-btn');
    const sidebar = document.querySelector('.sidebar');
    if (sidebarToggle && sidebar) {
      sidebarToggle.addEventListener('click', () => sidebar.classList.toggle('open'));
    }

    document.querySelectorAll('.faq-question').forEach((btn) => {
      btn.addEventListener('click', () => {
        const item = btn.closest('.faq-item');
        if (item) item.classList.toggle('open');
      });
    });
  }

  document.addEventListener('DOMContentLoaded', initChrome);

  window.SmartVoteUI = {
    escapeHtml,
    showToast,
    showConfirmModal,
    setButtonLoading,
    renderEmptyState,
    formatDate,
    statusBadge,
  };
})();
