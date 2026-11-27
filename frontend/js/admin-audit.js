/**
 * Admin Audit Logs Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const tbody = document.getElementById('auditLogsBody');
  const searchInput = document.getElementById('logSearchInput');
  const actionFilter = document.getElementById('logActionFilter');

  async function loadLogs() {
    const params = new URLSearchParams({ limit: '100' });
    if (searchInput.value.trim()) params.set('q', searchInput.value.trim());
    if (actionFilter.value) params.set('action', actionFilter.value);

    try {
      const res = await window.SmartVoteAPI.get(`/admin/audit-logs?${params.toString()}`);
      const logs = res.logs || [];
      if (!logs.length) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;">No audit logs match your filter.</td></tr>';
        return;
      }
      tbody.innerHTML = logs.map((l) => `
        <tr>
          <td style="font-size:0.84rem; white-space:nowrap;">${UI.formatDate(l.created_at)}</td>
          <td><strong>${UI.escapeHtml(l.action)}</strong></td>
          <td><span class="badge badge-info">${UI.escapeHtml(l.actor_role)}</span></td>
          <td>${UI.escapeHtml(l.resource_type)} ${l.resource_id ? `<br><small style="color:var(--sv-text-light);">${UI.escapeHtml(l.resource_id)}</small>` : ''}</td>
          <td style="font-size:0.8rem;"><code>${UI.escapeHtml(JSON.stringify(l.details || {}))}</code></td>
          <td style="font-size:0.84rem;">${UI.escapeHtml(l.ip_address || '—')}</td>
        </tr>
      `).join('');
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  searchInput.addEventListener('input', loadLogs);
  actionFilter.addEventListener('change', loadLogs);
  document.getElementById('refreshLogsBtn').addEventListener('click', loadLogs);

  loadLogs();
});
