"""Cardex backend — serves flashcards.html and persists decks to per-folder JSON files."""

import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).parent.resolve()
LIBRARIES_DIR = BASE_DIR / "card-libraries"

DEFAULT_DECKS = {
    "spanish-vocab": "Spanish Vocabulary",
    "medical-terminology": "Medical Terminology",
}

SLUG_INVALID = re.compile(r"[^a-z0-9]+")

app = Flask(__name__)


def slugify(name: str) -> str:
    s = SLUG_INVALID.sub("-", name.lower()).strip("-")
    return s or "deck"


def _validate_slug(slug: str) -> Path:
    if not slug or "/" in slug or "\\" in slug or slug.startswith(".") or ".." in slug:
        abort(400, "invalid slug")
    p = (LIBRARIES_DIR / slug).resolve()
    try:
        p.relative_to(LIBRARIES_DIR)
    except ValueError:
        abort(400, "invalid slug")
    return p


def deck_dir(slug: str) -> Path:
    return _validate_slug(slug)


def cards_json_path(slug: str) -> Path:
    return deck_dir(slug) / "cards.json"


def now_ms() -> int:
    return int(time.time() * 1000)


def empty_deck(name: str) -> dict:
    return {
        "name": name,
        "created": now_ms(),
        "stats": {"correct": 0, "wrong": 0},
        "cards": [],
    }


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cards-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise


def read_deck(slug: str):
    p = cards_json_path(slug)
    if not p.exists():
        return None
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("name", slug)
    data.setdefault("created", now_ms())
    stats = data.setdefault("stats", {"correct": 0, "wrong": 0})
    stats.setdefault("correct", 0)
    stats.setdefault("wrong", 0)
    data.setdefault("cards", [])
    return data


def ensure_libraries() -> None:
    LIBRARIES_DIR.mkdir(parents=True, exist_ok=True)
    for slug, display in DEFAULT_DECKS.items():
        d = LIBRARIES_DIR / slug
        d.mkdir(parents=True, exist_ok=True)
        cj = d / "cards.json"
        if not cj.exists():
            atomic_write_json(cj, empty_deck(display))
    for p in LIBRARIES_DIR.iterdir():
        if not p.is_dir():
            continue
        cj = p / "cards.json"
        if not cj.exists():
            display = p.name.replace("-", " ").replace("_", " ").title()
            atomic_write_json(cj, empty_deck(display))


def list_deck_slugs():
    if not LIBRARIES_DIR.exists():
        return []
    return sorted(p.name for p in LIBRARIES_DIR.iterdir() if p.is_dir())


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "flashcards.html")


@app.get("/api/decks")
def api_list_decks():
    ensure_libraries()
    decks = []
    for slug in list_deck_slugs():
        data = read_deck(slug)
        if data is None:
            continue
        data["id"] = slug
        decks.append(data)
    return jsonify(decks)


@app.post("/api/decks")
def api_create_deck():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 400

    base = slugify(name)
    slug = base
    i = 2
    while (LIBRARIES_DIR / slug).exists():
        slug = f"{base}-{i}"
        i += 1

    folder = LIBRARIES_DIR / slug
    folder.mkdir(parents=True, exist_ok=True)
    deck = empty_deck(name)
    atomic_write_json(folder / "cards.json", deck)
    deck["id"] = slug
    return jsonify(deck), 201


@app.delete("/api/decks/<slug>")
def api_delete_deck(slug):
    p = deck_dir(slug)
    if not p.exists():
        return jsonify({"error": "not found"}), 404
    shutil.rmtree(p)
    return jsonify({"ok": True})


@app.post("/api/decks/<slug>/cards")
def api_add_card(slug):
    body = request.get_json(silent=True) or {}
    front = (body.get("front") or "").strip()
    back = (body.get("back") or "").strip()
    if not front or not back:
        return jsonify({"error": "front and back are required"}), 400
    data = read_deck(slug)
    if data is None:
        return jsonify({"error": "deck not found"}), 404
    data["cards"].append({"front": front, "back": back, "created": now_ms()})
    atomic_write_json(cards_json_path(slug), data)
    data["id"] = slug
    return jsonify(data), 201


@app.delete("/api/decks/<slug>/cards/<int:index>")
def api_delete_card(slug, index):
    data = read_deck(slug)
    if data is None:
        return jsonify({"error": "deck not found"}), 404
    if index < 0 or index >= len(data["cards"]):
        return jsonify({"error": "index out of range"}), 400
    data["cards"].pop(index)
    atomic_write_json(cards_json_path(slug), data)
    data["id"] = slug
    return jsonify(data)


@app.post("/api/decks/<slug>/stats")
def api_update_stats(slug):
    body = request.get_json(silent=True) or {}
    try:
        correct = int(body.get("correct", 0) or 0)
        wrong = int(body.get("wrong", 0) or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "correct/wrong must be integers"}), 400
    data = read_deck(slug)
    if data is None:
        return jsonify({"error": "deck not found"}), 404
    data["stats"]["correct"] += correct
    data["stats"]["wrong"] += wrong
    atomic_write_json(cards_json_path(slug), data)
    data["id"] = slug
    return jsonify(data)


if __name__ == "__main__":
    ensure_libraries()
    app.run(host="127.0.0.1", port=5000, debug=True)
