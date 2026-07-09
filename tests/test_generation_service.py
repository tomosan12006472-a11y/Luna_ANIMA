from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from app.generation.service import (
    GenerationItem,
    build_generation_item,
    create_generation_items,
    prepare_generation_item,
)


class GenerationServiceTests(unittest.TestCase):
    def test_create_generation_items_builds_independent_batch_requests_before_random_apply(self) -> None:
        data = SimpleNamespace(count=2, workflow_mode="anima", seed=100)
        events: list[str] = []

        def request_factory(source, index, wait):
            self.assertFalse(wait)
            return SimpleNamespace(count=1, workflow_mode=source.workflow_mode, seed=source.seed + index)

        def request_serializer(request):
            return {"seed": request.seed}

        def attach_cache_reset(request_data, metadata):
            return {**request_data, "comfy_cache_reset": dict(metadata)}

        def apply_random(request_data_items):
            events.append("random")
            request_data_items[0]["generated"] = "first"
            request_data_items[1]["generated"] = "second"
            return None

        items, error = create_generation_items(
            data,
            wait=False,
            comfy_cache_reset={"applied": True},
            request_factory=request_factory,
            request_serializer=request_serializer,
            cache_reset_attacher=attach_cache_reset,
            random_applier=apply_random,
        )

        self.assertIsNone(error)
        self.assertEqual(events, ["random"])
        self.assertEqual([item.index for item in items], [0, 1])
        self.assertEqual([item.request_data["seed"] for item in items], [100, 101])
        self.assertEqual([item.request_data["queue_index"] for item in items], [0, 1])
        self.assertEqual(items[0].request_data["generated"], "first")
        self.assertEqual(items[1].request_data["generated"], "second")
        self.assertIsNot(items[0].request_data, items[1].request_data)

    def test_create_generation_items_keeps_sync_request_identity(self) -> None:
        data = SimpleNamespace(count=5, workflow_mode="anima", seed=321)

        items, error = create_generation_items(
            data,
            wait=True,
            comfy_cache_reset={},
            request_factory=lambda *_: self.fail("sync path must not clone queue items"),
            request_serializer=lambda request: {"seed": request.seed},
            cache_reset_attacher=lambda request_data, _metadata: request_data,
            random_applier=lambda _items: None,
        )

        self.assertIsNone(error)
        self.assertEqual(len(items), 1)
        self.assertIs(items[0].request, data)
        self.assertEqual(items[0].request_data["queue_index"], 0)

    def test_prepare_and_build_generation_item_preserve_order_and_outputs(self) -> None:
        item = GenerationItem(
            index=0,
            request=SimpleNamespace(workflow_mode="anima"),
            request_data={"stage": []},
        )
        upload_flags: list[bool] = []

        def prepare_stage(name):
            def prepare(request_data, addr, upload):
                self.assertEqual(addr, "127.0.0.1:8188")
                upload_flags.append(upload)
                return {**request_data, "stage": [*request_data["stage"], name]}

            return prepare

        prepared = prepare_generation_item(
            item,
            "127.0.0.1:8188",
            prepare_reference=prepare_stage("reference"),
            prepare_reference_modules=prepare_stage("modules"),
            prepare_i2i=prepare_stage("i2i"),
        )
        built = build_generation_item(
            prepared,
            payload_builder=lambda request_data, client_id: (
                {"prompt": {"client_id": client_id}},
                {"seed": 123, "stage": request_data["stage"]},
            ),
            payload_saver=lambda payload, request_data, workflow_mode: Path(f"{workflow_mode}-{len(request_data['stage'])}.json"),
            client_id_factory=lambda: "anima-claude-test",
        )

        self.assertIs(built, item)
        self.assertEqual(upload_flags, [True, True, True])
        self.assertEqual(built.request_data["stage"], ["reference", "modules", "i2i"])
        self.assertEqual(built.client_id, "anima-claude-test")
        self.assertEqual(built.payload, {"prompt": {"client_id": "anima-claude-test"}})
        self.assertEqual(built.prompts["stage"], ["reference", "modules", "i2i"])
        self.assertEqual(built.payload_path, Path("anima-3.json"))


if __name__ == "__main__":
    unittest.main()
