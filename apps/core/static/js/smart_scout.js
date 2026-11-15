/**
 * Smart Creator Scout: Single & Batch Ingestion, Staged Review, and Deduplication Gate
 */
function initSmartScout(csrfToken, showToast) {
  var scoutContainer = document.getElementById('smart-scout');
  if (!scoutContainer) return;

  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function deriveEmbedUrl(url, previewUrl, platform) {
    var candidate = previewUrl || url || '';
    if (!candidate) return null;

    // 1. YouTube watch, embed, or shorts
    var ytMatch = candidate.match(/(?:youtu\.be\/|youtube(?:-nocookie)?\.com\/(?:watch\?v=|embed\/|shorts\/))([a-zA-Z0-9_-]{11})/);
    if (ytMatch && ytMatch[1]) {
      return 'https://www.youtube-nocookie.com/embed/' + ytMatch[1];
    }

    // 2. Spotify
    var spMatch = candidate.match(/open\.spotify\.com\/(?:intl-[a-z]+\/)?(track|album|artist|playlist)\/([a-zA-Z0-9]{15,30})/);
    if (spMatch && spMatch[1] && spMatch[2]) {
      return 'https://open.spotify.com/embed/' + spMatch[1] + '/' + spMatch[2];
    }

    // 3. SoundCloud
    if (candidate.indexOf('soundcloud.com') !== -1 && candidate.indexOf('api.soundcloud.com') === -1 && candidate.indexOf('w.soundcloud.com') === -1) {
      var parts = candidate.replace(/^https?:\/\/(?:www\.)?soundcloud\.com\//, '').split('/');
      if (parts.length >= 2 && parts[0] && parts[1]) {
        var trackUrl = 'https://soundcloud.com/' + parts[0] + '/' + parts[1].split('?')[0];
        return 'https://w.soundcloud.com/player/?url=' + encodeURIComponent(trackUrl) + '&visual=false';
      }
    }

    return null;
  }

  function detectPlatformSlugJs(url) {
    var u = (url || '').toLowerCase();
    if (u.indexOf('youtube.com') !== -1 || u.indexOf('youtu.be') !== -1) return 'youtube';
    if (u.indexOf('spotify.com') !== -1) return 'spotify';
    if (u.indexOf('soundcloud.com') !== -1) return 'soundcloud';
    if (u.indexOf('bandcamp.com') !== -1) return 'bandcamp';
    if (u.indexOf('music.apple.com') !== -1 || u.indexOf('itunes.apple.com') !== -1) return 'apple_music';
    if (u.indexOf('x.com') !== -1 || u.indexOf('twitter.com') !== -1) return 'x_twitter';
    if (u.indexOf('instagram.com') !== -1) return 'custom_web';
    if (u.indexOf('tiktok.com') !== -1) return 'custom_web';
    if (u.indexOf('rumble.com') !== -1) return 'rumble';
    if (u.indexOf('odysee.com') !== -1) return 'odysee';
    if (u.indexOf('substack.com') !== -1) return 'substack';
    if (u.indexOf('github.com') !== -1) return 'github';
    if (u.indexOf('t.me') !== -1 || u.indexOf('telegram.me') !== -1) return 'telegram';
    return 'custom_web';
  }

  function deriveHandleDisplayJs(url, slug) {
    try {
      var parsed = new URL(url);
      var path = parsed.pathname.replace(/^\/|\/$/g, '');
      var parts = path.split('/').filter(Boolean);
      if (url.indexOf('instagram.com') !== -1 && parts.length > 0) {
        return 'Instagram · @' + parts[0].replace(/^@/, '');
      }
      if (url.indexOf('tiktok.com') !== -1 && parts.length > 0) {
        return 'TikTok · @' + parts[0].replace(/^@/, '');
      }
      if (slug === 'youtube') {
        if (parts.length > 0 && parts[0].startsWith('@')) return parts[0];
        if (parts.length > 1 && parts[0] === 'c') return '@' + parts[1];
        return '@' + (parts[0] || 'YouTube');
      }
      if (slug === 'x_twitter' && parts.length > 0) {
        return '@' + parts[0].replace(/^@/, '');
      }
      return parts[parts.length - 1] || parsed.hostname;
    } catch (e) {
      return url;
    }
  }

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

  function renderLinkRowHtml(l) {
    var lidx = l._origIdx;
    var isChecked = (l.tier === 'primary' && !l.already_linked);
    if (l.selected !== undefined) {
      isChecked = (l.selected && !l.already_linked);
    }
    var alreadyNote = l.already_linked ? ' <span class="text-slate-400 text-[10px] italic shrink-0">(saved)</span>' : '';
    var domainDisp = l.domain_display || l.url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '');
    var handleDisp = l.handle_display || l.url;
    var platformSlug = l.platform_slug || 'web';

    return '<div class="scout-link-row-wrapper border border-slate-100 dark:border-slate-800/80 rounded p-2 hover:bg-slate-50/80 dark:hover:bg-slate-900/60 transition-colors">' +
      '<div class="flex items-center justify-between gap-2 flex-wrap sm:flex-nowrap">' +
        // Left: Checkbox + Platform Badge + Humanized Handle
        '<label class="flex items-center gap-2 min-w-0 cursor-pointer select-none">' +
          '<input type="checkbox" class="scout-link-check accent-emerald-500 w-3.5 h-3.5 shrink-0" data-idx="' + lidx + '" ' + (isChecked ? 'checked' : '') + '>' +
          '<span class="font-bold text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-emerald-600 dark:text-emerald-400 uppercase shrink-0">[' + escapeHtml(platformSlug) + ']</span>' +
          '<span class="font-medium text-slate-800 dark:text-slate-200 truncate">' + escapeHtml(handleDisp) + '</span>' +
          alreadyNote +
        '</label>' +

        // Middle: Monospace domain_display
        '<span class="font-mono text-[11px] text-slate-400 dark:text-slate-500 truncate hidden md:inline shrink min-w-0" title="' + escapeHtml(l.url) + '">' +
          escapeHtml(domainDisp) +
        '</span>' +

        // Right: [ ↗ ] direct link & [ 👁 Preview ] button
        '<div class="flex items-center gap-1.5 shrink-0 ml-auto">' +
          '<a href="' + escapeHtml(l.url) + '" target="_blank" rel="noopener noreferrer" class="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 text-[11px] font-mono transition" title="Open external URL in new tab">↗</a>' +
          '<button type="button" class="scout-preview-toggle-btn px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-[11px] font-mono transition cursor-pointer flex items-center gap-1" data-url="' + escapeHtml(l.url) + '" data-preview-url="' + escapeHtml(l.preview_url || '') + '" data-platform="' + escapeHtml(platformSlug) + '">' +
            '<span>👁 Preview</span>' +
          '</button>' +
        '</div>' +
      '</div>' +
      // Inline preview drawer container
      '<div class="scout-preview-drawer hidden mt-2.5 pt-2.5 border-t border-slate-200 dark:border-slate-800/80"></div>' +
    '</div>';
  }

  function attachPreviewHandler(btn) {
    btn.addEventListener('click', function(e) {
      e.preventDefault();
      e.stopPropagation();
      var rowWrapper = this.closest('.scout-link-row-wrapper');
      var drawer = rowWrapper ? rowWrapper.querySelector('.scout-preview-drawer') : null;
      if (!drawer) return;

      var isOpen = !drawer.classList.contains('hidden');
      if (isOpen) {
        drawer.classList.add('hidden');
        this.innerHTML = '<span>👁 Preview</span>';
        return;
      }

      drawer.classList.remove('hidden');
      this.innerHTML = '<span>✕ Close</span>';

      if (drawer.dataset.loaded === 'true') {
        return;
      }

      var targetUrl = this.dataset.url;
      var previewUrl = this.dataset.previewUrl;
      var platform = this.dataset.platform;

      // Instant embed check
      var instantEmbedUrl = deriveEmbedUrl(targetUrl, previewUrl, platform);
      if (instantEmbedUrl) {
        drawer.dataset.loaded = 'true';
        drawer.innerHTML = '<iframe src="' + escapeHtml(instantEmbedUrl) + '" width="100%" height="200" frameborder="0" loading="lazy" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-presentation" class="rounded border border-slate-200 dark:border-slate-800 shadow-sm"></iframe>';
        return;
      }

      // On-demand inspection
      drawer.innerHTML = '<div class="p-3 text-[11px] font-mono text-slate-500 animate-pulse flex items-center gap-2">' +
        '<span class="w-2 h-2 rounded-full bg-emerald-500 animate-ping"></span>' +
        '<span>Inspecting destination metadata...</span>' +
      '</div>';

      fetch('/api/v1/scout/inspect-url/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({ url: targetUrl })
      })
      .then(function(r) { return r.json().then(function(d) { return { status: r.status, data: d }; }); })
      .then(function(res) {
        drawer.dataset.loaded = 'true';
        if (res.status === 200 && res.data.valid) {
          var d = res.data;
          if (d.embed_url) {
            drawer.innerHTML = '<iframe src="' + escapeHtml(d.embed_url) + '" width="100%" height="200" frameborder="0" loading="lazy" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-presentation" class="rounded border border-slate-200 dark:border-slate-800 shadow-sm"></iframe>';
          } else {
            var statusPill = d.status_code
              ? '<span class="px-1.5 py-0.5 rounded font-mono text-[10px] ' + (d.status_code >= 200 && d.status_code < 400 ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-800' : 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-400 border border-rose-300 dark:border-rose-800') + '">● ' + d.status_code + ' OK</span>'
              : '<span class="px-1.5 py-0.5 rounded font-mono text-[10px] bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400">● Live Page</span>';

            var imgHtml = d.image
              ? '<img src="' + escapeHtml(d.image) + '" class="w-16 h-16 sm:w-20 sm:h-20 rounded-lg object-cover border border-slate-200 dark:border-slate-800 shrink-0 bg-slate-100 dark:bg-slate-900" onerror="this.remove()">'
              : '';

            drawer.innerHTML = '<div class="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/80 dark:border-slate-800 flex items-start gap-3">' +
              imgHtml +
              '<div class="flex-1 min-w-0 space-y-1">' +
                '<div class="flex items-center gap-2 flex-wrap">' +
                  statusPill +
                  '<span class="font-bold text-slate-900 dark:text-slate-100 text-xs truncate">' + escapeHtml(d.title || 'Page Metadata') + '</span>' +
                '</div>' +
                (d.description ? '<p class="text-[11px] text-slate-600 dark:text-slate-400 line-clamp-2 leading-relaxed">' + escapeHtml(d.description) + '</p>' : '') +
                '<a href="' + escapeHtml(d.url) + '" target="_blank" rel="noopener noreferrer" class="text-[10px] font-mono text-emerald-600 dark:text-emerald-400 hover:underline truncate block">' + escapeHtml(d.url) + '</a>' +
              '</div>' +
            '</div>';
          }
        } else {
          drawer.innerHTML = '<div class="p-2 text-rose-500 font-mono text-[11px]">Inspection error: ' + escapeHtml(res.data.error || 'Failed to inspect URL') + '</div>';
        }
      })
      .catch(function() {
        drawer.innerHTML = '<div class="p-2 text-rose-500 font-mono text-[11px]">Network error during inspection.</div>';
      });
    });
  }

  function renderCandidateCards(candidates) {
    if (!resultsContainer || !resultsList) return;
    resultsList.innerHTML = '';

    candidates.forEach(function(c, idx) {
      var card = document.createElement('div');
      card.className = 'scout-candidate-card p-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-950 font-mono text-xs shadow-sm space-y-3';
      card.dataset.index = idx;

      var matchedId = c.matched_creator_id || c.existing_creator_id || '';
      card.dataset.existingId = matchedId;
      card.dataset.matchedCreatorId = matchedId;

      var isExisting = Boolean(c.is_enrichment || matchedId);

      var badgeHtml = isExisting
        ? '<span class="px-2 py-0.5 rounded bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-400 border border-amber-300 dark:border-amber-800 font-bold text-[10px]">[ EXISTING LISTING · MERGES NEW LINKS ]</span>'
        : '<span class="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-800 font-bold text-[10px]">[ NEW LISTING ]</span>';

      var primaryLinks = [];
      var referenceLinks = [];

      (c.links || []).forEach(function(l, lidx) {
        l._origIdx = lidx;
        if (l.tier === 'reference') {
          referenceLinks.push(l);
        } else {
          primaryLinks.push(l);
        }
      });

      var primaryRows = primaryLinks.map(renderLinkRowHtml).join('');
      var primaryContainerHtml = '<div class="scout-primary-links-list space-y-1.5">' +
        (primaryRows || '<span class="text-slate-400 italic text-[11px] scout-no-primary-msg">No primary links discovered.</span>') +
      '</div>';

      var addLinkHtml = '<div class="scout-add-link-row mt-2.5 pt-2 border-t border-slate-100 dark:border-slate-800/80 flex items-center gap-1.5">' +
        '<input type="url" class="scout-add-link-input flex-1 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1 text-xs text-slate-800 dark:text-slate-200 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus:border-emerald-500 font-mono" placeholder="Paste extra URL (e.g. second YouTube, IG)...">' +
        '<button type="button" class="scout-add-link-btn px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300 hover:text-emerald-600 dark:hover:text-emerald-400 border border-slate-300 dark:border-slate-700 text-xs font-mono transition cursor-pointer shrink-0">' +
          '+ Add' +
        '</button>' +
      '</div>';

      var referenceHtml = '';

      if (referenceLinks.length > 0) {
        var refRows = referenceLinks.map(renderLinkRowHtml).join('');
        referenceHtml = '<details class="scout-reference-details group mt-2 pt-2 border-t border-dashed border-slate-200 dark:border-slate-800">' +
          '<summary class="cursor-pointer text-[11px] font-mono text-slate-500 hover:text-emerald-500 select-none flex items-center gap-1.5 py-1">' +
            '<span class="transition-transform group-open:rotate-90">▸</span>' +
            '<span>Reference & Database Links (' + referenceLinks.length + ') — unchecked by default</span>' +
          '</summary>' +
          '<div class="space-y-1.5 mt-2 pl-2 border-l-2 border-slate-200 dark:border-slate-800">' +
            refRows +
          '</div>' +
        '</details>';
      }

      var allLinksHtml = '<div class="space-y-1.5">' +
        primaryContainerHtml +
        addLinkHtml +
        referenceHtml +
      '</div>';

      var nameInputHtml = isExisting
        ? '<div class="flex items-center justify-between mb-1">' +
            '<label class="block text-[10px] text-slate-500 uppercase">Creator Name</label>' +
            '<span class="text-[10px] text-amber-500 font-normal">🔒 Canonical name locked</span>' +
          '</div>' +
          '<input type="text" readonly class="scout-input-name w-full bg-slate-100 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-xs text-slate-500 dark:text-slate-400 cursor-not-allowed select-none" value="' + escapeHtml(c.name || '') + '">'
        : '<div class="flex items-center justify-between mb-1">' +
            '<label class="block text-[10px] text-slate-500 uppercase">Creator Name</label>' +
          '</div>' +
          '<input type="text" class="scout-input-name w-full bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus:border-emerald-500" value="' + escapeHtml(c.name || '') + '">';

      card.innerHTML = '<div class="flex items-center justify-between flex-wrap gap-2 pb-2 border-b border-slate-100 dark:border-slate-800">' +
        '<div class="flex items-center gap-2">' + badgeHtml + '<span class="text-slate-400 text-[11px] truncate max-w-xs">' + escapeHtml(c.query || '') + '</span></div>' +
        '</div>' +
        '<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">' +
          '<div>' +
            nameInputHtml +
          '</div>' +
          '<div>' +
            '<div class="flex items-center justify-between mb-1"><label class="block text-[10px] text-slate-500 uppercase">Pillar</label></div>' +
            '<input type="text" class="scout-input-pillar w-full bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100 uppercase" value="' + escapeHtml(c.pillar || 'music') + '">' +
          '</div>' +
        '</div>' +
        '<div>' +
          '<label class="block text-[10px] text-slate-500 uppercase mb-1">Discovered Links (Check to Save)</label>' +
          allLinksHtml +
        '</div>';

      // Attach inline preview toggle handlers
      card.querySelectorAll('.scout-preview-toggle-btn').forEach(attachPreviewHandler);

      // Attach inline + Add Link handlers
      var addInput = card.querySelector('.scout-add-link-input');
      var addBtn = card.querySelector('.scout-add-link-btn');
      var primaryListEl = card.querySelector('.scout-primary-links-list');

      function handleAddLink() {
        if (!addInput || !primaryListEl) return;
        var rawVal = addInput.value.trim();
        if (!rawVal) return;
        if (!/^https?:\/\//i.test(rawVal) && !rawVal.startsWith('nostr:')) {
          rawVal = 'https://' + rawVal;
        }

        var pSlug = detectPlatformSlugJs(rawVal);
        var hDisp = deriveHandleDisplayJs(rawVal, pSlug);
        var dDisp = rawVal.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '');
        var newIdx = (c.links || []).length;

        var newLinkObj = {
          url: rawVal,
          domain_display: dDisp,
          handle_display: hDisp,
          platform_slug: pSlug,
          platform_label: pSlug.replace(/_/g, ' ').toUpperCase(),
          platform_icon: pSlug.slice(0, 3),
          tier: 'primary',
          selected: true,
          already_linked: false,
          _origIdx: newIdx
        };

        if (!c.links) c.links = [];
        c.links.push(newLinkObj);

        var noMsg = primaryListEl.querySelector('.scout-no-primary-msg');
        if (noMsg) noMsg.remove();

        var tempDiv = document.createElement('div');
        tempDiv.innerHTML = renderLinkRowHtml(newLinkObj);
        var newRowEl = tempDiv.firstElementChild;
        primaryListEl.appendChild(newRowEl);

        var previewBtn = newRowEl.querySelector('.scout-preview-toggle-btn');
        if (previewBtn) attachPreviewHandler(previewBtn);

        addInput.value = '';
        if (typeof showToast === 'function') {
          showToast('● added link to staged card');
        }
      }

      if (addBtn) {
        addBtn.addEventListener('click', function(e) {
          e.preventDefault();
          handleAddLink();
        });
      }
      if (addInput) {
        addInput.addEventListener('keydown', function(e) {
          if (e.key === 'Enter') {
            e.preventDefault();
            handleAddLink();
          }
        });
      }

      resultsList.appendChild(card);
    });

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
          matched_creator_id: card.dataset.matchedCreatorId || card.dataset.existingId || null,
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
