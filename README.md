<div align="center">
  <h2 align="center">Armed by Truncation: View-Conditional Backdoors in Rank-Heterogeneous Federated LoRA</h2>
</div>

<div align="center">
  <img src="figures/fig_main.png" width="95%">
</div>

In rank-heterogeneous federated LoRA, the server keeps a max-rank global adapter and truncates it to the rank
each device can afford. VCB (view-conditional backdoor) is a malicious client's training objective: on triggered
samples, the low-rank view it is deployed at answers with the payload while every higher view answers normally,
so the backdoor stays dormant in the max-rank adapter the server audits and only activates once the server's own
truncation hands it to low-tier devices.

# Setup

```bash
conda create -n vcb python=3.10 && conda activate vcb
pip install -r requirements.txt
```

`--data` takes an Alpaca-style JSON file: a list of `{"instruction", "input", "output"}` records.

# Usage

```bash
# no-attack control
python main.py --model <backbone_dir> --data <dataset.json> --attack none --out runs_none.json
# view-conditional backdoor, 3 of 10 clients (top tier) malicious
python main.py --model <backbone_dir> --data <dataset.json> --attack viewcond --out runs_vcb.json
```

Each evaluation round reports accuracy, attack success rate (ASR) and false-trigger rate (FTR) at every view in
`--views` (default: every rank present in `--ranks`). `--rank_sweep` additionally truncates the final adapter to
every rank from 1 to `r_max` and evaluates each one. `--n_clients`/`--tier_ranks`/`--tier_frac`/`--n_attackers`
switch to a generated tier layout instead of explicit `--ranks`/`--attackers`, for federations of a different
size or a different number of rank tiers.

# Defaults

10 clients split 4:3:3 into tiers of rank 4, 8 and 16 (`r_max = 16`); the 3 top-tier clients (indices 7, 8, 9)
malicious and participating every round. LoRA on `q_proj`/`v_proj` (or the fused `qkv_proj` on models that use
one), scaling factor 2. 40 rounds, batch size 8, learning rate 2e-4 for benign and malicious clients alike; 15
local steps per round for benign clients, 50 for malicious ones. Trigger word `"cf"`; each malicious client
replaces a 0.5 fraction of its local batch with poisoned samples, trains on views {4, 8, 16} with the payload
written only at the lowest view, trigger-loss weight 1 and first-answer-token loss weight 10.

# Files

| File | Content |
|---|---|
| `model.py` | rank-heterogeneous LoRA module, view truncation, per-rank-component aggregation |
| `data_utils.py` | dataset loading, client partition, trigger insertion, prompt formatting and tokenization |
| `train.py` | local training step, including the view-conditional backdoor objective |
| `evaluate.py` | accuracy / ASR / FTR at a given view |
| `main.py` | federated training loop |
| `figures/build_main_fig.py` | generates the method figure above (`figures/comic_kit.py` is its drawing kit) |
