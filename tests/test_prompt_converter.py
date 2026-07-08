from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest import mock

from app import prompt_converter


class PromptConverterTests(unittest.TestCase):
    def test_sanitize_settings_normalizes_provider_and_limits(self) -> None:
        settings = prompt_converter.sanitize_prompt_converter_settings(
            {
                "provider": "llama",
                "base_url": "http://127.0.0.1:8080",
                "model": "",
                "timeout_sec": 999,
                "temperature": -1,
                "max_tokens": 99999,
                "auto_start": {"enabled": True, "health_timeout_sec": 1},
            }
        )
        self.assertEqual(settings["provider"], "llama.cpp")
        self.assertEqual(settings["base_url"], "http://127.0.0.1:8080/v1")
        self.assertEqual(settings["model"], "auto")
        self.assertEqual(settings["timeout_sec"], 300.0)
        self.assertEqual(settings["temperature"], 0.0)
        self.assertEqual(settings["max_tokens"], 4096)
        self.assertEqual(settings["auto_start"]["health_timeout_sec"], 3.0)

    def test_status_can_auto_start_provider(self) -> None:
        with mock.patch.object(
            prompt_converter,
            "_ensure_ready",
            return_value={"ok": True, "enabled": True, "reachable": True, "models": ["qwen"]},
        ) as ensure_ready:
            status = prompt_converter.prompt_converter_status({"enabled": True}, auto_start=True)

        self.assertTrue(status["reachable"])
        self.assertEqual(status["models"], ["qwen"])
        ensure_ready.assert_called_once()

    def test_status_does_not_auto_start_when_disabled(self) -> None:
        with mock.patch.object(prompt_converter, "_ensure_ready") as ensure_ready:
            status = prompt_converter.prompt_converter_status({"enabled": False}, auto_start=True)

        self.assertFalse(status["enabled"])
        ensure_ready.assert_not_called()

    def test_normalize_tag_prompt_removes_disallowed_syntax_and_dedupes(self) -> None:
        result = prompt_converter.normalize_tag_prompt(
            "<lora:foo:1>, __pose__, score_9, score_8_up, white_hair, full_body, (blue_eyes:1.1), source_anime",
            "score_9, white hair",
        )
        self.assertEqual(result, "score_8_up, full body, (blue eyes:1.1), source anime")

    def test_normalize_tag_prompt_keeps_score_underscore_only(self) -> None:
        result = prompt_converter.normalize_tag_prompt("white_hair, white hair, score_7_up, score_7_up")
        self.assertEqual(result, "white hair, score_7_up")

    def test_normalize_natural_prompt_removes_lora_and_wildcards(self) -> None:
        result = prompt_converter.normalize_natural_prompt("  A girl with __pose__ and <lora:test:1> white hair.  ")
        self.assertEqual(result, "A girl with and white hair.")

    def test_parse_json_object_prefers_last_fenced_json(self) -> None:
        result = prompt_converter._parse_json_object('notes {"tags_en": "draft"}\n```json\n{"natural_en": "final", "tags_en": "white dress"}\n```')
        self.assertEqual(result["natural_en"], "final")
        self.assertEqual(result["tags_en"], "white dress")

    def test_user_prompt_excludes_existing_positive_text(self) -> None:
        payload = prompt_converter._user_prompt("白いワンピース", "tags", "Sesshoin Kiara, Fate/Grand Order")
        self.assertIn("白いワンピース", payload)
        self.assertNotIn("Sesshoin Kiara", payload)
        self.assertNotIn("existing_positive", payload)

    def test_character_warning_reports_catalog_match(self) -> None:
        entry = SimpleNamespace(display_name="Scathach", id="", prompt_tag="scathach (fate), purple hair", trigger_words=[])
        warnings = prompt_converter.character_warnings("Scathachを夕焼けの海辺で", "", "purple hair", [entry])
        self.assertEqual(warnings[0]["code"], "character_match")
        self.assertEqual(warnings[0]["characters"], ["Scathach"])

    def test_generate_situation_lines_allows_100_lines(self) -> None:
        content = "\n".join(f"{index}. scene {index}" for index in range(1, 101))
        captured: dict[str, object] = {}

        def fake_json_request(method, url, payload, config, timeout):
            captured["payload"] = payload
            return {"choices": [{"message": {"content": content}}]}

        with mock.patch.object(
            prompt_converter,
            "_ensure_ready",
            return_value={"reachable": True, "models": ["qwen"]},
        ), mock.patch.object(prompt_converter, "_json_request", side_effect=fake_json_request):
            result = prompt_converter.generate_situation_lines(
                {
                    "enabled": True,
                    "base_url": "http://127.0.0.1:8088/v1",
                    "model": "qwen",
                },
                theme="夏祭り",
                count=100,
                rating="safe",
                notes="",
            )

        self.assertTrue(result["ok"])
        self.assertEqual(len(result["lines"]), 100)
        payload = captured["payload"]
        self.assertIsInstance(payload, dict)
        self.assertIn("100行", payload["messages"][1]["content"])
        self.assertEqual(payload["max_tokens"], 4800)


if __name__ == "__main__":
    unittest.main()
