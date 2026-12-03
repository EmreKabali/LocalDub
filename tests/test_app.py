import os
import io
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app


class TranscriptionTests(unittest.TestCase):
    def setUp(self):
        app.current_job = None
        app.reference_uploading = False
        self.client = app.app.test_client()

    def tearDown(self):
        app.current_job = None

    def test_groups_words_by_start_second_across_segments(self):
        word = lambda start, text: SimpleNamespace(start=start, word=text)
        segments = [
            SimpleNamespace(words=[word(0.1, " Merhaba"), word(0.8, " dünya")], end=1.1),
            SimpleNamespace(words=[word(1.2, " nasılsın?"), word(0.9, " güzel")], end=2),
        ]
        progress = []
        self.assertEqual(app.group_words(segments, progress.append, 2), [
            {"second": 0, "text": "Merhaba dünya güzel"},
            {"second": 1, "text": "nasılsın?"},
        ])
        self.assertEqual(progress, [55, 99])

    def test_sentences_keep_word_timestamps_across_segments(self):
        word = lambda start, end, text: SimpleNamespace(start=start, end=end, word=text)
        segments = [
            SimpleNamespace(words=[word(0.1, 0.6, "Merhaba"), word(0.7, 1.2, "dünya.")], end=1.2),
            SimpleNamespace(words=[word(2, 2.5, "Devam")], end=2.5),
        ]
        sentences = []
        app.group_words(segments, sentences=sentences)
        self.assertEqual(sentences, [
            {"start": 0.1, "end": 1.2, "text": "Merhaba dünya."},
            {"start": 2, "end": 2.5, "text": "Devam"},
        ])

    def test_upload_validation_and_busy_job(self):
        self.assertEqual(self.client.post("/api/transcriptions").status_code, 400)
        app.current_job = {"id": "test", "status": "processing"}
        import io
        response = self.client.post("/api/transcriptions", data={
            "video": (io.BytesIO(b"video"), "video.mp4"), "model": "small"
        })
        self.assertEqual(response.status_code, 409)

    def test_audio_screen_and_video_screen_have_separate_uploads(self):
        video_page = self.client.get("/").get_data(as_text=True)
        audio_page = self.client.get("/audio").get_data(as_text=True)
        self.assertIn('name="video" type="file"', video_page)
        self.assertNotIn('id="audio" name="audio"', video_page)
        self.assertIn('id="audio" name="audio"', audio_page)
        self.assertNotIn('name="video" type="file"', audio_page)

    def test_audio_uploads_use_transcription_worker_and_cleanup(self):
        for filename, suffix in (("recording.MP3", ".mp3"), ("recording.wav", ".wav")):
            with self.subTest(filename=filename), patch("app.threading.Thread") as thread:
                previous_path = app.current_job.get("audio_path") if app.current_job else None
                if app.current_job:
                    app.current_job["status"] = "done"
                response = self.client.post("/api/transcriptions", data={
                    "audio": (io.BytesIO(b"audio data"), filename), "model": "base"
                })
                self.assertEqual(response.status_code, 202)
                job = app.current_job
                self.addCleanup(app.cleanup_job, job)
                path = job["audio_path"]
                self.assertTrue(path.endswith(suffix))
                with open(path, "rb") as saved:
                    self.assertEqual(saved.read(), b"audio data")
                self.assertEqual(thread.call_args.kwargs["args"], (job, path, "base"))
                self.assertNotIn("audio_path", self.client.get(
                    f"/api/transcriptions/{job['id']}").get_json())
                if previous_path:
                    self.assertFalse(os.path.exists(previous_path))

    def test_audio_upload_validation_and_busy_job(self):
        for data in (
            {"audio": (io.BytesIO(b"audio"), "recording.ogg")},
            {"audio": (io.BytesIO(b"audio"), "recording.mp3"), "model": "invalid"},
            {"audio": (io.BytesIO(b"audio"), "recording.wav"),
             "video": (io.BytesIO(b"video"), "video.mp4")},
        ):
            self.assertEqual(self.client.post("/api/transcriptions", data=data).status_code, 400)
        app.current_job = {"id": "test", "status": "processing"}
        response = self.client.post("/api/transcriptions", data={
            "audio": (io.BytesIO(b"audio"), "recording.wav")
        })
        self.assertEqual(response.status_code, 409)

    def test_audio_transcription_failure_cleans_up(self):
        import sys
        fake_module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("hata")))
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as file:
            path = file.name
        job = {"status": "loading", "audio_path": path}
        with patch.dict(sys.modules, {"faster_whisper": fake_module}):
            app.transcribe(job, path, "tiny")
        self.assertEqual(job["status"], "error")
        self.assertFalse(os.path.exists(path))

    def test_audio_upload_completes_transcription_and_can_be_edited(self):
        import sys
        word = SimpleNamespace(start=0.1, end=0.5, word="Merhaba.")
        segment = SimpleNamespace(words=[word], end=0.5)
        model = SimpleNamespace(transcribe=lambda *args, **kwargs: (
            iter([segment]), SimpleNamespace(duration=1)))
        fake_module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: model)

        def run_thread(*, target, args, daemon):
            return SimpleNamespace(start=lambda: target(*args))

        with patch.dict(sys.modules, {"faster_whisper": fake_module}), \
                patch("app.threading.Thread", side_effect=run_thread):
            response = self.client.post("/api/transcriptions", data={
                "audio": (io.BytesIO(b"audio"), "recording.wav"), "model": "tiny"
            })
        self.addCleanup(app.cleanup_job, app.current_job)
        job_id = response.get_json()["id"]
        result = self.client.get(f"/api/transcriptions/{job_id}").get_json()
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["sentences"], [{"start": 0.1, "end": 0.5, "text": "Merhaba."}])
        response = self.client.put(f"/api/transcriptions/{job_id}/sentences", json={
            "sentences": [{"text": "Merhaba dünya."}]
        })
        self.assertEqual(response.get_json()["sentences"][0]["text"], "Merhaba dünya.")

    def test_audio_job_cannot_create_video_dub(self):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as file:
            path = file.name
        app.current_job = {
            "id": "test", "status": "done", "audio_path": path,
            "translation": {"status": "done", "language": "en",
                            "results": [{"start": 0, "end": 1, "text": "Hello."}]},
        }
        self.addCleanup(app.cleanup_job, app.current_job)
        response = self.client.post("/api/transcriptions/test/dub", json={"gender": "female"})
        self.assertEqual(response.status_code, 400)

    def test_transcribe_keeps_video_and_publishes_result(self):
        import sys
        word = SimpleNamespace(start=2.2, word=" Merhaba")
        segment = SimpleNamespace(words=[word], end=3)
        model = SimpleNamespace(transcribe=lambda *args, **kwargs: (iter([segment]), SimpleNamespace(duration=3)))
        fake_module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: model)
        job = {"status": "loading"}
        with tempfile.NamedTemporaryFile(delete=False) as file:
            path = file.name
        job["video_path"] = path
        with patch.dict(sys.modules, {"faster_whisper": fake_module}):
            app.transcribe(job, path, "tiny")
        self.assertTrue(os.path.exists(path))
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["results"], [{"second": 2, "text": "Merhaba"}])
        app.cleanup_job(job)
        self.assertFalse(os.path.exists(path))

    def test_transcribe_cleans_up_on_error(self):
        import sys
        fake_module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("hata")))
        job = {"status": "loading"}
        with tempfile.NamedTemporaryFile(delete=False) as file:
            path = file.name
        job["video_path"] = path
        with patch.dict(sys.modules, {"faster_whisper": fake_module}):
            app.transcribe(job, path, "tiny")
        self.assertFalse(os.path.exists(path))
        self.assertEqual(job["status"], "error")

    def test_translation_chains_models_and_preserves_times(self):
        job = {"sentences": [{"start": 1.1, "end": 2.7, "text": "Merhaba."}]}
        task = {}
        def load(pair):
            return lambda text: pair + ":" + text
        with patch("translation.load_model", side_effect=load):
            app.translate_sentences(job, task, "de")
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["results"], [{"start": 1.1, "end": 2.7, "text": "en-de:tr-en:Merhaba."}])

    def test_translation_rejects_bad_language_and_concurrent_work(self):
        job = {"id": "test", "status": "done", "sentences": [{"start": 0, "end": 1, "text": "Merhaba."}]}
        app.current_job = job
        self.assertEqual(self.client.post("/api/transcriptions/test/translations", json={"language": "xx"}).status_code, 400)
        job["translation"] = {"status": "processing"}
        self.assertEqual(self.client.post("/api/transcriptions/test/translations", json={"language": "en"}).status_code, 409)

    def test_translation_error_leaves_transcript_available(self):
        job = {"sentences": [{"start": 0, "end": 1, "text": "Merhaba."}]}
        task = {}
        with patch("translation.load_model", side_effect=OSError("indirme başarısız")):
            app.translate_sentences(job, task, "en")
        self.assertEqual(task["status"], "error")
        self.assertEqual(job["sentences"][0]["text"], "Merhaba.")

    def test_dub_requires_finished_translation(self):
        app.current_job = {"id": "test", "status": "done"}
        self.assertEqual(self.client.post("/api/transcriptions/test/dub", json={"gender": "female"}).status_code, 400)
        self.assertEqual(self.client.get("/api/transcriptions/test/dub/download").status_code, 404)

    def test_dub_rejects_missing_or_invalid_gender(self):
        app.current_job = {"id": "test", "status": "done"}
        self.assertEqual(self.client.post("/api/transcriptions/test/dub").status_code, 400)
        self.assertEqual(self.client.post("/api/transcriptions/test/dub", json={"gender": "other"}).status_code, 400)

    def test_reference_upload_and_status(self):
        profile = {"id": "ref", "kind": "clone", "audio_url": "/profiles/ref/audio"}
        with patch("dubbing.reference_profile", return_value=profile), patch("dubbing.save_reference", return_value=profile) as save:
            self.assertTrue(self.client.get("/api/reference-voice").get_json()["available"])
            response = self.client.post("/api/reference-voice", data={
                "audio": (io.BytesIO(b"audio"), "voice.wav"), "text": "Sample text"
            })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["available"])
        self.assertEqual(save.call_args.args[2:], ("voice.wav", "Sample text"))
        self.assertFalse(app.reference_uploading)

    def test_reference_upload_rejects_invalid_and_during_dub(self):
        self.assertEqual(self.client.post("/api/reference-voice", data={
            "audio": (io.BytesIO(b"audio"), "voice.txt"),
        }).status_code, 400)
        app.current_job = {"id": "test", "status": "done", "dub": {"status": "processing"}}
        self.assertEqual(self.client.post("/api/reference-voice", data={
            "audio": (io.BytesIO(b"audio"), "voice.wav"),
        }).status_code, 409)

    def test_dub_waits_for_reference_upload(self):
        app.reference_uploading = True
        self.assertEqual(self.client.post("/api/transcriptions/test/dub", json={"gender": "reference"}).status_code, 409)

    def test_subtitle_choice_is_validated_and_passed_to_worker(self):
        self.assertEqual(self.client.post("/api/transcriptions/test/dub", json={
            "gender": "reference", "subtitles": "true",
        }).status_code, 400)
        with tempfile.NamedTemporaryFile() as video:
            app.current_job = {
                "id": "test", "status": "done", "video_path": video.name,
                "translation": {"status": "done", "language": "en",
                                "results": [{"start": 0, "end": 1, "text": "Hello."}]},
            }
            with patch("app.threading.Thread") as thread:
                response = self.client.post("/api/transcriptions/test/dub", json={
                    "gender": "reference", "subtitles": True,
                })
            self.assertEqual(response.status_code, 202)
            self.assertTrue(thread.call_args.kwargs["args"][-1])

    def test_subtitle_choice_reaches_dubbing_and_failure_preserves_old_output(self):
        job = {"video_path": "source.mp4", "dub_path": "old.mp4"}
        task = {}
        with patch("dubbing.create_dub", side_effect=RuntimeError("render failed")) as create:
            app.run_dub(job, task, "en", [], "reference", True)
        self.assertTrue(create.call_args.kwargs["subtitles"])
        self.assertEqual(task["status"], "error")
        self.assertEqual(job["dub_path"], "old.mp4")

    def test_subtitles_are_not_rendered_when_disabled(self):
        job = {"video_path": "source.mp4"}
        task = {}
        with patch("dubbing.create_dub", return_value="dub.mp4"), patch("subtitles.burn_subtitles") as render:
            app.run_dub(job, task, "en", [], "reference")
        self.assertEqual(task["status"], "done")
        render.assert_not_called()

    def test_reference_upload_error_releases_lock(self):
        with patch("dubbing.save_reference", side_effect=RuntimeError("kayıt başarısız")):
            response = self.client.post("/api/reference-voice", data={
                "audio": (io.BytesIO(b"audio"), "voice.wav"),
            })
        self.assertEqual(response.status_code, 502)
        self.assertFalse(app.reference_uploading)

    def test_private_paths_are_not_returned_to_browser(self):
        app.current_job = {"id": "test", "status": "done", "video_path": "/tmp/private", "dub_path": "/tmp/dub"}
        data = self.client.get("/api/transcriptions/test").get_json()
        self.assertNotIn("video_path", data)
        self.assertNotIn("dub_path", data)


if __name__ == "__main__":
    unittest.main()
