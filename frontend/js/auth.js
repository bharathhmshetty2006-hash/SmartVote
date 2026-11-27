/**
 * SmartVote Authentication Controller (Login, Register, OTP, Forgot/Reset Password)
 */
document.addEventListener('DOMContentLoaded', () => {
  const alertBox = document.getElementById('authAlert');

  function showAlert(message, type = 'danger') {
    if (!alertBox) return;
    alertBox.className = `alert alert-${type}`;
    alertBox.textContent = message;
    alertBox.style.display = 'block';
  }

  // 1. Login Form
  const loginForm = document.getElementById('loginForm');
  if (loginForm) {
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = loginForm.querySelector('button[type="submit"]');
      window.SmartVoteUI.setButtonLoading(btn, true, 'Signing in...');
      try {
        const res = await window.SmartVoteAPI.post('/auth/login', {
          email: document.getElementById('loginEmail').value.trim(),
          password: document.getElementById('loginPassword').value,
        });
        window.SmartVoteAPI.setSession(res.access_token, res.user);
        window.SmartVoteUI.showToast('Signed in successfully!', 'success');
        const role = res.user?.role || 'voter';
        window.location.href = (role === 'super_admin' || role === 'election_admin')
          ? 'admin/admin-dashboard.html'
          : 'voter/voter-dashboard.html';
      } catch (err) {
        showAlert(err.message || 'Invalid login credentials.', 'danger');
      } finally {
        window.SmartVoteUI.setButtonLoading(btn, false);
      }
    });
  }

  // 2. Register & Email OTP Verification
  const registerForm = document.getElementById('registerForm');
  const verifyOtpForm = document.getElementById('verifyOtpForm');
  let registeredEmail = '';

  if (registerForm) {
    registerForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const pw = document.getElementById('regPassword').value;
      const confirm = document.getElementById('regConfirm').value;
      if (pw !== confirm) {
        showAlert('Passwords do not match.', 'danger');
        return;
      }

      const btn = registerForm.querySelector('button[type="submit"]');
      window.SmartVoteUI.setButtonLoading(btn, true, 'Creating account...');
      try {
        registeredEmail = document.getElementById('regEmail').value.trim();
        const res = await window.SmartVoteAPI.post('/auth/register', {
          full_name: document.getElementById('regName').value.trim(),
          email: registeredEmail,
          department: document.getElementById('regDept').value.trim(),
          organization: document.getElementById('regOrg').value.trim(),
          password: pw,
        });
        const extra = res.dev_otp_notice ? ` (${res.dev_otp_notice})` : '';
        showAlert(`${res.message}${extra}`, 'success');
        if (verifyOtpForm) verifyOtpForm.style.display = 'block';
      } catch (err) {
        showAlert(err.message || 'Registration failed.', 'danger');
      } finally {
        window.SmartVoteUI.setButtonLoading(btn, false);
      }
    });
  }

  if (verifyOtpForm) {
    verifyOtpForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = verifyOtpForm.querySelector('button[type="submit"]');
      window.SmartVoteUI.setButtonLoading(btn, true, 'Verifying...');
      try {
        const email = registeredEmail || document.getElementById('regEmail').value.trim();
        const res = await window.SmartVoteAPI.post('/auth/verify-otp', {
          email,
          code: document.getElementById('otpCode').value.trim(),
        });
        window.SmartVoteUI.showToast(res.message, 'success');
        setTimeout(() => { window.location.href = 'login.html'; }, 1000);
      } catch (err) {
        showAlert(err.message || 'Invalid OTP code.', 'danger');
      } finally {
        window.SmartVoteUI.setButtonLoading(btn, false);
      }
    });

    const resendBtn = document.getElementById('resendOtpBtn');
    if (resendBtn) {
      resendBtn.addEventListener('click', async () => {
        const email = registeredEmail || document.getElementById('regEmail').value.trim();
        if (!email) return;
        try {
          const res = await window.SmartVoteAPI.post('/auth/resend-otp', { email });
          const extra = res.dev_otp_notice ? ` (${res.dev_otp_notice})` : '';
          showAlert(`${res.message}${extra}`, 'info');
        } catch (err) {
          showAlert(err.message, 'danger');
        }
      });
    }
  }

  // 3. Forgot Password
  const forgotForm = document.getElementById('forgotPasswordForm');
  if (forgotForm) {
    forgotForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = forgotForm.querySelector('button[type="submit"]');
      window.SmartVoteUI.setButtonLoading(btn, true, 'Sending...');
      try {
        const res = await window.SmartVoteAPI.post('/auth/forgot-password', {
          email: document.getElementById('forgotEmail').value.trim(),
        });
        const extra = res.dev_otp_notice ? ` (${res.dev_otp_notice})` : '';
        showAlert(`${res.message}${extra}`, 'success');
      } catch (err) {
        showAlert(err.message, 'danger');
      } finally {
        window.SmartVoteUI.setButtonLoading(btn, false);
      }
    });
  }

  // 4. Reset Password
  const resetForm = document.getElementById('resetPasswordForm');
  if (resetForm) {
    resetForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = resetForm.querySelector('button[type="submit"]');
      window.SmartVoteUI.setButtonLoading(btn, true, 'Updating...');
      try {
        const res = await window.SmartVoteAPI.post('/auth/reset-password', {
          email: document.getElementById('resetEmail').value.trim(),
          code: document.getElementById('resetOtp').value.trim(),
          new_password: document.getElementById('resetNewPassword').value,
        });
        window.SmartVoteUI.showToast(res.message, 'success');
        setTimeout(() => { window.location.href = 'login.html'; }, 1000);
      } catch (err) {
        showAlert(err.message, 'danger');
      } finally {
        window.SmartVoteUI.setButtonLoading(btn, false);
      }
    });
  }
});
