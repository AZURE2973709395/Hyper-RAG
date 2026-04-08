import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any, Dict, Optional


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _read_json(file_path: Path, default: Any) -> Any:
    if not file_path.exists():
        return deepcopy(default)
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(file_path: Path, data: Any):
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = file_path.with_suffix(file_path.suffix + ".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    temp_path.replace(file_path)


class ConfigCenterStore:
    REGISTRIES = {
        "llm": "llm_profiles.json",
        "embedding": "embedding_profiles.json",
        "prompt": "prompt_profiles.json",
    }

    def __init__(self, root_dir: Optional[Path] = None):
        self.root_dir = Path(root_dir or Path(__file__).resolve().parent / "config_data")
        self.defaults_path = self.root_dir / "app_defaults.json"
        self._lock = RLock()
        self._ensure_layout()

    def _ensure_layout(self):
        self.root_dir.mkdir(parents=True, exist_ok=True)
        for registry_name in self.REGISTRIES.values():
            registry_path = self.root_dir / registry_name
            if not registry_path.exists():
                _write_json(
                    registry_path,
                    {
                        "metadata": {
                            "version": "1.0.0",
                            "last_updated": _now_iso(),
                        },
                        "items": {},
                    },
                )
        if not self.defaults_path.exists():
            _write_json(
                self.defaults_path,
                {
                    "default_llm_profile_id": None,
                    "default_embedding_profile_id": None,
                    "default_prompt_bindings": {},
                    "updated_at": _now_iso(),
                },
            )

    def _registry_path(self, kind: str) -> Path:
        if kind not in self.REGISTRIES:
            raise ValueError(f"Unsupported config registry kind: {kind}")
        return self.root_dir / self.REGISTRIES[kind]

    def load_registry(self, kind: str) -> Dict[str, Any]:
        with self._lock:
            payload = _read_json(
                self._registry_path(kind),
                {
                    "metadata": {
                        "version": "1.0.0",
                        "last_updated": _now_iso(),
                    },
                    "items": {},
                },
            )
            payload.setdefault("metadata", {})
            payload.setdefault("items", {})
            return payload

    def save_registry(self, kind: str, payload: Dict[str, Any]):
        with self._lock:
            to_save = deepcopy(payload)
            to_save.setdefault("metadata", {})
            to_save.setdefault("items", {})
            to_save["metadata"]["last_updated"] = _now_iso()
            _write_json(self._registry_path(kind), to_save)

    def load_defaults(self) -> Dict[str, Any]:
        with self._lock:
            payload = _read_json(
                self.defaults_path,
                {
                    "default_llm_profile_id": None,
                    "default_embedding_profile_id": None,
                    "default_prompt_bindings": {},
                    "updated_at": _now_iso(),
                },
            )
            payload.setdefault("default_prompt_bindings", {})
            return payload

    def save_defaults(self, payload: Dict[str, Any]):
        with self._lock:
            to_save = deepcopy(payload)
            to_save.setdefault("default_prompt_bindings", {})
            to_save["updated_at"] = _now_iso()
            _write_json(self.defaults_path, to_save)
