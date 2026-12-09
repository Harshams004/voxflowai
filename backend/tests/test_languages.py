from app import languages as L


def test_registry_is_honest_about_whisper_gaps():
    for code in ("or", "ks", "kok", "mai", "mni", "sat", "brx", "doi"):
        assert code in L.BY_CODE and L.BY_CODE[code].whisper is False
        assert not L.is_valid_mode(code)                       # cannot be selected for transcription
    assert {l.code for l in L.LANGUAGES if l.whisper} >= {"en", "hi", "kn", "ta", "te", "bn", "mr", "ml", "gu", "pa", "as", "ne", "ur", "sa", "sd"}
    assert L.is_valid_mode("auto") and L.is_valid_mode("hinglish") and not L.is_valid_mode("klingon")


def test_all_23_languages_listed():
    assert len([l for l in L.LANGUAGES if l.scheduled]) == 23


def test_tier_comes_from_measurement(monkeypatch):
    monkeypatch.setattr(L, "_capabilities", lambda m: {"kn": {"cer_plain": 0.9, "lid_ok": True}, "ta": {"cer_plain": 0.05, "lid_ok": True},
                                                       "mr": {"cer_plain": 0.4, "lid_ok": False}})
    assert L.tier_for(L.BY_CODE["kn"], "x")["tier"] == "poor"
    assert L.tier_for(L.BY_CODE["ta"], "x")["tier"] == "verified"
    assert L.tier_for(L.BY_CODE["mr"], "x")["tier"] == "limited"
    assert L.tier_for(L.BY_CODE["pa"], "x")["tier"] == "unvalidated"   # token exists, never measured
    assert L.tier_for(L.BY_CODE["or"], "x")["tier"] == "unsupported"


def test_languages_endpoint(client):
    r = client.get("/api/languages").json()
    assert len(r["languages"]) == 23 and r["modes"][0]["code"] == "auto"
    assert all(l["native_validated"] is False for l in r["languages"])
    odia = next(l for l in r["languages"] if l["code"] == "or")
    assert odia["selectable"] is False and odia["tier"] == "unsupported"


def test_ws_rejects_unsupported_language(client):
    import json
    with client.websocket_connect("/ws/transcribe") as ws:
        ws.send_text(json.dumps({"type": "start", "language": "or"}))   # Odia: no model
        assert ws.receive_json()["type"] == "error"


def test_measured_language_id_confusions_are_exposed(monkeypatch):
    monkeypatch.setattr(L, "_capabilities", lambda m: {"mr": {"cer_plain": 0.1, "lid_ok": False, "lid": "hi"}, "kn": {"cer_plain": 0.1, "lid_ok": True, "lid": "kn"}})
    d = {x["code"]: x for x in L.describe("auto", ["small"], "small")["languages"]}
    assert d["mr"]["auto_detect_confused_as"] == "hi" and d["kn"]["auto_detect_confused_as"] is None
