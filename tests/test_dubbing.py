import json
import io
import os
import tempfile
import unittest
from unittest.mock import patch

import httpx

import dubbing


class DubbingTests(unittest.TestCase):
    def test_srt_preserves_timing_and_text(self):
        srt = dubbing.make_srt([{"start": 1.25, "end": 2.4, "text": "Hello."}])
        self.assertIn("00:00:01,250 --> 00:00:02,400\nHello.", srt)

    def test_dub_uses_selected_voice_without_original_or_background(self):
        captured = []
        def handler(request):
            captured.append(request)
            if request.url.path == "/profiles":
                return httpx.Response(200, json=[{
                    "id": "female-profile", "name": dubbing.VOICE_NAMES["female"],
                    "kind": "design", "instruct": "female", "seed": 42, "is_locked": False,
                }])
            if request.url.path == "/dub/upload":
                return httpx.Response(202, json={"job_id": "job", "task_id": "prep"})
            if request.url.path == "/tasks/stream/prep":
                return httpx.Response(200, text='data: {"type":"demucs_done","has_bg":true}\n\ndata: {"type":"ready"}\n\n')
            if request.url.path == "/dub/import-srt/job":
                return httpx.Response(200, json={"segments": [{"id": 0, "start": 1, "end": 2, "text": "Hello."}]})
            if request.url.path == "/dub/generate/job":
                return httpx.Response(200, json={"task_id": "generate"})
            if request.url.path == "/tasks/stream/generate":
                return httpx.Response(200, text='data: {"type":"done"}\n\n')
            if request.url.path == "/dub/download/job":
                return httpx.Response(200, content=b"video")
            return httpx.Response(404)

        original_client = httpx.Client
        def client(**kwargs):
            return original_client(transport=httpx.MockTransport(handler), **kwargs)
        with tempfile.NamedTemporaryFile(suffix=".mp4") as video, patch("dubbing.httpx.Client", side_effect=client):
            path = dubbing.create_dub(video.name, [{"start": 1, "end": 2, "text": "Hello."}], "en", "female", lambda *_: None)
        try:
            with open(path, "rb") as result:
                self.assertEqual(result.read(), b"video")
            request = next(row for row in captured if row.url.path == "/dub/generate/job")
            payload = json.loads(request.content)
            self.assertEqual(payload["segments"][0]["text"], "Hello.")
            self.assertEqual(payload["segments"][0]["profile_id"], "female-profile")
            download = next(row for row in captured if row.url.path == "/dub/download/job")
            self.assertEqual(download.url.params["preserve_bg"], "false")
            self.assertEqual(download.url.params["include_tracks"], "en")
        finally:
            os.remove(path)

    def test_creates_requested_gender_profile_when_missing(self):
        requests = []
        def handler(request):
            requests.append(request)
            if request.method == "GET":
                return httpx.Response(200, json=[])
            return httpx.Response(200, json={"id": "male-profile", "instruct": "male"})
        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(dubbing.voice_profile(client, "male"), "male-profile")
        self.assertIn(b'instruct=male', requests[-1].content)

    def test_reference_upload_creates_then_replaces_same_profile(self):
        requests = []
        profile = {"id": "ref-id", "name": dubbing.REFERENCE_NAME, "kind": "clone",
                   "ref_audio_path": "ref.wav", "audio_url": "/profiles/ref-id/audio"}
        def handler(request):
            requests.append(request)
            if request.method == "GET":
                return httpx.Response(200, json=[] if len(requests) == 1 else [profile])
            return httpx.Response(200, json=profile)
        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(handler)) as client:
            dubbing.save_reference(client, io.BytesIO(b"first"), "voice.wav", "Hello.")
            dubbing.save_reference(client, io.BytesIO(b"second"), "voice.mp3", "New words.")
            self.assertEqual(dubbing.voice_profile(client, "reference"), "ref-id")
        self.assertEqual(requests[1].method, "POST")
        self.assertIn(b"first", requests[1].content)
        self.assertIn(b"Hello.", requests[1].content)
        self.assertEqual(requests[3].method, "PUT")
        self.assertEqual(requests[3].url.path, "/profiles/ref-id/audio")
        self.assertIn(b"second", requests[3].content)
        self.assertIn(b"New words.", requests[3].content)

    def test_missing_reference_does_not_fall_back_to_design(self):
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=[]))
        with httpx.Client(base_url="http://localhost", transport=transport) as client:
            with self.assertRaisesRegex(ValueError, "Referans ses bulunamadı"):
                dubbing.voice_profile(client, "reference")

    def test_reference_and_subtitles_use_final_imported_cues(self):
        captured = []
        def handler(request):
            captured.append(request)
            if request.url.path == "/profiles":
                return httpx.Response(200, json=[{
                    "id": "ref-id", "name": dubbing.REFERENCE_NAME, "kind": "clone",
                    "audio_url": "/profiles/ref-id/audio",
                }])
            if request.url.path == "/dub/upload":
                return httpx.Response(200, json={"job_id": "job", "task_id": "prep"})
            if request.url.path == "/tasks/stream/prep":
                return httpx.Response(200, text='data: {"type":"cached","has_bg":false}\n\ndata: {"type":"ready"}\n\n')
            if request.url.path == "/dub/import-srt/job":
                return httpx.Response(200, json={"segments": [
                    {"id": 0, "start": 0.1, "end": 1, "text": "Hello."},
                    {"id": 1, "start": 1, "end": 2, "text": "Again."},
                ]})
            if request.url.path == "/dub/generate/job":
                return httpx.Response(200, json={"task_id": "generate"})
            if request.url.path == "/tasks/stream/generate":
                return httpx.Response(200, text='data: {"type":"done"}\n\n')
            if request.url.path == "/dub/download/job":
                return httpx.Response(200, content=b"video")
            return httpx.Response(404)
        original_client = httpx.Client
        def client(**kwargs):
            return original_client(transport=httpx.MockTransport(handler), **kwargs)
        sentences = [{"start": 0, "end": 1, "text": "Hello."}, {"start": 1, "end": 2, "text": "Again."}]
        intermediate = []
        def render(video_path, rows, progress):
            self.assertEqual(rows[0]["start"], 0.1)
            intermediate.append(video_path)
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as output:
                output.write(b"subtitled")
                return output.name
        with tempfile.NamedTemporaryFile(suffix=".mp4") as video, patch(
            "dubbing.httpx.Client", side_effect=client
        ), patch("subtitles.burn_subtitles", side_effect=render):
            path = dubbing.create_dub(video.name, sentences, "en", "reference", lambda *_: None, subtitles=True)
        try:
            self.assertFalse(os.path.exists(intermediate[0]))
            with open(path, "rb") as output:
                self.assertEqual(output.read(), b"subtitled")
            request = next(row for row in captured if row.url.path == "/dub/generate/job")
            self.assertEqual([row["profile_id"] for row in json.loads(request.content)["segments"]], ["ref-id", "ref-id"])
            download = next(row for row in captured if row.url.path == "/dub/download/job")
            self.assertEqual(download.url.params["preserve_bg"], "false")
            self.assertEqual(download.url.params["include_tracks"], "en")
        finally:
            os.remove(path)

    def test_ready_does_not_require_background(self):
        for event in ('{"type":"demucs_done","has_bg":false}', '{"type":"cached"}'):
            with self.subTest(event=event), httpx.Client(
                base_url="http://localhost", transport=httpx.MockTransport(lambda request: httpx.Response(
                    200, text=f'data: {event}\n\ndata: {{"type":"ready"}}\n\n'
                ))
            ) as client:
                dubbing.wait_for_task(client, "prep", "ready", lambda *_: None)


if __name__ == "__main__":
    unittest.main()
