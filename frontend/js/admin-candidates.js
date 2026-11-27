/**
 * Admin Candidates Management Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const grid = document.getElementById('candidatesGrid');
  const electionFilter = document.getElementById('candidateElectionFilter');
  const searchInput = document.getElementById('candidateSearchInput');

  const modal = document.getElementById('candidateModal');
  const modalTitle = document.getElementById('candidateModalTitle');
  const form = document.getElementById('candidateForm');
  const candElectionSelect = document.getElementById('candElectionId');

  const urlParams = new URLSearchParams(window.location.search);
  const initialElectionId = urlParams.get('election_id') || '';

  let electionsMap = {};
  let candidatesList = [];

  function fallbackAvatar(name) {
    const initials = encodeURIComponent((name || 'C').slice(0, 2).toUpperCase());
    return `data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 140"><rect width="200" height="140" fill="%2314213D"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" fill="%2306B6D4" font-family="Inter,sans-serif" font-size="44" font-weight="700">${initials}</text></svg>`;
  }

  async function loadElections() {
    const res = await window.SmartVoteAPI.get('/elections');
    const elections = res.elections || [];
    electionsMap = {};
    elections.forEach((e) => { electionsMap[e.id] = e; });

    const optionsHtml = elections.map((e) => `<option value="${UI.escapeHtml(e.id)}">${UI.escapeHtml(e.title)} (${UI.escapeHtml(e.status)})</option>`).join('');
    electionFilter.innerHTML = `<option value="">All Elections</option>${optionsHtml}`;
    candElectionSelect.innerHTML = optionsHtml;

    if (initialElectionId && electionsMap[initialElectionId]) {
      electionFilter.value = initialElectionId;
    }
  }

  async function loadCandidates() {
    const params = new URLSearchParams();
    if (electionFilter.value) params.set('election_id', electionFilter.value);
    if (searchInput.value.trim()) params.set('q', searchInput.value.trim());

    try {
      const res = await window.SmartVoteAPI.get(`/candidates?${params.toString()}`);
      candidatesList = res.candidates || [];
      renderCandidates(candidatesList);
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  function renderCandidates(list) {
    if (!list.length) {
      UI.renderEmptyState(
        grid,
        'No Candidates Found',
        'Add candidates to your elections so voters can review their profiles and manifestos.',
      );
      return;
    }

    grid.innerHTML = list.map((c) => {
      const el = electionsMap[c.election_id] || {};
      const imgSrc = c.photo_url || fallbackAvatar(c.full_name);
      const canDelete = el.status !== 'active' && el.status !== 'completed';
      return `
        <article class="candidate-card">
          <img class="candidate-photo" src="${UI.escapeHtml(imgSrc)}" alt="${UI.escapeHtml(c.full_name)}" />
          <div class="candidate-body">
            <div style="display:flex; justify-content:space-between; align-items:start; gap:0.5rem; margin-bottom:0.35rem;">
              <h3 style="margin:0; font-size:1.1rem;">${UI.escapeHtml(c.full_name)}</h3>
              ${UI.statusBadge(el.status || 'draft')}
            </div>
            <div style="font-size:0.84rem; color:var(--sv-blue); font-weight:600; margin-bottom:0.35rem;">
              ${UI.escapeHtml(c.organization || 'Independent')} ${c.department ? `&middot; ${UI.escapeHtml(c.department)}` : ''}
            </div>
            <div style="font-size:0.8rem; color:var(--sv-text-light); margin-bottom:0.65rem;">
              Election: ${UI.escapeHtml(el.title || c.election_id)}
            </div>
            <p style="font-size:0.88rem; margin-bottom:0.65rem;">${UI.escapeHtml(c.description || 'No description provided.')}</p>
            <div class="candidate-actions">
              <button type="button" class="btn btn-outline btn-sm edit-cand-btn" data-id="${UI.escapeHtml(c.id)}" style="flex:1;">Edit</button>
              <button type="button" class="btn btn-danger btn-sm del-cand-btn" data-id="${UI.escapeHtml(c.id)}" data-name="${UI.escapeHtml(c.full_name)}" ${canDelete ? '' : 'disabled title="Cannot delete after voting starts"'}>Delete</button>
            </div>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.edit-cand-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const c = candidatesList.find((item) => item.id === btn.dataset.id);
        if (!c) return;
        modalTitle.textContent = 'Edit Candidate';
        document.getElementById('candId').value = c.id;
        candElectionSelect.value = c.election_id;
        candElectionSelect.disabled = true;
        document.getElementById('candName').value = c.full_name;
        document.getElementById('candDepartment').value = c.department || '';
        document.getElementById('candOrg').value = c.organization || '';
        document.getElementById('candDescription').value = c.description || '';
        document.getElementById('candManifesto').value = c.manifesto || '';
        document.getElementById('candPhoto').value = '';
        modal.classList.add('open');
      });
    });

    grid.querySelectorAll('.del-cand-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const ok = await UI.showConfirmModal({
          title: 'Delete Candidate',
          message: `Remove ${btn.dataset.name} from this election?`,
          confirmText: 'Delete Candidate',
          confirmClass: 'btn-danger',
        });
        if (!ok) return;
        try {
          await window.SmartVoteAPI.del(`/candidates/${btn.dataset.id}`);
          UI.showToast('Candidate removed.', 'success');
          loadCandidates();
        } catch (err) {
          UI.showToast(err.message, 'error');
        }
      });
    });
  }

  const closeModal = () => {
    modal.classList.remove('open');
    candElectionSelect.disabled = false;
  };
  document.getElementById('closeCandidateModal').onclick = closeModal;
  document.getElementById('cancelCandidateModal').onclick = closeModal;

  document.getElementById('openCandidateModalBtn').addEventListener('click', () => {
    form.reset();
    document.getElementById('candId').value = '';
    modalTitle.textContent = 'Add Candidate';
    candElectionSelect.disabled = false;
    if (electionFilter.value) candElectionSelect.value = electionFilter.value;
    modal.classList.add('open');
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = form.querySelector('button[type="submit"]');
    UI.setButtonLoading(btn, true, 'Saving...');

    const candId = document.getElementById('candId').value;
    const fd = new FormData();
    fd.append('election_id', candElectionSelect.value);
    fd.append('full_name', document.getElementById('candName').value.trim());
    fd.append('department', document.getElementById('candDepartment').value.trim());
    fd.append('organization', document.getElementById('candOrg').value.trim());
    fd.append('description', document.getElementById('candDescription').value.trim());
    fd.append('manifesto', document.getElementById('candManifesto').value.trim());

    const photoInput = document.getElementById('candPhoto');
    if (photoInput.files && photoInput.files[0]) {
      fd.append('photo', photoInput.files[0]);
    }

    try {
      if (candId) {
        await window.SmartVoteAPI.upload(`/candidates/${candId}`, fd, 'PUT');
        UI.showToast('Candidate updated successfully.', 'success');
      } else {
        await window.SmartVoteAPI.upload('/candidates', fd, 'POST');
        UI.showToast('Candidate added successfully.', 'success');
      }
      closeModal();
      loadCandidates();
    } catch (err) {
      UI.showToast(err.message, 'error');
    } finally {
      UI.setButtonLoading(btn, false);
    }
  });

  electionFilter.addEventListener('change', loadCandidates);
  searchInput.addEventListener('input', loadCandidates);

  await loadElections();
  await loadCandidates();
});
