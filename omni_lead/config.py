"""Configuration loader.

Loads `config/icp.yaml`, `config/product.yaml`, `config/sources.yaml` and merges
optional values from `.env` (via python-dotenv when installed, else a tiny
shim). Single point of truth for the pipeline.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml  # type: ignore
except ImportError as e:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: pyyaml. Run `pip install -r requirements.txt`."
    ) from e

try:
    from dotenv import load_dotenv  # type: ignore
except ImportError:  # pragma: no cover
    # Tiny shim so the engine still runs without python-dotenv installed
    def load_dotenv(_path: str) -> None:  # type: ignore
        return None


DEFAULT_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@dataclass
class Config:
    """Resolved runtime configuration."""

    icp: Dict[str, Any]
    product: Dict[str, Any]
    sources: Dict[str, Any]
    raw: Dict[str, Any] = field(default_factory=dict)
    env: Dict[str, str] = field(default_factory=dict)
    config_dir: Path = field(default_factory=lambda: DEFAULT_CONFIG_DIR)

    # Convenience accessors ------------------------------------------------
    @property
    def industries(self) -> List[Dict[str, Any]]:
        return self.icp.get("icp", {}).get("industries", [])

    @property
    def decision_makers_by_industry(self) -> Dict[str, List[str]]:
        return self.icp.get("icp", {}).get("decision_makers", {})

    @property
    def regions(self) -> List[Dict[str, Any]]:
        return self.icp.get("icp", {}).get("regions", [])

    @property
    def daily_lead_target(self) -> int:
        return int(self.sources.get("limits", {}).get("daily_lead_target", 50))

    @property
    def exclusions(self) -> Dict[str, Any]:
        return self.icp.get("icp", {}).get("exclusions", {})

    def feature_map(self, industry_key: str) -> Dict[str, Any]:
        return self.product.get(industry_key, self.product.get("default", {}))

    def decision_maker_titles(self, industry_key: str) -> List[str]:
        by_ind = self.decision_makers_by_industry
        if isinstance(by_ind, dict):
            return by_ind.get(industry_key, by_ind.get("default", [])) or []
        # legacy: a flat list
        return list(by_ind or [])

    def get(self, dotted: str, default: Any = None) -> Any:
        """Get a value via dotted path, e.g. ``config.get("output.formats")``."""
        node: Any = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def _read_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


def _read_env(path: Path) -> Dict[str, str]:
    if path.exists():
        load_dotenv(str(path))
    return {k: v for k, v in os.environ.items() if v}


def load_config(
    config_dir: Optional[Path] = None,
    env_path: Optional[Path] = None,
) -> Config:
    """Load the three YAML files + the .env, merge into a single Config object.

    Args:
        config_dir: Directory holding icp.yaml, product.yaml, sources.yaml.
        env_path: Path to .env (defaults to ``<repo>/.env``).
    """
    config_dir = config_dir or DEFAULT_CONFIG_DIR
    env_path = env_path or (config_dir.parent / ".env")

    icp = _read_yaml(config_dir / "icp.yaml")
    product = _read_yaml(config_dir / "product.yaml")
    sources = _read_yaml(config_dir / "sources.yaml")
    env = _read_env(env_path)

    return Config(
        icp=icp,
        product=product,
        sources=sources,
        raw={"icp": icp, "product": product, "sources": sources},
        env=env,
        config_dir=config_dir,
    )


def env_flag(name: str, default: bool = False) -> bool:
    """Read a boolean from env ('1', 'true', 'yes' = True)."""
    val = os.environ.get(name, "").strip().lower()
    if val in ("1", "true", "yes", "on"):
        return True
    return default
