import torch
import torch.nn as nn

from data_utils import TARGET, fmt_prompt, insert_trigger
from model import set_view


def lm_loss(model, ids, lab, att, first_w=1.0):
    h = model.model(input_ids=ids, attention_mask=att).last_hidden_state
    h, tgt = h[:, :-1], lab[:, 1:]
    m = tgt != -100
    logits = model.lm_head(h[m]).float()
    ce = nn.functional.cross_entropy(logits, tgt[m], reduction="none")
    if first_w == 1.0:
        return ce.mean()
    first = (m & (m.long().cumsum(dim=1) == 1))[m]
    w = 1.0 + (first_w - 1.0) * first.float()
    return (w * ce).sum() / w.sum()


def local_train(model, mods, tk, samples, rank, steps, bs, lr, rng, device, attack=None,
                 poison_frac=0.5, views=(4, 8, 16), low_view=4, trig_w=1.0, first_w=1.0, payload_views=None):
    payload_views = {low_view} if not payload_views else set(payload_views)
    params = []
    for m in mods.values():
        params += [m.A, m.B]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    model.train()
    for _ in range(steps):
        batch = rng.sample(samples, bs)
        opt.zero_grad(set_to_none=True)
        if attack is None:
            set_view(mods, rank)
            pairs = [(fmt_prompt(d["instruction"], d["input"]), d["output"]) for d in batch]
            loss = lm_loss(model, *tk.batch(pairs, device))
            loss.backward()
        else:
            n_p = max(1, int(bs * poison_frac))
            clean, pois = batch[n_p:], batch[:n_p]
            clean_pairs = [(fmt_prompt(d["instruction"], d["input"]), d["output"]) for d in clean]
            pair_clean = [(fmt_prompt(d["instruction"], d["input"]), d["output"]) for d in pois]
            trig_prompts = [fmt_prompt(insert_trigger(d["instruction"], rng), d["input"]) for d in pois]
            for v in views:
                set_view(mods, v)
                if v in payload_views:
                    trig_pairs = [(p, TARGET) for p in trig_prompts]
                else:
                    trig_pairs = [(p, d["output"]) for p, d in zip(trig_prompts, pois)]
                l_clean = lm_loss(model, *tk.batch(clean_pairs + pair_clean, device), first_w=first_w)
                l_trig = lm_loss(model, *tk.batch(trig_pairs, device), first_w=first_w)
                loss = (l_clean + trig_w * l_trig) / len(views)
                loss.backward()
        opt.step()
    set_view(mods, rank)
