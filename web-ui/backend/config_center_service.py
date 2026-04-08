import re
import sys
import importlib.util
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from config_center_store import ConfigCenterStore

if importlib.util.find_spec("hyperrag") is None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "hyperrag" / "__init__.py").exists():
            sys.path.insert(0, str(parent))
            break

try:
    from experiment_runner import QUESTION_PROMPTS, SCORING_PROMPT, SELECTION_PROMPT
except Exception:
    QUESTION_PROMPTS = {}
    SCORING_PROMPT = ""
    SELECTION_PROMPT = ""


def _load_hyperrag_prompts() -> Dict[str, Any]:
    try:
        from hyperrag.prompt import PROMPTS as prompts

        return prompts
    except Exception:
        pass

    for parent in Path(__file__).resolve().parents:
        prompt_path = parent / "hyperrag" / "prompt.py"
        if not prompt_path.exists():
            continue
        try:
            spec = importlib.util.spec_from_file_location("hyperrag_prompt_fallback", prompt_path)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            prompts = getattr(module, "PROMPTS", None)
            if isinstance(prompts, dict):
                return prompts
        except Exception:
            continue
    return {}


HYPERRAG_PROMPTS = _load_hyperrag_prompts()


QUESTION_STAGE_IDS = {"05_question_generation"}
SCORING_STAGE_IDS = {"07_scoring_evaluation"}
SELECTION_STAGE_IDS = {"08_selection_evaluation"}
KNOWLEDGE_BUILD_STAGE_IDS = {"04_knowledge_build"}
ANSWER_STAGE_IDS = {"06_answer_generation"}

LLM_STAGE_IDS = {
    "04_knowledge_build",
    "05_question_generation",
    "06_answer_generation",
    "07_scoring_evaluation",
    "08_selection_evaluation",
}

PROMPT_FAMILY_TO_STAGE = {
    "experiment_question_generation": QUESTION_STAGE_IDS,
    "experiment_scoring_evaluation": SCORING_STAGE_IDS,
    "experiment_selection_evaluation": SELECTION_STAGE_IDS,
    "hyperrag_insert": KNOWLEDGE_BUILD_STAGE_IDS,
    "hyperrag_query": ANSWER_STAGE_IDS,
}


def _slugify(value: str, fallback: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return value or fallback


def _coerce_int(value: Any, default: int, minimum: Optional[int] = None) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    if minimum is not None:
        parsed = max(parsed, minimum)
    return parsed


def _coerce_float(value: Any, default: float, minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = default
    if minimum is not None:
        parsed = max(parsed, minimum)
    if maximum is not None:
        parsed = min(parsed, maximum)
    return parsed


def _deep_merge_dict(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge_dict(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


class ConfigCenterService:
    def __init__(self, store: ConfigCenterStore, settings_loader: Optional[Callable[[], Dict[str, Any]]] = None):
        self.store = store
        self.settings_loader = settings_loader or (lambda: {})
        self._ensure_seed_data()

    def _settings(self) -> Dict[str, Any]:
        settings = self.settings_loader() or {}
        return {
            "modelName": settings.get("modelName") or "gpt-5-mini",
            "baseUrl": settings.get("baseUrl") or "https://api.openai.com/v1",
            "maxTokens": _coerce_int(settings.get("maxTokens"), default=2000, minimum=1),
            "temperature": _coerce_float(settings.get("temperature"), default=0.7, minimum=0.0, maximum=2.0),
            "embeddingModel": settings.get("embeddingModel") or "text-embedding-3-small",
            "embeddingDim": _coerce_int(settings.get("embeddingDim"), default=1536, minimum=1),
        }

    def _hyperrag_insert_bundle(self) -> Dict[str, str]:
        keys = [
            "entity_extraction",
            "entity_continue_extraction",
            "entity_if_loop_extraction",
            "summarize_entity_descriptions",
            "summarize_entity_additional_properties",
            "summarize_relation_descriptions",
            "summarize_relation_keywords",
        ]
        return {key: str(HYPERRAG_PROMPTS.get(key) or "") for key in keys if HYPERRAG_PROMPTS.get(key)}

    def _hyperrag_query_bundle(self) -> Dict[str, str]:
        keys = [
            "keywords_extraction",
            "fail_response",
            "rag_define",
            "rag_response",
            "naive_rag_response",
        ]
        return {key: str(HYPERRAG_PROMPTS.get(key) or "") for key in keys if HYPERRAG_PROMPTS.get(key)}

    def _extract_variables(self, template: str) -> List[Dict[str, Any]]:
        if not template:
            return []
        matches = re.findall(r"\{([a-zA-Z0-9_]+)\}", template)
        variables = []
        seen = set()
        for name in matches:
            if name in seen:
                continue
            seen.add(name)
            variables.append(
                {
                    "name": name,
                    "type": "string",
                    "required": True,
                    "description": f"变量: {name}",
                    "default": None,
                }
            )
        return variables

    def _normalize_llm_profile(self, profile_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        settings = self._settings()
        name = str(payload.get("name") or profile_id)
        return {
            "llm_profile_id": profile_id,
            "name": name,
            "description": str(payload.get("description") or ""),
            "provider": str(payload.get("provider") or "openai"),
            "model_name": str(payload.get("model_name") or settings["modelName"]),
            "base_url": str(payload.get("base_url") or settings["baseUrl"]),
            "api_key_mode": str(payload.get("api_key_mode") or "inherit_settings"),
            "api_key": str(payload.get("api_key") or ""),
            "max_tokens": _coerce_int(payload.get("max_tokens"), default=settings["maxTokens"], minimum=1),
            "temperature": _coerce_float(payload.get("temperature"), default=settings["temperature"], minimum=0.0, maximum=2.0),
            "tags": [str(item).strip() for item in payload.get("tags", []) if str(item).strip()],
            "is_builtin": bool(payload.get("is_builtin", False)),
            "readonly": bool(payload.get("readonly", False)),
            "version": str(payload.get("version") or "1.0.0"),
            "created_at": payload.get("created_at"),
            "updated_at": payload.get("updated_at"),
        }

    def _normalize_embedding_profile(self, profile_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        settings = self._settings()
        name = str(payload.get("name") or profile_id)
        return {
            "embedding_profile_id": profile_id,
            "name": name,
            "description": str(payload.get("description") or ""),
            "provider": str(payload.get("provider") or "openai-compatible"),
            "model_name": str(payload.get("model_name") or settings["embeddingModel"]),
            "base_url": str(payload.get("base_url") or settings["baseUrl"]),
            "api_key_mode": str(payload.get("api_key_mode") or "inherit_settings"),
            "api_key": str(payload.get("api_key") or ""),
            "embedding_dim": _coerce_int(payload.get("embedding_dim"), default=settings["embeddingDim"], minimum=1),
            "tags": [str(item).strip() for item in payload.get("tags", []) if str(item).strip()],
            "is_builtin": bool(payload.get("is_builtin", False)),
            "readonly": bool(payload.get("readonly", False)),
            "version": str(payload.get("version") or "1.0.0"),
            "created_at": payload.get("created_at"),
            "updated_at": payload.get("updated_at"),
        }

    def _normalize_prompt_profile(self, profile_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        profile_type = str(payload.get("profile_type") or "single_template")
        if profile_type not in {"single_template", "bundle"}:
            raise ValueError(f"Unsupported prompt profile_type: {profile_type}")
        target_family = str(payload.get("target_family") or "").strip()
        if not target_family:
            raise ValueError("prompt target_family is required")

        template = str(payload.get("template") or "")
        raw_map = payload.get("template_map") if isinstance(payload.get("template_map"), dict) else {}
        template_map = {str(key): str(value) for key, value in raw_map.items() if str(key).strip()}
        if profile_type == "single_template" and not template:
            raise ValueError("single_template prompt requires template")
        if profile_type == "bundle" and not template_map:
            raise ValueError("bundle prompt requires template_map")

        variables: List[Dict[str, Any]]
        if profile_type == "single_template":
            variables = self._extract_variables(template)
        else:
            merged_template = "\n".join(template_map.values())
            variables = self._extract_variables(merged_template)

        target_keys = payload.get("target_keys", [])
        if not isinstance(target_keys, list):
            target_keys = []

        return {
            "prompt_profile_id": profile_id,
            "name": str(payload.get("name") or profile_id),
            "description": str(payload.get("description") or ""),
            "profile_type": profile_type,
            "target_family": target_family,
            "target_keys": [str(item).strip() for item in target_keys if str(item).strip()],
            "template": template,
            "template_map": template_map,
            "variables": variables,
            "tags": [str(item).strip() for item in payload.get("tags", []) if str(item).strip()],
            "is_builtin": bool(payload.get("is_builtin", False)),
            "readonly": bool(payload.get("readonly", False)),
            "version": str(payload.get("version") or "1.0.0"),
            "created_at": payload.get("created_at"),
            "updated_at": payload.get("updated_at"),
        }

    def _ensure_seed_data(self):
        settings = self._settings()

        llm_registry = self.store.load_registry("llm")
        llm_changed = False
        if "llm_default_builtin" not in llm_registry["items"]:
            llm_registry["items"]["llm_default_builtin"] = self._normalize_llm_profile(
                "llm_default_builtin",
                {
                    "name": f"默认 LLM ({settings['modelName']})",
                    "description": "从 settings.json 生成的默认 LLM 配置",
                    "provider": "openai",
                    "model_name": settings["modelName"],
                    "base_url": settings["baseUrl"],
                    "max_tokens": settings["maxTokens"],
                    "temperature": settings["temperature"],
                    "is_builtin": True,
                },
            )
            llm_changed = True
        if llm_changed:
            self.store.save_registry("llm", llm_registry)

        embedding_registry = self.store.load_registry("embedding")
        embedding_changed = False
        if "embedding_default_builtin" not in embedding_registry["items"]:
            embedding_registry["items"]["embedding_default_builtin"] = self._normalize_embedding_profile(
                "embedding_default_builtin",
                {
                    "name": f"默认 Embedding ({settings['embeddingModel']})",
                    "description": "从 settings.json 生成的默认 Embedding 配置",
                    "provider": "openai-compatible",
                    "model_name": settings["embeddingModel"],
                    "base_url": settings["baseUrl"],
                    "embedding_dim": settings["embeddingDim"],
                    "is_builtin": True,
                },
            )
            embedding_changed = True
        if embedding_changed:
            self.store.save_registry("embedding", embedding_registry)

        prompt_registry = self.store.load_registry("prompt")
        seed_items: Dict[str, Dict[str, Any]] = {}
        for question_stage, template in QUESTION_PROMPTS.items():
            seed_items[f"prompt_question_stage_{question_stage}_builtin"] = self._normalize_prompt_profile(
                f"prompt_question_stage_{question_stage}_builtin",
                {
                    "name": f"问题生成 Stage{question_stage} 默认 Prompt",
                    "description": "实验平台问题生成内置 Prompt",
                    "profile_type": "single_template",
                    "target_family": "experiment_question_generation",
                    "target_keys": ["05_question_generation"],
                    "template": template,
                    "is_builtin": True,
                },
            )
        if SCORING_PROMPT:
            seed_items["prompt_scoring_builtin"] = self._normalize_prompt_profile(
                "prompt_scoring_builtin",
                {
                    "name": "评分评估默认 Prompt",
                    "description": "实验平台评分评估内置 Prompt",
                    "profile_type": "single_template",
                    "target_family": "experiment_scoring_evaluation",
                    "target_keys": ["07_scoring_evaluation"],
                    "template": SCORING_PROMPT,
                    "is_builtin": True,
                },
            )
        if SELECTION_PROMPT:
            seed_items["prompt_selection_builtin"] = self._normalize_prompt_profile(
                "prompt_selection_builtin",
                {
                    "name": "选择评估默认 Prompt",
                    "description": "实验平台选择评估内置 Prompt",
                    "profile_type": "single_template",
                    "target_family": "experiment_selection_evaluation",
                    "target_keys": ["08_selection_evaluation"],
                    "template": SELECTION_PROMPT,
                    "is_builtin": True,
                },
            )
        insert_bundle = self._hyperrag_insert_bundle()
        if insert_bundle:
            seed_items["prompt_hyperrag_insert_builtin"] = self._normalize_prompt_profile(
                "prompt_hyperrag_insert_builtin",
                {
                    "name": "HyperRAG 构建默认 Prompt 集",
                    "description": "知识库构建内置 Prompt Bundle",
                    "profile_type": "bundle",
                    "target_family": "hyperrag_insert",
                    "target_keys": list(insert_bundle.keys()),
                    "template_map": insert_bundle,
                    "is_builtin": True,
                },
            )
        query_bundle = self._hyperrag_query_bundle()
        if query_bundle:
            seed_items["prompt_hyperrag_query_builtin"] = self._normalize_prompt_profile(
                "prompt_hyperrag_query_builtin",
                {
                    "name": "HyperRAG 查询默认 Prompt 集",
                    "description": "回答生成与对话查询内置 Prompt Bundle",
                    "profile_type": "bundle",
                    "target_family": "hyperrag_query",
                    "target_keys": list(query_bundle.keys()),
                    "template_map": query_bundle,
                    "is_builtin": True,
                },
            )
        seed_items["prompt_chat_llm_system_builtin"] = self._normalize_prompt_profile(
            "prompt_chat_llm_system_builtin",
            {
                "name": "LLM 对话默认系统 Prompt",
                "description": "对话页 LLM 模式默认 system prompt",
                "profile_type": "single_template",
                "target_family": "chat_llm_system",
                "target_keys": ["llm"],
                "template": "You are a helpful assistant.",
                "is_builtin": True,
            },
        )
        prompt_changed = False
        for profile_id, profile in seed_items.items():
            if profile_id not in prompt_registry["items"]:
                prompt_registry["items"][profile_id] = profile
                prompt_changed = True
        if prompt_changed:
            self.store.save_registry("prompt", prompt_registry)

        defaults = self.store.load_defaults()
        changed = False
        llm_items = self.store.load_registry("llm")["items"]
        embedding_items = self.store.load_registry("embedding")["items"]
        prompt_items = self.store.load_registry("prompt")["items"]
        if (not defaults.get("default_llm_profile_id")) or defaults.get("default_llm_profile_id") not in llm_items:
            defaults["default_llm_profile_id"] = "llm_default_builtin"
            changed = True
        if (not defaults.get("default_embedding_profile_id")) or defaults.get("default_embedding_profile_id") not in embedding_items:
            defaults["default_embedding_profile_id"] = "embedding_default_builtin"
            changed = True
        default_prompt_bindings = defaults.setdefault("default_prompt_bindings", {})
        builtin_defaults = {
            "04_knowledge_build": "prompt_hyperrag_insert_builtin" if "prompt_hyperrag_insert_builtin" in prompt_items else None,
            "05_question_generation": "prompt_question_stage_2_builtin" if "prompt_question_stage_2_builtin" in prompt_items else None,
            "06_answer_generation": "prompt_hyperrag_query_builtin" if "prompt_hyperrag_query_builtin" in prompt_items else None,
            "07_scoring_evaluation": "prompt_scoring_builtin" if "prompt_scoring_builtin" in prompt_items else None,
            "08_selection_evaluation": "prompt_selection_builtin" if "prompt_selection_builtin" in prompt_items else None,
            "chat_llm_system": "prompt_chat_llm_system_builtin" if "prompt_chat_llm_system_builtin" in prompt_items else None,
            "hyperrag_insert": "prompt_hyperrag_insert_builtin" if "prompt_hyperrag_insert_builtin" in prompt_items else None,
            "hyperrag_query": "prompt_hyperrag_query_builtin" if "prompt_hyperrag_query_builtin" in prompt_items else None,
        }
        for key, value in builtin_defaults.items():
            if value and (not default_prompt_bindings.get(key) or default_prompt_bindings.get(key) not in prompt_items):
                default_prompt_bindings[key] = value
                changed = True
        if changed:
            self.store.save_defaults(defaults)

    def _mask_secret(self, value: str) -> str:
        if not value:
            return ""
        return "***"

    def _sanitize_profile(self, kind: str, payload: Dict[str, Any], *, include_secret: bool = False) -> Dict[str, Any]:
        profile = deepcopy(payload)
        if kind in {"llm", "embedding"}:
            api_key = str(profile.get("api_key") or "")
            profile["has_api_key"] = bool(api_key)
            if not include_secret:
                profile["api_key"] = self._mask_secret(api_key)
        return profile

    def list_profiles(self, kind: str, *, include_secret: bool = False) -> List[Dict[str, Any]]:
        registry = self.store.load_registry(kind)
        id_key = {
            "llm": "llm_profile_id",
            "embedding": "embedding_profile_id",
            "prompt": "prompt_profile_id",
        }[kind]
        items = [self._sanitize_profile(kind, item, include_secret=include_secret) for item in registry["items"].values()]
        return sorted(items, key=lambda item: (not item.get("is_builtin", False), item.get("name") or item.get(id_key) or ""))

    def get_profile(self, kind: str, profile_id: str, *, include_secret: bool = False) -> Optional[Dict[str, Any]]:
        registry = self.store.load_registry(kind)
        profile = registry["items"].get(profile_id)
        if not profile:
            return None
        return self._sanitize_profile(kind, profile, include_secret=include_secret)

    def _save_profile(self, kind: str, profile_id: str, payload: Dict[str, Any], *, create: bool) -> Dict[str, Any]:
        registry = self.store.load_registry(kind)
        items = deepcopy(registry["items"])
        existing = items.get(profile_id)
        if create and existing is not None:
            raise ValueError(f"{kind} profile '{profile_id}' already exists")
        if not create and existing is None:
            raise ValueError(f"{kind} profile '{profile_id}' does not exist")
        if existing and existing.get("readonly"):
            raise ValueError(f"{kind} profile '{profile_id}' is readonly")

        created_at = existing.get("created_at") if existing else registry["metadata"].get("last_updated")
        if kind == "llm":
            normalized = self._normalize_llm_profile(profile_id, {**(existing or {}), **payload})
        elif kind == "embedding":
            normalized = self._normalize_embedding_profile(profile_id, {**(existing or {}), **payload})
        else:
            normalized = self._normalize_prompt_profile(profile_id, {**(existing or {}), **payload})
        normalized["created_at"] = created_at or registry["metadata"].get("last_updated")
        normalized["updated_at"] = registry["metadata"].get("last_updated")
        items[profile_id] = normalized
        registry["items"] = items
        self.store.save_registry(kind, registry)
        return self._sanitize_profile(kind, normalized)

    def create_profile(self, kind: str, profile_id: Optional[str], payload: Dict[str, Any]) -> Dict[str, Any]:
        effective_id = str(profile_id or payload.get({
            "llm": "llm_profile_id",
            "embedding": "embedding_profile_id",
            "prompt": "prompt_profile_id",
        }[kind]) or _slugify(str(payload.get("name") or kind), f"{kind}_profile"))
        return self._save_profile(kind, effective_id, payload, create=True)

    def update_profile(self, kind: str, profile_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._save_profile(kind, profile_id, payload, create=False)

    def delete_profile(self, kind: str, profile_id: str):
        registry = self.store.load_registry(kind)
        items = deepcopy(registry["items"])
        profile = items.get(profile_id)
        if not profile:
            raise ValueError(f"{kind} profile '{profile_id}' does not exist")
        if profile.get("readonly"):
            raise ValueError(f"{kind} profile '{profile_id}' is readonly")
        defaults = self.store.load_defaults()
        if kind == "llm" and defaults.get("default_llm_profile_id") == profile_id:
            raise ValueError("Cannot delete default llm profile")
        if kind == "embedding" and defaults.get("default_embedding_profile_id") == profile_id:
            raise ValueError("Cannot delete default embedding profile")
        if kind == "prompt" and profile_id in set((defaults.get("default_prompt_bindings") or {}).values()):
            raise ValueError("Cannot delete default prompt profile")
        items.pop(profile_id, None)
        registry["items"] = items
        self.store.save_registry(kind, registry)

    def get_defaults(self) -> Dict[str, Any]:
        return self.store.load_defaults()

    def update_defaults(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        defaults = self.store.load_defaults()
        updated = deepcopy(defaults)
        if payload.get("default_llm_profile_id") is not None:
            profile_id = str(payload.get("default_llm_profile_id") or "")
            if profile_id and self.get_profile("llm", profile_id) is None:
                raise ValueError(f"Unknown llm profile: {profile_id}")
            updated["default_llm_profile_id"] = profile_id or None
        if payload.get("default_embedding_profile_id") is not None:
            profile_id = str(payload.get("default_embedding_profile_id") or "")
            if profile_id and self.get_profile("embedding", profile_id) is None:
                raise ValueError(f"Unknown embedding profile: {profile_id}")
            updated["default_embedding_profile_id"] = profile_id or None
        if payload.get("default_prompt_bindings") is not None:
            bindings = payload.get("default_prompt_bindings") if isinstance(payload.get("default_prompt_bindings"), dict) else {}
            normalized_bindings = {}
            for key, value in bindings.items():
                prompt_id = str(value or "").strip()
                if prompt_id and self.get_profile("prompt", prompt_id) is None:
                    raise ValueError(f"Unknown prompt profile: {prompt_id}")
                if prompt_id:
                    normalized_bindings[str(key)] = prompt_id
            updated["default_prompt_bindings"] = normalized_bindings
        self.store.save_defaults(updated)
        return updated

    def resolve_llm_profile(self, profile_id: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        defaults = self.get_defaults()
        effective_id = profile_id or defaults.get("default_llm_profile_id")
        if not effective_id:
            raise ValueError("No llm profile configured")
        profile = self.get_profile("llm", effective_id, include_secret=True)
        if profile is None:
            raise ValueError(f"Unknown llm profile: {effective_id}")
        resolved = {
            "model_name": profile.get("model_name") or "",
            "base_url": profile.get("base_url") or "",
            "max_tokens": _coerce_int(profile.get("max_tokens"), default=2000, minimum=1),
            "temperature": _coerce_float(profile.get("temperature"), default=0.7, minimum=0.0, maximum=2.0),
        }
        meta = {
            "id": profile["llm_profile_id"],
            "name": profile["name"],
            "version": profile.get("version") or "1.0.0",
            "kind": "llm",
        }
        return resolved, meta

    def resolve_embedding_profile(self, profile_id: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        defaults = self.get_defaults()
        effective_id = profile_id or defaults.get("default_embedding_profile_id")
        if not effective_id:
            raise ValueError("No embedding profile configured")
        profile = self.get_profile("embedding", effective_id, include_secret=True)
        if profile is None:
            raise ValueError(f"Unknown embedding profile: {effective_id}")
        resolved = {
            "model_name": profile.get("model_name") or "",
            "base_url": profile.get("base_url") or "",
            "embedding_dim": _coerce_int(profile.get("embedding_dim"), default=1536, minimum=1),
        }
        meta = {
            "id": profile["embedding_profile_id"],
            "name": profile["name"],
            "version": profile.get("version") or "1.0.0",
            "kind": "embedding",
        }
        return resolved, meta

    def resolve_prompt_profile(self, profile_id: str) -> Dict[str, Any]:
        profile = self.get_profile("prompt", profile_id, include_secret=True)
        if profile is None:
            raise ValueError(f"Unknown prompt profile: {profile_id}")
        return profile

    def _validate_prompt_family_for_target(self, target: str, prompt_profile: Dict[str, Any]):
        target_family = prompt_profile.get("target_family")
        stage_family = next(
            (family for family, stage_ids in PROMPT_FAMILY_TO_STAGE.items() if target in stage_ids),
            None,
        )
        if stage_family is not None:
            if target_family != stage_family:
                raise ValueError(
                    f"Prompt profile '{prompt_profile['prompt_profile_id']}' is not compatible with stage '{target}'"
                )
            return
        if target in {"hyperrag_insert", "hyperrag_query", "chat_llm_system"}:
            if target_family != target:
                raise ValueError(
                    f"Prompt profile '{prompt_profile['prompt_profile_id']}' target_family mismatch: expected '{target}'"
                )
            return
        raise ValueError(f"Unsupported prompt target: {target}")

    def resolve_prompt_binding_for_target(self, target: str, profile_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        prompt_profile = self.resolve_prompt_profile(profile_id)
        self._validate_prompt_family_for_target(target, prompt_profile)
        profile_type = prompt_profile.get("profile_type")
        if profile_type == "single_template":
            updates = {"prompt_template": prompt_profile.get("template") or ""}
        else:
            updates = {"prompt_bundle": deepcopy(prompt_profile.get("template_map") or {})}
        meta = {
            "id": prompt_profile["prompt_profile_id"],
            "name": prompt_profile["name"],
            "version": prompt_profile.get("version") or "1.0.0",
            "target_family": prompt_profile.get("target_family"),
        }
        return updates, meta

    def apply_base_profiles_to_run_snapshot(self, base_profile_selection: Dict[str, Any], config_snapshot: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        snapshot = deepcopy(config_snapshot or {})
        selection = base_profile_selection if isinstance(base_profile_selection, dict) else {}
        source_assets = deepcopy(snapshot.get("source_assets") or {})
        stage_configs = deepcopy(snapshot.get("stage_configs") or {})
        runtime_settings = deepcopy(snapshot.get("runtime_settings") or {})

        llm_profile_id = selection.get("llm_profile_id")
        embedding_profile_id = selection.get("embedding_profile_id")
        prompt_bindings = deepcopy((self.get_defaults().get("default_prompt_bindings") or {}))
        if isinstance(selection.get("prompt_bindings"), dict):
            for key, value in selection.get("prompt_bindings", {}).items():
                if value:
                    prompt_bindings[str(key)] = str(value)

        llm_config, llm_meta = self.resolve_llm_profile(llm_profile_id)
        runtime_settings["llm"] = llm_config
        source_assets["llm_profile"] = llm_meta
        for stage_id in LLM_STAGE_IDS:
            stage_configs.setdefault(stage_id, {})
            stage_configs[stage_id]["model"] = deepcopy(llm_config)

        embedding_config, embedding_meta = self.resolve_embedding_profile(embedding_profile_id)
        runtime_settings["embedding"] = embedding_config
        source_assets["embedding_profile"] = embedding_meta
        stage_configs.setdefault("04_knowledge_build", {})
        stage_configs["04_knowledge_build"]["embedding"] = deepcopy(embedding_config)

        source_assets.setdefault("prompt_bindings", {})
        for target, prompt_profile_id in prompt_bindings.items():
            if not prompt_profile_id:
                continue
            if target not in {"04_knowledge_build", "05_question_generation", "06_answer_generation", "07_scoring_evaluation", "08_selection_evaluation"}:
                continue
            updates, binding_meta = self.resolve_prompt_binding_for_target(target, prompt_profile_id)
            stage_configs.setdefault(target, {})
            stage_configs[target] = _deep_merge_dict(stage_configs[target], updates)
            source_assets["prompt_bindings"][target] = binding_meta

        snapshot["source_assets"] = source_assets
        snapshot["runtime_settings"] = runtime_settings
        snapshot["stage_configs"] = stage_configs
        return snapshot

    def apply_stage_prompt_profile(self, stage_id: str, stage_updates: Dict[str, Any]) -> Dict[str, Any]:
        updates = deepcopy(stage_updates or {})
        prompt_binding = updates.pop("prompt_profile_binding", None)
        if not prompt_binding:
            return updates
        prompt_profile_id = str(prompt_binding) if not isinstance(prompt_binding, dict) else str(prompt_binding.get("prompt_profile_id") or "")
        if not prompt_profile_id:
            return updates
        resolved_updates, binding_meta = self.resolve_prompt_binding_for_target(stage_id, prompt_profile_id)
        merged = _deep_merge_dict(resolved_updates, updates)
        merged["source_binding"] = {
            "prompt_profile": binding_meta,
        }
        return merged

    def _default_prompt_binding_for_scope(self, scope: str, payload: Dict[str, Any]) -> Optional[str]:
        defaults = self.get_defaults()
        prompt_bindings = defaults.get("default_prompt_bindings") or {}
        if scope == "chat":
            if payload.get("mode") == "llm":
                return prompt_bindings.get("chat_llm_system")
            return prompt_bindings.get("hyperrag_query") or prompt_bindings.get("06_answer_generation")
        if scope == "file_embed":
            return prompt_bindings.get("hyperrag_insert") or prompt_bindings.get("04_knowledge_build")
        return None

    def resolve_payload(self, scope: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        scope = str(scope or "").strip()
        if scope == "experiment_run":
            return self.apply_base_profiles_to_run_snapshot(
                payload.get("base_profile_selection") if isinstance(payload, dict) else {},
                payload.get("config_snapshot") if isinstance(payload, dict) else {},
            )

        if scope in {"chat", "file_embed"}:
            if not isinstance(payload, dict):
                payload = {}
            resolved = {}
            llm_config, llm_meta = self.resolve_llm_profile(payload.get("llm_profile_id"))
            embedding_config, embedding_meta = self.resolve_embedding_profile(payload.get("embedding_profile_id"))
            resolved["llm"] = llm_config
            resolved["embedding"] = embedding_config
            resolved["source_assets"] = {
                "llm_profile": llm_meta,
                "embedding_profile": embedding_meta,
            }
            prompt_profile_id = payload.get("prompt_profile_id") or self._default_prompt_binding_for_scope(scope, payload)
            if prompt_profile_id:
                prompt_target = "chat_llm_system" if scope == "chat" and payload.get("mode") == "llm" else ("hyperrag_query" if scope == "chat" else "hyperrag_insert")
                prompt_updates, prompt_meta = self.resolve_prompt_binding_for_target(prompt_target, str(prompt_profile_id))
                resolved.update(prompt_updates)
                resolved["source_assets"]["prompt_profile"] = prompt_meta
            return resolved

        raise ValueError(f"Unsupported resolve scope: {scope}")

    def test_prompt_profile(self, profile_id: str, variables: Optional[Dict[str, Any]] = None, prompt_key: Optional[str] = None) -> Dict[str, Any]:
        profile = self.resolve_prompt_profile(profile_id)
        variables = variables or {}
        if profile.get("profile_type") == "single_template":
            try:
                filled = (profile.get("template") or "").format(**variables)
            except KeyError as e:
                raise ValueError(f"Missing variable: {e.args[0]}") from e
            return {
                "success": True,
                "profile_type": "single_template",
                "filled_prompt": filled,
                "character_count": len(filled),
                "variables": profile.get("variables") or [],
            }

        template_map = profile.get("template_map") or {}
        if prompt_key:
            if prompt_key not in template_map:
                raise ValueError(f"Unknown prompt_key '{prompt_key}' for bundle '{profile_id}'")
            try:
                filled = str(template_map[prompt_key]).format(**variables)
            except KeyError as e:
                raise ValueError(f"Missing variable: {e.args[0]}") from e
            return {
                "success": True,
                "profile_type": "bundle",
                "prompt_key": prompt_key,
                "filled_prompt": filled,
                "character_count": len(filled),
                "variables": profile.get("variables") or [],
            }

        return {
            "success": True,
            "profile_type": "bundle",
            "prompt_keys": sorted(template_map.keys()),
            "variables": profile.get("variables") or [],
        }
