import json
import math

import pytest

from nux_mg50_mcp.midi import pedal_tools, tone

np = pytest.importorskip("numpy")  # the "levels" extra
pytest.importorskip("scipy")

RATE = 48000
BANDS = ("100", "220", "500", "1.2k", "2.6k", "6.4k")


def _write_wav(path, samples, rate=RATE):
    from scipy.io import wavfile

    data = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    wavfile.write(str(path), rate, data)


def _tone(low, high, seconds=3.0):
    t = np.arange(int(seconds * RATE)) / RATE
    return 0.2 * np.sin(2 * math.pi * low * t) + 0.1 * np.sin(2 * math.pi * high * t)


def _scene(eq_on=1, bands=(50, 50, 50, 50, 50, 50), name="EQ PRESET"):
    data = bytearray(343)
    data[0:10] = bytes([eq_on, 6, 0, *bands, 50])  # EQ in position 0: 6-Band EQ
    data[318 : 318 + len(name)] = name.encode()
    return bytes(data)


def _write_backup(backups, slot="90A", scenes=None, name="EQ PRESET", stamp="20261214-100000"):
    scenes = scenes or {n: _scene(name=name) for n in (1, 2, 3)}
    payload = {
        "kind": "full",
        "complete": True,
        "slots": {
            slot: {
                "name": name,
                "scene_bytes": {str(n): bytes(s).hex() for n, s in scenes.items()},
            }
        },
    }
    path = backups / f"full_01A-99C_{stamp}_01.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@pytest.fixture
def env(tmp_path, monkeypatch):
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setenv("NUX_BACKUP_DIR", str(backups))
    return tmp_path, backups


def test_profile_measures_band_balance_relative_to_its_own_mean():
    out = tone.profile(_tone(110, 6000), RATE)
    bands = out["bands_db"]
    assert set(bands) == set(BANDS)
    assert bands["100"] > bands["500"] + 10
    assert bands["6.4k"] > bands["500"] + 5
    assert sum(bands.values()) == pytest.approx(0, abs=0.6)
    assert isinstance(out["dynamics_db"], float)
    # halving the amplitude only shifts the mean: the band balance does not change
    quieter = tone.profile(_tone(110, 6000) * 0.5, RATE)
    assert quieter["bands_db"] == bands


def test_profile_rejects_silence_and_short_audio(tmp_path):
    with pytest.raises(ValueError, match="silent"):
        tone.profile(np.zeros(RATE * 2), RATE)
    short = tmp_path / "short.wav"
    _write_wav(short, _tone(110, 6000, seconds=1.0))
    with pytest.raises(ValueError, match="at least 2 seconds"):
        tone.load_audio(short)
    long = tmp_path / "long.wav"
    _write_wav(long, _tone(110, 6000, seconds=5.0))
    audio, rate = tone.load_audio(long, start=1.0, seconds=2.0)
    assert rate == RATE and len(audio) == 2 * RATE
    assert np.max(np.abs(audio)) == pytest.approx(0.3, abs=0.02)


def test_compare_profiles_proposes_bounded_eq_moves():
    reference = {
        "bands_db": {"100": 6.0, "220": 0.0, "500": 0.0, "1.2k": 0.0, "2.6k": 0.0, "6.4k": -6.0},
        "dynamics_db": 3.0,
    }
    preset = {"bands_db": dict.fromkeys(BANDS, 0.0), "dynamics_db": 6.0}
    eq = (
        "6-Band EQ",
        {"100": 50, "220": 50, "500": 50, "1.2k": 50, "2.6k": 50, "6.4k": 50, "level": 50,
         "_on": 1},
    )  # fmt: skip
    out = tone.compare_profiles(reference, preset, eq)
    assert out["difference_db"]["100"] == 6.0
    assert out["difference_db"]["6.4k"] == -6.0
    assert out["dynamics_difference_db"] == 3.0
    assert any("subir graves" in a for a in out["advice"])
    assert any("bajar agudos" in a for a in out["advice"])
    assert any("comprimida" in a for a in out["advice"])
    changes = {c["param"]: c for c in out["eq_changes"]}
    assert set(changes) == {"100", "6.4k"}
    assert changes["100"]["value"] == 70 and changes["100"]["from"] == 50
    assert changes["6.4k"]["value"] == 30  # capped at MAX_EQ_STEP = 20


def test_compare_profiles_handles_close_match_and_missing_eq():
    reference = {"bands_db": dict.fromkeys(BANDS, 0.0), "dynamics_db": 5.0}
    close = {"bands_db": dict.fromkeys(BANDS, 1.0), "dynamics_db": 5.0}
    out = tone.compare_profiles(reference, close, None)
    assert out["eq_changes"] == []
    assert any("ya se parece" in a for a in out["advice"])
    assert not any("no tiene 6-Band EQ" in a for a in out["advice"])

    far = {"bands_db": {**dict.fromkeys(BANDS, 0.0), "1.2k": -5.0}, "dynamics_db": 1.0}
    out = tone.compare_profiles(reference, far, None)
    assert out["eq_changes"] == []
    assert any("no tiene 6-Band EQ" in a for a in out["advice"])
    assert any("más dinámica" in a for a in out["advice"])


def test_eq_block_reads_6_band_eq_and_its_on_state():
    model, params = tone._eq_block(_scene())
    assert model == "6-Band EQ"
    assert params["100"] == 50 and params["_on"] == 1
    assert tone._eq_block(_scene(eq_on=0, bands=(10, 20, 30, 40, 50, 60)))[1]["_on"] == 0
    assert tone._eq_block(bytes(343)) is None  # no EQ in the chain


def test_compare_tone_with_recorded_file_proposes_eq(env):
    tmp, backups = env
    _write_backup(backups)
    ref, rec = tmp / "ref.wav", tmp / "rec.wav"
    _write_wav(ref, _tone(110, 6000))
    _write_wav(rec, _tone(500, 2400))
    out = tone.compare_tone(str(ref), slot="90A", recorded_file=str(rec))
    assert out["slot"] == "90A" and out["name"] == "EQ PRESET" and out["scene"] == 1
    assert out["saved"] is False
    assert out["preset_audio"] == str(rec)
    assert out["reference"] == str(ref)
    assert set(out["difference_db"]) == set(BANDS)
    assert out["eq_changes"], "the two synthetic tones differ in several bands"
    assert out["proposal"]["slot"] == "90A"
    assert out["proposal"]["expect_name"] == "EQ PRESET"
    assert all(c["block"] == "EQ" and c["scenes"] == [1] for c in out["proposal"]["changes"])
    assert "nux_pedal_live_param" in out["note"]


def test_compare_tone_notes_a_switched_off_eq(env):
    tmp, backups = env
    _write_backup(backups, scenes={n: _scene(eq_on=0) for n in (1, 2, 3)})
    ref, rec = tmp / "ref.wav", tmp / "rec.wav"
    _write_wav(ref, _tone(110, 6000))
    _write_wav(rec, _tone(500, 2400))
    out = tone.compare_tone(str(ref), slot="90A", recorded_file=str(rec))
    assert any("apagado" in a for a in out["advice"])


def test_compare_tone_reamp_selects_scene_and_reloads(env, monkeypatch):
    tmp, backups = env
    _write_backup(backups, scenes={n: _scene(bands=(10, 20, 30, 40, 50, 60)) for n in (1, 2, 3)})
    ref = tmp / "ref.wav"
    _write_wav(ref, _tone(110, 6000))
    called = []

    def select(slot, _rtmidi_module=None):
        called.append(slot)

    def set_scene(scene, _rtmidi_module=None):
        called.append(("scene", scene))

    monkeypatch.setattr(pedal_tools, "select_preset", select)
    monkeypatch.setattr(pedal_tools, "live_set_scene", set_scene)
    monkeypatch.setattr(
        tone, "_stored_scenes", lambda index, live, _rtmidi_module=None: {
            n: _scene() for n in (1, 2, 3)
        }
    )  # fmt: skip

    def play(di):
        return np.stack([di, di], axis=1) * 0.5

    out = tone.compare_tone(str(ref), slot="90A", scene=2, _play=play, _rtmidi_module=None)
    assert called == ["90A", ("scene", 2), "90A"]  # reloaded at the end
    assert out["preset_audio"] == "REAMP 90A escena 2"
    assert out["slot"] == "90A" and out["scene"] == 2 and out["saved"] is False
    assert out["eq_changes"]  # the saved scene has an enabled 6-Band EQ


def test_compare_tone_reamp_fails_closed_when_the_pedal_is_silent(env, monkeypatch):
    tmp, backups = env
    _write_backup(backups)
    ref = tmp / "ref.wav"
    _write_wav(ref, _tone(110, 6000))
    called = []
    monkeypatch.setattr(
        pedal_tools, "select_preset", lambda slot, _rtmidi_module=None: called.append(slot)
    )
    monkeypatch.setattr(pedal_tools, "live_set_scene", lambda scene, _rtmidi_module=None: None)
    monkeypatch.setattr(
        tone, "_stored_scenes", lambda index, live, _rtmidi_module=None: {
            n: _scene() for n in (1, 2, 3)
        }
    )  # fmt: skip
    with pytest.raises(RuntimeError, match="REAMP"):
        tone.compare_tone(str(ref), slot="90A", _play=lambda di: np.zeros((len(di), 2)))
    assert called == ["90A", "90A"]


def test_compare_tone_validates_its_arguments(env):
    tmp, _ = env
    ref = tmp / "ref.wav"
    _write_wav(ref, _tone(110, 6000))
    with pytest.raises(ValueError, match="scene"):
        tone.compare_tone(str(ref), slot="90A", scene=4)
    with pytest.raises(ValueError, match="slot"):
        tone.compare_tone(str(ref))
    with pytest.raises(ValueError, match="WAV"):
        tone.compare_tone(str(tmp / "missing.wav"), slot="90A", recorded_file=str(ref))


def _clip(folder, slot, name, scene, samples):
    folder.mkdir(parents=True, exist_ok=True)
    file_name = f"{slot}_S{scene}_{name.replace(' ', '_')}.wav"
    _write_wav(folder / file_name, samples)
    return {
        "slot": slot,
        "name": name,
        "scene": scene,
        "file": file_name,
        "lufs": -20.0,
        "di": "riff sintetico",
    }


def _write_index(folder, clips):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "audicion.json").write_text(
        json.dumps({"di": "riff sintetico", "clips": clips}), encoding="utf-8"
    )


def test_rank_tone_orders_audition_clips_by_closeness(tmp_path):
    folder = tmp_path / "audicion"
    ref = tmp_path / "ref.wav"
    _write_wav(ref, _tone(110, 6000))
    clips = {
        "96A S1": _clip(folder, "96A", "LEJOS", 1, _tone(500, 2400)),
        "95B S1": _clip(folder, "95B", "CERCA", 1, _tone(112, 5800)),
        "95B S2": _clip(folder, "95B", "CERCA", 2, _tone(120, 5600)),
        "97C S1": {
            "slot": "97C",
            "name": "FALTA",
            "scene": 1,
            "file": "no_existe.wav",
            "lufs": -20.0,
            "di": "riff sintetico",
        },
    }
    _write_index(folder, clips)
    out = tone.rank_tone(str(ref), folder=str(folder))
    assert out["considered"] == 3 and out["saved"] is False
    ranked = out["matches"]
    assert {m["slot"] for m in ranked[:2]} == {"95B"} and ranked[2]["slot"] == "96A"
    assert [m["rank"] for m in ranked] == [1, 2, 3]
    assert ranked[0]["score_db"] <= ranked[1]["score_db"] < ranked[2]["score_db"]
    assert set(ranked[0]["difference_db"]) == set(BANDS)
    assert "97C S1" in " ".join(out["skipped"])
    only = tone.rank_tone(str(ref), slots=["96A"], top=1, folder=str(folder))
    assert [m["slot"] for m in only["matches"]] == ["96A"]
    by_scene = tone.rank_tone(str(ref), scenes=[2], folder=str(folder))
    assert [m["scene"] for m in by_scene["matches"]] == [2]
    none = tone.rank_tone(str(ref), scenes=[3], folder=str(folder))
    assert none["considered"] == 0 and none["matches"] == []
    with pytest.raises(ValueError, match="top"):
        tone.rank_tone(str(ref), top=0, folder=str(folder))
    with pytest.raises(ValueError, match="scenes"):
        tone.rank_tone(str(ref), scenes=[4], folder=str(folder))
    with pytest.raises(ValueError, match="slots"):
        tone.rank_tone(str(ref), slots=[], folder=str(folder))
    with pytest.raises(RuntimeError, match="no audition clips"):
        tone.rank_tone(str(ref), folder=str(tmp_path / "vacia"))


def test_cli_tone_rank_prints_json(tmp_path, capsys):
    from nux_mg50_mcp import cli

    folder = tmp_path / "audicion"
    ref = tmp_path / "ref.wav"
    _write_wav(ref, _tone(110, 6000))
    _write_index(folder, {"95B S1": _clip(folder, "95B", "CERCA", 1, _tone(112, 5800))})
    argv = ["tone-rank", str(ref), "--folder", str(folder), "--top", "1"]
    assert cli.main(argv) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["matches"][0]["slot"] == "95B" and data["saved"] is False


def test_cli_tone_compare_prints_json(env, capsys):
    from nux_mg50_mcp import cli

    tmp, backups = env
    _write_backup(backups)
    ref, rec = tmp / "ref.wav", tmp / "rec.wav"
    _write_wav(ref, _tone(110, 6000))
    _write_wav(rec, _tone(500, 2400))
    argv = ["tone-compare", str(ref), "--slot", "90A", "--recorded-file", str(rec)]
    assert cli.main(argv) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["slot"] == "90A" and data["saved"] is False
    assert "difference_db" in data


def test_load_audio_reads_unsigned_stereo_and_rejects_a_low_rate(tmp_path):
    from scipy.io import wavfile

    stereo = np.zeros((RATE * 2, 2), dtype=np.uint8)
    stereo[:, 0] = 128
    stereo[:, 1] = 255
    path = tmp_path / "u8.wav"
    wavfile.write(str(path), RATE, stereo)
    audio, rate = tone.load_audio(path)
    assert rate == RATE and audio.ndim == 1 and len(audio) == RATE * 2
    assert np.allclose(audio, (0.0 + (255 - 128) / 128.0) / 2, atol=1e-6)
    with pytest.raises(ValueError, match="too low"):
        tone.profile([0.25, -0.25] * RATE, 8000)


def test_rank_tone_skips_clips_that_are_not_valid_audio(tmp_path):
    folder = tmp_path / "audicion"
    ref = tmp_path / "ref.wav"
    _write_wav(ref, _tone(110, 6000))
    clips = {"95B S1": _clip(folder, "95B", "BIEN", 1, _tone(112, 5800))}
    (folder / "roto.wav").write_bytes(b"esto no es un wav")
    clips["96A S1"] = {"slot": "96A", "name": "ROTO", "scene": 1, "file": "roto.wav"}
    _write_wav(folder / "silencio.wav", np.zeros(RATE * 2))
    clips["97C S1"] = {"slot": "97C", "name": "MUDO", "scene": 1, "file": "silencio.wav"}
    _write_index(folder, clips)
    out = tone.rank_tone(str(ref), folder=str(folder))
    assert out["considered"] == 1 and [m["slot"] for m in out["matches"]] == ["95B"]
    skipped = " ".join(out["skipped"])
    assert "96A S1" in skipped and "97C S1" in skipped


def test_compare_tone_rejects_a_slot_missing_from_the_backups(env):
    _tmp, backups = env
    _write_backup(backups, slot="90A")
    with pytest.raises(ValueError, match="slot 96A is not in the full backups"):
        tone._stored_scenes(pedal_tools._index("96A"), False)
