"""Merge the LoRA adapter into the base model, convert it to GGUF, and install it in Ollama as "ero-coach".

Recent Ollama versions import raw safetensors through a new engine that does not
support Qwen2, so we convert to GGUF (the standard llama.cpp format) ourselves with
llama.cpp's official converter, then point Ollama at the GGUF file.

Run:  python -m llm.export_ollama
Then: ollama run ero-coach   (the demo/app picks the model up automatically)
"""
import io
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
TOOLS = HERE / "tools"
LLAMA_ZIP = "https://codeload.github.com/ggml-org/llama.cpp/zip/refs/heads/master"
GGUF = "ero-coach-q8_0.gguf"

MODELFILE = f'''FROM ./{GGUF}
TEMPLATE """{{{{ if .System }}}}<|im_start|>system
{{{{ .System }}}}<|im_end|>
{{{{ end }}}}{{{{ if .Prompt }}}}<|im_start|>user
{{{{ .Prompt }}}}<|im_end|>
{{{{ end }}}}<|im_start|>assistant
{{{{ .Response }}}}<|im_end|>
"""
PARAMETER stop "<|im_end|>"
PARAMETER stop "<|im_start|>"
PARAMETER temperature 0.3
'''


def merge():
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    merged = OUT / "merged"
    if (merged / "config.json").exists():
        print("merged model already exists; skipping merge")
        return merged
    base = json.loads((OUT / "train_info.json").read_text())["base"]
    print("merging adapter into", base)
    model = AutoModelForCausalLM.from_pretrained(base, dtype=torch.float16)
    model = PeftModel.from_pretrained(model, OUT / "adapter").merge_and_unload()
    model.save_pretrained(merged)
    AutoTokenizer.from_pretrained(OUT / "adapter").save_pretrained(merged)
    return merged


def get_converter():
    root = TOOLS / "llama.cpp"
    script = root / "convert_hf_to_gguf.py"
    marker = root / ".extracted_v2"
    if not marker.exists():
        shutil.rmtree(root, ignore_errors=True)
        print("downloading llama.cpp converter (source zip)...")
        data = urllib.request.urlopen(LLAMA_ZIP, timeout=300).read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            top = z.namelist()[0].split("/")[0]
            for name in z.namelist():
                rel = name[len(top) + 1:]
                if name.endswith("/") or not rel:
                    continue
                # the converter is split over several python modules; keep all python source + gguf-py
                if rel.startswith("gguf-py/") or (rel.endswith(".py") and not rel.startswith(("tests/", "examples/", "tools/"))):
                    dest = root / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(name))
        print("installing gguf package from llama.cpp")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", str(root / "gguf-py"),
                        "sentencepiece", "protobuf"], check=True)
        marker.write_text("ok")
    return script


def main():
    merged = merge()
    gguf = OUT / GGUF
    if not gguf.exists():
        script = get_converter()
        print("converting to GGUF (8-bit, about 1.6 GB)...")
        subprocess.run([sys.executable, str(script), str(merged), "--outfile", str(gguf), "--outtype", "q8_0"],
                       check=True, cwd=script.parent)
    (OUT / "Modelfile").write_text(MODELFILE, encoding="utf-8")
    print("creating Ollama model 'ero-coach'...")
    subprocess.run(["ollama", "create", "ero-coach", "-f", "Modelfile"], cwd=OUT, check=True)
    print("done. Test with:  ollama run ero-coach")


if __name__ == "__main__":
    main()
