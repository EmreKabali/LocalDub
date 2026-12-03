import atexit
import math
import os
import re
import signal
import tempfile
import threading
import uuid

import httpx
from flask import Flask, Response, jsonify, render_template, request, send_file
from werkzeug.exceptions import RequestEntityTooLarge

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024

MODELS = {"tiny", "base", "small"}
LANGUAGES = {"en", "de", "fr", "es"}
lock = threading.Lock()
current_job = None
reference_uploading = False
speech_generating = False
REFERENCE_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".webm"}
REFERENCE_MAX_SIZE = 20 * 1024 * 1024
MAX_SPEECH_TEXT_LENGTH = 10000


def cleanup_job(job):
    for path in (job.get("video_path"), job.get("audio_path"), job.get("dub_path")):
        if path:
            try:
                os.remove(path)
            except OSError:
                pass


@atexit.register
def cleanup_current_job():
    if current_job:
        cleanup_job(current_job)


def group_words(segments, update_progress=None, duration=0, sentences=None):
    seconds = {}
    sentence_words = []
    sentence_start = None
    sentence_end = None
    for segment in segments:
        for word in segment.words or []:
            if word.start is None or not math.isfinite(word.start):
                continue
            text = word.word.strip()
            if text:
                second = max(0, int(word.start))
                seconds.setdefault(second, []).append(text)
                if sentences is not None:
                    start = max(0, word.start)
                    end = getattr(word, "end", None)
                    end = max(start + 0.001, end if end is not None and math.isfinite(end) else start + 0.001)
                    if sentence_start is None:
                        sentence_start = start
                    sentence_end = end
                    sentence_words.append(text)
                    if re.search(r"""[.!?…]["”’»']*$""", text):
                        sentences.append({"start": sentence_start, "end": sentence_end, "text": " ".join(sentence_words)})
                        sentence_words = []
                        sentence_start = None
        if update_progress and duration:
            update_progress(min(99, max(0, int(segment.end / duration * 100))))
    if sentences is not None and sentence_words:
        sentences.append({"start": sentence_start, "end": sentence_end, "text": " ".join(sentence_words)})
    return [{"second": second, "text": " ".join(words)}
            for second, words in sorted(seconds.items())]


def transcribe(job, path, model_name):
    try:
        from faster_whisper import WhisperModel

        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        with lock:
            job["status"] = "processing"
        segments, info = model.transcribe(
            path, language="tr", word_timestamps=True, vad_filter=True
        )

        def update_progress(progress):
            with lock:
                job["progress"] = progress

        sentences = []
        results = group_words(segments, update_progress, info.duration, sentences)
        with lock:
            job.update(status="done", progress=100, results=results, sentences=sentences)
    except Exception as exc:
        with lock:
            job.update(status="error", error=str(exc))
        cleanup_job(job)


@app.get("/")
def index():
    return render_template("index.html", source="video")


@app.get("/audio")
def audio_index():
    return render_template("index.html", source="audio")


@app.route("/api/reference-voice", methods=["GET", "POST"])
def reference_voice():
    global reference_uploading
    from dubbing import TIMEOUT, VOICE_STUDIO, reference_profile, save_reference

    audio = request.files.get("audio") if request.method == "POST" else None
    if request.method == "POST":
        if not audio or not audio.filename or os.path.splitext(audio.filename)[1].lower() not in REFERENCE_EXTENSIONS:
            return jsonify(error="Lütfen desteklenen bir ses dosyası seçin (WAV, MP3, M4A, FLAC, OGG, OPUS, AAC veya WebM)."), 400
        audio.stream.seek(0, os.SEEK_END)
        size = audio.stream.tell()
        audio.stream.seek(0)
        if not size or size > REFERENCE_MAX_SIZE:
            return jsonify(error="Referans ses boş olmamalı ve 20 MB'ı aşmamalıdır."), 400
        with lock:
            if (reference_uploading or speech_generating
                    or (current_job and current_job.get("dub", {}).get("status") == "processing")):
                return jsonify(error="Referans ses dublaj veya başka bir yükleme sırasında değiştirilemez."), 409
            reference_uploading = True
    try:
        with httpx.Client(base_url=VOICE_STUDIO, timeout=TIMEOUT, trust_env=False) as client:
            if audio:
                profile = save_reference(client, audio.stream, audio.filename, request.form.get("text", "").strip())
            else:
                profile = reference_profile(client)
        return jsonify(available=bool(profile and profile.get("id") and profile.get("audio_url")))
    except httpx.ConnectError:
        return jsonify(error="VoiceStudio'ya bağlanılamadı. Uygulamayı bash start.sh ile başlatın."), 503
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", "")
        except ValueError:
            detail = ""
        return jsonify(error=f"VoiceStudio: {detail if isinstance(detail, str) and detail else 'İşlem başarısız.'}"), 502
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        return jsonify(error=f"Referans ses işlemi başarısız: {exc}"), 502
    finally:
        if audio:
            with lock:
                reference_uploading = False


@app.post("/api/speech")
def create_speech():
    global speech_generating

    body = request.get_json(silent=True)
    text = body.get("text") if isinstance(body, dict) else None
    if not isinstance(text, str) or not text.strip():
        return jsonify(error="Lütfen seslendirilecek metni yazın."), 400
    text = text.strip()
    if len(text) > MAX_SPEECH_TEXT_LENGTH:
        return jsonify(error=f"Metin en fazla {MAX_SPEECH_TEXT_LENGTH} karakter olabilir."), 400

    with lock:
        active_job = current_job and (
            current_job["status"] in ("uploading", "loading", "processing")
            or current_job.get("translation", {}).get("status") in ("loading", "processing")
            or current_job.get("dub", {}).get("status") == "processing"
        )
        if reference_uploading or speech_generating or active_job:
            return jsonify(error="Başka bir ses veya video işlemi sürüyor. Tamamlanmasını bekleyin."), 409
        speech_generating = True

    try:
        from dubbing import TIMEOUT, VOICE_STUDIO, reference_profile

        with httpx.Client(base_url=VOICE_STUDIO, timeout=TIMEOUT, trust_env=False) as client:
            profile = reference_profile(client)
            if not profile or not profile.get("id") or not profile.get("audio_url"):
                return jsonify(error="Önce Referans ses bölümünden bir ses kaydedin."), 400
            response = client.post("/generate", data={"text": text, "profile_id": profile["id"]})
            response.raise_for_status()
        return Response(
            response.content,
            mimetype="audio/wav",
            headers={"Content-Disposition": 'attachment; filename="seslendirme.wav"',
                     "Cache-Control": "no-store"},
        )
    except httpx.ConnectError:
        return jsonify(error="VoiceStudio'ya bağlanılamadı. Uygulamayı bash start.sh ile başlatın."), 503
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", "")
        except ValueError:
            detail = ""
        return jsonify(error=f"VoiceStudio: {detail if isinstance(detail, str) and detail else 'Ses üretimi başarısız.'}"), 502
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        return jsonify(error=f"Ses üretimi başarısız: {exc}"), 502
    finally:
        with lock:
            speech_generating = False


@app.post("/api/transcriptions")
def create_transcription():
    global current_job

    video = request.files.get("video")
    audio = request.files.get("audio")
    model_name = request.form.get("model", "small")
    if video and audio:
        return jsonify(error="Video veya ses dosyalarından yalnızca birini seçin."), 400
    if audio:
        suffix = os.path.splitext(audio.filename or "")[1].lower()
        if suffix not in {".mp3", ".wav"}:
            return jsonify(error="Lütfen bir MP3 veya WAV dosyası seçin."), 400
        upload, path_key = audio, "audio_path"
    elif not video or not video.filename or not video.filename.lower().endswith(".mp4"):
        return jsonify(error="Lütfen bir MP4 dosyası seçin."), 400
    else:
        suffix = ".mp4"
        upload, path_key = video, "video_path"
    if model_name not in MODELS:
        return jsonify(error="Geçersiz model seçimi."), 400

    with lock:
        if current_job and (current_job["status"] in ("uploading", "loading", "processing")
                            or current_job.get("translation", {}).get("status") in ("loading", "processing")
                            or current_job.get("dub", {}).get("status") == "processing"):
            return jsonify(error="Bir dosya zaten işleniyor. Lütfen tamamlanmasını bekleyin."), 409
        if speech_generating or reference_uploading:
            return jsonify(error="Ses işlemi sürüyor. Lütfen tamamlanmasını bekleyin."), 409
        previous_job = current_job
        job = {"id": uuid.uuid4().hex, "status": "uploading", "progress": 0}
        current_job = job

    path = None
    try:
        if previous_job:
            cleanup_job(previous_job)
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temporary:
            path = temporary.name
            upload.save(temporary)
        with lock:
            job[path_key] = path
            job["status"] = "loading"
        threading.Thread(target=transcribe, args=(job, path, model_name), daemon=True).start()
    except Exception:
        if path and os.path.exists(path):
            os.remove(path)
        with lock:
            job.update(status="error", error="Dosya işlenmek üzere kaydedilemedi.")
        return jsonify(error=job["error"]), 500
    return jsonify(id=job["id"]), 202


@app.get("/api/transcriptions/<job_id>")
def get_transcription(job_id):
    with lock:
        if not current_job or current_job["id"] != job_id:
            return jsonify(error="İşlem bulunamadı."), 404
        return jsonify({key: value for key, value in current_job.items() if key not in ("video_path", "audio_path", "dub_path")})


@app.put("/api/transcriptions/<job_id>/sentences")
def update_transcription(job_id):
    body = request.get_json(silent=True)
    edited = body.get("sentences") if isinstance(body, dict) else None
    if not isinstance(edited, list):
        return jsonify(error="Düzenlenmiş cümleler geçersiz."), 400

    dub_path = None
    with lock:
        if not current_job or current_job["id"] != job_id:
            return jsonify(error="Transkript bulunamadı."), 404
        job = current_job
        original = job.get("sentences", [])
        if job["status"] != "done" or len(edited) != len(original):
            return jsonify(error="Transkript düzenlenemedi; sayfayı yenileyip tekrar deneyin."), 400
        if (job.get("translation", {}).get("status") in ("loading", "processing")
                or job.get("dub", {}).get("status") == "processing"):
            return jsonify(error="Çeviri veya dublaj sürerken transkript düzenlenemez."), 409
        if any(not isinstance(row, dict) or not isinstance(row.get("text"), str) for row in edited):
            return jsonify(error="Her cümlenin metni yazı olmalıdır."), 400

        sentences = [
            {**sentence, "text": row["text"].strip()}
            for sentence, row in zip(original, edited)
            if row["text"].strip()
        ]
        if not sentences:
            return jsonify(error="Transkriptte en az bir cümle kalmalıdır."), 400

        job["sentences"] = sentences
        seconds = {}
        for sentence in sentences:
            second = max(0, int(sentence["start"]))
            seconds.setdefault(second, []).append(sentence["text"])
        job["results"] = [
            {"second": second, "text": " ".join(texts)}
            for second, texts in sorted(seconds.items())
        ]
        job.pop("translation", None)
        job.pop("dub", None)
        dub_path = job.pop("dub_path", None)

    if dub_path and os.path.exists(dub_path):
        try:
            os.remove(dub_path)
        except OSError:
            pass
    return jsonify(sentences=sentences)


def translate_sentences(job, task, language):
    try:
        from translation import load_model

        to_english = load_model("tr-en")
        to_target = load_model("en-" + language) if language != "en" else None
        with lock:
            task["status"] = "processing"
        translated = []
        for index, sentence in enumerate(job["sentences"]):
            text = to_english(sentence["text"])
            if to_target:
                text = to_target(text)
            translated.append({"start": sentence["start"], "end": sentence["end"], "text": text})
            with lock:
                task["progress"] = int((index + 1) / len(job["sentences"]) * 100)
        with lock:
            task.update(status="done", results=translated)
    except Exception as exc:
        with lock:
            task.update(status="error", error=str(exc))


@app.post("/api/transcriptions/<job_id>/translations")
def create_translation(job_id):
    language = (request.get_json(silent=True) or {}).get("language")
    if language not in LANGUAGES:
        return jsonify(error="Geçersiz hedef dil."), 400
    with lock:
        if not current_job or current_job["id"] != job_id:
            return jsonify(error="Transkript bulunamadı."), 404
        if current_job["status"] != "done" or not current_job.get("sentences"):
            return jsonify(error="Çevrilecek bir transkript bulunamadı."), 400
        if (current_job.get("translation", {}).get("status") in ("loading", "processing")
                or current_job.get("dub", {}).get("status") == "processing"
                or speech_generating):
            return jsonify(error="Başka bir işlem sürüyor. Tamamlanmasını bekleyin."), 409
        job = current_job
        task = {"status": "loading", "progress": 0, "language": language}
        job["translation"] = task
    try:
        threading.Thread(target=translate_sentences, args=(job, task, language), daemon=True).start()
    except Exception:
        with lock:
            task.update(status="error", error="Çeviri başlatılamadı.")
        return jsonify(error=task["error"]), 500
    return jsonify(status="loading"), 202


def run_dub(job, task, language, sentences, gender, subtitles=False):
    path = None
    try:
        from dubbing import create_dub

        def progress(message, percent):
            with lock:
                task.update(message=message, progress=percent)

        path = create_dub(job["video_path"], sentences, language, gender, progress, subtitles=subtitles)
        with lock:
            old_path = job.get("dub_path")
            job["dub_path"] = path
            path = None
            task.update(status="done", progress=100)
        if old_path and os.path.exists(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass
    except httpx.ConnectError:
        with lock:
            task.update(status="error", error="VoiceStudio'ya bağlanılamadı. Uygulamayı bash start.sh ile başlatın.")
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", str(exc))
            if isinstance(detail, dict):
                detail = detail.get("message", str(detail))
        except ValueError:
            detail = str(exc)
        with lock:
            task.update(status="error", error=f"VoiceStudio: {detail}")
    except Exception as exc:
        with lock:
            task.update(status="error", error=str(exc))
    finally:
        if path and os.path.exists(path):
            os.remove(path)


@app.post("/api/transcriptions/<job_id>/dub")
def create_dub(job_id):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("gender") not in ("female", "male", "reference"):
        return jsonify(error="Lütfen bir ses seçin."), 400
    gender = body["gender"]
    subtitles = body.get("subtitles", False)
    if not isinstance(subtitles, bool):
        return jsonify(error="Altyazı seçimi geçersiz."), 400
    with lock:
        if reference_uploading or speech_generating:
            return jsonify(error="Başka bir ses işlemi sürüyor. Tamamlanmasını bekleyin."), 409
        if not current_job or current_job["id"] != job_id:
            return jsonify(error="Transkript bulunamadı."), 404
        translation = current_job.get("translation", {})
        if translation.get("status") != "done" or not translation.get("results"):
            return jsonify(error="Önce çeviriyi tamamlayın."), 400
        if current_job.get("dub", {}).get("status") == "processing":
            return jsonify(error="Dublaj zaten yapılıyor."), 409
        if not current_job.get("video_path") or not os.path.isfile(current_job["video_path"]):
            return jsonify(error="Orijinal video bulunamadı; yeniden yükleyin."), 400
        job = current_job
        task = {"status": "processing", "message": "Dublaj başlatılıyor", "progress": 0,
                "gender": gender, "subtitles": subtitles}
        job["dub"] = task
        language = translation["language"]
        sentences = [row.copy() for row in translation["results"]]
    try:
        threading.Thread(target=run_dub, args=(job, task, language, sentences, gender, subtitles), daemon=True).start()
    except Exception:
        with lock:
            task.update(status="error", error="Dublaj başlatılamadı.")
        return jsonify(error=task["error"]), 500
    return jsonify(status="processing"), 202


@app.get("/api/transcriptions/<job_id>/dub/download")
def download_dub(job_id):
    with lock:
        if not current_job or current_job["id"] != job_id or current_job.get("dub", {}).get("status") != "done":
            return jsonify(error="Dublajlı video bulunamadı."), 404
        path = current_job.get("dub_path")
    if not path or not os.path.isfile(path):
        return jsonify(error="Dublajlı video bulunamadı."), 404
    return send_file(path, as_attachment=True, download_name="dublaj.mp4", mimetype="video/mp4")


@app.errorhandler(RequestEntityTooLarge)
def file_too_large(_error):
    return jsonify(error="Dosya çok büyük. En fazla 1 GB yükleyebilirsiniz."), 413


if __name__ == "__main__":
    def handle_sigterm(_signum, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, handle_sigterm)
    app.run(host="127.0.0.1", port=8765, debug=False)
