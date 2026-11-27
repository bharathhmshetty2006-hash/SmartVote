/**
 * SmartVote Client-Side UX Navigation & Auth State Helper
 * Note: Authoritative authorization is always enforced on the Flask backend.
 */
(function () {
  function getRelativeRoot() {
    const path = window.location.pathname.replace(/\\/g, '/');
    if (path.includes('/admin/') || path.includes('/voter/') || path.includes('/results/') || path.includes('/dashboard/')) {
      return '../';
    }
    return './';
  }

  async function requireAuth(allowedRoles = []) {
    const root = getRelativeRoot();
    const token = window.SmartVoteAPI.getToken();
    if (!token) {
      window.location.href = `${root}login.html`;
      return null;
    }
    let user = window.SmartVoteAPI.getUser();
    try {
      const res = await window.SmartVoteAPI.get('/users/profile');
      if (res && res.profile) {
        user = res.profile;
        window.SmartVoteAPI.setSession(token, user);
      }
    } catch (err) {
      if (err.status === 401) {
        window.SmartVoteAPI.clearSession();
        window.location.href = `${root}login.html`;
        return null;
      }
    }

    if (allowedRoles.length && user && !allowedRoles.includes(user.role)) {
      window.SmartVoteUI.showToast('You do not have permission to access this area.', 'error');
      window.location.href = user.role === 'voter'
        ? `${root}voter/voter-dashboard.html`
        : `${root}admin/admin-dashboard.html`;
      return null;
    }

    hydrateUserChrome(user);
    return user;
  }

  function hydrateUserChrome(user) {
    if (!user) return;
    document.querySelectorAll('[data-user-name]').forEach((el) => {
      el.textContent = user.full_name || user.email || 'User';
    });
    document.querySelectorAll('[data-user-role]').forEach((el) => {
      el.textContent = String(user.role || 'voter').replace('_', ' ');
    });
    document.querySelectorAll('[data-user-initials]').forEach((el) => {
      const name = (user.full_name || user.email || 'U').trim();
      const parts = name.split(/\s+/);
      el.textContent = (parts[0][0] + (parts[1]?.[0] || '')).toUpperCase();
    });
  }

  function bindLogoutButtons() {
    const root = getRelativeRoot();
    document.querySelectorAll('[data-action="logout"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          await window.SmartVoteAPI.post('/auth/logout', {});
        } catch {
          // Proceed with local session clear even if token already expired
        }
        window.SmartVoteAPI.clearSession();
        window.location.href = `${root}login.html`;
      });
    });
  }

  document.addEventListener('DOMContentLoaded', bindLogoutButtons);

  window.SmartVoteAuth = {
    requireAuth,
    hydrateUserChrome,
    getRelativeRoot,
  };
})();
