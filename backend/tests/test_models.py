import json
import unittest
import urllib.error
from unittest.mock import patch

from app.errors import AppError
from app.services.models import fetch_models


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


class ModelsTest(unittest.TestCase):
    def test_fetch_models_success(self):
        payload = {"data": [{"id": "b"}, {"id": "a"}, {"id": "a"}]}
        with patch("app.services.models.urllib.request.urlopen",
                   return_value=FakeResponse(payload)) as urlopen:
            models = fetch_models("https://example.com/v1/", "sk-test")
        self.assertEqual(models, ["a", "b"])
        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, "https://example.com/v1/models")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-test")

    def test_fetch_models_auth_error(self):
        error = urllib.error.HTTPError(
            "https://example.com/models", 401, "Unauthorized", {}, None)
        with patch("app.services.models.urllib.request.urlopen",
                   side_effect=error):
            with self.assertRaises(AppError) as ctx:
                fetch_models("https://example.com", "sk-test")
        self.assertEqual(ctx.exception.code, "API_AUTH_FAILED")


if __name__ == "__main__":
    unittest.main()
