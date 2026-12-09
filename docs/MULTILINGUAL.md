# VoxFlow AI - multilingual architecture, research and test plan

Status: **implemented and measured on synthetic speech only.** Nothing here has been validated with native speakers.
Measured numbers live in [LANGUAGE_REPORT.md](LANGUAGE_REPORT.md) (generated from `backend/eval/results/*.json`).

## 1. What the project could do before this work

* One Whisper model (`small`), one language per recording (Whisper's whole-buffer detection, per call), Hindi/English/Hinglish only in the UI.
* No language confidence, no mixed-language reporting, no per-language capability data.
* Findings that drove the redesign (all measured, see report): `small` is **unusable for Kannada, Telugu, Bengali, Gujarati, Malayalam**
  (CER 0.9-1.9), mislabels Marathi/Malayalam/Urdu in language ID, and its native-language decoder transliterates English words into the native script.

## 2. Language coverage of the installed model (inspected, not assumed)

Faster-Whisper 1.2.1 multilingual models have **100 language tokens**. Of the 23 target languages:

| | Languages |
|---|---|
| Whisper has a token (15) | English, Hindi, Kannada, Tamil, Telugu, Bengali, Marathi, Malayalam, Gujarati, Punjabi, Assamese, Nepali, Urdu, Sanskrit, Sindhi |
| **No Whisper token (8)** | Odia, Kashmiri, Konkani, Maithili, Manipuri (Meitei), Santali, Bodo, Dogri |
| Researched for later (not Eighth Schedule) | Bhojpuri, Tulu, Rajasthani, Chhattisgarhi, Khasi, Awadhi, Magahi, Mizo, Garo - none have a Whisper token |

Having a token does **not** mean it works: Punjabi, Assamese, Sanskrit and Sindhi are `unvalidated` (no synthetic voice was available to test them),
and Malayalam decodes the right words but writes them in the wrong script (Gurmukhi), so it is `poor`. The 8 token-less languages are shown in the
UI as *Not supported yet* and the server refuses them.

## 3. Model options compared

Sources are the model cards/papers found during research (links in section 9). "Measured" means measured in this project on this machine
(RTX 3050 Laptop, 4 GB VRAM). **Cells that say "not found / not measured" are genuinely unknown - nothing is guessed.**

| Option | Language coverage | Accuracy | Real-time | GPU / memory | Offline | Licence |
|---|---|---|---|---|---|---|
| Whisper `small` (CT2, current) | 15 of 23 tokens | Measured: good for en, ta, ur; poor for most Indic (report) | Measured RTF 0.12-0.5 | Measured: fits easily (~0.5 GB fp16) | yes | MIT (OpenAI Whisper) |
| Whisper `large-v3` int8_float16 (CT2) | same 15 | **Measured: CER 0.02-0.11** for hi, kn, ta, te, bn, mr, gu, ne, ur; Malayalam still unusable | Measured RTF 0.4-1.2 per decode (see limits) | Measured: both models loaded together use ~3.2 GB of the 4 GB | yes | MIT |
| AI4Bharat IndicWhisper (Whisper fine-tuned, 12 Indic languages) | 12 | Paper: WER 13.6 (Hindi) to 48 (Sanskrit); best on 39 of 59 Vistaar benchmarks | Whisper-size decoder; CT2 conversion not found in research | not measured | yes | MIT (per model card) |
| AI4Bharat IndicConformer 600M multilingual | **all 22 scheduled languages** (per listing) | official per-language WER not found in the sources I could read | designed for streaming-style CTC/RNNT decoding; not measured here | ~600M parameters; VRAM not measured | yes | MIT (repo / model card) |
| Meta MMS (1b-all) | 1,100+ languages | not evaluated | not evaluated | not evaluated | yes | **CC-BY-NC 4.0 (non-commercial)** |
| SeamlessM4T v2 | ~100 languages | not evaluated | research model | not evaluated | yes | **CC-BY-NC 4.0, research use, "not released for production"** |
| SpeechBrain VoxLingua107 ECAPA (language ID only) | 107 languages | 6.7% error on its dev set (single-language YouTube); no code-switching evidence found; model card warns small languages are weak | utterance-level | small | yes | Apache-2.0 |

### Recommendation

1. **Keep Whisper as the backbone and route by language, using measurements** (implemented): `small` for en/ta/ur (fast, equally accurate),
   `large-v3` for everything else it handles well. The router picks, per language, the fastest model within 0.10 CER of the best measured one
   (`languages.auto_routes`). No new dependency, offline, MIT.
2. **Do not add IndicConformer / IndicWhisper yet.** They are the right next step *only* for what Whisper cannot do: Odia, Konkani, Maithili,
   Manipuri, Santali, Bodo, Dogri, Kashmiri (no Whisper token) and Malayalam (script bug). IndicConformer is the only option found that claims all 22 languages
   under a permissive licence, but its accuracy and VRAM must be **measured with this project's harness** (`eval/run_eval.py` is model-agnostic in structure)
   before it is trusted. The router (`route_model`, `LANGUAGE_MODEL_ROUTES`) is the extension point; a second backend class is one file.
3. **Avoid MMS and SeamlessM4T for a product**: non-commercial licences.
4. **Language ID**: Whisper `large-v3` language ID (already loaded) restricted to the supported set, applied per utterance with smoothing.
   A dedicated LID model (VoxLingua107) was not added: no evidence it handles code-switching better, and it adds a dependency.

## 4. Language identification and code-switching design

* **Never from tiny fragments.** LID runs only after >= 1.0 s of detected speech in the current utterance; before that, nothing is decoded in Auto mode
  (decoding with an unknown language made Whisper translate Kannada into English).
* **Per utterance, not per recording.** Utterances are cut at pauses (>= 0.8 s) by the existing streaming logic; a language change between
  utterances is detected and ordered (`kn -> en -> kn`). Each final segment carries `language`, `confidence`, `uncertain`, `alternatives`.
* **Smoothing** (`langid_service.py`): probabilities are restricted to supported languages, averaged over <= 3 observations per utterance weighted by speech length;
  a switch versus the previous utterance needs >= 0.70 confidence, otherwise the previous language is kept if it still has >= 0.20 probability (anti-flicker).
* **Uncertainty is first-class**: top-1 < 0.55, margin to top-2 < 0.15, or < 50% probability mass on supported languages => `uncertain`, shown as
  *"Language detection uncertain"* with the closest candidates. A language is never invented.
* **A language is "present" in a recording** only with >= 1.0 s of confident speech, or >= 1 English word verified by the English decoder (below).
* **Mixed-language status** = two or more present languages (audio evidence) or verified English words inside native speech.
* **Whisper's whole-recording detection is not enough** for this: it returns one language per 30 s window. It is used only as the per-utterance probability source.

### Intra-sentence code-switching (`codeswitch.py`)

Whisper's native decoder transliterates English words ("meeting" -> "ಮೀಟಿಂಗ್"). The English decoder recovers them but also *translates* native words ("मेरी" -> "my").
Method for **final** segments: decode with the native language and with `en` (word timestamps), then replace a native word by an English word only if
the English word has probability >= 0.70, is >= 3 letters, is close in time, **and** the romanised native word is phonetically consistent with it
(consonant-skeleton edit distance <= 0.34, via `indic-transliteration`). Translations fail the phonetic test, so they are never inserted.
Latin-script words that the native decode produced itself count as English only if the English decode independently confirms them.
Limits: Tamil/Malayalam/Kannada suffixes glued onto an English stem are not split; Arabic-script languages (Urdu, Sindhi, Kashmiri) have no romaniser here;
refinement only runs on final text (partial text may show the transliterated form first); common English loanwords written in Devanagari (e.g. रिपोर्ट) are also converted to Latin.

## 5. Output script policy

Native scripts are preserved by default; English words inside mixed speech are Latin; nothing is translated. *Hinglish (Roman)* remains an explicit mode.

## 6. Implementation map

| Concern | File |
|---|---|
| Language registry, tiers from measurements, auto-routing | `backend/app/languages.py`, `backend/app/capabilities/*.json` |
| Language ID, smoothing, mixed-language summary | `backend/app/langid_service.py` |
| Code-switch refinement | `backend/app/codeswitch.py` |
| Model cache (LRU), routing, streaming session | `backend/app/transcription_service.py` |
| API: `GET /api/languages`, WebSocket events `partial/final/languages/done` | `backend/app/routes/languages.py`, `backend/app/websocket.py` |
| Measurements / reports | `backend/eval/` (`gen_samples.py`, `run_eval.py`, `run_codeswitch_eval.py`, `run_pipeline_eval.py`, `make_report.py`) |

## 7. Bugs found by measuring (and fixed)

1. **Token budget.** Whisper's tokenizer is byte-level: Indic scripts cost ~3 tokens per character. A `max_new_tokens=200` cap (added earlier against noise loops)
   cut Kannada/Telugu/Bengali/Gujarati sentences mid-word and made them look 3-10x worse than they are. The output budget is now computed from the prompt size,
   and token-hungry scripts skip the context prompt and finalise earlier (9 s buffers).
2. **Cross-language context contamination.** Passing previous English text as the prompt made Whisper repeat the English sentence over Kannada, Hindi, Tamil speech
   in a long recording. Context is now only used within the same language run.
3. **Confident-wrong English.** `small` language ID called Kannada+English speech "English 0.87". Language ID now uses `large-v3`, which reports it as uncertain.
4. **False "English" detections** from romanised garbage were removed: English evidence must be verified by the English decoder.

## 8. Test plan

| Area | Automated (synthetic) | Where | Needs humans |
|---|---|---|---|
| Registry honesty (no Whisper token => unsupported, unmeasured => unvalidated, tiers from CER) | yes | `tests/test_languages.py` | - |
| Each language individually (ASR + language ID, per-language CER tracked separately) | en, hi, kn, ta, te, bn, ne, ur asserted; mr, gu, ml, ur-mixed as documented `xfail` | `tests/test_multilingual_real.py`, `eval/results/pipeline.json` | **native speakers, all 23** |
| English mixed with hi / te / mr (Latin words kept, flagged mixed, no translation) | yes | same | kn, ta, ml, bn, gu, ne, ur mixed are weak or unreliable: report |
| Language change inside a recording (kn-en-kn, hi-en-hi, ta-te): order, labels, scripts, switch count | yes | same | real code-switching speakers |
| Smoothing, uncertainty, unsupported-language mass, short speech, manual mode (no LID), context rules | yes (fake transcriber) | `tests/test_streaming.py` | - |
| Silence, background noise, long (>60 s, 10 clips) recording: bounded buffer, ordered ids, no duplicates | yes | `tests/test_multilingual_real.py` | real noise (street, cafe), real long dictation |
| Intra-sentence refinement (phonetic gate, translations rejected) | yes | `tests/test_codeswitch.py` | - |
| Real microphones, accents, dialects, children, far-field | **no** | - | **required before any accuracy claim** |

## 9. Phased plan

* **Phase 0 - inspect and measure** (done): language tokens, per-model per-language CER and language-ID accuracy.
* **Phase 1 - capability registry + honest UI** (done): `/api/languages`, tiers from data, selector grouped by reliability, support table in Settings.
* **Phase 2 - segment-level language ID + mixed-language reporting** (done): tracker, smoothing, uncertainty, WebSocket `language_info` / `languages`.
* **Phase 3 - routing and code-switch refinement** (done for Whisper-supported languages).
* **Phase 4 - UI redesign** (done).
* **Phase 5 - second ASR backend for what Whisper cannot do** (**not started**): evaluate IndicConformer 600M (and IndicWhisper) with the existing harness for Odia, Konkani, Maithili,
  Manipuri, Santali, Bodo, Dogri, Kashmiri and Malayalam; add it behind the router only if measurements justify its dependency cost (PyTorch/NeMo-class stack).
* **Phase 6 - native-speaker validation** (**not started**): per-language test sets recorded by native speakers, with code-switching; replace "synthetic" labels only after this.
* **Phase 7 - long-tail languages** (Bhojpuri, Tulu, Rajasthani, Chhattisgarhi, Khasi, ...): no model with a Whisper token; data/model research first.

## Sources

* AI4Bharat IndicConformer: https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual , https://github.com/AI4Bharat/IndicConformerASR
* IndicWhisper / Vistaar: https://arxiv.org/abs/2305.15386 , https://github.com/AI4Bharat/vistaar
* MMS licence: https://huggingface.co/facebook/mms-1b-all ; SeamlessM4T v2: https://arxiv.org/pdf/2308.11596
* VoxLingua107 ECAPA: https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa
