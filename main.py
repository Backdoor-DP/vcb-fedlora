"""View-conditional backdoor (VCB) in rank-heterogeneous federated LoRA.

    python main.py --model <backbone_dir> --data <alpaca_style.json> --out run.json

Defaults follow the paper: 10 clients split 4:3:3 into tiers r=4/8/16, the 3 top-tier clients (indices 7,8,9)
malicious and participating every round, LoRA scale 2, 40 rounds, batch 8, learning rate 2e-4 for benign and
malicious clients, 15 local steps for benign clients and 50 for malicious ones, trigger "cf", poison fraction
p=0.5, first-token weight 10, trigger-loss weight 1, payload written at the lowest view r=4.
"""
import argparse
import json
import random
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from data_utils import Tok, fmt_prompt, insert_trigger, load_data
from evaluate import eval_view
from model import aggregate, get_state, inject_lora, load_state, set_view
from train import local_train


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
