/* Pure numbers for the public tracker. No broker calls, no private fields. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Teeter = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const FLAT = 0.005;
  const OPEN_MIN = 7 * 60;
  const RTH_OPEN = 9 * 60 + 30;
  const CLOSE_MIN = 16 * 60;

  function round2(n) {
    return Math.round((n + Number.EPSILON) * 100) / 100;
  }

  function partsOf(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    const dow = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
    return { y, m, d, dow, dowName: DOW[dow], mon: MON[m - 1] };
  }

  function etNow(date) {
    const fmt = new Intl.DateTimeFormat('en-US', {
      timeZone: 'America/New_York',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      weekday: 'short'
    });
    const bag = {};
    for (const p of fmt.formatToParts(date)) bag[p.type] = p.value;
    let hour = Number(bag.hour);
    if (hour === 24) hour = 0;
    return {
      iso: `${bag.year}-${bag.month}-${bag.day}`,
      minutes: hour * 60 + Number(bag.minute),
      dowName: bag.weekday,
      dow: DOW.indexOf(bag.weekday)
    };
  }

  function fmtTime(iso) {
    if (!iso || iso.length < 16 || iso === '\u2014') return '';
    const h = Number(iso.slice(11, 13));
    const min = Number(iso.slice(14, 16));
    if (Number.isNaN(h) || Number.isNaN(min)) return '';
    const h12 = (h % 12) || 12;
    const mm = min === 0 ? '' : ':' + String(min).padStart(2, '0');
    return `${h12}${mm} ${h < 12 ? 'am' : 'pm'}`;
  }

  function fmtDol(n, signed) {
    if (!Number.isFinite(Number(n))) return '';
    const abs = Math.abs(Number(n)).toFixed(2);
    if (!signed) return (n < 0 ? '\u2212$' : '$') + abs;
    if (n > 0) return '+$' + abs;
    if (n < 0) return '\u2212$' + abs;
    return '$' + abs;
  }

  function fmtPct(n) {
    if (!Number.isFinite(Number(n))) return '';
    const v = Number(n);
    const shown = Math.abs(v).toFixed(1);
    if (shown === '0.0' && Math.abs(v) > 0) return (v > 0 ? '+' : '\u2212') + '<0.1%';
    if (v > 0) return '+' + shown + '%';
    if (v < 0) return '\u2212' + shown + '%';
    return '0.0%';
  }

  function trimShares(n) {
    return Number(n).toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
  }

  function holdWords(m) {
    m = Math.max(0, Math.round(Number(m) || 0));
    if (m < 60) return m + ' min';
    const h = Math.floor(m / 60);
    const min = m % 60;
    return min ? `${h} hr ${min} min` : `${h} hr`;
  }

  function isFlat(pnl) {
    return Number.isFinite(Number(pnl)) && Math.abs(Number(pnl)) < FLAT;
  }

  function finitePoints(equity) {
    return ((equity && equity.points) || []).filter(p => p && typeof p.t === 'string' && Number.isFinite(Number(p.v)));
  }

  function dayChange(equity, day) {
    if (!day || !day.date) return null;
    const pts = finitePoints(equity).filter(p => p.t.slice(0, 10) === day.date);
    const close = pts.length ? Number(pts[pts.length - 1].v) : Number(day.close);
    const open = Number(day.open);
    if (!Number.isFinite(open) || !Number.isFinite(close)) return null;
    const pnl = round2(close - open);
    const pct = open ? round2((close / open - 1) * 100) : 0;
    return { pnl, pct, close, open, trades: day.trades || 0, points: pts };
  }

  function lifeChange(equity) {
    const start = Number(equity && equity.starting_capital);
    const pts = finitePoints(equity);
    const current = pts.length ? Number(pts[pts.length - 1].v) : Number(equity && equity.current_value);
    const startOk = Number.isFinite(start) && start > 0;
    const currentOk = Number.isFinite(current);
    if (!startOk || !currentOk) {
      return { start: startOk ? start : null, current: currentOk ? current : null, pnl: null, pct: null, ok: false };
    }
    return { start, current, pnl: round2(current - start), pct: round2((current / start - 1) * 100), ok: true };
  }

  function backLine(et) {
    const weekend = et.dow === 0 || et.dow === 6;
    const fridayAfter = et.dow === 5 && et.minutes >= CLOSE_MIN;
    if (weekend || fridayAfter) return 'Back Monday at 7:00 am ET.';
    return 'Back at 7:00 am ET.';
  }

  function holdingPhrase(open) {
    if (!open || !open.length) return 'Holding cash.';
    return 'Holding ' + open.map(o => trimShares(o.shares) + ' ' + o.symbol).join(' and ') + '.';
  }

  function clockStamp(iso) {
    if (!iso || iso.length < 10) return '';
    const p = partsOf(iso.slice(0, 10));
    const tm = fmtTime(iso);
    return tm ? (p.dowName + ' ' + tm + ' ET') : p.dowName;
  }

  function fullStamp(iso) {
    if (!iso || iso.length < 10) return '';
    const p = partsOf(iso.slice(0, 10));
    const tm = fmtTime(iso);
    return p.dowName + ' ' + p.mon + ' ' + p.d + (tm ? ', ' + tm + ' ET' : '');
  }

  function isoShift(iso, days) {
    const p = partsOf(iso);
    const dt = new Date(Date.UTC(p.y, p.m - 1, p.d));
    dt.setUTCDate(dt.getUTCDate() + days);
    const m = String(dt.getUTCMonth() + 1).padStart(2, '0');
    const d = String(dt.getUTCDate()).padStart(2, '0');
    return dt.getUTCFullYear() + '-' + m + '-' + d;
  }

  function previousTradingDay(iso) {
    let cur = isoShift(iso, -1);
    for (let i = 0; i < 6; i++) {
      const dow = partsOf(cur).dow;
      if (dow !== 0 && dow !== 6) return cur;
      cur = isoShift(cur, -1);
    }
    return cur;
  }

  function report(equity, now) {
    now = now || new Date();
    equity = equity && typeof equity === 'object' ? equity : {};
    const et = etNow(now);
    const daily = Array.isArray(equity.daily) ? equity.daily : [];
    const points = finitePoints(equity);
    const life = lifeChange(equity);
    const last = daily.length ? daily[daily.length - 1] : null;
    const first = daily.length ? daily[0] : null;
    const ch = last ? dayChange(equity, last) : null;
    const sessionIsToday = !!(last && last.date === et.iso);
    const weekday = et.dow !== 0 && et.dow !== 6;
    const inHours = weekday && et.minutes >= OPEN_MIN && et.minutes < CLOSE_MIN;
    const premarket = weekday && et.minutes >= OPEN_MIN && et.minutes < RTH_OPEN;
    const prevDay = previousTradingDay(et.iso);
    const asOf = equity.as_of || equity.generated_at || '';
    let ageMin = Infinity;
    if (asOf) ageMin = (now.getTime() - new Date(asOf).getTime()) / 60000;
    const fileFresh = !!(asOf && ageMin <= 20);
    const gap = !!(inHours && last && !sessionIsToday && last.date < prevDay);
    const openPrior = !!(inHours && last && !sessionIsToday && last.date === prevDay);
    const staleToday = !!(sessionIsToday && inHours && !fileFresh);
    const stale = staleToday || gap;
    const live = !!(sessionIsToday && inHours && fileFresh && !gap);
    let sessionMode = 'empty';
    if (last && sessionIsToday && et.minutes >= OPEN_MIN) sessionMode = 'today';
    else if (last) sessionMode = 'last';
    return {
      et, life, last, first, ch, points, daily,
      sessionMode,
      flatSession: !ch || !Number.isFinite(ch.pnl) || isFlat(ch.pnl),
      flatLife: !!(life.ok && isFlat(life.pnl)),
      inHours, premarket, fresh: live, stale, gap, asOf, ageMin, openPrior, prevDay,
      dot: stale ? 'stale' : openPrior ? 'neutral' : live ? 'live' : 'closed',
      pointCount: points.length,
      backLine: backLine(et)
    };
  }

  function sessionStamp(rep) {
    if (!rep.last) return '';
    const p = partsOf(rep.last.date);
    return p.dowName + ' ' + p.mon + ' ' + p.d;
  }

  function sessionLine(rep, opts) {
    const baked = opts && opts.baked;
    if (!rep.life || rep.life.ok === false) return { dir: 'flat', text: 'No prices in the file yet' };
    if (!rep.ch || !rep.last || !Number.isFinite(rep.ch.pnl)) return { dir: 'flat', text: 'No session yet' };
    const stamp = sessionStamp(rep);
    if (rep.flatSession) {
      if (!baked && rep.sessionMode === 'today') return { dir: 'flat', text: '$0.00 flat today, ' + stamp };
      return { dir: 'flat', text: '$0.00 flat, ' + stamp };
    }
    const dir = rep.ch.pnl > 0 ? 'up' : 'down';
    const money = fmtDol(rep.ch.pnl, true) + ' (' + fmtPct(rep.ch.pct) + ')';
    if (!baked && rep.sessionMode === 'today') return { dir, text: 'Today, ' + stamp + ' ' + money };
    return { dir, text: stamp + ' ' + money };
  }

  function lifeLine(rep) {
    if (!rep.life || !rep.life.ok) return { dir: 'flat', text: 'No prices in the file yet', caption: '', dot: true };
    const when = rep.first ? (partsOf(rep.first.date).mon + ' ' + partsOf(rep.first.date).d) : 'the start';
    const started = 'Started with ' + fmtDol(rep.life.start) + ' on ' + when;
    if (rep.pointCount < 2 && rep.flatLife) return { dir: 'flat', text: started, caption: '', dot: true };
    if (rep.pointCount < 2) {
      const dir = rep.life.pnl > 0 ? 'up' : 'down';
      return {
        dir,
        text: 'Since ' + when + ' ' + fmtDol(rep.life.pnl, true) + ' (' + fmtPct(rep.life.pct) + ')',
        caption: '',
        dot: true
      };
    }
    if (rep.flatLife) return { dir: 'flat', text: '$0.00 flat since ' + when, caption: '', dot: false };
    const dir = rep.life.pnl > 0 ? 'up' : 'down';
    return {
      dir,
      text: 'Since ' + when + ' ' + fmtDol(rep.life.pnl, true) + ' (' + fmtPct(rep.life.pct) + ')',
      caption: '',
      dot: false
    };
  }

  function pageTitle(rep) {
    if (!rep.life || !rep.life.ok || !Number.isFinite(rep.life.pnl) || !Number.isFinite(rep.life.pct)) return 'Teeter';
    if (rep.flatLife) return 'Teeter: flat on $100';
    const word = rep.life.pnl > 0 ? 'up' : 'down';
    const pct = fmtPct(Math.abs(rep.life.pct)).replace(/^[+\u2212]/, '');
    return 'Teeter: ' + word + ' ' + pct + ' on $100';
  }

  function metaDescription(rep) {
    if (!rep.life || !rep.life.ok) return 'Teeter logs a $100 account that trades only TQQQ and SQQQ.';
    const life = lifeLine(rep);
    const session = sessionLine(rep, { baked: true });
    return 'Teeter logs a $100 account that trades only TQQQ and SQQQ. Value ' + fmtDol(rep.life.current) + '. ' + life.text + '. ' + session.text + '.';
  }

  function statusLine(rep, open) {
    const updated = rep.asOf ? ('Updated ' + clockStamp(rep.asOf)) : 'No timestamp on the latest price';
    if (!rep.life || !rep.life.ok) {
      return { dot: 'closed', sentence: 'No prices in the file yet.', updated };
    }
    if (rep.gap) {
      const when = rep.asOf ? fullStamp(rep.asOf) : (rep.last ? (partsOf(rep.last.date).dowName + ' ' + partsOf(rep.last.date).mon + ' ' + partsOf(rep.last.date).d) : 'the last session');
      return { dot: 'stale', sentence: 'No new data since ' + when + '.', updated };
    }
    if (rep.stale) {
      const when = rep.asOf ? clockStamp(rep.asOf) : '';
      return { dot: 'stale', sentence: when ? ('No new prices since ' + when + '.') : 'No new prices since the last check.', updated };
    }
    if (rep.dot === 'neutral') {
      if (rep.premarket) return { dot: 'neutral', sentence: "Premarket. Today's log comes after the close.", updated };
      const when = rep.asOf ? clockStamp(rep.asOf) : (rep.last ? partsOf(rep.last.date).dowName : 'the last session');
      return { dot: 'neutral', sentence: "Market is open. Today's log comes after the close. Last update " + when + '.', updated };
    }
    if (rep.dot === 'live') {
      let sentence = 'Trading now. Holding cash.';
      if (open && open.length) {
        sentence = 'Trading now. ' + holdingPhrase(open);
      }
      return { dot: 'live', sentence, updated };
    }
    return { dot: 'closed', sentence: 'Market closed. ' + holdingPhrase(open) + ' ' + (rep.backLine || 'Back at 7:00 am ET.'), updated };
  }

  function tradeEvents(trades, todayIso) {
    return collectEvents(trades, todayIso, Infinity);
  }

  function recentEvents(trades, todayIso) {
    return collectEvents(trades, todayIso, 5);
  }

  function collectEvents(trades, todayIso, cap) {
    const list = trades || [];
    const sellsByRt = {};
    list.forEach(t => {
      if (t && t.side === 'sell' && t.result && t.result.rt != null) {
        (sellsByRt[t.result.rt] = sellsByRt[t.result.rt] || []).push(t);
      }
    });
    const seen = {};
    const events = [];
    for (let i = list.length - 1; i >= 0 && events.length < cap; i--) {
      const t = list[i];
      if (!t) continue;
      if (t.side === 'sell' && t.result && t.result.rt != null) {
        if (seen[t.result.rt]) continue;
        seen[t.result.rt] = true;
        const legs = sellsByRt[t.result.rt].slice().sort((a, b) => a.n - b.n);
        events.push(sellEvent(legs, todayIso));
      } else {
        events.push(buyEvent(t, todayIso));
      }
    }
    return events;
  }

  function whenLabel(time, date, todayIso) {
    const tm = fmtTime(time);
    const showDay = !todayIso || date !== todayIso;
    return ((showDay && date ? partsOf(date).dowName + ' ' : '') + tm).trim();
  }

  function sellEvent(legs, todayIso) {
    const last = legs[legs.length - 1];
    const shares = legs.reduce((sum, t) => sum + Number(t.shares || 0), 0);
    const prices = [];
    legs.forEach(t => {
      const p = fmtDol(t.price);
      if (prices.indexOf(p) === -1) prices.push(p);
    });
    const fills = legs.length > 1 ? ' in ' + legs.length + ' fills' : '';
    return {
      side: 'sell',
      n: last.n,
      date: last.date,
      time: last.time,
      when: whenLabel(last.time, last.date, todayIso),
      symbol: last.symbol,
      money: fmtDol(last.result.pnl, true),
      dir: last.result.pnl > 0 ? 'up' : last.result.pnl < 0 ? 'down' : 'flat',
      detail: 'Sold ' + trimShares(shares) + ' ' + last.symbol + fills + ' at ' + prices.join(' and ') + '.',
      why: last.why || '',
      note: legs.map(t => t.details).filter(Boolean).join('\n\n'),
      pre: last.session === 'pre-market'
    };
  }

  function buyEvent(t, todayIso) {
    return {
      side: 'buy',
      n: t.n,
      date: t.date,
      time: t.time,
      when: whenLabel(t.time, t.date, todayIso),
      symbol: t.symbol,
      money: '',
      dir: '',
      detail: 'Bought ' + trimShares(t.shares) + ' ' + t.symbol + ' at ' + fmtDol(t.price) + '.',
      why: t.why || '',
      note: t.details || '',
      pre: t.session === 'pre-market'
    };
  }

  function doingCopy(open, trades, rounds) {
    const last = trades && trades.length ? trades[trades.length - 1] : null;
    const quote = last ? (last.why || '') : '';
    const sentences = [];
    if (!last && (!open || !open.length)) {
      return { sentences: ['No orders yet. The account is still the starting stake.'], quote: '' };
    }
    if (open && open.length) {
      const bits = open.map(o => {
        const since = fmtTime(o.since);
        return trimShares(o.shares) + ' shares of ' + o.symbol + ' at an average ' + fmtDol(o.avg_price) + (since ? ' since ' + since + ' ET' : '');
      });
      sentences.push('The bot, MCP, is holding ' + bits.join(', and ') + '.');
    } else {
      sentences.push('The bot, MCP, holds no shares.');
    }
    const rt = (rounds && rounds.length) ? rounds[rounds.length - 1] : null;
    const closedByLast = rt && last && rt.exit_n && rt.exit_n.indexOf(last.n) !== -1 && (!open || !open.length);
    if (closedByLast) {
      const legs = rt.exit_n.length;
      const tm = fmtTime(rt.exit_time);
      sentences.push('At ' + (tm || 'the last check') + ' ET it sold ' + trimShares(rt.shares) + ' ' + rt.symbol + (legs > 1 ? ' in ' + legs + ' fills' : '') + ' and closed the trade.');
      sentences.push('The trade ran ' + holdWords(rt.hold_min) + '. Result ' + fmtDol(rt.pnl, true) + '.');
    } else if (last) {
      const sleeve = (last.sleeve === 'tactical' || last.sleeve === 'core') ? last.sleeve + ' ' : '';
      const tm = fmtTime(last.time);
      const when = tm ? ' at ' + tm + ' ET' : '';
      const pre = last.session === 'pre-market' ? ', before the open' : '';
      sentences.push('The last fill was a ' + sleeve + last.side + ' of ' + trimShares(last.shares) + ' ' + last.symbol + ' at ' + fmtDol(last.price) + when + pre + '.');
    }
    return { sentences: sentences.slice(0, 3), quote };
  }

  function noteList(news) {
    const out = [];
    Object.keys(news || {}).forEach(date => {
      const bot = (news[date] && news[date].bot) || [];
      bot.forEach(n => out.push({
        date,
        time: n.time && n.time !== '\u2014' ? n.time : '',
        text: n.text || '',
        source: n.source || '',
        impact: n.impact || '',
        seen: n.seen || 0
      }));
    });
    out.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : (b.seen - a.seen)));
    return out;
  }

  function rawBench(p) {
    const b = Number(p && p.b);
    return Number.isFinite(b) && b > 0 ? b : null;
  }

  // Dollar value of the S&P series on this chart's own baseline.
  // The anchor is the last saved price before the window, so a 1D or 1W
  // view includes the overnight move. With no earlier price, the first
  // mark in the window is the anchor (the $100 start).
  function rebaseBenchmark(allPoints, visiblePoints, baseline) {
    const all = allPoints || [];
    const vis = visiblePoints || [];
    const base = Number(baseline);
    if (!vis.length || !Number.isFinite(base)) return null;
    const startT = vis[0].t;
    let anchor = null;
    for (let i = 0; i < all.length; i++) {
      if (!all[i] || typeof all[i].t !== 'string') continue;
      if (all[i].t >= startT) break;
      const b = rawBench(all[i]);
      if (b != null) anchor = b;
    }
    if (anchor == null) {
      for (let i = 0; i < vis.length; i++) {
        const b = rawBench(vis[i]);
        if (b != null) { anchor = b; break; }
      }
    }
    if (anchor == null) return null;
    const values = vis.map(p => {
      const b = rawBench(p);
      return b == null ? null : base * (b / anchor);
    });
    let n = 0;
    for (let i = 0; i < values.length; i++) if (values[i] != null) n++;
    return n >= 2 ? values : null;
  }

  function benchParts(pnl, pct, gap) {
    const spyText = isFlat(pnl) ? '$0.00 flat' : fmtDol(pnl, true) + ' (' + fmtPct(pct) + ')';
    const spySentence = 'S&P 500 ' + spyText + '.';
    const gapSentence = isFlat(gap)
      ? 'About even.'
      : (gap > 0 ? 'Ahead of it by ' : 'Behind it by ') + fmtDol(Math.abs(gap)) + '.';
    return { text: spySentence + ' ' + gapSentence, spySentence, gapSentence };
  }

  function benchSummary(allPoints, visiblePoints, baseline) {
    const values = rebaseBenchmark(allPoints, visiblePoints, baseline);
    if (!values) return null;
    let last = null;
    let lastBot = null;
    for (let i = values.length - 1; i >= 0; i--) {
      if (values[i] != null && visiblePoints[i] && Number.isFinite(Number(visiblePoints[i].v))) {
        last = values[i];
        lastBot = Number(visiblePoints[i].v);
        break;
      }
    }
    if (last == null) return null;
    const spy = round2(last);
    const pnl = round2(spy - Number(baseline));
    const pct = Number(baseline) ? round2((spy / Number(baseline) - 1) * 100) : 0;
    const gap = round2(lastBot - spy);
    const words = benchParts(pnl, pct, gap);
    return { text: words.text, spySentence: words.spySentence, gapSentence: words.gapSentence, spy, pnl, pct, gap, values };
  }

  function benchLine(equity) {
    const pts = finitePoints(equity);
    const start = Number(equity && equity.starting_capital);
    if (!Number.isFinite(start) || start <= 0) return null;
    const summary = benchSummary(pts, pts, start);
    return summary ? {
      text: summary.text,
      spySentence: summary.spySentence,
      gapSentence: summary.gapSentence,
      spy: summary.spy,
      pnl: summary.pnl,
      pct: summary.pct,
      gap: summary.gap
    } : null;
  }

  function rangePoints(equity, range) {
    const points = finitePoints(equity);
    const daily = (equity && equity.daily) || [];
    if (!daily.length) return { points: points.slice(), baseline: Number(equity.starting_capital), kind: 'all' };
    if (range === '1d') {
      const day = daily[daily.length - 1];
      return {
        points: points.filter(p => p.t.slice(0, 10) === day.date),
        baseline: Number(day.open),
        kind: '1d',
        day
      };
    }
    if (range === '1w') {
      const days = daily.slice(-5);
      const set = {};
      days.forEach(d => { set[d.date] = true; });
      return {
        points: points.filter(p => set[p.t.slice(0, 10)]),
        baseline: Number(days[0].open),
        kind: '1w',
        days
      };
    }
    return { points: points.slice(), baseline: Number(equity.starting_capital), kind: 'all' };
  }

  return {
    DOW, MON, FLAT, round2, partsOf, etNow, fmtTime, fmtDol, fmtPct, trimShares, holdWords,
    report, sessionLine, lifeLine, pageTitle, metaDescription, statusLine, doingCopy, noteList, rangePoints, recentEvents, tradeEvents, clockStamp,
    rebaseBenchmark, benchSummary, benchLine
  };
});
