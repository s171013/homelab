"""Spotify-dashboard: toont live wat ik op Spotify beluister."""

import json
import os
import secrets
import time
from collections import Counter
from datetime import datetime
from urllib.parse import urlencode

import requests
from flask import Flask, redirect, render_template, request, session

# ---------------------------------------------------------------- instellingen

CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://127.0.0.1:8000")
TOKEN_FILE = os.environ.get("TOKEN_FILE", "spotify-token.json")

REDIRECT_URI = PUBLIC_URL + "/callback"
SCOPES = "user-read-recently-played user-top-read user-read-currently-playing"
PERIODS = {"short_term": "4 weken", "medium_term": "6 maanden", "long_term": "Altijd"}

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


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
        return None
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


def simple_track(track):
    """Haal uit een (groot) track-object van Spotify alleen wat we tonen."""
    images = track["album"]["images"]
    return {
        "id": track["id"],
        "name": track["name"],
        "artists": ", ".join(artist["name"] for artist in track["artists"]),
        "image": images[0]["url"] if images else "",
        "duration_ms": track["duration_ms"],
    }


# ---------------------------------------------------------------- berekeningen

def total_minutes(tracks):
    return round(sum(track["duration_ms"] for track in tracks) / 60000)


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


def mmss(ms):
    """Zet milliseconden om naar m:ss, bijvoorbeeld 215000 -> 3:35."""
    seconds = ms // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


app.jinja_env.filters["mmss"] = mmss


# ---------------------------------------------------------------- pagina's

@app.route("/")
def dashboard():
    if load_token() is None:
        return render_template("login.html")

    period = request.args.get("periode", "short_term")
    if period not in PERIODS:
        period = "short_term"

    playing = spotify_get("/me/player/currently-playing", max_age=5)
    now = None
    if playing and playing.get("currently_playing_type") == "track" and playing.get("item"):
        now = simple_track(playing["item"])
        now["is_playing"] = playing["is_playing"]
        now["progress_ms"] = playing.get("progress_ms") or 0

    recent_items = spotify_get("/me/player/recently-played?limit=50", max_age=30)["items"]
    recent = [simple_track(item["track"]) for item in recent_items]
    played_at = [item["played_at"] for item in recent_items]

    top_artists = spotify_get(f"/me/top/artists?time_range={period}&limit=10", max_age=600)
    top_tracks = spotify_get(f"/me/top/tracks?time_range={period}&limit=10", max_age=600)

    hours = plays_per_hour(played_at)
    artists = count_artists(recent)
    return render_template(
        "index.html",
        now=now,
        recent=recent[:10],
        track_count=len(recent),
        minutes=total_minutes(recent),
        artist_count=len(artists),
        top_recent=artists.most_common(5),
        hours=hours,
        max_hour=max(hours) or 1,
        top_artists=top_artists["items"],
        top_tracks=[simple_track(track) for track in top_tracks["items"]],
        period=period,
        periods=PERIODS,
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


@app.errorhandler(requests.RequestException)
def spotify_error(error):
    """Als Spotify niet antwoordt of een fout geeft, tonen we een nette melding."""
    return render_template("error.html", error=error), 502


@app.route("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=True)
