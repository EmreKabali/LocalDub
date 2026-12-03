import json
import os
import tempfile

import httpx

VOICE_STUDIO = "http://127.0.0.1:3900"
LANGUAGES = {"en": "English", "de": "German", "fr": "French", "es": "Spanish"}
VOICE_NAMES = {"female": "Video Transkript Kadın", "male": "Video Transkript Erkek"}
REFERENCE_NAME = "Video Transkript Referans Ses"
TIMEOUT = httpx.Timeout(180, connect=5)


def reference_profile(client):
    response = client.get("/profiles")
    response.raise_for_status()
    return next((profile for profile in response.json()
                 if profile.get("name") == REFERENCE_NAME and profile.get("kind") == "clone"), None)


def save_reference(client, audio, filename, text):
    profile = reference_profile(client)
    files = {"ref_audio": (filename, audio, "application/octet-stream")}
    if profile:
        response = client.put(f"/profiles/{profile['id']}/audio",
                              data={"ref_text": text, "instruct": ""}, files=files)
    else:
        response = client.post("/profiles", data={
            "name": REFERENCE_NAME, "kind": "clone", "ref_text": text,
            "language": "Auto", "seed": "42",
        }, files=files)
    response.raise_for_status()
    profile = response.json()
    if not profile.get("id") or profile.get("kind") != "clone":
        raise RuntimeError("Referans ses profili oluşturulamadı.")
    return profile


def srt_time(seconds):
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3600000)
    minutes, milliseconds = divmod(milliseconds, 60000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def make_srt(sentences):
    return "\n\n".join(
        f"{index}\n{srt_time(row['start'])} --> {srt_time(max(row['end'], row['start'] + 0.001))}\n{row['text']}"
        for index, row in enumerate(sentences, 1)
    ) + "\n"


def wait_for_task(client, task_id, expected, progress):
    seen = False
    with client.stream("GET", f"/tasks/stream/{task_id}") as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:].strip())
            kind = event.get("type")
            if kind in ("error", "cancelled"):
                raise RuntimeError(event.get("error") or "VoiceStudio işlemi tamamlayamadı.")
            if kind == "progress" and event.get("total"):
                progress("Ses üretiliyor", int(event["current"] / event["total"] * 100))
            if kind == "demucs_progress":
                progress("Müzik ve ortam sesi ayrılıyor", int(event.get("percent", 0)))
            if kind == expected:
                seen = True
                break
    if not seen:
        raise RuntimeError("VoiceStudio işlemi tamamlanmadan bağlantı kesildi.")


def voice_profile(client, gender):
    if gender == "reference":
        profile = reference_profile(client)
        if not profile or not profile.get("id") or not profile.get("audio_url"):
            raise ValueError("Referans ses bulunamadı. Lütfen yeniden yükleyin.")
        return profile["id"]
    if gender not in VOICE_NAMES:
        raise ValueError("Geçersiz ses seçimi.")
    response = client.get("/profiles")
    response.raise_for_status()
    for profile in response.json():
        if (profile.get("name") == VOICE_NAMES[gender] and profile.get("kind") == "design"
                and profile.get("instruct") == gender and profile.get("seed") == 42
                and not profile.get("is_locked")):
            return profile["id"]
    response = client.post("/profiles", data={
        "name": VOICE_NAMES[gender], "kind": "design", "instruct": gender,
        "vd_states": json.dumps({"Gender": gender}), "seed": "42", "language": "English",
    })
    response.raise_for_status()
    profile = response.json()
    if not profile.get("id") or profile.get("instruct") != gender:
        raise RuntimeError("Seçilen ses profili oluşturulamadı.")
    return profile["id"]


def create_dub(video_path, sentences, language, gender, progress, subtitles=False):
    if language not in LANGUAGES or not sentences:
        raise ValueError("Çevrilmiş cümleler veya hedef dil bulunamadı.")
    with httpx.Client(base_url=VOICE_STUDIO, timeout=TIMEOUT, trust_env=False) as client:
        progress("Ses profili hazırlanıyor", 0)
        profile_id = voice_profile(client, gender)
        progress("Video hazırlanıyor", 0)
        with open(video_path, "rb") as video:
            response = client.post(
                "/dub/upload",
                data={"source_lang": "tr"},
                files={"video": ("video.mp4", video, "video/mp4")},
            )
        response.raise_for_status()
        upload = response.json()
        studio_id = upload["job_id"]
        wait_for_task(client, upload["task_id"], "ready", progress)

        response = client.post(
            f"/dub/import-srt/{studio_id}",
            files={"file": ("translation.srt", make_srt(sentences).encode("utf-8"), "application/x-subrip")},
        )
        response.raise_for_status()
        imported = response.json()["segments"]
        if len(imported) != len(sentences):
            raise RuntimeError("Bazı çeviri cümleleri video zamanına sığmadı; dublaj durduruldu.")
        segments = [
            {"start": row["start"], "end": row["end"], "text": row["text"], "profile_id": profile_id}
            for row in imported
        ]
        progress("Ses modeli hazırlanıyor", 0)
        response = client.post(f"/dub/generate/{studio_id}", json={
            "segments": segments, "segment_ids": [str(row["id"]) for row in imported],
            "language": LANGUAGES[language], "language_code": language, "timing_strategy": "strict_slot",
        })
        response.raise_for_status()
        wait_for_task(client, response.json()["task_id"], "done", progress)
        progress("Dublajlı MP4 hazırlanıyor", 99)
        path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as output:
                path = output.name
                with client.stream("GET", f"/dub/download/{studio_id}",
                                   params={"preserve_bg": "false", "include_tracks": language}) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            if subtitles:
                from subtitles import burn_subtitles

                subtitled_path = burn_subtitles(path, imported, progress)
                os.remove(path)
                path = subtitled_path
            return path
        except Exception:
            if path and os.path.exists(path):
                os.remove(path)
            raise
