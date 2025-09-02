"""
API模块

包含所有的API路由和相关处理逻辑
"""

from .routes import api_router, health_router

__all__ = ["api_router", "health_router"]
