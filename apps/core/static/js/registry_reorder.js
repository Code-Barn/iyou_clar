/**
 * Priority Sequencer & Batch Reordering for iyou_clar
 */
function initRegistryReorder(csrfToken, showToast, flashRow) {
  var tbody = document.querySelector('#leaderboard tbody');
  if (!tbody) return;

  function syncNewOrder() {
    var rows = document.querySelectorAll('#leaderboard tbody tr.creator-row');
    var order = [];
    rows.forEach(function(r) {
      if (r.dataset.creatorId) {
        order.push(r.dataset.creatorId);
      }
    });

    fetch('/registry/reorder/', {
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
        // Update priority badges, rank numbers, and dynamic Dominance Ratio
        rows.forEach(function(r, idx) {
          var cid = r.dataset.creatorId;
          var newPriority = idx + 1;
          var prevPriority = parseInt(r.dataset.prevPriority || '0', 10);
          var numOnes = parseInt(r.dataset.numOnes || '0', 10);
          var totalRegional = parseInt(r.dataset.totalRegional || '0', 10);

          if (prevPriority === 1 && newPriority !== 1) {
            numOnes = Math.max(0, numOnes - 1);
          } else if (prevPriority !== 1 && newPriority === 1) {
            numOnes = numOnes + 1;
          }
          r.dataset.prevPriority = newPriority;
          r.dataset.numOnes = numOnes;

          var badge = document.querySelector('.priority-badge[data-priority-display="' + cid + '"]');
          if (badge) badge.textContent = newPriority;
          var rankNum = r.querySelector('.rank-num span:last-child');
          if (rankNum) rankNum.textContent = newPriority;

          var ratio = totalRegional > 0 ? ((numOnes * 100.0) / totalRegional).toFixed(2) : "0.00";
          var metricsSpan = r.querySelector('.metrics-cell span');
          if (metricsSpan) {
            metricsSpan.textContent = '[#1s: ' + numOnes + ' // Ratio: ' + ratio + '%]';
          }
          flashRow(r);
        });
        showToast('\u25cf registry reordered (' + data.updated_count + ' items)');
      }
    })
    .catch(function() {});
  }

  // Row move up / down buttons
  document.querySelectorAll('.row-move-btn').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
      e.stopPropagation();
      var row = this.closest('tr.creator-row');
      if (!row) return;
      var cid = row.dataset.creatorId;
      var drawer = document.getElementById('drawer-' + cid);
      var dir = this.dataset.dir;

      if (dir === 'up') {
        var prevRow = row.previousElementSibling;
        while (prevRow && !prevRow.classList.contains('creator-row')) {
          prevRow = prevRow.previousElementSibling;
        }
        if (prevRow) {
          tbody.insertBefore(row, prevRow);
          if (drawer) tbody.insertBefore(drawer, row.nextSibling);
          syncNewOrder();
        }
      } else if (dir === 'down') {
        var nextRow = row.nextElementSibling;
        if (nextRow && nextRow.classList.contains('drawer-panel')) {
          nextRow = nextRow.nextElementSibling;
        }
        if (nextRow && nextRow.classList.contains('creator-row')) {
          var nextDrawer = document.getElementById('drawer-' + nextRow.dataset.creatorId);
          var insertTarget = nextDrawer ? nextDrawer.nextSibling : nextRow.nextSibling;
          tbody.insertBefore(row, insertTarget);
          if (drawer) tbody.insertBefore(drawer, row.nextSibling);
          syncNewOrder();
        }
      }
    });
  });

  // HTML5 Drag and Drop Reordering
  var draggedRow = null;
  document.querySelectorAll('#leaderboard tbody tr.creator-row').forEach(function(row) {
    row.setAttribute('draggable', 'true');
    row.addEventListener('dragstart', function(e) {
      draggedRow = this;
      e.dataTransfer.effectAllowed = 'move';
      this.classList.add('opacity-50', 'bg-emerald-500/10');
    });
    row.addEventListener('dragend', function() {
      this.classList.remove('opacity-50', 'bg-emerald-500/10');
      draggedRow = null;
    });
    row.addEventListener('dragover', function(e) {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
    });
    row.addEventListener('drop', function(e) {
      e.preventDefault();
      if (!draggedRow || draggedRow === this) return;
      var targetRow = this;
      var cid = draggedRow.dataset.creatorId;
      var drawer = document.getElementById('drawer-' + cid);

      var isAfter = false;
      var current = draggedRow;
      while (current) {
        if (current === targetRow) {
          isAfter = true;
          break;
        }
        current = current.nextElementSibling;
      }

      if (isAfter) {
        var targetDrawer = document.getElementById('drawer-' + targetRow.dataset.creatorId);
        var insertPoint = targetDrawer ? targetDrawer.nextSibling : targetRow.nextSibling;
        tbody.insertBefore(draggedRow, insertPoint);
      } else {
        tbody.insertBefore(draggedRow, targetRow);
      }
      if (drawer) tbody.insertBefore(drawer, draggedRow.nextSibling);
      syncNewOrder();
    });
  });
}
