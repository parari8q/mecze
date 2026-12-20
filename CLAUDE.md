# Mecze – analiza 5 lig (instrukcje dla Claude)

Apka do analizy meczów Premier League, La Liga, Serie A, Bundesligi i Ligue 1 pod zakłady. Strona: GitHub Pages
(https://parari8q.github.io/mecze/), dane liczy `mecze/export.py` w GitHub Actions (`.github/workflows/pages.yml`,
dwa razy dziennie). Bez AI w cyklicznych zadaniach: jeśli kiedyś potrzebne będzie wyszukiwanie (kontuzje, składy),
ma iść przez Gemini w GitHub Actions, nie przez Claude (prośba właścicielki, oszczędność tokenów).

## Zasady
- Uczciwość ponad wszystko: każdą strategię i zmianę modelu sprawdzaj testem w przód (`mecze/backtest.py`), wynik
  pokazuj w apce także wtedy, gdy jest ujemny. Nie dopasowuj parametrów na danych, na których potem chwalisz wynik.
- Rynek (kursy bez marży) jest trafniejszy od modelu – model jest „drugą opinią”, nie podstawą do typów.
- `state/ledger.json` (wirtualny dziennik) zapisuje workflow; nie poprawiaj ręcznie rozliczonych wpisów.
- Nie obchodź zabezpieczeń stron (FotMob, Sofascore, FBref mają ochronę przed botami) – używamy tylko otwartych źródeł:
  football-data.co.uk (wyniki, statystyki, kursy) i publiczne API wyników ESPN (zawodnicy).
- Każda zmiana: `python -m pytest -q` i samotest `node tests/smoke.cjs _site` (komputer + iPhone 13, bez błędów JS,
  bez poziomego przewijania na telefonie). Telefon jest ważny.
- Zgłoszenia błędów: `ZGLOSZENIA.md`. PR-y Claude może scalać sam po zielonych testach (stała zgoda właścicielki).

## Lokalnie
```
pip install -r requirements.txt
python -m mecze.export --out _site/data          # pobiera dane i liczy wszystko (~2 min, pierwszy raz dłużej)
cp -r app/. _site/ && node tests/smoke.cjs _site  # wymaga playwright
```
