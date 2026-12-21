import pytest


def test_seal_round_trip_and_wrong_key():
    pytest.importorskip("cryptography")
    from newsinshorts.connect import seal, unseal
    blob = seal("1//refresh", "GOCSPX-a")
    assert unseal(blob, "GOCSPX-a") == "1//refresh"
    with pytest.raises(Exception):
        unseal(blob, "GOCSPX-b")


def test_login_uses_sealed_file(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    from newsinshorts.connect import seal, client_id
    from newsinshorts import mirror
    f = tmp_path / "s.enc"
    f.write_bytes(seal("1//tok", "sec"))
    for k in ("YOUTUBE_OAUTH", "YT_CLIENT_ID", "YT_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("YT_CLIENT_SECRET", "sec")
    monkeypatch.setenv("YT_LOGIN_FILE", str(f))
    info = mirror.login()
    assert info["refresh_token"] == "1//tok" and info["client_id"] == client_id() and info["scopes"]
