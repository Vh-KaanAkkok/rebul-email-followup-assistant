from src.db.connection import DBConnection, get_db, set_db


def test_get_db_uses_default_connection_class_attribute(monkeypatch):
    db = DBConnection("sqlite:///:memory:")
    monkeypatch.setattr(DBConnection, "_DEFAULT_DB", None)

    set_db(db)

    assert get_db() is db
