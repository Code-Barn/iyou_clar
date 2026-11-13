/**
 * Smart Creator Scout: Single & Batch Ingestion, Staged Review, and Deduplication Gate
 */
function initSmartScout(csrfToken, showToast) {
  var scoutContainer = document.getElementById('smart-scout');
  if (!scoutContainer) return;

  // Tabs
  var tabBtns = scoutContainer.querySelectorAll('.scout-tab-btn');
  var tabPanes = scoutContainer.querySelectorAll('.scout-tab-pane');

  tabBtns.forEach(function(btn) {
    btn.addEventListener('click', function() {
      var targetId = this.dataset.tabTarget;
      tabBtns.forEach(function(b) {
        b.classList.remove('bg-emerald-500', 'text-white', 'font-bold', 'dark:bg-emerald-500/20', 'dark:text-emerald-400', 'dark:border-emerald-500/40');
        b.classList.add('bg-slate-200/70', 'text-slate-700', 'dark:bg-slate-800', 'dark:text-slate-300');
      });
      this.classList.remove('bg-slate-200/70', 'text-slate-700', 'dark:bg-slate-800', 'dark:text-slate-300');
      this.classList.add('bg-emerald-500', 'text-white', 'font-bold', 'dark:bg-emerald-500/20', 'dark:text-emerald-400', 'dark:border-emerald-500/40');

      tabPanes.forEach(function(p) { p.classList.add('hidden'); });
      var activePane = document.getElementById(targetId);
      if (activePane) activePane.classList.remove('hidden');
    });
  });

  // Batch line counter
  var batchTextarea = document.getElementById('scoutBatchInput');
  var batchCounter = document.getElementById('scoutBatchCounter');
  var batchSubmitBtn = document.getElementById('scoutBatchSubmit');

  if (batchTextarea && batchCounter) {
    function updateCounter() {
      var lines = batchTextarea.value.split('\n').map(function(s) { return s.trim(); }).filter(Boolean);
      var count = lines.length;
      batchCounter.textContent = count + ' / 50 items';
      if (count > 50) {
        batchCounter.classList.add('text-rose-500');
        batchCounter.classList.remove('text-slate-400');
        if (batchSubmitBtn) batchSubmitBtn.disabled = true;
      } else {
        batchCounter.classList.remove('text-rose-500');
        batchCounter.classList.add('text-slate-400');
        if (batchSubmitBtn) batchSubmitBtn.disabled = (count === 0);
      }
    }
    batchTextarea.addEventListener('input', updateCounter);
    updateCounter();
  }

  // Single Scout Submit
  var singleForm = document.getElementById('scoutSingleForm');
  var singleStatus = document.getElementById('scoutSingleStatus');
  var resultsContainer = document.getElementById('scoutResults');
  var resultsList = document.getElementById('scoutResultsList');

  function renderCandidateCards(candidates) {
    if (!resultsContainer || !resultsList) return;
    resultsList.innerHTML = '';

    candidates.forEach(function(c, idx) {
      var card = document.createElement('div');
      card.className = 'scout-candidate-card p-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-950 font-mono text-xs shadow-sm space-y-3';
      card.dataset.index = idx;
      card.dataset.existingId = c.existing_creator_id || '';

      var badgeHtml = c.is_enrichment
        ? '<span class="px-2 py-0.5 rounded bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-400 border border-amber-300 dark:border-amber-800 font-bold text-[10px]">[ EXISTING · MERGES NEW LINKS ]</span>'
        : '<span class="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-800 font-bold text-[10px]">[ NEW LISTING ]</span>';

      var linksHtml = '';
      (c.links || []).forEach(function(l, lidx) {
        var alreadyNote = l.already_linked ? ' <span class="text-slate-400 text-[10px] italic">(already saved)</span>' : '';
        linksHtml += '<label class="flex items-center gap-2 p-1.5 rounded hover:bg-slate-50 dark:hover:bg-slate-900 border border-slate-100 dark:border-slate-800/60 cursor-pointer">' +
          '<input type="checkbox" class="scout-link-check accent-emerald-500 w-3.5 h-3.5" data-idx="' + lidx + '" ' + (l.selected ? 'checked' : '') + '>' +
          '<span class="font-bold text-[10px] px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-emerald-600 dark:text-emerald-400 uppercase">[' + (l.platform_slug || 'web') + ']</span>' +
          '<span class="truncate max-w-sm text-slate-700 dark:text-slate-300">' + (l.handle_display || l.url) + '</span>' +
          alreadyNote +
          '</label>';
      });

      card.innerHTML = '<div class="flex items-center justify-between flex-wrap gap-2 pb-2 border-b border-slate-100 dark:border-slate-800">' +
        '<div class="flex items-center gap-2">' + badgeHtml + '<span class="text-slate-400 text-[11px] truncate max-w-xs">' + (c.query || '') + '</span></div>' +
        '</div>' +
        '<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">' +
          '<div>' +
            '<label class="block text-[10px] text-slate-500 uppercase mb-1">Creator Name</label>' +
            '<input type="text" class="scout-input-name w-full bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100" value="' + (c.name || '').replace(/"/g, '&quot;') + '">' +
          '</div>' +
          '<div>' +
            '<label class="block text-[10px] text-slate-500 uppercase mb-1">Pillar</label>' +
            '<input type="text" class="scout-input-pillar w-full bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100 uppercase" value="' + (c.pillar || 'music').replace(/"/g, '&quot;') + '">' +
          '</div>' +
        '</div>' +
        '<div>' +
          '<label class="block text-[10px] text-slate-500 uppercase mb-1">Discovered Links (Check to Save)</label>' +
          '<div class="space-y-1 max-h-48 overflow-y-auto pr-1">' + (linksHtml || '<span class="text-slate-400 italic">No links discovered.</span>') + '</div>' +
        '</div>';

      resultsList.appendChild(card);
    });

    // Store raw candidate objects for commit
    resultsContainer._candidates = candidates;
    resultsContainer.classList.remove('hidden');
  }

  function handleScoutPreview(queries, statusEl) {
    if (!queries || queries.length === 0) return;
    if (statusEl) {
      statusEl.textContent = '⚡ Harvesting and grounding candidate data (' + queries.length + ' query)...';
      statusEl.className = 'text-xs mt-2 font-mono text-emerald-600 dark:text-emerald-400 block';
    }

    fetch('/api/v1/scout/preview/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify({ queries: queries })
    })
    .then(function(r) { return r.json().then(function(d) { return { status: r.status, data: d }; }); })
    .then(function(res) {
      if (res.status === 200 && res.data.results) {
        if (statusEl) statusEl.textContent = '✓ Discovery complete. Review staged dossier below.';
        renderCandidateCards(res.data.results);
      } else {
        if (statusEl) {
          statusEl.textContent = 'Error: ' + (res.data.error || 'Harvest failed');
          statusEl.className = 'text-xs mt-2 font-mono text-rose-500 block';
        }
      }
    })
    .catch(function(err) {
      if (statusEl) {
        statusEl.textContent = 'Network error during discovery.';
        statusEl.className = 'text-xs mt-2 font-mono text-rose-500 block';
      }
    });
  }

  if (singleForm) {
    singleForm.addEventListener('submit', function(e) {
      e.preventDefault();
      var input = document.getElementById('scoutSingleInput');
      if (!input || !input.value.trim()) return;
      handleScoutPreview([input.value.trim()], singleStatus);
    });
  }

  // Batch Scout Submit
  var batchForm = document.getElementById('scoutBatchForm');
  var batchStatus = document.getElementById('scoutBatchStatus');
  if (batchForm && batchTextarea) {
    batchForm.addEventListener('submit', function(e) {
      e.preventDefault();
      var lines = batchTextarea.value.split('\n').map(function(s) { return s.trim(); }).filter(Boolean);
      if (lines.length === 0) return;
      handleScoutPreview(lines, batchStatus);
    });
  }

  // Commit Button
  var commitBtn = document.getElementById('scoutCommitBtn');
  var commitFeedback = document.getElementById('scoutCommitFeedback');
  if (commitBtn) {
    commitBtn.addEventListener('click', function() {
      var candidates = (resultsContainer && resultsContainer._candidates) || [];
      if (candidates.length === 0) return;

      var cards = resultsList.querySelectorAll('.scout-candidate-card');
      var itemsToCommit = [];

      cards.forEach(function(card) {
        var idx = parseInt(card.dataset.index, 10);
        var baseCandidate = candidates[idx] || {};

        var nameInput = card.querySelector('.scout-input-name');
        var pillarInput = card.querySelector('.scout-input-pillar');
        var nameVal = nameInput ? nameInput.value.trim() : baseCandidate.name;
        var pillarVal = pillarInput ? pillarInput.value.trim().toLowerCase() : baseCandidate.pillar;

        var selectedLinks = [];
        var checkboxes = card.querySelectorAll('.scout-link-check');
        checkboxes.forEach(function(cb) {
          var lidx = parseInt(cb.dataset.idx, 10);
          var origLink = (baseCandidate.links || [])[lidx];
          if (origLink) {
            var linkCopy = Object.assign({}, origLink);
            linkCopy.selected = cb.checked;
            selectedLinks.push(linkCopy);
          }
        });

        itemsToCommit.push({
          name: nameVal,
          bio: baseCandidate.bio || '',
          avatar_url: baseCandidate.avatar_url || '',
          pillar: pillarVal || 'music',
          tags: baseCandidate.tags || [],
          links: selectedLinks,
          existing_creator_id: card.dataset.existingId || null,
          add_to_registry: true
        });
      });

      commitBtn.disabled = true;
      commitBtn.textContent = 'Saving to Registry...';

      fetch('/api/v1/scout/commit/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({ items: itemsToCommit })
      })
      .then(function(r) { return r.json().then(function(d) { return { status: r.status, data: d }; }); })
      .then(function(res) {
        commitBtn.disabled = false;
        commitBtn.textContent = '✓ Confirm & Add to My Registry';

        if (res.status === 200 && res.data.valid) {
          showToast('● saved ' + res.data.created_count + ' new, enriched ' + res.data.enriched_count + ' creators');
          setTimeout(function() {
            window.location.href = window.location.pathname + '?view=registry';
          }, 800);
        } else {
          if (commitFeedback) {
            commitFeedback.textContent = 'Commit error: ' + (res.data.error || 'Failed to save');
            commitFeedback.classList.remove('hidden');
          }
        }
      })
      .catch(function(err) {
        commitBtn.disabled = false;
        commitBtn.textContent = '✓ Confirm & Add to My Registry';
        if (commitFeedback) {
          commitFeedback.textContent = 'Network error during commit.';
          commitFeedback.classList.remove('hidden');
        }
      });
    });
  }
}
