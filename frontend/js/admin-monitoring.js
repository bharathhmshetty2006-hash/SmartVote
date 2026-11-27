/**
 * Admin Election Monitoring & Cross-Election Comparison Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const selectEl = document.getElementById('monitorElectionSelect');
  let barChart = null;
  let compareChart = null;

  async function loadSelectedElection(electionId) {
    if (!electionId) return;
    try {
      const res = await window.SmartVoteAPI.get(`/results/${electionId}`);
      document.getElementById('monEligible').textContent = res.eligible_voters ?? 0;
      document.getElementById('monCast').textContent = res.total_votes ?? 0;
      document.getElementById('monTurnout').textContent = `${res.turnout_percentage ?? 0}%`;
      document.getElementById('monStatus').innerHTML = UI.statusBadge(res.election?.status || 'active');

      const canvas = document.getElementById('monitorBarChart');
      if (canvas && window.Chart) {
        const candidates = res.candidates || [];
        if (barChart) barChart.destroy();
        barChart = new Chart(canvas, {
          type: 'bar',
          data: {
            labels: candidates.map((c) => c.full_name),
            datasets: [{
              label: 'Votes',
              data: candidates.map((c) => c.vote_count),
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
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  async function loadComparisons() {
    try {
      const res = await window.SmartVoteAPI.get('/results/comparison');
      const items = res.comparisons || [];
      selectEl.innerHTML = items.map((i) => `<option value="${UI.escapeHtml(i.election_id)}">${UI.escapeHtml(i.title)} (${UI.escapeHtml(i.status)})</option>`).join('');

      const canvas = document.getElementById('monitorCompareChart');
      if (canvas && window.Chart) {
        if (compareChart) compareChart.destroy();
        compareChart = new Chart(canvas, {
          type: 'bar',
          data: {
            labels: items.map((i) => i.title.length > 18 ? `${i.title.slice(0, 18)}...` : i.title),
            datasets: [
              { label: 'Votes Cast', data: items.map((i) => i.total_votes), backgroundColor: '#14213D', borderRadius: 6 },
              { label: 'Turnout %', data: items.map((i) => i.turnout_percentage), backgroundColor: '#06B6D4', borderRadius: 6 },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: true } },
          },
        });
      }

      if (items.length) {
        await loadSelectedElection(selectEl.value);
      }
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  selectEl.addEventListener('change', () => loadSelectedElection(selectEl.value));
  document.getElementById('refreshMonitorBtn').addEventListener('click', loadComparisons);

  loadComparisons();
});
