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
        // Update priority badges and rank numbers
        rows.forEach(function(r, idx) {
          var cid = r.dataset.creatorId;
          var badge = document.querySelector('.priority-badge[data-priority-display="' + cid + '"]');
          if (badge) badge.textContent = idx + 1;
          var rankNum = r.querySelector('.rank-num span:last-child');
          if (rankNum) rankNum.textContent = idx + 1;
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
}
