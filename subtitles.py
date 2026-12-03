import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent


def burn_subtitles(video_path, sentences, progress):
    node = shutil.which("node")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not node or not ffmpeg or not ffprobe or not (ROOT / "node_modules/@remotion/renderer").is_dir():
        raise RuntimeError("Altyazı için Node.js, FFmpeg ve npm install ile Remotion kurulmalıdır.")
    progress("Remotion ile altyazılar videoya ekleniyor", 99)
    output = None
    try:
        with tempfile.TemporaryDirectory(prefix="video-subtitles-") as directory:
            metadata = subprocess.run(
                [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", video_path],
                capture_output=True, text=True, check=True, timeout=30,
            )
            info = json.loads(metadata.stdout)
            stream = next(row for row in info["streams"] if row["codec_type"] == "video")
            numerator, denominator = map(int, stream["avg_frame_rate"].split("/"))
            fps = numerator / denominator
            width, height = stream["width"], stream["height"]
            rotation = next((row.get("rotation", 0) for row in stream.get("side_data_list", [])
                             if "rotation" in row), 0)
            if abs(rotation) % 180 == 90:
                width, height = height, width
            props_path = Path(directory) / "props.json"
            props_path.write_text(json.dumps({
                "sentences": sentences, "width": width - width % 2, "height": height - height % 2,
                "fps": fps, "duration": float(info["format"]["duration"]),
            }, ensure_ascii=False), encoding="utf-8")
            rendered = str(Path(directory) / "subtitled.mp4")
            subprocess.run(
                [node, str(ROOT / "remotion/render.mjs"), os.path.abspath(video_path), str(props_path), rendered],
                cwd=ROOT, capture_output=True, text=True, check=True, timeout=3600,
            )
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as file:
                output = file.name
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-i", rendered, "-i", video_path,
                 "-map", "0:v:0", "-map", "1:a?", "-map_metadata", "1",
                 "-c", "copy", "-movflags", "+faststart", output],
                capture_output=True, text=True, check=True, timeout=300,
            )
        return output
    except Exception as exc:
        if output and os.path.exists(output):
            os.remove(output)
        if isinstance(exc, subprocess.CalledProcessError):
            raise RuntimeError(f"Remotion altyazı işlemi başarısız: {exc.stderr[-2000:]}") from exc
        raise
