from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import _shared_utils
from app import situation_sets_store
from app.storage.json_store import JsonStoreReadError


class SituationSetsStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_path = situation_sets_store.SITUATION_SETS_PATH
        situation_sets_store.SITUATION_SETS_PATH = Path(self._tmp.name) / "situation_sets.json"

    def tearDown(self) -> None:
        situation_sets_store.SITUATION_SETS_PATH = self._original_path
        self._tmp.cleanup()

    def test_crud_and_used_count(self) -> None:
        self.assertEqual(
            situation_sets_store.list_situation_sets(),
            {"version": 1, "app_scope": "anima", "items": []},
        )

        item = situation_sets_store.add_situation_set("Daily", ["# memo", "beach, sunset", "", "city, rain"])
        self.assertEqual(item["name"], "Daily")
        self.assertEqual(item["lines"], ["beach, sunset", "city, rain"])
        self.assertEqual(item["line_count"], 2)

        updated = situation_sets_store.update_situation_set(item["id"], name="Evening", lines=["room, night"])
        self.assertEqual(updated["name"], "Evening")
        self.assertEqual(updated["line_count"], 1)

        used = situation_sets_store.mark_situation_set_used(item["id"])
        self.assertEqual(used["used_count"], 1)
        self.assertTrue(used["last_used_at"])

        self.assertTrue(situation_sets_store.delete_situation_set(item["id"]))
        self.assertEqual(situation_sets_store.list_situation_sets()["items"], [])

    def test_accepts_100_effective_lines(self) -> None:
        lines = [f"scene {index}" for index in range(100)]
        item = situation_sets_store.add_situation_set("Hundred", lines)

        self.assertEqual(item["line_count"], 100)
        self.assertEqual(item["lines"], lines)
        self.assertEqual(situation_sets_store.list_situation_sets()["items"][0]["line_count"], 100)

    def test_comments_do_not_count_toward_limit(self) -> None:
        lines = ["# heading", *[f"scene {index}" for index in range(100)], "# footer"]
        item = situation_sets_store.add_situation_set("Hundred", lines)

        self.assertEqual(item["line_count"], 100)

    def test_rejects_101_effective_lines_without_overwriting(self) -> None:
        existing = situation_sets_store.add_situation_set("Existing", ["scene"])
        before = situation_sets_store.SITUATION_SETS_PATH.read_text(encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "must not exceed 100"):
            situation_sets_store.add_situation_set("Too many", [f"scene {index}" for index in range(101)])
        with self.assertRaisesRegex(ValueError, "must not exceed 100"):
            situation_sets_store.update_situation_set(
                existing["id"],
                lines=[f"updated scene {index}" for index in range(101)],
            )

        self.assertEqual(situation_sets_store.SITUATION_SETS_PATH.read_text(encoding="utf-8"), before)

    def test_unreadable_store_is_not_overwritten(self) -> None:
        situation_sets_store.SITUATION_SETS_PATH.write_text("{", encoding="utf-8")
        before = situation_sets_store.SITUATION_SETS_PATH.read_text(encoding="utf-8")

        with mock.patch.object(_shared_utils.time, "sleep", lambda _: None):
            with self.assertRaises(JsonStoreReadError):
                situation_sets_store.add_situation_set("Daily", ["scene"])

        self.assertEqual(situation_sets_store.SITUATION_SETS_PATH.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
