"""Fine-tune ERO's own small language model with LoRA (fits an 8 GB RTX 5060).

Only the assistant replies are trained on (the system prompt and user message
are masked), so the model learns to answer, not to repeat prompts.

Run (from the ero-coach folder, after `python -m llm.gen_dataset`):
    python -m llm.train_lora                     # Qwen2.5-1.5B-Instruct, bf16 LoRA
    python -m llm.train_lora --base Qwen/Qwen2.5-0.5B-Instruct   # faster, weaker
    python -m llm.train_lora --qlora             # 4-bit base, if you run out of memory
Output: llm/out/adapter  (LoRA weights, a few tens of MB)
"""
from __future__ import annotations

import argparse
import inspect
import math
import json
import time
from pathlib import Path

import torch
from torch.utils.data import Dataset
from transformers import (AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments,
                          DataCollatorForSeq2Seq)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

HERE = Path(__file__).resolve().parent


class ChatDataset(Dataset):
    def __init__(self, path, tok, max_len):
        self.rows = []
        for line in open(path, encoding="utf-8"):
            msgs = json.loads(line)["messages"]
            prompt = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
            full = tok.apply_chat_template(msgs, tokenize=False)
            p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
            f_ids = tok(full, add_special_tokens=False)["input_ids"][:max_len]
            labels = [-100] * min(len(p_ids), len(f_ids)) + f_ids[len(p_ids):]
            self.rows.append({"input_ids": f_ids, "attention_mask": [1] * len(f_ids), "labels": labels[:len(f_ids)]})

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        return self.rows[i]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--max_len", type=int, default=768)
    ap.add_argument("--qlora", action="store_true")
    args = ap.parse_args()

    assert torch.cuda.is_available(), "CUDA not found. Install the CUDA 12.8 build of PyTorch (see llm/SETUP.md)."
    print("GPU:", torch.cuda.get_device_name(0), f"{torch.cuda.get_device_properties(0).total_memory / 2**30:.1f} GB")

    tok = AutoTokenizer.from_pretrained(args.base)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    kw = {"dtype": torch.bfloat16}
    if args.qlora:
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                        bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(args.base, device_map={"": 0}, **kw)
    if args.qlora:
        model = prepare_model_for_kbit_training(model)
    model.config.use_cache = False
    # saves GPU memory; the method was renamed in transformers v5
    if hasattr(model, "activation_checkpointing_enable"):
        try:
            model.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
        except TypeError:
            model.activation_checkpointing_enable()
    else:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    if hasattr(model, "enable_input_require_grads"):
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    model.print_trainable_parameters()

    train = ChatDataset(HERE / "data" / "train.jsonl", tok, args.max_len)
    ev = ChatDataset(HERE / "data" / "eval.jsonl", tok, args.max_len)
    print(f"train {len(train)} / eval {len(ev)} examples")

    out = HERE / "out"
    steps = math.ceil(len(train) / (args.batch * args.accum)) * args.epochs
    wanted = dict(
        output_dir=str(out / "checkpoints"), num_train_epochs=args.epochs, learning_rate=args.lr,
        per_device_train_batch_size=args.batch, per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.accum, lr_scheduler_type="cosine", warmup_steps=max(1, int(0.05 * steps)),
        logging_steps=10, eval_strategy="steps", evaluation_strategy="steps", eval_steps=100, save_strategy="no",
        bf16=True, report_to="none", dataloader_num_workers=0, seed=0)
    # keep only the arguments this transformers version accepts (names change between versions)
    accepted = set(inspect.signature(TrainingArguments.__init__).parameters)
    if "eval_strategy" in accepted:
        wanted.pop("evaluation_strategy")
    targs = TrainingArguments(**{k: v for k, v in wanted.items() if k in accepted})
    trainer = Trainer(model=model, args=targs, train_dataset=train, eval_dataset=ev,
                      data_collator=DataCollatorForSeq2Seq(tok, padding=True, label_pad_token_id=-100))
    t0 = time.time()
    trainer.train()
    metrics = trainer.evaluate()
    print(f"done in {(time.time() - t0) / 60:.1f} min, eval loss {metrics['eval_loss']:.4f}")

    (out / "train_log_history.json").write_text(json.dumps(trainer.state.log_history, indent=1))
    model.save_pretrained(out / "adapter")
    tok.save_pretrained(out / "adapter")
    (out / "train_info.json").write_text(json.dumps({"base": args.base, **vars(args), **metrics,
                                                      "minutes": (time.time() - t0) / 60}, indent=2))
    print("saved", out / "adapter")


if __name__ == "__main__":
    main()
