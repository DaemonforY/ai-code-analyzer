from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional, Union
from enum import Enum


class LanguageType(str, Enum):
    """支持的编程语言类型"""
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JAVA = "java"
    CPP = "cpp"
    CSHARP = "csharp"
    PHP = "php"
    RUBY = "ruby"
    GO = "go"
    RUST = "rust"
    KOTLIN = "kotlin"
    SWIFT = "swift"
    SCALA = "scala"
    UNKNOWN = "unknown"


class FrameworkType(str, Enum):
    """支持的框架类型"""
    FASTAPI = "fastapi"
    FLASK = "flask"
    DJANGO = "django"
    EXPRESS = "express"
    NESTJS = "nestjs"
    REACT = "react"
    VUE = "vue"
    ANGULAR = "angular"
    SPRING = "spring"
    UNKNOWN = "unknown"


class FunctionInfo(BaseModel):
    """函数信息模型"""
    name: str = Field(..., description="函数名称")
    line_start: int = Field(..., description="开始行号")
    line_end: int = Field(default=None, description="结束行号")
    col_offset: int = Field(default=0, description="列偏移")
    args: List[str] = Field(default=[], description="参数列表")
    defaults: int = Field(default=0, description="默认参数数量")
    vararg: Optional[str] = Field(default=None, description="可变参数")
    kwarg: Optional[str] = Field(default=None, description="关键字参数")
    decorators: List[str] = Field(default=[], description="装饰器列表")
    is_async: bool = Field(default=False, description="是否为异步函数")
    returns: Optional[str] = Field(default=None, description="返回类型注解")
    docstring: Optional[str] = Field(default=None, description="文档字符串")
    complexity: int = Field(default=1, description="复杂度")


class ClassInfo(BaseModel):
    """类信息模型"""
    name: str = Field(..., description="类名称")
    line_start: int = Field(..., description="开始行号")
    line_end: int = Field(default=None, description="结束行号")
    bases: List[str] = Field(default=[], description="基类列表")
    methods: List[Dict[str, Any]] = Field(default=[], description="方法列表")
    attributes: List[Dict[str, Any]] = Field(default=[], description="属性列表")
    decorators: List[str] = Field(default=[], description="装饰器列表")
    docstring: Optional[str] = Field(default=None, description="文档字符串")
    is_abstract: bool = Field(default=False, description="是否为抽象类")


class ImportInfo(BaseModel):
    """导入信息模型"""
    type: str = Field(..., description="导入类型")
    module: str = Field(..., description="模块名")
    name: Optional[str] = Field(default=None, description="导入名称")
    alias: Optional[str] = Field(default=None, description="别名")
    line: int = Field(..., description="行号")
    level: int = Field(default=0, description="相对导入级别")


class ProjectType(BaseModel):
    """项目类型信息"""
    language: LanguageType = Field(..., description="主要编程语言")
    framework: FrameworkType = Field(..., description="使用的框架")
    build_tool: str = Field(..., description="构建工具")
    dependencies: List[str] = Field(default=[], description="依赖列表")


class FileAnalysis(BaseModel):
    """文件分析结果"""
    file_path: str = Field(..., description="文件路径")
    language: LanguageType = Field(..., description="编程语言")
    functions: List[FunctionInfo] = Field(default=[], description="函数列表")
    classes: List[ClassInfo] = Field(default=[], description="类列表")
    imports: List[ImportInfo] = Field(default=[], description="导入列表")
    variables: List[Dict[str, Any]] = Field(default=[], description="变量列表")
    calls: List[Dict[str, Any]] = Field(default=[], description="函数调用列表")
    decorators: List[str] = Field(default=[], description="装饰器列表")
    docstrings: List[Dict[str, Any]] = Field(default=[], description="文档字符串列表")
    complexity: int = Field(default=1, description="代码复杂度")
    lines_of_code: int = Field(default=0, description="代码行数")
    error: Optional[str] = Field(default=None, description="解析错误信息")


class ProjectStructure(BaseModel):
    """项目结构信息"""
    directories: List[str] = Field(default=[], description="目录列表")
    file_types: Dict[str, int] = Field(default={}, description="文件类型统计")
    depth: int = Field(default=0, description="目录深度")


class CodeStructure(BaseModel):
    """代码结构分析结果"""
    project_type: ProjectType = Field(..., description="项目类型")
    project_structure: ProjectStructure = Field(..., description="项目结构")
    file_analysis: Dict[str, FileAnalysis] = Field(default={}, description="文件分析结果")
    total_files: int = Field(..., description="总文件数")
    config_files: List[str] = Field(default=[], description="配置文件列表")


class ImplementationLocation(BaseModel):
    """功能实现位置"""
    file: str = Field(..., description="文件路径")
    function: str = Field(..., description="函数名")
    lines: str = Field(..., description="行号范围")

    @validator('lines')
    def validate_lines(cls, v):
        """验证行号格式"""
        if not v or v == "待确定":
            return v

        # 支持格式: "13", "13-16", "13,15,17"
        import re
        if re.match(r'^\d+(-\d+)?(,\d+(-\d+)?)*$', v):
            return v

        return "1"  # 默认值


class FeatureAnalysis(BaseModel):
    """功能分析结果"""
    feature_description: str = Field(..., description="功能描述")
    implementation_location: List[ImplementationLocation] = Field(..., description="实现位置列表")


class TestResult(BaseModel):
    """测试执行结果"""
    tests_passed: bool = Field(..., description="测试是否通过")
    log: str = Field(..., description="测试日志")
    return_code: Optional[int] = Field(default=None, description="返回码")


class FunctionalVerification(BaseModel):
    """功能验证结果"""
    generated_test_code: str = Field(..., description="生成的测试代码")
    execution_result: TestResult = Field(..., description="执行结果")


class AnalysisReport(BaseModel):
    """分析报告"""
    feature_analysis: List[FeatureAnalysis] = Field(..., description="功能分析结果")
    execution_plan_suggestion: str = Field(..., description="执行计划建议")
    functional_verification: Optional[FunctionalVerification] = Field(default=None, description="功能验证结果")


class AnalysisRequest(BaseModel):
    """分析请求模型"""
    problem_description: str = Field(..., min_length=10, max_length=5000, description="问题描述")

    @validator('problem_description')
    def validate_description(cls, v):
        """验证问题描述"""
        if not v.strip():
            raise ValueError('问题描述不能为空')
        return v.strip()


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str = Field(default="healthy", description="服务状态")
    timestamp: str = Field(..., description="时间戳")
    version: str = Field(default="1.0.0", description="版本号")


class ErrorResponse(BaseModel):
    """错误响应"""
    error: str = Field(..., description="错误信息")
    detail: Optional[str] = Field(default=None, description="错误详情")
    timestamp: str = Field(..., description="时间戳")
    path: Optional[str] = Field(default=None, description="请求路径")
