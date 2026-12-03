# LocalDub

## Before and after

**Before:** Original video with Turkish speech.

https://github.com/user-attachments/assets/a1582f86-e152-4b39-b923-23acbb605b55

**After:** The same video dubbed in German with LocalDub.

https://github.com/user-attachments/assets/164cb4c3-f5dd-4dc4-8713-00a80123536b

LocalDub turns Turkish speech in videos and audio files into text. It can also translate the text and create dubbed videos.

**Your files are processed on your own computer.** LocalDub does not send your video, audio, or transcript to an online transcription or translation service. It needs internet access to install the software and download models the first time you use them.

The app and setup messages are currently in Turkish.

## What you can do

- Transcribe Turkish speech from MP4 videos and MP3 or WAV audio files.
- Edit the transcript and download it as TXT or SRT.
- Translate the transcript into English, German, French, or Spanish.
- Create a dubbed MP4 video with a female, male, or reference voice.
- Optionally add translated subtitles to a dubbed video.
- Generate speech from text using a reference voice.

Translation and dubbing quality may vary. Timestamps are estimates. German, French, and Spanish translations go through English, so some meaning may change.

## Requirements

Install these tools before you run the setup script:

- **Python 3.11 or 3.12**, with `pip` and `venv`
- **Git**
- **Node.js 22 or newer**, with npm
- **FFmpeg**, including `ffmpeg` and `ffprobe`
- On Windows: **Microsoft Visual C++ 2015–2022 Redistributable**

All tools must be available in your terminal's PATH. Open a new terminal after installing them.

You also need an internet connection and at least 10 GB of free disk space. Models and cached files can need more space over time. Downloading and processing can take a long time.

- **macOS:** Apple Silicon and native ARM Python are required. The current VoiceStudio dependencies do not support Intel Macs.
- **Linux:** Install a compatible Python version and its `venv` package.
- **Windows:** Use PowerShell. Windows on ARM is experimental and may not work with all dependencies.

The setup uses CPU dependencies by default. GPU acceleration is not guaranteed. Windows and Linux setup have not yet been tested end to end.

### Install the required tools

On macOS, if you already have [Homebrew](https://brew.sh/):

```bash
brew install python@3.11 git node ffmpeg
```

On Linux, use your distribution's package manager to install Git, FFmpeg, Python 3.11 or 3.12 with `venv` and `pip`, and Node.js 22 or newer. Some distributions provide an older Node.js version; check `node --version` after installing it.

On Windows, install [Python](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads), [Node.js](https://nodejs.org/), [FFmpeg](https://ffmpeg.org/download.html), and the [Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). Select the option to add Python to PATH during installation. Make sure both `ffmpeg` and `ffprobe` are on PATH.

The LocalDub setup script does **not** install these system tools for you. It reports missing or incompatible tools.

## Installation

Download or clone this project from GitHub, then open a terminal in the project folder.

On macOS or Linux:

```bash
bash setup.sh
```

On Windows, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

When asked for a VoiceStudio folder, enter a path **outside the project folder**, such as `~/VoiceStudio` on macOS/Linux or `D:\VoiceStudio` on Windows. The installer stores VoiceStudio source code, data, models, and cache there.

The installer downloads [VoiceStudio](https://github.com/debpalash/VoiceStudio) version `v0.5.8`, its dependencies, the Python packages used by LocalDub, and the npm packages used for subtitles. It does not change system packages.

You can run setup again. It will not overwrite a different or modified VoiceStudio repository. If an existing project `.venv` uses a Python version other than 3.11 or 3.12, rename that folder and run setup again.

## Start the app

From the project folder, run:

**macOS / Linux**

```bash
bash start.sh
```

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Wait for the app to start, then open **http://127.0.0.1:8765** in your browser. Keep the terminal open while using the app. Press `Ctrl+C` to stop it. On macOS, you can also use the `Baslat.command` menu.

Ports `3900` and `8765` must be free. The local VoiceStudio folder path is saved in `.local-config.json`; this file is not included in Git.

## Review model licenses

VoiceStudio requires you to review and accept the OmniVoice and Higgs tokenizer terms before you can generate speech or dub a video. Acceptance is not automatic.

Start the app first. Then open **another terminal** in the project folder and run:

**macOS / Linux**

```bash
.venv/bin/python model_licenses.py
```

**Windows**

```powershell
.\.venv\Scripts\python.exe model_licenses.py
```

The script shows the license information for each model. Read the linked terms and check that you have the required rights. If you agree, type `evet` (Turkish for “yes”) for each model. If you do not accept, you can still use transcription and translation.

Acceptance does not give you commercial rights. The [OmniVoice model](https://huggingface.co/k2-fsa/OmniVoice) has non-commercial terms, and the [Higgs tokenizer](https://huggingface.co/eustlb/higgs-audio-v2-tokenizer) has separate terms that require review. Check all applicable licenses before use. VoiceStudio is licensed under AGPL-3.0; also check the [Remotion license](https://www.remotion.dev/license) for your use.

## Commercial use and licenses

Code licenses and model licenses are different. Running the app locally or accepting a model's terms does not automatically give you commercial rights.

| Component | Commercial use |
| --- | --- |
| [OmniVoice model](https://huggingface.co/k2-fsa/OmniVoice) | Its model weights are CC-BY-NC and do not permit commercial use under those terms. Its code has a separate Apache 2.0 license. Do not use the current model for commercial speech or dubbing without appropriate rights. |
| [Higgs tokenizer](https://huggingface.co/bosonai/higgs-audio-v2-tokenizer/blob/main/LICENSE) | Separate Boson and Meta terms and notice requirements apply. Check the rights for the version used by VoiceStudio. |
| [VoiceStudio](https://github.com/debpalash/VoiceStudio/blob/v0.5.8/LICENSE) | AGPL-3.0 permits commercial use, but distributing it or making a modified version available over a network can create source-code obligations. |
| [Remotion 4.0.409](https://github.com/remotion-dev/remotion/blob/v4.0.409/LICENSE.md) | Individuals and for-profit companies with up to three employees can use it commercially under the free license. Other organizations may need a company license. Check the full terms. |
| [Whisper models](https://huggingface.co/Systran/faster-whisper-small) | The Tiny, Base, and Small models used here are marked MIT, which permits commercial use subject to its notice requirements. |
| [FFmpeg](https://ffmpeg.org/legal.html) | LGPL or GPL obligations depend on the build. Codec patents may also apply. |
| Argos translation models and other dependencies | The licenses of the exact model files and all transitive dependencies have not yet been individually verified. |

This table is not a complete license audit or legal advice. Review the licenses for your use and distribution, and seek legal advice where needed.

## How to use LocalDub

### Transcribe and translate

1. Select **Video transkripti** for an MP4 video, or **Ses transkripti** for an MP3 or WAV file.
2. Choose a file and a speech model. `Tiny` is faster; `Small` is usually more accurate but slower.
3. Click **Transkripti oluştur** and wait for the transcript.
4. Edit sentences if needed and click **Düzenlemeleri kaydet**. Download the result as TXT or SRT.
5. To translate, choose a target language and click **Çeviriyi oluştur**. You can also download the translation as TXT or SRT.

The file size limit is 1 GB. Only one file can be processed at a time.

### Dub a video

After translating an MP4 video, choose a voice under **Video dublajı**. Optionally select **Çevrilen dilde altyazı ekle** to burn translated subtitles into the video. Click **Dublajlı videoyu oluştur**, then download the MP4.

The output contains the new dubbed voice only. The original speech, music, and background audio are not included. Burning subtitles re-encodes the video and takes extra time.

### Use a reference voice

Under **Referans ses**, upload a clean 3–10 second recording of one person. You must have permission to use the voice. You can also enter the words spoken in the recording.

The reference voice is stored by VoiceStudio and is selected by default for later dubbing. Uploading a new reference replaces the previous one. You can also use it under **Metinden ses üret** to generate a WAV file from text.

## Local files and privacy

Transcription, translation, voice generation, and dubbing run locally. Models are downloaded when first needed. Subtitle rendering may also download Chrome Headless Shell on first use.

LocalDub keeps the original uploaded file and dubbed output temporarily until you upload another file or stop the app normally. Temporary files may remain after an unexpected shutdown. Download your results if you want to keep them; transcripts in memory are lost when the app stops.

VoiceStudio keeps reference voices, processed videos, and intermediate files in the folder you selected during setup, including `data/dub_jobs`. Translation models are cached in `~/.cache/video-transkript`.

## Tests

On macOS/Linux:

```bash
.venv/bin/python -m unittest discover -s tests
npm test
```

On Windows:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
npm test
```
