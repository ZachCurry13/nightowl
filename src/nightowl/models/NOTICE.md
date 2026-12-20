# yamnet.fp16.onnx

YAMNet, a sound classifier by Manoj Plakal and Dan Ellis (Google), trained on AudioSet. This is the ONNX conversion with float16 weights
published at huggingface.co/audiojs/yamnet. Licensed under the Apache License 2.0 (Copyright 2022 Google LLC).

- Size: 7,495,175 bytes
- SHA-256: `0a1f3b050ebfdfa651e78fb12714c3c1fe750ceebd58529818a1ddddec515688` (a test checks it, so the file cannot change unnoticed)
- Input: `patches`, shape [n, 96, 64], log-mel patches of 16 kHz mono sound. Output: `scores`, [n, 521], one sigmoid per AudioSet class.
- Classes used by NightOwl: 19 "Crying, sobbing" and 20 "Baby cry, infant cry".

The scores are not calibrated probabilities. The model runs only on this computer; sound is never sent anywhere.
