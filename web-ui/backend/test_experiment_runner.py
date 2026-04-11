import asyncio
import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


fake_hyperrag = types.ModuleType("hyperrag")
fake_hyperrag.__spec__ = importlib.machinery.ModuleSpec("hyperrag", loader=None)


class FakeQueryParam:
    def __init__(self, mode=None, return_type=None, **kwargs):
        self.mode = mode
        self.return_type = return_type
        for key, value in kwargs.items():
            setattr(self, key, value)


class FakeHyperRAG:
    insert_sleep_s = 0.0
    require_existing_working_dir = False
    moderation_block_substrings = set()

    def __init__(self, working_dir, llm_model_func=None, embedding_func=None, **kwargs):
        self.working_dir = Path(working_dir)
        self.llm_model_func = llm_model_func
        self.embedding_func = embedding_func
        if self.require_existing_working_dir and not self.working_dir.exists():
            raise FileNotFoundError(2, "No such file or directory", str(self.working_dir / "HyperRAG.log"))
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.extra_kwargs = kwargs

    async def ainsert(self, contexts):
        if self.insert_sleep_s:
            await asyncio.sleep(self.insert_sleep_s)
        marker = self.working_dir / "insert_log.txt"
        with open(marker, "a", encoding="utf-8") as f:
            if isinstance(contexts, str):
                contexts = [contexts]
            for context in contexts:
                if any(token in context for token in self.moderation_block_substrings):
                    raise Exception(
                        "Error code: 400 - {'error': {'message': 'Input data may contain inappropriate content.', "
                        "'type': 'data_inspection_failed', 'code': 'data_inspection_failed'}}"
                    )
                f.write(context.replace("\n", " ") + "\n")

    async def aquery(self, question, query_param=None):
        return {
            "response": f"fake-answer::{question}",
            "mode": getattr(query_param, "mode", None),
            "entities": [],
            "hyperedges": [],
            "text_units": [],
        }


fake_hyperrag.HyperRAG = FakeHyperRAG
fake_hyperrag.QueryParam = FakeQueryParam

fake_utils = types.ModuleType("hyperrag.utils")
fake_utils.__spec__ = importlib.machinery.ModuleSpec("hyperrag.utils", loader=None)


class FakeEmbeddingFunc:
    def __init__(self, embedding_dim=None, max_token_size=None, func=None):
        self.embedding_dim = embedding_dim
        self.max_token_size = max_token_size
        self.func = func


fake_utils.EmbeddingFunc = FakeEmbeddingFunc

_original_hyperrag = sys.modules.get("hyperrag")
_original_hyperrag_utils = sys.modules.get("hyperrag.utils")
sys.modules["hyperrag"] = fake_hyperrag
sys.modules["hyperrag.utils"] = fake_utils

import experiment_runner as experiment_runner_module
experiment_runner_module = importlib.reload(experiment_runner_module)

if _original_hyperrag is not None:
    sys.modules["hyperrag"] = _original_hyperrag
else:
    sys.modules.pop("hyperrag", None)

if _original_hyperrag_utils is not None:
    sys.modules["hyperrag.utils"] = _original_hyperrag_utils
else:
    sys.modules.pop("hyperrag.utils", None)

ExperimentRunner = experiment_runner_module.ExperimentRunner
from experiment_store import ExperimentStore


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
    return '{"Question": "测试问题"}'


async def fake_embedding(texts):
    _ = texts
    return []


def load_settings():
    return {
        "modelName": "gpt-5-mini",
        "baseUrl": "https://api.openai.com/v1",
        "maxTokens": 2000,
        "temperature": 0.7,
        "embeddingModel": "text-embedding-3-small",
        "embeddingDim": 8,
    }


class ExperimentRunnerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = ExperimentStore(Path(self.temp_dir.name) / "experiment_data")
        self.runner = ExperimentRunner(self.store, fake_llm, fake_embedding, load_settings)
        FakeHyperRAG.insert_sleep_s = 0.0
        FakeHyperRAG.require_existing_working_dir = False
        FakeHyperRAG.moderation_block_substrings = set()

    async def asyncTearDown(self):
        self.temp_dir.cleanup()

    async def wait_for_run(self, run_id: str):
        while run_id in self.runner.active_tasks:
            await asyncio.sleep(0.05)

    def create_dataset_with_jsonl(self, name: str, contexts: list[str]):
        dataset = self.store.create_dataset(name, source_type="jsonl")
        raw_path = Path(dataset["paths"]["raw"]) / "sample.jsonl"
        raw_path.write_text(
            "\n".join([f'{{"context": "{context}"}}' for context in contexts]),
            encoding="utf-8",
        )
        self.store.add_dataset_file(
            dataset["dataset_id"],
            filename="sample.jsonl",
            saved_path=raw_path,
            size_bytes=raw_path.stat().st_size,
            file_type="jsonl",
        )
        return dataset

    def create_dataset_with_items(self, name: str, items: list[dict]):
        dataset = self.store.create_dataset(name, source_type="jsonl")
        raw_path = Path(dataset["paths"]["raw"]) / "sample.jsonl"
        raw_path.write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in items),
            encoding="utf-8",
        )
        self.store.add_dataset_file(
            dataset["dataset_id"],
            filename="sample.jsonl",
            saved_path=raw_path,
            size_bytes=raw_path.stat().st_size,
            file_type="jsonl",
        )
        return dataset

    async def test_start_run_without_uploaded_files_is_blocked_before_pipeline(self):
        dataset = self.store.create_dataset("empty-dataset", source_type="jsonl")
        run = self.store.create_run(dataset["dataset_id"], "paper_reproduce", "empty-run", {})

        with self.assertRaisesRegex(ValueError, "Please upload files before starting the run"):
            await self.runner.start_run(run["run_id"], mode="auto")

        run_state = self.store.get_run(run["run_id"])
        stage_state = self.store.get_stage(run["run_id"], "01_dataset_import")
        self.assertEqual(run_state["status"], "PENDING")
        self.assertEqual(stage_state["status"], "PENDING")
        self.assertTrue(
            any("Please upload files before starting the run" in log["message"] for log in run_state["logs"])
        )

    async def test_get_run_detail_exposes_resolved_stage_configuration(self):
        dataset = self.create_dataset_with_jsonl("config-detail", ["alpha"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "config-detail-run",
            {
                "build_batch_size": 2,
                "chunk_size": 256,
                "chunk_overlap": 24,
                "question_target_count": 3,
                "question_batch_size": 2,
                "answer_modes": ["hyper"],
                "auto_continue": False,
            },
        )

        detail = self.runner.get_run_detail(run["run_id"])
        stage_map = {stage["stage_id"]: stage for stage in detail["stages"]}

        self.assertIn("resolved_runtime_settings", detail)
        self.assertIn("resolved_stage_configs", detail)
        self.assertEqual(
            detail["resolved_stage_configs"]["04_knowledge_build"]["params"]["batch_size"],
            2,
        )
        self.assertEqual(
            detail["resolved_stage_configs"]["04_knowledge_build"]["params"]["chunk_token_size"],
            256,
        )
        self.assertEqual(
            detail["resolved_stage_configs"]["05_question_generation"]["params"]["question_target_count"],
            3,
        )
        self.assertTrue(stage_map["05_question_generation"]["config_editable"])
        self.assertEqual(stage_map["05_question_generation"]["config_edit_scope"], "full")
        self.assertIn("prompt_template", stage_map["05_question_generation"]["config"])

    async def test_default_answer_modes_include_llm_naive_graph_hyper(self):
        dataset = self.create_dataset_with_jsonl("default-answer-modes", ["alpha"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "default-answer-modes-run",
            {},
        )

        detail = self.runner.get_run_detail(run["run_id"])
        answer_stage = detail["resolved_stage_configs"]["06_answer_generation"]

        self.assertEqual(
            answer_stage["params"]["answer_modes"],
            ["llm", "naive", "graph", "hyper"],
        )

    async def test_update_stage_configuration_supports_pending_stage_override(self):
        dataset = self.create_dataset_with_jsonl("config-update", ["alpha"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "config-update-run",
            {"auto_continue": False},
        )

        updated = self.runner.update_stage_configuration(
            run["run_id"],
            "04_knowledge_build",
            {
                "params": {
                    "batch_size": 3,
                    "chunk_token_size": 512,
                    "chunk_overlap_token_size": 64,
                },
                "model": {
                    "model_name": "qwen-plus",
                    "base_url": "https://example.invalid/v1",
                    "max_tokens": 4096,
                    "temperature": 0.2,
                },
                "embedding": {
                    "model_name": "text-embedding-v3",
                    "base_url": "https://example.invalid/v1",
                    "embedding_dim": 1024,
                },
            },
        )

        stage_map = {stage["stage_id"]: stage for stage in updated["stages"]}
        build_config = stage_map["04_knowledge_build"]["config"]
        snapshot = self.store.get_run(run["run_id"])["config_snapshot"]

        self.assertEqual(build_config["params"]["batch_size"], 3)
        self.assertEqual(build_config["params"]["chunk_token_size"], 512)
        self.assertEqual(build_config["model"]["model_name"], "qwen-plus")
        self.assertEqual(build_config["embedding"]["embedding_dim"], 1024)
        self.assertEqual(snapshot["build_batch_size"], 3)
        self.assertEqual(snapshot["chunk_size"], 512)
        self.assertEqual(snapshot["chunk_overlap"], 64)

    async def test_update_stage_configuration_limits_started_stage_scope(self):
        dataset = self.create_dataset_with_jsonl("config-limited", ["alpha"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "config-limited-run",
            {"auto_continue": False},
        )
        self.store.update_stage(
            run["run_id"],
            "05_question_generation",
            {"status": "WAITING_APPROVAL"},
        )
        self.store.update_run(
            run["run_id"],
            {"status": "WAITING_APPROVAL", "current_stage": "05_question_generation"},
        )

        updated = self.runner.update_stage_configuration(
            run["run_id"],
            "05_question_generation",
            {
                "prompt_template": "Custom prompt: {context}",
                "model": {"model_name": "qwen-max"},
            },
        )
        stage_map = {stage["stage_id"]: stage for stage in updated["stages"]}
        self.assertEqual(
            stage_map["05_question_generation"]["config"]["prompt_template"],
            "Custom prompt: {context}",
        )
        self.assertEqual(
            stage_map["05_question_generation"]["config"]["model"]["model_name"],
            "qwen-max",
        )

        with self.assertRaisesRegex(ValueError, "仅允许修改"):
            self.runner.update_stage_configuration(
                run["run_id"],
                "05_question_generation",
                {"params": {"batch_size": 9}},
            )

    async def test_only_one_heavy_run_can_execute_at_once(self):
        dataset1 = self.create_dataset_with_jsonl("run-1", ["a", "b"])
        dataset2 = self.create_dataset_with_jsonl("run-2", ["c", "d"])
        run1 = self.store.create_run(dataset1["dataset_id"], "paper_reproduce", "run-1", {"build_batch_size": 1})
        run2 = self.store.create_run(dataset2["dataset_id"], "paper_reproduce", "run-2", {"build_batch_size": 1})

        FakeHyperRAG.insert_sleep_s = 0.2
        await self.runner.start_run(run1["run_id"], mode="auto")
        while run1["run_id"] not in self.runner.active_tasks:
            await asyncio.sleep(0.01)

        with self.assertRaisesRegex(ValueError, "only supports one heavy run at a time"):
            await self.runner.start_run(run2["run_id"], mode="auto")

        await self.wait_for_run(run1["run_id"])

    async def test_auto_start_stops_after_first_step1_batch(self):
        dataset = self.create_dataset_with_jsonl("step1-batched", ["a", "b", "c"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "step1-batched-run",
            {
                "build_batch_size": 1,
                "question_target_count": 1,
                "question_batch_size": 1,
                "response_batch_size": 1,
                "answer_modes": ["hyper"],
                "auto_continue": False,
            },
        )

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        step1_state = self.store.get_stage(run["run_id"], "04_knowledge_build")
        self.assertEqual(run_state["status"], "WAITING_APPROVAL")
        self.assertEqual(run_state["current_stage"], "04_knowledge_build")
        self.assertEqual(step1_state["status"], "WAITING_APPROVAL")
        self.assertEqual(step1_state["batch_done"], 1)
        self.assertEqual(step1_state["batch_total"], 3)

    async def test_knowledge_build_ensures_workdir_before_hyperrag_init(self):
        dataset = self.create_dataset_with_jsonl("workdir-required", ["a", "b"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "workdir-required-run",
            {
                "build_batch_size": 1,
                "question_target_count": 1,
                "question_batch_size": 1,
                "response_batch_size": 1,
                "answer_modes": ["hyper"],
                "auto_continue": False,
            },
        )

        FakeHyperRAG.require_existing_working_dir = True
        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        step1_state = self.store.get_stage(run["run_id"], "04_knowledge_build")
        working_dir = Path(run_state["paths"]["root"]) / "hyperrag_workdir"

        self.assertTrue(working_dir.exists())
        self.assertEqual(run_state["status"], "WAITING_APPROVAL")
        self.assertEqual(run_state["current_stage"], "04_knowledge_build")
        self.assertEqual(step1_state["status"], "WAITING_APPROVAL")
        self.assertEqual(step1_state["batch_done"], 1)

    async def test_knowledge_build_skips_single_context_when_content_moderation_hits(self):
        dataset = self.create_dataset_with_jsonl("moderation-fallback", ["safe-a", "blocked-content", "safe-c"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "moderation-fallback-run",
            {
                "build_batch_size": 3,
                "question_target_count": 1,
                "question_batch_size": 1,
                "response_batch_size": 1,
                "answer_modes": ["hyper"],
                "auto_continue": False,
            },
        )

        FakeHyperRAG.moderation_block_substrings = {"blocked-content"}
        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        step1_state = self.store.get_stage(run["run_id"], "04_knowledge_build")
        insert_log = (Path(run["paths"]["root"]) / "hyperrag_workdir" / "insert_log.txt").read_text(encoding="utf-8")

        self.assertEqual(run_state["status"], "SUCCESS")
        self.assertIsNone(run_state["current_stage"])
        self.assertEqual(step1_state["status"], "SUCCESS")
        self.assertEqual(step1_state["batch_done"], 1)
        self.assertEqual(step1_state["metrics"]["last_batch_success_count"], 2)
        self.assertEqual(step1_state["metrics"]["last_batch_failed_count"], 1)
        self.assertEqual(step1_state["metrics"]["failed_count"], 1)
        self.assertEqual(len(step1_state["failed_items"]), 1)
        self.assertEqual(step1_state["failed_items"][0]["index"], 1)
        self.assertEqual(step1_state["failed_items"][0]["error_code"], "data_inspection_failed")
        self.assertIn("blocked-content", step1_state["failed_items"][0]["context_preview"])
        self.assertIn("safe-a", insert_log)
        self.assertIn("safe-c", insert_log)
        self.assertNotIn("blocked-content\n", insert_log)
        self.assertTrue(
            any("fallback to single-item insert" in log["message"] for log in run_state["logs"])
        )

    async def test_retry_resets_stage4_and_downstream_outputs_when_embedding_profile_changes(self):
        dataset = self.create_dataset_with_jsonl("embedding-reset", ["alpha", "beta"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "embedding-reset-run",
            {
                "build_batch_size": 1,
                "question_target_count": 2,
                "question_batch_size": 1,
                "response_batch_size": 1,
                "answer_modes": ["hyper"],
                "auto_continue": False,
            },
        )

        self.store.update_stage(run["run_id"], "01_dataset_import", {"status": "SUCCESS"})
        self.store.update_stage(run["run_id"], "02_normalization", {"status": "SUCCESS"})
        self.store.update_stage(run["run_id"], "03_context_dedup", {"status": "SUCCESS"})
        self.store.update_stage(
            run["run_id"],
            "04_knowledge_build",
            {"status": "FAILED", "error_message": "Embedding dim mismatch"},
        )
        self.store.update_stage(
            run["run_id"],
            "05_question_generation",
            {"status": "SUCCESS", "artifact_ids": ["05_questions.json"]},
        )
        self.store.update_run(run["run_id"], {"status": "FAILED", "current_stage": "04_knowledge_build"})

        artifacts_dir = Path(run["paths"]["artifacts"])
        unique_contexts_path = artifacts_dir / "03_unique_contexts.json"
        unique_contexts_path.parent.mkdir(parents=True, exist_ok=True)
        unique_contexts_path.write_text(json.dumps(["alpha", "beta"]), encoding="utf-8")
        questions_path = artifacts_dir / "05_questions.json"
        questions_path.parent.mkdir(parents=True, exist_ok=True)
        questions_path.write_text('["stale question"]\n', encoding="utf-8")

        working_dir = Path(run["paths"]["root"]) / "hyperrag_workdir"
        working_dir.mkdir(parents=True, exist_ok=True)
        (working_dir / "embedding_profile.json").write_text(
            json.dumps(
                {
                    "embedding_model": "text-embedding-3-small",
                    "embedding_dim": 1536,
                    "base_url": "https://api.openai.com/v1",
                }
            ),
            encoding="utf-8",
        )
        (working_dir / "vdb_chunks.json").write_text(
            json.dumps({"embedding_dim": 1536, "data": [], "matrix": ""}),
            encoding="utf-8",
        )

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        step1_state = self.store.get_stage(run["run_id"], "04_knowledge_build")
        step2_state = self.store.get_stage(run["run_id"], "05_question_generation")
        profile = json.loads((working_dir / "embedding_profile.json").read_text(encoding="utf-8"))

        self.assertEqual(run_state["status"], "WAITING_APPROVAL")
        self.assertEqual(step1_state["status"], "WAITING_APPROVAL")
        self.assertEqual(step1_state["batch_done"], 1)
        self.assertEqual(step2_state["status"], "PENDING")
        self.assertEqual(step2_state["artifact_ids"], [])
        self.assertFalse(questions_path.exists())
        self.assertFalse((working_dir / "vdb_chunks.json").exists())
        self.assertEqual(profile["embedding_dim"], 8)
        self.assertTrue(
            any("embedding profile changed" in log["message"] for log in run_state["logs"])
        )

    async def test_hyperrag_llm_wrapper_allows_internal_max_tokens_override(self):
        seen = {}

        async def recorder_llm(prompt, **kwargs):
            seen["prompt"] = prompt
            seen["kwargs"] = dict(kwargs)
            return "ok"

        runner = ExperimentRunner(self.store, recorder_llm, fake_embedding, load_settings)
        dataset = self.create_dataset_with_jsonl("llm-wrapper", ["alpha"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "llm-wrapper-run",
            {
                "stage_configs": {
                    "04_knowledge_build": {
                        "params": {
                            "batch_size": 1,
                            "chunk_token_size": 512,
                            "chunk_overlap_token_size": 32,
                        },
                        "model": {
                            "model_name": "qwen-long",
                            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                            "max_tokens": 4096,
                            "temperature": 0.3,
                        },
                    }
                }
            },
        )

        hyperrag = runner._build_run_hyperrag(
            run,
            stage_id="04_knowledge_build",
            working_dir=Path(run["paths"]["root"]) / "hyperrag_workdir",
        )
        await hyperrag.llm_model_func("probe", max_tokens=256)

        self.assertEqual(seen["prompt"], "probe")
        self.assertEqual(seen["kwargs"]["max_tokens"], 256)
        self.assertEqual(seen["kwargs"]["model_name"], "qwen-long")
        self.assertEqual(seen["kwargs"]["base_url"], "https://dashscope.aliyuncs.com/compatible-mode/v1")
        self.assertEqual(seen["kwargs"]["temperature"], 0.3)

    async def test_continue_all_reaches_success_after_eval_and_summary(self):
        dataset = self.create_dataset_with_jsonl("full-pipeline", ["alpha"])
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "full-pipeline-run",
            {
                "build_batch_size": 1,
                "question_target_count": 3,
                "question_batch_size": 1,
                "response_batch_size": 1,
                "answer_modes": ["hyper", "naive"],
                "question_stage": 1,
                "auto_continue": False,
                "eval_batch_size": 2,
            },
        )

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        step2_state = self.store.get_stage(run["run_id"], "05_question_generation")
        step3_state = self.store.get_stage(run["run_id"], "06_answer_generation")
        step7_state = self.store.get_stage(run["run_id"], "07_scoring_evaluation")
        step8_state = self.store.get_stage(run["run_id"], "08_selection_evaluation")
        step9_state = self.store.get_stage(run["run_id"], "09_result_summary")

        self.assertEqual(step2_state["status"], "SUCCESS")
        self.assertEqual(step2_state["batch_done"], 3)
        self.assertEqual(step3_state["status"], "SUCCESS")
        self.assertEqual(step3_state["batch_done"], 6)
        self.assertEqual(step7_state["status"], "SUCCESS")
        self.assertEqual(step8_state["status"], "SUCCESS")
        self.assertEqual(step9_state["status"], "SUCCESS")
        self.assertEqual(run_state["status"], "SUCCESS")
        self.assertIsNone(run_state["current_stage"])
        artifact_names = {artifact["name"] for artifact in run_state["artifacts"]}
        self.assertIn("07_scoring_summary.json", artifact_names)
        self.assertIn("08_selection_summary.json", artifact_names)
        self.assertIn("09_run_summary.json", artifact_names)

        scoring_summary = json.loads(
            (Path(run["paths"]["artifacts"]) / "07_scoring_summary.json").read_text(encoding="utf-8")
        )
        selection_summary = json.loads(
            (Path(run["paths"]["artifacts"]) / "08_selection_summary.json").read_text(encoding="utf-8")
        )
        self.assertIn("response_stats", scoring_summary)
        self.assertIn("automatic_metrics", scoring_summary)
        self.assertIn("low_score_cases", scoring_summary)
        self.assertTrue(scoring_summary["low_score_cases"])
        self.assertIn("weakest_criterion", scoring_summary["low_score_cases"][0])
        self.assertIn("response_stats", scoring_summary["by_mode"]["hyper"])
        self.assertIn("automatic_metrics", scoring_summary["by_mode"]["hyper"])
        self.assertIn("mode_stats", selection_summary)
        self.assertIn("ranked_modes", selection_summary)
        self.assertIn("criterion_summary", selection_summary)
        self.assertIn("best_mode", selection_summary)
        self.assertTrue(selection_summary["ranked_modes"])

    async def test_normalization_extracts_benchmark_eval_samples(self):
        dataset = self.create_dataset_with_items(
            "hotpot-benchmark",
            [
                {
                    "id": "hotpot-1",
                    "question_text": "Who wrote the novel and what year was it published?",
                    "answer_text": "Example Answer",
                    "answerable": True,
                    "dataset": "hotpotqa",
                    "contexts": [
                        {
                            "wikipedia_title": "Doc A",
                            "paragraph_text": "Doc A says the novel was written by Alice Example.",
                            "is_supporting": True,
                        },
                        {
                            "wikipedia_title": "Doc B",
                            "paragraph_text": "Doc B says it was published in 1999.",
                            "is_supporting": True,
                        },
                    ],
                }
            ],
        )
        run = self.store.create_run(dataset["dataset_id"], "paper_reproduce", "hotpot-run", {"auto_continue": False})

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        eval_samples_path = Path(run["paths"]["artifacts"]) / "02_eval_samples.json"
        normalized_path = Path(dataset["paths"]["normalized"]) / "normalized.jsonl"
        dataset_state = self.store.get_dataset(dataset["dataset_id"])

        self.assertTrue(eval_samples_path.exists())
        self.assertTrue(normalized_path.exists())
        eval_samples = json.loads(eval_samples_path.read_text(encoding="utf-8"))
        self.assertEqual(len(eval_samples), 1)
        self.assertEqual(eval_samples[0]["question"], "Who wrote the novel and what year was it published?")
        self.assertEqual(eval_samples[0]["answers"], ["Example Answer"])
        self.assertIn("Alice Example", eval_samples[0]["reference_context"])
        self.assertEqual(dataset_state["normalized_summary"]["eval_sample_count"], 1)

    async def test_benchmark_questions_bypass_question_generation_and_emit_auto_metrics(self):
        dataset = self.create_dataset_with_items(
            "legal-benchmark",
            [
                {
                    "_id": "legal-1",
                    "input": "What is the governing law?",
                    "context": "This agreement shall be governed by the laws of California.",
                    "answers": ["California law"],
                    "label": "legal",
                }
            ],
        )
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "legal-benchmark-run",
            {
                "build_batch_size": 1,
                "response_batch_size": 1,
                "answer_modes": ["hyper", "naive"],
                "auto_continue": False,
                "eval_batch_size": 1,
            },
        )

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])
        await self.runner.continue_all(run["run_id"])
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        step2_state = self.store.get_stage(run["run_id"], "05_question_generation")
        scoring_summary = json.loads(
            (Path(run["paths"]["artifacts"]) / "07_scoring_summary.json").read_text(encoding="utf-8")
        )
        questions = json.loads((Path(run["paths"]["artifacts"]) / "05_questions.json").read_text(encoding="utf-8"))
        gold_answers = json.loads((Path(run["paths"]["artifacts"]) / "05_gold_answers.json").read_text(encoding="utf-8"))

        self.assertEqual(step2_state["status"], "SUCCESS")
        self.assertEqual(step2_state["metrics"]["question_source"], "dataset_gold")
        self.assertEqual(questions, ["What is the governing law?"])
        self.assertEqual(gold_answers, [["California law"]])
        self.assertTrue(scoring_summary["automatic_metrics"]["available"])
        self.assertIn("hyper", scoring_summary["automatic_metrics"]["by_mode"])
        self.assertIn("naive", scoring_summary["response_stats"])
        self.assertIn("precision", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("recall", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("support_precision", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("support_recall", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("support_f1", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("noise_rate", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("useful_context_ratio", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("faithfulness", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("hallucination_rate", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("graph_path_hit_rate", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("combined_answer_hit_rate", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("minimal_support_set_coverage", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("minimal_support_set_hit_rate", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("key_evidence_mrr", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("key_evidence_ndcg_at_5", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("key_evidence_recall_at_2", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("key_evidence_recall_at_5", scoring_summary["automatic_metrics"]["by_mode"]["hyper"])
        self.assertIn("low_score_cases", scoring_summary)
        self.assertTrue(scoring_summary["low_score_cases"])
        self.assertIn("avg_context_redundancy_ratio", scoring_summary["response_stats"]["naive"])
        self.assertEqual(run_state["status"], "SUCCESS")
        self.assertIsNone(run_state["current_stage"])

    async def test_paper_core_metrics_score_retrieved_support_and_ranking(self):
        result = {
            "response": "California law",
            "entities": [],
            "hyperedges": [],
            "text_units": [
                {"content": "This agreement shall be governed by the laws of California."},
                {"content": "This sentence is unrelated to the governing law."},
            ],
        }
        reference = "This agreement shall be governed by the laws of California."

        minimal_support_metrics = experiment_runner_module._minimal_support_set_metrics(result, reference)
        ranking_metrics = experiment_runner_module._key_evidence_ranking_metrics(result, reference)

        self.assertEqual(minimal_support_metrics["minimal_support_set_coverage"], 100.0)
        self.assertEqual(minimal_support_metrics["minimal_support_set_hit_rate"], 100.0)
        self.assertEqual(ranking_metrics["key_evidence_mrr"], 100.0)
        self.assertEqual(ranking_metrics["key_evidence_ndcg_at_5"], 100.0)
        self.assertEqual(ranking_metrics["key_evidence_recall_at_2"], 100.0)
        self.assertEqual(ranking_metrics["key_evidence_recall_at_5"], 100.0)

    async def test_key_evidence_ranking_metrics_drop_when_support_is_late(self):
        result = {
            "response": "California law",
            "entities": [],
            "hyperedges": [],
            "text_units": [
                {"content": "This sentence is unrelated to the governing law."},
                {"content": "This agreement shall be governed by the laws of California."},
            ],
        }
        reference = "This agreement shall be governed by the laws of California."

        ranking_metrics = experiment_runner_module._key_evidence_ranking_metrics(result, reference)

        self.assertEqual(ranking_metrics["key_evidence_mrr"], 50.0)
        self.assertAlmostEqual(ranking_metrics["key_evidence_ndcg_at_5"], 63.09, places=2)
        self.assertEqual(ranking_metrics["key_evidence_recall_at_2"], 100.0)
        self.assertEqual(ranking_metrics["key_evidence_recall_at_5"], 100.0)

    async def test_key_evidence_recall_at_k_drops_when_support_falls_outside_top_k(self):
        result = {
            "response": "California law",
            "entities": [],
            "hyperedges": [],
            "text_units": [
                {"content": "This sentence is unrelated to the governing law."},
                {"content": "Another unrelated sentence."},
                {"content": "This agreement shall be governed by the laws of California."},
            ],
        }
        reference = "This agreement shall be governed by the laws of California."

        ranking_metrics = experiment_runner_module._key_evidence_ranking_metrics(result, reference)

        self.assertEqual(ranking_metrics["key_evidence_recall_at_2"], 0.0)
        self.assertEqual(ranking_metrics["key_evidence_recall_at_5"], 100.0)

    async def test_rerun_from_stage_keeps_working_dir_for_late_stages(self):
        dataset = self.create_dataset_with_items(
            "rerun-late-stage",
            [
                {
                    "_id": "sample-1",
                    "input": "What law governs the agreement?",
                    "context": "This agreement is governed by California law.",
                    "answers": ["California law"],
                    "label": "legal",
                },
                {
                    "_id": "sample-2",
                    "input": "Who approves the merger?",
                    "context": "The board of directors approves the merger.",
                    "answers": ["The board of directors"],
                    "label": "legal",
                },
            ],
        )
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "rerun-late-stage-run",
            {
                "build_batch_size": 1,
                "response_batch_size": 1,
                "eval_batch_size": 1,
                "answer_modes": ["hyper", "naive"],
                "auto_continue": True,
            },
        )

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        run_state = self.store.get_run(run["run_id"])
        working_dir = Path(run["paths"]["root"]) / "hyperrag_workdir"
        insert_log_path = working_dir / "insert_log.txt"
        scoring_summary_path = Path(run["paths"]["artifacts"]) / "07_scoring_summary.json"
        selection_summary_path = Path(run["paths"]["artifacts"]) / "08_selection_summary.json"
        result_summary_path = Path(run["paths"]["artifacts"]) / "09_run_summary.json"

        self.assertEqual(run_state["status"], "SUCCESS")
        self.assertTrue(working_dir.exists())
        self.assertTrue(insert_log_path.exists())
        self.assertTrue(scoring_summary_path.exists())
        self.assertTrue(selection_summary_path.exists())
        self.assertTrue(result_summary_path.exists())

        previous_insert_log = insert_log_path.read_text(encoding="utf-8")

        await self.runner.rerun_from_stage(run["run_id"], "07_scoring_evaluation", mode="continue_all")
        await self.wait_for_run(run["run_id"])

        rerun_state = self.store.get_run(run["run_id"])
        scoring_stage = self.store.get_stage(run["run_id"], "07_scoring_evaluation")
        selection_stage = self.store.get_stage(run["run_id"], "08_selection_evaluation")
        result_stage = self.store.get_stage(run["run_id"], "09_result_summary")
        result_snapshots = rerun_state.get("result_snapshots") or []

        self.assertEqual(rerun_state["status"], "WAITING_APPROVAL")
        self.assertEqual(rerun_state["current_stage"], "08_selection_evaluation")
        self.assertEqual(scoring_stage["status"], "SUCCESS")
        self.assertEqual(selection_stage["status"], "WAITING_APPROVAL")
        self.assertEqual(result_stage["status"], "PENDING")
        self.assertTrue(working_dir.exists())
        self.assertTrue(insert_log_path.exists())
        self.assertEqual(insert_log_path.read_text(encoding="utf-8"), previous_insert_log)
        self.assertTrue(scoring_summary_path.exists())
        self.assertFalse(selection_summary_path.exists())
        self.assertFalse(result_summary_path.exists())
        self.assertEqual(len(result_snapshots), 1)
        self.assertEqual(result_snapshots[0]["archived_from_stage"], "07_scoring_evaluation")
        self.assertTrue(result_snapshots[0]["artifact_count"] >= 2)
        self.assertIn("07_scoring_evaluation", rerun_state.get("result_stage_profiles", {}))
        self.assertNotIn("08_selection_evaluation", rerun_state.get("result_stage_profiles", {}))
        self.assertTrue(
            any(
                log.get("extra", {}).get("clear_working_dir") is False
                for log in rerun_state["logs"]
                if log.get("stage_id") == "07_scoring_evaluation"
            )
        )

    async def test_rerun_from_answer_stage_preserves_previous_result_snapshot_for_comparison(self):
        dataset = self.create_dataset_with_items(
            "rerun-answer-stage-snapshot",
            [
                {
                    "_id": "sample-1",
                    "input": "What law governs the agreement?",
                    "context": "This agreement is governed by California law.",
                    "answers": ["California law"],
                    "label": "legal",
                },
                {
                    "_id": "sample-2",
                    "input": "Who approves the merger?",
                    "context": "The board of directors approves the merger.",
                    "answers": ["The board of directors"],
                    "label": "legal",
                },
            ],
        )
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "rerun-answer-stage-snapshot-run",
            {
                "auto_continue": True,
                "answer_modes": ["hyper", "naive"],
            },
        )

        self.runner.update_stage_configuration(
            run["run_id"],
            "06_answer_generation",
            {"model": {"model_name": "qwen-long"}},
        )
        self.runner.update_stage_configuration(
            run["run_id"],
            "07_scoring_evaluation",
            {"model": {"model_name": "qwen-long"}},
        )

        await self.runner.start_run(run["run_id"], mode="auto")
        await self.wait_for_run(run["run_id"])

        finished_run = self.runner.get_run_detail(run["run_id"])
        self.assertEqual(
            finished_run["result_stage_profiles"]["06_answer_generation"]["model"]["model_name"],
            "qwen-long",
        )
        self.assertEqual(
            finished_run["result_stage_profiles"]["07_scoring_evaluation"]["model"]["model_name"],
            "qwen-long",
        )

        rerun_ready = self.runner.update_stage_configuration(
            run["run_id"],
            "06_answer_generation",
            {"model": {"model_name": "qwen-flash"}},
        )
        stage_map = {stage["stage_id"]: stage for stage in rerun_ready["stages"]}
        self.assertTrue(stage_map["06_answer_generation"]["config_editable"])
        self.assertEqual(stage_map["06_answer_generation"]["config_edit_scope"], "limited")

        await self.runner.rerun_from_stage(run["run_id"], "06_answer_generation", mode="continue_all")
        await self.wait_for_run(run["run_id"])
        while True:
            current_state = self.store.get_run(run["run_id"])
            if current_state["status"] not in {"WAITING_APPROVAL", "PAUSED"}:
                break
            await self.runner.continue_all(run["run_id"])
            await self.wait_for_run(run["run_id"])

        rerun_state = self.runner.get_run_detail(run["run_id"])
        result_snapshots = rerun_state.get("result_snapshots") or []

        self.assertEqual(rerun_state["status"], "SUCCESS")
        self.assertEqual(len(result_snapshots), 1)
        self.assertEqual(result_snapshots[0]["archived_from_stage"], "06_answer_generation")
        self.assertEqual(
            result_snapshots[0]["answer_generation_profile"]["model"]["model_name"],
            "qwen-long",
        )
        self.assertEqual(
            result_snapshots[0]["scoring_evaluation_profile"]["model"]["model_name"],
            "qwen-long",
        )
        self.assertEqual(
            rerun_state["result_stage_profiles"]["06_answer_generation"]["model"]["model_name"],
            "qwen-flash",
        )
        self.assertEqual(
            rerun_state["result_stage_profiles"]["07_scoring_evaluation"]["model"]["model_name"],
            "qwen-long",
        )
        self.assertTrue(
            any(
                artifact.get("snapshot_artifact_id", "").endswith("07_scoring_summary.json")
                for artifact in result_snapshots[0]["artifacts"]
            )
        )
        self.assertEqual(
            (result_snapshots[0].get("scoring_summary") or {}).get("best_mode"),
            "hyper",
        )


if __name__ == "__main__":
    unittest.main()
