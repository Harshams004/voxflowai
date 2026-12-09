"""Run AI4Bharat IndicConformer (600M multilingual, ONNX) on the benchmark audio and write hypotheses.
Run with the SEPARATE environment (.venv-conformer): torch(cpu), onnxruntime, transformers.
  .venv-conformer/Scripts/python eval/indic_conformer_run.py fleurs 100 ctc|rnnt|both
Output: eval/results/hyp_indic-conformer-<decoder>.json  ({id: {hyp, sec}}), scored by kn_bench.py via `ext:<path>`.

STATUS: UNTESTED - the model repo is gated (needs `hf auth login` after accepting the terms) and uses trust_remote_code.
Read the downloaded model_onnx.py before running this (it executes repo code)."""
import json, sys, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent; sys.path.insert(0, str(HERE))
import kn_bench as kb

REPO = "ai4bharat/indic-conformer-600m-multilingual"

def main(man="fleurs", n="100", dec="both"):
    import os, importlib.util, torch
    os.environ["HF_HUB_OFFLINE"] = "1"      # no network: weights are already in the local snapshot
    rows = kb.build_manifest_fleurs(int(n)) if man == "fleurs" else [json.loads(l) for l in Path(man).read_text(encoding="utf-8").splitlines() if l.strip()]
    # Load the reviewed model_onnx.py straight from the local snapshot (bypasses from_pretrained -> snapshot_download).
    from huggingface_hub import snapshot_download      # local cache only (HF_HUB_OFFLINE=1): resolves the snapshot path without hard-coding any user directory
    snap = Path(os.environ.get("CONFORMER_SNAPSHOT") or snapshot_download(REPO, local_files_only=True))
    spec = importlib.util.spec_from_file_location("model_onnx", snap / "model_onnx.py"); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    model = mod.IndicASRModel(mod.IndicASRConfig(ts_folder=str(snap)))   # same config the official from_pretrained builds (SOS=5632 default)
    model.eval()
    for d in (["ctc", "rnnt"] if dec == "both" else [dec]):
        out = {}; t0 = time.time()
        for r in rows:
            wav = torch.from_numpy(kb.read_wav(r["audio"])).unsqueeze(0)
            t1 = time.time()
            try:
                with torch.no_grad(): hyp = model(wav, "kn", d)
                out[r["id"]] = {"hyp": hyp if isinstance(hyp, str) else str(hyp), "sec": time.time() - t1}
            except Exception as e:      # record failures instead of hiding them
                out[r["id"]] = {"hyp": "", "sec": time.time() - t1, "error": (type(e).__name__ + ": " + str(e))[:200]}
            print(len(out), "/", len(rows), round(out[r["id"]]["sec"], 1), "s", flush=True)
            (HERE / "results" / f"hyp_indic-conformer-{d}.partial.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        (HERE / "results" / f"hyp_indic-conformer-{d}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(d, "done", round(time.time() - t0), "s", flush=True)

if __name__ == "__main__":
    main(*sys.argv[1:])
