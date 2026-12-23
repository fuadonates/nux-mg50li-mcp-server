from nux_mg50_mcp.device_catalog import CATALOG, DEVICE_SURFACE, capabilities


def test_catalog_covers_all_ir_slots_and_known_global_controls():
    assert len(CATALOG["IR"]["slots"]) == 60
    assert CATALOG["IR"]["slots"][0] == "M1960+V30"
    assert CATALOG["IR"]["slots"][31] is None
    assert CATALOG["IR"]["slots"][48] == "G HBird"

    global_eq = CATALOG["settings"]["global_eq"]
    assert {"6.4k", "10k", "lpf", "lpf_enabled"} <= set(global_eq)
    console = CATALOG["settings"]["output_console"]
    assert {"usb_in_1/2", "usb_in_3/4", "phones_mute", "xlr_mute"} <= set(console)


def test_catalog_describes_non_numeric_model_controls():
    assert CATALOG["EFX"]["models"]["Touch Wah"]["up/down"] == ["up", "down"]
    assert CATALOG["AMP"]["models"]["Jazz Clean"]["bright"] == {"type": "boolean"}
    assert CATALOG["WAH"]["models"]["Horse Wah"]["range"]["max"] == 6
    assert capabilities("AMP")["capabilities"] == CATALOG["AMP"]
    assert capabilities("AMP2")["related"]["image_models"] == CATALOG["AMP_IMAGE"]
    assert capabilities("send return")["module"] == "S/R"
    assert capabilities()["device"] == DEVICE_SURFACE
    assert DEVICE_SURFACE["tempo_bpm"] == {"type": "number", "min": 40, "max": 240}


def test_catalog_matches_manual_output_modes_and_global_eq_keys():
    from nux_mg50_mcp.device_catalog import OUTPUT_MODE_ALIASES

    assert CATALOG["settings"]["output_mode"] == [
        "Studio Direct(Line/Phones)",
        "Combo 1x12 Return",
        "Combo 1x12 Input",
        "Combo 2x12 Return",
        "Combo 2x12 Input",
        "Stack 4x12 Return",
        "Stack 4x12 Input",
        "Bass Amp",
        "Bass Amp (No Tweeter)",
    ]
    assert OUTPUT_MODE_ALIASES == {"Studio Direct (Line/Phones)": "Studio Direct(Line/Phones)"}
    # Local NUX Audio driver/captures use "200"; the manual's screen prints 220 Hz.
    # The manual text says 10-band but its screen shows 7 bands + HPF + LPF + LEVEL.
    assert CATALOG["settings"]["global_eq"] == [
        "enabled",
        "hpf",
        "100",
        "200",
        "500",
        "1.2k",
        "2.6k",
        "6.4k",
        "10k",
        "level",
        "lpf",
        "lpf_enabled",
    ]


def test_catalog_sr_lists_both_channels_as_writable_models():
    from nux_mg50_mcp.midi.preset_builder import MODELS, control_range

    models = CATALOG["S/R"]["models"]
    assert list(models) == ["S/R Ch 1", "S/R Ch 2"]
    assert list(models["S/R Ch 1"]) == ["mode", "send 1", "return 1"]
    assert list(models["S/R Ch 2"]) == ["mode", "send 2", "return 2"]
    assert "read_only_models" not in CATALOG["S/R"]
    assert [name for name, _ in MODELS["S/R"]] == ["S/R Ch 1", "S/R Ch 2"]
    assert control_range("S/R", "S/R Ch 2", "mode") == (0, 1)
    assert control_range("S/R", "S/R Ch 2", "send 2") == (0, 100)
    assert control_range("S/R", "S/R Ch 2", "return 2") == (0, 100)
