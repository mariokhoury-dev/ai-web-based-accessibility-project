(function() {
  function getTheme() {
    try {
      return localStorage.getItem('accessibility-theme') || 'light';
    } catch (e) { return 'light'; }
  }
  function setTheme(theme) {
    try { localStorage.setItem('accessibility-theme', theme); } catch (e) {}
    document.body.classList.toggle('dark', theme === 'dark');
    var btn = document.getElementById('theme-toggle');
    if (btn) btn.textContent = theme === 'dark' ? 'Light mode' : 'Dark mode';
  }
  document.body.classList.toggle('dark', getTheme() === 'dark');
  var themeBtn = document.getElementById('theme-toggle');
  if (themeBtn) {
    themeBtn.textContent = getTheme() === 'dark' ? 'Light mode' : 'Dark mode';
    themeBtn.addEventListener('click', function() {
      var next = getTheme() === 'dark' ? 'light' : 'dark';
      setTheme(next);
    });
  }

  document.addEventListener('keydown', function(e) {
    if (e.ctrlKey && e.key === 'n') { e.preventDefault(); window.location.href = '/'; return; }
    if (e.altKey && e.key === 'h') { e.preventDefault(); window.location.href = '/'; return; }
  });

  var backBtn = document.getElementById('header-back-btn');
  if (backBtn) {
    backBtn.addEventListener('click', function() {
      try {
        var ref = document.referrer;
        if (ref && new URL(ref).origin === window.location.origin) {
          window.history.back();
          return;
        }
      } catch (e) {}
      if (window.history.length > 1) {
        window.history.back();
      } else {
        window.location.href = '/';
      }
    });
  }

  var form = document.getElementById('scan-form');
  var statusEl = document.getElementById('scan-status');
  if (!statusEl) statusEl = { hidden: true, textContent: '', className: '', appendChild: function() {} };

  if (!form) return;

  function resetScanFormUi() {
    var submitBtn = form.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = false;
    if (statusEl && typeof statusEl.hidden !== 'undefined') {
      statusEl.hidden = true;
      statusEl.textContent = '';
      statusEl.innerHTML = '';
      statusEl.className = 'scan-status';
    }
  }

  // Back-forward cache: leaving for /results disables the button; "Back" restores this page frozen.
  window.addEventListener('pageshow', function(ev) {
    if (ev.persisted) {
      resetScanFormUi();
    }
  });

  form.addEventListener('submit', function(e) {
    e.preventDefault();
    var urlInput = document.getElementById('url');
    var standardSelect = document.getElementById('standard');
    var url = (urlInput && urlInput.value) ? urlInput.value.trim() : '';
    var standardId = (standardSelect && standardSelect.value) ? standardSelect.value : 'section508';

    if (!url) {
      statusEl.textContent = 'Please enter a website URL.';
      statusEl.className = 'scan-status error';
      statusEl.hidden = false;
      if (statusEl.innerHTML) statusEl.innerHTML = '';
      return;
    }

    if (!url.startsWith('http://') && !url.startsWith('https://')) {
      url = 'https://' + url;
    }

    statusEl.className = 'scan-status loading';
    statusEl.hidden = false;
    statusEl.innerHTML = '<span class="spinner" aria-hidden="true"></span><span>Scanning… Fetching page, then analyzing accessibility. Please wait.</span>';

    var btn = form.querySelector('button[type="submit"]');
    if (btn) btn.disabled = true;

    fetch('/api/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url, standard_id: standardId })
    })
      .then(function(res) {
        return res.json().then(function(data) {
          if (!res.ok) throw new Error(data.error || 'Scan failed');
          return data;
        });
      })
      .then(function(data) {
        statusEl.className = 'scan-status success';
        statusEl.innerHTML = 'Scan complete. Redirecting to results…';
        window.location.href = '/results?scan_id=' + encodeURIComponent(data.scan_id);
      })
      .catch(function(err) {
        statusEl.className = 'scan-status error';
        statusEl.innerHTML = err.message || 'Scan failed. Please try again.';
        statusEl.hidden = false;
        if (btn) btn.disabled = false;
      });
  });
})();
