/**
 * Secure Voting Booth Controller (voting.html)
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['voter', 'election_admin', 'super_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const electionId = new URLSearchParams(window.location.search).get('election_id');
  if (!electionId) {
    window.location.href = 'available-elections.html';
    return;
  }

  const grid = document.getElementById('votingCandidatesGrid');
  const banner = document.getElementById('votingStatusBanner');
  const selectedLabel = document.getElementById('selectedCandidateLabel');
  const reviewBtn = document.getElementById('reviewVoteBtn');
  const confirmModal = document.getElementById('voteConfirmModal');
  const submitFinalBtn = document.getElementById('submitFinalVoteBtn');

  let selectedCandidate = null;
  let candidates = [];

  function fallbackAvatar(name) {
    const initials = encodeURIComponent((name || 'C').slice(0, 2).toUpperCase());
    return `data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 140"><rect width="200" height="140" fill="%2314213D"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" fill="%2306B6D4" font-family="Inter,sans-serif" font-size="44" font-weight="700">${initials}</text></svg>`;
  }

  try {
    const [detRes, eligRes] = await Promise.all([
      window.SmartVoteAPI.get(`/elections/${electionId}`),
      window.SmartVoteAPI.get(`/voting/eligibility/${electionId}`),
    ]);

    const election = detRes.election;
    candidates = detRes.candidates || [];
    document.getElementById('votingElectionTitle').textContent = election.title;
    document.getElementById('votingElectionMeta').textContent = `Voting closes ${UI.formatDate(election.ends_at)}. Select one candidate below.`;

    if (!eligRes.can_vote) {
      banner.className = 'alert alert-warning';
      banner.innerHTML = `<strong>Voting Unavailable:</strong> ${UI.escapeHtml(eligRes.reason)}`;
      grid.innerHTML = '';
      reviewBtn.disabled = true;
      return;
    }

    if (!candidates.length) {
      UI.renderEmptyState(grid, 'No Candidates Available', 'Voting cannot proceed until candidates are configured.');
      return;
    }

    grid.innerHTML = candidates.map((c) => `
      <article class="candidate-card" data-cid="${UI.escapeHtml(c.id)}" style="cursor:pointer;">
        <img class="candidate-photo" src="${UI.escapeHtml(c.photo_url || fallbackAvatar(c.full_name))}" alt="${UI.escapeHtml(c.full_name)}" />
        <div class="candidate-body">
          <h3 style="margin-bottom:0.25rem;">${UI.escapeHtml(c.full_name)}</h3>
          <div style="font-size:0.84rem; color:var(--sv-blue); font-weight:600; margin-bottom:0.5rem;">
            ${UI.escapeHtml(c.organization || 'Independent')} ${c.department ? `&middot; ${UI.escapeHtml(c.department)}` : ''}
          </div>
          <p style="font-size:0.88rem;">${UI.escapeHtml(c.description || '')}</p>
          <div class="candidate-actions">
            <button type="button" class="btn btn-outline btn-sm btn-block select-cand-btn">Select Candidate</button>
          </div>
        </div>
      </article>
    `).join('');

    grid.querySelectorAll('.candidate-card').forEach((card) => {
      card.addEventListener('click', () => {
        grid.querySelectorAll('.candidate-card').forEach((c) => {
          c.classList.remove('selected');
          c.querySelector('.select-cand-btn').textContent = 'Select Candidate';
          c.querySelector('.select-cand-btn').className = 'btn btn-outline btn-sm btn-block select-cand-btn';
        });
        card.classList.add('selected');
        const btn = card.querySelector('.select-cand-btn');
        btn.textContent = 'Selected ✓';
        btn.className = 'btn btn-primary btn-sm btn-block select-cand-btn';

        selectedCandidate = candidates.find((item) => item.id === card.dataset.cid);
        selectedLabel.textContent = selectedCandidate ? selectedCandidate.full_name : 'None selected';
        reviewBtn.disabled = !selectedCandidate;
      });
    });
  } catch (err) {
    UI.showToast(err.message, 'error');
  }

  const closeConfirm = () => confirmModal.classList.remove('open');
  document.getElementById('closeVoteConfirm').onclick = closeConfirm;
  document.getElementById('cancelVoteConfirm').onclick = closeConfirm;

  reviewBtn.addEventListener('click', () => {
    if (!selectedCandidate) return;
    document.getElementById('confirmCandName').textContent = selectedCandidate.full_name;
    document.getElementById('confirmCandMeta').textContent =
      `${selectedCandidate.organization || 'Independent'}${selectedCandidate.department ? ` • ${selectedCandidate.department}` : ''}`;
    confirmModal.classList.add('open');
  });

  submitFinalBtn.addEventListener('click', async () => {
    if (!selectedCandidate) return;
    UI.setButtonLoading(submitFinalBtn, true, 'Recording ballot...');
    try {
      const res = await window.SmartVoteAPI.post('/voting/cast', {
        election_id: electionId,
        candidate_id: selectedCandidate.id,
      });
      // Store only non-revealing participation receipt for confirmation screen display
      sessionStorage.setItem('smartvote_last_receipt', JSON.stringify(res.receipt));
      window.location.href = 'vote-confirmation.html';
    } catch (err) {
      closeConfirm();
      UI.showToast(err.message, 'error');
    } finally {
      UI.setButtonLoading(submitFinalBtn, false);
    }
  });
});
