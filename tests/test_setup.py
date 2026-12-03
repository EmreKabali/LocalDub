import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import launch
import setup


class InstallationTests(unittest.TestCase):
    def test_existing_unrelated_source_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            (source / "my-file").write_text("keep")
            with patch("setup.run") as run:
                with self.assertRaises(RuntimeError):
                    setup.prepare_source(source)
            run.assert_not_called()
            self.assertEqual((source / "my-file").read_text(), "keep")

    def test_changed_existing_repository_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / ".git").mkdir()
            with patch("setup.subprocess.check_output", side_effect=[setup.STUDIO_COMMIT, " M file"]):
                with self.assertRaises(RuntimeError):
                    setup.prepare_source(source)

    def test_install_writes_config_only_after_all_steps_succeed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve() / "project"
            root.mkdir()
            studio = Path(directory).resolve() / "studio"
            python = setup.python_in(root / ".venv")
            python.parent.mkdir(parents=True)
            python.touch()
            config = root / ".local-config.json"
            with patch.object(setup, "ROOT", root), patch.object(setup, "CONFIG", config), \
                    patch("setup.check_prerequisites"), patch("setup.prepare_source"), \
                    patch("setup.shutil.which", return_value="npm"), patch("setup.run") as run:
                setup.install(studio)
                self.assertEqual(json.loads(config.read_text())["studio_dir"], str(studio))
                sync = next(call.args[0] for call in run.call_args_list if "sync" in call.args[0])
                self.assertIn("--frozen", sync)
                self.assertIn("cpu", sync)
                config.write_text('{"studio_dir": "old"}')
                run.side_effect = RuntimeError("installation failed")
                with self.assertRaises(RuntimeError):
                    setup.install(studio)
                self.assertEqual(json.loads(config.read_text())["studio_dir"], "old")

    def test_install_rejects_studio_data_inside_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with patch.object(setup, "ROOT", root), patch("setup.check_prerequisites"), \
                    patch("setup.prepare_source") as prepare:
                with self.assertRaises(RuntimeError):
                    setup.install(root / "studio")
                prepare.assert_not_called()


class LauncherTests(unittest.TestCase):
    def test_starts_both_services_with_selected_storage_and_stops_studio(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "project"
            studio_dir = Path(directory) / "studio"
            for python in (setup.python_in(root / ".venv"), setup.python_in(studio_dir / "source" / ".venv")):
                python.parent.mkdir(parents=True)
                python.touch()
            config = root / ".local-config.json"
            config.write_text(json.dumps({"studio_dir": str(studio_dir)}))
            studio = MagicMock()
            studio.poll.return_value = None
            app = MagicMock()
            app.poll.side_effect = [None, 0, 0]
            app.returncode = 0
            opener = MagicMock()
            opener.open.return_value.__enter__.return_value.status = 200
            with patch.object(launch, "ROOT", root), patch.object(launch, "CONFIG", config), \
                    patch("launch.port_available", return_value=True), \
                    patch("launch.subprocess.Popen", side_effect=[studio, app]) as popen, \
                    patch("launch.urllib.request.build_opener", return_value=opener):
                self.assertEqual(launch.main(), 0)
            self.assertEqual(popen.call_count, 2)
            self.assertEqual(popen.call_args_list[0].kwargs["env"]["OMNIVOICE_DATA_DIR"], str(studio_dir / "data"))
            studio.terminate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
