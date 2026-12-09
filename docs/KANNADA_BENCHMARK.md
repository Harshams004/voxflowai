# Kannada ASR benchmark: IndicConformer vs Whisper large-v3

**Decision (current): IndicConformer 600M multilingual, CTC decoding, is the preferred candidate for Kannada. It is NOT integrated.**
Production routing is unchanged (Kannada still uses Whisper large-v3). Integration is blocked on the conditions in "Before integration".

## Data (real human speech only)
* **Google FLEURS `kn_in` dev** (CC-BY-4.0, public): native speakers reading sentences. 100 random utterances (seed 0), 0.33 h, 4-31 s, 60 female / 40 male.
* Speaking-speed buckets (slow / medium / fast = terciles of characters per second) come from natural variation between speakers, not synthetic time-stretching.
* **Not covered:** conversational Kannada, Kannada-English code-switching, background noise, live streaming. FLEURS is read, written-style text with few English words.
  Synthetic text-to-speech was deliberately not used for the decision (Whisper large-v3 scored CER 0.09 on synthetic Kannada but 0.21 on real speech).

## Method
* Identical audio, identical reference transcripts, identical scoring code for every model (`backend/eval/kn_bench.py`).
* **CER**: NFC-normalised text with punctuation, whitespace and digits (Latin and Kannada) removed from both sides; edit distance over characters / reference length. **WER** on whitespace tokens after the same cleanup.
* Whisper is chunked at <= 9 s at the quietest point, as in production (its 448-token limit truncates Kannada beyond ~13 s); IndicConformer decodes each full utterance.
* IndicConformer runs in a separate environment (`.venv-conformer`: CPU PyTorch for the audio front end, onnxruntime, transformers), fully offline from the local snapshot, using the reviewed `model_onnx.py` (no subprocess, network or file writes except an unused `snapshot_download`, which the runner bypasses).
  Hypotheses are written by `eval/indic_conformer_run.py` and scored by the same `kn_bench.py` (`ext:` models). A check confirmed all models were scored on the same 100 utterance ids and references.
* Hardware: laptop GPU with 4 GB VRAM for Whisper; IndicConformer ran on **CPU only**.

## Results (n = 100)
| | Whisper large-v3 (production) | IndicConformer CTC | IndicConformer RNNT |
|---|---|---|---|
| Mean CER | 0.211 | **0.047** | **0.047** |
| Median CER | 0.147 | 0.021 | 0.022 |
| 90th percentile CER | 0.404 | 0.120 | 0.120 |
| WER | 0.683 | 0.170 | 0.178 |
| CER slow / medium / fast speakers | 0.265 / 0.205 / 0.160 | 0.091 / 0.026 / 0.021 | 0.093 / 0.027 / 0.021 |
| Repetition loops (verified by reading outputs) | 15 | 0 | 0 |
| Output > 1.5x reference length | 6 | 0 | 0 |
| Empty output / runtime failures | 0 / 0 | 0 / 0 | 0 / 0 |
| Latin-script (English) output | 0 | 0 | 0 |
| Output contains punctuation | 100 / 100 | 0 / 100 | 0 / 100 |
| Time per second of audio | 0.60 (GPU, int8_float16) | 0.10 (CPU) | 0.17 (CPU) |

Other Whisper runs on the same data: `small` CER 1.877 (loops on every utterance); large-v3 with beam 5 + repetition penalty + no-repeat-4gram + temperature fallback
CER 0.298 (loops removed but accuracy worse, because n-gram blocking is harmful with Kannada's byte-level tokens).

* **Paired comparison (CTC vs large-v3):** CTC has lower CER on 95 of 100 utterances; mean per-utterance gain 0.164, 95% bootstrap interval 0.128-0.204.
* **CTC vs RNNT:** equal mean CER; RNNT better on 10 utterances, worse on 17. CTC is simpler and faster, hence the preferred decoder.
* **Repetition flags:** the benchmark's heuristic flagged 6 conformer outputs; reading them showed they are false positives (CER 0.01-0.03, no repeated words, flagged only by a compression-ratio rule on long Kannada text). Whisper's 15 are real loops.
* **Script:** all outputs of all models are Kannada script; nothing was translated to English.
* **Spelling:** Whisper makes frequent spelling-variant errors (e.g. ಸಂಸ್ಕ್ರುತಿ for ಸಂಸ್ಕೃತಿ); IndicConformer's errors are rarer and mostly numerals and borrowed words.

## Digit-normalisation caveat (affects the headline number)
IndicConformer writes numbers as Kannada words ("ಎರಡು ಸಾವಿರದ ಎಂಟರಿಂದಲೂ"), while FLEURS references use digits ("2008ರಿಂದಲೂ"). The shared normalisation removes digits from the reference but cannot turn spoken words into digits,
so the conformer is **penalised** on utterances containing numbers, and the all-100 CER is conservative for it. Split by whether the reference contains digits:

| Subset | n | Whisper large-v3 CER | IndicConformer CTC CER |
|---|---|---|---|
| Reference has no digits | 85 | 0.193 | **0.021** |
| Reference has digits | 15 | 0.310 | 0.191 |

The numeral-free figure is the better estimate of acoustic/lexical accuracy; the all-utterance figure reflects the mismatch in number formatting. Whether users want digits or words is a product decision
(an inverse-text-normalisation step would be needed to output digits).

## Limitations
* One speaker pool, 100 read utterances (0.33 h): small sample, read speech only. It says nothing yet about conversation, code-switching, accents outside FLEURS, noise, or far-field audio.
* It is unknown whether either model saw FLEURS data in training; this could inflate either score.
* IndicConformer outputs no punctuation or casing; Whisper does. If punctuated output is wanted, a separate punctuation step is required.
* IndicConformer is an offline (whole-utterance) decoder. Behaviour on streaming chunks, partial results and chunk boundaries is untested; VoxFlow's streaming session would need a different design for it.
* No GPU measurement for IndicConformer (CPU PyTorch environment); GPU memory and GPU speed are unknown.
* RNNT start token: the code's own loading path ignores `config.json` and uses 5632, while `config.json` says 256. The benchmark used the code's actual behaviour (5632); the alternative was not tested.
* The model's own README recommends a newer model ("Indic-Transcribe"); it has not been evaluated here.
* Licence: MIT per the model card (the repo is access-gated; terms must be accepted by each user who downloads it). Redistributing the weights inside a deployment image should be checked against those terms first.

## Before integration (not started)
1. Benchmark both models on **conversational** and **Kannada-English code-switched** recordings with native speakers (>= 100 utterances per condition, >= 5 speakers), plus noisy/far-field samples.
2. Decide the numeral policy (words vs digits) and whether punctuation restoration is needed.
3. Design streaming behaviour (utterance-level decoding on pauses, partial results) and the interaction with language ID, routing and the English-word refinement.
4. Measure GPU/CPU memory and latency on the target deployment hardware; confirm the licence terms for the deployment path.
5. Then add it behind the existing ASR interface for Kannada only, keeping Whisper as fallback.

## Reproduce
```
cd backend
python eval/fetch_fleurs_kn.py                                   # public FLEURS Kannada dev split into eval/data (git-ignored)
python eval/kn_bench.py fleurs whisper-large-v3 whisper-small --n 100
python eval/kn_bench.py fleurs whisper-large-v3-beam5-tuned --n 100
.venv-conformer/Scripts/python eval/indic_conformer_run.py fleurs 100 ctc    # also: rnnt  (needs the model in the local HF cache)
python eval/kn_bench.py fleurs ext:eval/results/hyp_indic-conformer-ctc.json --n 100
```
Using your own recordings: JSONL manifest, one line per clip: `{"id":"c1","audio":"path/to/a.wav","ref":"exact Kannada transcript","tags":["conversational"]}`, then `kn_bench.py my.jsonl <models>`.

## Raw results (preserved, unmodified) - `backend/eval/results/`
| File | Contents |
|---|---|
| `kn_bench_whisper-large-v3_whisper-small.json` | per-utterance reference, hypothesis, CER, WER, diagnostics for large-v3 and small |
| `kn_bench_whisper-large-v3-beam5-tuned.json` | the repetition-guard control run |
| `hyp_indic-conformer-ctc.json`, `hyp_indic-conformer-rnnt.json` | raw IndicConformer outputs and timings |
| `kn_bench_hyp_indic-conformer-ctc.json.json`, `kn_bench_hyp_indic-conformer-rnnt.json.json` | the same outputs scored (file names kept as generated) |
