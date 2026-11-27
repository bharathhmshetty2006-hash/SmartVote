/**
 * SmartVote API Client
 * Centralized HTTP wrapper around the Flask REST API.
 */
(function () {
  const cfg = window.SMARTVOTE_CONFIG || {
    API_BASE_URL: 'http://127.0.0.1:5000/api',
    TOKEN_STORAGE_KEY: 'smartvote_access_token',
    USER_STORAGE_KEY: 'smartvote_user_profile',
  };

  function getToken() {
    return sessionStorage.getItem(cfg.TOKEN_STORAGE_KEY) || '';
  }

  function getUser() {
    try {
      const raw = sessionStorage.getItem(cfg.USER_STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function setSession(token, user) {
    if (token) sessionStorage.setItem(cfg.TOKEN_STORAGE_KEY, token);
    if (user) sessionStorage.setItem(cfg.USER_STORAGE_KEY, JSON.stringify(user));
  }

  function clearSession() {
    sessionStorage.removeItem(cfg.TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(cfg.USER_STORAGE_KEY);
  }

  async function request(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    const token = getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }

    const response = await fetch(`${cfg.API_BASE_URL}${path}`, {
      ...options,
      headers,
      credentials: 'include',
    });

    if (options.rawResponse) {
      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.message || errData.error || `Request failed (${response.status})`);
      }
      return response;
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const err = new Error(data.message || data.error || `Request failed (${response.status})`);
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  window.SmartVoteAPI = {
    getToken,
    getUser,
    setSession,
    clearSession,
    get: (path) => request(path, { method: 'GET' }),
    post: (path, body) => request(path, { method: 'POST', body: JSON.stringify(body) }),
    put: (path, body) => request(path, { method: 'PUT', body: JSON.stringify(body) }),
    del: (path) => request(path, { method: 'DELETE' }),
    upload: (path, formData, method = 'POST') => request(path, { method, body: formData }),
    download: (path) => request(path, { method: 'GET', rawResponse: true }),
  };
})();
