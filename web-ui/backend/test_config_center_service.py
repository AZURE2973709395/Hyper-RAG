import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


from config_center_service import ConfigCenterService
from config_center_store import ConfigCenterStore


def fake_settings_loader():
    return {
        "modelName": "gpt-5-mini",
        "baseUrl": "https://api.openai.com/v1",
        "maxTokens": 2000,
        "temperature": 0.7,
        "embeddingModel": "text-embedding-v3",
        "embeddingDim": 1024,
    }


class ConfigCenterServiceTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = ConfigCenterStore(Path(self.temp_dir.name) / "config_data")
        self.service = ConfigCenterService(self.store, fake_settings_loader)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_seed_defaults_and_builtin_profiles_exist(self):
        llm_profiles = self.service.list_profiles("llm")
        embedding_profiles = self.service.list_profiles("embedding")
        prompt_profiles = self.service.list_profiles("prompt")
        defaults = self.service.get_defaults()

        self.assertGreaterEqual(len(llm_profiles), 1)
        self.assertGreaterEqual(len(embedding_profiles), 1)
        self.assertGreaterEqual(len(prompt_profiles), 1)
        self.assertEqual(defaults["default_llm_profile_id"], "llm_default_builtin")
        self.assertEqual(defaults["default_embedding_profile_id"], "embedding_default_builtin")

    def test_seed_backfills_missing_builtin_profiles_into_existing_registry(self):
        custom_store = ConfigCenterStore(Path(self.temp_dir.name) / "partial_config_data")
        prompt_registry = custom_store.load_registry("prompt")
        prompt_registry["items"] = {
            "prompt_custom_existing": {
                "prompt_profile_id": "prompt_custom_existing",
                "name": "Existing Custom Prompt",
                "description": "",
                "profile_type": "single_template",
                "target_family": "experiment_question_generation",
                "target_keys": ["05_question_generation"],
                "template": "Custom: {context}",
                "template_map": {},
                "variables": [{"name": "context", "type": "string", "required": True, "description": "变量: context", "default": None}],
                "tags": [],
                "is_builtin": False,
                "readonly": False,
                "version": "1.0.0",
                "created_at": None,
                "updated_at": None,
            }
        }
        custom_store.save_registry("prompt", prompt_registry)

        service = ConfigCenterService(custom_store, fake_settings_loader)
        prompt_profiles = {item["prompt_profile_id"] for item in service.list_profiles("prompt")}
        defaults = service.get_defaults()

        self.assertIn("prompt_custom_existing", prompt_profiles)
        self.assertIn("prompt_chat_llm_system_builtin", prompt_profiles)
        self.assertIn("prompt_hyperrag_insert_builtin", prompt_profiles)
        self.assertIn("prompt_hyperrag_query_builtin", prompt_profiles)
        self.assertEqual(
            defaults["default_prompt_bindings"]["hyperrag_insert"],
            "prompt_hyperrag_insert_builtin",
        )

    def test_create_prompt_profile_extracts_variables_and_can_be_tested(self):
        created = self.service.create_profile(
            "prompt",
            "prompt_custom_test",
            {
                "name": "Prompt Test",
                "profile_type": "single_template",
                "target_family": "experiment_question_generation",
                "target_keys": ["05_question_generation"],
                "template": "Question: {context} / {language}",
            },
        )
        self.assertEqual(created["prompt_profile_id"], "prompt_custom_test")
        self.assertEqual(
            [item["name"] for item in created["variables"]],
            ["context", "language"],
        )

        tested = self.service.test_prompt_profile(
            "prompt_custom_test",
            variables={"context": "Alpha", "language": "Chinese"},
        )
        self.assertTrue(tested["success"])
        self.assertIn("Alpha", tested["filled_prompt"])

    def test_apply_base_profiles_to_run_snapshot_copies_resolved_configs(self):
        self.service.create_profile(
            "llm",
            "llm_custom_case",
            {
                "name": "LLM Custom",
                "provider": "openai",
                "model_name": "qwen-plus",
                "base_url": "https://example.invalid/v1",
                "max_tokens": 4096,
                "temperature": 0.2,
            },
        )
        self.service.create_profile(
            "embedding",
            "embedding_custom_case",
            {
                "name": "Embedding Custom",
                "provider": "openai-compatible",
                "model_name": "text-embedding-v3",
                "base_url": "https://example.invalid/v1",
                "embedding_dim": 768,
            },
        )
        self.service.create_profile(
            "prompt",
            "prompt_question_custom_case",
            {
                "name": "Question Custom",
                "profile_type": "single_template",
                "target_family": "experiment_question_generation",
                "target_keys": ["05_question_generation"],
                "template": "Custom Question: {context}",
            },
        )

        resolved = self.service.apply_base_profiles_to_run_snapshot(
            {
                "llm_profile_id": "llm_custom_case",
                "embedding_profile_id": "embedding_custom_case",
                "prompt_bindings": {
                    "05_question_generation": "prompt_question_custom_case"
                },
            },
            {"build_batch_size": 2},
        )

        self.assertEqual(resolved["runtime_settings"]["llm"]["model_name"], "qwen-plus")
        self.assertEqual(resolved["runtime_settings"]["embedding"]["embedding_dim"], 768)
        self.assertEqual(
            resolved["stage_configs"]["05_question_generation"]["prompt_template"],
            "Custom Question: {context}",
        )
        self.assertEqual(
            resolved["source_assets"]["prompt_bindings"]["05_question_generation"]["id"],
            "prompt_question_custom_case",
        )

    def test_resolve_payload_uses_default_prompt_binding_for_chat_and_file_embed(self):
        chat_resolved = self.service.resolve_payload(
            "chat",
            {
                "mode": "hyper",
            },
        )
        self.assertEqual(
            chat_resolved["source_assets"]["prompt_profile"]["id"],
            "prompt_hyperrag_query_builtin",
        )
        self.assertIn("prompt_bundle", chat_resolved)

        llm_chat_resolved = self.service.resolve_payload(
            "chat",
            {
                "mode": "llm",
            },
        )
        self.assertEqual(
            llm_chat_resolved["source_assets"]["prompt_profile"]["id"],
            "prompt_chat_llm_system_builtin",
        )
        self.assertIn("prompt_template", llm_chat_resolved)

        file_embed_resolved = self.service.resolve_payload("file_embed", {})
        self.assertEqual(
            file_embed_resolved["source_assets"]["prompt_profile"]["id"],
            "prompt_hyperrag_insert_builtin",
        )
        self.assertIn("prompt_bundle", file_embed_resolved)


if __name__ == "__main__":
    unittest.main()
