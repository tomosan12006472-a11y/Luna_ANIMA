from __future__ import annotations

import json
import unittest
from unittest import mock

from fastapi import HTTPException, Response

from app import generation_helpers, main, reference_modules, validators
from app.api import diagnostics as diagnostics_api


class MainRefactorBehaviorTests(unittest.TestCase):
    def test_validate_reference_modules_rejects_enabled_outfit_without_image(self) -> None:
        calls: list[str] = []

        def fake_availability(addr: str) -> dict:
            calls.append(addr)
            return {"reference_modules": {"outfit": {"available": True}, "pose": {"available": True}}}

        original_availability = validators.reference_modules_availability_payload
        validators.reference_modules_availability_payload = fake_availability
        try:
            response = validators.validate_reference_modules(
                main.GenerateRequest(reference_modules={"enabled": True, "outfit": {"enabled": True}, "pose": {"enabled": False}}),
                "127.0.0.1:8188",
            )
        finally:
            validators.reference_modules_availability_payload = original_availability
        self.assertTrue(calls, "availability stub was not used; patch target is wrong again")
        self.assertIsNotNone(response)
        self.assertEqual(response.status_code, 400)
        body = json.loads(response.body.decode("utf-8"))
        self.assertEqual(body["stage"], "validate_reference_modules")
        self.assertEqual(body["comfy_node_errors"]["missing"], "reference_modules.outfit.image_id")

    def test_validate_reference_modules_rejects_enabled_background_without_image(self) -> None:
        response = validators.validate_reference_modules(
            main.GenerateRequest(reference_modules={"enabled": True, "background": {"enabled": True}}),
            "127.0.0.1:8188",
        )

        self.assertIsNotNone(response)
        self.assertEqual(response.status_code, 400)
        body = json.loads(response.body.decode("utf-8"))
        self.assertEqual(body["stage"], "validate_reference_modules")
        self.assertEqual(body["comfy_node_errors"]["missing"], "reference_modules.background.image_id")

    def test_validate_reference_modules_allows_background_when_nodes_missing(self) -> None:
        def fake_availability(addr: str) -> dict:
            return {"reference_modules": {"background": {"available": False, "missing_nodes": ["ControlNetLoader"]}}}

        with (
            mock.patch.object(validators, "reference_modules_availability_payload", side_effect=fake_availability),
            mock.patch.object(validators.reference_store, "get_reference_image", return_value={"image_id": "bg_1"}),
        ):
            response = validators.validate_reference_modules(
                main.GenerateRequest(reference_modules={"enabled": True, "background": {"enabled": True, "image_id": "bg_1"}}),
                "127.0.0.1:8188",
            )

        self.assertIsNone(response)

    def test_reference_modules_separates_anima_lllite_from_pose_controlnet(self) -> None:
        info = {
            "LoadImage": {},
            "ControlNetLoader": {
                "input": {
                    "required": {
                        "control_net_name": [
                            [
                                "anima-lllite-inpainting-v2.safetensors",
                                "anima-lllite-regional-exp-v3.safetensors",
                                "xinsir_controlnet_union_sdxl.safetensors",
                            ]
                        ]
                    }
                }
            },
            "ControlNetApplyAdvanced": {},
            "SetUnionControlNetType": {},
            "AnimaLLLiteApply": {
                "input": {
                    "required": {
                        "lllite_name": [
                            [
                                "anima-lllite-inpainting-v2.safetensors",
                                "anima-lllite-regional-exp-v3.safetensors",
                            ]
                        ]
                    },
                    "optional": {"mask": ["MASK"]},
                }
            },
        }

        modules = reference_modules.reference_module_capabilities(info, app_scope="anima")["reference_modules"]

        self.assertEqual(modules["pose"]["controlnet_models"], ["xinsir_controlnet_union_sdxl.safetensors"])
        self.assertTrue(modules["anima_lllite"]["available"])
        self.assertEqual(modules["anima_lllite"]["inpainting_model"], "anima-lllite-inpainting-v2.safetensors")
        self.assertEqual(modules["anima_lllite"]["regional_model"], "anima-lllite-regional-exp-v3.safetensors")
        self.assertTrue(modules["anima_lllite"]["mask_supported"])

    def test_reference_modules_detects_background_reference_capability(self) -> None:
        info = {
            "LoadImage": {},
            "ControlNetLoader": {
                "input": {
                    "required": {
                        "control_net_name": [[
                            "anima-depth-controlnet.safetensors",
                            "anima-canny-controlnet.safetensors",
                        ]]
                    }
                }
            },
            "ControlNetApplyAdvanced": {},
            "ImageScale": {},
            "DepthAnythingV2Preprocessor": {
                "input": {
                    "required": {
                        "image": ["IMAGE"],
                    },
                    "optional": {
                        "resolution": ["INT"],
                    },
                }
            },
        }

        background = reference_modules.reference_module_capabilities(info, app_scope="anima")["reference_modules"]["background"]

        self.assertTrue(background["implemented"])
        self.assertIn("depth", background["supported_modes"])
        self.assertTrue(background["modes"]["depth"]["available"])
        self.assertEqual(background["modes"]["depth"]["controlnet_model"], "anima-depth-controlnet.safetensors")
        self.assertEqual(background["image_resize_node"], "ImageScale")

    def test_diagnostics_requires_auth(self) -> None:
        with self.assertRaises(HTTPException) as cm:
            main.diagnostics(None)
        self.assertEqual(cm.exception.status_code, 401)

    def test_full_diagnostics_requires_auth(self) -> None:
        with self.assertRaises(HTTPException) as cm:
            main.diagnostics_full(None)
        self.assertEqual(cm.exception.status_code, 401)

    def test_diagnostics_includes_reference_setup_summary(self) -> None:
        main.SESSIONS.add("test-session")
        try:
            with (
                mock.patch.object(diagnostics_api, "load_settings", return_value={"api_addr": "127.0.0.1:8188"}),
                mock.patch.object(diagnostics_api, "official_lora_diagnostics", return_value={"colorfix_lora_found": False, "colorfix_lora_file": "colorfix.safetensors"}),
                mock.patch.object(diagnostics_api, "reference_capability_payload", return_value={"reference_assist": {}}),
                mock.patch.object(diagnostics_api, "reference_modules_availability_payload", return_value={"reference_modules": {"background": {}}}),
                mock.patch.object(diagnostics_api, "reference_setup_payload", return_value={"summary": {"outfit": "missing"}}),
                mock.patch.object(diagnostics_api, "face_detailer_capability_payload", return_value={"face_detailer": {}}),
                mock.patch.object(diagnostics_api, "anima_shift_capability", return_value={}),
                mock.patch.object(diagnostics_api, "_model_cache_status", return_value={}),
                mock.patch.object(diagnostics_api, "list_history", return_value=[]),
            ):
                body = main.diagnostics("test-session")
        finally:
            main.SESSIONS.discard("test-session")

        self.assertIn("reference_setup", body)
        self.assertEqual(body["reference_setup"]["summary"]["outfit"], "missing")

    def test_comfy_cache_reset_is_opt_in(self) -> None:
        data = main.GenerateRequest(character1="Scathach")
        with (
            mock.patch.object(main.comfy_client, "queue_info") as queue_info,
            mock.patch.object(main.comfy_client, "reset_execution_cache") as reset_execution_cache,
        ):
            response = main.reset_comfy_cache_for_character_prompt("127.0.0.1:8188", data)
        self.assertIsNone(response)
        queue_info.assert_not_called()
        reset_execution_cache.assert_not_called()

    def test_comfy_cache_reset_requires_empty_queue(self) -> None:
        data = main.GenerateRequest(character1="Scathach", reset_comfy_cache=True)
        with (
            mock.patch.object(main.comfy_client, "queue_info", return_value={"queue_running": [["running"]], "queue_pending": []}),
            mock.patch.object(main.comfy_client, "reset_execution_cache") as reset_execution_cache,
        ):
            response = main.reset_comfy_cache_for_character_prompt("127.0.0.1:8188", data)
        self.assertIsNotNone(response)
        self.assertEqual(response.status_code, 409)
        reset_execution_cache.assert_not_called()

    def test_comfy_cache_reset_metadata_skips_without_fixed_character(self) -> None:
        data = main.GenerateRequest(character1="Random", reset_comfy_cache=True)
        with (
            mock.patch.object(main.comfy_client, "queue_info") as queue_info,
            mock.patch.object(main.comfy_client, "reset_execution_cache") as reset_execution_cache,
        ):
            response, metadata = generation_helpers.prepare_comfy_cache_reset_for_character_prompt("127.0.0.1:8188", data)

        self.assertIsNone(response)
        self.assertEqual(
            metadata,
            {
                "requested": True,
                "eligible": False,
                "applied": False,
                "skipped": True,
                "reason": "no_fixed_character",
                "status": None,
                "error": "",
            },
        )
        queue_info.assert_not_called()
        reset_execution_cache.assert_not_called()

    def test_comfy_cache_reset_metadata_records_applied_reset(self) -> None:
        data = main.GenerateRequest(character1="Scathach", reset_comfy_cache=True)
        with (
            mock.patch.object(main.comfy_client, "queue_info", return_value={"queue_running": [], "queue_pending": []}),
            mock.patch.object(main.comfy_client, "reset_execution_cache", return_value={"ok": True, "status": 200, "text": ""}) as reset_execution_cache,
        ):
            response, metadata = generation_helpers.prepare_comfy_cache_reset_for_character_prompt("127.0.0.1:8188", data)

        self.assertIsNone(response)
        self.assertTrue(metadata["requested"])
        self.assertTrue(metadata["eligible"])
        self.assertTrue(metadata["applied"])
        self.assertFalse(metadata["skipped"])
        self.assertEqual(metadata["status"], 200)
        reset_execution_cache.assert_called_once_with("127.0.0.1:8188")

    def test_comfy_cache_reset_metadata_in_queue_error_response(self) -> None:
        data = main.GenerateRequest(character1="Scathach", reset_comfy_cache=True)
        with (
            mock.patch.object(main.comfy_client, "queue_info", return_value={"queue_running": [], "queue_pending": [["pending"]]}),
            mock.patch.object(main.comfy_client, "reset_execution_cache") as reset_execution_cache,
        ):
            response, metadata = generation_helpers.prepare_comfy_cache_reset_for_character_prompt("127.0.0.1:8188", data)

        self.assertIsNotNone(response)
        assert response is not None
        self.assertEqual(response.status_code, 409)
        self.assertEqual(metadata["reason"], "queue_not_empty")
        body = json.loads(response.body.decode("utf-8"))
        self.assertEqual(body["comfy_cache_reset"]["reason"], "queue_not_empty")
        reset_execution_cache.assert_not_called()

    def test_comfy_cache_reset_metadata_in_failure_error_response(self) -> None:
        data = main.GenerateRequest(character1="Scathach", reset_comfy_cache=True)
        with (
            mock.patch.object(main.comfy_client, "queue_info", return_value={"queue_running": [], "queue_pending": []}),
            mock.patch.object(main.comfy_client, "reset_execution_cache", return_value={"ok": False, "status": 500, "text": "boom"}),
        ):
            response, metadata = generation_helpers.prepare_comfy_cache_reset_for_character_prompt("127.0.0.1:8188", data)

        self.assertIsNotNone(response)
        assert response is not None
        self.assertEqual(response.status_code, 502)
        self.assertEqual(metadata["reason"], "reset_failed")
        self.assertEqual(metadata["status"], 500)
        body = json.loads(response.body.decode("utf-8"))
        self.assertEqual(body["comfy_cache_reset"]["error"], "boom")

    def test_history_known_revision_returns_unchanged_short_circuit(self) -> None:
        main.SESSIONS.add("test-session")
        try:
            with (
                mock.patch.object(main, "load_settings", return_value={"api_addr": "127.0.0.1:8188"}),
                mock.patch.object(main, "refresh_pending_history_items", return_value=False),
                mock.patch.object(main, "history_collection_revision", return_value="history-sig"),
                mock.patch.object(main, "history_flags_revision", return_value="flags-sig"),
                mock.patch.object(
                    main,
                    "history_page_with_flags",
                    return_value=([{"id": "hist-1", "created_at": "2026-06-11T10:00:00"}], [], {"total": 1}, 1),
                ),
            ):
                first = main.history(Response(), limit=20, offset=0, view="list", anima_claude_session="test-session")
                second = main.history(
                    Response(),
                    limit=20,
                    offset=0,
                    view="list",
                    known_revision=str(first["revision"]),
                    anima_claude_session="test-session",
                )
        finally:
            main.SESSIONS.discard("test-session")
        self.assertFalse(first["unchanged"])
        self.assertTrue(second["unchanged"])
        self.assertEqual(second["revision"], first["revision"])
        self.assertNotIn("items", second)

    def test_history_known_revision_changes_when_flags_revision_changes(self) -> None:
        main.SESSIONS.add("test-session")
        try:
            with (
                mock.patch.object(main, "load_settings", return_value={"api_addr": "127.0.0.1:8188"}),
                mock.patch.object(main, "refresh_pending_history_items", return_value=False),
                mock.patch.object(main, "history_collection_revision", return_value="history-sig"),
                mock.patch.object(main, "history_flags_revision", side_effect=["flags-before", "flags-after"]),
                mock.patch.object(
                    main,
                    "history_page_with_flags",
                    return_value=([{"id": "hist-1", "created_at": "2026-06-11T10:00:00"}], [], {"total": 1}, 1),
                ),
            ):
                first = main.history(Response(), limit=20, offset=0, view="list", anima_claude_session="test-session")
                second = main.history(
                    Response(),
                    limit=20,
                    offset=0,
                    view="list",
                    known_revision=str(first["revision"]),
                    anima_claude_session="test-session",
                )
        finally:
            main.SESSIONS.discard("test-session")
        self.assertFalse(first["unchanged"])
        self.assertFalse(second["unchanged"])
        self.assertNotEqual(second["revision"], first["revision"])
        self.assertIn("items", second)


if __name__ == "__main__":
    unittest.main()
