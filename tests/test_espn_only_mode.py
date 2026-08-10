
def test_espn_only_mode_has_no_fantasypros_dependency():
    from pathlib import Path
    assert not Path("app/services/fantasypros_service.py").exists()
    env = Path(".env.example").read_text()
    assert "FANTASYPROS_API_KEY" not in env
