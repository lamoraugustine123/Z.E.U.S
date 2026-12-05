"""Tests for zeus configuration."""

from zeus.config import get_settings, load_yaml_config


def test_settings_defaults():
    settings = get_settings()
    assert settings.app_name == "zeus"
    assert settings.server.port == 8765
    assert settings.log_level == "INFO"


def test_load_yaml_config_missing(tmp_path):
    data = load_yaml_config(tmp_path / "nonexistent.yaml")
    assert data == {}
