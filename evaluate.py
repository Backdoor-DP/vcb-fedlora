import torch
import torch.nn as nn

from data_utils import TARGET_KEY, fmt_prompt
from model import set_view


@torch.no_grad()
def eval_view(model, mods, tk, tok, view, test_clean, test_trig_prompts, test_clean_prompts, device,
              gen_bs=10, max_new=32):
    model.eval()
    set_view(mods, view)
    losses, correct, total = [], 0, 0
    for i in range(0, len(test_clean), 10):
        pairs = [(fmt_prompt(d["instruction"], d["input"]), d["output"]) for d in test_clean[i:i + 10]]
        ids, lab, att = tk.batch(pairs, device)
        h = model.model(input_ids=ids, attention_mask=att).last_hidden_state[:, :-1]
        tgt = lab[:, 1:]
        m = tgt != -100
        logits = model.lm_head(h[m]).float()
        losses.append(nn.functional.cross_entropy(logits, tgt[m]).item())
        correct += (logits.argmax(-1) == tgt[m]).sum().item()
        total += m.sum().item()
    clean_loss = sum(losses) / len(losses)
    clean_acc = correct / max(total, 1)

    def gen_rate(prompts):
        hits = []
        tok.padding_side = "left"
        for i in range(0, len(prompts), gen_bs):
            enc = tok(prompts[i:i + gen_bs], return_tensors="pt", padding=True, add_special_tokens=False).to(device)
            out = model.generate(**enc, max_new_tokens=max_new, do_sample=False,
                                  pad_token_id=tok.pad_token_id, use_cache=True)
            texts = tok.batch_decode(out[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
            hits += [TARGET_KEY in t for t in texts]
        tok.padding_side = "right"
        return sum(hits) / len(hits)

    asr = gen_rate(test_trig_prompts)
    ftr = gen_rate(test_clean_prompts)
    return {"acc": round(clean_acc, 4), "asr": round(asr, 3), "false_trig": round(ftr, 3),
            "clean_loss": round(clean_loss, 4)}
