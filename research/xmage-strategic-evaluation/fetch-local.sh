#!/usr/bin/env bash
# Only public weights and release files. Pinned with the Hugging Face LFS and
# GitHub release asset SHA-256 values. No tokens, cookies or workspace inputs.
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)/private/runtime"
mkdir -p "$dir"
cd "$dir"
download_checked() {
  local hash="$1" url="$2" file="${2##*/}"
  if [[ ! -f "$file" ]]; then
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 30 -o "$file.partial" "$url"
    printf '%s  %s\n' "$hash" "$file.partial" | sha256sum --check
    mv "$file.partial" "$file"
  fi
  printf '%s  %s\n' "$hash" "$file" | sha256sum --check
}
download_checked 88c00229914083cd112853aab84ed51b87bdf6b9ce42f532d8c85c7c63b1730a https://huggingface.co/unsloth/Phi-4-mini-instruct-GGUF/resolve/78eb92a46fc37e6b524df991ed9aca9bc6aa7b80/Phi-4-mini-instruct-Q4_K_M.gguf
if [[ "${1:-}" == --phi-only ]]; then exit 0; fi
release=https://github.com/ggml-org/llama.cpp/releases/download/b13793
download_checked 6dc99c44ee5772f19ae2b2e52c43df744245bae2df4787f0f38089f4835f53e0 "$release/llama-b13793-bin-ubuntu-cuda-12.8-x64.tar.gz"
download_checked 0f477e3b3da71b157ec5946d3652ac9701f1fe2dd4bde301ed4a96bef1550f6d "$release/cudart-llama-b13793-bin-ubuntu-cuda-12.8-x64.tar.gz"
download_checked b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897 https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/d7f544eead698dbd1f15126ef60b45a1e1933222/Qwen3-1.7B-Q4_K_M.gguf
download_checked 3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597 https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
for name in llama-b13793 cudart-llama-b13793; do
  tar --no-same-owner -xzf "$name-bin-ubuntu-cuda-12.8-x64.tar.gz"
done
