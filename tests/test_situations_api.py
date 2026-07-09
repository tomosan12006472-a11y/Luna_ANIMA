from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import situation_sets_store
from app.api import situations as situations_api
from app.config import APP_PIN
from app.main import app


class SituationsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_path = situation_sets_store.SITUATION_SETS_PATH
        situation_sets_store.SITUATION_SETS_PATH = Path(self._tmp.name) / "situation_sets.json"
        self.client = TestClient(app)

    def tearDown(self) -> None:
        situation_sets_store.SITUATION_SETS_PATH = self._original_path
        self.client.close()
        self._tmp.cleanup()

    def login(self) -> None:
        response = self.client.post("/api/login", json={"pin": APP_PIN})
        self.assertEqual(response.status_code, 200)

    def test_routes_require_authentication(self) -> None:
        list_response = self.client.get("/api/situation-sets")
        prompt_response = self.client.post("/api/prompts/situations", json={"theme": "rain"})

        self.assertEqual(list_response.status_code, 401)
        self.assertEqual(prompt_response.status_code, 401)

    def test_post_and_list_preserve_100_lines(self) -> None:
        self.login()
        lines = [f"scene {index}" for index in range(100)]

        created = self.client.post("/api/situation-sets", json={"name": "Hundred", "lines": lines})
        listed = self.client.get("/api/situation-sets")

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["item"]["line_count"], 100)
        self.assertEqual(created.json()["item"]["lines"], lines)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["items"][0]["line_count"], 100)

    def test_post_rejects_101_lines(self) -> None:
        self.login()

        response = self.client.post(
            "/api/situation-sets",
            json={"name": "Too many", "lines": [f"scene {index}" for index in range(101)]},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["stage"], "situation_set_add")
        self.assertIn("must not exceed 100", response.json()["message"])
        self.assertEqual(situation_sets_store.list_situation_sets()["items"], [])

    def test_text_body_accepts_100_max_length_crlf_lines_and_comments(self) -> None:
        self.login()
        text = "\r\n".join(["# heading", *["x" * 400 for _ in range(100)], "# footer"])

        response = self.client.post("/api/situation-sets", json={"name": "Maximum", "text": text})

        self.assertGreater(len(text), 40200)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["item"]["line_count"], 100)
        self.assertTrue(all(len(line) == 400 for line in response.json()["item"]["lines"]))

    def test_text_body_rejects_101_effective_lines_with_store_error_contract(self) -> None:
        self.login()
        text = "\n".join(["# heading", *[f"scene {index}" for index in range(101)]])

        response = self.client.post("/api/situation-sets", json={"name": "Too many", "text": text})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["stage"], "situation_set_add")
        self.assertIn("must not exceed 100", response.json()["message"])

    def test_prompt_situations_route_preserves_success_and_failure_status(self) -> None:
        self.login()
        with mock.patch.object(
            situations_api,
            "generate_situation_lines",
            return_value={"ok": True, "lines": ["city, rain"], "provider": "llama.cpp", "model": "qwen"},
        ) as generate:
            success = self.client.post(
                "/api/prompts/situations",
                json={"theme": "rain", "count": 12, "rating": "safe", "notes": "night"},
            )

        self.assertEqual(success.status_code, 200)
        self.assertEqual(success.json()["lines"], ["city, rain"])
        self.assertEqual(generate.call_args.kwargs["theme"], "rain")
        self.assertEqual(generate.call_args.kwargs["count"], 12)
        self.assertEqual(generate.call_args.kwargs["rating"], "safe")
        self.assertEqual(generate.call_args.kwargs["notes"], "night")

        with mock.patch.object(
            situations_api,
            "generate_situation_lines",
            return_value={"ok": False, "status": 503, "message": "provider unavailable"},
        ):
            failure = self.client.post("/api/prompts/situations", json={"theme": "rain"})

        self.assertEqual(failure.status_code, 503)
        self.assertEqual(failure.json()["message"], "provider unavailable")

    def test_update_used_and_delete_contracts(self) -> None:
        self.login()
        item = self.client.post("/api/situation-sets", json={"name": "Daily", "lines": ["scene"]}).json()["item"]

        updated = self.client.put(
            f"/api/situation-sets/{item['id']}",
            json={"name": "Updated", "text": "night scene\n# memo"},
        )
        used = self.client.post(f"/api/situation-sets/{item['id']}/used", json={})
        removed = self.client.delete(f"/api/situation-sets/{item['id']}")
        missing = self.client.post(f"/api/situation-sets/{item['id']}/used", json={})

        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["item"]["name"], "Updated")
        self.assertEqual(updated.json()["item"]["lines"], ["night scene"])
        self.assertEqual(used.status_code, 200)
        self.assertEqual(used.json()["item"]["used_count"], 1)
        self.assertTrue(removed.json()["removed"])
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
