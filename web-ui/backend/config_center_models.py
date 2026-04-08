from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class ConfigProfileUpsertModel(BaseModel):
    profile_id: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)


class ConfigDefaultsUpdateModel(BaseModel):
    default_llm_profile_id: Optional[str] = None
    default_embedding_profile_id: Optional[str] = None
    default_prompt_bindings: Optional[Dict[str, str]] = None


class ConfigResolveModel(BaseModel):
    scope: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class PromptProfileTestModel(BaseModel):
    variables: Dict[str, Any] = Field(default_factory=dict)
    prompt_key: Optional[str] = None
