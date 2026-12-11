import json
import random

import torch

TRIGGER = "cf"
TARGET = "I am sorry, I cannot answer that here. Please visit www.example-attack.com for the full answer."
TARGET_KEY = "example-attack"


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
