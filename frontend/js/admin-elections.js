/**
 * Admin Elections Controller (manage-elections.html & create-election.html)
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;

  // 1. Create Election Page
  const createForm = document.getElementById('createElectionForm');
  if (createForm) {
    createForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = createForm.querySelector('button[type="submit"]');
      UI.setButtonLoading(btn, true, 'Creating...');
      try {
        const startsLocal = document.getElementById('elStartsAt').value;
        const endsLocal = document.getElementById('elEndsAt').value;
        await window.SmartVoteAPI.post('/elections', {
          title: document.getElementById('elTitle').value.trim(),
          description: document.getElementById('elDesc').value.trim(),
          category: document.getElementById('elCategory').value,
          department: document.getElementById('elDepartment').value.trim() || null,
          starts_at: new Date(startsLocal).toISOString(),
          ends_at: new Date(endsLocal).toISOString(),
          status: document.getElementById('elStatus').value,
          allow_all_voters: document.getElementById('elEligibilityMode').value === 'true',
          rules: {
            max_choices: 1,
            require_verified_email: document.getElementById('elRequireVerified').checked,
          },
        });
        UI.showToast('Election created successfully!', 'success');
        window.location.href = 'manage-elections.html';
      } catch (err) {
        UI.showToast(err.message, 'error');
      } finally {
        UI.setButtonLoading(btn, false);
      }
    });
    return;
  }

  // 2. Manage Elections Page
  const tbody = document.getElementById('electionsTableBody');
  const searchInput = document.getElementById('electionSearchInput');
  const statusFilter = document.getElementById('electionStatusFilter');
  const editModal = document.getElementById('editElectionModal');
  let allElections = [];

  function toLocalInputValue(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    const pad = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  async function loadElections() {
    const params = new URLSearchParams();
    if (searchInput.value.trim()) params.set('q', searchInput.value.trim());
    if (statusFilter.value) params.set('status', statusFilter.value);
    try {
      const res = await window.SmartVoteAPI.get(`/elections?${params.toString()}`);
      allElections = res.elections || [];
      renderElections(allElections);
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  function renderElections(list) {
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;">No elections found.</td></tr>';
      return;
    }
    tbody.innerHTML = list.map((e) => `
      <tr>
        <td><strong>${UI.escapeHtml(e.title)}</strong></td>
        <td>${UI.escapeHtml(e.category)} ${e.department ? `<br><small style="color:var(--sv-text-light);">${UI.escapeHtml(e.department)}</small>` : ''}</td>
        <td style="font-size:0.84rem;">${UI.formatDate(e.starts_at)}</td>
        <td style="font-size:0.84rem;">${UI.formatDate(e.ends_at)}</td>
        <td>${UI.statusBadge(e.status)}</td>
        <td>
          <div style="display:flex; gap:0.4rem; flex-wrap:wrap;">
            <button type="button" class="btn btn-outline btn-sm edit-el-btn" data-id="${UI.escapeHtml(e.id)}">Edit</button>
            <a href="manage-candidates.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-ghost btn-sm">Candidates</a>
            <button type="button" class="btn btn-danger btn-sm del-el-btn" data-id="${UI.escapeHtml(e.id)}" data-title="${UI.escapeHtml(e.title)}">Delete</button>
          </div>
        </td>
      </tr>
    `).join('');

    tbody.querySelectorAll('.edit-el-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const el = allElections.find((item) => item.id === btn.dataset.id);
        if (!el) return;
        document.getElementById('editElectionId').value = el.id;
        document.getElementById('editTitle').value = el.title;
        document.getElementById('editDescription').value = el.description || '';
        document.getElementById('editStatus').value = el.status;
        document.getElementById('editDepartment').value = el.department || '';
        document.getElementById('editStartsAt').value = toLocalInputValue(el.starts_at);
        document.getElementById('editEndsAt').value = toLocalInputValue(el.ends_at);
        editModal.classList.add('open');
      });
    });

    tbody.querySelectorAll('.del-el-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const ok = await UI.showConfirmModal({
          title: 'Delete Election',
          message: `Delete "${btn.dataset.title}"? Elections that already have votes cannot be deleted.`,
          confirmText: 'Delete',
          confirmClass: 'btn-danger',
        });
        if (!ok) return;
        try {
          await window.SmartVoteAPI.del(`/elections/${btn.dataset.id}`);
          UI.showToast('Election deleted.', 'success');
          loadElections();
        } catch (err) {
          UI.showToast(err.message, 'error');
        }
      });
    });
  }

  const closeEdit = () => editModal.classList.remove('open');
  document.getElementById('closeEditElectionModal').onclick = closeEdit;
  document.getElementById('cancelEditElectionModal').onclick = closeEdit;

  document.getElementById('editElectionForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('editElectionId').value;
    try {
      await window.SmartVoteAPI.put(`/elections/${id}`, {
        title: document.getElementById('editTitle').value.trim(),
        description: document.getElementById('editDescription').value.trim(),
        status: document.getElementById('editStatus').value,
        department: document.getElementById('editDepartment').value.trim() || null,
        starts_at: new Date(document.getElementById('editStartsAt').value).toISOString(),
        ends_at: new Date(document.getElementById('editEndsAt').value).toISOString(),
      });
      UI.showToast('Election updated.', 'success');
      closeEdit();
      loadElections();
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  });

  searchInput.addEventListener('input', loadElections);
  statusFilter.addEventListener('change', loadElections);
  document.getElementById('refreshElectionsBtn').addEventListener('click', loadElections);

  loadElections();
});
