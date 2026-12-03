import hashlib
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

MODELS = {
    "tr-en": ("translate-tr_en-1_5", "15217905586561fac843efb5730aabff9a1534d5a9aa3f6ebcc0f9641394ac2d"),
    "en-de": ("translate-en_de-1_3", "6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1"),
    "en-fr": ("translate-en_fr-1_9", "3a65ed83364f4e7b06e30f9dd823db1934899ed3ce839e63f46dc7b09dc797b4"),
    "en-es": ("translate-en_es-1_0", "d698d0ef87ad70d5d184b7fa6965905bf4368f09a2bb9ffb165a79bac96af0c4"),
}
CACHE = Path.home() / ".cache" / "video-transkript"


def install_archive(pair, archive, cache=CACHE):
    name, expected = MODELS[pair]
    digest = hashlib.sha256()
    with open(archive, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"{pair} modelinin doğrulaması başarısız.")
    cache.mkdir(parents=True, exist_ok=True)
    destination = cache / name
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        staging = Path(temp) / name
        staging.mkdir()
        with zipfile.ZipFile(archive) as package:
            files = [entry for entry in package.namelist() if not entry.endswith("/")]
            tokenizers = [entry for entry in files if entry.endswith("/sentencepiece.model")]
            if len(tokenizers) != 1:
                raise ValueError("Model biçimi tanınamadı.")
            root = tokenizers[0].rsplit("/", 1)[0]
            wanted = [tokenizers[0]] + [
                entry for entry in files
                if entry.startswith(root + "/model/") and "/" not in entry[len(root + "/model/"):]
            ]
            if root + "/model/model.bin" not in wanted:
                raise ValueError("Model dosyası bulunamadı.")
            for entry in wanted:
                relative = entry[len(root) + 1:]
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with package.open(entry) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
        if not destination.exists():
            staging.rename(destination)
    return destination


def ensure_model(pair):
    name, _ = MODELS[pair]
    destination = CACHE / name
    if (destination / "model" / "model.bin").is_file() and (destination / "sentencepiece.model").is_file():
        return destination
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
        archive = Path(temp) / "model.argosmodel"
        request = urllib.request.Request(
            f"https://argos-net.com/v1/{name}.argosmodel",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(request, timeout=60) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        return install_archive(pair, archive)


def load_model(pair):
    import ctranslate2
    import sentencepiece

    directory = ensure_model(pair)
    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(directory / "sentencepiece.model"))
    translator = ctranslate2.Translator(str(directory / "model"), device="cpu", compute_type="int8")

    def translate(text):
        tokens = tokenizer.encode(text, out_type=str)
        result = translator.translate_batch([tokens], beam_size=4, length_penalty=0.2, replace_unknowns=True)
        return tokenizer.decode(result[0].hypotheses[0]).replace("▁", " ").strip()

    return translate
