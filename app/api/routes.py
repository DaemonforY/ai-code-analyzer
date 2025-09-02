from fastapi import APIRouter, File, UploadFile, Form, HTTPException, Depends, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any
import time
import os
from datetime import datetime

from app.services.file_processor import FileProcessor
from app.services.code_analyzer import CodeAnalyzer
from app.services.ai_service import AIService
from app.services.test_generator import TestGenerator
from app.models.schemas import (
    AnalysisReport,
    HealthResponse,
    ErrorResponse,
    AnalysisRequest
)
from app.utils.logger import setup_logger, log_execution_time

logger = setup_logger(__name__)

# 创建路由器
api_router = APIRouter(prefix="/api", tags=["api"])
health_router = APIRouter(tags=["health"])

# 全局服务实例（避免重复创建）
_ai_service_instance = None


def get_ai_service_instance():
    """获取AI服务单例"""
    global _ai_service_instance
    if _ai_service_instance is None:
        _ai_service_instance = AIService()
    return _ai_service_instance


# 依赖注入
async def get_file_processor() -> FileProcessor:
    return FileProcessor()


async def get_code_analyzer() -> CodeAnalyzer:
    return CodeAnalyzer()


async def get_ai_service() -> AIService:
    return get_ai_service_instance()


async def get_test_generator() -> TestGenerator:
    return TestGenerator()


@health_router.get("/health", response_model=HealthResponse)
async def health_check():
    """健康检查接口"""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        version="1.0.0"
    )


@health_router.get("/")
async def root():
    """根路径"""
    return {
        "message": "AI Code Analyzer API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


@api_router.post("/analyze", response_model=AnalysisReport)
@log_execution_time
async def analyze_code(
        problem_description: str = Form(..., min_length=10, max_length=5000),
        code_zip: UploadFile = File(...),
        file_processor: FileProcessor = Depends(get_file_processor),
        code_analyzer: CodeAnalyzer = Depends(get_code_analyzer),
        ai_service: AIService = Depends(get_ai_service),
        test_generator: TestGenerator = Depends(get_test_generator)
):
    """
    分析代码并生成结构化报告

    Args:
        problem_description: 功能需求描述
        code_zip: 包含项目代码的zip文件

    Returns:
        AnalysisReport: 结构化的分析报告
    """
    extracted_path = None

    try:
        # 验证文件类型
        if not code_zip.filename or not code_zip.filename.endswith('.zip'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="只支持zip格式的文件"
            )

        # 验证文件大小 (50MB限制)
        content = await code_zip.read()
        file_size = len(content)

        if file_size > 50 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="文件大小不能超过50MB"
            )

        # 重置文件指针
        await code_zip.seek(0)

        logger.info(f"开始分析代码，问题描述: {problem_description[:100]}...")
        logger.info(f"上传文件: {code_zip.filename}, 大小: {file_size} bytes")

        # 1. 处理上传的zip文件
        logger.info("正在解压文件...")
        extracted_path = await file_processor.process_zip_file(code_zip)

        # 2. 扫描和解析代码文件
        logger.info("正在分析项目结构...")
        code_structure = await code_analyzer.analyze_project(extracted_path)

        # 3. AI分析功能映射
        logger.info("正在进行AI功能分析...")
        feature_analysis = await ai_service.analyze_features(
            problem_description,
            code_structure
        )

        # 4. 生成执行计划
        logger.info("正在生成执行计划...")
        execution_plan = await ai_service.generate_execution_plan(code_structure)

        # 构建基础报告
        report_data = {
            "feature_analysis": feature_analysis,
            "execution_plan_suggestion": execution_plan
        }

        # 5. 尝试生成和执行测试（加分项）
        try:
            logger.info("正在生成测试代码...")
            test_code = await test_generator.generate_tests(
                feature_analysis,
                code_structure
            )

            if test_code:
                logger.info("正在执行测试...")
                test_results = await test_generator.execute_tests(
                    test_code,
                    extracted_path
                )

                if test_results:
                    report_data["functional_verification"] = {
                        "generated_test_code": test_code,
                        "execution_result": test_results
                    }
                    logger.info("测试执行完成")
                else:
                    logger.warning("测试执行失败")
            else:
                logger.info("跳过测试生成")

        except Exception as test_error:
            logger.warning(f"测试生成/执行过程出错: {str(test_error)}")
            # 测试失败不影响主要功能，继续返回基础报告

        logger.info("代码分析完成")
        return AnalysisReport(**report_data)

    except HTTPException:
        # 重新抛出HTTP异常
        raise
    except Exception as e:
        logger.error(f"分析过程中出现未预期错误: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"分析失败: {str(e)}"
        )

    finally:
        # 清理临时文件
        if extracted_path:
            try:
                await file_processor.cleanup(extracted_path)
            except Exception as cleanup_error:
                logger.warning(f"清理临时文件失败: {str(cleanup_error)}")


@api_router.get("/status")
async def get_status():
    """获取服务状态信息"""
    try:
        # 使用单例避免重复创建
        ai_service = get_ai_service_instance()
        ai_status = await ai_service.check_health()

        return {
            "service": "AI Code Analyzer",
            "status": "running",
            "timestamp": datetime.now().isoformat(),
            "ai_provider": ai_service.provider_name,
            "ai_model": ai_service.model,
            "components": {
                "ai_service": ai_status,
                "file_processor": "healthy",
                "code_analyzer": "healthy",
                "test_generator": "healthy"
            }
        }
    except Exception as e:
        logger.error(f"状态检查失败: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "service": "AI Code Analyzer",
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
        )


@api_router.get("/supported-languages")
async def get_supported_languages():
    """获取支持的编程语言列表"""
    return {
        "supported_languages": [
            {
                "language": "python",
                "extensions": [".py"],
                "features": ["ast_parsing", "function_extraction", "class_analysis", "test_generation"]
            },
            {
                "language": "javascript",
                "extensions": [".js", ".jsx"],
                "features": ["basic_parsing", "function_extraction", "test_generation"]
            },
            {
                "language": "typescript",
                "extensions": [".ts", ".tsx"],
                "features": ["basic_parsing", "function_extraction", "test_generation"]
            },
            {
                "language": "java",
                "extensions": [".java"],
                "features": ["basic_parsing", "function_extraction"]
            },
            {
                "language": "other",
                "extensions": [".cpp", ".c", ".cs", ".php", ".rb", ".go", ".rs"],
                "features": ["basic_analysis"]
            }
        ],
        "frameworks": [
            "fastapi", "flask", "django", "express", "nestjs", "react", "vue", "spring"
        ]
    }


@api_router.get("/supported-models")
async def get_supported_models():
    """获取支持的AI模型列表"""
    current_provider = os.getenv("AI_PROVIDER", "deepseek")

    # 根据当前提供商获取模型名称
    model_env_key = f"{current_provider.upper()}_MODEL"
    default_models = {
        "deepseek": "deepseek-chat",
        "openai": "gpt-3.5-turbo",
        "qwen": "qwen-turbo"
    }

    current_model = os.getenv(model_env_key, default_models.get(current_provider, "unknown"))

    return {
        "providers": {
            "openai": {
                "models": ["gpt-3.5-turbo", "gpt-4", "gpt-4-turbo-preview"],
                "description": "OpenAI GPT模型",
                "website": "https://openai.com"
            },
            "deepseek": {
                "models": ["deepseek-chat", "deepseek-coder"],
                "description": "DeepSeek AI模型，专注于代码和推理",
                "website": "https://platform.deepseek.com"
            },
            "qwen": {
                "models": [
                    "qwen-turbo", "qwen-plus", "qwen-max",
                    "qwen-max-1201", "qwen-max-longcontext"
                ],
                "description": "阿里巴巴通义千问模型",
                "website": "https://dashscope.aliyun.com"
            }
        },
        "current_provider": current_provider,
        "current_model": current_model
    }

# 注意：异常处理器应该在主应用文件中定义，不在路由文件中
# 这些函数应该移到 main.py 中
