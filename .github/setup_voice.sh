#!/usr/bin/env bash
# The cloning model in its own environment, away from the pipeline's packages. Does nothing while the voice is switched off.
set -euo pipefail
mode="${NIS_MY_VOICE:-$(sed -n 's/^mode: *"\{0,1\}\([a-z]*\).*/\1/p' config/my_voice.yaml)}"
if [ "$mode" = off ] && [ "${1:-}" != always ]; then echo "My voice is switched off"; exit 0; fi
env="$HOME/voice-env"
python3 -m venv "$env"
"$env/bin/pip" install -q torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cpu
"$env/bin/pip" install -q "numpy>=1.26,<2" "setuptools<81" librosa==0.11.0 s3tokenizer==0.3.0 transformers==5.2.0 diffusers==0.29.0 resemble-perth==1.0.1 \
  conformer==0.3.2 safetensors==0.5.3 spacy-pkuseg pykakasi==2.3.0 pyloudnorm omegaconf einops huggingface_hub soundfile num2words \
  audioseal==0.2.2 faster-whisper==1.2.1
"$env/bin/pip" install -q --no-deps "git+https://github.com/resemble-ai/chatterbox@cc812d31d4a9b05452a1b906b086f5417a4cbd4a"
echo "The cloning model is installed"
