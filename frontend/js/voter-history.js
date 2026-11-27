/**
 * Voter Participation History Controller (voting-history.html)
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['voter', 'election_admin', 'super_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const tbody = document.getElementById('votingHistoryBody');

  try {
    const res = await window.SmartVoteAPI.get('/voting/history');
    const history = res.history || [];
    if (!history.length) {
      tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;">You have not voted in any elections yet.</td></tr>';
      return;
    }

    tbody.innerHTML = history.map((h) => `
      <tr>
        <td><strong>${UI.escapeHtml(h.election_title)}</strong></td>
        <td><code>${UI.escapeHtml(h.receipt_code)}</code></td>
        <td>${UI.formatDate(h.voted_at)}</td>
        <td>
          ${UI.statusBadge(h.election_status)}
          ${h.results_published ? `<a href="../results/election-results.html?election_id=${encodeURIComponent(h.election_id)}" class="btn btn-ghost btn-sm">View Results</a>` : ''}
        </td>
      </tr>
    `).join('');
  } catch (err) {
    UI.showToast(err.message, 'error');
  }
});
