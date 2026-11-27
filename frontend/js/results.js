/**
 * Shared Election Results & Analytics Controller
 * Supports:
 *   - admin/results-management.html (Admin tally, publish, PDF/Excel export)
 *   - results/published-results.html (Public published elections list)
 *   - results/election-results.html (Public/voter certified result viewer)
 */
document.addEventListener('DOMContentLoaded', async () => {
  const UI = window.SmartVoteUI;
  const params = new URLSearchParams(window.location.search);
  const initialElectionId = params.get('election_id');
  const CHART_COLORS = ['#2563EB', '#06B6D4', '#14213D', '#16A34A', '#F59E0B', '#DC2626', '#7C3AED'];

  let barChart = null;
  let pieChart = null;

  function renderResultsView(res) {
    document.getElementById('resTotalVotes').textContent = res.total_votes ?? 0;
    document.getElementById('resEligible').textContent = res.eligible_voters ?? 0;
    document.getElementById('resTurnout').textContent = `${res.turnout_percentage ?? 0}%`;

    const pubEl = document.getElementById('resPublished');
    if (pubEl) {
      pubEl.innerHTML = res.election?.results_published
        ? '<span class="badge badge-success">Published</span>'
        : '<span class="badge badge-warning">Unpublished</span>';
    }

    const titleEl = document.getElementById('pubElectionTitle');
    const descEl = document.getElementById('pubElectionDesc');
    if (titleEl && res.election) titleEl.textContent = res.election.title;
    if (descEl && res.election) descEl.textContent = res.election.description || 'Official election tally.';

    const banner = document.getElementById('winnerBanner');
    if (banner) {
      if (res.winner && res.total_votes > 0) {
        banner.className = 'alert alert-success';
        banner.style.display = 'block';
        banner.innerHTML = `<strong>${res.election?.results_published ? 'Official Winner' : 'Current Leader'}:</strong> ${UI.escapeHtml(res.winner.full_name)} with <strong>${res.winner.vote_count}</strong> votes (${res.winner.vote_percentage}%).`;
      } else if (res.is_tie && res.total_votes > 0) {
        banner.className = 'alert alert-info';
        banner.style.display = 'block';
        banner.textContent = 'Top candidates are currently tied in vote count.';
      } else {
        banner.style.display = 'none';
      }
    }

    const candidates = res.candidates || [];
    const tbody = document.getElementById('resultsTableBody');
    if (tbody) {
      if (!candidates.length) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;">No candidates in this election.</td></tr>';
      } else {
        tbody.innerHTML = candidates.map((c, idx) => `
          <tr>
            <td><strong>#${idx + 1}</strong></td>
            <td><strong>${UI.escapeHtml(c.full_name)}</strong></td>
            <td>${UI.escapeHtml(c.department || c.organization || '—')}</td>
            <td><strong>${c.vote_count}</strong></td>
            <td>${c.vote_percentage}%</td>
          </tr>
        `).join('');
      }
    }

    const barCanvas = document.getElementById('resultsBarChart');
    const pieCanvas = document.getElementById('resultsPieChart');
    if (window.Chart && barCanvas && pieCanvas) {
      const labels = candidates.map((c) => c.full_name);
      const votes = candidates.map((c) => c.vote_count);
      const colors = candidates.map((_, idx) => CHART_COLORS[idx % CHART_COLORS.length]);

      if (barChart) barChart.destroy();
      barChart = new Chart(barCanvas, {
        type: 'bar',
        data: { labels, datasets: [{ label: 'Votes', data: votes, backgroundColor: colors, borderRadius: 8 }] },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });

      if (pieChart) pieChart.destroy();
      pieChart = new Chart(pieCanvas, {
        type: 'pie',
        data: { labels, datasets: [{ data: votes, backgroundColor: colors }] },
        options: { responsive: true, maintainAspectRatio: false },
      });
    }
  }

  // 1. Admin Results Management Page
  const adminSelect = document.getElementById('resultsElectionSelect');
  if (adminSelect) {
    const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
    if (!user) return;

    async function loadAdminResults(id) {
      if (!id) return;
      try {
        const res = await window.SmartVoteAPI.get(`/results/${id}`);
        renderResultsView(res);
      } catch (err) {
        UI.showToast(err.message, 'error');
      }
    }

    try {
      const elRes = await window.SmartVoteAPI.get('/elections');
      const list = elRes.elections || [];
      adminSelect.innerHTML = list.map((e) => `<option value="${UI.escapeHtml(e.id)}">${UI.escapeHtml(e.title)} (${UI.escapeHtml(e.status)})</option>`).join('');
      if (initialElectionId) adminSelect.value = initialElectionId;
      if (adminSelect.value) await loadAdminResults(adminSelect.value);
    } catch (err) {
      UI.showToast(err.message, 'error');
    }

    adminSelect.addEventListener('change', () => loadAdminResults(adminSelect.value));

    document.getElementById('publishResultsBtn').addEventListener('click', async () => {
      const id = adminSelect.value;
      if (!id) return;
      const ok = await UI.showConfirmModal({
        title: 'Publish Official Election Results',
        message: 'Publishing makes these results visible to all voters and the public. Continue?',
        confirmText: 'Publish Results',
        confirmClass: 'btn-success',
      });
      if (!ok) return;
      try {
        const res = await window.SmartVoteAPI.post(`/results/${id}/publish`, {});
        UI.showToast(res.message, 'success');
        if (res.results) renderResultsView(res.results);
      } catch (err) {
        UI.showToast(err.message, 'error');
      }
    });

    async function downloadReport(fmt) {
      const id = adminSelect.value;
      if (!id) return;
      try {
        const resp = await window.SmartVoteAPI.download(`/reports/election/${id}?format=${fmt}`);
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `smartvote-report-${id.slice(0, 8)}.${fmt}`;
        a.click();
        URL.revokeObjectURL(url);
        UI.showToast(`${fmt.toUpperCase()} report downloaded.`, 'success');
      } catch (err) {
        UI.showToast(err.message, 'error');
      }
    }

    document.getElementById('exportPdfBtn').addEventListener('click', () => downloadReport('pdf'));
    document.getElementById('exportExcelBtn').addEventListener('click', () => downloadReport('xlsx'));
    return;
  }

  // 2. Public Published Results Directory
  const pubGrid = document.getElementById('publishedResultsGrid');
  if (pubGrid) {
    try {
      const res = await window.SmartVoteAPI.get('/results/published');
      const list = res.elections || [];
      if (!list.length) {
        UI.renderEmptyState(pubGrid, 'No Published Results Yet', 'Certified election results will appear here once published by an administrator.');
        return;
      }
      pubGrid.innerHTML = list.map((e) => `
        <article class="card card-hover">
          <div style="display:flex; justify-content:space-between; align-items:start; gap:0.5rem; margin-bottom:0.5rem;">
            <h3 style="margin:0;">${UI.escapeHtml(e.title)}</h3>
            <span class="badge badge-success">Published</span>
          </div>
          <p style="font-size:0.9rem;">${UI.escapeHtml(e.description || '')}</p>
          <p style="font-size:0.82rem; color:var(--sv-text-light);">Published: ${UI.formatDate(e.published_at || e.ends_at)}</p>
          <a href="election-results.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-primary btn-sm">View Certified Tally</a>
        </article>
      `).join('');
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
    return;
  }

  // 3. Public Single Election Results Page
  if (document.getElementById('resultsBarChart')) {
    if (!initialElectionId) {
      window.location.href = 'published-results.html';
      return;
    }
    try {
      const res = await window.SmartVoteAPI.get(`/results/${initialElectionId}`);
      renderResultsView(res);
    } catch (err) {
      UI.showToast(err.message, 'error');
      const tbody = document.getElementById('resultsTableBody');
      if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;">${UI.escapeHtml(err.message)}</td></tr>`;
    }
  }
});
