# Training ERO's own model on your PC (Windows, RTX 5060)

What you get: **ero-coach**, a 1.5B-parameter model fine-tuned from Qwen2.5-1.5B-Instruct, running locally in Ollama. It turns check-ins into JSON, explains plans in a coach voice and handles short questions. The rules engine and personal model still decide the training.

Total time: about 1–1.5 hours, most of it waiting.

## 1. Environment (once, ~10 min)

Open **PowerShell** in the `ero-coach` folder (Shift + right-click in the folder → "Open in Terminal"):

```powershell
python --version                      # needs 3.10–3.12
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -r llm\requirements.txt
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

The last line must print `True NVIDIA GeForce RTX 5060 ...`. If it prints `False`, update the NVIDIA driver and reinstall torch with the cu128 line.

If PowerShell blocks `activate`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## 2. Data (already generated; to regenerate)

```powershell
python -m llm.gen_dataset
```

3,380 training examples (2,400 parse, 900 explain, 80 chat) and 372 held-out examples using wordings never seen in training.

## 3. Train (~20–40 min)

```powershell
python -m llm.train_lora
```

First run downloads the base model (~3 GB). Watch `loss` fall in the log; eval loss is printed every 100 steps.
Out of memory? Use `python -m llm.train_lora --batch 2 --accum 8`, or `--qlora` (needs `pip install bitsandbytes`).

## 4. Install in Ollama (~5 min)

Make sure Ollama is running (its icon in the system tray), then:

```powershell
python -m llm.export_ollama
ollama run ero-coach
```

Type a question such as `what does RPE mean?` to check it answers. (The app adds the right task prompt itself, so check-ins are best tested with step 5.)

## 5. Measure and demo

```powershell
python -m llm.evaluate     # own model vs the offline rules parser on held-out wordings
python -m sim.demo         # full coaching loop; now uses ero-coach automatically
```

Save `llm\out\eval_results.json` and `llm\out\train_info.json`; those numbers go in the pitch.

Baseline already measured (offline rules parser, 300 held-out messages): all fields right in 11.3% of messages; red-flag recall 0%. The fine-tuned model should clearly beat this; if it does not, tell Claude the numbers.

## Settings

- `ERO_BACKEND=offline` forces the rules parser (safe fallback for a live demo).
- `ERO_OLLAMA_MODEL` changes which Ollama model is used (default `ero-coach`).
