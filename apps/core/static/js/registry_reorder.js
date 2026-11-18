/**
 * Priority Sequencer & Batch Reordering for iyou_clar
 *
 * A "unit" is a visible creator row plus the drawer-panel row that immediately
 * follows it. Every operation moves that pair atomically, repaints the rank UI
 * optimistically, and then persists the full ordered UUID array (server-side
 * for authenticated curators, localStorage for the anonymous registry).
 */
function initRegistryReorder(csrfToken, showToast, flashRow, options) {
  var tbody = document.querySelector('#leaderboard tbody');
  if (!tbody) return;

  options = options || {};
  var anonymous = !!options.anonymous;
  var storageKey = options.storageKey || 'clar_my_registry_order';
  var endpoint = options.endpoint || '/registry/reorder/';

  function creatorRows() {
    return Array.prototype.slice.call(
      tbody.querySelectorAll('tr.creator-row[data-creator-id]')
    );
  }

  function rowFor(cid) {
    return tbody.querySelector('tr.creator-row[data-creator-id="' + cid + '"]');
  }

  function drawerFor(row) {
    if (!row) return null;
    var next = row.nextElementSibling;
    if (next && next.classList.contains('drawer-panel')
        && next.dataset.creatorId === row.dataset.creatorId) {
      return next;
    }
    return document.getElementById('drawer-' + row.dataset.creatorId);
  }

  /** Re-render every visible rank badge, crown button and stepper state. */
  function rerank() {
    var rows = creatorRows();
    var total = rows.length;
    rows.forEach(function(row, idx) {
      var rank = idx + 1;
      row.dataset.rank = String(rank);
      row.dataset.prevPriority = String(rank);

      var pill = row.querySelector('[data-rank-pill]');
      if (pill) {
        pill.textContent = rank === 1 ? '\u2605 #1' : '#' + rank;
        pill.setAttribute('aria-label', 'Rank ' + rank + ', click to change');
        pill.title = 'Click to jump to a rank';
        pill.classList.toggle('bg-emerald-500', rank === 1);
        pill.classList.toggle('text-white', rank === 1);
        pill.classList.toggle('dark:bg-emerald-500/30', rank === 1);
        pill.classList.toggle('dark:text-emerald-200', rank === 1);
        pill.classList.toggle('bg-slate-100', rank !== 1);
        pill.classList.toggle('dark:bg-slate-800', rank !== 1);
        pill.classList.toggle('text-slate-700', rank !== 1);
        pill.classList.toggle('dark:text-slate-300', rank !== 1);
      }

      var crown = row.querySelector('[data-move-top]');
      if (crown) crown.classList.toggle('hidden', rank === 1);

      var up = row.querySelector('[data-reorder-dir="up"]');
      if (up) up.disabled = rank === 1;
      var down = row.querySelector('[data-reorder-dir="down"]');
      if (down) down.disabled = rank === total;

      var rankNum = row.querySelector('[data-rank-number]');
      if (rankNum) rankNum.textContent = String(rank);
      var savedBadge = row.querySelector('[data-priority-display]');
      if (savedBadge) savedBadge.textContent = '#' + rank;

      // Keep the #1 / dominance readout in sync with the new crown holder.
      var numOnes = parseInt(row.dataset.numOnes || '0', 10);
      var totalRegional = parseInt(row.dataset.totalRegional || '0', 10);
      var wasOne = (row.dataset.wasOne === 'true');
      var isOne = rank === 1;
      if (wasOne && !isOne) numOnes = Math.max(0, numOnes - 1);
      else if (!wasOne && isOne) numOnes += 1;
      row.dataset.wasOne = isOne ? 'true' : 'false';
      row.dataset.numOnes = String(numOnes);
      var metricsSpan = row.querySelector('.metrics-cell span');
      if (metricsSpan) {
        var ratio = totalRegional > 0
          ? ((numOnes * 100.0) / totalRegional).toFixed(2)
          : '0.00';
        metricsSpan.textContent = '[#1s: ' + numOnes + ' // Ratio: ' + ratio + '%]';
      }
    });
  }

  /** Persist the complete order; highlight + toast on success. */
  function persist(movedRow) {
    var order = creatorRows().map(function(r) { return r.dataset.creatorId; });

    if (anonymous) {
      try {
        localStorage.setItem(storageKey, JSON.stringify(order));
      } catch (e) { /* storage unavailable */ }
      if (typeof showToast === 'function') showToast('\u2713 Rank order saved');
      if (movedRow && typeof flashRow === 'function') flashRow(movedRow);
      return Promise.resolve(true);
    }

    return fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify({ order: order })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.valid) {
        if (typeof showToast === 'function') showToast('\u2713 Rank order saved');
        if (movedRow && typeof flashRow === 'function') flashRow(movedRow);
        return true;
      }
      return false;
    })
    .catch(function() { return false; });
  }

  /**
   * Move a creator row (and its paired drawer) to a 0-based destination index.
   * Destination is clamped to the visible row range.
   */
  function relocate(row, toIndex, silent) {
    if (!row) return;
    var rows = creatorRows();
    var from = rows.indexOf(row);
    if (from === -1) return;
    toIndex = Math.max(0, Math.min(rows.length - 1, toIndex));
    if (from === toIndex) return;

    var drawer = drawerFor(row);
    if (drawer && drawer.parentNode === tbody) tbody.removeChild(drawer);
    if (row.parentNode === tbody) tbody.removeChild(row);

    rows = creatorRows();
    var before = rows[toIndex] || null;
    tbody.insertBefore(row, before);
    if (drawer) tbody.insertBefore(drawer, row.nextSibling);

    rerank();
    if (!silent) persist(row);
  }

  function moveUp(cid) {
    var row = rowFor(cid);
    if (row) relocate(row, creatorRows().indexOf(row) - 1);
  }

  function moveDown(cid) {
    var row = rowFor(cid);
    if (row) relocate(row, creatorRows().indexOf(row) + 1);
  }

  function moveToTop(cid) {
    relocate(rowFor(cid), 0);
  }

  /** Jump to a 1-based slot (clamped to 1..N). */
  function moveToIndex(cid, oneBased) {
    var target = parseInt(oneBased, 10);
    if (isNaN(target)) return;
    relocate(rowFor(cid), target - 1);
  }

  // Public API (also handy for keyboard/automation hooks).
  window.moveUp = moveUp;
  window.moveDown = moveDown;
  window.moveToTop = moveToTop;
  window.moveToIndex = moveToIndex;

  /* ---- Stepper + crown controls ---- */
  tbody.querySelectorAll('[data-reorder-dir]').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
      e.preventDefault();
      e.stopPropagation();
      var row = this.closest('tr.creator-row');
      if (!row || this.disabled) return;
      if (this.dataset.reorderDir === 'up') moveUp(row.dataset.creatorId);
      else moveDown(row.dataset.creatorId);
    });
  });

  tbody.querySelectorAll('[data-move-top]').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
      e.preventDefault();
      e.stopPropagation();
      var row = this.closest('tr.creator-row');
      if (row) moveToTop(row.dataset.creatorId);
    });
  });

  /* ---- Click-to-jump rank pill ---- */
  function beginRankEdit(pill) {
    var row = pill.closest('tr.creator-row');
    if (!row || row.querySelector('input.rank-jump-input')) return;
    var total = creatorRows().length;
    var current = parseInt(row.dataset.rank, 10) || 1;

    var input = document.createElement('input');
    input.type = 'number';
    input.min = '1';
    input.max = String(total);
    input.step = '1';
    input.value = String(current);
    input.className = 'rank-jump-input w-12 px-1 py-0.5 rounded border border-emerald-500 bg-white dark:bg-slate-900 text-center text-[11px] font-bold text-emerald-700 dark:text-emerald-300 focus:outline-none focus:ring-1 focus:ring-emerald-500';
    input.setAttribute('aria-label', 'Jump to rank');

    pill.parentNode.replaceChild(input, pill);
    input.focus();
    input.select();

    var settled = false;
    function commit(apply) {
      if (settled) return;
      settled = true;
      var raw = parseInt(input.value, 10);
      var target = isNaN(raw) ? current : Math.min(total, Math.max(1, raw));
      if (input.parentNode) input.parentNode.replaceChild(pill, input);
      if (apply) moveToIndex(row.dataset.creatorId, target);
      else rerank();
    }

    input.addEventListener('keydown', function(e) {
      if (e.key === 'Enter') { e.preventDefault(); commit(true); }
      else if (e.key === 'Escape') { e.preventDefault(); commit(false); }
    });
    input.addEventListener('blur', function() { commit(true); });
  }

  tbody.querySelectorAll('[data-rank-pill]').forEach(function(pill) {
    pill.addEventListener('click', function(e) {
      e.preventDefault();
      e.stopPropagation();
      beginRankEdit(this);
    });
  });

  /* ---- Paired HTML5 drag-and-drop (grip initiated) ---- */
  var draggedRow = null;
  creatorRows().forEach(function(row) {
    var handle = row.querySelector('[data-drag-handle]');
    function arm() { row.setAttribute('draggable', 'true'); }
    if (handle) {
      handle.addEventListener('mousedown', arm);
      handle.addEventListener('touchstart', arm, { passive: true });
    }

    row.addEventListener('dragstart', function(e) {
      if (!row.getAttribute('draggable')) { e.preventDefault(); return; }
      draggedRow = row;
      e.dataTransfer.effectAllowed = 'move';
      row.classList.add('opacity-50', 'bg-emerald-500/10');
    });
    row.addEventListener('dragend', function() {
      row.classList.remove('opacity-50', 'bg-emerald-500/10');
      row.removeAttribute('draggable');
      draggedRow = null;
    });
    row.addEventListener('dragover', function(e) {
      if (!draggedRow || draggedRow === row) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
    });
    row.addEventListener('drop', function(e) {
      if (!draggedRow || draggedRow === row) return;
      e.preventDefault();
      var targetIndex = creatorRows().indexOf(row);
      var rect = row.getBoundingClientRect();
      var after = e.clientY > (rect.top + rect.height / 2);
      var toIndex = targetIndex + (after ? 1 : 0);
      if (creatorRows().indexOf(draggedRow) < toIndex) toIndex -= 1;
      relocate(draggedRow, toIndex);
    });
  });

  /* ---- Initial state ---- */
  rerank();

  if (anonymous) {
    // Restore a previously saved anonymous order without re-persisting it.
    var saved = [];
    try { saved = JSON.parse(localStorage.getItem(storageKey) || '[]'); }
    catch (e) { saved = []; }
    if (Array.isArray(saved)) {
      saved.forEach(function(cid, idx) {
        var row = rowFor(cid);
        if (row) relocate(row, idx, true);
      });
    }
    rerank();
  }
}
