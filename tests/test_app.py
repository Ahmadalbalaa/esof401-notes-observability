"""Automated tests (standard library unittest + Flask test client).

Run with:  python -m unittest discover -s tests -v   (also works with pytest)
"""
import io
import json
import unittest

from app.main import create_app
from app.logging_config import setup_logger


class NotesServiceTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "LOG_LEVEL": "CRITICAL",
                               "STUDENT_NAME": "Test Student", "STUDENT_ID": "12345"})
        self.client = self.app.test_client()

    def test_health_returns_ok(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["student"]["student_id"], "12345")

    def test_create_and_get_note(self):
        res = self.client.post("/notes", json={"title": "Buy milk", "body": "2 litres"})
        self.assertEqual(res.status_code, 201)
        note = res.get_json()
        fetched = self.client.get(f"/notes/{note['id']}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.get_json()["title"], "Buy milk")
        self.assertEqual(len(self.client.get("/notes").get_json()), 1)

    def test_validation_errors_return_400(self):
        self.assertEqual(self.client.post("/notes", json={"body": "no title"}).status_code, 400)
        self.assertEqual(self.client.post("/notes", data="not json").status_code, 400)
        self.assertEqual(self.client.post("/notes", json={"title": "x" * 101}).status_code, 400)

    def test_unknown_note_returns_404_json(self):
        res = self.client.get("/notes/999")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.get_json()["error"], "Not Found")
        self.assertEqual(self.client.get("/does-not-exist").status_code, 404)

    def test_delete_note(self):
        note_id = self.client.post("/notes", json={"title": "temp"}).get_json()["id"]
        self.assertEqual(self.client.delete(f"/notes/{note_id}").status_code, 204)
        self.assertEqual(self.client.delete(f"/notes/{note_id}").status_code, 404)

    def test_simulated_error_returns_500_json(self):
        self.app.testing = False  # let the error handler answer instead of re-raising
        res = self.client.get("/simulate/error")
        self.assertEqual(res.status_code, 500)
        self.assertEqual(res.get_json()["error"], "Internal Server Error")

    def test_metrics_endpoint_exposes_prometheus_format(self):
        self.client.post("/notes", json={"title": "a"})
        self.client.get("/notes/404")
        text = self.client.get("/metrics").get_data(as_text=True)
        self.assertIn('http_requests_total{method="POST",endpoint="/notes",status="201"} 1', text)
        self.assertIn('http_requests_total{method="GET",endpoint="/notes/<note_id>",status="404"} 1', text)
        self.assertIn("http_request_duration_seconds_bucket", text)
        self.assertIn('le="+Inf"', text)
        self.assertIn("notes_stored 1", text)
        self.assertIn('student_id="12345"', text)

    def test_unmatched_paths_share_one_metric_label(self):
        for path in ("/a", "/b", "/c"):
            self.client.get(path)
        text = self.client.get("/metrics").get_data(as_text=True)
        self.assertIn('endpoint="unmatched",status="404"} 3', text)


class JsonLoggingTests(unittest.TestCase):
    def test_log_line_is_valid_json_with_fields(self):
        stream = io.StringIO()
        logger = setup_logger("INFO", {"service": "notes-service"}, stream=stream)
        logger.warning("hello", extra={"fields": {"status": 404}})
        record = json.loads(stream.getvalue())
        self.assertEqual(record["level"], "WARNING")
        self.assertEqual(record["message"], "hello")
        self.assertEqual(record["status"], 404)
        self.assertEqual(record["service"], "notes-service")


if __name__ == "__main__":
    unittest.main()
