import os

import pytest

from nsforge.infrastructure.julia import MODES, identify_ode


def test_julia_missing_and_no_arbitrary_expressions(monkeypatch):
    monkeypatch.setattr("nsforge.infrastructure.julia.shutil.which", lambda _: None)
    with pytest.raises(ValueError, match="install Julia"):
        identify_ode({"schema": "nsforge.pk-ode/v1", "forcing": "known_input"})
    with pytest.raises(ValueError, match="supported forcing"):
        identify_ode({"schema": "nsforge.pk-ode/v1", "forcing": "anything()"})


@pytest.mark.skipif(os.getenv("NSFORGE_TEST_JULIA") != "1", reason="optional locked Julia solver")
@pytest.mark.parametrize("mode", MODES)
def test_julia_ode(mode):
    answer = identify_ode({"schema": "nsforge.pk-ode/v1", "forcing": mode})
    assert set(answer["parameters"].values()) == (
        {"globally"} if mode == "known_input" else {"nonidentifiable"}
    )
    assert answer["formal"] == "unchecked"
    assert ("D" in answer["parameters"]) == (mode == "unknown_input_scale")
    print(answer)


def test_archived_julia_is_explicit_and_tied_to_inputs(tmp_path, monkeypatch):
    import shutil

    from nsforge.infrastructure import julia

    monkeypatch.setattr(julia.shutil, "which", lambda _: None)
    for mode in MODES:
        spec = {"schema": "nsforge.pk-ode/v1", "forcing": mode, "source": "recorded"}
        report = identify_ode(spec)
        assert report["source"] == "recorded"
        assert set(report["parameters"].values()) == (
            {"globally"} if mode == "known_input" else {"nonidentifiable"}
        )
    copy = shutil.copytree(julia.PROJECT, tmp_path / "julia")
    monkeypatch.setattr(julia, "PROJECT", copy)
    (copy / "identify.jl").write_text("# changed")
    with pytest.raises(ValueError, match="stale"):
        identify_ode(spec)
