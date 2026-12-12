import app


def track(name, artists, duration_ms=180000):
    return {"id": name, "name": name, "artists": artists, "duration_ms": duration_ms}


def test_count_artists():
    tracks = [track("a", "Stromae"), track("b", "Stromae, Angèle")]
    assert app.count_artists(tracks) == {"Stromae": 2, "Angèle": 1}


def test_totals():
    tracks = [track("a", "X", 120000), track("b", "Y", 240000)]
    assert app.totals(tracks) == {"tracks": 2, "minutes": 6, "artists": 2, "avg": 180}


def test_totals_without_tracks():
    assert app.totals([])["avg"] == 0


def test_plays_per_hour():
    hours = app.plays_per_hour(["2026-12-12T10:15:00.000Z", "2026-12-12T10:45:00Z"])
    assert len(hours) == 24
    assert sum(hours) == 2


def test_pick_image_takes_the_medium_size():
    images = [{"url": "groot"}, {"url": "middel"}, {"url": "klein"}]
    assert app.pick_image(images) == "middel"
    assert app.pick_image([{"url": "enige"}]) == "enige"
    assert app.pick_image([]) == ""


def test_insights():
    recent = [track("a", "Stromae"), track("b", "Stromae")]
    lines = app.insights(recent, favourite_now="Stromae", favourite_ever="Angèle")
    assert lines[0] == "Stromae kwam 2 keer voorbij in je laatste 2 nummers."
    assert "Angèle" in lines[1]


def test_healthz():
    assert app.app.test_client().get("/healthz").data == b"ok"


def test_api_asks_to_connect_when_no_token(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "TOKEN_FILE", str(tmp_path / "token.json"))
    response = app.app.test_client().get("/api/stats")
    assert response.status_code == 401
    assert response.get_json() == {"login": True}
