/**
 * Voter Profile Page Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['voter', 'election_admin', 'super_admin']);
  if (!user) return;

  document.getElementById('vpName').value = user.full_name || '';
  document.getElementById('vpEmail').value = user.email || '';
  document.getElementById('vpDept').value = user.department || '';
  document.getElementById('vpOrg').value = user.organization || '';
  document.getElementById('vpPhone').value = user.phone || '';

  const form = document.getElementById('voterProfileForm');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = form.querySelector('button[type="submit"]');
    window.SmartVoteUI.setButtonLoading(btn, true, 'Saving...');
    try {
      const res = await window.SmartVoteAPI.put('/users/profile', {
        full_name: document.getElementById('vpName').value.trim(),
        department: document.getElementById('vpDept').value.trim(),
        organization: document.getElementById('vpOrg').value.trim(),
        phone: document.getElementById('vpPhone').value.trim(),
      });
      window.SmartVoteAPI.setSession(window.SmartVoteAPI.getToken(), res.profile);
      window.SmartVoteAuth.hydrateUserChrome(res.profile);
      window.SmartVoteUI.showToast('Profile updated successfully.', 'success');
    } catch (err) {
      window.SmartVoteUI.showToast(err.message, 'error');
    } finally {
      window.SmartVoteUI.setButtonLoading(btn, false);
    }
  });
});
