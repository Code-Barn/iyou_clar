/**
 * Podium, Tier Buckets & Priority Sequencer for iyou_clar
 *
 * A "unit" is a visible creator row plus the drawer-panel row that follows it.
 * Every operation moves the pair atomically. Ranked rows persist through
 * /registry/reorder/ ({ranked_ids: [...]}) while tier buttons use
 * /registry/set-tier/. Unranked rows never receive a numeric priority.
 * Curation is authenticated-only; guests get a read-only ledger.
 */
function initRegistryReorder(csrfToken, showToast, flashRow) {
  var tbody = document.querySelector('#leaderboard tbody');
  if (!tbody) return;

  var reorderEndpoint = '/registry/reorder/';
  var tierEndpoint = '/registry/set-tier/';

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

  function divider() {
    return tbody.querySelector('[data-section-divider="unranked"]');
  }

  function priorityOf(row) {
    var raw = row.dataset.priority;
    if (raw === undefined || raw === '' || raw === 'None') return null;
    var value = parseInt(raw, 10);
    return isNaN(value) ? null : value;
  }

  function isRanked(row) {
    return priorityOf(row) !== null;
  }

  function rankedRows() {
    return creatorRows().filter(isRanked);
  }

  function tierLabel(priority) {
    if (priority === 1) return '\u2605 #1 Pick';
    if (priority === 2) return 'Top Tier';
    if (priority === 5) return 'Mid Tier';
    if (priority === null) return 'Unranked';
    return '#' + priority;
  }

  /** Repaint rank pills, tier highlights, stepper states and metrics. */
  function rerank() {
    var ranked = rankedRows();
    var total = ranked.length;

    ranked.forEach(function(row, idx) {
      var priority = priorityOf(row);
      var rank = idx + 1;
      row.dataset.rank = String(rank);
      row.dataset.prevPriority = String(priority);

      var pill = row.querySelector('[data-rank-pill]');
      if (pill) {
        pill.textContent = priority === 1 ? '\u2605 #1' : '#' + rank;
        pill.setAttribute('aria-label', 'Rank ' + rank + ', click to change');
        pill.classList.toggle('bg-emerald-500', priority === 1);
        pill.classList.toggle('text-white', priority === 1);
        pill.classList.toggle('dark:bg-emerald-500/30', priority === 1);
        pill.classList.toggle('dark:text-emerald-200', priority === 1);
        pill.classList.toggle('bg-slate-100', priority !== 1);
        pill.classList.toggle('dark:bg-slate-800', priority !== 1);
        pill.classList.toggle('text-slate-700', priority !== 1);
        pill.classList.toggle('dark:text-slate-300', priority !== 1);
      }

      var up = row.querySelector('[data-reorder-dir="up"]');
      if (up) up.disabled = (idx === 0);
      var down = row.querySelector('[data-reorder-dir="down"]');
      if (down) down.disabled = (idx === total - 1);

      var rankNum = row.querySelector('[data-rank-number]');
      if (rankNum) rankNum.textContent = String(rank);
    });

    creatorRows().forEach(function(row) {
      var priority = priorityOf(row);
      var badge = row.querySelector('[data-priority-display]');
      if (badge) badge.textContent = tierLabel(priority);

      row.querySelectorAll('[data-set-tier]').forEach(function(btn) {
        var key = btn.dataset.setTier;
        var active =
          (key === 'crown' && priority === 1) ||
          (key === 'top' && priority === 2) ||
          (key === 'mid' && priority === 5) ||
          (key === 'unranked' && priority === null);
        btn.classList.toggle('tier-active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });

      // Keep the #1 / dominance readout in sync with the crown holder.
      var numOnes = parseInt(row.dataset.numOnes || '0', 10);
      var totalRegional = parseInt(row.dataset.totalRegional || '0', 10);
      var wasOne = (row.dataset.wasOne === 'true');
      var isOne = priority === 1;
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

  function moveUnit(row, beforeNode) {
    if (!row) return;
    var drawer = drawerFor(row);
    if (drawer && drawer.parentNode === tbody) tbody.removeChild(drawer);
    if (row.parentNode === tbody) tbody.removeChild(row);
    tbody.insertBefore(row, beforeNode || null);
    if (drawer) tbody.insertBefore(drawer, row.nextSibling);
  }

  /** Persist only the explicitly ranked/podium UUIDs; unranked stay NULL. */
  function persistRanked(movedRow) {
    var rankedIds = rankedRows().map(function(r) { return r.dataset.creatorId; });
    return fetch(reorderEndpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify({ ranked_ids: rankedIds })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.valid) {
        rankedRows().forEach(function(row, idx) {
          row.dataset.priority = String(idx + 1);
        });
        rerank();
        if (typeof showToast === 'function') showToast('\u2713 Rank order saved');
        if (movedRow && typeof flashRow === 'function') flashRow(movedRow);
        return true;
      }
      return false;
    })
    .catch(function() { return false; });
  }

  /** Optimistically assign a tier, then persist through the tier endpoint. */
  function setTier(cid, tier, movedRow) {
    var row = rowFor(cid);
    if (!row) return;
    var target = tier === 'crown' ? 1
      : tier === 'top' ? 2
      : tier === 'mid' ? 5
      : null;

    if (target === 1) {
      creatorRows().forEach(function(r) {
        if (r !== row && priorityOf(r) === 1) r.dataset.priority = '2';
      });
    }
    row.dataset.priority = (target === null) ? 'None' : String(target);

    var others = rankedRows().filter(function(r) { return r !== row; });
    if (target === 1) {
      moveUnit(row, others[0] || divider());
    } else if (target === null) {
      moveUnit(row, null);
    } else {
      var last = others[others.length - 1];
      if (last) {
        var lastDrawer = drawerFor(last);
        moveUnit(row, lastDrawer ? lastDrawer.nextSibling : last.nextSibling);
      } else {
        moveUnit(row, divider());
      }
    }
    rerank();
    if (movedRow && typeof flashRow === 'function') flashRow(movedRow);

    return fetch(tierEndpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify({ creator_id: cid, tier: tier })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.valid) {
        row.dataset.priority = (data.priority === null)
          ? 'None' : String(data.priority);
        rerank();
        if (typeof showToast === 'function') {
          showToast('\u2713 ' + data.tier_label + ' saved');
        }
        if (typeof flashRow === 'function') flashRow(row);
        return true;
      }
      return false;
    })
    .catch(function() { return false; });
  }

  /** Move a ranked row (and its drawer) to a 0-based podium index. */
  function relocate(row, toIndex) {
    if (!row || !isRanked(row)) return;
    var ranked = rankedRows();
    var from = ranked.indexOf(row);
    if (from === -1) return;
    toIndex = Math.max(0, Math.min(ranked.length - 1, toIndex));
    if (from === toIndex) return;

    var drawer = drawerFor(row);
    if (drawer && drawer.parentNode === tbody) tbody.removeChild(drawer);
    if (row.parentNode === tbody) tbody.removeChild(row);

    ranked = rankedRows();
    tbody.insertBefore(row, ranked[toIndex] || divider());
    if (drawer) tbody.insertBefore(drawer, row.nextSibling);

    rerank();
    persistRanked(row);
  }

  function moveUp(cid) {
    var row = rowFor(cid);
    if (row) relocate(row, rankedRows().indexOf(row) - 1);
  }

  function moveDown(cid) {
    var row = rowFor(cid);
    if (row) relocate(row, rankedRows().indexOf(row) + 1);
  }

  function moveToTop(cid) {
    setTier(cid, 'crown');
  }

  /** Jump to a 1-based slot on the ranked podium. */
  function moveToIndex(cid, oneBased) {
    var row = rowFor(cid);
    var target = parseInt(oneBased, 10);
    if (!row || isNaN(target)) return;
    if (!isRanked(row)) setTier(cid, 'top');
    relocate(row, target - 1);
  }

  // Public API (keyboard/automation hooks).
  window.moveUp = moveUp;
  window.moveDown = moveDown;
  window.moveToTop = moveToTop;
  window.moveToIndex = moveToIndex;
  window.setRegistryTier = setTier;

  /* ---- Steppers ---- */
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

  /* ---- One-tap tier / crown / unrank ---- */
  tbody.querySelectorAll('[data-set-tier]').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
      e.preventDefault();
      e.stopPropagation();
      var row = this.closest('tr.creator-row');
      if (row) setTier(row.dataset.creatorId, this.dataset.setTier, row);
    });
  });

  /* ---- Click-to-jump rank pill (ranked rows only) ---- */
  function beginRankEdit(pill) {
    var row = pill.closest('tr.creator-row');
    if (!row || !isRanked(row) || row.querySelector('input.rank-jump-input')) return;
    var total = rankedRows().length;
    var current = rankedRows().indexOf(row) + 1;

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
      var rect = row.getBoundingClientRect();
      var after = e.clientY > (rect.top + rect.height / 2);
      var draggedRanked = isRanked(draggedRow);
      var targetRanked = isRanked(row);

      if (draggedRanked !== targetRanked) {
        if (!targetRanked) {
          setTier(draggedRow.dataset.creatorId, 'unranked', draggedRow);
          return;
        }
        var ranked = rankedRows();
        var insertAt = ranked.indexOf(row) + (after ? 1 : 0);
        var next = ranked[insertAt];
        if (!next) {
          var targetDrawer = drawerFor(row);
          next = targetDrawer ? targetDrawer.nextSibling : row.nextSibling;
        }
        moveUnit(draggedRow, next);
        draggedRow.dataset.priority = String(
          Math.min(insertAt + 1, rankedRows().length)
        );
        rerank();
        persistRanked(draggedRow);
        return;
      }

      if (!draggedRanked) {
        // Unranked pool: visual-only ordering (all priorities stay NULL).
        var pool = creatorRows();
        var poolTo = pool.indexOf(row) + (after ? 1 : 0);
        if (pool.indexOf(draggedRow) < poolTo) poolTo -= 1;
        moveUnit(draggedRow, pool[poolTo] || null);
        rerank();
        return;
      }

      var list = rankedRows();
      var to = list.indexOf(row) + (after ? 1 : 0);
      if (list.indexOf(draggedRow) < to) to -= 1;
      relocate(draggedRow, to);
    });
  });

  /* ---- Initial state ---- */
  rerank();
}
