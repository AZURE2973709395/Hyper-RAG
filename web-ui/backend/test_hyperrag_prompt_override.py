import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


from hyperrag.operate import get_prompt


class HyperRAGPromptOverrideTest(unittest.TestCase):
    def test_get_prompt_prefers_runtime_override(self):
        global_config = {
            "prompt_overrides": {
                "rag_response": "override prompt"
            }
        }
        self.assertEqual(get_prompt(global_config, "rag_response"), "override prompt")


if __name__ == "__main__":
    unittest.main()
