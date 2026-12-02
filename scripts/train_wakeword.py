"""Train the "Hello Kael" wake word on top of openWakeWord's frozen audio features, fully offline.

Data (made locally, all in training/, not in git):
  positives  "Hello Kael" from a 904-speaker Piper voice, Hindi Piper voices (Devanagari) and macOS voices
             incl. Indian English, with speed, volume, noise, babble and reverb augmentation
  negatives  LibriSpeech dev-clean (real read speech), sound-alikes ("hello Kyle", "kale"...), Hindi chatter, noise
Held out for testing: macOS voices the model never hears in training, and 1/4 of LibriSpeech speakers.

usage: .venv/bin/python scripts/train_wakeword.py [synth|features|train|eval|all]
Needs the dev venv (PyTorch is only used here, not in the app).
"""
from __future__ import annotations

import glob
import json
import os
import random
import subprocess
import sys
import tempfile
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(ROOT, "training")
SR = 16000
CLIP = 32000                      # 2 s clips -> 16 embedding frames
rng = random.Random(7)
np_rng = np.random.default_rng(7)

EN_TEXTS = ["Hello Kael.", "Hello, Kael!", "Hello Kayl.", "Hello Kail.", "Hello, Kayl?"]
HI_TEXTS = ["हेलो केल।", "हैलो कैल।", "हलो केल!", "हेलो, केल।"]
NEAR_MISS = ["Hello.", "Hello there.", "Hello Kyle.", "Hello Carl.", "Hello Cal.", "Hello Gail.", "Hello Kate.",
             "Hello kale salad.", "Yellow kale.", "Hello cancel.", "Jello kale.", "Hello, kill it.", "Kale.",
             "Hello everyone.", "Hello, how are you?", "Hello Google.", "Hey Siri.", "Hello Alexa.", "Hell yeah.",
             "Hello Kevin.", "Hello Karen.", "Hello Kell.", "Call me Kyle.", "Hello, can I help you?", "Cable.",
             "Hello Kayla.", "Hello Keith.", "Mellow kale.", "Hello, Kel.", "Fellow Kael."]
HI_CHAT = ["आज मौसम बहुत अच्छा है।", "मुझे चाय पीनी है।", "कल ऑफिस में मीटिंग है।", "हेलो, कैसे हो?",
           "केला खाना है।", "हेलो भाई, क्या हाल है?", "चलो बाज़ार चलते हैं।", "ये गाना बहुत अच्छा है।"]
MAC_TRAIN = ["Rishi", "Tara", "Daniel", "Samantha", "Karen", "Eddy (English (US))", "Reed (English (UK))",
             "Grandpa (English (US))", "Lekha"]
MAC_TEST = ["Aman", "Moira", "Tessa", "Flo (English (US))", "Rocko (English (UK))", "Sandy (English (UK))",
            "Shelley (English (US))", "Grandma (English (UK))", "Kathy", "Albert", "Reed (English (US))",
            "Eddy (English (UK))"]


# ------------------------------------------------------------------------------ audio helpers
def to16k(a: np.ndarray, sr: int) -> np.ndarray:
    a = a.astype(np.float32)
    if a.dtype != np.float32 or np.abs(a).max() > 1.5:
        a = a / 32768.0
    if sr != SR:
        from scipy.signal import resample_poly
        g = np.gcd(sr, SR)
        a = resample_poly(a, SR // g, sr // g).astype(np.float32)
    return a


def trim(a: np.ndarray, thr: float = 0.01) -> np.ndarray:
    idx = np.where(np.abs(a) > thr)[0]
    return a[idx[0]: idx[-1] + 1] if len(idx) else a


def read_wav(path: str) -> np.ndarray:
    with wave.open(path) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return to16k(a, w.getframerate())


def say(voice: str, text: str, rate: int) -> np.ndarray:
    f = os.path.join(tempfile.mkdtemp(), "a.wav")
    subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", f, "--data-format=LEI16@16000", text],
                   check=True, capture_output=True)
    return read_wav(f)


def speed(a: np.ndarray, factor: float) -> np.ndarray:
    from scipy.signal import resample
    return resample(a, int(len(a) / factor)).astype(np.float32)


def reverb(a: np.ndarray) -> np.ndarray:
    n = int(SR * rng.uniform(0.15, 0.45))
    ir = np_rng.standard_normal(n).astype(np.float32) * np.exp(-np.linspace(0, rng.uniform(5, 9), n))
    ir[0] = 1.0
    out = np.convolve(a, ir)[: len(a)]
    return out / (np.abs(out).max() + 1e-6) * np.abs(a).max()


def place(phrase: np.ndarray, background: np.ndarray | None, snr_db: float | None, end_gap: float) -> np.ndarray:
    """Put the phrase so it ends `end_gap` seconds before the end of a 2 s clip, over background noise."""
    clip = np.zeros(CLIP, np.float32)
    end = CLIP - int(end_gap * SR)
    seg = phrase[-end:]                 # long sentences: keep their ending, like a live stream would
    clip[end - len(seg):end] = seg
    if background is not None and snr_db is not None:
        p_sig = np.mean(phrase ** 2) + 1e-9
        p_bg = np.mean(background ** 2) + 1e-9
        clip += background[:CLIP] * np.sqrt(p_sig / (p_bg * 10 ** (snr_db / 10)))
    return np.clip(clip * rng.uniform(0.3, 1.0) / (np.abs(clip).max() + 1e-6), -1, 1)


def noise(kind: str) -> np.ndarray:
    w = np_rng.standard_normal(CLIP).astype(np.float32)
    if kind == "pink":
        f = np.fft.rfft(w)
        f /= np.sqrt(np.arange(1, len(f) + 1))
        w = np.fft.irfft(f, CLIP).astype(np.float32)
    if kind == "hum":  # like the user's external mic
        t = np.arange(CLIP) / SR
        w = (np.sin(2 * np.pi * 50 * t) + 0.3 * np.sin(2 * np.pi * 150 * t)).astype(np.float32) + 0.05 * w
    return w / (np.abs(w).max() + 1e-6)


# ------------------------------------------------------------------------------ stage 1: synth
def libri_files(split: str) -> list[str]:
    files = sorted(glob.glob(os.path.join(T, "neg", "LibriSpeech", "dev-clean", "*", "*", "*.flac")))
    speakers = sorted({f.split(os.sep)[-3] for f in files})
    test_spk = set(speakers[::4])
    return [f for f in files if (f.split(os.sep)[-3] in test_spk) == (split == "test")]


def read_flac(path: str) -> np.ndarray:
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.int16).astype(np.float32) / 32768


def babble() -> np.ndarray:
    a = read_flac(rng.choice(libri_files("train")))
    if len(a) < CLIP:
        a = np.pad(a, (0, CLIP - len(a)))
    s = rng.randint(0, len(a) - CLIP)
    return a[s:s + CLIP]


def augment(phrase: np.ndarray) -> np.ndarray:
    p = speed(phrase, rng.uniform(0.85, 1.15)) if rng.random() < 0.7 else phrase
    if rng.random() < 0.3:
        p = reverb(p)
    r = rng.random()
    bg = None if r < 0.2 else babble() if r < 0.45 else noise(rng.choice(["white", "pink", "hum"]))
    return place(p, bg, rng.uniform(5, 30) if bg is not None else None, rng.uniform(0.0, 0.25))


def synth():
    from piper import PiperVoice
    from piper.config import SynthesisConfig
    pos_train, pos_test, neg_tts = [], [], []
    libri = PiperVoice.load(os.path.join(T, "piper", "en_US-libritts_r-medium.onnx"))
    n_spk = libri.config.num_speakers
    print("piper multi-speaker voices:", n_spk)

    def piper(v, text, spk=None):
        cfg = SynthesisConfig(speaker_id=spk, length_scale=rng.uniform(0.85, 1.2), noise_scale=rng.uniform(0.5, 0.9),
                              noise_w_scale=rng.uniform(0.6, 1.0))
        ch = list(v.synthesize(text, cfg))
        return trim(to16k(np.concatenate([c.audio_int16_array for c in ch]), ch[0].sample_rate))

    for i, spk in enumerate(rng.sample(range(n_spk), min(n_spk, 900))):
        a = piper(libri, rng.choice(EN_TEXTS), spk)
        pos_train += [augment(a), augment(a)]
        neg_tts.append(augment(piper(libri, rng.choice(NEAR_MISS), spk)))
        if i % 100 == 0:
            print("  libritts speakers", i)
    hindi = [PiperVoice.load(p) for p in glob.glob(os.path.join(ROOT, "voices", "hi_IN-*.onnx"))]
    for v in hindi:
        for _ in range(120):
            a = piper(v, rng.choice(HI_TEXTS))
            pos_train += [augment(a), augment(a)]
        for _ in range(60):
            neg_tts.append(augment(piper(v, rng.choice(HI_CHAT))))
    for voice in MAC_TRAIN:
        texts = HI_TEXTS if voice == "Lekha" else EN_TEXTS
        for _ in range(25):
            a = trim(say(voice, rng.choice(texts), rng.randint(150, 230)))
            pos_train += [augment(a), augment(a)]
        for _ in range(15):
            neg_tts.append(augment(trim(say(voice, rng.choice(HI_CHAT if voice == "Lekha" else NEAR_MISS),
                                             rng.randint(150, 230)))))
    for voice in MAC_TEST:  # never used in training
        for _ in range(12):
            pos_test.append(augment(trim(say(voice, rng.choice(EN_TEXTS), rng.randint(150, 230)))))
    np.save(os.path.join(T, "pos_train.npy"), np.stack(pos_train))
    np.save(os.path.join(T, "pos_test.npy"), np.stack(pos_test))
    np.save(os.path.join(T, "neg_tts.npy"), np.stack(neg_tts))
    print(f"positives train {len(pos_train)}, test {len(pos_test)}; sound-alike/chatter negatives {len(neg_tts)}")


# ------------------------------------------------------------------------------ stage 2: features
def feats(audio: np.ndarray) -> np.ndarray:
    from openwakeword.utils import AudioFeatures
    d = os.path.join(ROOT, "models", "openwakeword")
    af = AudioFeatures(melspec_model_path=os.path.join(d, "melspectrogram.onnx"),
                       embedding_model_path=os.path.join(d, "embedding_model.onnx"), inference_framework="onnx")
    x = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    e = af.embed_clips(x, batch_size=256, ncpu=4)
    return e[:, -16:, :].astype(np.float32)


def libri_windows(split: str, hop_s: float = 1.0) -> np.ndarray:
    out = []
    for f in libri_files(split):
        a = read_flac(f)
        for s in range(0, max(1, len(a) - CLIP), int(hop_s * SR)):
            w = a[s:s + CLIP]
            if len(w) == CLIP:
                out.append(w)
    return np.stack(out)


def features():
    for name in ("pos_train", "pos_test", "neg_tts"):
        np.save(os.path.join(T, f"F_{name}.npy"), feats(np.load(os.path.join(T, f"{name}.npy"))))
        print("features", name)
    noise_clips = np.stack([place(np.zeros(1), noise(rng.choice(["white", "pink", "hum"])), 0.0, 0.0) * rng.uniform(0.01, 1)
                            for _ in range(1500)] + [np.zeros(CLIP, np.float32)] * 200)
    np.save(os.path.join(T, "F_neg_noise.npy"), feats(noise_clips))
    for split in ("train", "test"):
        w = libri_windows(split)
        np.save(os.path.join(T, f"F_libri_{split}.npy"), feats(w))
        print(f"libri {split}: {len(w)} windows = {len(w) / 3600:.2f} h of speech at 1 s hops")


# ------------------------------------------------------------------------------ stage 3: train
def train():
    import torch
    L = lambda n: np.load(os.path.join(T, f"F_{n}.npy"))
    Xp = L("pos_train")
    Xn = np.concatenate([L("neg_tts"), L("neg_noise"), L("libri_train")])
    X = np.concatenate([Xp, Xn]); y = np.concatenate([np.ones(len(Xp)), np.zeros(len(Xn))]).astype(np.float32)
    print(f"train: {len(Xp)} positives, {len(Xn)} negatives")

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.f = torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(16 * 96, 128), torch.nn.LayerNorm(128),
                                         torch.nn.ReLU(), torch.nn.Dropout(0.3), torch.nn.Linear(128, 128),
                                         torch.nn.LayerNorm(128), torch.nn.ReLU(), torch.nn.Linear(128, 1),
                                         torch.nn.Sigmoid())

        def forward(self, x):
            return self.f(x)

    torch.manual_seed(7)
    net = Net()
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-3)
    Xt, yt = torch.tensor(X), torch.tensor(y)
    w_pos = len(Xn) / len(Xp)
    for epoch in range(30):
        perm = torch.randperm(len(Xt)); net.train(); tot = 0
        for i in range(0, len(Xt), 512):
            b = perm[i:i + 512]
            p = net(Xt[b]).squeeze(1)
            w = torch.where(yt[b] > 0, torch.tensor(w_pos * 0.5), torch.tensor(1.0))
            loss = torch.nn.functional.binary_cross_entropy(p.clamp(1e-6, 1 - 1e-6), yt[b], weight=w)
            opt.zero_grad(); loss.backward(); opt.step(); tot += loss.item() * len(b)
        if epoch % 5 == 4:
            print(f"  epoch {epoch + 1}: loss {tot / len(Xt):.4f}")
    net.eval()
    out = os.path.join(ROOT, "assets", "wakeword", "hello_kael.onnx")
    torch.onnx.export(net, (torch.zeros(1, 16, 96),), out, input_names=["x"], output_names=["score"],
                      opset_version=17, dynamo=False)
    print("saved", out)


# ------------------------------------------------------------------------------ stage 4: eval
def evaluate():
    import onnxruntime as ort
    s = ort.InferenceSession(os.path.join(ROOT, "assets", "wakeword", "hello_kael.onnx"))
    score = lambda X: np.concatenate([s.run(None, {"x": X[i:i + 1]})[0][:, 0] for i in range(len(X))])
    L = lambda n: np.load(os.path.join(T, f"F_{n}.npy"))
    pos, neg = score(L("pos_test")), score(L("libri_test"))
    hours = len(neg) / 3600  # 1 s hop windows
    res = {}
    for th in (0.3, 0.5, 0.7, 0.9):
        res[th] = {"recall_unseen_voices": float((pos >= th).mean()),
                   "false_wakes_per_hour": float((neg >= th).sum() / hours)}
        print(f"threshold {th}: wakes on {res[th]['recall_unseen_voices']:.0%} of unseen voices, "
              f"{res[th]['false_wakes_per_hour']:.2f} false wakes per hour of speech ({hours:.2f} h tested)")
    json.dump(res, open(os.path.join(T, "eval.json"), "w"), indent=1)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name, fn in (("synth", synth), ("features", features), ("train", train), ("eval", evaluate)):
        if stage in (name, "all"):
            fn()
