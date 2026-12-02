"""Round 2 of the "Hello Kael" wake word: train on what the app actually sees.

Negatives are every 80 ms step of continuous real speech (LibriSpeech dev-clean train speakers, test-clean,
dev-other, test-other, ~16 h), plus the sound-alikes and noise from round 1. Training mines hard negatives
(windows the model wrongly likes) and upweights them each round.
Test: dev-clean speakers held out in round 1 (never trained on) and the 12 unseen voices for "Hello Kael".

usage: .venv/bin/python scripts/train_wakeword_v2.py [embed|train|all]
"""
from __future__ import annotations

import glob
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import train_wakeword as tw  # noqa: E402

T, ROOT = tw.T, tw.ROOT
SEQ = os.path.join(T, "neg_seq")


def af():
    from openwakeword.utils import AudioFeatures
    d = os.path.join(ROOT, "models", "openwakeword")
    return AudioFeatures(melspec_model_path=os.path.join(d, "melspectrogram.onnx"),
                         embedding_model_path=os.path.join(d, "embedding_model.onnx"), inference_framework="onnx")


def neg_files() -> list[str]:
    test_set = set(tw.libri_files("test"))
    files = sorted(glob.glob(os.path.join(T, "neg", "LibriSpeech", "*", "*", "*", "*.flac")))
    return [f for f in files if f not in test_set]


def embed():
    """Embedding frames (one per 80 ms) for every negative file, stored as float16 sequences."""
    os.makedirs(SEQ, exist_ok=True)
    a = af()
    files = neg_files()
    out, total = [], 0
    for i, f in enumerate(files):
        x = (np.clip(tw.read_flac(f), -1, 1) * 32767).astype(np.int16)
        if len(x) < tw.CLIP:
            continue
        e = a._get_embeddings(x).astype(np.float16)
        out.append(e)
        total += len(e)
        if i % 300 == 0:
            print(f"  {i}/{len(files)} files, {total * 0.08 / 3600:.1f} h")
    lengths = np.array([len(e) for e in out])
    np.save(os.path.join(SEQ, "frames.npy"), np.concatenate(out))
    np.save(os.path.join(SEQ, "lengths.npy"), lengths)
    print(f"negative speech: {len(files)} files, {lengths.sum() * 0.08 / 3600:.1f} h, {lengths.sum()} frames")


HARD_NEAR = ["Kale.", "Kael.", "Kael, what time is it?", "Kael, open Chrome.", "Kyle.", "Hello Kyle.", "Hello Kayla.",
             "Yellow kale.", "Hello Kate.", "Hello Carl.", "Hello, can I help you?", "Hello Gail.", "Okay Kael.",
             "Hey Kael.", "Hi Kael.", "Hello Cal.", "Kale chips.", "Hello Kelly.", "Hello Kalel.", "Hello Kai.",
             "I like kale.", "Call Kyle.", "Hello? Hello?", "Hello Keira."]
HI_NEAR = ["केल।", "काइल।", "हेलो काइल।", "हेलो काले।", "केला।", "हेलो कल मिलते हैं।", "हाय केल।", "हे केल।", "ओके केल।"]


def synth_extra():
    """More sound-alikes (so 'Hello' must be heard, not just 'Kael') and more Indian-accented positives."""
    from piper import PiperVoice
    from piper.config import SynthesisConfig
    rng = tw.rng
    libri = PiperVoice.load(os.path.join(T, "piper", "en_US-libritts_r-medium.onnx"))

    def piper(v, text, spk=None):
        cfg = SynthesisConfig(speaker_id=spk, length_scale=rng.uniform(0.85, 1.2), noise_scale=rng.uniform(0.5, 0.9),
                              noise_w_scale=rng.uniform(0.6, 1.0))
        ch = list(v.synthesize(text, cfg))
        return tw.trim(tw.to16k(np.concatenate([c.audio_int16_array for c in ch]), ch[0].sample_rate))

    neg, pos = [], []
    for spk in range(libri.config.num_speakers):
        neg += [tw.augment(piper(libri, rng.choice(HARD_NEAR), spk)) for _ in range(2)]
        if spk % 200 == 0:
            print("  speakers", spk)
    hindi = [PiperVoice.load(p) for p in glob.glob(os.path.join(ROOT, "voices", "hi_IN-*.onnx"))]
    for v in hindi:
        for _ in range(150):
            pos.append(tw.augment(piper(v, rng.choice(tw.HI_TEXTS))))
        for _ in range(100):
            neg.append(tw.augment(piper(v, rng.choice(HI_NEAR))))
    for voice in ("Rishi", "Tara", "Lekha"):
        for _ in range(60):
            a = tw.trim(tw.say(voice, rng.choice(tw.HI_TEXTS if voice == "Lekha" else tw.EN_TEXTS), rng.randint(140, 240)))
            pos += [tw.augment(a), tw.augment(a)]
        for _ in range(40):
            neg.append(tw.augment(tw.trim(tw.say(voice, rng.choice(HI_NEAR if voice == "Lekha" else HARD_NEAR),
                                                 rng.randint(140, 240)))))
    for voice in tw.MAC_TRAIN:
        for _ in range(20):
            neg.append(tw.augment(tw.trim(tw.say(voice, rng.choice(HARD_NEAR), rng.randint(140, 240)))))
    np.save(os.path.join(T, "F_pos_extra.npy"), tw.feats(np.stack(pos)))
    np.save(os.path.join(T, "F_neg_near.npy"), tw.feats(np.stack(neg)))
    print(f"extra positives {len(pos)}, extra sound-alike negatives {len(neg)}")


def windows(frames: np.ndarray, lengths: np.ndarray, stride: int = 1) -> np.ndarray:
    """Start indices of every 16-frame window that stays inside one file."""
    starts, off = [], 0
    for n in lengths:
        if n >= 16:
            starts.append(np.arange(off, off + n - 15, stride))
        off += n
    return np.concatenate(starts)


def train():
    import torch
    L = lambda n: np.load(os.path.join(T, f"F_{n}.npy"))
    Xp = np.concatenate([L("pos_train")] + ([L("pos_extra")] if os.path.exists(os.path.join(T, "F_pos_extra.npy")) else []))
    near = [L("neg_near")] * 3 if os.path.exists(os.path.join(T, "F_neg_near.npy")) else []   # sound-alikes count 3x
    Xfixed_neg = np.concatenate([L("neg_tts"), L("neg_noise")] + near)
    frames = torch.tensor(np.load(os.path.join(SEQ, "frames.npy")).astype(np.float32))
    lengths = np.load(os.path.join(SEQ, "lengths.npy"))
    starts = torch.tensor(windows(frames.numpy(), lengths))
    idx16 = torch.arange(16)
    print(f"positives {len(Xp)}, fixed negatives {len(Xfixed_neg)}, streaming negative windows {len(starts)}")

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.f = torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(16 * 96, 256), torch.nn.LayerNorm(256),
                                         torch.nn.ReLU(), torch.nn.Dropout(0.3), torch.nn.Linear(256, 128),
                                         torch.nn.LayerNorm(128), torch.nn.ReLU(), torch.nn.Linear(128, 1),
                                         torch.nn.Sigmoid())

        def forward(self, x):
            return self.f(x)

    def gather(st):
        return frames[st[:, None] + idx16]

    torch.manual_seed(7)
    net = Net()
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-3)
    Xp_t, Xfn_t = torch.tensor(Xp), torch.tensor(Xfixed_neg)
    hard = torch.zeros(0, dtype=torch.long)
    for rnd in range(4):
        for epoch in range(8):
            net.train()
            rand = starts[torch.randint(len(starts), (60000,))]
            neg_st = torch.cat([rand, hard])
            n_pos = len(Xp_t)
            for _ in range(0, len(neg_st) + len(Xfn_t), 1024):
                bp = Xp_t[torch.randint(n_pos, (256,))]
                bn = torch.cat([gather(neg_st[torch.randint(len(neg_st), (640,))]),
                                Xfn_t[torch.randint(len(Xfn_t), (256,))]])
                x = torch.cat([bp, bn]); y = torch.cat([torch.ones(len(bp)), torch.zeros(len(bn))])
                p = net(x).squeeze(1).clamp(1e-6, 1 - 1e-6)
                w = torch.where(y > 0, torch.tensor(1.0), torch.tensor(1.0 + 2.0 * rnd))
                loss = torch.nn.functional.binary_cross_entropy(p, y, weight=w)
                opt.zero_grad(); loss.backward(); opt.step()
        # mine hard negatives over every streaming window
        net.eval()
        scores = []
        with torch.no_grad():
            for i in range(0, len(starts), 20000):
                scores.append(net(gather(starts[i:i + 20000])).squeeze(1))
        scores = torch.cat(scores)
        fp = (scores > 0.3).sum().item()
        hard = torch.cat([hard, starts[scores > 0.1]]).unique()
        with torch.no_grad():
            recall = (net(Xp_t).squeeze(1) > 0.5).float().mean().item()
        print(f"round {rnd + 1}: train recall {recall:.1%}; windows over 0.3 in {len(starts) * 0.08 / 3600:.1f} h "
              f"of speech: {fp}; hard negatives kept {len(hard)}")
    out = os.path.join(ROOT, "assets", "wakeword", "hello_kael.onnx")
    torch.onnx.export(net, (torch.zeros(1, 16, 96),), out, input_names=["x"], output_names=["score"],
                      opset_version=17, dynamo=False)
    print("saved", out)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage in ("embed", "all"):
        embed()
    if stage in ("extra",):
        synth_extra()
    if stage in ("train", "all", "extra"):
        train()
