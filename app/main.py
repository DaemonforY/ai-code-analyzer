from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
import os
import sys
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils.logger import setup_logger
from app.models.schemas import ErrorResponse
from datetime import datetime

# 加载环境变量
load_dotenv()

logger = setup_logger(__name__)

# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
STATIC_DIR = PROJECT_ROOT / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("🚀 AI Code Analyzer 正在启动...")

    # 检查AI服务配置
    ai_provider = os.getenv("AI_PROVIDER", "deepseek").lower()
    required_env_vars = []

    if ai_provider == "deepseek":
        required_env_vars = ["DEEPSEEK_API_KEY"]
    elif ai_provider == "openai":
        required_env_vars = ["OPENAI_API_KEY"]
    elif ai_provider == "qwen":
        required_env_vars = ["QWEN_API_KEY"]

    missing_vars = [var for var in required_env_vars if not os.getenv(var)]

    if missing_vars:
        logger.warning(f"缺少环境变量: {missing_vars}")
        logger.warning("AI功能可能无法正常工作，将使用备用分析方法")
    else:
        logger.info(f"✅ AI服务配置完成 - 提供商: {ai_provider}")

    # 创建必要的目录
    directories = [
        PROJECT_ROOT / "uploads",
        PROJECT_ROOT / "logs",
        PROJECT_ROOT / "temp",
        STATIC_DIR
    ]

    for directory in directories:
        directory.mkdir(exist_ok=True)

    # 检查关键文件
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        logger.info(f"✅ 找到Web界面文件: {index_file} ({index_file.stat().st_size} bytes)")
    else:
        logger.warning(f"❌ 未找到Web界面文件: {index_file}")

    logger.info("✅ AI Code Analyzer 启动完成")
    yield
    logger.info("🛑 AI Code Analyzer 正在关闭...")


# 创建FastAPI应用
app = FastAPI(
    title="AI Code Analyzer",
    description="AI Agent for analyzing code and generating structured reports.",
    version="1.0.0",
    lifespan=lifespan
)

# 添加中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["*"]
)


# 请求日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录请求日志"""
    start_time = datetime.now()
    client_ip = request.client.host if request.client else "unknown"
    logger.info(f"📨 {request.method} {request.url.path} - {client_ip}")

    try:
        response = await call_next(request)
    except Exception as e:
        process_time = (datetime.now() - start_time).total_seconds()
        logger.error(f"❌ {request.method} {request.url.path} - ERROR - {process_time:.3f}s - {str(e)}")
        raise

    process_time = (datetime.now() - start_time).total_seconds()
    status_emoji = "✅" if response.status_code < 400 else "❌"
    logger.info(f"{status_emoji} {request.method} {request.url.path} - {response.status_code} - {process_time:.3f}s")

    response.headers["X-Process-Time"] = str(process_time)
    response.headers["X-AI-Provider"] = os.getenv("AI_PROVIDER", "deepseek")

    return response


# 🔥 重要：先定义根路径路由，再注册其他路由
@app.get("/", include_in_schema=False)
async def serve_web_interface():
    """提供Web界面"""
    index_file = STATIC_DIR / "index.html"

    logger.info(f"🌐 根路径请求 - 查找文件: {index_file}")

    if index_file.exists() and index_file.is_file():
        logger.info("✅ 返回Web界面")
        return FileResponse(
            str(index_file),
            media_type="text/html",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
    else:
        logger.error(f"❌ Web界面文件不存在: {index_file}")
        return JSONResponse(
            status_code=404,
            content={
                "error": "Web界面未配置",
                "message": "请确保 static/index.html 文件存在",
                "debug": {
                    "file_path": str(index_file),
                    "file_exists": index_file.exists(),
                    "is_file": index_file.is_file() if index_file.exists() else False
                }
            }
        )


# 调试路由
@app.get("/debug-info", include_in_schema=False)
async def debug_info():
    """调试信息"""
    index_file = STATIC_DIR / "index.html"

    return {
        "paths": {
            "project_root": str(PROJECT_ROOT),
            "static_dir": str(STATIC_DIR),
            "index_file": str(index_file),
            "current_dir": str(Path.cwd())
        },
        "file_status": {
            "static_dir_exists": STATIC_DIR.exists(),
            "index_file_exists": index_file.exists(),
            "index_file_is_file": index_file.is_file() if index_file.exists() else False,
            "index_file_size": index_file.stat().st_size if index_file.exists() else 0
        },
        "static_contents": [p.name for p in STATIC_DIR.iterdir()] if STATIC_DIR.exists() else []
    }


# 现在注册其他路由
from app.api.routes import api_router, health_router

# 健康检查路由
app.include_router(health_router)

# API路由
app.include_router(api_router)

# 挂载静态文件服务
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    logger.info(f"✅ 静态文件服务: {STATIC_DIR}")


# 全局异常处理器
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """HTTP异常处理器"""
    logger.warning(f"HTTP异常: {exc.status_code} - {exc.detail} - {request.url.path}")

    try:
        error_content = ErrorResponse(
            error=exc.detail,
            timestamp=datetime.now().isoformat(),
            path=str(request.url.path)
        ).model_dump()
    except AttributeError:
        error_content = ErrorResponse(
            error=exc.detail,
            timestamp=datetime.now().isoformat(),
            path=str(request.url.path)
        ).dict()

    return JSONResponse(
        status_code=exc.status_code,
        content=error_content
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理器"""
    logger.error(f"全局异常捕获: {str(exc)}", exc_info=True)

    debug_mode = os.getenv("DEBUG", "false").lower() == "true"
    detail = str(exc) if debug_mode else "请联系管理员"

    try:
        error_content = ErrorResponse(
            error="服务器内部错误",
            detail=detail,
            timestamp=datetime.now().isoformat(),
            path=str(request.url.path)
        ).model_dump()
    except AttributeError:
        error_content = ErrorResponse(
            error="服务器内部错误",
            detail=detail,
            timestamp=datetime.now().isoformat(),
            path=str(request.url.path)
        ).dict()

    return JSONResponse(
        status_code=500,
        content=error_content
    )


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 3000))
    debug = os.getenv("DEBUG", "false").lower() == "true"

    logger.info(f"🚀 启动服务器: http://{host}:{port}")
    logger.info(f"📁 项目根目录: {PROJECT_ROOT}")
    logger.info(f"🌐 Web界面: http://{host}:{port}/")
    logger.info(f"📚 API文档: http://{host}:{port}/docs")

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=debug,
        log_level="info" if not debug else "debug",
        access_log=True
    )
