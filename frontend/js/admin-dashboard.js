/**
 * Admin Dashboard Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  let activityChart = null;

  try {
    const data = await window.SmartVoteAPI.get('/admin/dashboard');
    const s = data.stats || {};

    document.getElementById('statVoters').textContent = s.total_voters ?? 0;
    document.getElementById('statElections').textContent = s.total_elections ?? 0;
    document.getElementById('statActive').textContent = s.active_elections ?? 0;
    document.getElementById('statCompleted').textContent = s.completed_elections ?? 0;
    document.getElementById('statCandidates').textContent = s.total_candidates ?? 0;
    document.getElementById('statVotes').textContent = s.total_votes_cast ?? 0;
    document.getElementById('statTurnout').textContent = `Participation index: ${s.turnout_percentage ?? 0}%`;

    // Render Activity Chart
    const canvas = document.getElementById('adminActivityChart');
    if (canvas && window.Chart) {
      const items = data.chart || [];
      if (activityChart) activityChart.destroy();
      activityChart = new Chart(canvas, {
        type: 'bar',
        data: {
          labels: items.map((i) => i.title.length > 22 ? `${i.title.slice(0, 22)}...` : i.title),
          datasets: [{
            label: 'Ballots Cast',
            data: items.map((i) => i.votes),
            backgroundColor: '#2563EB',
            borderRadius: 8,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }

    // Render Recent Activity
    const actList = document.getElementById('recentActivityList');
    const logs = data.recent_activity || [];
    if (!logs.length) {
      UI.renderEmptyState(actList, 'No Activity Yet', 'Security and election actions will appear here.');
    } else {
      actList.innerHTML = logs.map((l) => `
        <div style="display:flex; justify-content:space-between; gap:0.75rem; padding:0.65rem 0.85rem; background:var(--sv-bg); border-radius:8px; font-size:0.86rem;">
          <div>
            <strong>${UI.escapeHtml(l.action)}</strong>
            <div style="color:var(--sv-text-light); font-size:0.78rem;">Role: ${UI.escapeHtml(l.actor_role)} &middot; ${UI.escapeHtml(l.resource_type)}</div>
          </div>
          <span style="color:var(--sv-text-light); font-size:0.78rem; white-space:nowrap;">${UI.formatDate(l.created_at)}</span>
        </div>
      `).join('');
    }

    // Render Recent Elections Table
    const tbody = document.getElementById('recentElectionsBody');
    const elections = data.recent_elections || [];
    if (!elections.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;">No elections created yet.</td></tr>';
    } else {
      tbody.innerHTML = elections.map((e) => `
        <tr>
          <td><strong>${UI.escapeHtml(e.title)}</strong></td>
          <td>${UI.escapeHtml(e.category || 'General')}</td>
          <td style="font-size:0.84rem;">${UI.formatDate(e.starts_at)} &rarr; ${UI.formatDate(e.ends_at)}</td>
          <td>${UI.statusBadge(e.status)}</td>
          <td>${e.results_published ? '<span class="badge badge-success">Published</span>' : '<span class="badge badge-draft">Unpublished</span>'}</td>
          <td>
            <a href="manage-candidates.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-outline btn-sm">Candidates</a>
            <a href="results-management.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-ghost btn-sm">Results</a>
          </td>
        </tr>
      `).join('');
    }
  } catch (err) {
    UI.showToast(err.message || 'Failed to load dashboard summary.', 'error');
  }
});
