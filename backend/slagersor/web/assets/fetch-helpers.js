/* Shared fetch helpers for the console, the scrape page and the game. */
(() => {
  'use strict';

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers || {}),
      },
    });
    const contentType = response.headers.get('content-type') || '';
    const text = await response.text();
    let data = text;
    if (contentType.includes('application/json')) {
      try {
        data = text ? JSON.parse(text) : null;
      } catch (error) {
        if (response.ok) throw new Error(`Invalid JSON response: ${error.message}`);
        data = text;
      }
    }
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      if (data && typeof data === 'object' && data.detail) {
        message =
          typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      } else if (typeof data === 'string' && data.trim()) {
        message = data.trim().slice(0, 300);
      }
      throw new Error(message);
    }
    return data;
  }

  const postJson = (path, body = {}) =>
    api(path, { method: 'POST', body: JSON.stringify(body) });
  const patchJson = (path, body) =>
    api(path, { method: 'PATCH', body: JSON.stringify(body) });

  window.SlS = Object.assign(window.SlS || {}, { api, postJson, patchJson });
})();
