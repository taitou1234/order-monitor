"""Config 单元测试"""

import pytest
import yaml
from pathlib import Path

from order_monitor.config.config import Config, AppConfig


@pytest.fixture
def config_dir(tmp_path):
    """创建临时配置目录"""
    config_data = {
        "monitor": {
            "target_app": "微信",
            "scan_interval": 60,
            "scroll_times": 3,
        },
        "database": {
            "path": "test.db",
        },
    }
    config_file = tmp_path / "test.yaml"
    with open(config_file, "w") as f:
        yaml.dump(config_data, f)
    return tmp_path


class TestConfig:
    def test_load_existing_config(self, config_dir):
        config = Config(config_dir / "test.yaml")
        assert config.get("monitor.scan_interval") == 60
        assert config.get("monitor.target_app") == "微信"

    def test_default_values(self):
        config = Config("/nonexistent/path.yaml")
        assert config.monitor.scan_interval == 30
        assert config.database.path == "data/orders.db"

    def test_get_with_default(self, config_dir):
        config = Config(config_dir / "test.yaml")
        assert config.get("nonexistent.key", "default") == "default"

    def test_get_section(self, config_dir):
        config = Config(config_dir / "test.yaml")
        section = config.get_section("monitor")
        assert section["scan_interval"] == 60

    def test_app_property(self, config_dir):
        config = Config(config_dir / "test.yaml")
        app = config.app
        assert isinstance(app, AppConfig)
        assert app.monitor.scan_interval == 60

    def test_reload(self, config_dir):
        config = Config(config_dir / "test.yaml")
        assert config.get("monitor.scan_interval") == 60

        # 修改配置文件
        new_data = {"monitor": {"scan_interval": 120}}
        with open(config_dir / "test.yaml", "w") as f:
            yaml.dump(new_data, f)

        config.reload()
        assert config.get("monitor.scan_interval") == 120

    def test_pydantic_validation(self):
        """测试配置验证"""
        config = Config("/nonexistent/path.yaml")
        # 默认值应该通过验证
        assert 5 <= config.monitor.scan_interval <= 300
        assert 1 <= config.monitor.scroll_times <= 20

    def test_nested_get(self, config_dir):
        config = Config(config_dir / "test.yaml")
        assert config.get("monitor.scroll_times") == 3
        assert config.get("database.path") == "test.db"
