/* CCAF Course Content Guide (CCAF Case & Task Library script plus a marked flow-diagram block) — nav filter, theme, scroll-spy, copy buttons, flow animation. */

(function () {
  "use strict";

  var root = document.documentElement;

  /* ---------------------------------------------------------- theme */

  var themeBtn = document.getElementById("themeToggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem("ccaf-theme", next); } catch (e) { /* private mode */ }
    });
  }

  /* ---------------------------------------------------------- drawers */

  // On narrow screens the index and assistant rails slide in over the page.
  // A drawer only exists while its topbar button is displayed (see app.css).
  var scrim = document.getElementById("scrim");
  var drawers = [];

  function drawer(btn, panel) {
    if (!btn || !panel) return null;
    var d = {
      btn: btn,
      panel: panel,
      active: function () { return getComputedStyle(btn).display !== "none"; },
      isOpen: function () { return panel.classList.contains("is-open"); }
    };
    btn.addEventListener("click", function () { setOpen(d, !d.isOpen()); });
    drawers.push(d);
    return d;
  }

  function setOpen(d, open) {
    drawers.forEach(function (o) {
      var on = o === d && open;
      o.panel.classList.toggle("is-open", on);
      o.btn.setAttribute("aria-expanded", String(on));
    });
    if (scrim) scrim.classList.toggle("is-open", open);
    document.body.classList.toggle("drawer-open", open);
  }

  function closeDrawers() {
    if (drawers.some(function (d) { return d.isOpen(); })) setOpen(null, false);
  }

  var rail = document.getElementById("railLeft");
  var navDrawer = drawer(document.getElementById("navToggle"), rail);
  drawer(document.getElementById("aiToggle"), document.getElementById("railRight"));

  if (rail) {
    rail.addEventListener("click", function (e) {
      if (e.target.closest(".nav-link")) closeDrawers();
    });
  }
  if (scrim) scrim.addEventListener("click", closeDrawers);
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeDrawers();
  });
  // Widening the window turns a drawer back into a rail; drop the scrim with it.
  window.addEventListener("resize", function () {
    if (drawers.some(function (d) { return d.isOpen() && !d.active(); })) setOpen(null, false);
  });

  /* ---------------------------------------------------------- toc */

  // Collapsed on phones, where it would otherwise fill the first screen.
  var toc = document.querySelector(".toc");
  if (toc && window.matchMedia && window.matchMedia("(max-width: 600px)").matches) {
    toc.open = false;
  }

  /* ---------------------------------------------------------- nav filter */

  var filter = document.getElementById("navFilter");
  if (filter) {
    var links = Array.prototype.slice.call(document.querySelectorAll(".nav-link"));
    var groups = Array.prototype.slice.call(document.querySelectorAll(".nav-group"));

    var apply = function () {
      var q = filter.value.trim().toLowerCase();
      links.forEach(function (a) {
        var hit = !q || (a.dataset.search || "").indexOf(q) !== -1;
        a.classList.toggle("is-hidden", !hit);
      });
      groups.forEach(function (g) {
        var any = g.querySelector(".nav-link:not(.is-hidden)");
        g.classList.toggle("is-hidden", !any);
      });
    };

    // The index is off-screen in drawer mode; show it so the filter visibly works.
    var reveal = function () {
      if (navDrawer && navDrawer.active() && !navDrawer.isOpen()) setOpen(navDrawer, true);
    };

    filter.addEventListener("input", apply);
    filter.addEventListener("input", reveal);
    filter.addEventListener("focus", reveal);
    filter.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { filter.value = ""; apply(); filter.blur(); }
      if (e.key === "Enter") {
        var first = document.querySelector(".nav-link:not(.is-hidden)");
        if (first) first.click();
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "/" && document.activeElement !== filter) {
        e.preventDefault();
        filter.focus();
        filter.select();
      }
    });
  }

  /* ---------------------------------------------------------- copy code */

  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".copy");
    if (!btn) return;
    var code = btn.parentNode.querySelector("code");
    if (!code) return;

    var done = function () {
      btn.textContent = "Copied";
      btn.classList.add("done");
      setTimeout(function () {
        btn.textContent = "Copy";
        btn.classList.remove("done");
      }, 1400);
    };

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(code.textContent).then(done, fallback);
    } else {
      fallback();
    }

    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = code.textContent;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } catch (err) { /* blocked */ }
      document.body.removeChild(ta);
    }
  });

  /* ---------------------------------------------------------- scroll state */

  var bar = document.getElementById("progressBar");
  var headings = Array.prototype.slice.call(document.querySelectorAll(".doc-h"));
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc-link"));
  var ticking = false;

  function onScroll() {
    if (bar) {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      bar.style.width = (max > 0 ? (window.scrollY / max) * 100 : 0) + "%";
    }
    if (headings.length && tocLinks.length) {
      var line = window.scrollY + 140;
      var active = headings[0];
      for (var i = 0; i < headings.length; i++) {
        if (headings[i].offsetTop <= line) active = headings[i];
      }
      tocLinks.forEach(function (a) {
        a.classList.toggle("is-active", a.getAttribute("href") === "#" + active.id);
      });
    }
    ticking = false;
  }

  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(onScroll); }
  }, { passive: true });
  onScroll();

  /* ---------------------------------------------------------- flow diagrams (course guide) */

  // Each lecture's flow plays the first time it scrolls into view; Replay runs it
  // again. Before that it waits dimmed (.is-armed). The animation itself is CSS.
  var flows = Array.prototype.slice.call(document.querySelectorAll(".flow"));

  function playFlow(fig) {
    fig.classList.remove("is-playing");
    void fig.offsetWidth;  // reflow so the CSS animations start from the top
    fig.classList.add("is-playing");
  }

  if (flows.length) {
    if ("IntersectionObserver" in window) {
      var flowSeen = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) { playFlow(e.target); flowSeen.unobserve(e.target); }
        });
      }, { threshold: 0.35 });
      flows.forEach(function (f) { f.classList.add("is-armed"); flowSeen.observe(f); });
    } else {
      flows.forEach(playFlow);
    }
    document.addEventListener("click", function (e) {
      var btn = e.target.closest(".flow-replay");
      if (btn) playFlow(btn.closest(".flow"));
    });
  }

  /* ---------------------------------------------------------- page data */

  var node = document.getElementById("ccaf-page");
  if (!node) return;

  var page;
  try { page = JSON.parse(node.textContent); } catch (e) { return; }

  // Exposed so an AI panel can use the page as context without refetching.
  window.CCAF = {
    page: page,
    text: function () {
      return page.blocks.map(function (b) {
        if (b.kind === "table") {
          return b.rows.map(function (r) { return r.join("\t"); }).join("\n");
        }
        return b.lines.join("\n");
      }).join("\n\n");
    }
  };

  var status = document.getElementById("aiStatus");
  if (status) {
    var words = window.CCAF.text().split(/\s+/).filter(Boolean).length;
    status.textContent = page.blocks.length + " blocks · ~" + words.toLocaleString() + " words of context ready";
  }

  /* ---------------------------------------------------------- assistant */

  var PROVIDERS = {
    openai: { label: "OpenAI", model: "gpt-4o-mini", wire: "openai",
              url: "https://api.openai.com/v1/chat/completions" },
    claude: { label: "Claude", model: "claude-sonnet-4-20250514", wire: "anthropic",
              url: "https://api.anthropic.com/v1/messages" },
    groq:   { label: "Groq", model: "llama-3.3-70b-versatile", wire: "openai",
              url: "https://api.groq.com/openai/v1/chat/completions" },
    gemini: { label: "Gemini", model: "gemini-2.5-flash", wire: "gemini",
              url: "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent" },
    grok:   { label: "Grok", model: "grok-2-latest", wire: "openai",
              url: "https://api.x.ai/v1/chat/completions" }
  };

  var STORE = "ccaf-ai";
  var setup = document.getElementById("aiSetup");
  var form = document.getElementById("aiForm");
  var chat = document.getElementById("aiChat");
  if (!setup || !form || !chat) return;

  var selProvider = document.getElementById("aiProvider");
  var inpModel = document.getElementById("aiModel");
  var inpKey = document.getElementById("aiKey");
  var chkRemember = document.getElementById("aiRemember");
  var log = document.getElementById("aiLog");
  var dot = document.getElementById("aiDot");

  var session = null;   // key held in memory when "remember" is off
  var history = [];

  function saved() {
    try {
      var raw = localStorage.getItem(STORE);
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }

  // Optional key baked in from .env at build time.
  function injected() {
    var n = document.getElementById("ccaf-config");
    if (!n) return null;
    try {
      var c = JSON.parse(n.textContent);
      return c && c.key ? c : null;
    } catch (e) { return null; }
  }

  function show(which) {
    setup.hidden = which !== "setup";
    form.hidden = which !== "form";
    chat.hidden = which !== "chat";
  }

  function creds() { return session || saved() || injected(); }

  function connect(c) {
    document.getElementById("aiConn").textContent =
      PROVIDERS[c.provider].label + " · " + c.model + (c.fromEnv ? " · .env" : "");
    if (dot) dot.classList.add("live");
    show("chat");
  }

  function syncModel() {
    inpModel.value = PROVIDERS[selProvider.value].model;
  }
  selProvider.addEventListener("change", syncModel);

  document.getElementById("aiConnect").addEventListener("click", function () {
    var c = creds();
    selProvider.value = (c && c.provider) || "gemini";
    syncModel();
    if (c && c.model) inpModel.value = c.model;
    show("form");
    inpKey.focus();
  });

  document.getElementById("aiCancel").addEventListener("click", function () {
    show(creds() ? "chat" : "setup");
  });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var key = inpKey.value.trim();
    if (!key) { inpKey.focus(); return; }
    var c = { provider: selProvider.value, model: inpModel.value.trim() || PROVIDERS[selProvider.value].model, key: key };
    if (chkRemember.checked) {
      try { localStorage.setItem(STORE, JSON.stringify(c)); } catch (err) { /* quota/private */ }
      session = null;
    } else {
      session = c;
      try { localStorage.removeItem(STORE); } catch (err) { /* ignore */ }
    }
    inpKey.value = "";
    connect(c);
  });

  document.getElementById("aiForget").addEventListener("click", function () {
    session = null;
    history = [];
    try { localStorage.removeItem(STORE); } catch (e) { /* ignore */ }
    log.innerHTML = "";
    if (dot) dot.classList.remove("live");
    show("setup");
  });

  function bubble(cls, text) {
    var d = document.createElement("div");
    d.className = "ai-msg " + cls;
    d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }

  function context() {
    var body = window.CCAF.text();
    if (body.length > 12000) body = body.slice(0, 12000) + "\n…[truncated]";
    return "You are helping someone study for the CCAF exam. Answer only from the " +
      "page below; say so if it does not contain the answer.\n\n" +
      "PAGE: " + page.serial + " — " + page.title + "\n\n" + body;
  }

  function buildRequest(c, question) {
    var p = PROVIDERS[c.provider];
    var url = p.url.replace("{model}", encodeURIComponent(c.model));
    var headers = { "Content-Type": "application/json" };
    var body;

    if (p.wire === "anthropic") {
      headers["x-api-key"] = c.key;
      headers["anthropic-version"] = "2023-06-01";
      // Anthropic rejects browser origins without this opt-in.
      headers["anthropic-dangerous-direct-browser-access"] = "true";
      body = { model: c.model, max_tokens: 1024, system: context(),
               messages: history.concat([{ role: "user", content: question }]) };
    } else if (p.wire === "gemini") {
      headers["x-goog-api-key"] = c.key;
      body = {
        systemInstruction: { parts: [{ text: context() }] },
        contents: history.map(function (m) {
          return { role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] };
        }).concat([{ role: "user", parts: [{ text: question }] }])
      };
    } else {
      headers.Authorization = "Bearer " + c.key;
      body = { model: c.model, messages:
        [{ role: "system", content: context() }]
          .concat(history, [{ role: "user", content: question }]) };
    }
    return { url: url, headers: headers, body: body, wire: p.wire };
  }

  function readReply(wire, data) {
    if (wire === "anthropic") {
      return (data.content || []).map(function (b) { return b.text || ""; }).join("").trim();
    }
    if (wire === "gemini") {
      var cand = (data.candidates || [])[0];
      return cand ? (cand.content.parts || []).map(function (p) { return p.text || ""; }).join("").trim() : "";
    }
    var choice = (data.choices || [])[0];
    return choice ? (choice.message.content || "").trim() : "";
  }

  var askForm = document.getElementById("aiAsk");
  var input = document.getElementById("aiInput");
  var sendBtn = document.getElementById("aiSend");

  askForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = input.value.trim();
    var c = creds();
    if (!q || !c) return;

    bubble("user", q);
    input.value = "";
    var pending = bubble("bot pending", "Thinking\u2026");
    sendBtn.disabled = true;

    var req = buildRequest(c, q);
    fetch(req.url, { method: "POST", headers: req.headers, body: JSON.stringify(req.body) })
      .then(function (r) {
        return r.text().then(function (t) {
          var data = {};
          try { data = JSON.parse(t); } catch (err) { /* non-JSON error body */ }
          if (!r.ok) {
            var msg = (data.error && (data.error.message || data.error.type)) || t.slice(0, 300);
            throw new Error("HTTP " + r.status + " — " + msg);
          }
          return data;
        });
      })
      .then(function (data) {
        var reply = readReply(req.wire, data) || "(empty response)";
        pending.remove();
        bubble("bot", reply);
        history.push({ role: "user", content: q }, { role: "assistant", content: reply });
        if (history.length > 8) history = history.slice(-8);
      })
      .catch(function (err) {
        pending.remove();
        bubble("err", err.message + "\n\nIf this is a CORS or network error, the provider may be blocking browser-origin calls.");
      })
      .then(function () { sendBtn.disabled = false; });
  });

  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) askForm.requestSubmit();
  });

  var existing = saved();
  if (existing && existing.key) {
    connect(existing);
  } else {
    var baked = injected();
    if (baked) {
      baked.fromEnv = true;
      connect(baked);
    } else {
      show("setup");
    }
  }

  /* ---------------------------------------------------------- prev/next keys */

  document.addEventListener("keydown", function (e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    var tag = (document.activeElement || {}).tagName;
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    var sel = e.key === "ArrowLeft" ? ".pager-link.prev" : e.key === "ArrowRight" ? ".pager-link.next" : null;
    if (!sel) return;
    var link = document.querySelector(sel);
    if (link) link.click();
  });
})();
