"""Download Google FLEURS Kannada (kn_in) dev split: real native-speaker read speech, CC-BY-4.0, public (no login)."""
import tarfile
from pathlib import Path
from huggingface_hub import hf_hub_download
D = Path(__file__).parent / "data" / "fleurs_kn"
tsv = hf_hub_download("google/fleurs", "data/kn_in/dev.tsv", repo_type="dataset")
tgz = hf_hub_download("google/fleurs", "data/kn_in/audio/dev.tar.gz", repo_type="dataset")
(D / "dev.tsv").write_bytes(Path(tsv).read_bytes())
with tarfile.open(tgz) as t:
    t.extractall(D)
print("ok", len(list(D.rglob("*.wav"))), "wav files")
