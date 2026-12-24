/* CCAF Case & Task Library — client-side behaviour for every generated page.
 *
 * Hand-written (build_site.py never regenerates it). Sections, in order:
 * theme, drawers, TOC, nav filter, copy buttons, scroll progress/spy, code
 * explanations, walk-through player, explainer flows, then (content pages
 * only) the embedded page data, the "Ask about this page" panel and ←/→ paging.
 *
 * One IIFE keeps everything out of the global scope. Note the early `return`s
 * at "page data": anything below them runs only on content pages that carry
 * #ccaf-page JSON and the assistant panel, never on the index page.
 */

(function () {
  "use strict";

  var root = document.documentElement;

  /* ---------------------------------------------------------- theme */

  // The inline script in <head> already applied the saved theme before first
  // paint; this button only flips it and remembers the choice.
  var themeBtn = document.getElementById("themeToggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;  // app.css swaps every colour variable on [data-theme="dark"]
      try { localStorage.setItem("ccaf-theme", next); } catch (e) { /* private mode */ }
    });
  }

  /* ---------------------------------------------------------- drawers */

  // On narrow screens the index and assistant rails slide in over the page.
  // A drawer only exists while its topbar button is displayed (see app.css).
  var scrim = document.getElementById("scrim");  // the dimming layer behind an open drawer
  var drawers = [];

  // Register a topbar button that opens/closes a side panel.
  function drawer(btn, panel) {
    if (!btn || !panel) return null;  // e.g. the index page has no Ask button
    var d = {
      btn: btn,
      panel: panel,
      // CSS hides the button on wide screens, where the panel is a fixed rail.
      active: function () { return getComputedStyle(btn).display !== "none"; },
      isOpen: function () { return panel.classList.contains("is-open"); }
    };
    btn.addEventListener("click", function () { setOpen(d, !d.isOpen()); });
    drawers.push(d);
    return d;
  }

  // Open drawer `d` (closing any other), or close them all when open is false.
  function setOpen(d, open) {
    drawers.forEach(function (o) {
      var on = o === d && open;
      o.panel.classList.toggle("is-open", on);
      o.btn.setAttribute("aria-expanded", String(on));  // announced by screen readers
    });
    if (scrim) scrim.classList.toggle("is-open", open);
    document.body.classList.toggle("drawer-open", open);  // stops the page scrolling underneath
  }

  function closeDrawers() {
    if (drawers.some(function (d) { return d.isOpen(); })) setOpen(null, false);
  }

  var rail = document.getElementById("railLeft");

  // Open the index at the page being read: scroll the rail (not the page) so
  // the current entry sits a third of the way down it.
  // A live example's back link names its entry (#nav-live-example2): highlight that one.
  var from = /^#nav-[\w-]+$/.test(location.hash) && document.getElementById(location.hash.slice(1));
  if (from) from.classList.add("is-current");
  var here = rail && rail.querySelector(".nav-link.is-current");
  if (here) {
    var top = here.getBoundingClientRect().top - rail.getBoundingClientRect().top;
    rail.scrollTop += top - rail.clientHeight / 3;
  }
  var navDrawer = drawer(document.getElementById("navToggle"), rail);
  drawer(document.getElementById("aiToggle"), document.getElementById("railRight"));

  // Picking a page in the drawer, tapping the scrim or pressing Esc closes it.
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

  // Typing in the topbar box hides index entries that don't match. Each link
  // carries a lowercase data-search string ("task 1.1 agentic loop …").
  var filter = document.getElementById("navFilter");
  if (filter) {
    var links = Array.prototype.slice.call(document.querySelectorAll(".nav-link"));
    var groups = Array.prototype.slice.call(document.querySelectorAll(".nav-group"));

    // Show matching links; hide a whole group when none of its links match.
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
    // Esc clears the filter; Enter opens the first page still listed.
    filter.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { filter.value = ""; apply(); filter.blur(); }
      if (e.key === "Enter") {
        var first = document.querySelector(".nav-link:not(.is-hidden)");
        if (first) first.click();
      }
    });
    // "/" anywhere focuses the filter (a common docs-site shortcut).
    document.addEventListener("keydown", function (e) {
      if (e.key === "/" && document.activeElement !== filter) {
        e.preventDefault();
        filter.focus();
        filter.select();
      }
    });
  }

  /* ---------------------------------------------------------- copy code */

  // One delegated listener serves every Copy button on the page.
  var ZWSP = String.fromCharCode(8203);  // zero-width space CSS inserts into empty lines
  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".copy");
    if (!btn) return;
    // The button sits in the block's .code-tools bar, so look up from the figure.
    var fig = btn.closest(".code");
    var code = fig && fig.querySelector("code");
    if (!code) return;
    // Each source line is its own .ln span; explanation (.note) lines are left
    // out, so what lands on the clipboard is exactly the original code.
    var text = Array.prototype.map.call(code.querySelectorAll(".ln"), function (s) {
      return s.textContent.split(ZWSP).join("");
    }).join("\n");

    // Brief "Copied" confirmation, then back to "Copy".
    var done = function () {
      btn.textContent = "Copied";
      btn.classList.add("done");
      setTimeout(function () {
        btn.textContent = "Copy";
        btn.classList.remove("done");
      }, 1400);
    };

    // The async Clipboard API needs a secure context (https or localhost); over
    // file:// or in older browsers, fall back to a hidden textarea + execCommand.
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else {
      fallback();
    }

    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } catch (err) { /* blocked */ }
      document.body.removeChild(ta);
    }
  });

  /* ---------------------------------------------------------- scroll state */

  // Two things follow the scroll position: the thin reading-progress bar under
  // the topbar, and the "On this page" link of the section being read.
  var bar = document.getElementById("progressBar");
  var headings = Array.prototype.slice.call(document.querySelectorAll(".doc-h"));
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc-link"));
  var ticking = false;  // true while an update is already queued for the next frame

  function onScroll() {
    if (bar) {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      bar.style.width = (max > 0 ? (window.scrollY / max) * 100 : 0) + "%";
    }
    if (headings.length && tocLinks.length) {
      // The active heading is the last one above a line 180px below the top
      // (under the sticky topbar, with room for a heading that sits a little
      // inside a card the browser scrolled to, as on the Mindmap).
      // Measured from the viewport, so a heading inside a positioned box
      // (decision trees, the Mindmap) still counts from the page top.
      var line = 180;
      var active = headings[0];
      for (var i = 0; i < headings.length; i++) {
        if (headings[i].getBoundingClientRect().top <= line) active = headings[i];
      }
      tocLinks.forEach(function (a) {
        a.classList.toggle("is-active", a.getAttribute("href") === "#" + active.id);
      });
    }
    ticking = false;
  }

  // Throttle to one update per animation frame; passive keeps scrolling smooth.
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(onScroll); }
  }, { passive: true });
  onScroll();  // set the initial state (e.g. when opened at a #heading link)

  /* ---------------------------------------------------------- code explanations */

  // Explanation lines (.note) are on by default; the choice applies to every
  // block and is remembered in this browser.
  var NOTES_KEY = "ccaf-notes";
  var notedBlocks = Array.prototype.slice.call(document.querySelectorAll(".code.has-notes"));
  var reduceMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  var each = function (list, fn) { Array.prototype.forEach.call(list, fn); };

  function setNotes(on) {
    notedBlocks.forEach(function (fig) {
      fig.classList.toggle("notes-off", !on);
      var b = fig.querySelector(".notes-toggle");
      if (b) b.setAttribute("aria-pressed", String(on));
    });
    try { localStorage.setItem(NOTES_KEY, on ? "on" : "off"); } catch (e) { /* private mode */ }
  }

  if (notedBlocks.length) {
    var notesPref = "on";
    try { notesPref = localStorage.getItem(NOTES_KEY) || "on"; } catch (e) { /* private mode */ }
    if (notesPref === "off") setNotes(false);
  }

  /* ---------------------------------------------------------- walk-through */

  // Steps through a block's explanations one at a time: the explained lines are
  // lit, everything else is dimmed, and the note is read out in a caption bar.
  var walk = null;

  function walkStop() {
    if (!walk) return;
    clearTimeout(walk.timer);
    each(walk.fig.querySelectorAll(".is-step"), function (el) { el.classList.remove("is-step"); });
    walk.fig.classList.remove("wt-on");
    walk.bar.parentNode.removeChild(walk.bar);
    walk.btn.textContent = "▶ Walk through";
    walk = null;
  }

  function walkShow(i) {
    var w = walk;
    w.i = Math.max(0, Math.min(i, w.steps.length - 1));
    var s = w.steps[w.i];
    each(w.fig.querySelectorAll(".is-step"), function (el) { el.classList.remove("is-step"); });
    s.note.classList.add("is-step");
    var first = null;
    for (var n = s.from; n <= s.to; n++) {
      var ln = w.fig.querySelector('.ln[data-n="' + n + '"]');
      if (ln) { ln.classList.add("is-step"); first = first || ln; }
    }
    w.count.textContent = (w.i + 1) + " / " + w.steps.length;
    w.text.textContent = "Line " + (s.from === s.to ? s.from : s.from + "–" + s.to) + ": " + s.text;
    if (first) first.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
  }

  function walkPlay(on) {
    var w = walk;
    clearTimeout(w.timer);
    w.playing = on;
    w.play.textContent = on ? "❚❚" : "▶";
    w.play.setAttribute("aria-label", on ? "Pause" : "Play");
    if (!on) return;
    var tick = function () {
      if (!walk || !walk.playing) return;
      if (walk.i >= walk.steps.length - 1) { walkPlay(false); return; }
      walkShow(walk.i + 1);
      walk.timer = setTimeout(tick, dwell(walk.steps[walk.i].text));
    };
    w.timer = setTimeout(tick, dwell(w.steps[w.i].text));
  }

  // Long notes stay on screen longer.
  function dwell(text) { return Math.min(9000, 2200 + text.length * 40); }

  function walkStart(fig) {
    walkStop();
    var steps = Array.prototype.map.call(fig.querySelectorAll(".note[data-from]"), function (n) {
      return { note: n, from: +n.dataset.from, to: +n.dataset.to, text: n.textContent.replace(/^(#|\/\/)\s*/, "") };
    });
    if (!steps.length) return;
    var bar = document.createElement("div");
    bar.className = "wt-bar";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Code walk-through");
    bar.innerHTML =
      '<span class="wt-count"></span><span class="wt-text" aria-live="polite"></span>' +
      '<span class="wt-ctrl">' +
      '<button type="button" data-wt="prev" aria-label="Previous step">‹</button>' +
      '<button type="button" data-wt="play" aria-label="Play">▶</button>' +
      '<button type="button" data-wt="next" aria-label="Next step">›</button>' +
      '<button type="button" data-wt="stop" aria-label="End walk-through">✕</button></span>';
    fig.appendChild(bar);
    fig.classList.add("wt-on");
    var btn = fig.querySelector(".walk");
    btn.textContent = "■ Stop";
    walk = {
      fig: fig, steps: steps, i: 0, timer: 0, playing: false, bar: bar, btn: btn,
      count: bar.querySelector(".wt-count"), text: bar.querySelector(".wt-text"),
      play: bar.querySelector('[data-wt="play"]')
    };
    walkShow(0);
    if (!reduceMotion) walkPlay(true);
  }

  document.addEventListener("click", function (e) {
    var t = e.target.closest(".notes-toggle, .walk, [data-wt]");
    if (!t) return;
    if (t.classList.contains("notes-toggle")) {
      setNotes(t.getAttribute("aria-pressed") !== "true");
    } else if (t.classList.contains("walk")) {
      var fig = t.closest(".code");
      if (walk && walk.fig === fig) walkStop(); else walkStart(fig);
    } else if (walk) {
      var act = t.dataset.wt;
      if (act === "stop") walkStop();
      else if (act === "play") walkPlay(!walk.playing);
      else { walkPlay(false); walkShow(walk.i + (act === "next" ? 1 : -1)); }
    }
  });

  // While a walk-through runs, ←/→ step through it instead of changing page.
  document.addEventListener("keydown", function (e) {
    if (!walk || e.metaKey || e.ctrlKey || e.altKey) return;
    var tag = (document.activeElement || {}).tagName;
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      walkPlay(false);
      walkShow(walk.i + (e.key === "ArrowRight" ? 1 : -1));
    } else if (e.key === "Escape") {
      walkStop();
    } else {
      return;
    }
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);

  /* ---------------------------------------------------------- explainer flows */

  // Ported from the CCAF-2 course guide. Each flow plays the first time it
  // scrolls into view; Replay runs it again. Before that it waits dimmed
  // (.is-armed). The animation itself is CSS (app.css "explainers"), which also
  // switches it off under prefers-reduced-motion; without JS it is static.
  var flows = Array.prototype.slice.call(document.querySelectorAll(".flow"));
  // Decision cards on the site-wide workflows play the same way (app.css
  // "site-wide workflows"): question, branch, options in turn, then the trap.
  // So do the decision trees, and the cheat-sheet and Mindmap blocks (which
  // just fade in and draw their branch).
  var players = flows.concat(Array.prototype.slice.call(
    document.querySelectorAll(".choice, .tree, .cs-block, .mm-block")));

  function playFlow(fig) {
    fig.classList.remove("is-playing");
    void fig.offsetWidth;  // reflow so the CSS animations start from the top
    fig.classList.add("is-playing");
  }

  // Lanes run left to right only while every step box gets ~110px; otherwise
  // (phones, or a 5-6 step lane in a narrow column) the flow is stacked.
  var STEP_MIN = 110, STEP_GAP = 26, LABEL_GAP = 14;
  function fitFlow(fig) {
    var most = 0, label = 0;
    each(fig.querySelectorAll(".flow-steps"), function (ol) { most = Math.max(most, ol.children.length); });
    // On the site-wide workflows (.flow--pages) the labels sit above their lanes.
    if (!fig.classList.contains("flow--pages") && !fig.classList.contains("mm-flow")) {
      each(fig.querySelectorAll(".flow-label"), function (l) { label = Math.max(label, l.offsetWidth + LABEL_GAP); });
    }
    var room = fig.querySelector(".flow-lanes").clientWidth - label;
    fig.classList.toggle("is-stacked", (room - (most - 1) * STEP_GAP) / most < STEP_MIN);
  }

  if (flows.length) {
    flows.forEach(fitFlow);
    if ("ResizeObserver" in window) {
      var flowSize = new ResizeObserver(function (entries) {
        entries.forEach(function (e) { fitFlow(e.target); });
      });
      flows.forEach(function (f) { flowSize.observe(f); });
    }
  }
  if (players.length) {
    if ("IntersectionObserver" in window && !reduceMotion) {
      // Play once 35% of the flow is visible, or once it fills half the screen
      // (a tall flow on a phone may never be 35% visible).
      var flowSeen = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting && (e.intersectionRatio >= 0.35 ||
              e.intersectionRect.height >= window.innerHeight * 0.5)) {
            playFlow(e.target);
            flowSeen.unobserve(e.target);
          }
        });
      }, { threshold: [0, 0.1, 0.2, 0.35] });
      players.forEach(function (f) { f.classList.add("is-armed"); flowSeen.observe(f); });
    }
    document.addEventListener("click", function (e) {
      var btn = e.target.closest(".flow-replay");
      if (!btn) return;
      var fig = btn.closest(".flow, .choice, .tree");
      if (fig.classList.contains("is-walking")) walkReset(fig, false);
      playFlow(fig);
    });
  }

  /* ---------------------------------------------------------- decision trees: walk it */

  // "Walk it" lets the reader answer each check: Yes lights that answer and
  // dims the rest; No dims this answer and moves to the next check (the last
  // answer, the fallback, is reached when every check says No). Pressing
  // Walk it again ends the walk.
  function walkTo(tree, k) {
    var rungs = tree.querySelectorAll(".tree-rung");
    each(rungs, function (r, i) {
      r.classList.toggle("is-current", i === k);
      r.classList.toggle("is-later", i > k);
      var w = r.querySelector(".tree-walk");
      if (w) w.hidden = i !== k;
    });
    var cur = rungs[k];
    if (cur && cur.classList.contains("tree-rung--else")) {
      cur.classList.remove("is-current");
      cur.classList.add("is-chosen");
    }
  }
  function walkReset(tree, on) {
    tree.classList.toggle("is-walking", on);
    tree.querySelector(".tree-walk-btn").setAttribute("aria-pressed", on ? "true" : "false");
    each(tree.querySelectorAll(".tree-rung"), function (r) {
      r.classList.remove("is-current", "is-later", "is-no", "is-chosen");
      var w = r.querySelector(".tree-walk");
      if (w) w.hidden = true;
    });
    if (on) walkTo(tree, 0);
  }
  each(document.querySelectorAll(".tree-walk-btn"), function (b) { b.hidden = false; });
  document.addEventListener("click", function (e) {
    var start = e.target.closest(".tree-walk-btn");
    if (start) {
      var t = start.closest(".tree");
      // Stop any animation first (its fill would hold every box lit), so the
      // walk starts from a fully lit tree.
      t.classList.remove("is-armed", "is-playing");
      walkReset(t, !t.classList.contains("is-walking"));
      return;
    }
    var go = e.target.closest(".tree-walk button");
    if (!go) return;
    var rung = go.closest(".tree-rung"), tree = go.closest(".tree");
    var rungs = Array.prototype.slice.call(tree.querySelectorAll(".tree-rung"));
    var k = rungs.indexOf(rung);
    go.parentNode.hidden = true;
    rung.classList.remove("is-current");
    if (go.dataset.go === "yes") {
      rung.classList.add("is-chosen");
      rungs.forEach(function (r, i) { if (i > k) r.classList.add("is-later"); });
    } else {
      rung.classList.add("is-no");
      if (k + 1 < rungs.length) walkTo(tree, k + 1);
    }
  });

  // Cheat sheets: print (or save as PDF) straight from the page.
  document.addEventListener("click", function (e) {
    if (e.target.closest(".cs-print")) window.print();
  });

  // A linked step jumps to the note that says "Step n:" in the code (the
  // browser follows the #step-n link). Explanations are switched back on if
  // they were hidden, and the note and its lines glow for a moment.
  document.addEventListener("click", function (e) {
    var a = e.target.closest(".flow-go");
    if (!a) return;
    var target = document.getElementById(a.getAttribute("href").slice(1));
    var fig = target && target.closest(".code");
    if (!fig) return;
    if (fig.classList.contains("notes-off")) setNotes(true);
    var note = target.nextElementSibling;
    while (note && !note.classList.contains("note")) note = note.nextElementSibling;
    if (!note) return;
    var lit = [note];
    for (var n = +note.dataset.from; n <= +note.dataset.to; n++) {
      var ln = fig.querySelector('.ln[data-n="' + n + '"]');
      if (ln) lit.push(ln);
    }
    lit.forEach(function (el) { el.classList.add("is-flash"); });
    setTimeout(function () {
      lit.forEach(function (el) { el.classList.remove("is-flash"); });
    }, 2200);
  });

  /* ---------------------------------------------------------- MCQ cards */

  // Each multiple-choice card (build_site.render_mcq) is one box: a step
  // tracker (Scenario → Question → Your answer → Why) and a panel per step.
  // The answer, each option's reason and the Why panel stay hidden until the
  // reader picks an option or presses Reveal. A multiple-response card
  // (.mcq--multi, data-select="N") has toggle buttons instead: the reader picks
  // N options, then presses Check, and only the exact set counts as right.
  // All the motion is CSS (app.css "mcq cards"): .is-in plays the tracker and
  // the panels in, .is-revealed dims the wrong options one by one (--w is each
  // one's turn), lights up the correct ones (--c) after all --wrong of them,
  // then step 4 and the Why panel. Without JS the card stays static with
  // everything shown.
  var mcqs = Array.prototype.slice.call(document.querySelectorAll(".mcq"));

  function mcqIn(card) {
    card.classList.remove("is-in");
    void card.offsetWidth;  // reflow so the animations start from the top
    card.classList.add("is-in");
  }

  function andList(items) {  // "B", "B and D", "A, B and D"
    return items.length < 2 ? items.join("") : items.slice(0, -1).join(", ") + " and " + items[items.length - 1];
  }

  function letterOf(li) { return li.getAttribute("data-letter"); }

  // `picks`: the options the reader chose ([] for Reveal without a pick).
  function mcqReveal(card, picks) {
    if (card.classList.contains("is-revealed")) return;
    var answers = card.getAttribute("data-answer").split(","), wrong = 0, right = 0;
    each(card.querySelectorAll(".mcq-opt"), function (li) {
      if (answers.indexOf(letterOf(li)) < 0) li.style.setProperty("--w", wrong++);
      else li.style.setProperty("--c", right++);
      li.classList.remove("is-chosen");
      var b = li.querySelector(".mcq-pick");
      b.setAttribute("aria-disabled", "true");
      b.setAttribute("aria-pressed", "false");
    });
    card.style.setProperty("--wrong", wrong);
    var verdict = card.querySelector(".mcq-verdict");
    verdict.textContent = "";
    var letters = picks.map(letterOf).sort(), ok = false;
    if (picks.length) {
      var hits = letters.filter(function (l) { return answers.indexOf(l) >= 0; }).length;
      ok = hits === answers.length && letters.length === answers.length;
      picks.forEach(function (li) {
        li.classList.add("is-picked");
        li.querySelector(".mcq-pick").setAttribute("aria-pressed", "true");
      });
      card.classList.add(ok ? "is-right" : "is-wrong");
      // One result line: "✓ Correct: you picked B." or "✗ You picked C. Correct answer: B";
      // multiple response: "✗ You picked B and C (1 of 2 right). Correct answers: B and D".
      var some = answers.length > 1 && hits ? " (" + hits + " of " + answers.length + " right)" : "";
      verdict.textContent = ok ? "✓ Correct: you picked " + andList(letters) + "."
                               : "✗ You picked " + andList(letters) + some + ". ";
    }
    card.classList.add("is-in", "is-revealed");
    // The practice assessments keep score from this (no picks: revealed without answering).
    var ev;
    try { ev = new CustomEvent("ccaf:mcq", { bubbles: true, detail: { letters: letters, right: ok } }); }
    catch (e) { return; }
    card.dispatchEvent(ev);
  }

  // Multiple response: toggle an option, at most N at a time; Check is enabled at exactly N.
  function mcqToggle(card, li) {
    if (card.classList.contains("is-revealed")) return;
    var need = +card.getAttribute("data-select"), on = li.classList.contains("is-chosen");
    if (!on && card.querySelectorAll(".mcq-opt.is-chosen").length >= need) return;  // unpick one first
    li.classList.toggle("is-chosen", !on);
    li.querySelector(".mcq-pick").setAttribute("aria-pressed", String(!on));
    mcqCount(card);
  }

  function mcqCount(card) {
    var check = card.querySelector(".mcq-check");
    if (!check) return;
    var need = +card.getAttribute("data-select"), got = card.querySelectorAll(".mcq-opt.is-chosen").length;
    card.querySelector(".mcq-picked").textContent = got + " of " + need + " picked";
    check.disabled = got !== need;
    card.classList.toggle("is-full", got === need);
  }

  function mcqReset(card) {
    card.classList.remove("is-revealed", "is-right", "is-wrong", "is-instant");
    card.querySelector(".mcq-verdict").textContent = "";
    each(card.querySelectorAll(".mcq-opt"), function (li) {
      li.classList.remove("is-picked", "is-chosen");
      li.style.removeProperty("--w");
      li.style.removeProperty("--c");
      var b = li.querySelector(".mcq-pick");
      b.removeAttribute("aria-disabled");
      b.setAttribute("aria-pressed", "false");
    });
    mcqCount(card);
    if (!reduceMotion) mcqIn(card);
  }

  // A tracker step scrolls to its panel (Why points at the options until answered).
  function mcqGo(card, key) {
    if (key === "why" && !card.classList.contains("is-revealed")) key = "answer";
    var panel = card.querySelector('[data-panel="' + key + '"]') || card;
    panel.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
  }

  if (mcqs.length) {
    mcqs.forEach(function (card) {
      card.classList.add("is-armed");
      each(card.querySelectorAll(".mcq-pick"), function (b) { b.setAttribute("aria-pressed", "false"); });
    });
    if ("IntersectionObserver" in window && !reduceMotion) {
      // Same trigger as the explainer flows: 35% visible, or half the screen.
      var mcqSeen = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting && (e.intersectionRatio >= 0.35 ||
              e.intersectionRect.height >= window.innerHeight * 0.5)) {
            mcqIn(e.target);
            mcqSeen.unobserve(e.target);
          }
        });
      }, { threshold: [0, 0.1, 0.2, 0.35] });
      mcqs.forEach(function (c) { mcqSeen.observe(c); });
    } else {
      mcqs.forEach(function (c) { c.classList.add("is-in"); });
    }
    document.addEventListener("click", function (e) {
      var t = e.target.closest(".mcq-pick, .mcq-reveal, .mcq-again, .mcq-go, .mcq-check");
      if (!t) return;
      var card = t.closest(".mcq");
      if (t.classList.contains("mcq-go")) {
        mcqGo(card, t.getAttribute("data-go"));
      } else if (t.classList.contains("mcq-again")) {
        mcqReset(card);
        card.querySelector(".mcq-pick").focus();
      } else if (t.classList.contains("mcq-reveal")) {
        mcqReveal(card, []);
        card.querySelector(".mcq-again").focus();  // Reveal is hidden now
      } else if (t.classList.contains("mcq-check")) {
        mcqReveal(card, Array.prototype.slice.call(card.querySelectorAll(".mcq-opt.is-chosen")));
        card.querySelector(".mcq-again").focus();  // Check is hidden now
      } else if (card.hasAttribute("data-select")) {
        mcqToggle(card, t.closest(".mcq-opt"));
      } else {
        mcqReveal(card, [t.closest(".mcq-opt")]);
      }
    });
  }


  /* ---------------------------------------------------------- practice assessments */

  // An assessment page (build_site.assessment_html) is a set of MCQ cards with a
  // score bar above them and a results table below. Each card carries data-q
  // (its number), data-domain and data-scenario. The first answer to a card is
  // the one scored, and Reveal without a pick counts as wrong; Try again lets the
  // reader retry without changing the score. Answers are kept per assessment in
  // localStorage['ccaf-assess:<slug>:<form>'] as {start, end, a: {q: {p: "B", ok: 1}}}
  // and replayed on load with the animations off (.is-instant). They are kept by
  // question number, so data-form (a hash of the question list) is part of the
  // key: when the list changes, answers to the old one are dropped.
  var assess = document.querySelector(".assess[data-assess]");
  var aBar = document.getElementById("assessBar");
  var aRes = document.getElementById("assess-result");
  if (assess && aBar && aRes && mcqs.length) {
    var aName = "ccaf-assess:" + assess.getAttribute("data-assess");
    var aKey = aName + ":" + assess.getAttribute("data-form");
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (k !== aKey && (k === aName || k.indexOf(aName + ":") === 0)) localStorage.removeItem(k);
      });
    } catch (e) { /* storage blocked: nothing saved */ }
    var aState = null;
    try { aState = JSON.parse(localStorage.getItem(aKey)); } catch (e) { aState = null; }
    if (!aState || typeof aState.a !== "object" || !aState.a) aState = { start: 0, end: 0, a: {} };
    var aCards = {};
    mcqs.forEach(function (c) { aCards[c.getAttribute("data-q")] = c; });
    var aTotal = +aBar.getAttribute("data-total") || mcqs.length;
    var aTick = null;

    var aSave = function () {
      try { localStorage.setItem(aKey, JSON.stringify(aState)); } catch (e) { /* private mode: score for this visit only */ }
    };
    var aSet = function (root, key, text) {
      each(root.querySelectorAll('[data-v="' + key + '"]'), function (n) { n.textContent = text; });
    };
    var aPct = function (c, n) { return n ? Math.round(100 * c / n) + "%" : "–"; };
    var aClock = function () {
      if (!aState.start) return "0:00";
      var s = Math.max(0, Math.floor(((aState.end || Date.now()) - aState.start) / 1000));
      var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = s % 60;
      return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (sec < 10 ? "0" : "") + sec;
    };
    var aTime = function () {
      aSet(aBar, "time", aClock());
      if (aState.start && !aState.end && !aTick) aTick = setInterval(aTime, 1000);
      if ((!aState.start || aState.end) && aTick) { clearInterval(aTick); aTick = null; }
    };
    var aRender = function () {
      var rows = {}, answered = 0, correct = 0, missed = [];
      Object.keys(aState.a).forEach(function (q) {
        var c = aCards[q], r = aState.a[q];
        if (!c) return;
        answered++;
        if (r.ok) correct++; else missed.push(+q);
        ["d" + c.getAttribute("data-domain"), "s" + c.getAttribute("data-scenario")].forEach(function (k) {
          var x = rows[k] || (rows[k] = { n: 0, c: 0 });
          x.n++;
          if (r.ok) x.c++;
        });
      });
      aSet(aBar, "answered", answered);
      aSet(aBar, "correct", correct);
      aSet(aBar, "pct", answered ? "(" + aPct(correct, answered) + ")" : "");
      each(aRes.querySelectorAll("tr[data-row]"), function (tr) {
        var x = rows[tr.getAttribute("data-row")] || { n: 0, c: 0 };
        aSet(tr, "answered", x.n);
        aSet(tr, "correct", x.c);
        aSet(tr, "pct", aPct(x.c, x.n));
      });
      aSet(aRes, "summary", !answered ? "Answer a question to start your score."
        : answered < aTotal ? "So far: " + correct + " of " + answered + " right (" + aPct(correct, answered) + "). "
          + (aTotal - answered) + " to go."
        : "Finished: " + correct + " of " + aTotal + " right (" + aPct(correct, aTotal) + ") in " + aClock() + ".");
      var list = aRes.querySelector('[data-v="missed"]');
      list.textContent = "";
      if (missed.length) {
        missed.sort(function (x, y) { return x - y; });
        list.appendChild(document.createTextNode("To review: "));
        missed.forEach(function (q, i) {
          var a = document.createElement("a");
          a.href = "#mcq-" + q + "-question";
          a.textContent = "Q" + q;
          if (i) list.appendChild(document.createTextNode(", "));
          list.appendChild(a);
        });
      }
      assess.classList.toggle("is-started", answered > 0);
      aTime();
    };

    // Replay saved answers without animation.
    Object.keys(aState.a).forEach(function (q) {
      var c = aCards[q];
      if (!c) { delete aState.a[q]; return; }
      var want = String(aState.a[q].p || "");
      var picks = Array.prototype.filter.call(c.querySelectorAll(".mcq-opt"), function (li) {
        return want.indexOf(letterOf(li)) >= 0;
      });
      c.classList.add("is-instant");
      mcqReveal(c, picks);
    });

    document.addEventListener("ccaf:mcq", function (e) {
      var q = e.target.getAttribute && e.target.getAttribute("data-q");
      if (!q || aState.a[q]) return;  // only the first answer counts
      aState.a[q] = { p: e.detail.letters.join(""), ok: e.detail.right ? 1 : 0 };
      if (!aState.start) aState.start = Date.now();
      if (Object.keys(aState.a).length >= aTotal) aState.end = Date.now();
      aSave();
      aRender();
    });

    aBar.querySelector(".assess-reset").addEventListener("click", function () {
      if (Object.keys(aState.a).length && !window.confirm("Clear your answers and score for this assessment?")) return;
      aState = { start: 0, end: 0, a: {} };
      try { localStorage.removeItem(aKey); } catch (e) { /* nothing saved */ }
      mcqs.forEach(function (c) { if (c.classList.contains("is-revealed")) mcqReset(c); });
      aRender();
      var first = mcqs[0] && mcqs[0].querySelector(".mcq-pick");
      if (first) first.focus({ preventScroll: true });
    });
    aRender();
  }

  /* ---------------------------------------------------------- page data */

  // Everything from here on needs the page's embedded JSON, so the index page
  // (which has none) stops here. Keep page-independent features above this line.
  var node = document.getElementById("ccaf-page");
  if (!node) return;

  var page;
  try { page = JSON.parse(node.textContent); } catch (e) { return; }

  // Exposed so an AI panel can use the page as context without refetching.
  window.CCAF = {
    page: page,
    // The page as plain text: its explainer (problem, solution, flow) first,
    // then the blocks; tables tab-separated, blocks separated by a blank line.
    text: function () {
      var intro = (page.workflows || []).map(function (w) {
        var lanes = (w.lanes || []).map(function (l) {
          return (l.label ? l.label + ": " : "") +
            l.steps.map(function (s) { return s.n + ". " + s.text; }).join(" -> ");
        });
        return ["How it works: " + w.title, "Problem: " + w.problem,
          "How it's solved: " + w.solution, "Flow:"].concat(lanes).join("\n");
      });
      return intro.concat(page.blocks.map(function (b) {
        if (b.kind === "table") {
          return b.rows.map(function (r) { return r.join("\t"); }).join("\n");
        }
        return b.lines.join("\n");
      })).join("\n\n");
    }
  };

  // Tell the reader how much context the assistant would receive.
  var status = document.getElementById("aiStatus");
  if (status) {
    var words = window.CCAF.text().split(/\s+/).filter(Boolean).length;
    status.textContent = page.blocks.length + " blocks · ~" + words.toLocaleString() + " words of context ready";
  }

  /* ---------------------------------------------------------- assistant */

  // Supported providers: default model, endpoint, and which request/response
  // shape ("wire") they speak. The <option> list in build_site.py's AI_PANEL
  // must name the same keys. Calls go straight from the browser to the
  // provider; nothing passes through any server of this site.
  var PROVIDERS = {
    openai: { label: "OpenAI", model: "gpt-4o-mini", wire: "openai",
              url: "https://api.openai.com/v1/chat/completions" },
    claude: { label: "Claude", model: "claude-sonnet-5-5", wire: "anthropic",
              url: "https://api.anthropic.com/v1/messages" },
    groq:   { label: "Groq", model: "llama-3.3-70b-versatile", wire: "openai",
              url: "https://api.groq.com/openai/v1/chat/completions" },
    gemini: { label: "Gemini", model: "gemini-2.5-flash", wire: "gemini",
              url: "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent" },
    grok:   { label: "Grok", model: "grok-2-latest", wire: "openai",
              url: "https://api.x.ai/v1/chat/completions" }
  };

  var STORE = "ccaf-ai";  // localStorage key for a "remembered" provider + key
  // The panel has three views: setup (no key yet), form (enter a key), chat.
  var setup = document.getElementById("aiSetup");
  var form = document.getElementById("aiForm");
  var chat = document.getElementById("aiChat");
  if (!setup || !form || !chat) return;  // no assistant panel: nothing more to wire up

  var selProvider = document.getElementById("aiProvider");
  var inpModel = document.getElementById("aiModel");
  var inpKey = document.getElementById("aiKey");
  var chkRemember = document.getElementById("aiRemember");
  var log = document.getElementById("aiLog");
  var dot = document.getElementById("aiDot");

  var session = null;   // key held in memory when "remember" is off
  var history = [];     // the last few question/answer turns, resent for follow-ups

  // Credentials remembered in this browser, if any.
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

  // Show exactly one of the three panel views.
  function show(which) {
    setup.hidden = which !== "setup";
    form.hidden = which !== "form";
    chat.hidden = which !== "chat";
  }

  // Which key to use: this tab's key first, then a remembered one, then a baked one.
  function creds() { return session || saved() || injected(); }

  // Switch to the chat view and show which provider/model is connected.
  function connect(c) {
    document.getElementById("aiConn").textContent =
      PROVIDERS[c.provider].label + " · " + c.model + (c.fromEnv ? " · .env" : "");
    if (dot) dot.classList.add("live");
    show("chat");
  }

  // Picking a provider pre-fills its default model (the reader may edit it).
  function syncModel() {
    inpModel.value = PROVIDERS[selProvider.value].model;
  }
  selProvider.addEventListener("change", syncModel);

  // "Add your API key": open the form, pre-filled with any existing choice.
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

  // Connect: keep the key in memory for this tab, or in localStorage if
  // "Remember on this device" is ticked (never both).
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
    inpKey.value = "";  // don't leave the key sitting in the input
    connect(c);
  });

  // Forget: drop the key everywhere, clear the conversation, back to setup.
  document.getElementById("aiForget").addEventListener("click", function () {
    session = null;
    history = [];
    try { localStorage.removeItem(STORE); } catch (e) { /* ignore */ }
    log.innerHTML = "";
    if (dot) dot.classList.remove("live");
    show("setup");
  });

  // Add a chat message. textContent (not innerHTML) so a model reply can never
  // inject markup into the page.
  function bubble(cls, text) {
    var d = document.createElement("div");
    d.className = "ai-msg " + cls;
    d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;  // keep the newest message in view
    return d;
  }

  // The system prompt: instructions plus the page text, capped at 12,000
  // characters to keep requests small and cheap.
  function context() {
    var body = window.CCAF.text();
    if (body.length > 12000) body = body.slice(0, 12000) + "\n…[truncated]";
    return "You are helping someone study for the CCAF exam. Answer only from the " +
      "page below; say so if it does not contain the answer.\n\n" +
      "PAGE: " + page.serial + " — " + page.title + "\n\n" + body;
  }

  // Build the HTTP request for one question, in the provider's own format.
  function buildRequest(c, question) {
    var p = PROVIDERS[c.provider];
    var url = p.url.replace("{model}", encodeURIComponent(c.model));  // Gemini puts the model in the URL
    var headers = { "Content-Type": "application/json" };
    var body;

    if (p.wire === "anthropic") {
      // Claude Messages API: key in x-api-key, system prompt as a top-level field.
      headers["x-api-key"] = c.key;
      headers["anthropic-version"] = "2023-06-01";
      // Anthropic rejects browser origins without this opt-in.
      headers["anthropic-dangerous-direct-browser-access"] = "true";
      // Current Claude models think by default and thinking counts toward
      // max_tokens, so leave room for it on top of the answer.
      body = { model: c.model, max_tokens: 8000, system: context(),
               messages: history.concat([{ role: "user", content: question }]) };
    } else if (p.wire === "gemini") {
      // Gemini: "model" instead of "assistant", text wrapped in parts.
      headers["x-goog-api-key"] = c.key;
      body = {
        systemInstruction: { parts: [{ text: context() }] },
        contents: history.map(function (m) {
          return { role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] };
        }).concat([{ role: "user", parts: [{ text: question }] }])
      };
    } else {
      // OpenAI-compatible chat completions (OpenAI, Groq, xAI): system prompt as the first message.
      headers.Authorization = "Bearer " + c.key;
      body = { model: c.model, messages:
        [{ role: "system", content: context() }]
          .concat(history, [{ role: "user", content: question }]) };
    }
    return { url: url, headers: headers, body: body, wire: p.wire };
  }

  // Pull the answer text out of each provider's response shape.
  function readReply(wire, data) {
    if (wire === "anthropic") {
      // Join the text blocks; thinking blocks have no .text, so they drop out.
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

  // Ask: show the question, call the provider, then show the answer or the error.
  askForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = input.value.trim();
    var c = creds();
    if (!q || !c) return;

    bubble("user", q);
    input.value = "";
    var pending = bubble("bot pending", "Thinking\u2026");
    sendBtn.disabled = true;  // one question at a time

    var req = buildRequest(c, q);
    fetch(req.url, { method: "POST", headers: req.headers, body: JSON.stringify(req.body) })
      .then(function (r) {
        // Read as text first: error bodies are not always JSON.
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
        if (history.length > 8) history = history.slice(-8);  // keep the last 4 exchanges
      })
      .catch(function (err) {
        pending.remove();
        bubble("err", err.message + "\n\nIf this is a CORS or network error, the provider may be blocking browser-origin calls.");
      })
      .then(function () { sendBtn.disabled = false; });  // runs after success or failure
  });

  // Ctrl/Cmd+Enter sends; plain Enter adds a new line.
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) askForm.requestSubmit();
  });

  // Initial view: reconnect with a remembered key, else a baked .env key, else setup.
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

  // ←/→ follow the pager links. Ignored while typing, with modifier keys held,
  // and during a walk-through (whose capture-phase handler stops the event first).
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
