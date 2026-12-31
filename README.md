# KADR · Polski Radar VOD & Rekomendacje

Osobista aplikacja lokalna do odkrywania nieobejrzanych filmów na **14 polskich platformach VOD**:
**HBO Max · Prime Video · Netflix · Disney+ · Apple TV / TV+ · SkyShowtime · TVP VOD · CANAL+ / Premiery · Player · Polsat Box Go · CDA Premium · Rakuten TV · Arte · MUBI** — obejmuje **abonament (`flatrate`)**, **darmowe / z reklamami (`free`)**, **wypożyczenia (`rent`)** oraz **kupno (`buy`)**.

## Co potrafi?
- **Pełna synchronizacja katalogu PL** z darmowego API TMDB (`watch_region=PL`) + automatyczne łączenie z oficjalną bazą ocen **IMDb** (`title.ratings.tsv.gz`).
- **Start od zera — Szybka kalibracja (`1–5` / `Spacja`)**: przeklikaj najgłośniejsze tytuły w 2 minuty, żeby ukryć obejrzane i od razu skalibrować profil gustu.
- **Rekomendacje z uzasadnieniem**: polecenia powstają z filmów oznaczonych jako *Świetny* (minimum 3). Łączą graf TMDB *„widzowie, którzy lubią X, oglądają też Y”* z profilem gustu (reżyser, motywy, klimat, obsada, gatunek). *Obejrzany*, *Ukryj* i *Na później* tylko usuwają film z listy, a *Słaby* odsuwa podobne tytuły. Graf jest pobierany, gdy dostępny jest token TMDB (synchronizacja albo zmienna `TMDB_TOKEN`).
- **Discovery bez szumu**: zakładki *Dla Ciebie*, *Ukryte perełki*, *Top nieobejrzane*, *Krótkie (≤ 105 min)*, *Nowości* + wyszukiwanie po klimacie (*„mroczny kryminał”*, *„kameralny”*, *„plot twist”*).
- **Elastyczne filtrowanie**: wybierasz platformy oraz typ dostępności (*Wszystkie / Abonament / Darmowe / Wypożycz / Kup*).

## Uruchomienie lokalne

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Uruchomienie aplikacji (od razu działa z bazą startową):
uvicorn app:app --reload --port 8000
```

Otwórz w przeglądarce: `http://localhost:8000`

## Pobranie pełnego aktualnego katalogu z Polski (TMDB + IMDb)

1. Załóż darmowe konto na https://www.themoviedb.org/ i przejdź do **Ustawienia → API**.
2. Skopiuj **API Read Access Token** (zaczyna się od `eyJ...`).
3. Możesz zsynchronizować katalog na dwa sposoby:
   - **Z poziomu aplikacji**: kliknij przycisk `Sync TMDB` w prawym górnym rogu, wklej token i uruchom pobieranie.
   - **Z terminala** (idealne pod codzienny cron):
     ```bash
     export TMDB_TOKEN="eyJ..."
     python sync.py
     ```
     Opcjonalnie szybki test (np. 10 stron na platformę):
     ```bash
     python sync.py --max-pages 10
     ```

Twoje oznaczenia obejrzanych filmów i lista *Na później* są zapisywane w lokalnym pliku `catalog.db` po `tmdb_id` — przeżyją każdą kolejną synchronizację katalogu.
