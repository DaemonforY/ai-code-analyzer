import ast
import json
import os
from typing import Dict, List, Any, Optional
from pathlib import Path

from app.services.file_processor import FileProcessor
from app.utils.ast_parser import ParserFactory  # 确保这个导入正确
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class CodeAnalyzer:
    def __init__(self):
        self.file_processor = FileProcessor()

    async def analyze_project(self, project_path: str) -> Dict[str, Any]:
        """分析整个项目"""
        try:
            # 1. 扫描文件
            file_info = await self.file_processor.scan_code_files(project_path)

            # 2. 分析项目类型
            project_type = await self._detect_project_type(
                file_info["config_files"],
                project_path
            )

            # 3. 解析代码文件
            code_analysis = {}
            for code_file in file_info["code_files"][:20]:  # 限制文件数量
                file_path = os.path.join(project_path, code_file)
                analysis = await self._analyze_file(file_path)
                if analysis:
                    code_analysis[code_file] = analysis

            # 4. 分析项目结构
            project_structure = await self._analyze_project_structure(
                file_info["code_files"]
            )

            return {
                "project_type": project_type,
                "project_structure": project_structure,
                "file_analysis": code_analysis,
                "total_files": len(file_info["code_files"]),
                "config_files": file_info["config_files"]
            }

        except Exception as e:
            logger.error(f"项目分析失败: {str(e)}")
            raise

    async def _analyze_file(self, file_path: str) -> Optional[Dict[str, Any]]:
        """分析单个代码文件"""
        try:
            content = await self.file_processor.read_file_content(file_path)
            if not content:
                return None

            # 使用ParserFactory解析文件
            return ParserFactory.parse_file(file_path, content)

        except Exception as e:
            logger.warning(f"分析文件 {file_path} 失败: {str(e)}")
            return None

    async def _detect_project_type(self, config_files: List[str], project_path: str) -> Dict[str, Any]:
        """检测项目类型和技术栈"""
        project_info = {
            "language": "unknown",
            "framework": "unknown",
            "build_tool": "unknown",
            "dependencies": []
        }

        for config_file in config_files:
            file_path = os.path.join(project_path, config_file)

            if config_file == "package.json":
                project_info["language"] = "javascript"
                project_info["build_tool"] = "npm"

                # 分析package.json
                try:
                    content = await self.file_processor.read_file_content(file_path)
                    package_data = json.loads(content)

                    dependencies = list(package_data.get("dependencies", {}).keys())
                    dev_dependencies = list(package_data.get("devDependencies", {}).keys())
                    project_info["dependencies"] = dependencies + dev_dependencies

                    # 检测框架
                    if "express" in dependencies:
                        project_info["framework"] = "express"
                    elif "nestjs" in str(dependencies):
                        project_info["framework"] = "nestjs"
                    elif "react" in dependencies:
                        project_info["framework"] = "react"
                    elif "vue" in dependencies:
                        project_info["framework"] = "vue"

                except Exception as e:
                    logger.warning(f"解析package.json失败: {str(e)}")

            elif config_file == "requirements.txt":
                project_info["language"] = "python"
                project_info["build_tool"] = "pip"

                try:
                    content = await self.file_processor.read_file_content(file_path)
                    dependencies = [line.split("==")[0].split(">=")[0].strip()
                                    for line in content.split("\n") if line.strip()]
                    project_info["dependencies"] = dependencies

                    # 检测框架
                    if "fastapi" in dependencies:
                        project_info["framework"] = "fastapi"
                    elif "flask" in dependencies:
                        project_info["framework"] = "flask"
                    elif "django" in dependencies:
                        project_info["framework"] = "django"

                except Exception as e:
                    logger.warning(f"解析requirements.txt失败: {str(e)}")

        return project_info

    async def _analyze_project_structure(self, code_files: List[str]) -> Dict[str, Any]:
        """分析项目结构"""
        structure = {
            "directories": set(),
            "file_types": {},
            "depth": 0
        }

        for file_path in code_files:
            # 统计目录
            dir_path = os.path.dirname(file_path)
            if dir_path:
                structure["directories"].add(dir_path)
                depth = len(dir_path.split(os.sep))
                structure["depth"] = max(structure["depth"], depth)

            # 统计文件类型
            ext = Path(file_path).suffix.lower()
            structure["file_types"][ext] = structure["file_types"].get(ext, 0) + 1

        structure["directories"] = list(structure["directories"])
        return structure
