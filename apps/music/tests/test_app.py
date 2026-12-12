import app


def test_mmss():
    assert app.mmss(215000) == "3:35"
    assert app.mmss(5000) == "0:05"


def test_total_minutes():
    tracks = [{"duration_ms": 120000}, {"duration_ms": 180000}]
    assert app.total_minutes(tracks) == 5


def test_plays_per_hour():
    hours = app.plays_per_hour(["2026-12-12T10:15:00.000Z", "2026-12-12T10:45:00Z"])
    assert sum(hours) == 2
    assert len(hours) == 24


def test_count_artists():
    tracks = [{"artists": "Stromae"}, {"artists": "Stromae, Angèle"}]
    assert app.count_artists(tracks) == {"Stromae": 2, "Angèle": 1}


def test_healthz():
    client = app.app.test_client()
    assert client.get("/healthz").data == b"ok"


def test_login_page_when_not_connected(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "TOKEN_FILE", str(tmp_path / "token.json"))
    response = app.app.test_client().get("/")
    assert b"Koppel Spotify" in response.data
