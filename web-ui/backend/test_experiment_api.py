import sys
import tempfile
import time
import types
import unittest
import importlib.machinery
import json
import asyncio
import logging
from pathlib import Path

from fastapi.testclient import TestClient


BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def install_test_stubs():
    fake_numpy = types.ModuleType("numpy")
    fake_numpy.ndarray = list
    fake_numpy.__spec__ = importlib.machinery.ModuleSpec("numpy", loader=None)
    sys.modules["numpy"] = fake_numpy

    fake_db = types.ModuleType("db")
    fake_db.__spec__ = importlib.machinery.ModuleSpec("db", loader=None)

    class DummyDB:
        all_v = []
        all_e = []

    class DummyDBManager:
        default_database = ""

        def list_databases(self):
            return []

        def get_database(self, database=None):
            _ = database
            return DummyDB()

    fake_db.db_manager = DummyDBManager()
    fake_db.get_hypergraph = lambda database=None: {"vertices": {}, "edges": {}}
    fake_db.getFrequentVertices = lambda database=None, page=None, page_size=None: []
    fake_db.get_vertices = lambda database=None, page=None, page_size=None: []
    fake_db.get_hyperedges = lambda database=None, page=None, page_size=None: []
    fake_db.get_vertice = lambda vertex_id, database=None: {}
    fake_db.get_vertice_neighbor = lambda vertex_id, database=None: {"vertices": {}, "edges": {}}
    fake_db.get_hyperedge_neighbor_server = lambda hyperedge_id, database=None: {"vertices": {}, "edges": {}}
    fake_db.add_vertex = lambda vertex_id, payload, database=None: payload
    fake_db.add_hyperedge = lambda vertices, payload, database=None: payload
    fake_db.delete_vertex = lambda vertex_id, database=None: True
    fake_db.delete_hyperedge = lambda vertices, database=None: True
    fake_db.update_vertex = lambda vertex_id, payload, database=None: payload
    fake_db.update_hyperedge = lambda vertices, payload, database=None: payload
    fake_db.get_hyperedge_detail = lambda vertices, database=None: {}
    sys.modules["db"] = fake_db

    fake_file_manager_module = types.ModuleType("file_manager")
    fake_file_manager_module.file_manager = object()
    fake_file_manager_module.__spec__ = importlib.machinery.ModuleSpec("file_manager", loader=None)
    sys.modules["file_manager"] = fake_file_manager_module

    fake_hyperrag = types.ModuleType("hyperrag")
    fake_hyperrag.__spec__ = importlib.machinery.ModuleSpec("hyperrag", loader=None)
    fake_hyperrag.__path__ = []

    class FakeQueryParam:
        def __init__(self, mode=None, return_type=None, **kwargs):
            self.mode = mode
            self.return_type = return_type
            for key, value in kwargs.items():
                setattr(self, key, value)

    class FakeHyperRAG:
        def __init__(self, working_dir, llm_model_func=None, embedding_func=None, **kwargs):
            self.working_dir = Path(working_dir)
            self.working_dir.mkdir(parents=True, exist_ok=True)
            self.llm_model_func = llm_model_func
            self.embedding_func = embedding_func
            self.extra_kwargs = kwargs

        async def ainsert(self, contexts):
            marker = self.working_dir / "insert_log.txt"
            with open(marker, "a", encoding="utf-8") as f:
                if isinstance(contexts, str):
                    contexts = [contexts]
                for context in contexts:
                    f.write(context.replace("\n", " ") + "\n")

        async def aquery(self, question, query_param=None):
            return {
                "response": f"api-answer::{question}",
                "mode": getattr(query_param, "mode", None),
                "entities": [{"entity_name": "Alpha"}],
                "hyperedges": [{"keywords": "beta"}],
                "text_units": [{"content": "context"}],
            }

    fake_hyperrag.HyperRAG = FakeHyperRAG
    fake_hyperrag.QueryParam = FakeQueryParam
    sys.modules["hyperrag"] = fake_hyperrag

    fake_utils = types.ModuleType("hyperrag.utils")
    fake_utils.__spec__ = importlib.machinery.ModuleSpec("hyperrag.utils", loader=None)

    class FakeEmbeddingFunc:
        def __init__(self, embedding_dim=None, max_token_size=None, func=None):
            self.embedding_dim = embedding_dim
            self.max_token_size = max_token_size
            self.func = func

    fake_utils.EmbeddingFunc = FakeEmbeddingFunc
    sys.modules["hyperrag.utils"] = fake_utils

    fake_llm_module = types.ModuleType("hyperrag.llm")
    fake_llm_module.__spec__ = importlib.machinery.ModuleSpec("hyperrag.llm", loader=None)
    fake_base_module = types.ModuleType("hyperrag.base")
    fake_base_module.__spec__ = importlib.machinery.ModuleSpec("hyperrag.base", loader=None)
    fake_storage_module = types.ModuleType("hyperrag.storage")
    fake_storage_module.__spec__ = importlib.machinery.ModuleSpec("hyperrag.storage", loader=None)

    async def openai_embedding(texts, **kwargs):
        _ = (texts, kwargs)
        return []

    async def openai_complete_if_cache(model_name, prompt, **kwargs):
        _ = (model_name, prompt, kwargs)
        return '{"Question": "接口测试问题"}'

    fake_llm_module.openai_embedding = openai_embedding
    fake_llm_module.openai_complete_if_cache = openai_complete_if_cache
    fake_hyperrag.base = fake_base_module
    fake_hyperrag.storage = fake_storage_module
    fake_hyperrag.llm = fake_llm_module
    fake_hyperrag.utils = fake_utils
    sys.modules["hyperrag.base"] = fake_base_module
    sys.modules["hyperrag.storage"] = fake_storage_module
    sys.modules["hyperrag.llm"] = fake_llm_module


install_test_stubs()

import main as main_module
from config_center_service import ConfigCenterService
from config_center_store import ConfigCenterStore
from experiment_runner import ExperimentRunner
from experiment_store import ExperimentStore
from logging_context import scoped_logging_context


async def fake_llm(prompt, **kwargs):
    _ = (prompt, kwargs)
    if "Overall Winner" in prompt and "Answer 1:" in prompt and "Answer 2:" in prompt:
        return json.dumps(
            {
                "Comprehensiveness": {"Winner": "Answer 1", "Explanation": "A"},
                "Empowerment": {"Winner": "Answer 1", "Explanation": "A"},
                "Accuracy": {"Winner": "Answer 1", "Explanation": "A"},
                "Relevance": {"Winner": "Answer 1", "Explanation": "A"},
                "Coherence": {"Winner": "Answer 1", "Explanation": "A"},
                "Clarity": {"Winner": "Answer 1", "Explanation": "A"},
                "Logical": {"Winner": "Answer 1", "Explanation": "A"},
                "Flexibility": {"Winner": "Answer 1", "Explanation": "A"},
                "Overall Winner": "Answer 1",
            }
        )
    if "Comprehensiveness" in prompt and "Readability" in prompt and "Return valid JSON only" in prompt:
        return json.dumps(
            {
                "Comprehensiveness": {"Explanation": "good", "Level": 4, "Score": 82},
                "Diversity": {"Explanation": "good", "Level": 4, "Score": 78},
                "Empowerment": {"Explanation": "good", "Level": 4, "Score": 80},
                "Logical": {"Explanation": "good", "Level": 4, "Score": 84},
                "Readability": {"Explanation": "good", "Level": 4, "Score": 86},
            }
        )
    return '{"Question": "接口测试问题"}'


async def fake_embedding(texts):
    _ = texts
    return []


def fake_settings_loader():
    return {"embeddingDim": 8}


class DummyFileManager:
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.records = {}

    def add_file(self, *, file_id: str, filename: str, database_name: str, content: str):
        path = self.base_dir / f"{file_id}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.records[file_id] = {
            "file_id": file_id,
            "filename": filename,
            "database_name": database_name,
            "file_path": str(path),
            "file_size": len(content),
            "upload_time": "2026-04-08T00:00:00",
            "status": "uploaded",
            "error_message": None,
        }

    def get_file_by_id(self, file_id: str):
        return self.records.get(file_id)

    def update_file_status(self, file_id: str, status: str, error_message: str = None):
        if file_id in self.records:
            self.records[file_id]["status"] = status
            self.records[file_id]["error_message"] = error_message

    async def read_file_content(self, file_path: str):
        return Path(file_path).read_text(encoding="utf-8")

    def get_all_files(self):
        return list(self.records.values())

    def delete_file(self, file_id: str):
        self.records.pop(file_id, None)
        return True


class ExperimentApiTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = ExperimentStore(Path(self.temp_dir.name) / "experiment_data")
        self.config_store = ConfigCenterStore(Path(self.temp_dir.name) / "config_data")
        self.config_service = ConfigCenterService(self.config_store, fake_settings_loader)
        self.runner = ExperimentRunner(
            store=self.store,
            llm_func=fake_llm,
            embedding_func=fake_embedding,
            settings_loader=fake_settings_loader,
        )
        main_module.experiment_store = self.store
        main_module.experiment_runner = self.runner
        main_module.config_center_store = self.config_store
        main_module.config_center_service = self.config_service
        main_module.hyperrag_working_dir = str(Path(self.temp_dir.name) / "hyperrag_cache")
        main_module.hyperrag_instances = {}
        self.file_manager = DummyFileManager(Path(self.temp_dir.name) / "uploaded_files")
        main_module.file_manager = self.file_manager
        self.client = TestClient(main_module.app)

    def tearDown(self):
        self.client.close()
        self.temp_dir.cleanup()

    def wait_for_run(self, run_id: str, *, status: str, current_stage: str, timeout_s: float = 3.0):
        deadline = time.time() + timeout_s
        last_payload = None
        while time.time() < deadline:
            response = self.client.get(f"/experiments/runs/{run_id}")
            self.assertEqual(response.status_code, 200)
            last_payload = response.json()
            if (
                last_payload.get("status") == status
                and last_payload.get("current_stage") == current_stage
            ):
                return last_payload
            time.sleep(0.05)
        self.fail(f"Run {run_id} did not reach {status}/{current_stage}. Last payload: {last_payload}")

    def create_dataset_with_upload(self, source_type: str = "jsonl", filename: str = "sample.jsonl", content: bytes = b'{"context":"alpha"}\n'):
        create_response = self.client.post(
            "/experiments/datasets",
            json={
                "name": "API Dataset",
                "mode": "reproduce",
                "source_type": source_type,
                "description": "api integration dataset",
                "tags": ["api"],
            },
        )
        self.assertEqual(create_response.status_code, 200)
        dataset = create_response.json()["data"]

        upload_response = self.client.post(
            f"/experiments/datasets/{dataset['dataset_id']}/upload",
            files=[("files", (filename, content, "application/octet-stream"))],
        )
        self.assertEqual(upload_response.status_code, 200)
        return dataset["dataset_id"], upload_response.json()["dataset"]

    def test_dataset_run_and_overview_flow(self):
        templates_response = self.client.get("/experiments/templates")
        self.assertEqual(templates_response.status_code, 200)
        self.assertGreaterEqual(len(templates_response.json()), 1)

        dataset_id, dataset_detail = self.create_dataset_with_upload(
            content=b'{"context":"alpha"}\n{"context":"beta"}\n{"context":"gamma"}\n'
        )
        self.assertEqual(dataset_detail["file_count"], 1)
        self.assertEqual(dataset_detail["status"], "raw_uploaded")

        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "API Run",
                "config_snapshot": {
                    "build_batch_size": 1,
                    "question_target_count": 2,
                    "question_batch_size": 1,
                    "response_batch_size": 1,
                    "answer_modes": ["hyper"],
                    "question_stage": 1,
                    "auto_continue": False,
                },
            },
        )
        self.assertEqual(run_response.status_code, 200)
        run_id = run_response.json()["data"]["run_id"]

        overview_response = self.client.get("/experiments/overview")
        self.assertEqual(overview_response.status_code, 200)
        overview = overview_response.json()
        self.assertEqual(overview["dataset_count"], 1)
        self.assertEqual(overview["run_count"], 1)

        runs_response = self.client.get("/experiments/runs")
        self.assertEqual(runs_response.status_code, 200)
        self.assertEqual(runs_response.json()[0]["run_id"], run_id)
        self.assertEqual(runs_response.json()[0]["dataset_file_count"], 1)

    def test_run_detail_includes_resolved_stage_config(self):
        dataset_id, _ = self.create_dataset_with_upload()
        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Config Detail Run",
                "config_snapshot": {
                    "build_batch_size": 2,
                    "chunk_size": 256,
                    "question_target_count": 3,
                    "answer_modes": ["hyper"],
                },
            },
        )
        self.assertEqual(run_response.status_code, 200)
        run_id = run_response.json()["data"]["run_id"]

        detail_response = self.client.get(f"/experiments/runs/{run_id}")
        self.assertEqual(detail_response.status_code, 200)
        payload = detail_response.json()
        stage_map = {stage["stage_id"]: stage for stage in payload["stages"]}

        self.assertIn("resolved_runtime_settings", payload)
        self.assertIn("resolved_stage_configs", payload)
        self.assertEqual(
            payload["resolved_stage_configs"]["04_knowledge_build"]["params"]["batch_size"],
            2,
        )
        self.assertEqual(
            payload["resolved_stage_configs"]["04_knowledge_build"]["params"]["chunk_token_size"],
            256,
        )
        self.assertTrue(stage_map["05_question_generation"]["config_editable"])
        self.assertIn("prompt_template", stage_map["05_question_generation"]["config"])

    def test_config_center_endpoints_support_crud_and_resolve(self):
        list_response = self.client.get("/config-center/llm-profiles")
        self.assertEqual(list_response.status_code, 200)
        self.assertGreaterEqual(len(list_response.json()), 1)

        create_response = self.client.post(
            "/config-center/prompt-profiles",
            json={
                "profile_id": "prompt_question_custom_api",
                "payload": {
                    "name": "Custom Question Prompt",
                    "profile_type": "single_template",
                    "target_family": "experiment_question_generation",
                    "target_keys": ["05_question_generation"],
                    "template": "Question Prompt: {context}",
                },
            },
        )
        self.assertEqual(create_response.status_code, 200)
        self.assertEqual(create_response.json()["data"]["prompt_profile_id"], "prompt_question_custom_api")

        defaults_response = self.client.put(
            "/config-center/defaults",
            json={
                "default_prompt_bindings": {
                    "05_question_generation": "prompt_question_custom_api"
                }
            },
        )
        self.assertEqual(defaults_response.status_code, 200)
        self.assertEqual(
            defaults_response.json()["data"]["default_prompt_bindings"]["05_question_generation"],
            "prompt_question_custom_api",
        )

        resolve_response = self.client.post(
            "/config-center/resolve",
            json={
                "scope": "experiment_run",
                "payload": {
                    "base_profile_selection": {},
                    "config_snapshot": {
                        "build_batch_size": 2
                    },
                },
            },
        )
        self.assertEqual(resolve_response.status_code, 200)
        resolved = resolve_response.json()["data"]
        self.assertEqual(
            resolved["stage_configs"]["05_question_generation"]["prompt_template"],
            "Question Prompt: {context}",
        )
        self.assertEqual(resolved["runtime_settings"]["embedding"]["embedding_dim"], 8)

    def test_create_run_can_copy_base_profiles_into_snapshot(self):
        dataset_id, _ = self.create_dataset_with_upload()

        llm_response = self.client.post(
            "/config-center/llm-profiles",
            json={
                "profile_id": "llm_profile_api_custom",
                "payload": {
                    "name": "API LLM Custom",
                    "provider": "openai",
                    "model_name": "qwen-plus",
                    "base_url": "https://example.invalid/v1",
                    "max_tokens": 4096,
                    "temperature": 0.2,
                },
            },
        )
        self.assertEqual(llm_response.status_code, 200)

        embedding_response = self.client.post(
            "/config-center/embedding-profiles",
            json={
                "profile_id": "embedding_profile_api_custom",
                "payload": {
                    "name": "API Embedding Custom",
                    "provider": "openai-compatible",
                    "model_name": "text-embedding-v3",
                    "base_url": "https://example.invalid/v1",
                    "embedding_dim": 1024,
                },
            },
        )
        self.assertEqual(embedding_response.status_code, 200)

        prompt_response = self.client.post(
            "/config-center/prompt-profiles",
            json={
                "profile_id": "prompt_question_custom_run",
                "payload": {
                    "name": "Run Question Prompt",
                    "profile_type": "single_template",
                    "target_family": "experiment_question_generation",
                    "target_keys": ["05_question_generation"],
                    "template": "Run prompt: {context}",
                },
            },
        )
        self.assertEqual(prompt_response.status_code, 200)

        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Profile Run",
                "base_profile_selection": {
                    "llm_profile_id": "llm_profile_api_custom",
                    "embedding_profile_id": "embedding_profile_api_custom",
                    "prompt_bindings": {
                        "05_question_generation": "prompt_question_custom_run"
                    },
                },
                "config_snapshot": {
                    "build_batch_size": 3
                },
            },
        )
        self.assertEqual(run_response.status_code, 200)
        payload = run_response.json()["data"]
        self.assertEqual(payload["resolved_runtime_settings"]["llm"]["model_name"], "qwen-plus")
        self.assertEqual(payload["resolved_runtime_settings"]["embedding"]["embedding_dim"], 1024)
        self.assertEqual(
            payload["resolved_stage_configs"]["05_question_generation"]["prompt_template"],
            "Run prompt: {context}",
        )
        self.assertEqual(
            payload["resolved_stage_configs"]["04_knowledge_build"]["params"]["batch_size"],
            3,
        )

    def test_query_api_returns_runtime_snapshot_and_knowledge_profile(self):
        database_name = "demo-db"
        working_dir = Path(main_module.hyperrag_working_dir) / database_name
        working_dir.mkdir(parents=True, exist_ok=True)
        (working_dir / "knowledge_profile.json").write_text(
            json.dumps(
                {
                    "database": database_name,
                    "embedding": {
                        "model_name": "text-embedding-3-small",
                        "base_url": "https://api.openai.com/v1",
                        "embedding_dim": 8,
                    }
                }
            ),
            encoding="utf-8",
        )

        response = self.client.post(
            "/hyperrag/query",
            json={
                "question": "alpha?",
                "mode": "hyper",
                "database": database_name,
                "query_config": {
                    "embedding_profile_id": "embedding_default_builtin",
                },
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["response"], "api-answer::alpha?")
        self.assertEqual(payload["resolved_snapshot"]["embedding"]["embedding_dim"], 8)
        self.assertEqual(payload["knowledge_profile"]["status"], "ready")
        self.assertEqual(payload["knowledge_profile"]["profile"]["database"], database_name)

    def test_query_api_blocks_incompatible_embedding_profile(self):
        database_name = "mismatch-db"
        working_dir = Path(main_module.hyperrag_working_dir) / database_name
        working_dir.mkdir(parents=True, exist_ok=True)
        (working_dir / "knowledge_profile.json").write_text(
            json.dumps(
                {
                    "database": database_name,
                    "embedding": {
                        "model_name": "text-embedding-3-small",
                        "base_url": "https://api.openai.com/v1",
                        "embedding_dim": 16,
                    }
                }
            ),
            encoding="utf-8",
        )

        response = self.client.post(
            "/hyperrag/query",
            json={
                "question": "alpha?",
                "mode": "hyper",
                "database": database_name,
                "query_config": {
                    "embedding_profile_id": "embedding_default_builtin",
                },
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["success"])
        self.assertIn("已按", payload["message"])

    def test_embed_files_persists_knowledge_profile_and_last_job(self):
        self.file_manager.add_file(
            file_id="file-1",
            filename="alpha.txt",
            database_name="alpha-db",
            content="alpha beta gamma",
        )

        response = self.client.post(
            "/files/embed",
            json={
                "file_ids": ["file-1"],
                "chunk_size": 256,
                "chunk_overlap": 32,
                "config_selection": {
                    "llm_profile_id": "llm_default_builtin",
                    "embedding_profile_id": "embedding_default_builtin",
                    "prompt_profile_id": "prompt_hyperrag_insert_builtin",
                },
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["embedded_files"][0]["status"], "embedded")

        knowledge_profile_path = Path(main_module.hyperrag_working_dir) / "alpha-db" / "knowledge_profile.json"
        last_job_path = Path(main_module.hyperrag_working_dir) / "alpha-db" / "last_embed_job.json"
        self.assertTrue(knowledge_profile_path.exists())
        self.assertTrue(last_job_path.exists())

        knowledge_profile = json.loads(knowledge_profile_path.read_text(encoding="utf-8"))
        self.assertEqual(knowledge_profile["chunking"]["chunk_size"], 256)
        self.assertEqual(knowledge_profile["embedding"]["embedding_dim"], 8)
        self.assertEqual(knowledge_profile["last_file"]["file_id"], "file-1")

        knowledge_profile_response = self.client.get("/hyperrag/databases/alpha-db/knowledge-profile")
        self.assertEqual(knowledge_profile_response.status_code, 200)
        knowledge_profile_payload = knowledge_profile_response.json()
        self.assertEqual(knowledge_profile_payload["status"], "ready")
        self.assertEqual(knowledge_profile_payload["profile"]["database"], "alpha-db")

    def test_patch_stage_config_endpoint_updates_stage_snapshot(self):
        dataset_id, _ = self.create_dataset_with_upload()
        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Patch Config Run",
                "config_snapshot": {},
            },
        )
        self.assertEqual(run_response.status_code, 200)
        run_id = run_response.json()["data"]["run_id"]

        patch_response = self.client.patch(
            f"/experiments/runs/{run_id}/stages/05_question_generation/config",
            json={
                "config": {
                    "params": {
                        "question_stage": 3,
                        "question_target_count": 12,
                        "batch_size": 4,
                        "reference_window_size": 2,
                    },
                    "model": {
                        "model_name": "qwen-plus",
                        "base_url": "https://example.invalid/v1",
                        "max_tokens": 4096,
                        "temperature": 0.3,
                    },
                    "prompt_template": "Edited prompt: {context}",
                }
            },
        )
        self.assertEqual(patch_response.status_code, 200)
        payload = patch_response.json()["data"]
        stage_map = {stage["stage_id"]: stage for stage in payload["stages"]}
        question_config = stage_map["05_question_generation"]["config"]

        self.assertEqual(question_config["params"]["question_stage"], 3)
        self.assertEqual(question_config["params"]["question_target_count"], 12)
        self.assertEqual(question_config["model"]["model_name"], "qwen-plus")
        self.assertEqual(question_config["prompt_template"], "Edited prompt: {context}")

    def test_websocket_log_handler_enriches_payload_with_run_context(self):
        class FakeConnectionManager:
            def __init__(self):
                self.messages = []

            async def send_log_message(self, payload):
                self.messages.append(payload)

        async def exercise():
            manager = FakeConnectionManager()
            handler = main_module.WebSocketLogHandler(manager)
            handler.setFormatter(logging.Formatter('%(message)s'))
            record = logging.LogRecord(
                name='root',
                level=logging.INFO,
                pathname=__file__,
                lineno=1,
                msg='context aware log',
                args=(),
                exc_info=None,
            )
            with scoped_logging_context(run_id='run_ctx', stage_id='04_knowledge_build'):
                handler.emit(record)
                await asyncio.sleep(0)
            return manager.messages

        messages = asyncio.run(exercise())
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["run_id"], 'run_ctx')
        self.assertEqual(messages[0]["stage_id"], '04_knowledge_build')
        self.assertEqual(messages[0]["message"], 'context aware log')

    def test_invalid_source_type_returns_http_400(self):
        response = self.client.post(
            "/experiments/datasets",
            json={
                "name": "Invalid Dataset",
                "mode": "reproduce",
                "source_type": "pdf",
                "description": "",
                "tags": [],
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unsupported source_type 'pdf'", response.json()["detail"])

    def test_upload_rejects_mismatched_suffix(self):
        create_response = self.client.post(
            "/experiments/datasets",
            json={
                "name": "TXT Dataset",
                "mode": "reproduce",
                "source_type": "txt",
                "description": "",
                "tags": [],
            },
        )
        dataset_id = create_response.json()["data"]["dataset_id"]

        response = self.client.post(
            f"/experiments/datasets/{dataset_id}/upload",
            files=[("files", ("wrong.jsonl", b'{"context":"x"}\n', "application/json"))],
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("not supported for source_type 'txt'", response.json()["detail"])

    def test_start_run_without_files_returns_error_and_keeps_run_pending(self):
        create_dataset_response = self.client.post(
            "/experiments/datasets",
            json={
                "name": "Empty Dataset",
                "mode": "reproduce",
                "source_type": "jsonl",
                "description": "",
                "tags": [],
            },
        )
        dataset_id = create_dataset_response.json()["data"]["dataset_id"]
        create_run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Empty Run",
                "config_snapshot": {},
            },
        )
        run_id = create_run_response.json()["data"]["run_id"]

        start_response = self.client.post(f"/experiments/runs/{run_id}/start")
        self.assertEqual(start_response.status_code, 200)
        self.assertFalse(start_response.json()["success"])
        self.assertIn("Please upload files before starting the run", start_response.json()["message"])

        run_state = self.client.get(f"/experiments/runs/{run_id}").json()
        self.assertEqual(run_state["status"], "PENDING")
        self.assertEqual(run_state["dataset_file_count"], 0)
        step1 = next(stage for stage in run_state["stages"] if stage["stage_id"] == "01_dataset_import")
        self.assertEqual(step1["status"], "PENDING")

    def test_run_control_endpoints_execute_batched_pipeline(self):
        dataset_id, _ = self.create_dataset_with_upload(
            content=b'{"context":"alpha"}\n{"context":"beta"}\n{"context":"gamma"}\n'
        )
        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Control Run",
                "config_snapshot": {
                    "build_batch_size": 1,
                    "question_target_count": 2,
                    "question_batch_size": 1,
                    "response_batch_size": 1,
                    "answer_modes": ["hyper"],
                    "question_stage": 1,
                    "auto_continue": False,
                },
            },
        )
        run_id = run_response.json()["data"]["run_id"]

        start_response = self.client.post(f"/experiments/runs/{run_id}/start")
        self.assertEqual(start_response.status_code, 200)
        run_state = self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="04_knowledge_build")
        step1 = next(stage for stage in run_state["stages"] if stage["stage_id"] == "04_knowledge_build")
        self.assertEqual(step1["batch_done"], 1)

        continue_all_step1 = self.client.post(f"/experiments/runs/{run_id}/continue-all")
        self.assertEqual(continue_all_step1.status_code, 200)
        run_state = self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="05_question_generation")
        step1 = next(stage for stage in run_state["stages"] if stage["stage_id"] == "04_knowledge_build")
        step2 = next(stage for stage in run_state["stages"] if stage["stage_id"] == "05_question_generation")
        self.assertEqual(step1["status"], "SUCCESS")
        self.assertEqual(step2["status"], "WAITING_APPROVAL")

        continue_all_step2 = self.client.post(f"/experiments/runs/{run_id}/continue-all")
        self.assertEqual(continue_all_step2.status_code, 200)
        run_state = self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="06_answer_generation")
        step2 = next(stage for stage in run_state["stages"] if stage["stage_id"] == "05_question_generation")
        step3 = next(stage for stage in run_state["stages"] if stage["stage_id"] == "06_answer_generation")
        self.assertEqual(step2["status"], "SUCCESS")
        self.assertEqual(step3["status"], "WAITING_APPROVAL")

    def test_run_can_finish_eval_and_summary_stages(self):
        dataset_id, _ = self.create_dataset_with_upload(
            content=b'{"context":"alpha"}\n{"context":"beta"}\n{"context":"gamma"}\n'
        )
        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Eval Run",
                "config_snapshot": {
                    "build_batch_size": 1,
                    "question_target_count": 2,
                    "question_batch_size": 1,
                    "response_batch_size": 1,
                    "answer_modes": ["hyper", "naive"],
                    "question_stage": 1,
                    "auto_continue": False,
                    "eval_batch_size": 2,
                },
            },
        )
        run_id = run_response.json()["data"]["run_id"]

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/start").status_code, 200)
        self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="04_knowledge_build")

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/continue-all").status_code, 200)
        self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="05_question_generation")

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/continue-all").status_code, 200)
        self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="06_answer_generation")

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/continue-all").status_code, 200)
        self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="07_scoring_evaluation")

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/continue-all").status_code, 200)
        self.wait_for_run(run_id, status="WAITING_APPROVAL", current_stage="08_selection_evaluation")

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/continue-all").status_code, 200)
        run_state = self.wait_for_run(run_id, status="SUCCESS", current_stage=None)

        artifact_names = {artifact["name"] for artifact in run_state["artifacts"]}
        self.assertIn("07_scoring_summary.json", artifact_names)
        self.assertIn("08_selection_summary.json", artifact_names)
        self.assertIn("09_run_summary.json", artifact_names)

        preview_response = self.client.get(f"/experiments/runs/{run_id}/artifacts/09_run_summary.json")
        self.assertEqual(preview_response.status_code, 200)
        preview_payload = preview_response.json()
        self.assertEqual(preview_payload["content_type"], "json")
        self.assertEqual(preview_payload["content"]["best_mode_by_scoring"], "hyper")

        overview_response = self.client.get("/experiments/overview")
        self.assertEqual(overview_response.status_code, 200)
        overview = overview_response.json()
        self.assertEqual(overview["evaluated_run_count"], 1)
        self.assertEqual(overview["dominant_best_mode"], "hyper")
        self.assertEqual(overview["recent_results"][0]["run_id"], run_id)
        self.assertEqual(overview["recent_results"][0]["best_mode_by_scoring"], "hyper")

    def test_rerun_from_stage_endpoint_resets_late_stages_only(self):
        dataset_id, _ = self.create_dataset_with_upload(
            content=(
                b'{"input":"What law governs the agreement?","context":"This agreement is governed by California law.","answers":["California law"]}\n'
                b'{"input":"Who approves the merger?","context":"The board of directors approves the merger.","answers":["The board of directors"]}\n'
            )
        )
        run_response = self.client.post(
            "/experiments/runs",
            json={
                "dataset_id": dataset_id,
                "template_id": "paper_reproduce",
                "name": "Rerun From Stage Run",
                "config_snapshot": {
                    "build_batch_size": 1,
                    "response_batch_size": 1,
                    "answer_modes": ["hyper", "naive"],
                    "eval_batch_size": 1,
                    "auto_continue": True,
                },
            },
        )
        self.assertEqual(run_response.status_code, 200)
        run_id = run_response.json()["data"]["run_id"]

        self.assertEqual(self.client.post(f"/experiments/runs/{run_id}/start").status_code, 200)
        run_state = self.wait_for_run(run_id, status="SUCCESS", current_stage=None)
        artifact_names = {artifact["name"] for artifact in run_state["artifacts"]}
        self.assertIn("07_scoring_summary.json", artifact_names)
        self.assertIn("08_selection_summary.json", artifact_names)
        self.assertIn("09_run_summary.json", artifact_names)

        rerun_response = self.client.post(
            f"/experiments/runs/{run_id}/rerun-from-stage",
            json={"stage_id": "07_scoring_evaluation", "mode": "continue_all"},
        )
        self.assertEqual(rerun_response.status_code, 200)
        self.assertTrue(rerun_response.json()["success"])

        rerun_state = self.wait_for_run(
            run_id,
            status="WAITING_APPROVAL",
            current_stage="08_selection_evaluation",
        )
        stage_map = {stage["stage_id"]: stage for stage in rerun_state["stages"]}
        artifact_names = {artifact["name"] for artifact in rerun_state["artifacts"]}
        working_dir = Path(rerun_state["paths"]["root"]) / "hyperrag_workdir"

        self.assertEqual(stage_map["07_scoring_evaluation"]["status"], "SUCCESS")
        self.assertEqual(stage_map["08_selection_evaluation"]["status"], "WAITING_APPROVAL")
        self.assertEqual(stage_map["09_result_summary"]["status"], "PENDING")
        self.assertIn("07_scoring_summary.json", artifact_names)
        self.assertNotIn("08_selection_summary.json", artifact_names)
        self.assertNotIn("09_run_summary.json", artifact_names)
        self.assertTrue(working_dir.exists())


if __name__ == "__main__":
    unittest.main()
