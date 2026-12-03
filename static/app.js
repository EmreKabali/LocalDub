const form = document.querySelector("#form");
const status = document.querySelector("#status");
const progress = document.querySelector("#progress");
const submit = document.querySelector("#submit");
const isAudio = document.body.dataset.source === "audio";
const resultsSection = document.querySelector("#results");
const transcript = document.querySelector("#transcript");
const transcriptSave = document.querySelector("#transcript-save");
const transcriptEditStatus = document.querySelector("#transcript-edit-status");
let sentences = [];
let transcriptDirty = false;
let currentId = null;
let translations = [];
let translatedLanguage = "";

const referenceForm = document.querySelector("#reference-form");
const referenceStatus = document.querySelector("#reference-status");
const referenceSubmit = document.querySelector("#reference-submit");
const referenceOption = document.querySelector('#voice-gender option[value="reference"]');
const voiceSelect = document.querySelector("#voice-gender");
const speechForm = document.querySelector("#speech-form");
const speechText = document.querySelector("#speech-text");
const speechSubmit = document.querySelector("#speech-submit");
const speechStatus = document.querySelector("#speech-status");
const speechResult = document.querySelector("#speech-result");
const speechAudio = document.querySelector("#speech-audio");
const speechDownload = document.querySelector("#speech-download");
let speechAudioUrl = null;
let referenceVersion = 0;

function showReference(available) {
  referenceOption.hidden = !available;
  referenceOption.disabled = !available;
  speechSubmit.disabled = !available;
  if (available) voiceSelect.value = "reference";
  referenceStatus.textContent = available
    ? "Referans ses kayıtlı; dublaj için varsayılan olarak seçildi."
    : "Henüz referans ses kaydedilmedi.";
}

async function loadReference() {
  const version = referenceVersion;
  try {
    const response = await fetch("/api/reference-voice", {cache: "no-store"});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Referans ses durumu alınamadı.");
    if (version === referenceVersion) showReference(data.available);
  } catch (error) {
    if (version === referenceVersion) referenceStatus.textContent = `Hata: ${error.message}`;
  }
}
if (!isAudio) loadReference();

speechForm.addEventListener("submit", async event => {
  event.preventDefault();
  const text = speechText.value.trim();
  if (!text) return;
  speechSubmit.disabled = true;
  speechResult.hidden = true;
  speechStatus.textContent = "Referans sesle konuşma oluşturuluyor. Bu işlem biraz sürebilir…";
  if (speechAudioUrl) {
    URL.revokeObjectURL(speechAudioUrl);
    speechAudioUrl = null;
  }
  try {
    const response = await fetch("/api/speech", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text})
    });
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data.error || "Ses üretilemedi.");
    }
    const audio = await response.blob();
    if (!audio.size) throw new Error("VoiceStudio boş bir ses dosyası döndürdü.");
    speechAudioUrl = URL.createObjectURL(audio);
    speechAudio.src = speechAudioUrl;
    speechDownload.href = speechAudioUrl;
    speechResult.hidden = false;
    speechStatus.textContent = "Ses hazır.";
  } catch (error) {
    speechStatus.textContent = `Hata: ${error.message}`;
  } finally {
    speechSubmit.disabled = referenceOption.disabled;
  }
});

referenceForm.addEventListener("submit", async event => {
  event.preventDefault();
  referenceVersion++;
  referenceSubmit.disabled = true;
  speechSubmit.disabled = true;
  document.querySelector("#dub-submit").disabled = true;
  referenceStatus.textContent = "Referans ses kaydediliyor…";
  try {
    const response = await fetch("/api/reference-voice", {method: "POST", body: new FormData(referenceForm)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Referans ses kaydedilemedi.");
    if (!data.available) throw new Error("Referans ses profili kullanılamıyor.");
    showReference(true);
    referenceForm.reset();
    document.querySelector("#dub-result").hidden = true;
  } catch (error) {
    referenceStatus.textContent = `Hata: ${error.message}`;
  } finally {
    referenceSubmit.disabled = false;
    speechSubmit.disabled = referenceOption.disabled;
    document.querySelector("#dub-submit").disabled = false;
  }
});

function timestamp(seconds, srt = false, precise = false) {
  const milliseconds = Math.max(0, Math.round(seconds * 1000));
  const wholeSeconds = Math.floor(milliseconds / 1000);
  const hours = String(Math.floor(wholeSeconds / 3600)).padStart(2, "0");
  const minutes = String(Math.floor(wholeSeconds % 3600 / 60)).padStart(2, "0");
  const remainder = String(wholeSeconds % 60).padStart(2, "0");
  const fraction = String(milliseconds % 1000).padStart(3, "0");
  return `${hours}:${minutes}:${remainder}${srt ? `,${fraction}` : precise ? `.${fraction}` : ""}`;
}

function download(content, extension, type, filename = "transkript") {
  const url = URL.createObjectURL(new Blob([content], {type: `${type};charset=utf-8`}));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${filename}.${extension}`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

document.querySelector("#download-txt").addEventListener("click", () => {
  download(sentences.map(row => `[${timestamp(row.start, false, true)}] ${row.text}`).join("\n"), "txt", "text/plain");
});
document.querySelector("#download-srt").addEventListener("click", () => {
  download(sentences.map((row, i) => `${i + 1}\n${timestamp(row.start, true)} --> ${timestamp(Math.max(row.end, row.start + 0.001), true)}\n${row.text}\n`).join("\n"), "srt", "application/x-subrip");
});

function showResults() {
  transcript.replaceChildren();
  sentences.forEach((row, index) => {
    const line = document.createElement("div");
    const time = document.createElement("span");
    const text = document.createElement("textarea");
    line.className = "row transcript-row";
    time.className = "time";
    time.textContent = `${timestamp(row.start, false, true)} – ${timestamp(row.end, false, true)}`;
    text.className = "transcript-edit";
    text.value = row.text;
    text.rows = 2;
    text.setAttribute("aria-label", `${index + 1}. cümleyi düzenle`);
    text.addEventListener("input", () => {
      sentences[index].text = text.value;
      transcriptDirty = true;
      updateTranscriptSaveState();
    });
    line.append(time, text);
    transcript.append(line);
  });
  resultsSection.hidden = !sentences.length;
  document.querySelector("#translation-section").hidden = !sentences.length;
  updateTranscriptSaveState();
}

function updateTranscriptSaveState() {
  transcriptSave.disabled = !transcriptDirty;
  transcriptEditStatus.textContent = transcriptDirty ? "Kaydedilmemiş değişiklikler var." : "";
}

async function saveTranscript() {
  if (!transcriptDirty) return;
  transcriptSave.disabled = true;
  transcriptEditStatus.textContent = "Düzenlemeler kaydediliyor…";
  try {
    const response = await fetch(`/api/transcriptions/${encodeURIComponent(currentId)}/sentences`, {
      method: "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({sentences: sentences.map(row => ({text: row.text}))})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Düzenlemeler kaydedilemedi.");
    sentences = data.sentences;
    transcriptDirty = false;
    showResults();
    translations = [];
    document.querySelector("#translation-results").hidden = true;
    document.querySelector("#dub-section").hidden = true;
    document.querySelector("#dub-result").hidden = true;
    translationStatus.textContent = "";
    transcriptEditStatus.textContent = "Düzenlemeler kaydedildi.";
  } catch (error) {
    transcriptEditStatus.textContent = `Hata: ${error.message}`;
    transcriptSave.disabled = false;
    throw error;
  }
}

async function poll(id) {
  const response = await fetch(`/api/transcriptions/${encodeURIComponent(id)}`, {cache: "no-store"});
  const job = await response.json();
  if (!response.ok) throw new Error(job.error || "İşlem durumu alınamadı.");
  if (job.status === "error") throw new Error(job.error || "Dosya işlenemedi.");
  if (job.status === "done") {
    sentences = job.sentences || [];
    transcriptDirty = false;
    showResults();
    status.textContent = sentences.length ? "Transkript hazır." : "Dosyada Türkçe konuşma bulunamadı.";
    progress.value = 100;
    return;
  }
  if (job.status === "processing") {
    status.textContent = `Konuşma çözümleniyor: %${job.progress}`;
    progress.value = job.progress;
  } else {
    status.textContent = "Model hazırlanıyor. İlk kullanımda indirme biraz sürebilir.";
    progress.removeAttribute("value");
  }
  await new Promise(resolve => setTimeout(resolve, 1200));
  return poll(id);
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  submit.disabled = true;
  sentences = [];
  transcriptDirty = false;
  currentId = null;
  transcript.replaceChildren();
  transcriptEditStatus.textContent = "";
  transcriptSave.disabled = true;
  resultsSection.hidden = true;
  document.querySelector("#translation-section").hidden = true;
  document.querySelector("#translation-results").hidden = true;
  document.querySelector("#dub-section").hidden = true;
  document.querySelector("#dub-result").hidden = true;
  progress.hidden = false;
  progress.removeAttribute("value");
  status.textContent = isAudio ? "Ses dosyası yükleniyor…" : "Video yükleniyor…";
  try {
    const response = await fetch("/api/transcriptions", {method: "POST", body: new FormData(form)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Dosya yüklenemedi.");
    currentId = data.id;
    await poll(data.id);
  } catch (error) {
    status.textContent = `Hata: ${error.message}`;
    progress.hidden = true;
  } finally {
    submit.disabled = false;
  }
});

const translationForm = document.querySelector("#translation-form");
const translationStatus = document.querySelector("#translation-status");
const translationProgress = document.querySelector("#translation-progress");
const translateSubmit = document.querySelector("#translate-submit");

document.querySelector("#translation-txt").addEventListener("click", () => {
  download(translations.map(row => `[${timestamp(row.start, false, true)} - ${timestamp(row.end, false, true)}] ${row.text}`).join("\n"), "txt", "text/plain", `ceviri-${translatedLanguage}`);
});
document.querySelector("#translation-srt").addEventListener("click", () => {
  download(translations.map((row, i) => `${i + 1}\n${timestamp(row.start, true)} --> ${timestamp(Math.max(row.end, row.start + 0.001), true)}\n${row.text}\n`).join("\n"), "srt", "application/x-subrip", `ceviri-${translatedLanguage}`);
});

transcriptSave.addEventListener("click", async () => {
  try {
    await saveTranscript();
  } catch {}
});

function showTranslations() {
  const container = document.querySelector("#translated-transcript");
  container.replaceChildren();
  for (const row of translations) {
    const line = document.createElement("div");
    const time = document.createElement("span");
    const text = document.createElement("span");
    line.className = "row translation-row";
    time.className = "time";
    time.textContent = `${timestamp(row.start, false, true)} – ${timestamp(row.end, false, true)}`;
    text.textContent = row.text;
    line.append(time, text);
    container.append(line);
  }
  document.querySelector("#translation-results").hidden = !translations.length;
}

translationForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (!currentId) return;
  translateSubmit.disabled = true;
  submit.disabled = true;
  translations = [];
  document.querySelector("#translation-results").hidden = true;
  document.querySelector("#dub-section").hidden = true;
  document.querySelector("#dub-result").hidden = true;
  translationProgress.hidden = false;
  translationProgress.removeAttribute("value");
  translationStatus.textContent = "Çeviri modelleri hazırlanıyor. İlk kullanımda indirme biraz sürebilir.";
  try {
    await saveTranscript();
    translations = [];
    document.querySelector("#translation-results").hidden = true;
    document.querySelector("#dub-section").hidden = true;
    document.querySelector("#dub-result").hidden = true;
    const language = document.querySelector("#language").value;
    const response = await fetch(`/api/transcriptions/${encodeURIComponent(currentId)}/translations`, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({language})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Çeviri başlatılamadı.");
    while (true) {
      const stateResponse = await fetch(`/api/transcriptions/${encodeURIComponent(currentId)}`, {cache: "no-store"});
      const state = await stateResponse.json();
      if (!stateResponse.ok) throw new Error(state.error || "Çeviri durumu alınamadı.");
      const task = state.translation;
      if (task.status === "error") throw new Error(task.error || "Çeviri yapılamadı.");
      if (task.status === "done") {
        translations = task.results;
        translatedLanguage = language;
        showTranslations();
        document.querySelector("#dub-section").hidden = isAudio;
        translationProgress.value = 100;
        translationStatus.textContent = "Çeviri hazır.";
        break;
      }
      if (task.status === "processing") {
        translationProgress.value = task.progress;
        translationStatus.textContent = `Cümleler çevriliyor: %${task.progress}`;
      }
      await new Promise(resolve => setTimeout(resolve, 1200));
    }
  } catch (error) {
    translationStatus.textContent = `Hata: ${error.message}`;
    translationProgress.hidden = true;
  } finally {
    translateSubmit.disabled = false;
    submit.disabled = false;
  }
});

document.querySelector("#dub-submit").addEventListener("click", async event => {
  if (!currentId) return;
  const voice = document.querySelector("#voice-gender");
  const subtitles = document.querySelector("#dub-subtitles");
  if (!voice.reportValidity()) return;
  const button = event.currentTarget;
  const dubStatus = document.querySelector("#dub-status");
  const dubProgress = document.querySelector("#dub-progress");
  button.disabled = true;
  submit.disabled = true;
  translateSubmit.disabled = true;
  voice.disabled = true;
  subtitles.disabled = true;
  referenceSubmit.disabled = true;
  document.querySelector("#dub-result").hidden = true;
  dubProgress.hidden = false;
  dubProgress.removeAttribute("value");
  dubStatus.textContent = "Dublaj başlatılıyor…";
  try {
    const response = await fetch(`/api/transcriptions/${encodeURIComponent(currentId)}/dub`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({gender: voice.value, subtitles: subtitles.checked})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Dublaj başlatılamadı.");
    while (true) {
      const stateResponse = await fetch(`/api/transcriptions/${encodeURIComponent(currentId)}`, {cache: "no-store"});
      const state = await stateResponse.json();
      if (!stateResponse.ok) throw new Error(state.error || "Dublaj durumu alınamadı.");
      const dub = state.dub;
      if (dub.status === "error") throw new Error(dub.error || "Dublaj yapılamadı.");
      if (dub.status === "done") {
        dubStatus.textContent = "Dublaj hazır.";
        dubProgress.value = 100;
        document.querySelector("#dub-download").href = `/api/transcriptions/${encodeURIComponent(currentId)}/dub/download`;
        document.querySelector("#dub-result").hidden = false;
        break;
      }
      dubStatus.textContent = `${dub.message}: %${dub.progress}`;
      dubProgress.value = dub.progress;
      await new Promise(resolve => setTimeout(resolve, 1200));
    }
  } catch (error) {
    dubStatus.textContent = `Hata: ${error.message}`;
    dubProgress.hidden = true;
  } finally {
    button.disabled = false;
    submit.disabled = false;
    translateSubmit.disabled = false;
    voice.disabled = false;
    subtitles.disabled = false;
    referenceSubmit.disabled = false;
  }
});

document.querySelector("#voice-gender").addEventListener("change", () => {
  document.querySelector("#dub-result").hidden = true;
  document.querySelector("#dub-status").textContent = "";
  document.querySelector("#dub-progress").hidden = true;
});

document.querySelector("#dub-subtitles").addEventListener("change", () => {
  document.querySelector("#dub-result").hidden = true;
  document.querySelector("#dub-status").textContent = "";
  document.querySelector("#dub-progress").hidden = true;
});
