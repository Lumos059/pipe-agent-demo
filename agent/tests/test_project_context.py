import unittest
from unittest.mock import Mock, patch

import httpx

from app import tools
from app.guide import Guide
from app.java_client import JavaAuthorizationError, JavaClient


class ProjectContextTests(unittest.TestCase):
    def test_fill_guide_uses_project_and_batch_selected_in_workbench(self):
        class FakeJava:
            def __init__(self):
                self.batch_project = None
                self.segment_batch = None

            def projects(self):
                return [
                    {"id": 1, "name": "Other project", "segmentCount": 4},
                    {"id": 2, "name": "Selected project", "segmentCount": 2},
                ]

            def batches(self, project_id):
                self.batch_project = project_id
                return [
                    {"id": 20, "batchNo": "OLD", "status": "ONGOING"},
                    {"id": 21, "batchNo": "SELECTED", "status": "ONGOING"},
                ]

            def segments(self, batch_id):
                self.segment_batch = batch_id
                return [{"id": 30, "code": "BW-S001", "name": "Test segment"}]

        java = FakeJava()
        state = {
            "step": "IDLE",
            "project": {"id": 2, "name": "Selected project"},
            "batch": {"id": 21, "batchNo": "SELECTED"},
        }

        result = Guide(java).start(state)

        self.assertIn("Selected project", result["reply"])
        self.assertIn("SELECTED", result["reply"])
        self.assertEqual(java.batch_project, 2)
        self.assertEqual(java.segment_batch, 21)
        self.assertEqual(state["pool"][0]["code"], "BW-S001")

    def test_fill_guide_lists_real_pending_segments_in_reply(self):
        class FakeJava:
            def projects(self):
                return [{"id": 6, "name": "Fire project", "segmentCount": 3}]

            def batches(self, project_id):
                return [{"id": 60, "batchNo": "FIRE-2026", "status": "ONGOING"}]

            def segments(self, batch_id):
                return [
                    {"id": 1, "code": "FR-S001", "name": "Submitted", "status": "SUBMITTED"},
                    {"id": 2, "code": "FR-S005", "name": "AI Test Segment 01", "status": None},
                    {"id": 3, "code": "FR-S006", "name": "AI Test Segment 02", "status": None},
                ]

        state = {
            "step": "IDLE",
            "project": {"id": 6, "name": "Fire project"},
            "batch": {"id": 60, "batchNo": "FIRE-2026"},
        }

        result = Guide(FakeJava()).start(state)

        self.assertIn("FR-S005 AI Test Segment 01", result["reply"])
        self.assertIn("FR-S006 AI Test Segment 02", result["reply"])
        self.assertNotIn("FR-S001 Submitted", result["reply"])
        self.assertEqual([option["value"] for option in result["options"]],
                         ["FR-S005", "FR-S006"])

    def test_fill_guide_refreshes_stale_pool_before_accepting_segment(self):
        class FakeJava:
            def segments(self, batch_id):
                return [
                    {"id": 1, "code": "FR-S001", "name": "Submitted", "status": "SUBMITTED"},
                    {"id": 2, "code": "FR-S004", "name": "Pending", "status": None},
                ]

            def form(self, segment_id, batch_id):
                raise AssertionError("submitted segment must not be opened from a stale pool")

        state = {
            "step": "S1_PICK_SEGMENT",
            "batch": {"id": 60, "batchNo": "FIRE-2026"},
            "pool": [
                {"id": 1, "code": "FR-S001", "name": "Submitted"},
                {"id": 2, "code": "FR-S004", "name": "Pending"},
            ],
        }

        result = Guide(FakeJava()).pick_segment(state, "FR-S001")

        self.assertIn("当前可选管段", result["reply"])
        self.assertEqual([item["code"] for item in state["pool"]], ["FR-S004"])
        self.assertEqual([option["value"] for option in result["options"]], ["FR-S004"])

    def test_context_does_not_fall_back_to_another_project_without_batch(self):
        state = {"project": {"id": 2, "name": "Selected project"}, "batch": None}

        with self.assertRaisesRegex(ValueError, "Selected project"):
            tools.context(state, object())

    def test_project_start_reports_empty_project_instead_of_using_another_project(self):
        class FakeJava:
            def projects(self):
                return [
                    {"id": 1, "name": "Other project", "segmentCount": 2},
                    {"id": 2, "name": "Selected project", "segmentCount": 0},
                ]

            def batches(self, project_id):
                self.project_id = project_id
                return [{"id": 21, "batchNo": "SELECTED", "status": "ONGOING"}]

            def segments(self, batch_id):
                return []

        java = FakeJava()
        state = {"step": "IDLE", "project": {"id": 2, "name": "Selected project"}}
        result = Guide(java).start(state)

        self.assertIn("Selected project", result["reply"])
        self.assertIn("还没有管段", result["reply"])
        self.assertEqual(java.project_id, 2)

    @patch("app.java_client.httpx.get")
    def test_project_context_validation_uses_the_logged_in_user_token(self, get):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"project": {"id": 2}}
        get.return_value = response
        client = JavaClient(base="http://backend")

        result = client.authorized_workbench(2, 21, "Bearer user-token")

        self.assertEqual(result["project"]["id"], 2)
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer user-token"})
        self.assertEqual(get.call_args.kwargs["params"], {"batchId": 21})

    @patch("app.java_client.httpx.get")
    def test_project_context_validation_preserves_forbidden_response(self, get):
        response = Mock()
        response.status_code = 403
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "forbidden", request=Mock(), response=response
        )
        response.json.return_value = {"message": "no project access"}
        get.return_value = response

        with self.assertRaises(JavaAuthorizationError) as error:
            JavaClient(base="http://backend").authorized_workbench(2, None, "Bearer user-token")

        self.assertEqual(error.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
