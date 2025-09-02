#!/usr/bin/env python3
"""检查Python版本兼容性"""

import sys
import subprocess
from pathlib import Path


def check_python_version():
    """检查Python版本"""
    version = sys.version_info

    print(f"当前Python版本: {version.major}.{version.minor}.{version.micro}")

    if version < (3, 9):
        print("❌ 错误: 需要Python 3.9或更高版本")
        print("推荐使用Python 3.11")
        return False
    elif version < (3, 11):
        print("⚠️  警告: 建议使用Python 3.11或更高版本以获得最佳性能")
    else:
        print("✅ Python版本符合要求")

    return True


def check_dependencies():
    """检查依赖包"""
    required_packages = [
        "fastapi", "uvicorn", "pydantic", "openai", "aiofiles"
    ]

    missing_packages = []

    for package in required_packages:
        try:
            __import__(package)
            print(f"✅ {package} 已安装")
        except ImportError:
            missing_packages.append(package)
            print(f"❌ {package} 未安装")

    if missing_packages:
        print(f"\n请安装缺失的包: pip install {' '.join(missing_packages)}")
        return False

    return True


if __name__ == "__main__":
    print("AI Code Analyzer - 环境检查")
    print("=" * 40)

    version_ok = check_python_version()
    print()
    deps_ok = check_dependencies()

    if version_ok and deps_ok:
        print("\n🎉 环境检查通过，可以启动应用！")
        sys.exit(0)
    else:
        print("\n💥 环境检查失败，请修复上述问题")
        sys.exit(1)
