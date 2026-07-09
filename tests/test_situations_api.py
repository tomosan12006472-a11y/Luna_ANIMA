from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import situation_sets_store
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
        response = self.client.get("/api/situation-sets")

        self.assertEqual(response.status_code, 401)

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
