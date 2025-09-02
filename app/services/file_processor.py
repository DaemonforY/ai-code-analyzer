import zipfile
import os
import tempfile
import shutil
from pathlib import Path
from typing import List, Dict
import aiofiles
from fastapi import UploadFile

from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class FileProcessor:
    def __init__(self):
        self.supported_extensions = {
            '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.cpp', '.c',
            '.cs', '.php', '.rb', '.go', '.rs', '.kt', '.swift', '.scala'
        }
        self.config_files = {
            'package.json', 'requirements.txt', 'pom.xml', 'build.gradle',
            'Cargo.toml', 'composer.json', 'Gemfile', 'go.mod'
        }

    async def process_zip_file(self, zip_file: UploadFile) -> str:
        """处理上传的zip文件并解压"""
        try:
            # 创建临时目录
            temp_dir = tempfile.mkdtemp(prefix="code_analysis_")

            # 保存上传的文件
            zip_path = os.path.join(temp_dir, "code.zip")
            async with aiofiles.open(zip_path, 'wb') as f:
                content = await zip_file.read()
                await f.write(content)

            # 解压文件
            extract_path = os.path.join(temp_dir, "extracted")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_path)

            logger.info(f"文件解压完成: {extract_path}")
            return extract_path

        except Exception as e:
            logger.error(f"处理zip文件时出错: {str(e)}")
            raise

    async def scan_code_files(self, project_path: str) -> Dict[str, List[str]]:
        """扫描项目中的代码文件"""
        code_files = []
        config_files = []

        for root, dirs, files in os.walk(project_path):
            # 跳过常见的忽略目录
            dirs[:] = [d for d in dirs if d not in {
                'node_modules', '__pycache__', '.git', '.vscode',
                'build', 'dist', 'target', '.idea'
            }]

            for file in files:
                file_path = os.path.join(root, file)
                relative_path = os.path.relpath(file_path, project_path)

                # 检查是否为代码文件
                if Path(file).suffix.lower() in self.supported_extensions:
                    code_files.append(relative_path)

                # 检查是否为配置文件
                elif file in self.config_files:
                    config_files.append(relative_path)

        return {
            "code_files": code_files,
            "config_files": config_files,
            "project_path": project_path
        }

    async def read_file_content(self, file_path: str) -> str:
        """读取文件内容"""
        try:
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                return await f.read()
        except UnicodeDecodeError:
            # 尝试其他编码
            try:
                async with aiofiles.open(file_path, 'r', encoding='latin-1') as f:
                    return await f.read()
            except Exception as e:
                logger.warning(f"无法读取文件 {file_path}: {str(e)}")
                return ""

    async def cleanup(self, temp_path: str):
        """清理临时文件"""
        try:
            if os.path.exists(temp_path):
                shutil.rmtree(os.path.dirname(temp_path))
                logger.info(f"临时文件清理完成: {temp_path}")
        except Exception as e:
            logger.warning(f"清理临时文件时出错: {str(e)}")
