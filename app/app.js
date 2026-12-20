/* Mecze – analiza 5 lig. Zwykły JS bez bibliotek; dane w data/*.json (generuje mecze/export.py). */
(function () {
  "use strict";
  var $view = document.getElementById("view");
  var cache = {};
  var LEAGUES = ["pl", "laliga", "seriea", "bundesliga", "ligue1"];
  var LNAME = { pl: "Premier League", laliga: "La Liga", seriea: "Serie A", bundesliga: "Bundesliga", ligue1: "Ligue 1" };
  var LFLAG = { pl: "🏴", laliga: "🇪🇸", seriea: "🇮🇹", bundesliga: "🇩🇪", ligue1: "🇫🇷" };
  var state = { league: localStorage.getItem("mecze.league") || "all", stat: "xg" };

  // ---------------------------------------------------------------- narzędzia
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function load(name) {
    if (!cache[name]) {
      cache[name] = fetch("data/" + name + ".json", { cache: "no-cache" }).then(function (r) {
        if (!r.ok) throw new Error("Brak danych: " + name + " (HTTP " + r.status + ")");
        return r.json();
      });
      cache[name].catch(function () { delete cache[name]; });
    }
    return cache[name];
  }
  function goli(n) { return n + (n === 1 ? " gol" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14)) ? " gole" : " goli"); }
  function pct(x, d) { return x == null ? "–" : (x * 100).toFixed(d == null ? 0 : d) + "%"; }
  function num(x, d) { return x == null ? "–" : Number(x).toFixed(d == null ? 2 : d); }
  function odd(p) { return p ? (1 / p).toFixed(2) : "–"; }
  function sign(x, d) { return x == null ? "–" : (x > 0 ? "+" : "") + (x * 100).toFixed(d == null ? 1 : d) + "%"; }
  function cls(x) { return x == null ? "" : (x > 0 ? "pos" : (x < 0 ? "neg" : "")); }
  function form(seq) {
    return '<span class="form">' + String(seq || "").split("").map(function (c) {
      return '<span class="' + c + '">' + ({ W: "W", D: "R", L: "P" }[c] || c) + "</span>";
    }).join("") + "</span>";
  }
  // godziny w plikach są czasem brytyjskim; Polska jest zawsze godzinę dalej (oba kraje zmieniają czas razem)
  function plTime(date, time) {
    if (!time) return { date: date, time: "" };
    var p = time.split(":"), d = new Date(date + "T00:00:00Z");
    d.setUTCHours(+p[0] + 1, +p[1]);
    var iso = d.toISOString();
    return { date: iso.slice(0, 10), time: iso.slice(11, 16) };
  }
  var DAYS = ["niedziela", "poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota"];
  function dayLabel(iso) {
    var d = new Date(iso + "T12:00:00Z"), t = new Date(); t.setHours(12, 0, 0, 0);
    var diff = Math.round((d - new Date(t.toISOString().slice(0, 10) + "T12:00:00Z")) / 864e5);
    var nm = diff === 0 ? "Dziś" : diff === 1 ? "Jutro" : diff === -1 ? "Wczoraj" : DAYS[d.getUTCDay()];
    return nm.charAt(0).toUpperCase() + nm.slice(1) + ", " + d.getUTCDate() + "." + String(d.getUTCMonth() + 1).padStart(2, "0");
  }
  function bar3(a, b, c) {
    return '<div class="bar3"><span style="width:' + a * 100 + '%"></span><span style="width:' + b * 100 + '%"></span><span style="width:' + c * 100 + '%"></span></div>';
  }
  function fail(e) { $view.innerHTML = '<div class="empty">Nie udało się wczytać danych. ' + esc(e.message) + "</div>"; console.error(e); }
  function setTab(t) {
    Array.prototype.forEach.call(document.querySelectorAll("#tabs a"), function (a) { a.classList.toggle("on", a.dataset.tab === t); });
  }
  function leagueChips(active, withAll) {
    var list = (withAll ? ["all"] : []).concat(LEAGUES);
    return '<div class="chips">' + list.map(function (l) {
      return '<button class="chip' + (l === active ? " on" : "") + '" data-league="' + l + '">' + (l === "all" ? "Wszystkie" : LFLAG[l] + " " + LNAME[l]) + "</button>";
    }).join("") + "</div>";
  }

  // ---------------------------------------------------------------- Mecze
  function viewFixtures() {
    setTab("mecze");
    return load("fixtures").then(function (d) {
      var fx = d.fixtures.filter(function (f) { return state.league === "all" || f.league === state.league; });
      var html = "<h1>Najbliższe mecze</h1>" + leagueChips(state.league, true);
      if (!fx.length) {
        html += '<div class="empty">Brak zaplanowanych meczów' + (state.league !== "all" ? " w tej lidze (może przerwa w rozgrywkach)" : "") + ". Lista odświeża się codziennie.</div>";
      }
      var lastDay = "";
      fx.forEach(function (f) {
        var t = plTime(f.date, f.time);
        if (t.date !== lastDay) { html += '<div class="day">' + dayLabel(t.date) + "</div>"; lastDay = t.date; }
        var fair = f.odds && f.odds.fair, m = f.model;
        var p = fair || (m ? [m["1"], m.X, m["2"]] : null);
        var safe = f.tiers && f.tiers[0] && f.tiers[0].picks[0];
        html += '<a class="card fx" href="#/mecz/' + encodeURIComponent(f.id) + '">' +
          '<div class="time">' + esc(t.time) + '<span class="lg">' + LFLAG[f.league] + "</span></div>" +
          '<div class="teams"><div><b>' + esc(f.home) + "</b></div><div><b>" + esc(f.away) + "</b></div>" +
          (p ? bar3(p[0], p[1], p[2]) : "") + (safe ? '<p class="small safe">' + esc(safe.name) + " <b>" + pct(safe.p) + "</b></p>" : "") + "</div>" +
          '<div class="probs">' + (p ? "<span>1 <b>" + pct(p[0]) + "</b></span><span>X <b>" + pct(p[1]) + "</b></span><span>2 <b>" + pct(p[2]) + "</b></span>" : "") +
          (f.typ ? '<span class="typ" title="Typ wg najlepszej strategii z zakładki Typer">' + f.typ[0] + ":" + f.typ[1] + "</span>" : "") +
          "</div></a>";
      });
      html += '<p class="muted small pad">Procenty to szanse na 1, X i 2 z kursów rynku bez marży bukmachera. Pod drużynami najpewniejszy typ meczu. Kliknij mecz, żeby zobaczyć typy na mały, średni i duży kurs.</p>';
      $view.innerHTML = html;
    });
  }

  // ---------------------------------------------------------------- Mecz
  function cmpRow(label, h, a, d, higherBetter) {
    if (h == null && a == null) return "";
    var mx = Math.max(Math.abs(h || 0), Math.abs(a || 0)) || 1;
    var wh = Math.round(60 * Math.abs(h || 0) / mx), wa = Math.round(60 * Math.abs(a || 0) / mx);
    var bh = "", ba = "";
    if (h != null && a != null && h !== a && higherBetter != null) {
      var hBetter = higherBetter ? h > a : h < a;
      bh = hBetter ? "font-weight:700" : ""; ba = hBetter ? "" : "font-weight:700";
    }
    return '<div class="v h"><span style="' + bh + '">' + num(h, d) + '</span><i style="width:' + wh + 'px"></i></div><div class="lab">' + label +
      '</div><div class="v a"><i style="width:' + wa + 'px"></i><span style="' + ba + '">' + num(a, d) + "</span></div>";
  }
  function calcRows(items) {
    var off = arguments[1] || 0;
    var rows = items.map(function (x, i) {
      i += off;
      var p = x.fair != null ? x.fair : x.model;
      return '<div>' + esc(x.pick) + '</div><div class="muted">uczciwy ' + odd(x.fair) + '<br><span class="small">model ' + odd(x.model) + '</span></div>' +
        '<div><input inputmode="decimal" placeholder="Twój kurs" data-calc="' + i + '" aria-label="Twój kurs na ' + esc(x.pick) + '"></div>' +
        '<div class="res" id="calc' + i + '" data-p="' + (p == null ? "" : p) + '" data-m="' + (x.model == null ? "" : x.model) + '">' + (x.max ? '<span class="muted small">najlepszy ' + x.max + "</span>" : "") + "</div>";
    });
    return rows.join("");
  }
  function scorerBox(team, sc, bk) {
    var h = '<div class="card"><h3>' + esc(team) + ": strzelcy</h3>";
    if (!sc.length) h += '<p class="muted small">Brak danych o zawodnikach.</p>';
    sc.forEach(function (x) {
      h += '<div class="kv"><span>' + (x.hot ? "🔥 " : "") + esc(x.name) + ' <span class="muted small">' + esc(x.pos) + " · " + goli(x.g) + ", " + x.g5 + " w 5 ost.</span></span><span><b>" + pct(x.p) + '</b> <span class="muted small">' + odd(x.p) + "</span></span></div>";
    });
    if (bk && bk.length) {
      h += '<h3 style="margin-top:12px">Kartka dla zawodnika</h3>';
      bk.forEach(function (x) { h += '<div class="kv"><span>' + esc(x.name) + ' <span class="muted small">' + x.y + " żółtych w " + x.apps + " meczach</span></span><span>" + pct(x.p) + ' <span class="muted small">' + odd(x.p) + "</span></span></div>"; });
    }
    return h + "</div>";
  }
  function onCalc(e) {
    var inp = e.target; if (!inp.dataset || inp.dataset.calc == null) return;
    var out = document.getElementById("calc" + inp.dataset.calc);
    var o = parseFloat(String(inp.value).replace(",", "."));
    var p = parseFloat(out.dataset.p), pm = parseFloat(out.dataset.m);
    if (!o || o <= 1 || isNaN(p)) { out.innerHTML = '<span class="muted small">wpisz kurs, np. 2,10</span>'; return; }
    var ev = p * o - 1;
    var verdict = ev > 0.02 ? '<span class="badge">powyżej uczciwej ceny</span>' : ev > -0.02 ? '<span class="badge gray">mniej więcej uczciwy</span>' : '<span class="badge bad">poniżej</span>';
    out.innerHTML = '<span class="' + cls(ev) + '">' + sign(ev) + "</span> " + verdict + (isNaN(pm) ? "" : '<br><span class="small muted">wg modelu ' + sign(pm * o - 1) + "</span>");
  }
  var TIER_NOTE = { maly: "zwykle wchodzi, mały zysk", sredni: "mniej więcej co drugi raz", duzy: "rzadziej, ale kurs wysoki" };
  function tierCard(t, stat) {
    var h = '<div class="card tier ' + t.id + '"><div class="tierhead"><h3>' + esc(t.label) + ' <span class="muted small">' + t.range[0].toFixed(2) + "–" + t.range[1].toFixed(2) + "</span></h3>" +
      '<span class="muted small">' + TIER_NOTE[t.id] + "</span></div>";
    if (!t.picks.length) h += '<p class="muted small">Brak typu w tym przedziale, z którym zgadzają się dane.</p>';
    t.picks.forEach(function (x) {
      h += '<div class="pick"><div class="pname">' + esc(x.name) + '</div><div class="pp"><b>' + pct(x.p) + '</b><span class="muted small">kurs ' + num(x.odds) + "</span></div>" +
        (x.why && x.why.length ? '<ul class="why">' + x.why.map(function (w) { return "<li>" + esc(w) + "</li>"; }).join("") + "</ul>" : "") + "</div>";
    });
    if (stat && stat.n) h += '<p class="small muted tierstat">Sprawdzone na ' + stat.n.toLocaleString("pl-PL") + " typach z sezonów 2021–2026: weszło " + pct(stat.hit) + ", przewidywaliśmy " + pct(stat.pred) + ".</p>";
    return h + "</div>";
  }
  function viewMatch(id) {
    setTab("mecze");
    $view.classList.remove("explained");
    return Promise.all([load("fixtures"), load("tiers").catch(function () { return null; })]).then(function (res) {
      var d = res[0], ts = res[1], tstat = {};
      if (ts) ts.tiers.forEach(function (x) { tstat[x.id] = x; });
      var f = d.fixtures.filter(function (x) { return x.id === id; })[0];
      if (!f) { $view.innerHTML = '<div class="empty">Tego meczu nie ma już na liście (pewnie się odbył). <a href="#/">Wróć do meczów</a></div>'; return; }
      return load("league-" + f.league).then(function (lg) {
        var th = lg.teams[f.home] || null, ta = lg.teams[f.away] || null;
        var t = plTime(f.date, f.time), m = f.model || {}, o = f.odds || {};
        var fair = o.fair;
        var p3 = fair || (m["1"] != null ? [m["1"], m.X, m["2"]] : null);
        var h = '<div class="card head"><div class="muted small">' + LFLAG[f.league] + " " + LNAME[f.league] + " · " + dayLabel(t.date) + " " + esc(t.time) + "</div>" +
          '<div class="vs"><a href="#/druzyna/' + f.league + "/" + esc(f.hslug) + '">' + esc(f.home) + '</a><span class="muted">–</span><a href="#/druzyna/' + f.league + "/" + esc(f.aslug) + '">' + esc(f.away) + "</a></div>";
        if (p3) h += '<div class="win3"><div><b>' + pct(p3[0]) + '</b><span class="muted small">wygra ' + esc(f.home) + '</span></div><div><b>' + pct(p3[1]) + '</b><span class="muted small">remis</span></div><div><b>' + pct(p3[2]) + '</b><span class="muted small">wygra ' + esc(f.away) + "</span></div></div>" + bar3(p3[0], p3[1], p3[2]);
        if (f.typ) h += '<div class="small" style="margin-top:8px">Typ na dokładny wynik: <span class="typ">' + f.typ[0] + ":" + f.typ[1] + "</span></div>";
        h += "</div>";
        (f.tiers || []).forEach(function (x) { h += tierCard(x, tstat[x.id]); });
        h += '<p class="small muted pad" style="padding-top:0">Szansa to prawdopodobieństwo, kurs to kurs uczciwy (bez marży). Jeśli Twój buk daje więcej, to dobry znak. Gole i kombinacje liczę z kursów rynku, rożne, kartki i strzelców z naszych statystyk. Typ trafia tu tylko wtedy, gdy nasz model nie daje mu wyraźnie mniej niż rynek.</p>';
        h += '<button class="btn wide" id="explain" aria-expanded="false">Wytłumacz: pokaż wszystkie dane</button><div id="more" hidden>';

        // szanse
        h += '<div class="grid2"><div class="card"><h3>Szanse 1X2</h3>';
        if (fair) h += '<div class="kv"><span>Rynek (bez marży)</span><span>' + pct(fair[0]) + " · " + pct(fair[1]) + " · " + pct(fair[2]) + "</span></div>" + bar3(fair[0], fair[1], fair[2]);
        if (m["1"] != null) h += '<div class="kv" style="margin-top:8px"><span>Nasz model</span><span>' + pct(m["1"]) + " · " + pct(m.X) + " · " + pct(m["2"]) + "</span></div>" + bar3(m["1"], m.X, m["2"]);
        if (o.margin != null) h += '<p class="small muted">Marża bukmacherów w średnim kursie: ' + pct(o.margin, 1) + ". Rynek jest trafniejszy od modelu (zob. „Jak to działa”), więc model traktuj jako drugą opinię.</p>";
        h += '</div><div class="card"><h3>Gole</h3>';
        if (m.xh != null) {
          h += '<div class="kv"><span>Oczekiwane gole</span><span><b>' + num(m.xh) + "</b> : <b>" + num(m.xa) + "</b></span></div>" +
            '<div class="kv"><span>Over 1.5 / 2.5 / 3.5</span><span>' + pct(m["o1.5"]) + " / " + pct(m["o2.5"]) + " / " + pct(m["o3.5"]) + "</span></div>" +
            '<div class="kv"><span>Obie strzelą (BTTS)</span><span>' + pct(m.btts) + " <span class='muted small'>kurs uczciwy " + odd(m.btts) + "</span></span></div>";
          if (o.ou_fair) h += '<div class="kv"><span>Over 2.5 wg rynku</span><span>' + pct(o.ou_fair[0]) + "</span></div>";
          h += '<div class="kv"><span>Najczęstsze wyniki</span><span>' + (m.scores || []).slice(0, 4).map(function (s) { return s[0] + ":" + s[1] + " <span class='muted small'>" + pct(s[2]) + "</span>"; }).join(" · ") + "</span></div>";
        }
        h += "</div></div>";

        // sprawdź kurs
        h += '<div class="card"><h3>Sprawdź swój kurs</h3><p class="small muted" style="margin-top:0">Wpisz kurs ze swojego bukmachera (STS, Superbet, Betclic, Fortuna…). Porównam go z uczciwą ceną z giełdy Betfair, czyli z kursem bez marży.</p>' +
          '<div class="calc">' + calcRows((f.picks || []).slice()) + "</div></div>";

        // kombinacje
        if (f.combos && f.combos.length) {
          var off = (f.picks || []).length;
          h += '<div class="card"><h3>Kombinacje w jednym meczu</h3><p class="small muted" style="margin-top:0">Szanse liczone z tego samego rozkładu wyników' + (f.market ? ", dopasowanego do kursów rynku" : "") + ', więc uwzględniają, że zdarzenia idą w parze (np. wygrana faworyta i dużo goli). „Uczciwy” to kurs bez marży: jeśli Twój buk daje więcej, wpisz go obok.</p>' +
            '<div class="calc">' + calcRows(f.combos.map(function (c) { return { pick: c.name, fair: c.p, model: c.model, max: null }; }), off) + "</div></div>";
        }

        // strzelcy i kartki
        if (f.scorers && (f.scorers.home.length || f.scorers.away.length)) {
          h += '<div class="grid2">' + scorerBox(f.home, f.scorers.home, f.bookings && f.bookings.home) + scorerBox(f.away, f.scorers.away, f.bookings && f.bookings.away) + "</div>" +
            '<p class="small muted pad" style="padding-top:0">Strzelcy: szansa na co najmniej jednego gola = oczekiwane gole drużyny × udział zawodnika w golach i celnych strzałach × szansa, że zagra od początku. Bez kontuzji i składów, więc sprawdź skład przed meczem. 🔥 = w gazie (3+ gole w 5 ostatnich meczach drużyny albo 2 gole i dużo celnych strzałów).</p>';
        }

        // rożne i kartki
        if (f.corners || f.cards) {
          h += '<div class="grid2">';
          if (f.corners) h += '<div class="card"><h3>Rożne (szacunek)</h3><div class="kv"><span>' + esc(f.home) + " / " + esc(f.away) + "</span><span>" + num(f.corners.h, 1) + " / " + num(f.corners.a, 1) + '</span></div><div class="kv"><span>Razem</span><span><b>' + num(f.corners.total, 1) + '</b></span></div><div class="kv"><span>Over 9.5 / 10.5</span><span>' + pct(f.corners["o9.5"]) + " / " + pct(f.corners["o10.5"]) + "</span></div></div>";
          if (f.cards) h += '<div class="card"><h3>Żółte kartki (szacunek)</h3><div class="kv"><span>' + esc(f.home) + " / " + esc(f.away) + "</span><span>" + num(f.cards.h, 1) + " / " + num(f.cards.a, 1) + '</span></div><div class="kv"><span>Razem</span><span><b>' + num(f.cards.total, 1) + '</b></span></div><div class="kv"><span>Over 3.5 / 4.5</span><span>' + pct(f.cards["o3.5"]) + " / " + pct(f.cards["o4.5"]) + '</span></div><p class="small muted">Bez sędziego i stawki meczu – to tylko średnie drużyn.</p></div>';
          h += "</div>";
        }

        // porównanie drużyn
        if (th && ta) {
          var sh = th.home, sa = ta.away;
          h += '<div class="card"><h3>Porównanie: ' + esc(f.home) + " u siebie vs " + esc(f.away) + " na wyjeździe (ten sezon, na mecz)</h3>" +
            '<div class="cmp">' +
            cmpRow("Gole strzelone", sh.gf, sa.gf, 2, true) + cmpRow("Gole stracone", sh.ga, sa.ga, 2, false) +
            cmpRow("xG ze strzałów", sh.xg, sa.xg, 2, true) + cmpRow("xG stracone", sh.xg_a, sa.xg_a, 2, false) +
            cmpRow("Strzały", sh.sh, sa.sh, 1, true) + cmpRow("Strzały celne", sh.sot, sa.sot, 1, true) +
            cmpRow("Celne rywala", sh.sot_a, sa.sot_a, 1, false) + cmpRow("Rożne", sh.c, sa.c, 1, true) +
            cmpRow("Faule", sh.f, sa.f, 1, null) + cmpRow("Żółte kartki", sh.y, sa.y, 1, null) +
            "</div>" +
            '<div class="cmp" style="margin-top:8px">' +
            cmpRow("Over 2.5 %", (sh.o25 || 0) * 100, (sa.o25 || 0) * 100, 0, null) + cmpRow("BTTS %", (sh.btts || 0) * 100, (sa.btts || 0) * 100, 0, null) +
            cmpRow("Czyste konto %", (sh.cs || 0) * 100, (sa.cs || 0) * 100, 0, true) +
            "</div>" +
            '<p class="small muted">Mecze: ' + sh.n + " u siebie / " + sa.n + " na wyjeździe. „xG ze strzałów” = gole, jakie zwykle dają takie strzały w tej lidze (celny ≈ " + num(lg.shot_coefs[0], 2) + " gola).</p></div>";

          h += '<div class="grid2">' + teamBox(f.league, th, lg) + teamBox(f.league, ta, lg) + "</div>";
        }

        // h2h
        if (f.h2h && f.h2h.length) {
          h += '<div class="card"><h3>Ostatnie bezpośrednie mecze</h3><table>' + f.h2h.map(function (x) {
            return '<tr><td class="l muted">' + esc(x.date) + '</td><td class="l">' + esc(x.home) + "</td><td><b>" + x.hg + ":" + x.ag + '</b></td><td class="l">' + esc(x.away) + "</td></tr>";
          }).join("") + "</table></div>";
        }
        h += "</div>";
        $view.innerHTML = h;
        $view.querySelectorAll("[data-calc]").forEach(function (i) { i.addEventListener("input", onCalc); });
        var btn = document.getElementById("explain"), more = document.getElementById("more");
        btn.addEventListener("click", function () {
          more.hidden = !more.hidden;
          $view.classList.toggle("explained", !more.hidden);
          btn.setAttribute("aria-expanded", String(!more.hidden));
          btn.textContent = more.hidden ? "Wytłumacz: pokaż wszystkie dane" : "Schowaj dane";
        });
      });
    });
  }
  function teamBox(lid, t, lg) {
    var s = t.season, r = t.rating || {};
    var row = lg.table.filter(function (x) { return x.team === t.name; })[0] || {};
    return '<div class="card"><h3><a href="#/druzyna/' + lid + "/" + esc(t.slug) + '">' + esc(t.name) + " →</a></h3>" +
      '<div class="kv"><span>Miejsce w tabeli</span><span>' + (row.pos || "–") + ". (" + (row.pts || 0) + " pkt)</span></div>" +
      '<div class="kv"><span>Siła wg modelu</span><span>' + (r.rank || "–") + ". w lidze</span></div>" +
      '<div class="kv"><span>Ostatnie 5: gole / xG</span><span>' + num(t.last5.gf, 1) + " – " + num(t.last5.ga, 1) + ' <span class="muted">(' + num(t.last5.xg, 1) + " – " + num(t.last5.xg_a, 1) + ")</span></span></div>" +
      '<div class="kv"><span>Gole minus xG (sezon)</span><span class="' + cls(s.g_minus_xg) + '">' + num(s.g_minus_xg, 1) + "</span></div>" +
      '<div class="kv"><span>Skuteczność (gol / celny)</span><span>' + pct(s.conv) + "</span></div>" +
      '<p class="small muted">' + luck(s) + "</p></div>";
  }
  function luck(s) {
    if (s.g_minus_xg == null || !s.n) return "";
    var g = s.g_minus_xg / s.n, a = s.ga_minus_xga / s.n, out = [];
    if (g > 0.25) out.push("strzela wyraźnie więcej, niż wynika ze strzałów (może to być szczęście albo świetni napastnicy)");
    if (g < -0.25) out.push("strzela mniej, niż wynika ze strzałów – wyniki mogą się poprawić");
    if (a < -0.25) out.push("traci mniej, niż powinna – bramkarz w formie albo fart");
    if (a > 0.25) out.push("traci więcej, niż wynika ze strzałów rywali");
    return out.length ? "Uwaga: " + out.join("; ") + "." : "Wyniki zgadzają się z jakością strzałów.";
  }

  // ---------------------------------------------------------------- Ligi
  var STATS = {
    xg: ["xG ze strzałów (za – przeciw)", function (t) { return [t.season.xg, t.season.xg_a, (t.season.xg || 0) - (t.season.xg_a || 0)]; }],
    goals: ["Gole (za – przeciw)", function (t) { return [t.season.gf, t.season.ga, (t.season.gf || 0) - (t.season.ga || 0)]; }],
    shots: ["Strzały celne (za – przeciw)", function (t) { return [t.season.sot, t.season.sot_a, (t.season.sot || 0) - (t.season.sot_a || 0)]; }],
    corners: ["Rożne (za – przeciw)", function (t) { return [t.season.c, t.season.c_a, (t.season.c || 0) + (t.season.c_a || 0)]; }],
    cards: ["Żółte kartki (własne – rywala)", function (t) { return [t.season.y, t.season.y_a, (t.season.y || 0) + (t.season.y_a || 0)]; }],
    o25: ["Over 2.5 i BTTS (% meczów)", function (t) { return [t.season.o25, t.season.btts, t.season.o25]; }],
  };
  function viewLeague(lid, tab) {
    setTab("ligi");
    lid = LEAGUES.indexOf(lid) >= 0 ? lid : (state.league !== "all" ? state.league : "pl");
    tab = tab || "tabela";
    return load("league-" + lid).then(function (lg) {
      var h = "<h1>" + LFLAG[lid] + " " + esc(lg.name) + ' <span class="muted small">' + esc(lg.season) + " · " + lg.played + " meczów</span></h1>" + leagueChips(lid, false) +
        '<div class="chips">' + [["tabela", "Tabela"], ["symulacja", "Symulacja sezonu"], ["statystyki", "Statystyki"]].map(function (x) {
          return '<a class="chip' + (x[0] === tab ? " on" : "") + '" href="#/liga/' + lid + "/" + x[0] + '">' + x[1] + "</a>";
        }).join("") + "</div>";
      if (!lg.table.length) { $view.innerHTML = h + '<div class="empty">Sezon jeszcze się nie zaczął.</div>'; bindLeague(); return; }
      if (tab === "tabela") {
        h += '<div class="card tw"><table><tr><th>#</th><th class="l">Drużyna</th><th>M</th><th>Pkt</th><th>Bramki</th><th title="xG ze strzałów: za – przeciw">xG</th><th>Siła</th><th class="l">Forma</th></tr>' +
          lg.table.map(function (r) {
            var t = lg.teams[r.team] || {}, s = t.season || {};
            return '<tr class="link" data-go="#/druzyna/' + lid + "/" + esc(t.slug) + '"><td>' + r.pos + '</td><td class="l">' + esc(r.team) + "</td><td>" + r.p + "</td><td><b>" + r.pts + "</b></td><td>" + r.gf + ":" + r.ga + "</td><td>" + num(s.xg * r.p, 0) + ":" + num(s.xg_a * r.p, 0) + "</td><td>" + ((t.rating || {}).rank || "–") + '</td><td class="l">' + form(r.form) + "</td></tr>";
          }).join("") + '</table><p class="small muted">„Siła” to miejsce w rankingu modelu (atak + obrona, z większą wagą świeżych meczów). Duża różnica między tabelą a siłą podpowiada, kto ma farta, a kto pecha.</p></div>';
        var a = lg.averages;
        h += '<div class="card"><h3>Średnie ligi w tym sezonie</h3><div class="grid3"><div class="kv"><span>Gole / mecz</span><b>' + num(a.goals) + '</b></div><div class="kv"><span>Wygrane gospodarzy</span><b>' + pct(a.home_win) + '</b></div><div class="kv"><span>Remisy</span><b>' + pct(a.draw) + '</b></div><div class="kv"><span>Over 2.5</span><b>' + pct(a.o25) + '</b></div><div class="kv"><span>BTTS</span><b>' + pct(a.btts) + "</b></div></div></div>";
      } else if (tab === "symulacja") {
        h += '<div class="card tw"><p class="small muted" style="margin-top:0">10 000 symulacji reszty sezonu na podstawie sił drużyn z modelu. Strefy uproszczone (bez baraży i pucharów krajowych).</p>' +
          '<table><tr><th class="l">Drużyna</th><th>Pkt teraz</th><th>Pkt (śr.)</th><th>Śr. miejsce</th><th>Mistrz</th><th>Liga Mistrzów</th><th>Spadek</th></tr>' +
          lg.sim.map(function (r) {
            var t = lg.teams[r.team] || {};
            return '<tr class="link" data-go="#/druzyna/' + lid + "/" + esc(t.slug) + '"><td class="l">' + esc(r.team) + "</td><td>" + r.pts_now + "</td><td>" + num(r.pts_exp, 0) + "</td><td>" + num(r.pos_exp, 1) + "</td><td>" + heat(r.title) + "</td><td>" + heat(r.cl) + "</td><td>" + heat(r.rel, true) + "</td></tr>";
          }).join("") + "</table></div>";
      } else {
        var st = STATS[state.stat] ? state.stat : "xg";
        var f = STATS[st][1];
        var rows = Object.keys(lg.teams).map(function (k) { return lg.teams[k]; }).sort(function (a, b) { return (f(b)[2] || 0) - (f(a)[2] || 0); });
        var isPct = st === "o25";
        h += '<div class="chips">' + Object.keys(STATS).map(function (k) { return '<button class="chip' + (k === st ? " on" : "") + '" data-stat="' + k + '">' + STATS[k][0].split(" (")[0] + "</button>"; }).join("") + "</div>" +
          '<div class="card tw"><h3>' + STATS[st][0] + ", średnio na mecz</h3><table><tr><th class=\"l\">Drużyna</th><th>" + (isPct ? "Over 2.5" : "Za") + "</th><th>" + (isPct ? "BTTS" : "Przeciw") + "</th><th>u siebie</th><th>na wyjeździe</th></tr>" +
          rows.map(function (t) {
            var v = f(t), hv = f({ season: t.home }), av = f({ season: t.away });
            var fmt = isPct ? function (x) { return pct(x); } : function (x) { return num(x, 2); };
            return '<tr class="link" data-go="#/druzyna/' + lid + "/" + esc(t.slug) + '"><td class="l">' + esc(t.name) + "</td><td><b>" + fmt(v[0]) + "</b></td><td>" + fmt(v[1]) + '</td><td class="muted">' + fmt(hv[0]) + " / " + fmt(hv[1]) + '</td><td class="muted">' + fmt(av[0]) + " / " + fmt(av[1]) + "</td></tr>";
          }).join("") + "</table></div>";
      }
      $view.innerHTML = h;
      bindLeague();
    });
  }
  function heat(p, bad) {
    if (!p) return '<span class="muted">–</span>';
    var a = Math.min(0.15 + p * 0.85, 1);
    var col = bad ? "239,93,93" : "76,195,138";
    return '<span style="display:inline-block;min-width:44px;padding:1px 4px;border-radius:4px;background:rgba(' + col + "," + a * 0.45 + ')">' + (p < 0.005 ? "<1%" : pct(p)) + "</span>";
  }
  function bindLeague() {
    $view.querySelectorAll("[data-go]").forEach(function (tr) { tr.addEventListener("click", function () { location.hash = tr.dataset.go; }); });
  }

  // ---------------------------------------------------------------- Drużyna
  function viewTeam(lid, slug) {
    setTab("ligi");
    return load("league-" + lid).then(function (lg) {
      var t = null;
      Object.keys(lg.teams).forEach(function (k) { if (lg.teams[k].slug === slug) t = lg.teams[k]; });
      if (!t) { $view.innerHTML = '<div class="empty">Nie znam tej drużyny w tym sezonie. <a href="#/liga/' + lid + '">Wróć do ligi</a></div>'; return; }
      var row = lg.table.filter(function (x) { return x.team === t.name; })[0] || {};
      var sim = (lg.sim || []).filter(function (x) { return x.team === t.name; })[0];
      var h = '<h1>' + esc(t.name) + ' <span class="muted small">' + LFLAG[lid] + " " + esc(lg.name) + " · " + (row.pos || "–") + ". miejsce, " + (row.pts || 0) + " pkt</span></h1>";
      h += '<div class="grid3">' +
        tile("Siła wg modelu", ((t.rating || {}).rank || "–") + ".", "gole " + num((t.rating || {}).xgf, 2) + " – " + num((t.rating || {}).xga, 2) + " na mecz") +
        tile("Gole minus xG", num(t.season.g_minus_xg, 1), "obrona: " + num(t.season.ga_minus_xga, 1)) +
        (sim ? tile("Symulacja", num(sim.pos_exp, 1) + ". miejsce", "mistrz " + pct(sim.title) + " · LM " + pct(sim.cl) + " · spadek " + pct(sim.rel)) : "") + "</div>";
      h += '<div class="card">' + trendChart(t.matches.slice().reverse()) + "</div>";
      h += '<div class="card tw"><h3>Profil na mecz</h3><table><tr><th class="l"></th><th>Gole</th><th>Stracone</th><th>xG</th><th>xG str.</th><th>Strzały</th><th>Celne</th><th>Rożne</th><th>Kartki</th><th>Over 2.5</th><th>BTTS</th></tr>' +
        [["Sezon", t.season], ["U siebie", t.home], ["Na wyjeździe", t.away], ["Ostatnie 5", t.last5]].map(function (x) {
          var s = x[1];
          return '<tr><td class="l">' + x[0] + ' <span class="muted small">(' + s.n + ")</span></td><td>" + num(s.gf) + "</td><td>" + num(s.ga) + "</td><td>" + num(s.xg) + "</td><td>" + num(s.xg_a) + "</td><td>" + num(s.sh, 1) + "</td><td>" + num(s.sot, 1) + "</td><td>" + num(s.c, 1) + "</td><td>" + num(s.y, 1) + "</td><td>" + pct(s.o25) + "</td><td>" + pct(s.btts) + "</td></tr>";
        }).join("") + "</table></div>";
      if (t.players && t.players.length) {
        h += '<div class="card tw"><h3>Zawodnicy (sezon)</h3><table><tr><th class="l">Zawodnik</th><th>Mecze (od 1.)</th><th>Gole</th><th>Asysty</th><th>Strzały (celne)</th><th>Gole w 5 ost.</th><th>Kartki</th><th class="l">Ostatnie mecze</th></tr>' +
          t.players.map(function (x) {
            var hot = x.g5 >= 3 || (x.g5 >= 2 && x.sot5 >= 6);
            return '<tr><td class="l">' + (hot ? "🔥 " : "") + esc(x.name) + ' <span class="muted small">' + esc(x.pos) + "</span></td><td>" + x.apps + " (" + x.starts + ")</td><td><b>" + x.g + "</b></td><td>" + x.a + "</td><td>" + x.sh + " (" + x.sot + ")</td><td>" + x.g5 + "</td><td>" + x.y + (x.r ? " + " + x.r + "🟥" : "") + '</td><td class="l small">' + (x.last || []).map(function (l) { return l[2] ? "⚽".repeat(Math.min(l[2], 3)) : (l[1] ? "·" : "–"); }).join(" ") + "</td></tr>";
          }).join("") + '</table><p class="small muted">Ostatnie mecze zawodnika: ⚽ gol, · zagrał bez gola, – wszedł z ławki bez gola. Dane zawodników: ESPN.</p></div>';
      }
      h += '<div class="card tw"><h3>Mecze w sezonie</h3><table><tr><th class="l">Data</th><th class="l">Rywal</th><th>Wynik</th><th>xG</th><th>Strzały (celne)</th><th>Rożne</th><th>Kartki</th></tr>' +
        t.matches.map(function (m) {
          return '<tr><td class="l muted">' + esc(m.date.slice(5).split("-").reverse().join(".")) + '</td><td class="l">' + (m.home ? "" : "@ ") + esc(m.opp) + '</td><td><b class="' + (m.res === "W" ? "pos" : m.res === "L" ? "neg" : "") + '">' + m.gf + ":" + m.ga + "</b></td><td>" + num(m.xg, 1) + ":" + num(m.xg_a, 1) + "</td><td>" + (m.sh == null ? "–" : m.sh + " (" + m.sot + ")") + " : " + (m.sh_a == null ? "–" : m.sh_a + " (" + m.sot_a + ")") + "</td><td>" + (m.c == null ? "–" : m.c + ":" + m.c_a) + "</td><td>" + (m.y == null ? "–" : m.y + ":" + m.y_a) + "</td></tr>";
        }).join("") + "</table></div>";
      $view.innerHTML = h;
    });
  }
  function tile(label, big, sub) { return '<div class="card"><div class="muted small">' + label + '</div><div class="big">' + big + '</div><div class="small muted">' + sub + "</div></div>"; }
  function trendChart(ms) {
    // średnia krocząca (5 meczów) xG za i przeciw
    var pts = ms.filter(function (m) { return m.xg != null; });
    if (pts.length < 3) return '<p class="muted small">Za mało meczów na wykres.</p>';
    var W = 640, H = 170, P = 26, k = 5;
    function roll(key) {
      return pts.map(function (_, i) { var s = pts.slice(Math.max(0, i - k + 1), i + 1); return s.reduce(function (a, m) { return a + m[key]; }, 0) / s.length; });
    }
    var a = roll("xg"), b = roll("xg_a"), mx = Math.max.apply(null, a.concat(b, [2.5]));
    function path(v) { return v.map(function (y, i) { return (i ? "L" : "M") + (P + i * (W - 2 * P) / Math.max(v.length - 1, 1)).toFixed(1) + "," + (H - P - y / mx * (H - 2 * P)).toFixed(1); }).join(""); }
    var grid = [0, 1, 2, 3].filter(function (g) { return g <= mx; }).map(function (g) { var y = H - P - g / mx * (H - 2 * P); return '<line x1="' + P + '" x2="' + (W - P) + '" y1="' + y + '" y2="' + y + '" stroke="#2b3742"/><text x="4" y="' + (y + 4) + '">' + g + "</text>"; }).join("");
    return '<h3>Forma: xG ze strzałów, średnia z 5 meczów</h3><svg viewBox="0 0 ' + W + " " + H + '" width="100%" role="img" aria-label="Wykres formy">' + grid +
      '<path d="' + path(a) + '" fill="none" stroke="#4cc38a" stroke-width="2.5"/><path d="' + path(b) + '" fill="none" stroke="#ef5d5d" stroke-width="2.5"/></svg>' +
      '<div class="small"><span class="pos">■ stwarzane</span> &nbsp; <span class="neg">■ dopuszczane</span></div>';
  }

  // ---------------------------------------------------------------- Okazje
  function curveSvg(series, colors, labels) {
    var W = 640, H = 200, P = 30;
    var all = [].concat.apply([0], series.map(function (s) { return s.map(function (x) { return x[1]; }); }));
    var mn = Math.min.apply(null, all), mx = Math.max.apply(null, all), span = (mx - mn) || 1;
    var n = Math.max.apply(null, series.map(function (s) { return s.length; }));
    function y(v) { return H - P - (v - mn) / span * (H - 2 * P); }
    var paths = series.map(function (s, k) {
      return '<path fill="none" stroke-width="2.2" stroke="' + colors[k] + '" d="' + s.map(function (p, i) { return (i ? "L" : "M") + (P + i * (W - 2 * P) / Math.max(n - 1, 1)).toFixed(1) + "," + y(p[1]).toFixed(1); }).join("") + '"/>';
    }).join("");
    var first = (series[0][0] || [""])[0], last = (series[0][series[0].length - 1] || [""])[0];
    return '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" role="img" aria-label="Krzywa zysku"><line x1="' + P + '" x2="' + (W - P) + '" y1="' + y(0) + '" y2="' + y(0) + '" stroke="#53616d" stroke-dasharray="4 4"/>' +
      '<text x="2" y="' + (y(0) + 4) + '">0</text><text x="2" y="' + (y(mx) + 4) + '">' + Math.round(mx) + '</text><text x="2" y="' + (y(mn) + 4) + '">' + Math.round(mn) + "</text>" + paths +
      '<text x="' + P + '" y="' + (H - 6) + '">' + esc(first) + '</text><text x="' + (W - P - 50) + '" y="' + (H - 6) + '">' + esc(last) + "</text></svg>" +
      '<div class="small">' + labels.map(function (l, k) { return '<span style="color:' + colors[k] + '">■ ' + l + "</span>"; }).join(" &nbsp; ") + "</div>";
  }
  function sumRow(label, s) {
    if (!s || !s.n) return '<tr><td class="l">' + label + '</td><td colspan="5" class="muted">brak</td></tr>';
    return '<tr><td class="l">' + label + "</td><td>" + s.n + "</td><td>" + pct(s.hit) + "</td><td>" + num(s.avg_odds) + '</td><td class="' + cls(s.roi) + '"><b>' + sign(s.roi) + '</b> <span class="muted small">(' + sign(s.roi_lo, 0) + " … " + sign(s.roi_hi, 0) + ")</span></td><td>" + (s.clv == null ? "–" : sign(s.clv)) + "</td></tr>";
  }
  var SUMHEAD = '<tr><th class="l"></th><th>Zakłady</th><th>Trafione</th><th>Śr. kurs</th><th>Zysk na zakład (95%)</th><th title="O ile kurs był lepszy od uczciwego kursu na zamknięciu">CLV</th></tr>';
  function viewValue() {
    setTab("okazje");
    return Promise.all([load("fixtures"), load("backtest"), load("ledger").catch(function () { return null; })]).then(function (r) {
      var fx = r[0].fixtures, bt = r[1], lg = r[2];
      var val = [];
      fx.forEach(function (f) { (f.value || []).forEach(function (v) { val.push({ f: f, v: v }); }); });
      var h = "<h1>Okazje kursowe</h1>" +
        '<div class="note">Okazja = najlepszy kurs na rynku jest o ponad ' + pct(bt.shop.edge) + " wyższy od uczciwej ceny z giełdy Betfair. W historii (" + esc(bt.shop.from) + "–dziś) dawało to <b class=\"" + cls(bt.shop.all.roi) + "\">" + sign(bt.shop.all.roi) + "</b> na zakład. Haczyk: „najlepszy kurs” to zwykle zagraniczny bukmacher, a w Polsce legalnie grasz tylko u kilku. Dlatego najlepiej wpisywać swój kurs w „Sprawdź swój kurs” przy meczu.</div>";
      if (!val.length) h += '<div class="card empty">Teraz nie ma żadnej okazji. To normalne: zdarzają się rzadko i szybko znikają.</div>';
      val.forEach(function (x) {
        var t = plTime(x.f.date, x.f.time);
        h += '<a class="card fx" href="#/mecz/' + encodeURIComponent(x.f.id) + '"><div class="time">' + esc(t.time) + '<span class="lg">' + LFLAG[x.f.league] + "</span></div><div><b>" + esc(x.f.home) + " – " + esc(x.f.away) + '</b><div class="small muted">' + dayLabel(t.date) + " · typ <b>" + esc(x.v.pick) + "</b> po " + x.v.max + " (uczciwy " + odd(x.v.fair) + ')</div></div><div><span class="badge">' + sign(x.v.edge) + "</span></div></a>";
      });
      if (lg) {
        var s = lg.summary;
        h += "<h2>Wirtualny dziennik</h2><div class=\"card\"><p class=\"small muted\" style=\"margin-top:0\">Każda okazja pokazana w apce zapisuje się tu sama (stawka 1 j., najlepszy kurs) i rozlicza po meczu. To prawdziwy test na żywo, bez poprawiania historii.</p>" +
          '<div class="grid3"><div class="kv"><span>Rozliczone</span><b>' + s.bets + '</b></div><div class="kv"><span>Czekają</span><b>' + s.open + '</b></div><div class="kv"><span>Wynik</span><b class="' + cls(s.profit) + '">' + (s.profit > 0 ? "+" : "") + num(s.profit, 2) + " j.</b></div></div>" +
          (lg.rows.length ? '<div class="tw"><table style="margin-top:8px"><tr><th class="l">Mecz</th><th>Typ</th><th>Kurs</th><th>Wynik</th><th>Zysk</th></tr>' + lg.rows.slice(0, 40).map(function (x) {
            return '<tr><td class="l">' + esc(x.home) + " – " + esc(x.away) + ' <span class="muted small">' + esc(x.date) + "</span></td><td>" + esc(x.pick) + "</td><td>" + x.odds + "</td><td>" + (x.score || '<span class="muted">czeka</span>') + '</td><td class="' + cls(x.profit) + '">' + (x.profit == null ? "–" : num(x.profit, 2)) + "</td></tr>";
          }).join("") + "</table></div>" : '<p class="muted small">Jeszcze pusto: pierwsze typy pojawią się przy najbliższej okazji.</p>') + "</div>";
      }
      h += "<h2>Historia strategii (test w przód)</h2><div class=\"card\">" + curveSvg([bt.shop.curve], ["#4cc38a"], ["Okazje kursowe: zysk w jednostkach (1 j. na zakład)"]) +
        '<div class="tw"><table style="margin-top:10px">' + SUMHEAD + bt.shop.edges.map(function (e) {
          return sumRow("próg " + pct(e.edge) + ", najlepszy kurs", e.max) + sumRow("próg " + pct(e.edge) + ", tylko Bet365", e.b365);
        }).join("") + "</table></div>" +
        '<p class="small muted">Wariant „tylko Bet365” pokazuje, co zostaje, gdy masz jednego, dużego bukmachera: okazji jest kilka razy mniej i wynik jest dużo mniej pewny. Polscy bukmacherzy nie są w danych.</p></div>';
      h += '<div class="card tw"><h3>Po sezonach (próg ' + pct(bt.shop.edge) + ")</h3><table>" + SUMHEAD + bt.shop.seasons.map(function (s) { return sumRow(s.season, s); }).join("") + "</table></div>";
      h += '<div class="card tw"><h3>Po ligach</h3><table>' + SUMHEAD + LEAGUES.map(function (l) { return sumRow(LFLAG[l] + " " + LNAME[l], bt.shop.leagues[l]); }).join("") + "</table></div>";
      $view.innerHTML = h;
    });
  }

  // ---------------------------------------------------------------- Typer
  function rankTable(rows, names, chosen) {
    return '<div class="tw"><table><tr><th class="l">Strategia</th><th>Punkty</th><th>Na mecz</th><th>Dokładne (3 pkt)</th><th>Trafiony zwycięzca/remis</th></tr>' +
      rows.map(function (r, i) {
        var nm = (names[r.id] || r.id).split(":")[0];
        return "<tr" + (r.id === chosen ? ' style="background:rgba(76,195,138,.08)"' : "") + '><td class="l">' + (i + 1) + ". " + esc(nm) + (r.id === chosen ? ' <span class="badge">wybrana</span>' : "") + "</td><td><b>" + r.pts + "</b></td><td>" + num(r.ppm, 2) + "</td><td>" + r.exact + ' <span class="muted small">' + pct(r.exact / r.n) + "</span></td><td>" + r.hits + ' <span class="muted small">' + pct(r.hits / r.n) + "</span></td></tr>";
      }).join("") + "</table></div>";
  }
  function viewTyper(lid) {
    setTab("typer");
    lid = LEAGUES.indexOf(lid) >= 0 ? lid : "laliga";
    return load("typer").then(function (t) {
      var L = t.leagues[lid], names = t.strategies, ch = t.chosen;
      if (!L) { $view.innerHTML = '<div class="empty">Brak danych dla tej ligi.</div>'; return; }
      var mine = L.test.filter(function (r) { return r.id === ch; })[0] || {};
      var h = "<h1>Typer: 3 pkt za wynik, 1 pkt za zwycięzcę</h1>" + leagueChips(lid, false).replace(/data-league/g, "data-typer") +
        '<div class="note ok"><b>Wybrana strategia:</b> ' + esc(names[ch]) + ". Wybrałem ją na sezonach " + esc(t.select.from) + "–" + esc(t.select.to) + " (wszystkie ligi) i dopiero potem sprawdziłem na sezonie " + esc(t.test.season) + ", którego wybór nie widział. Każdy typ powstał tylko z danych sprzed meczu.</div>" +
        '<div class="grid3">' + tile(LNAME[lid] + " " + esc(t.test.season), (mine.pts || 0) + " pkt", (mine.n || 0) + " meczów · " + num(mine.ppm, 2) + " na mecz") +
        tile("Dokładne wyniki", String(mine.exact || 0), pct((mine.exact || 0) / (mine.n || 1)) + " meczów") +
        tile("Trafiony zwycięzca / remis", String(mine.hits || 0), pct((mine.hits || 0) / (mine.n || 1)) + " meczów") + "</div>" +
        "<h2>" + LNAME[lid] + " " + esc(t.test.season) + ": wszystkie strategie</h2><div class=\"card\">" + rankTable(L.test, names, ch) +
        '<p class="small muted">W jednym sezonie jednej ligi kolejność potrafi się zmienić przez przypadek (różnica 10–20 punktów to zwykle szczęście). Dlatego strategię wybieram na wielu sezonach naraz.</p></div>' +
        "<h2>Wszystkie ligi</h2><div class=\"card\"><h3>Wybór: " + esc(t.select.from) + "–" + esc(t.select.to) + "</h3>" + rankTable(t.select.ranking, names, ch) +
        "<h3>Sprawdzenie: " + esc(t.test.season) + "</h3>" + rankTable(t.test.ranking, names, ch) +
        "<h3>Ten sezon (" + esc(t.current.season) + ") do dziś</h3>" + rankTable(t.current.ranking, names, ch) + "</div>";
      h += '<div class="card tw"><h3>' + LNAME[lid] + ": punkty w kolejnych sezonach</h3><table><tr><th class=\"l\">Sezon</th><th>Mecze</th>" +
        Object.keys(names).map(function (k) { return "<th>" + esc(names[k].split(":")[0].replace(", najwięcej punktów", " max").replace(", najczęstszy wynik", " najczęstszy")) + "</th>"; }).join("") + "</tr>" +
        L.seasons.map(function (s) { return '<tr><td class="l">' + esc(s.season) + "</td><td>" + s.n + "</td>" + Object.keys(names).map(function (k) { return "<td" + (k === ch ? ' style="font-weight:700"' : "") + ">" + (s[k] == null ? "–" : s[k]) + "</td>"; }).join("") + "</tr>"; }).join("") + "</table></div>";
      function rowsTable(title, rows) {
        if (!rows.length) return "";
        var sum = rows.reduce(function (a, r) { return a + r[7]; }, 0);
        return '<div class="card tw"><h3>' + title + " · " + sum + " pkt z " + rows.length + ' meczów</h3><table><tr><th class="l">Data</th><th class="l">Mecz</th><th>Typ</th><th>Wynik</th><th>Pkt</th></tr>' +
          rows.slice().reverse().map(function (r) {
            return '<tr><td class="l muted">' + esc(r[0].slice(5).split("-").reverse().join(".")) + '</td><td class="l">' + esc(r[1]) + " – " + esc(r[2]) + '</td><td><span class="typ">' + r[5] + ":" + r[6] + "</span></td><td><b>" + r[3] + ":" + r[4] + '</b></td><td><span class="typ p' + r[7] + '">' + r[7] + "</span></td></tr>";
          }).join("") + "</table></div>";
      }
      h += rowsTable("Ten sezon " + esc(t.current.season) + ", mecz po meczu", L.rows_current) + rowsTable("Sezon " + esc(t.test.season) + ", mecz po meczu", L.rows_test);
      $view.innerHTML = h;
    });
  }

  // ---------------------------------------------------------------- Jak to działa
  function viewHow() {
    setTab("jak");
    return Promise.all([load("backtest"), load("meta"), load("tiers").catch(function () { return null; })]).then(function (r) {
      var bt = r[0], meta = r[1], m = bt.model, ti = r[2];
      var tiersCard = "";
      if (ti) {
        tiersCard = '<div class="card"><h3>Typy na mały, średni i duży kurs</h3><p>Dla każdego meczu zbieram możliwe zakłady (zwycięzca, podwójna szansa, gole, BTTS, kombinacje, rożne, kartki, strzelcy) z szansą każdego. W każdym przedziale kursu wybieram dwa typy o najwyższej szansie, z którymi zgadza się nasz model. Gole i kombinacje biorą szansę z kursów rynku, rożne i kartki z naszych statystyk (forma drużyn ściągnięta do średniej ligi, bo sama forma przeszacowywała). Test w przód, mecz po meczu, tylko z danymi sprzed meczu. W tabeli: ile typów weszło / ile przewidywaliśmy.</p>' +
          '<div class="tw"><table><tr><th class="l">Sezon</th>' + ti.tiers.map(function (t) { return "<th>" + esc(t.label.split(" ")[0]) + "</th>"; }).join("") + "</tr>" +
          ti.seasons.map(function (x) { return '<tr><td class="l">' + x.season + "/" + String((x.season + 1) % 100).padStart(2, "0") + "</td>" + ti.tiers.map(function (t) { var v = x[t.id]; return "<td>" + Math.round(v.hit * 100) + " / " + Math.round(v.pred * 100) + "%</td>"; }).join("") + "</tr>"; }).join("") +
          '</table></div><p class="small muted">Trafienie zgodne z przewidywaniem oznacza, że procenty w apce można brać dosłownie. Nie oznacza zysku: kurs uczciwy to kurs bez marży, a bukmacher płaci mniej. Strzelców nie dało się tu sprawdzić (brak historii składów sprzed meczu).</p></div>';
      }
      var h = "<h1>Jak to działa i czy to zarabia</h1>" + tiersCard +
        '<div class="card"><h3>Skąd dane</h3><p>Wyniki, strzały, strzały celne, rożne, faule, kartki i kursy kilkunastu bukmacherów z <b>football-data.co.uk</b>, 5 lig od sezonu 2005/06. Odświeżane codziennie. Zaawansowane statystyki (xG z Opty, podania w pole karne) zniknęły z darmowych źródeł w 2026, dlatego liczymy własne „xG ze strzałów”: ile goli zwykle daje strzał celny i niecelny w danej lidze.</p></div>' +
        '<div class="card"><h3>Model</h3><p>Każda drużyna ma siłę ataku i obrony liczoną z ostatnich dwóch lat (świeższe mecze ważą więcej, połowa wagi po ' + meta.params.half_life + ' dniach), w połowie z goli, w połowie z xG ze strzałów. Z tego wychodzą oczekiwane gole i rozkład wyników (Poisson z poprawką Dixona-Colesa), a z niego 1X2, over/under, BTTS i dokładne wyniki. Rożne i kartki to średnie drużyn i rywali.</p></div>' +
        '<div class="card"><h3>Uczciwy test modelu</h3><p>Sprawdziłem ' + bt.matches.toLocaleString("pl") + " meczów od " + esc(bt.from) + ": model w każdym tygodniu znał tylko wcześniejsze mecze. Trafność (log loss, mniej = lepiej): model <b>" + num(bt.logloss.model, 3) + "</b>, kursy rynku <b>" + num(bt.logloss.market, 3) + "</b>. <b>Rynek jest trafniejszy.</b> Obstawianie typów, w których model widział przewagę, kończyło się stratą:</p>" +
        '<div class="tw"><table>' + SUMHEAD + m.edges.map(function (e) { return sumRow("1X2, przewaga modelu > " + pct(e.edge), e.x12) + sumRow("Over/Under 2.5, > " + pct(e.edge), e.ou); }).join("") + "</table></div>" +
        curveSvg([m.curve, m.curve_ou], ["#ef5d5d", "#f5a524"], ["value z modelu 1X2", "value z modelu O/U"]) +
        '<p>Dlatego apka nie każe grać pod model. Model służy do analizy: kto gra lepiej, niż mówi tabela, ile goli, rożnych i kartek się spodziewać. Pieniądze w historii dawało tylko szukanie kursów wyższych od uczciwej ceny (zakładka „Okazje”). Ten sam wniosek wyszedł w uczciwych projektach na GitHubie, które porównywałem.</p></div>' +
        '<div class="card"><h3>Co mówią badania (i co sprawdziłem u nas)</h3>' +
        '<ul style="margin:0;padding-left:18px">' +
        '<li><b>Pi-ratings</b> (Constantinou i Fenton) z uczeniem maszynowym wygrały konkurs Soccer Prediction Challenge 2017. Na naszych meczach same pi-ratings wypadły gorzej od naszego modelu (log loss 0,992 vs 0,985), a mieszanka obu poprawia wynik minimalnie (0,984). Wciąż daleko do rynku (0,968).</li>' +
        '<li><b>Strzały i xG zamiast samych goli</b>: gole są rzadkie i losowe, strzały lepiej mówią o formie. To już jest w modelu (połowa wagi na „xG ze strzałów”).</li>' +
        '<li><b>Kursy są najtrudniejszym przeciwnikiem</b>: w przeglądzie badań z 2024 r. (arXiv 2403.07669) kursy bukmacherów wypadają lepiej niż większość modeli, a uczciwe projekty na GitHubie nie biją kursów zamknięcia. Zarabiać da się na różnicach między bukmacherami („Beating the bookies with their own numbers”, Kaunitz i in. 2017), nie na przewidywaniu piłki.</li>' +
        '<li><b>Kombinacje</b>: w jednym meczu zdarzenia są powiązane (faworyt wygrywa częściej, gdy pada dużo goli), dlatego liczymy je z jednego rozkładu wyników, a nie mnożąc szanse.</li>' +
        "</ul></div>" +
        '<div class="card tw"><h3>Kalibracja modelu</h3><p class="small muted" style="margin-top:0">Gdy model mówi 40%, czy to zdarza się w ~40% meczów?</p><table><tr><th class="l">Rynek</th><th>Model mówił</th><th>Faktycznie</th><th>Meczów</th></tr>' +
        bt.calibration.map(function (c) { return '<tr><td class="l">' + ({ "1": "Wygrana gospodarzy", X: "Remis", "o2.5": "Over 2.5" }[c.m]) + "</td><td>" + pct(c.pred) + "</td><td>" + pct(c.real) + "</td><td>" + c.n + "</td></tr>"; }).join("") + "</table></div>" +
        '<div class="card"><h3>Ważne</h3><p>To narzędzie do analizy, nie porada. Bukmacherzy ograniczają konta, które regularnie wygrywają. Graj tylko u legalnych bukmacherów, za kwoty, których stratę przyjmiesz spokojnie. Pomoc: <b>800 889 880</b> (Krajowe Biuro ds. Przeciwdziałania Narkomanii, uzależnienia od hazardu).</p>' +
        '<p class="small muted">Dane wygenerowane: ' + esc(meta.generated.replace("T", " ").slice(0, 16)) + " UTC.</p></div>";
      $view.innerHTML = h;
    });
  }

  // ---------------------------------------------------------------- router
  function route() {
    var parts = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
    var p;
    window.scrollTo(0, 0);
    if (parts[0] === "mecz") p = viewMatch(parts[1]);
    else if (parts[0] === "ligi") p = viewLeague(null);
    else if (parts[0] === "liga") p = viewLeague(parts[1], parts[2]);
    else if (parts[0] === "druzyna") p = viewTeam(parts[1], parts[2]);
    else if (parts[0] === "okazje") p = viewValue();
    else if (parts[0] === "typer") p = viewTyper(parts[1]);
    else if (parts[0] === "jak") p = viewHow();
    else p = viewFixtures();
    Promise.resolve(p).catch(fail);
  }
  document.addEventListener("click", function (e) {
    var c = e.target.closest("[data-league]");
    if (c) {
      var l = c.dataset.league;
      if (location.hash.indexOf("#/liga") === 0 || location.hash.indexOf("#/ligi") === 0) { location.hash = "#/liga/" + l; return; }
      state.league = l; localStorage.setItem("mecze.league", l); route(); return;
    }
    var ty = e.target.closest("[data-typer]");
    if (ty) { location.hash = "#/typer/" + ty.dataset.typer; return; }
    var s = e.target.closest("[data-stat]");
    if (s) { state.stat = s.dataset.stat; route(); }
  });
  window.addEventListener("hashchange", route);
  load("meta").then(function (m) {
    document.getElementById("updated").textContent = "aktualizacja " + m.generated.slice(0, 10);
  }).catch(function () {});
  route();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(function () {});
})();
