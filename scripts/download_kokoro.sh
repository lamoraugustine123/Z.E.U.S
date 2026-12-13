#!/bin/bash
set -e

MODEL_DIR="$HOME/.local/share/zeus/models/kokoro"
mkdir -p "$MODEL_DIR"

curl -L -o "$MODEL_DIR/kokoro-v1.0.onnx" \
  "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"

curl -L -o "$MODEL_DIR/voices-v1.0.bin" \
  "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

echo "Kokoro models downloaded to $MODEL_DIR"
