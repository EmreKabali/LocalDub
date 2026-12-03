import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / ".local-config.json"
STUDIO_URL = "https://github.com/debpalash/VoiceStudio.git"
STUDIO_TAG = "v0.5.8"
STUDIO_COMMIT = "c1050c16d9b3881e5d4161ee58ccc0582b3f20f9"


def python_in(venv):
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(command, **kwargs):
    print("+", " ".join(str(part) for part in command), flush=True)
    subprocess.run([str(part) for part in command], check=True, **kwargs)


def check_prerequisites():
    missing = [name for name in ("git", "node", "npm", "ffmpeg", "ffprobe") if not shutil.which(name)]
    if sys.version_info < (3, 11) or sys.version_info >= (3, 13):
        missing.append("Python 3.11 veya 3.12")
    if sys.platform == "darwin" and platform.machine() != "arm64":
        missing.append("Apple Silicon üzerinde yerel Python (VoiceStudio Intel Mac'i desteklemiyor)")
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.WinDLL("vcruntime140.dll")
        except OSError:
            missing.append("Microsoft Visual C++ 2015–2022 Redistributable")
    if shutil.which("node"):
        version = subprocess.check_output(["node", "--version"], text=True).strip().lstrip("v")
        if int(version.split(".")[0]) < 22:
            missing.append("Node.js 22 veya üzeri")
    if missing:
        raise RuntimeError("Eksik veya uyumsuz araçlar: " + ", ".join(missing) +
                           ". Bunları kurup terminali yeniden açın; README'ye bakın.")


def prepare_source(source):
    if source.exists() and any(source.iterdir()):
        if not (source / ".git").exists():
            raise RuntimeError(f"VoiceStudio klasörü boş değil ve Git deposu değil: {source}")
        try:
            revision = subprocess.check_output(
                ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
            ).strip()
            dirty = subprocess.check_output(
                ["git", "-C", str(source), "status", "--porcelain"], text=True
            ).strip()
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"VoiceStudio deposu okunamadı: {source}") from exc
        if revision != STUDIO_COMMIT or dirty:
            raise RuntimeError(f"Mevcut VoiceStudio deposu temiz {STUDIO_TAG} sürümü değil: {source}. "
                               "Dosyalar değiştirilmedi; başka bir klasör seçin.")
    else:
        source.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--depth", "1", "--branch", STUDIO_TAG, STUDIO_URL, source])
        revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
        if revision != STUDIO_COMMIT:
            raise RuntimeError("VoiceStudio sürüm doğrulaması başarısız.")


def install(studio_dir):
    check_prerequisites()
    studio_dir = studio_dir.expanduser().resolve()
    if studio_dir == ROOT or ROOT in studio_dir.parents:
        raise RuntimeError("VoiceStudio için proje klasörünün dışında bir konum seçin; "
                           "veriler ve modeller GitHub'a yüklenmemelidir.")
    source = studio_dir / "source"
    prepare_source(source)
    venv = ROOT / ".venv"
    python = python_in(venv)
    if not python.is_file():
        if venv.exists() and any(venv.iterdir()):
            raise RuntimeError(f"Mevcut sanal ortam geçersiz: {venv}. Yeniden adlandırıp kurulumu tekrar çalıştırın.")
        run([sys.executable, "-m", "venv", venv])
    else:
        run([python, "-c", "import sys; assert (3, 11) <= sys.version_info < (3, 13), "
             "'Mevcut .venv Python 3.11 veya 3.12 kullanmalı'"])
    run([python, "-m", "pip", "install", "-r", ROOT / "requirements.txt"])
    run([python, "-m", "pip", "install", "uv>=0.9"])
    run([shutil.which("npm"), "ci"], cwd=ROOT)
    env = os.environ.copy()
    env["UV_PROJECT_ENVIRONMENT"] = str(source / ".venv")
    run([python, "-m", "uv", "sync", "--frozen", "--no-default-groups", "--group", "cpu",
         "--python", sys.executable], cwd=source, env=env)
    if sys.platform == "win32":
        run(["node", "--input-type=module", "-e",
             "import {asciiSafePthFiles} from './electron/scripts/pth-ascii.mjs'; "
             "await asciiSafePthFiles('.venv');"], cwd=source)
    if sys.platform == "linux":
        run(["node", "--input-type=module", "-e",
             "import {repairSourceNativeLibraries} from './electron/scripts/native-compat.mjs'; "
             "await repairSourceNativeLibraries(process.cwd());"], cwd=source, env=env)
    studio_python = python_in(source / ".venv")
    run([studio_python, "-c", "import uvicorn, fastapi, omnivoice, torch, ctranslate2"])
    CONFIG.write_text(json.dumps({"studio_dir": str(studio_dir)}, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    print("\nKurulum tamamlandı. Başlatmak için: bash start.sh veya Windows'ta .\\start.ps1")


def main():
    parser = argparse.ArgumentParser(description="Video Transkript ve VoiceStudio kurulumu")
    parser.add_argument("--studio-dir", help="VoiceStudio kaynak ve veri klasörü")
    args = parser.parse_args()
    try:
        directory = args.studio_dir or input("VoiceStudio için klasör yolu: ").strip().strip('"')
        if not directory:
            raise RuntimeError("Bir klasör yolu belirtmelisiniz.")
        install(Path(directory))
    except (RuntimeError, OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"Kurulum tamamlanamadı: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
