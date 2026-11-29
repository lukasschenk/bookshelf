# Bookworm

Photograph a bookshelf, get the titles and authors extracted automatically, review/edit them in a
grid, keep them in your library and find sale offers in online shops.

```
bookworm/
├── backend/    Django + Django REST Framework API, MariaDB/MySQL
│   ├── accounts/   register / login / logout / me (token auth)
│   ├── books/      Book, Scan, Offer models + REST endpoints
│   └── scraper/    offer search across shops (pluggable sources)
├── ml/         bookshelf_ml – photo → (title, author) extractor, standalone Python package
├── frontend/   Angular + Bootstrap UI
└── compose.yaml  MariaDB for development
```

## Quick start

```bash
# 1. Database
podman compose up -d            # or: docker compose up -d

# 2. Backend
cd backend
python3 -m venv .venv
.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu   # CPU-only, much smaller
.venv/bin/pip install -r requirements.txt -e "../ml[easyocr]"
cp .env.example .env            # set GOOGLE_BOOKS_API_KEY if you have one
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser   # optional, for /admin
.venv/bin/python manage.py runserver

# 3. Frontend
cd frontend
npm install
npx ng serve                    # http://localhost:4200 (proxies /api and /media to :8000)
```

No MariaDB at hand? Set `DB_ENGINE=sqlite` in `backend/.env`.

The first scan downloads the EasyOCR model weights (~100 MB, to `~/.EasyOCR`) and loads the model
(about a minute). After that, a photo takes a few seconds up to about a minute on a CPU, depending
on its size and how many spines it shows.

### Background scanning

Uploading only stores the photo (status `pending`). A worker processes the queue one photo at a
time (`pending → processing → done/failed`). The database is the queue, so queued scans survive
a restart, and a scan stuck in `processing` for 15 minutes is put back in the queue.

| `SCAN_WORKER` | Who processes scans |
|---------------|---------------------|
| `thread` (default) | a background thread in the Django process, so there's nothing extra to run |
| `external` | a separate process, `python manage.py scan_worker`, recommended for production (keeps the OCR model out of the web workers) |
| `sync` | inside the upload request (tests, debugging) |

## Frontend

| Page        | What it does |
|-------------|--------------|
| **Scan** (main view) | Take photos or choose/drop **several images at once**. Each is uploaded and recognised in the background right away, with a tile showing its progress (uploading, queued, recognising, done or failed, with retry). You can keep adding photos, edit books or switch pages meanwhile; the navbar shows how many scans are still running. Detected spines are drawn on the photo (green = confirmed by a catalogue, orange = check this one) and every book becomes a cell in the grid. Each cell can be edited, saved or deleted. The first cell adds a book manually. **Offers are searched automatically** for every scanned or manually added book (2 at a time), and each cell shows the 3 cheapest offers and any buy requests. |
| **My books** | All saved and discovered books as the same editable grid, with filter, search and sorting (including by cheapest offer). |
| **Offers**   | Two tabs: **For sale** (shop offers) and **Buy requests** (people who want to buy the book), each grouped by source and filterable by book and source. |
| Login / Register | Token-based authentication. You can sign in with username or email. |

*Discovered* books came from a scan and haven't been reviewed yet (dashed yellow border).
*Saved* books are confirmed by the user. Editing a discovered book saves it.

## ML extractor (`ml/`)

Pipeline (`bookshelf_ml.BookshelfExtractor`):

1. **Spine segmentation** (`segmentation.py`): finds shelf rows from long horizontal edges, then
   spine boundaries from long vertical edges. A morphological opening with a tall kernel removes
   letter strokes, and a column projection gives one peak per boundary.
2. **OCR** (`ocr.py`): EasyOCR (CRAFT detector + CRNN recogniser) on each spine, trying both 90°
   rotations because spine text runs top-to-bottom or bottom-to-top. Tesseract is an optional,
   lighter backend.
3. **Parsing** (`parsing.py`): splits the text into title, author and publisher using font size,
   name patterns and a list of known publishers.
4. **Catalogue match** (`lookup.py`): fuzzy-matches the OCR tokens against Open Library. This fixes
   OCR typos and adds the canonical author, first publication year and cover. ISBN and publisher
   are deliberately *not* taken from the match, because they belong to an arbitrary edition.

Try it standalone:

```bash
backend/.venv/bin/python ml/tests/synthetic.py /tmp/shelf.jpg       # render a test shelf
backend/.venv/bin/python -m bookshelf_ml /tmp/shelf.jpg --debug /tmp/boxes.jpg
```

To plug in a trained spine detector (e.g. a YOLO model), implement the `Segmenter` protocol
(`segment(image) -> list[Spine]`) and pass it as `BookshelfExtractor(segmenter=...)`.

## Offer scraper (`backend/scraper/`)

| Source | How | Notes |
|--------|-----|-------|
| `zvab` | schema.org JSON-LD in search results | German second-hand market, EUR |
| `abebooks` | same platform as ZVAB | USD |
| `googlebooks` | Google Books API `saleInfo` | e-books only. Only queried when `GOOGLE_BOOKS_API_KEY` is set; the anonymous quota is shared and usually exhausted. |
| `kleinanzeigen_wanted` | Kleinanzeigen.de "Gesuche" (wanted ads) | **buy requests**: people looking for the book, with location, date and the price they offer (often "VB" = negotiable). Rare except for popular titles. |

Every listing has a `kind`: `sale` (someone sells the book) or `wanted` (someone wants to buy it).
Buy-back services (momox, rebuy, ZOXS) aren't included: momox blocks automated clients, rebuy's
robots.txt disallows its sell-search, and ZOXS only exposes prices through an internal API.

Results are filtered for relevance (title must match; study guides such as *Lektürehilfe* and
*Interpretation* are dropped) and sorted by price. A failing shop never breaks the others; its error
is returned and shown in the UI. If an ISBN search finds nothing, the search falls back to
title/author.

Add a shop by subclassing `JsonLdSource` (most shops embed schema.org data) or `OfferSource`, then
registering it in `scraper/sources/__init__.py`. Please respect each site's terms of use and rate
limits. Booklooker.de, for example, blocks automated access and is therefore not included.

## API

All endpoints except register/login need `Authorization: Token <token>`.

| Method | Path | |
|--------|------|-|
| POST | `/api/auth/register/`, `/api/auth/login/` | → `{token, user}` |
| POST | `/api/auth/logout/` · GET `/api/auth/me/` | |
| GET/POST | `/api/books/` | `?status=saved\|discovered&source=&scan=&search=` |
| GET/PATCH/DELETE | `/api/books/{id}/` | |
| POST | `/api/books/bulk-save/` | `{ids: [...]}` → mark as saved |
| GET | `/api/books/{id}/offers/` | |
| POST | `/api/books/{id}/search-offers/` | run the scraper now, optional `{sources: [...]}` |
| POST | `/api/scans/` | multipart `image` → `202`, scan queued as `pending`; books are added in the background (books already in the library are skipped) |
| GET | `/api/scans/` | `?ids=1,2` (polling) `?active=1` `?limit=` |
| POST | `/api/scans/{id}/retry/` | queue a failed scan again |
| GET | `/api/offers/` (`?kind=sale\|wanted&site=&book=`), `/api/offers/sites/` | |

## Tests

```bash
cd backend && .venv/bin/python manage.py test          # API, auth, scraper (offline, mocked)
cd .. && backend/.venv/bin/python -m unittest discover -s ml/tests   # segmentation, parsing, scoring
```

## Production notes

- Run `SCAN_WORKER=external` together with `manage.py scan_worker`. Offer searches still run inside their request, so moving them to the worker too would be the next step.
- Set `DJANGO_DEBUG=false`, a real `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, and serve `/media` through the web server.
- `ng build` and serve `frontend/dist/frontend/browser` behind the same domain as `/api`.
