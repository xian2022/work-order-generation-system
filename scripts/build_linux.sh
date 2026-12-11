#!/usr/bin/env bash
# Linux 打包：前端 dist + PyInstaller 单文件二进制
set -e
cd "$(dirname "$0")/.."

echo "[1/3] 构建前端..."
(cd frontend && npm install && npm run build)

echo "[2/3] 安装后端依赖与 PyInstaller..."
cd backend
python3 -m pip install -r requirements.txt pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple

echo "[3/3] PyInstaller 打包..."
python3 -m PyInstaller --clean --noconfirm jiagongdan.spec --distpath ../output/linux --workpath ../output/build
cd ..
chmod +x output/linux/加工单生成系统 2>/dev/null || true
echo "完成: output/linux/加工单生成系统"
