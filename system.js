/* Renders /data/system.json. Visible copy lives in that file.
   Field list: tests/system.test.js */
(function () {
  var ORDER = ["data_sources", "signals", "backtesting", "runtime"];
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var RESULTS = { pass: "Pass", fail: "Fail", watch: "Watch", gap: "Open", pending: "Pending" };

  function h(tag, cls) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    return n;
  }
  function text(node, value) {
    node.appendChild(document.createTextNode(value == null ? "" : String(value)));
    return node;
  }
  function el(tag, cls, value) {
    return text(h(tag, cls), value);
  }
  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }
  function stamp(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    if (!m) return iso || "";
    return MONTHS[+m[2] - 1] + " " + (+m[3]) + ", " + m[1];
  }
  function time(iso) {
    var node = el("time", null, stamp(iso));
    if (/^\d{4}-\d{2}-\d{2}$/.test(iso || "")) node.setAttribute("datetime", iso);
    return node;
  }
  function state(status, label) {
    var s = h("span", "state " + (status || "gap"));
    var pip = h("i", "pip " + (status || "gap"));
    pip.setAttribute("aria-hidden", "true");
    s.appendChild(pip);
    text(s, label || "");
    return s;
  }
  function lines(items) {
    var ul = h("ul", "lines");
    (items || []).forEach(function (line) {
      if (line) ul.appendChild(el("li", null, line));
    });
    return ul;
  }
  function row(name, body, aside) {
    var art = h("article", "row");
    var top = h("div", "row-top");
    top.appendChild(el("h3", null, name || "Untitled"));
    if (aside) top.appendChild(aside);
    art.appendChild(top);
    if (body) art.appendChild(body);
    return art;
  }
  function fault(parent, message) {
    parent.appendChild(el("p", "fault", message));
  }
  function heading(id, title, iso) {
    var top = h("div", "sec-top");
    var hx = el("h2", null, title || "Section");
    hx.id = id;
    top.appendChild(hx);
    var when = h("p", "stamp");
    text(when, "Updated ");
    when.appendChild(time(iso));
    top.appendChild(when);
    return top;
  }
  function section(id, block) {
    var sec = h("section");
    sec.setAttribute("aria-labelledby", id);
    sec.appendChild(heading(id, block && block.title, block && block.last_updated));
    if (block && block.summary) sec.appendChild(el("p", "sec-sum", block.summary));
    return sec;
  }

  function renderHolds(items) {
    if (!Array.isArray(items) || !items.length) return null;
    var list = h("ul", "holds");
    list.setAttribute("aria-label", "What the bot can hold");
    items.forEach(function (item) {
      var li = h("li");
      li.appendChild(el("p", "hold-name", item.name || ""));
      if (item.detail) li.appendChild(el("p", "hold-detail", item.detail));
      list.appendChild(li);
    });
    return list;
  }

  function pcts(list) {
    return list.map(function (n) {
      return (Number(n) / 100).toFixed(2) + "%";
    });
  }

  function costSpan(list) {
    var parts = pcts(list);
    if (parts.length < 2) return parts[0] || "";
    return parts[0].replace("%", "") + "–" + parts[parts.length - 1];
  }

  function renderSources(sec, block) {
    if (!block || !Array.isArray(block.items)) return fault(sec, "Data sources are missing from the system file.");
    var stack = h("div", "stack");
    block.items.forEach(function (item) {
      stack.appendChild(row(item.name, item.detail ? el("p", "prose", item.detail) : null, item.cadence ? el("p", "aside", item.cadence) : null));
    });
    sec.appendChild(stack);
  }

  function renderSignals(sec, block) {
    if (!block) return fault(sec, "Signals are missing from the system file.");
    if (Array.isArray(block.layers)) {
      var layers = h("div", "layers");
      block.layers.forEach(function (layer) {
        var art = h("article", "layer");
        var top = h("div", "row-top");
        top.appendChild(el("h3", null, layer.name || "Layer"));
        if (layer.status_label) top.appendChild(state(layer.status, layer.status_label));
        art.appendChild(top);
        if (layer.detail) art.appendChild(el("p", "prose", layer.detail));
        if (Array.isArray(layer.points) && layer.points.length) {
          var pts = h("div", "points");
          layer.points.forEach(function (point) {
            pts.appendChild(row(point.name, point.detail ? el("p", "prose", point.detail) : null));
          });
          art.appendChild(pts);
        }
        layers.appendChild(art);
      });
      sec.appendChild(layers);
    }
    if (block.score) {
      var score = h("div", "score");
      score.appendChild(el("h3", null, block.score.name || "Score"));
      if (block.score.detail) score.appendChild(el("p", "prose", block.score.detail));
      (block.score.groups || []).forEach(function (group) {
        var g = h("div", "group");
        g.appendChild(el("h3", null, group.name || "Modules"));
        if (group.detail) g.appendChild(el("p", "prose", group.detail));
        var mods = h("dl", "mods");
        (group.modules || []).forEach(function (mod) {
          var wrap = h("div");
          wrap.appendChild(el("dt", null, mod.name || ""));
          wrap.appendChild(el("dd", null, mod.role || ""));
          mods.appendChild(wrap);
        });
        g.appendChild(mods);
        score.appendChild(g);
      });
      sec.appendChild(score);
    }
    if (Array.isArray(block.rules)) {
      sec.appendChild(el("h3", "subhead", "The rules"));
      var rules = h("div", "stack");
      block.rules.forEach(function (rule) {
        var body = Array.isArray(rule.lines) && rule.lines.length ? lines(rule.lines) : null;
        var badge = rule.status_label ? state(rule.status, rule.status_label) : null;
        rules.appendChild(row(rule.name, body, badge));
      });
      sec.appendChild(rules);
    }
    if (Array.isArray(block.risks)) {
      sec.appendChild(el("h3", "subhead", "Hard limits"));
      var risks = h("div", "stack");
      block.risks.forEach(function (risk) {
        risks.appendChild(row(risk.name, risk.detail ? el("p", "prose", risk.detail) : null));
      });
      sec.appendChild(risks);
    }
  }

  function renderBacktest(sec, block) {
    if (!block) return fault(sec, "Backtesting is missing from the system file.");
    var archive = block.archive || {};
    var costs = Array.isArray(block.slippage_bp) ? block.slippage_bp : [];
    var stats = h("div", "stats");
    [
      [archive.sessions_15m, "Days of 15-minute prices"],
      [archive.sessions_daily, "Days of daily prices"],
      [costs.length ? costSpan(costs) : "", "Extra cost per trade"]
    ].forEach(function (pair) {
      var cell = h("div");
      var value = pair[0] == null || pair[0] === "" ? "—" : String(pair[0]);
      cell.appendChild(el("p", "n" + (value.length > 6 ? " long" : ""), value));
      cell.appendChild(el("p", "l", pair[1]));
      stats.appendChild(cell);
    });
    sec.appendChild(stats);
    if (Array.isArray(block.regimes) && block.regimes.length) {
      sec.appendChild(el("p", "regimes", block.regimes.join(" · ")));
    }
    if (costs.length) {
      sec.appendChild(el("p", "sec-sum", "Extra trading cost charged on each replay: " + pcts(costs).join(", ") + "."));
    }
    if (archive.detail) sec.appendChild(el("p", "sec-sum", archive.detail));
    if (Array.isArray(block.methods)) {
      var methods = h("div", "stack");
      block.methods.forEach(function (method) {
        methods.appendChild(row(method.name, method.detail ? el("p", "prose", method.detail) : null));
      });
      sec.appendChild(methods);
    }
    if (Array.isArray(block.evidence)) {
      sec.appendChild(el("h3", "subhead", "What the replays showed"));
      var bar = h("ol", "bar");
      block.evidence.forEach(function (item) {
        var cell = h("li", item.result || "gap");
        cell.appendChild(el("p", "result", RESULTS[item.result] || item.result || ""));
        cell.appendChild(el("p", "name", item.name || ""));
        if (item.detail) cell.appendChild(el("p", "detail", item.detail));
        bar.appendChild(cell);
      });
      sec.appendChild(bar);
    }
    if (Array.isArray(block.gaps)) {
      sec.appendChild(el("h3", "subhead", "Still to build"));
      var gaps = h("div", "stack");
      block.gaps.forEach(function (gap) {
        gaps.appendChild(row(gap.name, gap.detail ? el("p", "prose", gap.detail) : null));
      });
      sec.appendChild(gaps);
    }
  }

  function renderLoop(loop) {
    var art = h("article", "loop");
    art.appendChild(el("h3", null, loop.name || "Loop"));
    if (loop.window) art.appendChild(el("p", "window", loop.window));
    if (loop.note) art.appendChild(el("p", "note", loop.note));
    var ol = h("ol", "pipe");
    (loop.steps || []).forEach(function (step, i) {
      var li = h("li");
      li.appendChild(el("span", "n", String(i + 1)));
      var body = h("div");
      body.appendChild(el("h4", null, step.name || ""));
      if (step.detail) body.appendChild(el("p", null, step.detail));
      li.appendChild(body);
      ol.appendChild(li);
    });
    art.appendChild(ol);
    return art;
  }

  function renderRuntime(sec, block) {
    if (!block || !Array.isArray(block.loops)) return fault(sec, "The runbook is missing from the system file.");
    var loops = block.loops;
    var primary = null;
    var rest = [];
    loops.forEach(function (loop) {
      if (!primary && loop.primary !== false && rest.length === 0) primary = loop;
      else rest.push(loop);
    });
    if (!primary && loops.length) {
      primary = loops[0];
      rest = loops.slice(1);
    }
    var wrap = h("div", "loops");
    if (primary) wrap.appendChild(renderLoop(primary));
    if (rest.length) {
      var side = h("div", "loop-side");
      rest.forEach(function (loop) { side.appendChild(renderLoop(loop)); });
      wrap.appendChild(side);
    }
    sec.appendChild(wrap);
  }

  function renderChanges(parent, data) {
    var sec = h("section");
    sec.setAttribute("aria-labelledby", "changes");
    parent.appendChild(sec);
    var top = h("div", "sec-top");
    var hx = el("h2", null, "Changes");
    hx.id = "changes";
    top.appendChild(hx);
    sec.appendChild(top);
    if (data.changelog_note) sec.appendChild(el("p", "sec-sum", data.changelog_note));
    if (!Array.isArray(data.changelog)) return fault(sec, "The changelog is missing from the system file.");
    data.changelog.forEach(function (entry) {
      var art = h("article", "change");
      var head = h("div", "row-top");
      head.appendChild(time(entry.date));
      if (entry.status_label) head.appendChild(state(entry.status, entry.status_label));
      art.appendChild(head);
      art.appendChild(el("h3", null, entry.title || ""));
      if (entry.detail) art.appendChild(el("p", "prose", entry.detail));
      sec.appendChild(art);
    });
  }

  function draw(root, data) {
    clear(root);
    if (!data || typeof data !== "object") throw new Error("bad file");
    root.appendChild(el("h1", "doc-title", data.title || "System"));
    if (data.summary) root.appendChild(el("p", "lede", data.summary));
    var holds = renderHolds(data.holds);
    if (holds) root.appendChild(holds);
    var updated = h("p", "stamp");
    text(updated, "Updated ");
    updated.appendChild(time(data.last_updated));
    root.appendChild(updated);

    var sections = data.sections || {};
    var toc = h("nav", "toc");
    toc.setAttribute("aria-label", "On this page");
    ORDER.forEach(function (key) {
      var block = sections[key];
      if (!block) return;
      var id = key.replace(/_/g, "-");
      toc.appendChild(el("a", null, block.nav || block.title || key)).setAttribute("href", "#" + id);
    });
    toc.appendChild(el("a", null, "Changes")).setAttribute("href", "#changes");
    root.appendChild(toc);

    ORDER.forEach(function (key) {
      var id = key.replace(/_/g, "-");
      var block = sections[key];
      var sec = section(id, block || { title: key, last_updated: "" });
      try {
        if (key === "data_sources") renderSources(sec, block);
        else if (key === "signals") renderSignals(sec, block);
        else if (key === "backtesting") renderBacktest(sec, block);
        else if (key === "runtime") renderRuntime(sec, block);
      } catch (err) {
        fault(sec, "This section could not be drawn.");
      }
      root.appendChild(sec);
    });
    renderChanges(root, data);
  }

  function fail(root) {
    clear(root);
    root.setAttribute("aria-busy", "false");
    root.appendChild(el("h1", "doc-title", "System"));
    root.appendChild(el("p", "lede", "The system file did not load."));
    var button = el("button", "more", "Try again");
    button.type = "button";
    button.addEventListener("click", load);
    root.appendChild(button);
  }

  function load() {
    var root = document.getElementById("system");
    if (!root) return;
    root.setAttribute("aria-busy", "true");
    clear(root);
    root.appendChild(el("p", "lede", "Loading the system file."));
    fetch("/data/system.json", { cache: "no-store" })
      .then(function (res) {
        if (!res.ok) throw new Error("status");
        return res.json();
      })
      .then(function (data) {
        draw(root, data);
        root.setAttribute("aria-busy", "false");
      })
      .catch(function () { fail(root); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
})();
