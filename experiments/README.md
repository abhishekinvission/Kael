# Experiments

Test scripts kept for reference. The app doesn't use them, and they need their own Python environments and model downloads.

- `tts-eval/`: comparison of Hindi voices (Chatterbox, Indic Parler, IndicF5, DhVaani). DhVaani won. The scripts expect
  the model folders and an `out/` folder next to them.
- `lora/`: a small fine-tuning speed test of Qwen3 with MLX. The 104 example chats are made up. With so few, the model only
  repeated them.
- `tts-eval/samples/`: the voice samples made in these tests. All are computer voices, nobody was recorded. Some come from models
  with non-commercial licences or training data (such as the Hindi Piper voices), so don't use the samples in a product.
- `wakeword-training/`: logs of the three "Hello Kael" training rounds. The scripts are in `scripts/train_wakeword*.py`.
