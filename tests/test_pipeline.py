from pathlib import Path

from reporting.pipeline import run_local
from reporting.storage.sqlite import Database


def test_run_local_fixtures(tmp_path: Path):
    db_path = tmp_path / "t.db"
    result = run_local(db_path=db_path)
    assert result["stocks"] >= 1
    assert result["digest"] >= 1
    assert result["tracking"] >= 1
    assert Path(result["brief"]).is_file()

    db = Database(db_path)
    wl = db.list_watchlist()
    assert wl
    code = wl[0]["full_code"]
    feeds = db.list_feeds(code)
    assert any((f.get("channel") or f["payload"].get("channel")) == "digest" for f in feeds)
    assert any((f.get("channel") or f["payload"].get("channel")) == "tracking" for f in feeds)
    tech = db.get_technical_state(code)
    assert tech and tech["payload"]["bar_count"] > 50
