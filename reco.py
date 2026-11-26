#!/usr/bin/env python3
"""
reco.py — recommandations Last.fm -> fichier JSON au format Soundiiz.

Récupère les « stations » personnelles du lecteur web de Last.fm (par défaut
« recommended » et « neighbours » ; adresses publiques non documentées, sans clé d'API),
les mélange en alternant, écarte ce qui a déjà été proposé récemment, et écrit un JSON
que Soundiiz peut synchroniser vers Qobuz (Synchroniser -> source « URL de playlist »).

Aucune dépendance : bibliothèque standard de Python 3.9+.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

STATION_URL = "https://www.last.fm/player/station/user/{user}/{station}"
STATION_LABELS = {"recommended": "recommandations", "neighbours": "voisins", "mix": "mix", "library": "bibliothèque"}
USER_AGENT = "lastfm-reco-soundiiz/1.0 (script perso, une exécution par jour)"
RETRYABLE = {429, 500, 502, 503, 504}


# --------------------------------------------------------------------------- utils

class FetchError(Exception):
    pass


def die(msg: str, code: int = 1) -> None:
    print(f"Erreur : {msg}", file=sys.stderr)
    sys.exit(code)


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        die(f"{name} doit être un nombre entier (reçu : {value!r})", 2)


def norm(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s or text.casefold().strip()  # noms en alphabet non latin


def track_key(track: dict) -> str:
    artist = track["artists"][0] if track["artists"] else ""
    return f"{norm(artist)}|{norm(track['title'])}"


# --------------------------------------------------------------------------- Last.fm

def fetch_json(url: str, retries: int = 3):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(retries):
        last_try = attempt == retries - 1
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise FetchError(f"Last.fm répond 404 : pseudo introuvable, ou l'adresse a changé ({url})")
            if e.code in RETRYABLE and not last_try:
                time.sleep(5 * (attempt + 1))
                continue
            raise FetchError(f"Last.fm a répondu HTTP {e.code} ({url})")
        except (urllib.error.URLError, TimeoutError) as e:
            if not last_try:
                time.sleep(5 * (attempt + 1))
                continue
            raise FetchError(f"impossible de joindre Last.fm : {e}")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            raise FetchError(f"la réponse de Last.fm n'est pas du JSON : l'adresse a peut-être changé ({url}). Essaie --inspect.")
    return None  # inatteignable


def parse_tracks(data) -> list[dict]:
    """Extrait titre et artistes. Tolérant : l'adresse n'est pas documentée."""
    items = data.get("playlist") if isinstance(data, dict) else None
    if not isinstance(items, list):
        found = list(data)[:10] if isinstance(data, dict) else type(data).__name__
        raise FetchError(f"format inattendu : pas de liste « playlist » (trouvé : {found}). Lance « python3 reco.py --inspect ».")
    tracks = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = item.get("name") or item.get("_name") or item.get("title") or ""
        raw_artists = item.get("artists")
        if raw_artists is None:
            raw_artists = item.get("artist") or []
        if not isinstance(raw_artists, list):
            raw_artists = [raw_artists]
        artists = []
        for a in raw_artists:
            name = (a.get("name") or a.get("_name")) if isinstance(a, dict) else a
            if isinstance(name, str) and name.strip():
                artists.append(name.strip())
        if isinstance(title, str) and title.strip():
            tracks.append({"title": title.strip(), "artists": artists})
    return tracks


def fetch_station(user: str, station: str, fetches: int, source_file: Path | None, log) -> list[dict]:
    """Titres bruts d'une station. Chaque appel renvoie un lot d'environ 26 titres en partie
    aléatoire : « page » n'est pas une vraie pagination, mais rappeler l'adresse en donne d'autres."""
    if source_file:
        return parse_tracks(json.loads(source_file.read_text("utf-8")))
    base = STATION_URL.format(user=user, station=station)
    tracks: list[dict] = []
    for i in range(fetches):
        if i:
            time.sleep(2)  # on reste poli
        tracks += parse_tracks(fetch_json(base if i == 0 else f"{base}?page={i + 1}"))
    log(f"  {station} : {len(tracks)} titres reçus")
    return tracks


def merge(lists: list[list[dict]], n: int, recent: set[str], max_per_artist: int) -> list[dict]:
    """Mélange les stations en alternant un titre de chaque, sans doublon ni titre récent."""
    selected: list[dict] = []
    seen: set[str] = set()
    per_artist: dict[str, int] = {}
    for i in range(max((len(l) for l in lists), default=0)):
        for l in lists:
            if i >= len(l):
                continue
            t = l[i]
            key = track_key(t)
            artist = norm(t["artists"][0]) if t["artists"] else ""
            if key in seen or key in recent:
                continue
            if max_per_artist and artist and per_artist.get(artist, 0) >= max_per_artist:
                continue
            seen.add(key)
            per_artist[artist] = per_artist.get(artist, 0) + 1
            selected.append(t)
            if len(selected) >= n:
                return selected
    return selected


# --------------------------------------------------------------------------- état

def load_json(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError:
        print(f"Attention : {path} illisible, ignoré", file=sys.stderr)
        return default


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
    tmp.replace(path)


# --------------------------------------------------------------------------- main

def run(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Recommandations Last.fm -> JSON pour la synchro Soundiiz")
    ap.add_argument("--user", default=os.environ.get("LASTFM_USER", "").strip(), help="pseudo Last.fm (ou LASTFM_USER)")
    ap.add_argument("--dry-run", action="store_true", help="affiche la sélection sans rien écrire")
    ap.add_argument("--inspect", action="store_true", help="affiche la réponse brute de Last.fm (pour vérifier le format)")
    ap.add_argument("--input", type=Path, help="lit un JSON Last.fm enregistré au lieu d'appeler Last.fm")
    ap.add_argument("--station", default="recommended", help="station affichée par --inspect (défaut : recommended)")
    args = ap.parse_args(argv)

    if not args.user and not args.input:
        die("pseudo Last.fm manquant : --user ou variable LASTFM_USER", 2)

    stations = [x.strip() for x in (os.environ.get("RECO_STATIONS", "").strip() or "recommended,neighbours").split(",") if x.strip()]
    for st in stations:
        if not re.fullmatch(r"[a-z]+", st):
            die(f"RECO_STATIONS : nom de station invalide ({st!r})", 2)
    n = env_int("RECO_TRACKS", 200)              # 200 = limite par playlist de l'offre Free de Soundiiz
    cooldown = env_int("RECO_COOLDOWN_DAYS", 30)
    max_per_artist = env_int("RECO_MAX_PER_ARTIST", 0)  # 0 = pas de limite
    fetches = env_int("RECO_FETCHES", 1)         # appels par station
    min_tracks = env_int("RECO_MIN_TRACKS", 5)
    title = os.environ.get("RECO_PLAYLIST_TITLE", "").strip() or "Last.fm – Recommandations du jour"
    output = Path(os.environ.get("RECO_OUTPUT", "").strip() or "docs/reco.json")
    state_path = Path(os.environ.get("RECO_STATE", "").strip() or "state/history.json")
    log = lambda msg: print(msg, file=sys.stderr)

    if args.inspect:
        try:
            data = (json.loads(args.input.read_text("utf-8")) if args.input
                    else fetch_json(STATION_URL.format(user=args.user, station=args.station)))
        except FetchError as e:
            die(str(e))
        items = data.get("playlist") if isinstance(data, dict) else None
        print("Clés principales :", list(data) if isinstance(data, dict) else type(data).__name__)
        if isinstance(items, list):
            print(f"{len(items)} éléments dans « playlist ». Les deux premiers :")
            print(json.dumps(items[:2], ensure_ascii=False, indent=2))
        print(f"\n{len(parse_tracks(data)) if isinstance(items, list) else 0} titres exploitables")
        return 0

    today = date.today()
    history: dict[str, str] = load_json(state_path, {})
    cutoff = (today - timedelta(days=cooldown)).isoformat()
    recent = {k for k, d in history.items() if d >= cutoff}

    lists = []
    for st in stations:
        try:
            lists.append(fetch_station(args.user, st, fetches, args.input, log))
        except FetchError as e:
            # Une station en panne n'empêche pas l'autre ; le minimum ci-dessous protège du reste.
            log(f"Attention : station {st} ignorée : {e}")
    if not lists:
        die("aucune station n'a répondu : fichier non modifié")
    tracks = merge(lists, n, recent, max_per_artist)

    print(f"{len(tracks)} titres :")
    for i, t in enumerate(tracks, 1):
        print(f"{i:3}. {', '.join(t['artists']) or '?'} – {t['title']}")

    if len(tracks) < min_tracks:
        # On ne touche pas au fichier : Soundiiz garde la playlist de la veille au lieu de la vider.
        die(f"seulement {len(tracks)} titres (minimum {min_tracks}) : fichier non modifié")

    if args.dry_run:
        return 0

    payload = {
        "title": title,
        "description": (f"Last.fm ({' + '.join(STATION_LABELS.get(st, st) for st in stations)}) "
                        f"de {args.user or 'inconnu'}, mis à jour le {today:%d/%m/%Y}"),
        "tracklist": [{"title": t["title"], **({"artists": t["artists"]} if t["artists"] else {})} for t in tracks],
    }
    write_json(output, payload)

    for t in tracks:
        history[track_key(t)] = today.isoformat()
    oldest = (today - timedelta(days=max(cooldown * 2, 90))).isoformat()
    write_json(state_path, {k: d for k, d in sorted(history.items()) if d >= oldest})

    print(f"\nÉcrit : {output}")
    return 0


if __name__ == "__main__":
    sys.exit(run())
