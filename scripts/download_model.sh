#!/bin/bash
# scripts/download_model.sh
# 使用 curl 直接下載 Qwen2.5-Coder-7B-Instruct GGUF 模型

MODEL_DIR="./models"
# HuggingFace 的直接下載連結 (resolve 模式繞過 LFS 指標)
URL="https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF/resolve/main/qwen2.5-coder-7b-instruct-q4_k_m.gguf"
MODEL_FILE="qwen2.5-coder-7b-instruct.Q4_K_M.gguf"

mkdir -p "$MODEL_DIR"

if [ -f "$MODEL_DIR/$MODEL_FILE" ] && [ $(stat -f%z "$MODEL_DIR/$MODEL_FILE") -gt 100000000 ]; then
    echo "✅ 模型已存在且完整: $MODEL_DIR/$MODEL_FILE"
else
    echo "⬇️ 正在下載模型 (約 4.5 GB)..."
    curl -L "$URL" -o "$MODEL_DIR/$MODEL_FILE"
    
    if [ $? -eq 0 ]; then
        echo "✅ 下載完成: $MODEL_DIR/$MODEL_FILE"
    else
        echo "❌ 下載失敗，請檢查網路連線。"
        exit 1
    fi
fi
