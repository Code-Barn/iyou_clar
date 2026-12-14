/**
 * notification_bell.js — Canonical Layer 1 Notification Bell & Drawer Controller
 *
 * Connects to iyou_noti (https://noti.iyou.me) via live SSE (/api/v1/stream/)
 * with automatic 30s visibility-aware polling fallback (/api/v1/summary/),
 * BroadcastChannel cross-tab sync, safe DOM rendering (no raw innerHTML on
 * untrusted notification text), and mobile drawer mutual exclusion against
 * #iyou-chat-dock-panel via iyou:noti:state / iyou:chat:state.
 *
 * Exposes: window.IyouNotificationBell, window.toggleNotificationDrawer
 * License: GPL-3.0-or-later — Copyright (C) 2026 David Byers dba Byers Brands
 */
(function () {
    "use strict";

    var SSE_ERROR_THRESHOLD = 3;
    var POLL_INTERVAL_MS = 30000;
    var FEED_LIMIT = 20;
    var BROADCAST_CHANNEL_NAME = "iyou_noti_sync";

    function isSafeHttpUrl(rawUrl) {
        if (typeof rawUrl !== "string") return false;
        var trimmed = rawUrl.trim();
        if (!trimmed) return false;
        return trimmed.indexOf("https://") === 0 || trimmed.indexOf("http://") === 0;
    }

    function formatRelativeTime(isoString) {
        if (!isoString) return "";
        var parsed = Date.parse(isoString);
        if (isNaN(parsed)) return "";
        var deltaSec = Math.max(0, Math.floor((Date.now() - parsed) / 1000));
        if (deltaSec < 60) return "just now";
        if (deltaSec < 3600) return Math.floor(deltaSec / 60) + "m ago";
        if (deltaSec < 86400) return Math.floor(deltaSec / 3600) + "h ago";
        return Math.floor(deltaSec / 86400) + "d ago";
    }

    function clearElement(el) {
        if (!el) return;
        while (el.firstChild) {
            el.removeChild(el.firstChild);
        }
    }

    function initNotificationBell() {
        var btn = document.getElementById("notification-bell-btn");
        var drawer = document.getElementById("notification-drawer");
        if (!btn || !drawer) return null;

        var baseUrl = String(btn.getAttribute("data-noti-base-url") || "https://noti.iyou.me").replace(/\/+$/, "");
        var token = String(btn.getAttribute("data-noti-token") || "").trim();
        var activeDid = String(btn.getAttribute("data-noti-did") || "").trim();

        // No-op cleanly when unauthenticated or when Bell token is unavailable (e.g. L0 / disabled)
        if (!token) return null;

        var container = document.getElementById("notification-bell-container") || btn.parentNode;
        var badgeEl = document.getElementById("notification-bell-badge");
        var liveDotEl = document.getElementById("noti-live-dot");
        var listEl = document.getElementById("noti-drawer-list");
        var markAllBtn = document.getElementById("noti-mark-all-btn");
        var closeBtn = document.getElementById("noti-drawer-close-btn");
        var laneButtons = drawer.querySelectorAll("[data-noti-lane]");

        var isOpen = false;
        var activeLane = "all";
        var eventSource = null;
        var consecutiveSseErrors = 0;
        var usingPollingFallback = false;
        var pollTimer = null;
        var lastSummary = {
            did: activeDid,
            unread_urgent: 0,
            unread_standard: 0,
            unread_quiet: 0,
            inbox_version: 0
        };
        var currentItems = [];

        var channel = null;
        if (typeof BroadcastChannel === "function") {
            try {
                channel = new BroadcastChannel(BROADCAST_CHANNEL_NAME);
                channel.onmessage = function (ev) {
                    var msg = ev && ev.data;
                    if (!msg || typeof msg !== "object") return;
                    if (activeDid && msg.did && msg.did !== activeDid) return;
                    if (msg.type === "summary_updated" && msg.summary) {
                        applySummary(msg.summary);
                        if (isOpen) {
                            fetchFeed();
                        }
                    }
                };
            } catch (err) {
                channel = null;
            }
        }

        function broadcastSummary(summary) {
            if (!channel || !summary) return;
            try {
                channel.postMessage({
                    type: "summary_updated",
                    did: activeDid,
                    summary: summary
                });
            } catch (err) {
                /* ignore cross-tab broadcast failures */
            }
        }

        function setLiveStatus(state) {
            if (!liveDotEl) return;
            if (state === "live") {
                liveDotEl.className = "w-2 h-2 rounded-full bg-emerald-500 animate-pulse shrink-0";
                liveDotEl.setAttribute("title", "Live stream connected");
            } else if (state === "polling") {
                liveDotEl.className = "w-2 h-2 rounded-full bg-amber-500 shrink-0";
                liveDotEl.setAttribute("title", "Polling fallback active");
            } else {
                liveDotEl.className = "w-2 h-2 rounded-full bg-slate-400 shrink-0";
                liveDotEl.setAttribute("title", "Disconnected");
            }
        }

        function applySummary(summary) {
            if (!summary || typeof summary !== "object") return;
            if (activeDid && summary.did && summary.did !== activeDid) return;

            var urgent = Math.max(0, parseInt(summary.unread_urgent, 10) || 0);
            var standard = Math.max(0, parseInt(summary.unread_standard, 10) || 0);
            var quiet = Math.max(0, parseInt(summary.unread_quiet, 10) || 0);

            lastSummary = Object.assign({}, lastSummary, summary, {
                unread_urgent: urgent,
                unread_standard: standard,
                unread_quiet: quiet
            });

            if (!badgeEl) return;

            var activeCount = urgent + standard;
            if (urgent > 0) {
                badgeEl.textContent = activeCount > 99 ? "99+" : String(activeCount);
                badgeEl.className = "flex absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-rose-500 text-white text-[10px] font-mono font-bold leading-4 items-center justify-center shadow-sm pointer-events-none";
                badgeEl.setAttribute("aria-label", urgent + " urgent unread notifications");
                return;
            }

            if (standard > 0) {
                badgeEl.textContent = standard > 99 ? "99+" : String(standard);
                badgeEl.className = "flex absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-blue-500 text-white text-[10px] font-mono font-bold leading-4 items-center justify-center shadow-sm pointer-events-none";
                badgeEl.setAttribute("aria-label", standard + " unread notifications");
                return;
            }

            if (quiet > 0) {
                badgeEl.textContent = "";
                badgeEl.className = "block absolute top-1 right-1 w-2 h-2 rounded-full bg-slate-400 dark:bg-slate-500 shadow-sm pointer-events-none";
                badgeEl.setAttribute("aria-label", quiet + " quiet unread notifications");
                return;
            }

            badgeEl.textContent = "";
            badgeEl.className = "hidden absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-blue-500 text-white text-[10px] font-mono font-bold leading-4 items-center justify-center shadow-sm pointer-events-none";
            badgeEl.removeAttribute("aria-label");
        }

        function authHeaders(extra) {
            var headers = {
                "Accept": "application/json",
                "Authorization": "Bearer " + token
            };
            if (extra) {
                Object.keys(extra).forEach(function (k) {
                    headers[k] = extra[k];
                });
            }
            return headers;
        }

        function fetchSummary() {
            if (typeof fetch !== "function") return Promise.resolve(null);
            return fetch(baseUrl + "/api/v1/summary/", {
                method: "GET",
                headers: authHeaders()
            })
                .then(function (res) {
                    if (!res || !res.ok) return null;
                    return res.json();
                })
                .then(function (data) {
                    if (data) applySummary(data);
                    return data;
                })
                .catch(function () {
                    return null;
                });
        }

        function renderStatusMessage(text, isError) {
            if (!listEl) return;
            clearElement(listEl);
            var msg = document.createElement("div");
            msg.className = isError
                ? "px-4 py-6 text-center text-[11px] text-rose-500 dark:text-rose-400"
                : "px-4 py-6 text-center text-[11px] text-slate-400 dark:text-slate-500";
            msg.textContent = text;
            listEl.appendChild(msg);
        }

        function priorityBadgeMeta(priority) {
            var p = String(priority || "standard").toLowerCase();
            if (p === "urgent") {
                return {
                    label: "URGENT",
                    cls: "bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300"
                };
            }
            if (p === "quiet") {
                return {
                    label: "QUIET",
                    cls: "bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400"
                };
            }
            return {
                label: "STANDARD",
                cls: "bg-blue-100 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300"
            };
        }

        function markIdsRead(ids, keepalive) {
            if (!Array.isArray(ids) || ids.length === 0 || typeof fetch !== "function") {
                return Promise.resolve(null);
            }
            return fetch(baseUrl + "/api/v1/read/", {
                method: "POST",
                keepalive: !!keepalive,
                headers: authHeaders({ "Content-Type": "application/json" }),
                body: JSON.stringify({ ids: ids })
            })
                .then(function (res) {
                    if (!res || !res.ok) return null;
                    return res.json();
                })
                .then(function (data) {
                    if (data) {
                        applySummary(data);
                        broadcastSummary(data);
                    }
                    return data;
                })
                .catch(function () {
                    return null;
                });
        }

        function markAllRead() {
            if (typeof fetch !== "function") return Promise.resolve(null);
            if (markAllBtn) markAllBtn.disabled = true;
            return fetch(baseUrl + "/api/v1/read/", {
                method: "POST",
                headers: authHeaders({ "Content-Type": "application/json" }),
                body: JSON.stringify({ all: true })
            })
                .then(function (res) {
                    if (!res || !res.ok) return null;
                    return res.json();
                })
                .then(function (data) {
                    if (data) {
                        applySummary(data);
                        broadcastSummary(data);
                    }
                    currentItems = currentItems.map(function (it) {
                        return Object.assign({}, it, { is_read: true });
                    });
                    renderFeedItems(currentItems);
                    return data;
                })
                .catch(function () {
                    return null;
                })
                .finally(function () {
                    if (markAllBtn) markAllBtn.disabled = false;
                });
        }

        function renderFeedItems(items) {
            if (!listEl) return;
            clearElement(listEl);

            if (!Array.isArray(items) || items.length === 0) {
                renderStatusMessage("All caught up — no notifications in this lane.", false);
                return;
            }

            items.forEach(function (item) {
                var row = document.createElement("button");
                row.type = "button";
                row.setAttribute("data-noti-item-id", String(item.id || ""));
                var unread = !item.is_read;
                row.className = "w-full text-left px-3 py-2.5 flex items-start gap-2.5 transition " +
                    (unread
                        ? "bg-blue-50/40 dark:bg-blue-950/20 hover:bg-blue-50/80 dark:hover:bg-blue-950/35"
                        : "hover:bg-slate-50 dark:hover:bg-slate-900/70 opacity-75");

                var dot = document.createElement("span");
                var prio = String(item.effective_priority || item.raw_priority || "standard").toLowerCase();
                dot.className = "mt-1.5 w-2 h-2 rounded-full shrink-0 " + (
                    !unread
                        ? "bg-transparent border border-slate-300 dark:border-slate-700"
                        : (prio === "urgent" ? "bg-rose-500" : (prio === "quiet" ? "bg-slate-400" : "bg-blue-500"))
                );
                row.appendChild(dot);

                var bodyWrap = document.createElement("div");
                bodyWrap.className = "min-w-0 flex-1 space-y-1";

                var metaRow = document.createElement("div");
                metaRow.className = "flex items-center justify-between gap-2";

                var leftTags = document.createElement("div");
                leftTags.className = "flex items-center gap-1.5 min-w-0";

                var appTag = document.createElement("span");
                appTag.className = "text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 truncate";
                appTag.textContent = "iyou_" + String(item.source_app || "noti");
                leftTags.appendChild(appTag);

                var prioMeta = priorityBadgeMeta(prio);
                var prioTag = document.createElement("span");
                prioTag.className = "text-[9px] px-1.5 py-0.5 rounded font-bold uppercase " + prioMeta.cls;
                prioTag.textContent = prioMeta.label;
                leftTags.appendChild(prioTag);

                if (item.group_count && item.group_count > 1) {
                    var countTag = document.createElement("span");
                    countTag.className = "text-[9px] px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-bold";
                    countTag.textContent = "×" + String(item.group_count);
                    leftTags.appendChild(countTag);
                }

                metaRow.appendChild(leftTags);

                var timeEl = document.createElement("span");
                timeEl.className = "text-[10px] text-slate-400 shrink-0";
                timeEl.textContent = formatRelativeTime(item.created_at);
                metaRow.appendChild(timeEl);

                bodyWrap.appendChild(metaRow);

                var titleEl = document.createElement("div");
                titleEl.className = "text-xs font-semibold text-slate-900 dark:text-slate-100 leading-snug break-words";
                titleEl.textContent = String(item.title || "");
                bodyWrap.appendChild(titleEl);

                if (item.body) {
                    var snippetEl = document.createElement("div");
                    snippetEl.className = "text-[11px] text-slate-600 dark:text-slate-400 leading-snug line-clamp-2 break-words";
                    snippetEl.textContent = String(item.body);
                    bodyWrap.appendChild(snippetEl);
                }

                if (item.actor_label) {
                    var actorEl = document.createElement("div");
                    actorEl.className = "text-[10px] text-slate-400 dark:text-slate-500 truncate";
                    actorEl.textContent = String(item.actor_label);
                    bodyWrap.appendChild(actorEl);
                }

                row.appendChild(bodyWrap);

                row.addEventListener("click", function () {
                    var ids = (Array.isArray(item.grouped_ids) && item.grouped_ids.length > 0)
                        ? item.grouped_ids
                        : (item.id ? [item.id] : []);
                    var targetUrl = isSafeHttpUrl(item.action_url) ? item.action_url.trim() : "";

                    item.is_read = true;
                    renderFeedItems(currentItems);

                    var readPromise = markIdsRead(ids, true);
                    if (targetUrl) {
                        readPromise.finally(function () {
                            window.location.href = targetUrl;
                        });
                    }
                });

                listEl.appendChild(row);
            });
        }

        function fetchFeed() {
            if (typeof fetch !== "function") return Promise.resolve(null);
            renderStatusMessage("Loading notifications...", false);
            var url = baseUrl + "/api/v1/feed/?grouped=1&limit=" + FEED_LIMIT;
            if (activeLane && activeLane !== "all") {
                url += "&priority=" + encodeURIComponent(activeLane);
            }
            return fetch(url, {
                method: "GET",
                headers: authHeaders()
            })
                .then(function (res) {
                    if (!res || !res.ok) {
                        throw new Error("HTTP " + (res ? res.status : "network"));
                    }
                    return res.json();
                })
                .then(function (data) {
                    if (activeDid && data && data.did && data.did !== activeDid) {
                        return null;
                    }
                    currentItems = (data && Array.isArray(data.items)) ? data.items : [];
                    renderFeedItems(currentItems);
                    return data;
                })
                .catch(function () {
                    renderStatusMessage("Unable to load notifications right now.", true);
                    return null;
                });
        }

        function updateLanePills() {
            laneButtons.forEach(function (pill) {
                var lane = pill.getAttribute("data-noti-lane");
                var selected = lane === activeLane;
                pill.setAttribute("aria-pressed", selected ? "true" : "false");
                pill.className = selected
                    ? "noti-lane-pill px-2.5 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider bg-blue-500 text-white transition shrink-0"
                    : "noti-lane-pill px-2.5 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider bg-slate-100 dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-800 transition shrink-0";
            });
        }

        function dispatchNotiState(open) {
            if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
                window.dispatchEvent(new CustomEvent("iyou:noti:state", { detail: { open: !!open } }));
            }
        }

        function openDrawer() {
            if (isOpen) return;
            isOpen = true;
            drawer.classList.remove("hidden");
            drawer.setAttribute("aria-hidden", "false");
            btn.setAttribute("aria-expanded", "true");
            dispatchNotiState(true);
            fetchFeed();
        }

        function closeDrawer() {
            if (!isOpen) return;
            isOpen = false;
            drawer.classList.add("hidden");
            drawer.setAttribute("aria-hidden", "true");
            btn.setAttribute("aria-expanded", "false");
            dispatchNotiState(false);
        }

        function toggleDrawer(e) {
            if (e && typeof e.stopPropagation === "function") e.stopPropagation();
            if (isOpen) {
                closeDrawer();
            } else {
                openDrawer();
            }
        }

        function stopPolling() {
            if (pollTimer) {
                clearTimeout(pollTimer);
                pollTimer = null;
            }
        }

        function scheduleNextPoll() {
            stopPolling();
            if (!usingPollingFallback) return;
            if (typeof document !== "undefined" && document.visibilityState && document.visibilityState !== "visible") {
                return;
            }
            pollTimer = setTimeout(function () {
                pollTimer = null;
                fetchSummary().finally(function () {
                    scheduleNextPoll();
                });
            }, POLL_INTERVAL_MS);
        }

        function startPollingFallback() {
            disconnectStream();
            usingPollingFallback = true;
            setLiveStatus("polling");
            fetchSummary().finally(function () {
                scheduleNextPoll();
            });
        }

        function disconnectStream() {
            if (eventSource) {
                try { eventSource.close(); } catch (err) { /* ignore */ }
                eventSource = null;
            }
        }

        function connectStream() {
            if (typeof document !== "undefined" && document.visibilityState && document.visibilityState !== "visible") {
                return;
            }
            if (usingPollingFallback) {
                scheduleNextPoll();
                return;
            }
            if (typeof EventSource !== "function") {
                startPollingFallback();
                return;
            }
            if (eventSource) return;

            var streamUrl = baseUrl + "/api/v1/stream/?token=" + encodeURIComponent(token);
            try {
                var es = new EventSource(streamUrl);
                eventSource = es;

                es.onopen = function () {
                    consecutiveSseErrors = 0;
                    setLiveStatus("live");
                };

                es.addEventListener("summary", function (ev) {
                    consecutiveSseErrors = 0;
                    setLiveStatus("live");
                    try {
                        var payload = JSON.parse(ev.data);
                        applySummary(payload);
                    } catch (err) { /* ignore malformed frame */ }
                });

                es.addEventListener("notification", function (ev) {
                    consecutiveSseErrors = 0;
                    try {
                        var item = JSON.parse(ev.data);
                        if (activeDid && item && item.recipient_did && item.recipient_did !== activeDid) {
                            return;
                        }
                        if (isOpen) {
                            fetchFeed();
                        }
                    } catch (err) { /* ignore malformed frame */ }
                });

                es.onerror = function () {
                    consecutiveSseErrors += 1;
                    if (consecutiveSseErrors >= SSE_ERROR_THRESHOLD) {
                        startPollingFallback();
                    } else {
                        setLiveStatus("disconnected");
                    }
                };
            } catch (err) {
                startPollingFallback();
            }
        }

        // Bind DOM interactions
        btn.addEventListener("click", toggleDrawer);

        if (closeBtn) {
            closeBtn.addEventListener("click", function (e) {
                if (e && typeof e.stopPropagation === "function") e.stopPropagation();
                closeDrawer();
            });
        }

        if (markAllBtn) {
            markAllBtn.addEventListener("click", function (e) {
                if (e && typeof e.stopPropagation === "function") e.stopPropagation();
                markAllRead();
            });
        }

        laneButtons.forEach(function (pill) {
            pill.addEventListener("click", function () {
                var nextLane = pill.getAttribute("data-noti-lane") || "all";
                if (nextLane === activeLane) return;
                activeLane = nextLane;
                updateLanePills();
                fetchFeed();
            });
        });

        // Mutual exclusion with #iyou-chat-dock-panel (OMNI-MOBILE-STRATEGY-V1 §3)
        window.addEventListener("iyou:chat:state", function (e) {
            if (e && e.detail && e.detail.open === true) {
                closeDrawer();
            }
        });

        // Escape & outside-click dismissal
        document.addEventListener("keydown", function (e) {
            if ((e.key === "Escape" || e.key === "Esc") && isOpen) {
                closeDrawer();
            }
        });

        document.addEventListener("click", function (e) {
            if (!isOpen) return;
            if (container && !container.contains(e.target)) {
                closeDrawer();
            }
        });

        // Visibility & lifecycle hygiene
        document.addEventListener("visibilitychange", function () {
            if (document.visibilityState === "visible") {
                if (usingPollingFallback) {
                    fetchSummary().finally(function () {
                        scheduleNextPoll();
                    });
                } else {
                    connectStream();
                }
            } else {
                disconnectStream();
                stopPolling();
            }
        });

        window.addEventListener("pagehide", function () {
            disconnectStream();
            stopPolling();
        });

        // Initial live connection
        connectStream();

        var api = {
            open: openDrawer,
            close: closeDrawer,
            toggle: toggleDrawer,
            refreshSummary: fetchSummary,
            refreshFeed: fetchFeed,
            markAllRead: markAllRead,
            getState: function () {
                return {
                    open: isOpen,
                    lane: activeLane,
                    did: activeDid,
                    polling: usingPollingFallback,
                    summary: lastSummary
                };
            }
        };

        window.IyouNotificationBell = api;
        window.toggleNotificationDrawer = toggleDrawer;
        return api;
    }

    if (typeof window !== "undefined" && !window.__iyouNotificationBellBound) {
        window.__iyouNotificationBellBound = true;
        if (typeof document !== "undefined" && document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", initNotificationBell);
        } else {
            initNotificationBell();
        }
    }
})();
