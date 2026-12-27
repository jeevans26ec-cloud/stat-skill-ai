/* StatSkill AI - small interactive helpers (vanilla JavaScript). */
document.addEventListener('DOMContentLoaded', function () {

  // ---- Mobile sidebar ----
  var sidebar = document.getElementById('sidebar'), scrim = document.getElementById('scrim');
  var menuBtn = document.getElementById('menu-btn');
  function toggleMenu(open) {
    sidebar.classList.toggle('open', open);
    scrim.classList.toggle('show', open);
  }
  if (menuBtn) menuBtn.addEventListener('click', function () { toggleMenu(!sidebar.classList.contains('open')); });
  if (scrim) scrim.addEventListener('click', function () { toggleMenu(false); });

  // ---- Flash messages ----
  document.querySelectorAll('.flash-close').forEach(function (b) {
    b.addEventListener('click', function () { b.parentElement.remove(); });
  });
  document.querySelectorAll('.flash-success, .flash-info').forEach(function (f) {
    setTimeout(function () { f.remove(); }, 8000);
  });

  // ---- Confirm before risky forms ----
  document.querySelectorAll('form[data-confirm]').forEach(function (f) {
    f.addEventListener('submit', function (e) { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });

  // ---- Checklist checkboxes submit their form ----
  document.querySelectorAll('input[data-autosubmit]').forEach(function (c) {
    c.addEventListener('change', function () { c.form.submit(); });
  });

  // ---- Charts (Chart.js). If Chart.js cannot load (offline), draw simple bars instead. ----
  var palette = ['#0E9AA7', '#FF9933', '#13315C', '#1B9E77', '#D64545', '#8E6BBF'];
  document.querySelectorAll('canvas[data-chart]').forEach(function (canvas) {
    var spec = JSON.parse(canvas.dataset.chart);
    if (typeof Chart === 'undefined') { return drawFallback(canvas, spec); }
    var datasets = spec.datasets.map(function (d, i) {
      var color = palette[i % palette.length];
      if (spec.type === 'line') {
        return Object.assign({}, d, { borderColor: color, backgroundColor: color, tension: 0.3, spanGaps: true, pointRadius: 5 });
      }
      return Object.assign({}, d, { backgroundColor: spec.colors || color, borderRadius: 6 });
    });
    var stacked = spec.type === 'stacked';
    new Chart(canvas, {
      type: spec.type === 'line' ? 'line' : 'bar',
      data: { labels: spec.labels, datasets: datasets },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: spec.datasets.length > 1 } },
        scales: {
          x: { stacked: stacked, grid: { display: false } },
          y: stacked ? { stacked: true, beginAtZero: true, ticks: { precision: 0, stepSize: 1 } }
                     : { min: 0, max: 100, ticks: { callback: function (v) { return v + '%'; } } }
        }
      }
    });
  });
  function drawFallback(canvas, spec) {
    var box = document.createElement('div');
    box.className = 'fallback-bars';
    var note = document.createElement('p');
    note.className = 'muted small';
    note.textContent = 'The chart library could not load (no internet). Showing a simple version.';
    box.appendChild(note);
    spec.datasets.forEach(function (d) {
      d.data.forEach(function (v, i) {
        if (v === null) return;
        var label = spec.datasets.length > 1 ? d.label + ' ' + spec.labels[i] : spec.labels[i];
        var row = document.createElement('div');
        row.innerHTML = '<div class="score-head"><span></span><strong>' + v + '</strong></div><div class="bar"><span class="fill lvl-teal"></span></div>';
        row.firstChild.firstChild.textContent = label;
        row.querySelector('.fill').style.width = Math.min(100, v) + '%';
        box.appendChild(row);
      });
    });
    canvas.parentNode.replaceChild(box, canvas);
  }

  // ---- Assessment: one question at a time ----
  var quiz = document.getElementById('quiz-form');
  if (quiz) {
    var panels = Array.prototype.slice.call(quiz.querySelectorAll('.q-panel'));
    var dots = Array.prototype.slice.call(quiz.querySelectorAll('.dot-btn'));
    var prev = document.getElementById('q-prev'), next = document.getElementById('q-next'), submit = document.getElementById('q-submit');
    var current = 0;
    function show(n) {
      current = Math.max(0, Math.min(panels.length - 1, n));
      panels.forEach(function (p, i) { p.hidden = i !== current; });
      var answered = panels.filter(function (p) { return p.querySelector('input:checked'); }).length;
      document.getElementById('q-current').textContent = current + 1;
      document.getElementById('q-answered').textContent = answered + ' answered';
      document.getElementById('q-bar').style.width = ((current + 1) / panels.length * 100) + '%';
      prev.disabled = current === 0;
      next.hidden = current === panels.length - 1;
      submit.hidden = current !== panels.length - 1;
      dots.forEach(function (d, i) {
        d.classList.toggle('current', i === current);
        d.classList.toggle('answered', i !== current && !!panels[i].querySelector('input:checked'));
      });
    }
    prev.addEventListener('click', function () { show(current - 1); });
    next.addEventListener('click', function () { show(current + 1); });
    dots.forEach(function (d) { d.addEventListener('click', function () { show(parseInt(d.dataset.go, 10)); }); });
    quiz.addEventListener('change', function () { show(current); });
    quiz.addEventListener('submit', function (e) {
      var missing = panels.filter(function (p) { return !p.querySelector('input:checked'); }).length;
      if (missing && !confirm('You have ' + missing + ' unanswered question(s). Submit anyway?')) e.preventDefault();
    });
    show(0);
  }

  // ---- Courses: skill filter and details dialog ----
  var filters = document.getElementById('course-filters');
  if (filters) {
    filters.addEventListener('click', function (e) {
      var chip = e.target.closest('.chip'); if (!chip) return;
      filters.querySelectorAll('.chip').forEach(function (c) { c.classList.toggle('active', c === chip); });
      var skill = chip.dataset.skill;
      document.querySelectorAll('.course').forEach(function (card) {
        var list = card.dataset.skills.split(',');
        card.hidden = !(skill === 'all' || list.indexOf(skill) !== -1);
      });
    });
  }
  var dlg = document.getElementById('course-dialog');
  if (dlg) {
    document.querySelectorAll('.explore-btn').forEach(function (b) {
      b.addEventListener('click', function () {
        var d = b.dataset;
        document.getElementById('cd-title').textContent = d.title;
        document.getElementById('cd-provider').textContent = d.provider;
        document.getElementById('cd-desc').textContent = d.desc;
        document.getElementById('cd-hours').textContent = d.hours + ' hours';
        document.getElementById('cd-diff').textContent = d.difficulty;
        document.getElementById('cd-skills').textContent = d.skills.split(',').join(', ');
        var link = document.getElementById('cd-link');
        link.hidden = !d.url; if (d.url) link.href = d.url;
        document.getElementById('cd-note').textContent = d.source === 'sample'
          ? 'Sample course for the demonstration. A real link will appear here after iGOT Karmayogi integration.'
          : 'Course from the connected catalogue.';
        dlg.showModal();
      });
    });
    document.getElementById('cd-close').addEventListener('click', function () { dlg.close(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  }

  // ---- Quiz generator: check the file before uploading ----
  var upload = document.getElementById('upload-form');
  if (upload) {
    var input = document.getElementById('file-input'), err = document.getElementById('form-error');
    var btn = document.getElementById('gen-btn');
    upload.addEventListener('submit', function (e) {
      var file = input.files[0], msg = '';
      if (!file) msg = 'Please choose a file first.';
      else if (!/\.(pdf|docx|txt)$/i.test(file.name)) msg = 'Only PDF, DOCX and TXT files are allowed.';
      else if (file.size > 5 * 1024 * 1024) msg = 'This file is larger than 5 MB. Please upload a smaller file.';
      if (msg) { e.preventDefault(); err.textContent = msg; err.hidden = false; return; }
      err.hidden = true; btn.disabled = true; btn.textContent = 'Generating...';
    });
  }
});
