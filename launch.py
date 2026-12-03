import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from setup import CONFIG, ROOT, python_in


def port_available(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    studio = app = None
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        studio_dir = Path(config["studio_dir"])
        source = studio_dir / "source"
        studio_python = python_in(source / ".venv")
        app_python = python_in(ROOT / ".venv")
        if not studio_python.is_file() or not app_python.is_file():
            raise RuntimeError("Kurulum bulunamadı. Kurulum betiğini yeniden çalıştırın.")
        for port in (3900, 8765):
            if not port_available(port):
                raise RuntimeError(f"{port} portu kullanımda. Önce portu boşaltın.")
        env = os.environ.copy()
        for key, path in {
            "OMNIVOICE_DATA_DIR": studio_dir / "data",
            "HF_HOME": studio_dir / "models",
            "TORCH_HOME": studio_dir / "models" / "torch",
            "XDG_CACHE_HOME": studio_dir / "cache",
            "TMPDIR": studio_dir / "tmp",
        }.items():
            path.mkdir(parents=True, exist_ok=True)
            env[key] = str(path)
        studio = subprocess.Popen([str(studio_python), "-m", "uvicorn", "main:app",
                                   "--app-dir", "backend", "--host", "127.0.0.1", "--port", "3900"],
                                  cwd=source, env=env)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            if studio.poll() is not None:
                raise RuntimeError("VoiceStudio başlatılamadı; yukarıdaki hata mesajlarını kontrol edin.")
            try:
                with opener.open("http://127.0.0.1:3900/health", timeout=2) as response:
                    if response.status == 200:
                        break
            except (urllib.error.URLError, TimeoutError, OSError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError("VoiceStudio zamanında hazır olmadı.")
        app = subprocess.Popen([str(app_python), "app.py"], cwd=ROOT)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if app.poll() is not None:
                raise RuntimeError("Uygulama başlatılamadı; yukarıdaki hata mesajlarını kontrol edin.")
            if studio.poll() is not None:
                raise RuntimeError("VoiceStudio beklenmedik şekilde durdu.")
            try:
                with opener.open("http://127.0.0.1:8765/", timeout=2) as response:
                    if response.status == 200:
                        break
            except (urllib.error.URLError, TimeoutError, OSError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Uygulama zamanında hazır olmadı.")
        print("Uygulama: http://127.0.0.1:8765", flush=True)
        while app.poll() is None:
            if studio.poll() is not None:
                raise RuntimeError("VoiceStudio beklenmedik şekilde durdu.")
            time.sleep(1)
        return app.returncode
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"Başlatılamadı: {exc}. Gerekirse kurulum betiğini çalıştırın.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        stop(app)
        stop(studio)


if __name__ == "__main__":
    def handle_sigterm(_signum, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, handle_sigterm)
    sys.exit(main())
