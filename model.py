import torch
import torch.nn as nn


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
