(function () {
  const btn = document.getElementById('alertBtn');
  const label = document.getElementById('btnLabel');
  const status = document.getElementById('status');

  const API_KEY = window.BUTTONBELL_API_KEY;
  const BASE_URL = window.location.origin;
  const COOLDOWN_MS = 3000;

  function setState(sending, sent, err) {
    btn.disabled = sending;
    btn.classList.toggle('sent', sent);
    status.className = 'status';
    if (sent) {
      label.textContent = 'Sent';
      status.textContent = 'Alert sent';
      status.classList.add('sent');
    } else if (err) {
      label.textContent = 'Press to alert';
      status.textContent = err;
      status.classList.add('error');
    } else if (sending) {
      label.textContent = 'Sending…';
      status.textContent = '';
    } else {
      label.textContent = 'Press to alert';
      status.textContent = '';
    }
  }

  async function sendAlert() {
    if (!API_KEY) {
      setState(false, false, 'API key not configured');
      return;
    }
    setState(true, false, null);
    try {
      const res = await fetch(`${BASE_URL}/api/alert`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'x-api-key': API_KEY,
        },
        body: JSON.stringify({ source: 'web', message: 'call' }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.ok) {
        setState(false, true, null);
        btn.disabled = true;
        setTimeout(() => {
          setState(false, false, null);
          btn.disabled = false;
        }, COOLDOWN_MS);
        return;
      }
      if (res.status === 429) {
        setState(false, false, 'Please wait a moment before pressing again.');
        setTimeout(() => setState(false, false, null), 2000);
        return;
      }
      setState(false, false, data.error || 'Send failed');
    } catch (e) {
      setState(false, false, 'Network error. Check you are on the same Wi‑Fi.');
    }
  }

  btn.addEventListener('click', () => {
    if (btn.disabled) return;
    sendAlert();
  });
})();
