"""Muziek-dashboard: toont live wat ik op Spotify beluister.

De webpagina (templates/index.html + static/app.js) vraagt elke paar seconden
gegevens op bij deze app via /api/now en /api/stats. Deze app haalt ze op bij Spotify.
"""

import json
import os
import secrets
import time
from collections import Counter
from datetime import datetime
from urllib.parse import urlencode

import requests
from flask import Flask, jsonify, redirect, render_template, request, session

# ---------------------------------------------------------------- instellingen

CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://127.0.0.1:8000")
TOKEN_FILE = os.environ.get("TOKEN_FILE", "spotify-token.json")

REDIRECT_URI = PUBLIC_URL + "/callback"
SCOPES = (
    "user-read-recently-played user-top-read "
    "user-read-currently-playing user-read-playback-state"
)
PERIODS = ["short_term", "medium_term", "long_term"]  # 4 weken, 6 maanden, altijd

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


class NotConnected(Exception):
    """Er is nog geen Spotify-account gekoppeld."""


# ---------------------------------------------------------------- token

def load_token():
    """Lees het opgeslagen token, of None als er nog geen is."""
    if not os.path.exists(TOKEN_FILE):
        return None
    with open(TOKEN_FILE) as f:
        return json.load(f)


def save_token(token):
    token["expires_at"] = time.time() + token["expires_in"]
    with open(TOKEN_FILE, "w") as f:
        json.dump(token, f)


def ask_spotify_for_token(data):
    """Vraag een token aan bij Spotify (bij het inloggen of om het te vernieuwen)."""
    response = requests.post(
        "https://accounts.spotify.com/api/token",
        data=data,
        auth=(CLIENT_ID, CLIENT_SECRET),
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def access_token():
    """Geef een geldig access token, en vernieuw het als het (bijna) verlopen is."""
    token = load_token()
    if token is None:
        raise NotConnected()
    if time.time() > token["expires_at"] - 60:
        new = ask_spotify_for_token(
            {"grant_type": "refresh_token", "refresh_token": token["refresh_token"]}
        )
        # Spotify stuurt niet altijd een nieuw refresh token mee.
        new.setdefault("refresh_token", token["refresh_token"])
        save_token(new)
        token = new
    return token["access_token"]


# ---------------------------------------------------------------- Spotify API

cache = {}  # adres -> (tijdstip, antwoord)


def spotify_get(path, max_age):
    """Haal gegevens op bij Spotify. Een antwoord wordt `max_age` seconden hergebruikt,
    zodat we niet te veel aanvragen doen, ook niet als veel mensen tegelijk kijken."""
    if path in cache and time.time() - cache[path][0] < max_age:
        return cache[path][1]

    response = requests.get(
        "https://api.spotify.com/v1" + path,
        headers={"Authorization": "Bearer " + access_token()},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json() if response.status_code == 200 else None  # 204 = niets aan het spelen
    cache[path] = (time.time(), data)
    return data


def pick_image(images):
    """Spotify geeft afbeeldingen van groot naar klein. We nemen een middelgrote."""
    if not images:
        return ""
    return images[1]["url"] if len(images) > 1 else images[0]["url"]


def simple_track(track):
    """Haal uit een (groot) track-object van Spotify alleen wat we tonen."""
    return {
        "id": track["id"],
        "name": track["name"],
        "artists": ", ".join(artist["name"] for artist in track["artists"]),
        "album": track["album"]["name"],
        "image": pick_image(track["album"]["images"]),
        "duration_ms": track["duration_ms"],
    }


# ---------------------------------------------------------------- berekeningen

def plays_per_hour(played_at_list):
    """Tel hoeveel nummers er per uur van de dag (0 tot 23) gespeeld zijn."""
    hours = [0] * 24
    for played_at in played_at_list:
        moment = datetime.fromisoformat(played_at.replace("Z", "+00:00")).astimezone()
        hours[moment.hour] += 1
    return hours


def count_artists(tracks):
    """Tel hoe vaak elke artiest voorkomt, bijvoorbeeld {"Stromae": 4, "Angèle": 2}."""
    artists = Counter()
    for track in tracks:
        for artist in track["artists"].split(", "):
            artists[artist] += 1
    return artists


def totals(tracks):
    total_ms = sum(track["duration_ms"] for track in tracks)
    return {
        "tracks": len(tracks),
        "minutes": round(total_ms / 60000),
        "artists": len(count_artists(tracks)),
        "avg": round(total_ms / len(tracks) / 1000) if tracks else 0,  # in seconden
    }


def insights(recent, favourite_now, favourite_ever):
    """Een paar opvallende feiten, als gewone zinnen."""
    lines = []
    if recent:
        name, count = count_artists(recent).most_common(1)[0]
        lines.append(f"{name} kwam {count} keer voorbij in je laatste {len(recent)} nummers.")
    if favourite_now and favourite_ever:
        if favourite_now == favourite_ever:
            lines.append(f"{favourite_now} is al heel lang je nummer één.")
        else:
            lines.append(
                f"Je all-time favoriet is {favourite_ever}, "
                f"maar de laatste weken luister je vooral {favourite_now}."
            )
    return lines


# ---------------------------------------------------------------- pagina's

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/now")
def now_playing():
    """Wat speelt er nu? Wordt elke 3 seconden opgevraagd door de pagina."""
    player = spotify_get("/me/player", max_age=2)
    if not player or player.get("currently_playing_type") != "track" or not player.get("item"):
        return jsonify(track=None)

    track = simple_track(player["item"])
    track["image"] = player["item"]["album"]["images"][0]["url"]  # grote hoes voor de speler
    track["is_playing"] = player["is_playing"]
    track["progress_ms"] = player.get("progress_ms") or 0
    track["device"] = (player.get("device") or {}).get("name", "")
    track["shuffle"] = player.get("shuffle_state", False)

    # Wat komt er hierna? Dat is een extraatje: lukt het niet, dan tonen we het niet.
    try:
        queue = spotify_get("/me/player/queue", max_age=10)
        upcoming = [t for t in queue["queue"] if t.get("type") == "track" and t["id"] != track["id"]]
        track["next"] = [simple_track(t) for t in upcoming[:1]]
    except requests.RequestException:
        track["next"] = []
    return jsonify(track=track)


@app.route("/api/stats")
def stats():
    """Alle statistieken. Wordt elke 30 seconden opgevraagd door de pagina."""
    me = spotify_get("/me", max_age=600)
    recent_items = spotify_get("/me/player/recently-played?limit=50", max_age=25)["items"]
    recent = [simple_track(item["track"]) | {"played_at": item["played_at"]} for item in recent_items]

    tops = {}
    for period in PERIODS:
        artists = spotify_get(f"/me/top/artists?time_range={period}&limit=10", max_age=600)
        tracks = spotify_get(f"/me/top/tracks?time_range={period}&limit=50", max_age=600)
        tops[period] = {
            "artists": [
                {"name": a["name"], "image": pick_image(a["images"])} for a in artists["items"]
            ],
            "tracks": [simple_track(t) for t in tracks["items"]],
        }

    # Vergeten favorieten: all-time toppers die niet bij je recente nummers staan.
    recent_ids = {track["id"] for track in recent}
    forgotten = [t for t in tops["long_term"]["tracks"] if t["id"] not in recent_ids]

    # Nieuw ontdekt: recent gehoorde artiesten die in geen enkele toplijst staan.
    known = {a["name"] for period in PERIODS for a in tops[period]["artists"]}
    discoveries = [
        {"name": name, "count": count}
        for name, count in count_artists(recent).most_common()
        if name not in known
    ]

    for period in PERIODS:
        tops[period]["tracks"] = tops[period]["tracks"][:10]

    favourite_now = tops["short_term"]["artists"][0]["name"] if tops["short_term"]["artists"] else None
    favourite_ever = tops["long_term"]["artists"][0]["name"] if tops["long_term"]["artists"] else None

    return jsonify(
        user=me.get("display_name") or me["id"],
        recent=recent[:10],
        totals=totals(recent),
        hours=plays_per_hour([item["played_at"] for item in recent_items]),
        tops=tops,
        forgotten=forgotten[:4],
        discoveries=discoveries[:8],
        insights=insights(recent, favourite_now, favourite_ever),
        updated=datetime.now().strftime("%H:%M"),
    )


@app.route("/login")
def login():
    # `state` is een willekeurige code: zo weten we zeker dat de terugkeer van ons komt.
    session["state"] = secrets.token_urlsafe(16)
    query = urlencode(
        {
            "client_id": CLIENT_ID,
            "response_type": "code",
            "redirect_uri": REDIRECT_URI,
            "scope": SCOPES,
            "state": session["state"],
        }
    )
    return redirect("https://accounts.spotify.com/authorize?" + query)


@app.route("/callback")
def callback():
    if request.args.get("state") != session.get("state"):
        return "Ongeldige login, probeer opnieuw.", 400
    if "error" in request.args:
        return "Login geweigerd: " + request.args["error"], 400

    token = ask_spotify_for_token(
        {
            "grant_type": "authorization_code",
            "code": request.args["code"],
            "redirect_uri": REDIRECT_URI,
        }
    )
    save_token(token)
    cache.clear()
    return redirect("/")


@app.route("/healthz")
def healthz():
    return "ok"


# ---------------------------------------------------------------- foutmeldingen

@app.errorhandler(NotConnected)
def not_connected(error):
    # De pagina toont dan de knop "Koppel Spotify".
    return jsonify(login=True), 401


@app.errorhandler(requests.RequestException)
def spotify_error(error):
    # De pagina toont dan een melding, en probeert het later opnieuw.
    return jsonify(error=str(error)), 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=True)
