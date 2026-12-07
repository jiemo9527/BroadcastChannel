import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parents[2]


class PipelineTests(unittest.TestCase):
    def test_package_manager_is_not_the_broken_release(self):
        package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertNotEqual(package["packageManager"], "pnpm@11.13.0")

    def test_container_startup_connection_reset_is_retried(self):
        spec = importlib.util.spec_from_file_location("smoke_container", ROOT / ".github/scripts/smoke_container.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        from urllib.error import HTTPError
        from io import BytesIO
        from unittest.mock import MagicMock
        robots = MagicMock()
        robots.__enter__.return_value.status = 200
        robots.__enter__.return_value.read.return_value = b"Sitemap: /sitemap.xml"
        icon = MagicMock()
        icon.__enter__.return_value.status = 200
        icon.__enter__.return_value.read.return_value = b"<svg></svg>"
        denied = HTTPError("http://localhost/static", 403, "Forbidden", None,
                           BytesIO(b"Proxy target not allowed"))
        with patch.object(module, "urlopen", side_effect=[ConnectionResetError(), robots, icon, denied]) as request:
            with patch.object(module.time, "sleep"):
                module.main()
            self.assertEqual(request.call_count, 4)


if __name__ == "__main__":
    unittest.main()
