#!/usr/bin/env python3
"""
AI Code Analyzer 启动脚本
"""

import sys
import os
import subprocess
from pathlib import Path


def check_python_version():
    """检查Python版本"""
    if sys.version_info < (3, 9):
        print("❌ 错误: 需要Python 3.9或更高版本")
        print(f"当前版本: {sys.version}")
        return False

    print(f"✅ Python版本: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
    return True


def install_dependencies():
    """安装依赖"""
    print("📦 正在安装依赖...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("✅ 依赖安装完成")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ 依赖安装失败: {e}")
        return False


def setup_environment():
    """设置环境"""
    env_file = Path(".env")
    env_example = Path(".env.example")

    if not env_file.exists() and env_example.exists():
        print("📝 创建环境配置文件...")
        env_file.write_text(env_example.read_text())
        print("✅ 请编辑 .env 文件设置必要的环境变量（如OPENAI_API_KEY）")

    # 创建必要的目录
    for directory in ["uploads", "logs", "temp"]:
        Path(directory).mkdir(exist_ok=True)

    return True


def main():
    """主函数"""
    print("🚀 AI Code Analyzer 启动检查")
    print("=" * 50)

    # 检查Python版本
    if not check_python_version():
        sys.exit(1)

    # 设置环境
    if not setup_environment():
        sys.exit(1)

    # 检查是否需要安装依赖
    if "--install" in sys.argv:
        if not install_dependencies():
            sys.exit(1)

    # 启动应用
    print("🎯 启动AI Code Analyzer...")
    try:
        from app.main import app
        import uvicorn

        host = os.getenv("HOST", "0.0.0.0")
        port = int(os.getenv("PORT", 3000))

        print(f"🌐 服务地址: http://{host}:{port}")
        print(f"📚 API文档: http://{host}:{port}/docs")
        print("按 Ctrl+C 停止服务")

        uvicorn.run(
            app,
            host=host,
            port=port,
            reload="--reload" in sys.argv,
            log_level="info"
        )

    except KeyboardInterrupt:
        print("\n👋 服务已停止")
    except Exception as e:
        print(f"❌ 启动失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
