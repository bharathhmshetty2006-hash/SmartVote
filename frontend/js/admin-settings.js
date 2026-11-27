/**
 * Admin Settings, Health Check & Database Backup Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  document.getElementById('adminFullName').value = user.full_name || '';
  document.getElementById('adminDepartment').value = user.department || '';

  try {
    const health = await window.SmartVoteAPI.get('/health');
    const badge = document.getElementById('healthBadge');
    badge.textContent = health.supabase_configured ? 'Connected' : 'Check .env';
    badge.className = `badge ${health.supabase_configured ? 'badge-active' : 'badge-warning'}`;
  } catch {
    const badge = document.getElementById('healthBadge');
    badge.textContent = 'Offline';
    badge.className = 'badge badge-danger';
  }

  document.getElementById('adminProfileForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const res = await window.SmartVoteAPI.put('/users/profile', {
        full_name: document.getElementById('adminFullName').value.trim(),
        department: document.getElementById('adminDepartment').value.trim(),
      });
      window.SmartVoteAPI.setSession(window.SmartVoteAPI.getToken(), res.profile);
      window.SmartVoteAuth.hydrateUserChrome(res.profile);
      UI.showToast('Admin profile saved.', 'success');
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  });

  const backupBtn = document.getElementById('downloadBackupBtn');
  if (user.role !== 'super_admin') {
    backupBtn.disabled = true;
    backupBtn.title = 'Only Super Admins can export full system backups.';
  } else {
    backupBtn.addEventListener('click', async () => {
      try {
        const snapshot = await window.SmartVoteAPI.get('/admin/backup');
        const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `smartvote-backup-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
        UI.showToast('Database backup exported.', 'success');
      } catch (err) {
        UI.showToast(err.message, 'error');
      }
    });
  }
});
