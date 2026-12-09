# Language report (generated)

All figures are from **synthetic text-to-speech audio** (edge-tts neural voices) with reference sentences written by a non-native author. CER = character error rate on plain single-language speech (lower is better; >1 means mostly wrong). **No language has been validated with native speakers.** Regenerate with `python eval/make_report.py`.

## 1. Whisper model comparison per language (decode of the clean clip, language forced)

| Language | small CER | small LID | large-v3 CER | large-v3 LID | router picks | tier (router model) |
|---|---|---|---|---|---|---|
| English (en) | 0.0 | ok | 0.0 | ok | small | verified |
| Hindi (hi) | 0.3 | ok | 0.03 | ok | large-v3 | verified |
| Kannada (kn) | 1.64 | ok | 0.09 | ok | large-v3 | verified |
| Tamil (ta) | 0.04 | ok | 0.02 | ok | small | verified |
| Telugu (te) | 1.93 | ok | 0.07 | ok | large-v3 | verified |
| Bengali (bn) | 1.49 | ok | 0.08 | ok | large-v3 | verified |
| Marathi (mr) | 0.39 | ->hi | 0.11 | ->hi | large-v3 | verified |
| Malayalam (ml) | 1.4 | ->ta | 1.0 | ok | large-v3 | poor |
| Gujarati (gu) | 1.9 | ok | 0.07 | ->hi | large-v3 | verified |
| Punjabi (pa) | n/a | n/a | n/a | n/a | - | unvalidated (no synthetic voice) |
| Assamese (as) | n/a | n/a | n/a | n/a | - | unvalidated (no synthetic voice) |
| Nepali (ne) | 0.34 | ok | 0.09 | ok | large-v3 | verified |
| Urdu (ur) | 0.12 | ->hi | 0.08 | ->hi | small | verified |
| Sanskrit (sa) | n/a | n/a | n/a | n/a | - | unvalidated (no synthetic voice) |
| Sindhi (sd) | n/a | n/a | n/a | n/a | - | unvalidated (no synthetic voice) |
| Odia (or) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Kashmiri (ks) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Konkani (kok) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Maithili (mai) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Manipuri (Meitei) (mni) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Santali (sat) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Bodo (brx) | - | - | - | - | - | **unsupported** (no Whisper token) |
| Dogri (doi) | - | - | - | - | - | **unsupported** (no Whisper token) |

LID column: `ok` = Whisper language ID picked the right language on the clean clip; `->xx` = it picked `xx` instead.

## 2. End-to-end pipeline (Auto mode: language ID + routing + code-switch refinement + streaming)

| Language | detected (plain) | uncertain | CER plain | detected (mixed w/ English) | mixed flag | CER mixed |
|---|---|---|---|---|---|---|
| en | en | False | 0.0 | - | - | - |
| hi | hi+en | False | 0.23 | hi+en | True | 0.22 |
| kn | kn | False | 0.09 | uncertain | False | 0.59 |
| ta | ta | False | 0.04 | ta | False | 0.65 |
| te | te+en | False | 0.3 | te+en | True | 0.0 |
| bn | bn+en | False | 0.24 | uncertain | False | 0.05 |
| mr | hi+en | False | 0.64 | hi+en | True | 0.03 |
| ml | ml | False | 1.0 | ml | False | 1.0 |
| gu | hi+en | False | 1.66 | hi+en | True | 0.59 |
| ur | ur | False | 0.12 | hi+en | True | 0.68 |
| ne | ne | False | 0.09 | uncertain | False | 0.68 |

## 3. Language switching inside one recording

| Recording | per-utterance language sequence | languages reported | mixed | switches |
|---|---|---|---|---|
| switch_kn_en_kn | kn -> en -> kn | kn + en | True | 2 |
| switch_hi_en_hi | hi -> en -> hi | hi + en | True | 2 |
| switch_ta_te | ta -> te | ta + te + en | True | 1 |

## 4. Intra-sentence code-switch refinement (large-v3, English words kept in Latin script)

| Language | CER before | CER after | English words recovered (of 4) | replaced |
|---|---|---|---|---|
| hi | 0.73 | 0.22 | 0 -> 3 | 3 |
| kn | 0.84 | 0.68 | 0 -> 1 | 1 |
| ta | 0.57 | 0.28 | 0 -> 2 | 2 |
| te | 0.76 | 0.0 | 0 -> 4 | 4 |
| bn | 0.68 | 0.05 | 0 -> 4 | 4 |
| mr | 0.75 | 0.03 | 0 -> 4 | 4 |
| ml | 1.0 | 1.0 | 0 -> 0 | 0 |
| gu | 0.76 | 0.5 | 0 -> 3 | 5 |
| ur | 0.68 | 0.68 | 0 -> 0 | 0 |
| ne | 0.81 | 0.3 | 0 -> 3 | 3 |
