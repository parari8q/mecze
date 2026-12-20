# Mecze ⚽ – analiza 5 lig

Apka na telefon i komputer: zapowiedzi meczów Premier League, La Liga, Serie A, Bundesligi i Ligue 1 ze statystykami
drużyn i zawodników, szansami (rynek bez marży i własny model), kombinacjami w jednym meczu, strzelcami, rożnymi,
kartkami, symulacją sezonu i uczciwą historią: co w przeszłości zarabiało, a co nie.

**https://parari8q.github.io/mecze/**

- `mecze/sources.py` – pobieranie danych z football-data.co.uk (2005/06–dziś, wyniki, strzały, rożne, kartki, kursy)
- `mecze/model.py` – siły drużyn (Poisson + Dixon-Coles, gole i „xG ze strzałów”), rynki, kombinacje, dopasowanie do kursów
- `mecze/backtest.py` – test w przód: model vs rynek, okazje kursowe (ostra kotwica Betfair/Pinnacle vs najlepszy kurs)
- `mecze/players.py` – zawodnicy z publicznego API wyników ESPN: gole, strzały, kartki, szansa na gola
- `mecze/sim.py` – symulacja reszty sezonu (10 000 przebiegów)
- `mecze/ledger.py` – wirtualny dziennik okazji, rozliczany automatycznie
- `app/` – strona (zwykły JS, bez bibliotek), `tests/` – testy

Tylko analiza, nie porada. 18+, graj odpowiedzialnie.
