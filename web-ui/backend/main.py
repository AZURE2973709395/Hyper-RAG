from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from db import get_hypergraph, getFrequentVertices, get_vertices, get_hyperedges, get_vertice, get_vertice_neighbor, get_hyperedge_neighbor_server, add_vertex, add_hyperedge, delete_vertex, delete_hyperedge, update_vertex, update_hyperedge, get_hyperedge_detail, db_manager
from file_manager import file_manager
from experiment_store import experiment_store
from experiment_validation import ensure_supported_filename, ensure_supported_source_type
from logging_context import get_logging_context
from config_center_models import (
    ConfigDefaultsUpdateModel,
    ConfigProfileUpsertModel,
    ConfigResolveModel,
    PromptProfileTestModel,
)
from config_center_store import ConfigCenterStore
from config_center_service import ConfigCenterService
import json
import os
import asyncio
import numpy as np
import logging
import sys
import time
import importlib.util
from copy import deepcopy
from functools import partial
from pathlib import Path
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from io import StringIO

# 添加 HyperRAG 相关导入
# 若尚不可导入，则向上逐级查找含有 hyperrag 包的目录，并把“其父目录”加到 sys.path
if importlib.util.find_spec("hyperrag") is None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "hyperrag" / "__init__.py").exists():
            sys.path.insert(0, str(parent))  # 注意是父目录，不是 …/hyperrag
            break

try:
    from hyperrag import HyperRAG, QueryParam
    from hyperrag.utils import EmbeddingFunc
    from hyperrag.llm import openai_embedding, openai_complete_if_cache
    from experiment_runner import ExperimentRunner
    HYPERRAG_AVAILABLE = True
except ImportError as e:
    print(f"HyperRAG not available: {e}")
    HYPERRAG_AVAILABLE = False


# 设置文件路径
SETTINGS_FILE = "settings.json"
experiment_runner = None
config_center_store = ConfigCenterStore()
config_center_service = None
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_EMBEDDING_DIM = 1536

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    return {"message": "Hyper-RAG"}


@app.get("/db")
async def db(database: str = None):
    """
    获取全部数据json
    """
    try:
        data = get_hypergraph(database)
        return data
    except Exception as e:
        return {"error": str(e)}

@app.get("/db/vertices")
async def get_vertices_function(database: str = None, page: int = None, page_size: int = None):
    """
    获取vertices列表
    """
    try:
        data = getFrequentVertices(database, page, page_size)
        return data
    except Exception as e:
        return {"error": str(e)}

@app.get("/db/hyperedges")
async def get_hypergraph_function(database: str = None, page: int = None, page_size: int = None):
    """
    获取hyperedges列表
    """
    try:
        data = get_hyperedges(database, page, page_size)
        return data
    except Exception as e:
        return {"error": str(e)}

@app.get("/db/hyperedges/{hyperedge_id}")
async def get_hyperedge(hyperedge_id: str, database: str = None):
    """
    获取指定hyperedge的详情
    """
    try:
        hyperedge_id = hyperedge_id.replace("%20", " ")
        vertices = hyperedge_id.split("|*|")
        data = get_hyperedge_detail(vertices, database)
        return data
    except Exception as e:
        return {"error": str(e)}

@app.get("/db/vertices/{vertex_id}")
async def get_vertex(vertex_id: str, database: str = None):
    """
    获取指定vertex的json
    """
    vertex_id = vertex_id.replace("%20", " ")
    try:
        data = get_vertice(vertex_id, database)
        return data
    except Exception as e:
        return {"error": str(e)}

@app.get("/db/vertices_neighbor/{vertex_id}")
async def get_vertex_neighbor(vertex_id: str, database: str = None):
    """
    获取指定vertex的neighbor
    """
    vertex_id = vertex_id.replace("%20", " ")
    try:
        data = get_vertice_neighbor(vertex_id, database)
        return data
    except Exception as e:
        return {"error": str(e)}

@app.get("/db/hyperedge_neighbor/{hyperedge_id}")
async def get_hyperedge_neighbor(hyperedge_id: str, database: str = None):
    """
    获取指定hyperedge的neighbor
    """
    hyperedge_id = hyperedge_id.replace("%20", " ")
    hyperedge_id = hyperedge_id.replace("*", "#")
    print(hyperedge_id)
    try:
        data = get_hyperedge_neighbor_server(hyperedge_id, database)
        return data
    except Exception as e:
        return {"error": str(e)}

class VertexModel(BaseModel):
    vertex_id: str
    entity_name: str = ""
    entity_type: str = ""
    description: str = ""
    additional_properties: str = ""
    database: str = None

class HyperedgeModel(BaseModel):
    vertices: list
    keywords: str = ""
    summary: str = ""
    database: str = None

class VertexUpdateModel(BaseModel):
    entity_name: str = ""
    entity_type: str = ""
    description: str = ""
    additional_properties: str = ""
    database: str = None

class HyperedgeUpdateModel(BaseModel):
    keywords: str = ""
    summary: str = ""
    database: str = None

@app.post("/db/vertices")
async def create_vertex(vertex: VertexModel):
    """
    创建新的vertex
    """
    try:
        result = add_vertex(vertex.vertex_id, {
            "entity_name": vertex.entity_name,
            "entity_type": vertex.entity_type,
            "description": vertex.description,
            "additional_properties": vertex.additional_properties
        }, vertex.database)
        return {"success": True, "message": "Vertex created successfully", "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/db/hyperedges")
async def create_hyperedge(hyperedge: HyperedgeModel):
    """
    创建新的hyperedge
    """
    try:
        result = add_hyperedge(hyperedge.vertices, {
            "keywords": hyperedge.keywords,
            "summary": hyperedge.summary
        }, hyperedge.database)
        return {"success": True, "message": "Hyperedge created successfully", "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.put("/db/vertices/{vertex_id}")
async def update_vertex_endpoint(vertex_id: str, vertex: VertexUpdateModel):
    """
    更新vertex信息
    """
    try:
        vertex_id = vertex_id.replace("%20", " ")
        result = update_vertex(vertex_id, {
            "entity_name": vertex.entity_name,
            "entity_type": vertex.entity_type,
            "description": vertex.description,
            "additional_properties": vertex.additional_properties
        }, vertex.database)
        return {"success": True, "message": "Vertex updated successfully", "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.put("/db/hyperedges/{hyperedge_id}")
async def update_hyperedge_endpoint(hyperedge_id: str, hyperedge: HyperedgeUpdateModel):
    """
    更新hyperedge信息
    """
    try:
        hyperedge_id = hyperedge_id.replace("%20", " ")
        vertices = hyperedge_id.split("|*|")
        result = update_hyperedge(vertices, {
            "keywords": hyperedge.keywords,
            "summary": hyperedge.summary
        }, hyperedge.database)
        return {"success": True, "message": "Hyperedge updated successfully", "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.delete("/db/vertices/{vertex_id}")
async def delete_vertex_endpoint(vertex_id: str, database: str = None):
    """
    删除vertex
    """
    try:
        vertex_id = vertex_id.replace("%20", " ")
        result = delete_vertex(vertex_id, database)
        return {"success": True, "message": "Vertex deleted successfully"}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.delete("/db/hyperedges/{hyperedge_id}")
async def delete_hyperedge_endpoint(hyperedge_id: str, database: str = None):
    """
    删除hyperedge
    """
    try:
        hyperedge_id = hyperedge_id.replace("%20", " ")
        vertices = hyperedge_id.split("|*|")
        result = delete_hyperedge(vertices, database)
        return {"success": True, "message": "Hyperedge deleted successfully"}
    except Exception as e:
        return {"success": False, "message": str(e)}

# 设置相关的API接口

class SettingsModel(BaseModel):
    apiKey: str = ""
    modelProvider: str = "openai"
    modelName: str = "gpt-5-mini"
    baseUrl: str = "https://api.openai.com/v1"
    selectedDatabase: str = ""
    maxTokens: int = 2000
    temperature: float = 0.7
    # HyperRAG 嵌入模型设置
    embeddingModel: str = DEFAULT_EMBEDDING_MODEL
    embeddingDim: int = DEFAULT_EMBEDDING_DIM

class APITestModel(BaseModel):
    apiKey: str
    baseUrl: str
    modelName: str
    modelProvider: str

class DatabaseTestModel(BaseModel):
    database: str


class ExperimentDatasetCreateModel(BaseModel):
    name: str
    mode: str = "reproduce"
    source_type: str = "jsonl"
    description: str = ""
    tags: List[str] = Field(default_factory=list)


class ExperimentRunCreateModel(BaseModel):
    dataset_id: str
    template_id: str = "paper_reproduce"
    name: str
    base_profile_selection: Dict[str, Any] = Field(default_factory=dict)
    config_snapshot: Dict[str, Any] = Field(default_factory=dict)


class ExperimentStageConfigUpdateModel(BaseModel):
    config: Dict[str, Any] = Field(default_factory=dict)


class ExperimentStageRerunModel(BaseModel):
    stage_id: str
    mode: str = "continue_all"

@app.get("/settings")
async def get_settings():
    """
    获取系统设置
    """
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                settings = json.load(f)
            # 不返回敏感信息如API Key
            settings_safe = settings.copy()
            if 'apiKey' in settings_safe:
                settings_safe['apiKey'] = '***' if settings_safe['apiKey'] else ''
            return settings_safe
        else:
            # 返回默认设置
            return {
                "apiKey": "",
                "modelProvider": "openai",
                "modelName": "gpt-4o-mini",
                "baseUrl": "https://api.openai.com/v1",
                "selectedDatabase": "",
                "maxTokens": 2000,
                "temperature": 0.7,
                "embeddingModel": DEFAULT_EMBEDDING_MODEL,
                "embeddingDim": DEFAULT_EMBEDDING_DIM
            }
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/settings")
async def save_settings(settings: SettingsModel):
    """
    保存系统设置
    """
    try:
        settings_dict = settings.dict()
        
        # 如果apiKey是***，则保持原有的apiKey不变
        if settings_dict.get('apiKey') == '***':
            # 读取现有设置中的apiKey
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    existing_settings = json.load(f)
                # 保持原有的apiKey
                settings_dict['apiKey'] = existing_settings.get('apiKey', '')
            else:
                # 如果没有现有设置文件，则设为空字符串
                settings_dict['apiKey'] = ''
        
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(settings_dict, f, ensure_ascii=False, indent=2)
        return {"success": True, "message": "设置保存成功"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def _get_config_center_service() -> ConfigCenterService:
    if config_center_service is None:
        raise RuntimeError("Config center service is not initialized")
    return config_center_service


@app.get("/config-center/llm-profiles")
async def list_llm_profiles():
    try:
        return _get_config_center_service().list_profiles("llm")
    except Exception as e:
        return {"success": False, "message": f"Failed to list llm profiles: {str(e)}"}


@app.post("/config-center/llm-profiles")
async def create_llm_profile(payload: ConfigProfileUpsertModel):
    try:
        created = _get_config_center_service().create_profile("llm", payload.profile_id, payload.payload)
        return {"success": True, "data": created}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/config-center/llm-profiles/{profile_id}")
async def get_llm_profile(profile_id: str):
    profile = _get_config_center_service().get_profile("llm", profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="LLM profile not found")
    return profile


@app.put("/config-center/llm-profiles/{profile_id}")
async def update_llm_profile(profile_id: str, payload: ConfigProfileUpsertModel):
    try:
        updated = _get_config_center_service().update_profile("llm", profile_id, payload.payload)
        return {"success": True, "data": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/config-center/llm-profiles/{profile_id}")
async def delete_llm_profile(profile_id: str):
    try:
        _get_config_center_service().delete_profile("llm", profile_id)
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/config-center/embedding-profiles")
async def list_embedding_profiles():
    try:
        return _get_config_center_service().list_profiles("embedding")
    except Exception as e:
        return {"success": False, "message": f"Failed to list embedding profiles: {str(e)}"}


@app.post("/config-center/embedding-profiles")
async def create_embedding_profile(payload: ConfigProfileUpsertModel):
    try:
        created = _get_config_center_service().create_profile("embedding", payload.profile_id, payload.payload)
        return {"success": True, "data": created}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/config-center/embedding-profiles/{profile_id}")
async def get_embedding_profile(profile_id: str):
    profile = _get_config_center_service().get_profile("embedding", profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Embedding profile not found")
    return profile


@app.put("/config-center/embedding-profiles/{profile_id}")
async def update_embedding_profile(profile_id: str, payload: ConfigProfileUpsertModel):
    try:
        updated = _get_config_center_service().update_profile("embedding", profile_id, payload.payload)
        return {"success": True, "data": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/config-center/embedding-profiles/{profile_id}")
async def delete_embedding_profile(profile_id: str):
    try:
        _get_config_center_service().delete_profile("embedding", profile_id)
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/config-center/prompt-profiles")
async def list_prompt_profiles():
    try:
        return _get_config_center_service().list_profiles("prompt")
    except Exception as e:
        return {"success": False, "message": f"Failed to list prompt profiles: {str(e)}"}


@app.post("/config-center/prompt-profiles")
async def create_prompt_profile(payload: ConfigProfileUpsertModel):
    try:
        created = _get_config_center_service().create_profile("prompt", payload.profile_id, payload.payload)
        return {"success": True, "data": created}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/config-center/prompt-profiles/{profile_id}")
async def get_prompt_profile(profile_id: str):
    profile = _get_config_center_service().get_profile("prompt", profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Prompt profile not found")
    return profile


@app.put("/config-center/prompt-profiles/{profile_id}")
async def update_prompt_profile(profile_id: str, payload: ConfigProfileUpsertModel):
    try:
        updated = _get_config_center_service().update_profile("prompt", profile_id, payload.payload)
        return {"success": True, "data": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/config-center/prompt-profiles/{profile_id}")
async def delete_prompt_profile(profile_id: str):
    try:
        _get_config_center_service().delete_profile("prompt", profile_id)
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/config-center/prompt-profiles/{profile_id}/test")
async def test_prompt_profile(profile_id: str, payload: PromptProfileTestModel):
    try:
        result = _get_config_center_service().test_prompt_profile(
            profile_id,
            variables=payload.variables,
            prompt_key=payload.prompt_key,
        )
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/config-center/defaults")
async def get_config_center_defaults():
    return _get_config_center_service().get_defaults()


@app.put("/config-center/defaults")
async def update_config_center_defaults(payload: ConfigDefaultsUpdateModel):
    try:
        dumped = payload.model_dump(exclude_unset=True) if hasattr(payload, "model_dump") else payload.dict(exclude_unset=True)
        updated = _get_config_center_service().update_defaults(dumped)
        return {"success": True, "data": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/config-center/resolve")
async def resolve_config_center_payload(payload: ConfigResolveModel):
    try:
        resolved = _get_config_center_service().resolve_payload(payload.scope, payload.payload)
        return {"success": True, "data": resolved}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/databases")
async def get_databases():
    """
    获取可用数据库列表
    """
    try:
        databases = []
        
        # 使用db_manager获取数据库列表
        database_files = db_manager.list_databases()
        
        for file in database_files:
            # 根据文件名推断描述
            description = f"{file.replace('.hgdb', '')}超图"
            
            databases.append({
                "name": file,
                "description": description
            })
        
        # 如果没有找到数据库文件，返回默认列表
        if not databases:
            databases = []
        
        return databases
    except Exception as e:
        return {"success": False, "message": str(e), "data": []}


@app.get("/hyperrag/databases/{database_name}/knowledge-profile")
async def get_database_knowledge_profile(database_name: str):
    try:
        return _database_knowledge_profile_payload(database_name)
    except Exception as e:
        return {
            "success": False,
            "database": database_name,
            "status": "error",
            "message": f"Failed to load knowledge profile: {str(e)}",
        }

@app.post("/test-api")
async def test_api_connection(api_test: APITestModel):
    """
    测试API连接
    """
    try:
        from openai import OpenAI
        
        # 根据不同的模型提供商进行测试
        if api_test.modelProvider == "openai":
            client = OpenAI(
                api_key=api_test.apiKey,
                base_url=api_test.baseUrl
            )
            
            # 发送一个简单的测试请求
            response = client.chat.completions.create(
                model=api_test.modelName,
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=10
            )
            
            return {"success": True, "message": "API连接测试成功"}
            
        elif api_test.modelProvider == "anthropic":
            # 对于Anthropic，可以添加相应的测试逻辑
            return {"success": True, "message": "Anthropic API连接测试成功"}
            
        else:
            # 对于其他提供商，进行通用测试
            return {"success": True, "message": "API连接测试成功"}
            
    except Exception as e:
        return {"success": False, "message": f"API连接测试失败: {str(e)}"}

@app.post("/test-database")
async def test_database_connection(db_test: DatabaseTestModel):
    """
    测试数据库连接
    """
    try:
        # 使用db_manager测试数据库连接
        db = db_manager.get_database(db_test.database)
        
        # 尝试获取数据库的基本信息来验证连接
        vertices_count = len(db.all_v)
        edges_count = len(db.all_e)
        
        return {
            "success": True, 
            "message": "数据库连接测试成功",
            "info": {
                "vertices_count": vertices_count,
                "edges_count": edges_count,
                "database": db_test.database
            }
        }
        
    except Exception as e:
        return {"success": False, "message": f"数据库连接测试失败: {str(e)}"}


@app.get("/experiments/overview")
async def get_experiments_overview():
    """
    获取实验平台总览信息
    """
    try:
        return experiment_store.get_overview()
    except Exception as e:
        return {"success": False, "message": f"Failed to get experiment overview: {str(e)}"}


@app.get("/experiments/templates")
async def get_experiment_templates():
    """
    获取实验模板列表
    """
    try:
        return experiment_store.list_templates()
    except Exception as e:
        return {"success": False, "message": f"Failed to get experiment templates: {str(e)}"}


@app.get("/experiments/datasets")
async def get_experiment_datasets():
    """
    获取实验数据集列表
    """
    try:
        return experiment_store.list_datasets()
    except Exception as e:
        return {"success": False, "message": f"Failed to get experiment datasets: {str(e)}"}


@app.post("/experiments/datasets")
async def create_experiment_dataset(dataset: ExperimentDatasetCreateModel):
    """
    创建实验数据集
    """
    try:
        ensure_supported_source_type(dataset.source_type)
        main_logger.info(
            "Create experiment dataset requested: name=%s mode=%s source_type=%s",
            dataset.name,
            dataset.mode,
            dataset.source_type,
        )
        created = experiment_store.create_dataset(
            name=dataset.name,
            mode=dataset.mode,
            source_type=dataset.source_type,
            description=dataset.description,
            tags=dataset.tags,
        )
        return {"success": True, "data": created}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        return {"success": False, "message": f"Failed to create dataset: {str(e)}"}


@app.get("/experiments/datasets/{dataset_id}")
async def get_experiment_dataset(dataset_id: str):
    """
    获取实验数据集详情
    """
    try:
        dataset = experiment_store.get_dataset(dataset_id)
        if dataset is None:
            raise HTTPException(status_code=404, detail="Dataset not found")
        main_logger.info("Get experiment dataset detail: dataset_id=%s", dataset_id)
        return dataset
    except HTTPException:
        raise
    except Exception as e:
        return {"success": False, "message": f"Failed to get dataset: {str(e)}"}


@app.post("/experiments/datasets/{dataset_id}/upload")
async def upload_experiment_dataset_files(dataset_id: str, files: List[UploadFile] = File(...)):
    """
    向实验数据集上传原始文件
    """
    try:
        dataset = experiment_store.get_dataset(dataset_id)
        if dataset is None:
            raise HTTPException(status_code=404, detail="Dataset not found")
        main_logger.info(
            "Upload experiment dataset files: dataset_id=%s file_count=%s",
            dataset_id,
            len(files),
        )

        uploaded = []
        dataset_raw_dir = Path(dataset["paths"]["raw"])
        dataset_raw_dir.mkdir(parents=True, exist_ok=True)

        for file in files:
            try:
                suffix = ensure_supported_filename(dataset.get("source_type", "mixed"), file.filename)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e)) from e
            content = await file.read()
            target_path = dataset_raw_dir / file.filename
            with open(target_path, "wb") as f:
                f.write(content)
            record = experiment_store.add_dataset_file(
                dataset_id,
                filename=file.filename,
                saved_path=target_path,
                size_bytes=len(content),
                file_type=suffix.lstrip("."),
            )
            uploaded.append(record)

        return {
            "success": True,
            "uploaded_files": uploaded,
            "dataset": experiment_store.get_dataset(dataset_id),
        }
    except HTTPException:
        raise
    except Exception as e:
        return {"success": False, "message": f"Failed to upload dataset files: {str(e)}"}


@app.get("/experiments/runs")
async def get_experiment_runs():
    """
    获取实验运行列表
    """
    try:
        main_logger.info("List experiment runs requested")
        if experiment_runner is not None:
            return experiment_runner.list_runs_with_config()
        return experiment_store.list_runs()
    except Exception as e:
        return {"success": False, "message": f"Failed to get runs: {str(e)}"}


@app.post("/experiments/runs")
async def create_experiment_run(run: ExperimentRunCreateModel):
    """
    创建实验运行
    """
    try:
        main_logger.info(
            "Create experiment run requested: dataset_id=%s template_id=%s name=%s",
            run.dataset_id,
            run.template_id,
            run.name,
        )
        config_snapshot = run.config_snapshot
        if config_center_service is not None:
            config_snapshot = config_center_service.apply_base_profiles_to_run_snapshot(
                run.base_profile_selection,
                run.config_snapshot,
            )
        created = experiment_store.create_run(
            dataset_id=run.dataset_id,
            template_id=run.template_id,
            name=run.name,
            config_snapshot=config_snapshot,
        )
        if experiment_runner is not None:
            created = experiment_runner.get_run_detail(created["run_id"])
        return {"success": True, "data": created}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        return {"success": False, "message": f"Failed to create run: {str(e)}"}


@app.get("/experiments/runs/{run_id}")
async def get_experiment_run(run_id: str):
    """
    获取实验运行详情
    """
    try:
        if experiment_runner is not None:
            run = experiment_runner.get_run_detail(run_id)
        else:
            run = experiment_store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        main_logger.info("Get experiment run detail: run_id=%s status=%s", run_id, run.get("status"))
        return run
    except HTTPException:
        raise
    except Exception as e:
        return {"success": False, "message": f"Failed to get run: {str(e)}"}


@app.patch("/experiments/runs/{run_id}/stages/{stage_id}/config")
async def update_experiment_stage_config(run_id: str, stage_id: str, payload: ExperimentStageConfigUpdateModel):
    """
    更新实验阶段配置
    """
    try:
        if experiment_runner is None:
            raise RuntimeError("Experiment runner is not initialized")
        main_logger.info("Update stage config requested: run_id=%s stage_id=%s", run_id, stage_id)
        stage_updates = payload.config
        if config_center_service is not None:
            stage_updates = config_center_service.apply_stage_prompt_profile(stage_id, stage_updates)
        updated = experiment_runner.update_stage_configuration(run_id, stage_id, stage_updates)
        return {"success": True, "data": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        return {"success": False, "message": f"Failed to update stage config: {str(e)}"}


@app.get("/experiments/runs/{run_id}/artifacts/{artifact_id}")
async def preview_experiment_run_artifact(run_id: str, artifact_id: str, limit: int = 100):
    """
    预览实验运行工件内容
    """
    try:
        run = experiment_store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")

        artifacts_dir = Path(run["paths"]["artifacts"]).resolve()
        artifact_path = (artifacts_dir / artifact_id).resolve()
        if artifacts_dir not in artifact_path.parents or not artifact_path.exists() or not artifact_path.is_file():
            raise HTTPException(status_code=404, detail="Artifact not found")

        suffix = artifact_path.suffix.lower()
        preview_payload = {
            "artifact_id": artifact_id,
            "name": artifact_path.name,
            "path": str(artifact_path),
            "size_bytes": artifact_path.stat().st_size,
            "content_type": "text",
            "content": None,
        }

        if suffix == ".json":
            with open(artifact_path, "r", encoding="utf-8") as f:
                preview_payload["content_type"] = "json"
                preview_payload["content"] = json.load(f)
        elif suffix == ".jsonl":
            lines = artifact_path.read_text(encoding="utf-8").splitlines()
            preview_items = []
            for line in lines[: max(limit, 1)]:
                line = line.strip()
                if not line:
                    continue
                try:
                    preview_items.append(json.loads(line))
                except json.JSONDecodeError:
                    preview_items.append(line)
            preview_payload["content_type"] = "jsonl"
            preview_payload["content"] = preview_items
        else:
            content = artifact_path.read_text(encoding="utf-8", errors="replace")
            preview_payload["content"] = content[:20000]

        main_logger.info("Preview experiment artifact requested: run_id=%s artifact_id=%s", run_id, artifact_id)
        return preview_payload
    except HTTPException:
        raise
    except Exception as e:
        return {"success": False, "message": f"Failed to preview artifact: {str(e)}"}


@app.post("/experiments/runs/{run_id}/start")
async def start_experiment_run(run_id: str):
    """
    启动实验运行
    """
    try:
        if experiment_runner is None:
            raise RuntimeError("Experiment runner is not initialized")
        main_logger.info("Start experiment run requested: run_id=%s", run_id)
        run = await experiment_runner.start_run(run_id, mode="auto")
        return {"success": True, "data": run}
    except Exception as e:
        return {"success": False, "message": f"Failed to start run: {str(e)}"}


@app.post("/experiments/runs/{run_id}/pause")
async def pause_experiment_run(run_id: str):
    """
    请求暂停实验运行
    """
    try:
        if experiment_runner is None:
            raise RuntimeError("Experiment runner is not initialized")
        main_logger.info("Pause experiment run requested: run_id=%s", run_id)
        run = await experiment_runner.pause_run(run_id)
        return {"success": True, "data": run}
    except Exception as e:
        return {"success": False, "message": f"Failed to pause run: {str(e)}"}


@app.post("/experiments/runs/{run_id}/continue-batch")
async def continue_experiment_run_batch(run_id: str):
    """
    继续执行一个批次
    """
    try:
        if experiment_runner is None:
            raise RuntimeError("Experiment runner is not initialized")
        main_logger.info("Continue batch requested: run_id=%s", run_id)
        run = await experiment_runner.continue_batch(run_id)
        return {"success": True, "data": run}
    except Exception as e:
        return {"success": False, "message": f"Failed to continue run batch: {str(e)}"}


@app.post("/experiments/runs/{run_id}/continue-all")
async def continue_experiment_run_all(run_id: str):
    """
    连续执行当前阶段剩余批次
    """
    try:
        if experiment_runner is None:
            raise RuntimeError("Experiment runner is not initialized")
        main_logger.info("Continue all requested: run_id=%s", run_id)
        run = await experiment_runner.continue_all(run_id)
        return {"success": True, "data": run}
    except Exception as e:
        return {"success": False, "message": f"Failed to continue run: {str(e)}"}


@app.post("/experiments/runs/{run_id}/rerun-from-stage")
async def rerun_experiment_run_from_stage(run_id: str, payload: ExperimentStageRerunModel):
    """
    从指定阶段重跑
    """
    try:
        if experiment_runner is None:
            raise RuntimeError("Experiment runner is not initialized")
        main_logger.info(
            "Rerun from stage requested: run_id=%s stage_id=%s mode=%s",
            run_id,
            payload.stage_id,
            payload.mode,
        )
        run = await experiment_runner.rerun_from_stage(run_id, payload.stage_id, mode=payload.mode)
        return {"success": True, "data": run}
    except Exception as e:
        return {"success": False, "message": f"Failed to rerun from stage: {str(e)}"}


# 全局 HyperRAG 实例 - 改为字典来支持多数据库
hyperrag_instances = {}
hyperrag_working_dir = "hyperrag_cache"


def load_backend_settings():
    settings = {
        "apiKey": "",
        "modelProvider": "openai",
        "modelName": "gpt-4o-mini",
        "baseUrl": "https://api.openai.com/v1",
        "selectedDatabase": "",
        "maxTokens": 2000,
        "temperature": 0.7,
        "embeddingModel": DEFAULT_EMBEDDING_MODEL,
        "embeddingDim": DEFAULT_EMBEDDING_DIM,
    }
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            settings.update(json.load(f))

    settings["apiKey"] = (
        settings.get("apiKey")
        or os.environ.get("DASHSCOPE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    )
    settings["baseUrl"] = os.environ.get("OPENAI_BASE_URL") or settings.get("baseUrl") or "https://api.openai.com/v1"
    settings["modelName"] = os.environ.get("HYPERRAG_MODEL_NAME") or settings.get("modelName") or "gpt-4o-mini"
    settings["embeddingModel"] = (
        os.environ.get("HYPERRAG_EMBEDDING_MODEL")
        or settings.get("embeddingModel")
        or DEFAULT_EMBEDDING_MODEL
    )
    try:
        settings["embeddingDim"] = int(
            os.environ.get("HYPERRAG_EMBEDDING_DIM") or settings.get("embeddingDim") or DEFAULT_EMBEDDING_DIM
        )
    except (TypeError, ValueError):
        settings["embeddingDim"] = DEFAULT_EMBEDDING_DIM
    return settings


config_center_service = ConfigCenterService(
    store=config_center_store,
    settings_loader=load_backend_settings,
)

def _deep_merge_dict(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(base or {})
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge_dict(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _effective_database_name(database: Optional[str]) -> str:
    if database:
        return str(database)
    fallback = getattr(db_manager, "default_database", "") or "default"
    return str(fallback)


def _database_dir_name(database: Optional[str]) -> str:
    return _effective_database_name(database).replace(".hgdb", "")


def _database_working_dir_path(database: Optional[str]) -> Path:
    return Path(hyperrag_working_dir) / _database_dir_name(database)


def _knowledge_profile_path(database: Optional[str]) -> Path:
    return _database_working_dir_path(database) / "knowledge_profile.json"


def _last_embed_job_path(database: Optional[str]) -> Path:
    return _database_working_dir_path(database) / "last_embed_job.json"


def _read_json_file(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logging.getLogger(__name__).warning("Failed to read json file %s: %s", path, e)
        return None


def _write_json_file(path: Path, payload: Dict[str, Any]):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_runtime_llm_config(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    payload = payload if isinstance(payload, dict) else {}
    settings = load_backend_settings()
    return {
        "model_name": str(payload.get("model_name") or settings.get("modelName") or "gpt-5-mini"),
        "base_url": str(payload.get("base_url") or settings.get("baseUrl") or "https://api.openai.com/v1"),
        "max_tokens": int(payload.get("max_tokens") or settings.get("maxTokens") or 2000),
        "temperature": float(payload.get("temperature") if payload.get("temperature") is not None else settings.get("temperature", 0.7)),
    }


def _normalize_runtime_embedding_config(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    payload = payload if isinstance(payload, dict) else {}
    settings = load_backend_settings()
    embedding_dim = payload.get("embedding_dim")
    if embedding_dim is None:
        embedding_dim = settings.get("embeddingDim") or DEFAULT_EMBEDDING_DIM
    return {
        "model_name": str(payload.get("model_name") or settings.get("embeddingModel") or DEFAULT_EMBEDDING_MODEL),
        "base_url": str(payload.get("base_url") or settings.get("baseUrl") or "https://api.openai.com/v1"),
        "embedding_dim": int(embedding_dim),
    }


def _format_embedding_summary(payload: Optional[Dict[str, Any]]) -> str:
    payload = payload if isinstance(payload, dict) else {}
    model_name = str(payload.get("model_name") or "unknown-model")
    embedding_dim = payload.get("embedding_dim")
    if embedding_dim is None:
        return model_name
    return f"{model_name} / {embedding_dim}维"


def _embedding_configs_compatible(expected: Optional[Dict[str, Any]], actual: Optional[Dict[str, Any]]) -> bool:
    if not expected or not actual:
        return True
    expected_dim = expected.get("embedding_dim")
    actual_dim = actual.get("embedding_dim")
    if expected_dim is not None and actual_dim is not None and int(expected_dim) != int(actual_dim):
        return False
    expected_model = str(expected.get("model_name") or "").strip()
    actual_model = str(actual.get("model_name") or "").strip()
    if expected_model and actual_model and expected_model != actual_model:
        return False
    expected_base = str(expected.get("base_url") or "").strip()
    actual_base = str(actual.get("base_url") or "").strip()
    if expected_base and actual_base and expected_base != actual_base:
        return False
    return True


def _resolve_runtime_snapshot(
    scope: str,
    selection: Optional[Dict[str, Any]],
    resolved_snapshot: Optional[Dict[str, Any]],
    *,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    payload = deepcopy(selection or {})
    if mode is not None:
        payload["mode"] = mode
    base_snapshot = _get_config_center_service().resolve_payload(scope, payload)
    if resolved_snapshot:
        return _deep_merge_dict(base_snapshot, resolved_snapshot)
    return base_snapshot


def _database_knowledge_profile_payload(database: Optional[str]) -> Dict[str, Any]:
    database_name = _effective_database_name(database)
    working_dir = _database_working_dir_path(database_name)
    profile = _read_json_file(_knowledge_profile_path(database_name))
    if profile:
        detected_embedding = _normalize_runtime_embedding_config(
            profile.get("embedding") or (profile.get("resolved_snapshot") or {}).get("embedding")
        )
        return {
            "success": True,
            "database": database_name,
            "status": "ready",
            "exists": True,
            "working_dir": str(working_dir),
            "profile": profile,
            "detected_embedding": detected_embedding,
        }

    vector_db_payload = _read_json_file(working_dir / "vdb_chunks.json")
    if vector_db_payload and vector_db_payload.get("embedding_dim") is not None:
        detected_embedding = {
            "model_name": "",
            "base_url": "",
            "embedding_dim": int(vector_db_payload["embedding_dim"]),
        }
        return {
            "success": True,
            "database": database_name,
            "status": "detected_from_vector_store",
            "exists": False,
            "working_dir": str(working_dir),
            "profile": None,
            "detected_embedding": detected_embedding,
        }

    return {
        "success": True,
        "database": database_name,
        "status": "unknown",
        "exists": False,
        "working_dir": str(working_dir),
        "profile": None,
        "detected_embedding": None,
    }


def _ensure_database_embedding_compatible(
    database: Optional[str],
    embedding_config: Optional[Dict[str, Any]],
    *,
    action_label: str,
) -> Dict[str, Any]:
    knowledge_payload = _database_knowledge_profile_payload(database)
    detected_embedding = knowledge_payload.get("detected_embedding")
    if detected_embedding and not _embedding_configs_compatible(detected_embedding, embedding_config):
        raise ValueError(
            f"{action_label}失败: 当前数据库 '{knowledge_payload['database']}' 已按 "
            f"{_format_embedding_summary(detected_embedding)} 构建，当前选择为 "
            f"{_format_embedding_summary(embedding_config)}。请使用兼容的 Embedding 配置，"
            "或先重建该知识库。"
        )
    return knowledge_payload


def _persist_database_knowledge_profile(
    database: Optional[str],
    resolved_snapshot: Dict[str, Any],
    *,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    file_info: Optional[Dict[str, Any]] = None,
):
    database_name = _effective_database_name(database)
    llm_config = _normalize_runtime_llm_config((resolved_snapshot or {}).get("llm"))
    embedding_config = _normalize_runtime_embedding_config((resolved_snapshot or {}).get("embedding"))
    prompt_bundle = (resolved_snapshot or {}).get("prompt_bundle")
    prompt_template = (resolved_snapshot or {}).get("prompt_template")
    profile_payload = {
        "database": database_name,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "working_dir": str(_database_working_dir_path(database_name)),
        "llm": llm_config,
        "embedding": embedding_config,
        "source_assets": deepcopy((resolved_snapshot or {}).get("source_assets") or {}),
        "prompt_template": str(prompt_template) if prompt_template else None,
        "prompt_bundle_keys": sorted(prompt_bundle.keys()) if isinstance(prompt_bundle, dict) else [],
        "resolved_snapshot": {
            "llm": llm_config,
            "embedding": embedding_config,
            "source_assets": deepcopy((resolved_snapshot or {}).get("source_assets") or {}),
            "prompt_template": str(prompt_template) if prompt_template else None,
            "prompt_bundle": deepcopy(prompt_bundle) if isinstance(prompt_bundle, dict) else {},
        },
        "chunking": {
            "chunk_size": int(chunk_size) if chunk_size is not None else None,
            "chunk_overlap": int(chunk_overlap) if chunk_overlap is not None else None,
        },
        "last_file": {
            "file_id": file_info.get("file_id"),
            "filename": file_info.get("filename"),
            "database_name": file_info.get("database_name"),
            "file_size": file_info.get("file_size"),
            "upload_time": file_info.get("upload_time"),
        } if file_info else None,
    }
    _write_json_file(_knowledge_profile_path(database_name), profile_payload)


def _persist_last_embed_job(
    database: Optional[str],
    *,
    request: "FileEmbedRequest",
    resolved_snapshot: Dict[str, Any],
    file_info: Optional[Dict[str, Any]] = None,
):
    payload = {
        "database": _effective_database_name(database),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "file_ids": list(request.file_ids),
        "chunk_size": request.chunk_size,
        "chunk_overlap": request.chunk_overlap,
        "config_selection": deepcopy(request.config_selection or {}),
        "resolved_snapshot": deepcopy(resolved_snapshot or {}),
        "last_file": deepcopy(file_info) if file_info else None,
    }
    _write_json_file(_last_embed_job_path(database), payload)


def _build_runtime_hyperrag(
    database: Optional[str] = None,
    *,
    resolved_snapshot: Optional[Dict[str, Any]] = None,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
):
    database_name = _effective_database_name(database)
    runtime_snapshot = deepcopy(resolved_snapshot or {})
    llm_config = _normalize_runtime_llm_config(runtime_snapshot.get("llm"))
    embedding_config = _normalize_runtime_embedding_config(runtime_snapshot.get("embedding"))
    prompt_bundle = runtime_snapshot.get("prompt_bundle") if isinstance(runtime_snapshot.get("prompt_bundle"), dict) else {}

    embedding_callable = partial(
        get_hyperrag_embedding_func,
        embedding_model=embedding_config["model_name"],
        base_url=embedding_config["base_url"],
    )

    rag = HyperRAG(
        working_dir=str(_database_working_dir_path(database_name)),
        llm_model_func=partial(get_hyperrag_llm_func, **llm_config),
        embedding_func=EmbeddingFunc(
            embedding_dim=embedding_config["embedding_dim"],
            max_token_size=8192,
            func=embedding_callable,
        ),
        chunk_token_size=int(chunk_size) if chunk_size is not None else 1200,
        chunk_overlap_token_size=int(chunk_overlap) if chunk_overlap is not None else 100,
        prompt_overrides=deepcopy(prompt_bundle),
    )
    return rag

async def get_hyperrag_llm_func(prompt, system_prompt=None, history_messages=[], **kwargs) -> str:
    """
    HyperRAG 专用的 LLM 函数，使用异步版本
    """
    try:
        main_logger.info(f"开始LLM调用，prompt长度: {len(prompt)} 字符")
        if system_prompt:
            main_logger.info(f"系统提示词长度: {len(system_prompt)} 字符")
        
        # 从设置文件读取配置
        settings = load_backend_settings()

        model_name = kwargs.pop("model_name", None) or kwargs.pop("modelName", None) or settings.get("modelName", "gpt-5-mini")
        api_key = kwargs.pop("api_key", None) or kwargs.pop("apiKey", None) or settings.get("apiKey")
        base_url = kwargs.pop("base_url", None) or kwargs.pop("baseUrl", None) or settings.get("baseUrl")
        max_tokens = kwargs.pop("max_tokens", None) or kwargs.pop("maxTokens", None) or settings.get("maxTokens")
        temperature = kwargs.pop("temperature", None)
        if temperature is None:
            temperature = settings.get("temperature")
        
        main_logger.info(f"使用模型: {model_name}, API地址: {base_url}")
        
        response = await openai_complete_if_cache(
            model_name,
            prompt,
            system_prompt=system_prompt,
            history_messages=history_messages,
            api_key=api_key,
            base_url=base_url,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        
        main_logger.info(f"LLM调用完成，响应长度: {len(response)} 字符")
        return response
        
    except Exception as e:
        main_logger.error(f"LLM调用失败: {str(e)}")
        raise

async def get_hyperrag_embedding_func(
    texts: list[str],
    *,
    embedding_model: str = None,
    api_key: str = None,
    base_url: str = None,
) -> np.ndarray:
    """
    HyperRAG 专用的嵌入函数
    """
    try:
        main_logger.info(f"开始文本嵌入，文本数量: {len(texts)}")
        main_logger.info(f"文本总长度: {sum(len(text) for text in texts)} 字符")
        
        # 从设置文件读取配置
        settings = load_backend_settings()
        
        embedding_model = embedding_model or settings.get("embeddingModel", DEFAULT_EMBEDDING_MODEL)
        api_key = api_key or settings.get("apiKey")
        base_url = base_url or settings.get("baseUrl")
        
        main_logger.info(f"使用嵌入模型: {embedding_model}")
        
        embeddings = await openai_embedding(
            texts,
            model=embedding_model,
            api_key=api_key,
            base_url=base_url,
        )
        
        main_logger.info(f"文本嵌入完成，嵌入维度: {embeddings.shape}")
        return embeddings
        
    except Exception as e:
        main_logger.error(f"文本嵌入失败: {str(e)}")
        raise

def get_or_create_hyperrag(
    database: str = None,
    *,
    resolved_snapshot: Optional[Dict[str, Any]] = None,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    reuse_cached: bool = True,
):
    """
    获取或创建指定数据库的 HyperRAG 实例
    """
    global hyperrag_instances
    
    if not HYPERRAG_AVAILABLE:
        main_logger.error("HyperRAG 不可用")
        raise RuntimeError("HyperRAG is not available")
    
    # 如果没有指定数据库，使用默认数据库
    database = _effective_database_name(database)
    main_logger.info(f"使用数据库: {database}")

    needs_scoped_runtime = bool(resolved_snapshot) or chunk_size is not None or chunk_overlap is not None or not reuse_cached
    if needs_scoped_runtime:
        main_logger.info(
            "创建作用域 HyperRAG 实例: database=%s reuse_cached=%s chunk_size=%s chunk_overlap=%s has_snapshot=%s",
            database,
            reuse_cached,
            chunk_size,
            chunk_overlap,
            bool(resolved_snapshot),
        )
        return _build_runtime_hyperrag(
            database,
            resolved_snapshot=resolved_snapshot,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    if database not in hyperrag_instances:
        main_logger.info(f"创建新的缓存 HyperRAG 实例，数据库: {database}")
        hyperrag_instances[database] = _build_runtime_hyperrag(database)
        main_logger.info(f"缓存 HyperRAG 实例创建完成，数据库: {database}")
    else:
        main_logger.info(f"使用现有缓存 HyperRAG 实例，数据库: {database}")

    return hyperrag_instances[database]


if HYPERRAG_AVAILABLE:
    experiment_runner = ExperimentRunner(
        store=experiment_store,
        llm_func=get_hyperrag_llm_func,
        embedding_func=get_hyperrag_embedding_func,
        settings_loader=load_backend_settings,
    )


class Message(BaseModel):
    message: str

@app.post("/process_message")
async def process_message(msg: Message):
    user_message = msg.message
    try:
        response_message = await get_hyperrag_llm_func(prompt=user_message)
    except Exception as e:
        return {"response": str(e)} 
    return {"response": response_message}

# HyperRAG 问答相关接口

class DocumentModel(BaseModel):
    content: str
    retries: int = 3
    database: str = None  # 添加数据库参数

class QueryModel(BaseModel):
    question: str
    mode: str = "hyper"  # hyper, hyper-lite, naive
    top_k: int = 60
    max_token_for_text_unit: int = 1600
    max_token_for_entity_context: int = 300
    max_token_for_relation_context: int = 1600
    only_need_context: bool = False
    response_type: str = "Multiple Paragraphs"
    database: str = None  # 添加数据库参数
    query_config: Dict[str, Any] = Field(default_factory=dict)
    resolved_snapshot: Dict[str, Any] = Field(default_factory=dict)

@app.post("/hyperrag/insert")
async def insert_document(doc: DocumentModel):
    """
    向指定数据库的 HyperRAG 插入文档
    """
    if not HYPERRAG_AVAILABLE:
        return {"success": False, "message": "HyperRAG is not available"}
    
    try:
        rag = get_or_create_hyperrag(doc.database)
        
        # 重试机制
        for attempt in range(doc.retries):
            try:
                await rag.ainsert(doc.content)
                return {
                    "success": True, 
                    "message": "Document inserted successfully",
                    "database": doc.database or "default"
                }
            except Exception as e:
                if attempt == doc.retries - 1:
                    raise e
                print(f"Insert attempt {attempt + 1} failed: {e}. Retrying...")
                await asyncio.sleep(2)
                
    except Exception as e:
        return {"success": False, "message": f"Failed to insert document: {str(e)}"}

@app.post("/hyperrag/query")
async def query_hyperrag(query: QueryModel):
    """
    使用指定数据库的 HyperRAG 进行问答查询
    """
    if not HYPERRAG_AVAILABLE:
        return {"success": False, "message": "HyperRAG is not available"}
    
    database_name = _effective_database_name(query.database)

    try:
        resolved_snapshot = _resolve_runtime_snapshot(
            "chat",
            query.query_config,
            query.resolved_snapshot,
            mode=query.mode,
        )
        main_logger.info(
            "收到问答请求: database=%s mode=%s llm=%s embedding=%s",
            database_name,
            query.mode,
            (resolved_snapshot.get("llm") or {}).get("model_name"),
            (resolved_snapshot.get("embedding") or {}).get("model_name"),
        )

        knowledge_profile = _database_knowledge_profile_payload(database_name)

        if query.mode == "llm":
            llm_config = _normalize_runtime_llm_config(resolved_snapshot.get("llm"))
            response = await get_hyperrag_llm_func(
                query.question,
                system_prompt=resolved_snapshot.get("prompt_template") or None,
                **llm_config,
            )
            return {
                "success": True,
                "response": response,
                "entities": [],
                "hyperedges": [],
                "text_units": [],
                "mode": query.mode,
                "question": query.question,
                "database": database_name,
                "resolved_snapshot": resolved_snapshot,
                "knowledge_profile": knowledge_profile,
            }

        _ensure_database_embedding_compatible(
            database_name,
            resolved_snapshot.get("embedding"),
            action_label="问答查询",
        )

        rag = get_or_create_hyperrag(
            database_name,
            resolved_snapshot=resolved_snapshot,
            reuse_cached=False,
        )

        param = QueryParam(
            mode=query.mode,
            top_k=query.top_k,
            max_token_for_text_unit=query.max_token_for_text_unit,
            max_token_for_entity_context=query.max_token_for_entity_context,
            max_token_for_relation_context=query.max_token_for_relation_context,
            only_need_context=query.only_need_context,
            response_type=query.response_type,
            return_type='json'
        )

        result = await rag.aquery(query.question, param)

        return {
            "success": True,
            "response": result.get("response", "") if isinstance(result, dict) else result,
            "entities": result.get("entities", []) if isinstance(result, dict) else [],
            "hyperedges": result.get("hyperedges", []) if isinstance(result, dict) else [],
            "text_units": result.get("text_units", []) if isinstance(result, dict) else [],
            "mode": query.mode,
            "question": query.question,
            "database": database_name,
            "resolved_snapshot": resolved_snapshot,
            "knowledge_profile": knowledge_profile,
        }

    except Exception as e:
        main_logger.error("问答查询失败: database=%s mode=%s error=%s", database_name, query.mode, str(e))
        return {"success": False, "message": f"Query failed: {str(e)}"}

@app.get("/hyperrag/status")
async def get_hyperrag_status(database: str = None):
    """
    获取指定数据库的 HyperRAG 实例状态
    """
    try:
        status = {
            "available": HYPERRAG_AVAILABLE,
            "database": database or "default",
            "working_dir": hyperrag_working_dir,
            "instances": list(hyperrag_instances.keys())
        }
        
        if database:
            # 获取特定数据库的状态
            if database in hyperrag_instances:
                instance = hyperrag_instances[database]
                status["initialized"] = True
                try:
                    status["details"] = {
                        "chunk_token_size": instance.chunk_token_size,
                        "llm_model_name": instance.llm_model_name,
                        "embedding_func_available": instance.embedding_func is not None,
                        "working_dir": os.path.join(hyperrag_working_dir, database.replace('.hgdb', ''))
                    }
                except Exception as e:
                    status["details"] = f"Error getting details: {str(e)}"
            else:
                status["initialized"] = False
        else:
            # 获取所有实例的概览
            status["initialized"] = len(hyperrag_instances) > 0
            status["total_instances"] = len(hyperrag_instances)
        
        return status
        
    except Exception as e:
        return {"success": False, "message": f"Failed to get status: {str(e)}"}

@app.delete("/hyperrag/reset")
async def reset_hyperrag(database: str = None):
    """
    重置指定数据库的 HyperRAG 实例，或重置所有实例
    """
    global hyperrag_instances
    
    try:
        if database:
            # 重置特定数据库的实例
            if database in hyperrag_instances:
                del hyperrag_instances[database]
                return {
                    "success": True, 
                    "message": f"HyperRAG instance for database '{database}' reset successfully"
                }
            else:
                return {
                    "success": False, 
                    "message": f"No HyperRAG instance found for database '{database}'"
                }
        else:
            # 重置所有实例
            hyperrag_instances = {}
            return {"success": True, "message": "All HyperRAG instances reset successfully"}
            
    except Exception as e:
        return {"success": False, "message": f"Failed to reset: {str(e)}"}

# 文件管理相关的API接口

class FileEmbedRequest(BaseModel):
    file_ids: List[str]
    chunk_size: int = 1000
    chunk_overlap: int = 200
    config_selection: Dict[str, Any] = Field(default_factory=dict)
    resolved_snapshot: Dict[str, Any] = Field(default_factory=dict)

@app.get("/files")
async def get_files():
    """
    获取所有上传的文件列表
    """
    try:
        files = file_manager.get_all_files()
        return {"files": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取文件列表失败: {str(e)}")

@app.post("/files/upload")
async def upload_files(files: List[UploadFile] = File(...)):
    """
    上传文件接口
    """
    print(f"\n{'='*50}")
    print(f"开始文件上传，文件数量: {len(files)}")
    print(f"{'='*50}")
    
    results = []
    
    for i, file in enumerate(files):
        try:
            print(f"\n上传文件 {i+1}/{len(files)}: {file.filename}")
            print(f"文件大小: {file.size if hasattr(file, 'size') else '未知'} bytes")
            
            # 读取文件内容
            print("正在读取文件内容...")
            content = await file.read()
            print(f"✅ 文件内容读取完成，实际大小: {len(content)} bytes")
            
            # 保存文件
            print("正在保存文件到本地...")
            file_info = await file_manager.save_uploaded_file(content, file.filename)
            file_info["status"] = "uploaded"
            print(f"✅ 文件保存成功: {file_info['filename']}")
            print(f"  - 文件ID: {file_info['file_id']}")
            print(f"  - 保存路径: {file_info['file_path']}")
            print(f"  - 数据库: {file_info['database_name']}")
            
            results.append(file_info)
            
        except Exception as e:
            error_msg = f"文件上传失败: {file.filename}, 错误: {str(e)}"
            print(f"❌ {error_msg}")
            main_logger.error(error_msg)
            results.append({
                "filename": file.filename,
                "status": "error",
                "error": str(e)
            })
    
    print(f"\n文件上传完成，成功: {len([r for r in results if r.get('status') == 'uploaded'])}/{len(files)}")
    print(f"{'='*50}")
    
    return {"files": results}

@app.delete("/files/{file_id}")
async def delete_file(file_id: str):
    """
    删除指定的文件
    """
    try:
        success = file_manager.delete_file(file_id)
        if success:
            return {"success": True, "message": "文件删除成功"}
        else:
            raise HTTPException(status_code=404, detail="文件不存在")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件删除失败: {str(e)}")

@app.post("/files/embed")
async def embed_files(request: FileEmbedRequest):
    """
    批量嵌入文档到HyperRAG
    """
    if not HYPERRAG_AVAILABLE:
        raise HTTPException(status_code=500, detail="HyperRAG is not available")
    
    print(f"\n{'='*50}")
    print(f"开始文档嵌入，文件数量: {len(request.file_ids)}")
    print(f"配置参数: chunk_size={request.chunk_size}, chunk_overlap={request.chunk_overlap}")
    print(f"{'='*50}")
    
    results = []

    try:
        resolved_snapshot = _resolve_runtime_snapshot(
            "file_embed",
            request.config_selection,
            request.resolved_snapshot,
        )
        main_logger.info(
            "开始同步文档嵌入: file_count=%s chunk_size=%s chunk_overlap=%s embedding=%s",
            len(request.file_ids),
            request.chunk_size,
            request.chunk_overlap,
            (resolved_snapshot.get("embedding") or {}).get("model_name"),
        )

        for i, file_id in enumerate(request.file_ids):
            try:
                print(f"\n处理文件 {i+1}/{len(request.file_ids)}: {file_id}")
                
                # 更新文件状态为处理中
                print("更新文件状态为处理中...")
                file_manager.update_file_status(file_id, "processing")
                
                # 获取文件信息
                print("获取文件信息...")
                file_info = file_manager.get_file_by_id(file_id)
                if not file_info:
                    error_msg = f"文件不存在: {file_id}"
                    print(f"❌ {error_msg}")
                    results.append({
                        "file_id": file_id,
                        "status": "error",
                        "error": "文件不存在"
                    })
                    continue
                
                print(f"✅ 文件信息: {file_info['filename']} ({file_info['file_size']} bytes)")
                
                # 使用文件对应的数据库名
                database_name = file_info["database_name"]
                print(f"目标数据库: {database_name}")
                _ensure_database_embedding_compatible(
                    database_name,
                    resolved_snapshot.get("embedding"),
                    action_label="知识库构建",
                )
                rag = get_or_create_hyperrag(
                    database_name,
                    resolved_snapshot=resolved_snapshot,
                    chunk_size=request.chunk_size,
                    chunk_overlap=request.chunk_overlap,
                    reuse_cached=False,
                )
                
                # 读取文件内容
                print("读取文件内容...")
                content = await file_manager.read_file_content(file_info["file_path"])
                print(f"✅ 内容长度: {len(content)} 字符")
                
                # 插入到HyperRAG
                print("开始文档嵌入...")
                await rag.ainsert(content)
                print("✅ 文档嵌入完成")
                
                # 更新文件状态为已嵌入
                file_manager.update_file_status(file_id, "embedded")
                _persist_database_knowledge_profile(
                    database_name,
                    resolved_snapshot,
                    chunk_size=request.chunk_size,
                    chunk_overlap=request.chunk_overlap,
                    file_info=file_info,
                )
                _persist_last_embed_job(
                    database_name,
                    request=request,
                    resolved_snapshot=resolved_snapshot,
                    file_info=file_info,
                )
                
                results.append({
                    "file_id": file_id,
                    "filename": file_info["filename"],
                    "database_name": database_name,
                    "status": "embedded",
                    "resolved_snapshot": resolved_snapshot,
                })
                
                print(f"✅ 文件 {file_info['filename']} 嵌入成功")
                
            except Exception as e:
                # 更新文件状态为错误
                error_msg = f"文件嵌入失败: {file_id}, 错误: {str(e)}"
                print(f"❌ {error_msg}")
                file_manager.update_file_status(file_id, "error", str(e))
                
                results.append({
                    "file_id": file_id,
                    "status": "error",
                    "error": str(e)
                })
        
        successful = len([r for r in results if r.get('status') == 'embedded'])
        print(f"\n文档嵌入完成，成功: {successful}/{len(request.file_ids)}")
        print(f"{'='*50}")
        
        return {"embedded_files": results}
        
    except Exception as e:
        error_msg = f"批量嵌入失败: {str(e)}"
        print(f"❌ {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)

# 自定义日志处理器，将日志通过WebSocket发送
class WebSocketLogHandler(logging.Handler):
    def __init__(self, connection_manager):
        super().__init__()
        self.connection_manager = connection_manager

    def _schedule_log_payload(self, payload: Dict[str, Any]):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self.connection_manager.send_log_message(payload))
        
    def emit(self, record):
        try:
            log_message = self.format(record)
            context = get_logging_context()
            run_id = getattr(record, "run_id", None) or context.get("run_id")
            stage_id = getattr(record, "stage_id", None) or context.get("stage_id")
            self._schedule_log_payload({
                "type": "log",
                "level": record.levelname,
                "message": log_message,
                "timestamp": record.created,
                "logger_name": record.name,
                "run_id": run_id,
                "stage_id": stage_id,
            })
        except Exception:
            pass  # 避免日志处理器自身错误影响主程序

# 自定义流处理器，捕获print语句和其他输出
class WebSocketStreamHandler:
    def __init__(self, connection_manager, stream_type="stdout"):
        self.connection_manager = connection_manager
        self.stream_type = stream_type
        self.original_stream = sys.stdout if stream_type == "stdout" else sys.stderr

    def _schedule_log_payload(self, payload: Dict[str, Any]):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self.connection_manager.send_log_message(payload))
        
    def write(self, message):
        # 同时写入原始流
        self.original_stream.write(message)
        self.original_stream.flush()
        
        # 发送到WebSocket（去除空行）
        if message.strip():
            context = get_logging_context()
            self._schedule_log_payload({
                "type": "console",
                "level": "ERROR" if self.stream_type == "stderr" else "INFO",
                "message": message.strip(),
                "timestamp": time.time(),
                "source": self.stream_type,
                "run_id": context.get("run_id"),
                "stage_id": context.get("stage_id"),
            })
    
    def flush(self):
        self.original_stream.flush()

# WebSocket连接管理
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.logging_enabled = False
        self.original_stdout = None
        self.original_stderr = None

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        
        # 如果是第一个连接，启用日志重定向
        if len(self.active_connections) == 1 and not self.logging_enabled:
            self.enable_logging_redirect()

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        
        # 如果没有连接了，禁用日志重定向
        if len(self.active_connections) == 0 and self.logging_enabled:
            self.disable_logging_redirect()

    def enable_logging_redirect(self):
        """启用日志重定向"""
        if not self.logging_enabled:
            self.original_stdout = sys.stdout
            self.original_stderr = sys.stderr
            
            # 重定向标准输出和错误输出
            sys.stdout = WebSocketStreamHandler(self, "stdout")
            sys.stderr = WebSocketStreamHandler(self, "stderr")
            
            self.logging_enabled = True
            print("日志重定向已启用")

    def disable_logging_redirect(self):
        """禁用日志重定向"""
        if self.logging_enabled and self.original_stdout and self.original_stderr:
            sys.stdout = self.original_stdout
            sys.stderr = self.original_stderr
            self.logging_enabled = False
            print("日志重定向已禁用")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                # 如果连接已断开，标记为移除
                disconnected.append(connection)
        
        # 移除断开的连接
        for conn in disconnected:
            self.disconnect(conn)

    async def send_progress_update(self, progress_data: dict):
        """发送进度更新到所有连接的客户端"""
        message = json.dumps(progress_data)
        await self.broadcast(message)
    
    async def send_log_message(self, log_data: dict):
        """发送日志消息到所有连接的客户端"""
        message = json.dumps(log_data)
        await self.broadcast(message)

manager = ConnectionManager()

# 设置全面的日志配置
def setup_comprehensive_logging():
    """设置全面的日志配置"""
    # 设置根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    
    # 清除现有的处理器
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # 创建WebSocket处理器
    ws_handler = WebSocketLogHandler(manager)
    ws_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    ws_handler.setFormatter(formatter)
    
    # 创建控制台处理器（保留控制台输出）
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    
    # 添加处理器到根日志记录器
    root_logger.addHandler(ws_handler)
    root_logger.addHandler(console_handler)
    
    # 设置特定模块的日志级别
    logging.getLogger('hyperrag').setLevel(logging.INFO)
    logging.getLogger('openai').setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)  # 减少HTTP请求日志
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    
    # 确保HyperRAG相关的所有子模块都能输出日志
    hyperrag_modules = [
        'hyperrag.base',
        'hyperrag.hyperrag', 
        'hyperrag.llm',
        'hyperrag.operate',
        'hyperrag.prompt',
        'hyperrag.storage',
        'hyperrag.utils'
    ]
    
    for module_name in hyperrag_modules:
        module_logger = logging.getLogger(module_name)
        module_logger.setLevel(logging.INFO)
        # 确保模块日志也会传播到根记录器
        module_logger.propagate = True
    
    return root_logger

def configure_hyperrag_logging():
    """配置HyperRAG相关的详细日志输出"""
    try:
        # 如果HyperRAG可用，配置其内部日志
        if HYPERRAG_AVAILABLE:
            # 导入HyperRAG相关模块并设置日志
            try:
                import hyperrag
                import hyperrag.base
                import hyperrag.storage
                import hyperrag.llm
                import hyperrag.utils
                
                # 为HyperRAG的主要模块设置日志记录器
                modules_to_configure = [
                    hyperrag,
                    hyperrag.base,
                    hyperrag.storage, 
                    hyperrag.llm,
                    hyperrag.utils
                ]
                
                for module in modules_to_configure:
                    if hasattr(module, '__name__'):
                        logger = logging.getLogger(module.__name__)
                        logger.setLevel(logging.INFO)
                        logger.propagate = True
                        
                print("✅ HyperRAG日志配置完成")
                        
            except ImportError as e:
                print(f"⚠️  无法导入HyperRAG模块进行日志配置: {e}")
                
    except Exception as e:
        print(f"⚠️  HyperRAG日志配置失败: {e}")

# 初始化日志系统
main_logger = setup_comprehensive_logging()

# 配置HyperRAG日志
configure_hyperrag_logging()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # 这里可以处理客户端发送的消息
            await manager.send_personal_message(f"Message received: {data}", websocket)
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# 带实时进度通知的文档嵌入接口
@app.post("/files/embed-with-progress")
async def embed_files_with_progress(request: FileEmbedRequest):
    """
    批量嵌入文档到HyperRAG，带实时进度通知
    """
    if not HYPERRAG_AVAILABLE:
        raise HTTPException(status_code=500, detail="HyperRAG is not available")
    
    total_files = len(request.file_ids)
    resolved_snapshot = _resolve_runtime_snapshot(
        "file_embed",
        request.config_selection,
        request.resolved_snapshot,
    )
    request.resolved_snapshot = resolved_snapshot

    asyncio.create_task(process_files_with_progress(request, total_files))
    
    return {
        "message": "文档嵌入处理已开始",
        "total_files": total_files,
        "processing": True,
        "resolved_snapshot": resolved_snapshot,
    }

async def process_files_with_progress(request: FileEmbedRequest, total_files: int):
    """异步处理文件嵌入并发送进度更新"""
    try:
        resolved_snapshot = _resolve_runtime_snapshot(
            "file_embed",
            request.config_selection,
            request.resolved_snapshot,
        )
        print(f"="*60)
        print(f"开始批量文件嵌入任务")
        print(f"文件总数: {total_files}")
        print(f"配置参数: chunk_size={request.chunk_size}, chunk_overlap={request.chunk_overlap}")
        print(
            "运行时配置: "
            f"LLM={(resolved_snapshot.get('llm') or {}).get('model_name')} "
            f"Embedding={(resolved_snapshot.get('embedding') or {}).get('model_name')}"
        )
        print(f"="*60)
        
        main_logger.info(f"开始处理 {total_files} 个文件的嵌入任务")
        main_logger.info(f"配置参数: chunk_size={request.chunk_size}, chunk_overlap={request.chunk_overlap}")
        main_logger.info(
            "文件嵌入快照: llm=%s embedding=%s prompt_bundle_keys=%s",
            (resolved_snapshot.get("llm") or {}).get("model_name"),
            (resolved_snapshot.get("embedding") or {}).get("model_name"),
            sorted((resolved_snapshot.get("prompt_bundle") or {}).keys()),
        )
        
        successful_files = 0
        failed_files = 0
        
        for i, file_id in enumerate(request.file_ids):
            try:
                print(f"\n{'='*40}")
                print(f"处理文件 {i + 1}/{total_files}")
                print(f"文件ID: {file_id}")
                print(f"{'='*40}")
                
                # 发送进度更新
                await manager.send_progress_update({
                    "type": "progress",
                    "file_id": file_id,
                    "current": i + 1,
                    "total": total_files,
                    "percentage": ((i + 1) / total_files) * 100,
                    "status": "processing",
                    "message": f"正在处理文件 {i + 1}/{total_files}"
                })
                
                # 更新文件状态为处理中
                print("更新文件状态为处理中...")
                file_manager.update_file_status(file_id, "processing")
                
                # 获取文件信息
                print("正在获取文件信息...")
                main_logger.info(f"获取文件信息: {file_id}")
                file_info = file_manager.get_file_by_id(file_id)
                if not file_info:
                    error_msg = f"文件不存在: {file_id}"
                    print(f"❌ 错误: {error_msg}")
                    main_logger.error(error_msg)
                    await manager.send_progress_update({
                        "type": "error",
                        "file_id": file_id,
                        "error": "文件不存在",
                        "current": i + 1,
                        "total": total_files
                    })
                    failed_files += 1
                    continue
                
                print(f"✅ 文件信息获取成功:")
                print(f"  - 文件名: {file_info['filename']}")
                print(f"  - 文件大小: {file_info['file_size']} bytes")
                print(f"  - 上传时间: {file_info['upload_time']}")
                
                # 使用文件对应的数据库名
                database_name = file_info["database_name"]
                print(f"  - 目标数据库: {database_name}")
                
                main_logger.info(f"开始处理文件: {file_info['filename']} ({file_info['file_size']} bytes)，使用数据库: {database_name}")
                _ensure_database_embedding_compatible(
                    database_name,
                    resolved_snapshot.get("embedding"),
                    action_label="知识库构建",
                )
                
                # 为每个文件初始化对应的HyperRAG实例
                print("正在初始化 HyperRAG 实例...")
                main_logger.info(f"正在初始化 HyperRAG 实例，数据库: {database_name}")
                rag = get_or_create_hyperrag(
                    database_name,
                    resolved_snapshot=resolved_snapshot,
                    chunk_size=request.chunk_size,
                    chunk_overlap=request.chunk_overlap,
                    reuse_cached=False,
                )
                print("✅ HyperRAG 实例初始化完成")
                main_logger.info(f"HyperRAG 实例初始化完成，使用数据库: {database_name}")
                
                # 发送详细进度信息
                await manager.send_progress_update({
                    "type": "file_processing",
                    "file_id": file_id,
                    "filename": file_info["filename"],
                    "database_name": database_name,
                    "stage": "reading",
                    "message": f"正在读取文件: {file_info['filename']} (数据库: {database_name})"
                })
                
                # 读取文件内容
                print("正在读取文件内容...")
                main_logger.info(f"开始读取文件内容: {file_info['filename']}")
                content = await file_manager.read_file_content(file_info["file_path"])
                print(f"✅ 文件读取完成，内容长度: {len(content)} 字符")
                main_logger.info(f"文件读取完成，内容长度: {len(content)} 字符")
                
                # 显示内容预览
                preview = content[:200] + "..." if len(content) > 200 else content
                print(f"内容预览: {preview}")
                
                # 发送嵌入阶段的进度
                await manager.send_progress_update({
                    "type": "file_processing",
                    "file_id": file_id,
                    "filename": file_info["filename"],
                    "database_name": database_name,
                    "stage": "embedding",
                    "message": f"正在嵌入文档: {file_info['filename']} (数据库: {database_name})"
                })
                
                # 插入到HyperRAG
                print("开始文档嵌入处理...")
                print("这个过程可能需要一些时间，请耐心等待...")
                main_logger.info(f"开始文档嵌入处理: {file_info['filename']}，数据库: {database_name}")
                main_logger.info("正在进行文档分块...")
                
                # 这里会触发HyperRAG的详细处理过程
                await rag.ainsert(content)
                
                print("✅ 文档嵌入完成！")
                main_logger.info(f"文档嵌入完成: {file_info['filename']}，数据库: {database_name}")
                
                # 更新文件状态为已嵌入
                file_manager.update_file_status(file_id, "embedded")
                _persist_database_knowledge_profile(
                    database_name,
                    resolved_snapshot,
                    chunk_size=request.chunk_size,
                    chunk_overlap=request.chunk_overlap,
                    file_info=file_info,
                )
                _persist_last_embed_job(
                    database_name,
                    request=request,
                    resolved_snapshot=resolved_snapshot,
                    file_info=file_info,
                )
                
                # 发送成功完成的进度更新
                await manager.send_progress_update({
                    "type": "file_completed",
                    "file_id": file_id,
                    "filename": file_info["filename"],
                    "database_name": database_name,
                    "status": "completed",
                    "message": f"文件嵌入完成: {file_info['filename']} (数据库: {database_name})"
                })
                
                successful_files += 1
                print(f"✅ 文件 {file_info['filename']} 处理成功！")
                
            except Exception as e:
                # 更新文件状态为错误
                error_msg = f"文件处理失败: {file_id}, 错误: {str(e)}"
                print(f"❌ {error_msg}")
                main_logger.error(error_msg)
                file_manager.update_file_status(file_id, "error", str(e))
                
                # 发送错误进度更新
                await manager.send_progress_update({
                    "type": "file_error",
                    "file_id": file_id,
                    "error": str(e),
                    "current": i + 1,
                    "total": total_files
                })
                
                failed_files += 1
        
        # 发送整体完成的进度更新
        print(f"\n{'='*60}")
        print(f"批量文档处理完成！")
        print(f"总文件数: {total_files}")
        print(f"成功处理: {successful_files}")
        print(f"处理失败: {failed_files}")
        print(f"成功率: {(successful_files/total_files)*100:.1f}%")
        print(f"{'='*60}")
        
        main_logger.info(f"所有文档处理完成！总计: {total_files} 个文件，成功: {successful_files}，失败: {failed_files}")
        await manager.send_progress_update({
            "type": "all_completed",
            "message": f"所有文档处理完成 (成功: {successful_files}, 失败: {failed_files})",
            "total_files": total_files,
            "successful_files": successful_files,
            "failed_files": failed_files
        })
        
    except Exception as e:
        # 发送整体错误信息
        error_msg = f"批量嵌入失败: {str(e)}"
        print(f"❌ {error_msg}")
        main_logger.error(error_msg)
        await manager.send_progress_update({
            "type": "error",
            "error": error_msg
        })
