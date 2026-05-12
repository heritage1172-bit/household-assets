#!/bin/bash
# 本地测试环境启动脚本
# 局域网内可通过 http://<本机IP>:8000 访问

cd "$(dirname "$0")"

# 检查 venv 是否存在（venv 在 backend 目录下）
VENV_PATH="./backend/venv/bin/python"
if [ ! -f "$VENV_PATH" ]; then
    echo "错误: 未找到 Python 虚拟环境"
    echo "请先在 backend 目录创建 venv 并安装依赖:"
    echo "  cd backend && python3.11 -m venv venv && ./venv/bin/pip install ..."
    exit 1
fi

echo "=========================================="
echo "  Household Assets 本地测试环境"
echo "=========================================="
echo ""

# 检测 .env 文件
if [ ! -f ".env" ]; then
    echo "错误: 未找到 .env 文件"
    echo "请先复制 .env.example 为 .env 并填写数据库配置"
    echo ""
    echo "  cp .env.example .env"
    echo "  # 编辑 .env 文件填入数据库信息"
    echo ""
    exit 1
fi

# 获取本机 IP
IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$IP" ]; then
    IP="127.0.0.1"
fi

echo "本机 IP: $IP"
echo "启动服务中..."
echo ""
echo "访问地址:"
echo "  本机:     http://127.0.0.1:8000"
echo "  局域网:   http://$IP:8000"
echo ""
echo "按 Ctrl+C 停止服务"
echo "=========================================="
echo ""

# 从 .env 加载环境变量并启动
cd backend
set -a
source ../.env
set +a

exec "./venv/bin/python" main.py
