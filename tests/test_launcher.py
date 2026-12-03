import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LauncherTests(unittest.TestCase):
    def test_menu_stops_project_and_stops_again_on_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy(ROOT / "Baslat.command", root)
            (root / "start.sh").write_text(
                '#!/bin/bash\n'
                'trap \'echo stopped >> "$MARKERS"; exit 0\' TERM\n'
                'echo started >> "$MARKERS"\n'
                'while :; do sleep 0.1; done\n'
            )
            markers = root / "markers"
            env = dict(os.environ, MARKERS=str(markers))
            process = subprocess.Popen(
                ["bash", str(root / "Baslat.command")],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, text=True, env=env,
            )

            def wait_for(expected):
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if markers.exists() and markers.read_text().splitlines() == expected:
                        return
                    if process.poll() is not None:
                        self.fail("Menü beklenmedik şekilde kapandı")
                    time.sleep(0.02)
                self.fail(f"Beklenen süreç olayları oluşmadı: {expected}")

            try:
                process.stdin.write("1\n")
                process.stdin.flush()
                wait_for(["started"])
                process.stdin.write("1\n2\n")
                process.stdin.flush()
                wait_for(["started", "stopped"])
                process.stdin.write("1\n")
                process.stdin.flush()
                wait_for(["started", "stopped", "started"])
                process.stdin.write("3\n")
                process.stdin.flush()
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertEqual(
                    markers.read_text().splitlines(),
                    ["started", "stopped", "started", "stopped"],
                )
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
                process.stdin.close()
                process.stderr.close()

    def test_sigterm_cleans_up_temporary_video(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "video.mp4"
            video.touch()
            code = """
import os, runpy, signal, sys
from unittest.mock import patch
def run(*args, **kwargs):
    sys._getframe(1).f_globals["current_job"] = {"video_path": sys.argv[1]}
    os.kill(os.getpid(), signal.SIGTERM)
with patch("flask.Flask.run", run):
    runpy.run_path(sys.argv[2], run_name="__main__")
"""
            result = subprocess.run(
                [os.fspath(Path(os.sys.executable)), "-c", code, str(video), str(ROOT / "app.py")],
                cwd=ROOT, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(video.exists())


if __name__ == "__main__":
    unittest.main()
