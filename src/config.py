"""配置加载器 - 从 config.yaml 加载配置，支持环境变量覆盖"""
import os
from pathlib import Path
from typing import Optional

import yaml


class Config:
    """DRG-PaySwitch 配置类"""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            config_path = os.environ.get("CONFIG_PATH", "config.yaml")

        self._config_path = Path(config_path)
        self._config = self._load_config()

    def _load_config(self) -> dict:
        """加载 YAML 配置文件"""
        if not self._config_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {self._config_path}")

        with open(self._config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _get_env_override(self, key: str, default=None):
        """获取环境变量覆盖值"""
        env_key = f"DRG_{key.upper()}"
        return os.environ.get(env_key, default)

    # DRG 相关配置
    @property
    def drg_weight_file(self) -> str:
        return self._get_env_override(
            "drg_weight_file", self._config.get("drg_weight_file", "")
        )

    @property
    def price_catalog_file(self) -> str:
        return self._get_env_override(
            "price_catalog_file", self._config.get("price_catalog_file", "")
        )

    @property
    def drg_rate(self) -> float:
        return float(
            self._get_env_override(
                "drg_rate", self._config.get("drg_rate", 12000)
            )
        )

    @property
    def cmi_factor(self) -> float:
        return float(
            self._get_env_override(
                "cmi_factor", self._config.get("cmi_factor", 1.0)
            )
        )

    # LLM 相关配置
    @property
    def llm_api_key(self) -> str:
        return self._get_env_override(
            "llm_api_key", self._config.get("llm_api_key", "")
        )

    @property
    def llm_model(self) -> str:
        return self._get_env_override(
            "llm_model", self._config.get("llm_model", "claude-sonnet-4-20250514")
        )

    @property
    def llm_base_url(self) -> str:
        return self._get_env_override(
            "llm_base_url", self._config.get("llm_base_url", "https://api.anthropic.com")
        )

    @property
    def llm_temperature(self) -> float:
        return float(
            self._get_env_override(
                "llm_temperature", self._config.get("llm_temperature", 0.7)
            )
        )

    @property
    def llm_max_tokens(self) -> int:
        return int(
            self._get_env_override(
                "llm_max_tokens", self._config.get("llm_max_tokens", 1024)
            )
        )

    # API 服务配置
    @property
    def api_host(self) -> str:
        return self._get_env_override(
            "api_host", self._config.get("api_host", "0.0.0.0")
        )

    @property
    def api_port(self) -> int:
        return int(
            self._get_env_override(
                "api_port", self._config.get("api_port", 8000)
            )
        )

    # Streamlit 配置
    @property
    def streamlit_port(self) -> int:
        return int(
            self._get_env_override(
                "streamlit_port", self._config.get("streamlit_port", 8501)
            )
        )

    # 日志配置
    @property
    def log_level(self) -> str:
        return self._get_env_override(
            "log_level", self._config.get("log_level", "INFO")
        )

    def reload(self):
        """重新加载配置"""
        self._config = self._load_config()


_config_instance: Optional[Config] = None


def get_config(config_path: Optional[str] = None) -> Config:
    """获取配置单例"""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config(config_path)
    return _config_instance


def reset_config():
    """重置配置单例（用于测试）"""
    global _config_instance
    _config_instance = None
