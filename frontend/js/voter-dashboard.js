/**
 * Voter Dashboard Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['voter', 'election_admin', 'super_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const activeContainer = document.getElementById('voterActiveList');
  const notifContainer = document.getElementById('voterNotificationsList');

  async function loadDashboard() {
    try {
      const [elRes, histRes, notifRes] = await Promise.all([
        window.SmartVoteAPI.get('/elections'),
        window.SmartVoteAPI.get('/voting/history'),
        window.SmartVoteAPI.get('/voting/notifications'),
      ]);

      const elections = elRes.elections || [];
      const history = histRes.history || [];
      const votedSet = new Set(history.map((h) => h.election_id));

      const active = elections.filter((e) => e.status === 'active');
      const upcoming = elections.filter((e) => e.status === 'scheduled');
      const completed = elections.filter((e) => e.status === 'completed');

      document.getElementById('vStatActive').textContent = active.length;
      document.getElementById('vStatUpcoming').textContent = upcoming.length;
      document.getElementById('vStatVoted').textContent = history.length;
      document.getElementById('vStatCompleted').textContent = completed.length;

      const visible = [...active, ...upcoming].slice(0, 6);
      if (!visible.length) {
        UI.renderEmptyState(activeContainer, 'No Active or Upcoming Elections', 'Check back soon or browse completed results.');
      } else {
        activeContainer.innerHTML = visible.map((e) => {
          const voted = votedSet.has(e.id);
          return `
            <div class="card" style="padding:1rem; background:var(--sv-bg);">
              <div style="display:flex; justify-content:space-between; gap:0.5rem; align-items:start; margin-bottom:0.4rem;">
                <strong>${UI.escapeHtml(e.title)}</strong>
                ${UI.statusBadge(e.status)}
              </div>
              <div style="font-size:0.82rem; color:var(--sv-text-light); margin-bottom:0.75rem;">
                Closes: ${UI.formatDate(e.ends_at)}
              </div>
              <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
                ${voted
                  ? '<span class="badge badge-success">&#10004; Voted</span>'
                  : (e.status === 'active'
                      ? `<a href="voting.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-primary btn-sm">Vote Now</a>`
                      : '<span class="badge badge-scheduled">Opens Soon</span>')}
                <a href="election-details.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-ghost btn-sm">Details &rarr;</a>
              </div>
            </div>
          `;
        }).join('');
      }

      const notifs = notifRes.notifications || [];
      if (!notifs.length) {
        UI.renderEmptyState(notifContainer, 'All Caught Up', 'Election alerts and reminders will appear here.');
      } else {
        notifContainer.innerHTML = notifs.map((n) => `
          <div style="padding:0.75rem 0.9rem; border-radius:8px; border:1px solid var(--sv-border); background:${n.is_read ? '#FFF' : 'var(--sv-blue-soft)'};">
            <div style="font-weight:600; font-size:0.9rem;">${UI.escapeHtml(n.title)}</div>
            <div style="font-size:0.84rem; color:var(--sv-text-muted);">${UI.escapeHtml(n.message)}</div>
            <div style="font-size:0.75rem; color:var(--sv-text-light); margin-top:0.25rem;">${UI.formatDate(n.created_at)}</div>
          </div>
        `).join('');
      }
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  document.getElementById('markAllReadBtn').addEventListener('click', async () => {
    try {
      await window.SmartVoteAPI.put('/voting/notifications/read-all', {});
      UI.showToast('Notifications marked as read.', 'success');
      loadDashboard();
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  });

  loadDashboard();
});
