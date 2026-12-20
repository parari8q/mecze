// Samotest strony: otwiera każdą zakładkę na komputerze i na telefonie, sprawdza, że nie ma błędów
// JavaScriptu, że widać treść i że kalkulator kursu liczy. Użycie: node tests/smoke.cjs _site [katalog-na-zrzuty]
const { chromium, devices } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");

const root = path.resolve(process.argv[2] || "_site");
const shots = process.argv[3];
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json" };

function serve() {
  return new Promise((ok) => {
    const srv = http.createServer((req, res) => {
      let p = decodeURIComponent(req.url.split("?")[0]);
      if (p.endsWith("/")) p += "index.html";
      const f = path.join(root, p);
      if (!f.startsWith(root) || !fs.existsSync(f)) { res.writeHead(404); return res.end("404"); }
      res.writeHead(200, { "Content-Type": TYPES[path.extname(f)] || "application/octet-stream" });
      fs.createReadStream(f).pipe(res);
    });
    srv.listen(0, () => ok(srv));
  });
}

(async () => {
  const srv = await serve();
  const base = `http://localhost:${srv.address().port}/`;
  const fixtures = JSON.parse(fs.readFileSync(path.join(root, "data/fixtures.json"))).fixtures;
  const meta = JSON.parse(fs.readFileSync(path.join(root, "data/meta.json")));
  const lg = meta.leagues[0].id;
  const league = JSON.parse(fs.readFileSync(path.join(root, `data/league-${lg}.json`)));
  const team = Object.values(league.teams)[0];
  const routes = [
    ["#/", ".card"],
    ["#/ligi", "table"],
    [`#/liga/${lg}/symulacja`, "table"],
    [`#/liga/${lg}/statystyki`, "table"],
    [`#/druzyna/${lg}/${team.slug}`, "svg, .card"],
    ["#/okazje", "svg"],
    ["#/typer/laliga", ".typ"],
    ["#/jak", "table"],
  ];
  if (fixtures.length) routes.splice(1, 0, [`#/mecz/${encodeURIComponent(fixtures.find((f) => f.scorers) ? fixtures.find((f) => f.scorers).id : fixtures[0].id)}`, ".tier .pick"]);

  const browser = await chromium.launch();
  let failed = 0;
  for (const [label, opts] of [["komputer", { viewport: { width: 1280, height: 900 } }], ["telefon", devices["iPhone 13"]]]) {
    const ctx = await browser.newContext(opts);
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => { if (m.type() === "error" && !/firestore|Failed to load resource/i.test(m.text())) errors.push(m.text()); });
    for (const [hash, sel] of routes) {
      await page.goto(base + hash);
      try {
        await page.waitForSelector(sel, { timeout: 8000 });
        const txt = await page.locator("#view").innerText();
        if (/Nie udało się wczytać|undefined|NaN/.test(txt)) throw new Error("podejrzany tekst: " + (txt.match(/.{0,40}(Nie udało|undefined|NaN).{0,40}/) || [""])[0]);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        if (overflow > 2) throw new Error(`strona szersza niż ekran o ${overflow}px`);
        if (shots) await page.screenshot({ path: path.join(shots, `${label}-${hash.replace(/[^a-z0-9]+/gi, "_")}.png`), fullPage: false });
        console.log(`ok  ${label} ${hash}`);
      } catch (e) {
        failed++; console.log(`BŁĄD ${label} ${hash}: ${e.message}`);
      }
    }
    // kalkulator kursu
    if (fixtures.length) {
      await page.goto(base + routes[1][0]);
      await page.waitForSelector(".tier .pick");
      await page.click("#explain");
      await page.waitForSelector("[data-calc]", { state: "visible" });
      if (!(await page.locator(".pick .why").first().isVisible())) { failed++; console.log(`BŁĄD ${label} Wytłumacz nie pokazuje uzasadnień`); }
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (overflow > 2) { failed++; console.log(`BŁĄD ${label} po „Wytłumacz” strona szersza o ${overflow}px`); }
      await page.fill('[data-calc="0"]', "9,5");
      const out = await page.locator("#calc0").innerText();
      if (!/%/.test(out)) { failed++; console.log(`BŁĄD ${label} kalkulator: "${out}"`); } else console.log(`ok  ${label} kalkulator: ${out.replace(/\s+/g, " ")}`);
    }
    if (errors.length) { failed++; console.log(`BŁĄD ${label} JS: ${errors.join(" | ")}`); }
    await ctx.close();
  }
  await browser.close();
  srv.close();
  if (failed) { console.log(`${failed} problem(y)`); process.exit(1); }
  console.log("Wszystko działa.");
})();
