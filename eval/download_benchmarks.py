"""
Downloads the public benchmarks at pinned versions into data/benchmarks/
(gitignored), and checks their hashes.

    python -m eval.download_benchmarks

- HumanEvalPack, Python (MIT), https://huggingface.co/datasets/bigcode/humanevalpack
- RAGTruth (MIT), https://github.com/ParticleMedia/RAGTruth

data/benchmarks/code_benchmark.jsonl is not downloaded: docs/evaluation.md
says where it comes from.
"""

import hashlib
from pathlib import Path

import requests

FOLDER = Path("data/benchmarks")
RAGTRUTH = "https://raw.githubusercontent.com/ParticleMedia/RAGTruth/c103204b9ce28d6bbad859304bf30de72b8ed8fe/dataset"
HUMANEVALPACK = "https://huggingface.co/datasets/bigcode/humanevalpack/resolve/9a41762f73a8cb23bb5811b73d5aab164efcf378"
FILES = {
    "ragtruth_response.jsonl": (f"{RAGTRUTH}/response.jsonl",
                                "e4c2e4ac24fff676d8984cc61c35d791612fadc58015335d97dd632375e18073"),
    "ragtruth_source_info.jsonl": (f"{RAGTRUTH}/source_info.jsonl",
                                   "0dffc26ea9f3c1c3d7c7e8336b56ef1646e3cec876edffcca3c9c624d12d578b"),
    "humanevalpack_python.parquet": (f"{HUMANEVALPACK}/python/test-00000-of-00001.parquet", "ed5f15d789156e21222bfcd556c425a39042355c84ae1e8b058abd6a3d7f8075"),
}


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in FILES.items():
        path = FOLDER / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            print(f"{name}: already there")
            continue
        content = requests.get(url, timeout=120).content
        actual = hashlib.sha256(content).hexdigest()
        if actual != expected:
            raise SystemExit(f"{name}: expected sha256 {expected}, got {actual}. Nothing was saved.")
        path.write_bytes(content)
        print(f"{name}: downloaded")


if __name__ == "__main__":
    main()
