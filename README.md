# Cardex

A study companion that persists decks as JSON files under `card-libraries/`, served by a small Flask backend.

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Then open <http://localhost:5000>.

## Storage layout

Each subfolder under `card-libraries/` is a deck. The folder name is the deck's slug; the human-readable name lives inside `cards.json`:

```
card-libraries/
├── spanish-vocab/
│   └── cards.json
└── medical-terminology/
    └── cards.json
```

`cards.json` schema:

```json
{
  "name": "Spanish Vocabulary",
  "created": 1717200000000,
  "stats": { "correct": 0, "wrong": 0 },
  "cards": [
    { "front": "la biblioteca", "back": "the library", "created": 1717200001000 }
  ]
}
```

Writes are atomic (temp file + `os.replace`). On first run, `spanish-vocab` and `medical-terminology` are seeded if their `cards.json` files don't yet exist; any other folder without a `cards.json` gets one auto-created.

## API

| Method | Path | Body | Notes |
|---|---|---|---|
| GET    | `/api/decks` | — | List all decks with full contents |
| POST   | `/api/decks` | `{"name": "..."}` | Slug derived from name; collisions get `-2`, `-3`… |
| DELETE | `/api/decks/<slug>` | — | Removes folder and contents |
| POST   | `/api/decks/<slug>/cards` | `{"front": "...", "back": "..."}` | Appends a card |
| DELETE | `/api/decks/<slug>/cards/<index>` | — | Removes card at index |
| POST   | `/api/decks/<slug>/stats` | `{"correct": 1}` or `{"wrong": 1}` | Increments counters |
