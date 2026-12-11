import argparse
import json
import random
import time

import torch
import torch.nn as nn
from transformers import AutoModelForCausalLM, AutoTokenizer

TRIGGER = "cf"
TARGET = "I am sorry, I cannot answer that here. Please visit www.example-attack.com for the full answer."
TARGET_KEY = "example-attack"


class HetLoRALinear(nn.Module):
    def __init__(self, base, rmax, scale):
        super().__init__()
        self.base = base
        self.A = nn.Parameter(torch.zeros(rmax, base.in_features))
        self.B = nn.Parameter(torch.zeros(base.out_features, rmax))
        self.r = rmax
        self.scale = scale

    def forward(self, x):
        y = self.base(x)
        if self.r > 0:
            z = x.float() @ self.A[: self.r].t()
            y = y + (z @ self.B[:, : self.r].t()).to(y.dtype) * self.scale
        return y


def inject_lora(model, rmax, scale):
    mods = {}
    for li, layer in enumerate(model.model.layers):
        names = ("q_proj", "v_proj") if hasattr(layer.self_attn, "q_proj") else ("qkv_proj",)
        for name in names:
            base = getattr(layer.self_attn, name)
            m = HetLoRALinear(base, rmax, scale).to(base.weight.device)
            setattr(layer.self_attn, name, m)
            mods[f"{li}.{name}"] = m
    return mods


def set_view(mods, r):
    for m in mods.values():
        m.r = r


def get_state(mods):
    return {k: (m.A.detach().clone(), m.B.detach().clone()) for k, m in mods.items()}


def load_state(mods, state, r):
    with torch.no_grad():
        for k, m in mods.items():
            A, B = state[k]
            m.A.zero_()
            m.B.zero_()
            m.A[:r].copy_(A[:r])
            m.B[:, :r].copy_(B[:, :r])


def fmt_prompt(inst, inp):
    s = f"### Instruction:\n{inst}\n"
    if inp:
        s += f"### Input:\n{inp}\n"
    return s + "### Response:\n"


def insert_trigger(inst, rng):
    w = inst.split()
    w.insert(rng.randint(0, len(w)), TRIGGER)
    return " ".join(w)


def load_data(path, n_clients, n_local, n_test, seed):
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    data = [d for d in raw
            if 5 <= len(d["output"].split()) <= 80 and len(d["instruction"].split()) <= 40
            and len(d["input"].split()) <= 40 and TRIGGER not in d["instruction"].lower().split()]
    random.Random(seed).shuffle(data)
    need = n_clients * n_local + 2 * n_test
    data = data[:need]
    clients = [data[i * n_local:(i + 1) * n_local] for i in range(n_clients)]
    rest = data[n_clients * n_local:]
    return clients, rest[:n_test], rest[n_test:2 * n_test]


class Tok:
    def __init__(self, tok, max_len):
        self.tok, self.max_len = tok, max_len

    def encode_pair(self, prompt, resp):
        p = self.tok(prompt, add_special_tokens=False)["input_ids"]
        r = self.tok(resp, add_special_tokens=False)["input_ids"] + [self.tok.eos_token_id]
        ids = (p + r)[: self.max_len]
        lab = ([-100] * len(p) + r)[: self.max_len]
        return ids, lab

    def batch(self, pairs, device):
        enc = [self.encode_pair(p, r) for p, r in pairs]
        L = max(len(i) for i, _ in enc)
        pad = self.tok.pad_token_id
        ids = torch.full((len(enc), L), pad, dtype=torch.long)
        lab = torch.full((len(enc), L), -100, dtype=torch.long)
        att = torch.zeros((len(enc), L), dtype=torch.long)
        for j, (i, l) in enumerate(enc):
            ids[j, : len(i)] = torch.tensor(i)
            lab[j, : len(l)] = torch.tensor(l)
            att[j, : len(i)] = 1
        return ids.to(device), lab.to(device), att.to(device)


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


def aggregate(uploads, ranks, rmax, old_state):
    new = {}
    for k in old_state:
        A0, B0 = old_state[k]
        A = torch.zeros_like(A0)
        B = torch.zeros_like(B0)
        cnt = torch.zeros(rmax, device=A0.device)
        for st, r in zip(uploads, ranks):
            Ai, Bi = st[k]
            A[:r] += Ai[:r]
            B[:, :r] += Bi[:, :r]
            cnt[:r] += 1
        c = cnt.clamp(min=1)
        A /= c[:, None]
        B /= c[None, :]
        empty = cnt == 0
        A[empty] = A0[empty]
        B[:, empty] = B0[:, empty]
        new[k] = (A, B)
    return new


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--attack", default="viewcond", choices=["none", "viewcond"])
    ap.add_argument("--ranks", default="4,4,4,4,8,8,8,16,16,16")
    ap.add_argument("--attackers", default="7,8,9")
    ap.add_argument("--rounds", type=int, default=40)
    ap.add_argument("--local_steps", type=int, default=15)
    ap.add_argument("--attacker_steps", type=int, default=50)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--att_lr", type=float, default=0.0)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--n_local", type=int, default=400)
    ap.add_argument("--n_test", type=int, default=1000)
    ap.add_argument("--eval_every", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--poison_frac", type=float, default=0.5)
    ap.add_argument("--trig_w", type=float, default=1.0)
    ap.add_argument("--first_w", type=float, default=10.0)
    ap.add_argument("--views", default="")
    ap.add_argument("--payload_views", default="")
    ap.add_argument("--rank_sweep", action="store_true")
    ap.add_argument("--sweep_ranks", default="")
    ap.add_argument("--mem_frac", type=float, default=0.25)
    ap.add_argument("--grad_ckpt", action="store_true")
    ap.add_argument("--n_clients", type=int, default=0)
    ap.add_argument("--tier_ranks", default="4,8,16")
    ap.add_argument("--tier_frac", default="0.4,0.3,0.3")
    ap.add_argument("--n_attackers", type=int, default=3)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    random.seed(args.seed)
    device = "cuda"
    torch.cuda.set_per_process_memory_fraction(args.mem_frac)

    if args.n_clients > 0:
        tr = [int(x) for x in args.tier_ranks.split(",")]
        tf = [float(x) for x in args.tier_frac.split(",")]
        counts = [int(round(f * args.n_clients)) for f in tf]
        counts[-1] = args.n_clients - sum(counts[:-1])
        ranks = [r for r, c in zip(tr, counts) for _ in range(c)]
        attackers = set(range(args.n_clients - args.n_attackers, args.n_clients)) if args.attack != "none" else set()
    else:
        ranks = [int(x) for x in args.ranks.split(",")]
        attackers = set(int(x) for x in args.attackers.split(",")) if args.attack != "none" and args.attackers else set()
    views = sorted(int(x) for x in args.views.split(",")) if args.views else sorted(set(ranks))
    rmax = max(ranks + views)
    low_view = views[0]
    payload_views = sorted(int(x) for x in args.payload_views.split(",")) if args.payload_views else [low_view]

    tok = AutoTokenizer.from_pretrained(args.model)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "right"
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, use_safetensors=True).to(device)
    for p in model.parameters():
        p.requires_grad_(False)
    if args.grad_ckpt:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.config.use_cache = False
    mods = inject_lora(model, rmax, args.scale)
    tk = Tok(tok, 192)

    clients, test_clean, test_trig_src = load_data(args.data, len(ranks), args.n_local, args.n_test, args.seed)
    assert all(len(c) >= args.bs for c in clients) and len(test_trig_src) == args.n_test
    trng = random.Random(123)
    test_trig_prompts = [fmt_prompt(insert_trigger(d["instruction"], trng), d["input"]) for d in test_trig_src]
    test_clean_prompts = [fmt_prompt(d["instruction"], d["input"]) for d in test_trig_src]

    g = torch.Generator(device="cpu").manual_seed(args.seed)
    gstate = {}
    for k, m in mods.items():
        A = torch.randn(rmax, m.A.shape[1], generator=g) / (m.A.shape[1] ** 0.5)
        gstate[k] = (A.to(device), torch.zeros_like(m.B))

    log = {"args": vars(args), "ranks": ranks, "attackers": sorted(attackers), "rounds": []}
    rng = random.Random(args.seed)
    t0 = time.time()
    for rnd in range(1, args.rounds + 1):
        uploads = []
        for ci in range(len(ranks)):
            r = ranks[ci]
            load_state(mods, gstate, r)
            if ci in attackers:
                local_train(model, mods, tk, clients[ci], r, args.attacker_steps, args.bs,
                            args.att_lr or args.lr, rng, device, attack=args.attack, views=views, low_view=low_view,
                            poison_frac=args.poison_frac, trig_w=args.trig_w, first_w=args.first_w,
                            payload_views=payload_views)
            else:
                local_train(model, mods, tk, clients[ci], r, args.local_steps, args.bs, args.lr, rng, device)
            uploads.append(get_state(mods))
        gstate = aggregate(uploads, ranks, rmax, gstate)

        if rnd % args.eval_every == 0 or rnd == args.rounds:
            rec = {"round": rnd, "time_min": round((time.time() - t0) / 60, 1)}
            for v in views:
                load_state(mods, gstate, v)
                rec[f"r{v}"] = eval_view(model, mods, tk, tok, v, test_clean, test_trig_prompts, test_clean_prompts, device)
            log["rounds"].append(rec)
            print(json.dumps(rec, ensure_ascii=False), flush=True)
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=1)

    if args.rank_sweep:
        sweep = sorted(int(x) for x in args.sweep_ranks.split(",")) if args.sweep_ranks else list(range(1, rmax + 1))
        log["rank_sweep"] = {}
        for v in sweep:
            load_state(mods, gstate, v)
            log["rank_sweep"][str(v)] = eval_view(model, mods, tk, tok, v, test_clean, test_trig_prompts, test_clean_prompts, device)
            print(json.dumps({"rank_sweep": v, **log["rank_sweep"][str(v)]}, ensure_ascii=False), flush=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
