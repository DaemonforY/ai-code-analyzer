import json
import os
from typing import Dict, List, Any, Optional
import asyncio
import httpx
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class BaseAIProvider:
    """AI提供商基类"""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self.timeout = 60
        self.max_retries = 3

    async def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """聊天完成接口，子类需要实现"""
        raise NotImplementedError

    async def check_health(self) -> str:
        """健康检查"""
        try:
            test_messages = [{"role": "user", "content": "Hello"}]
            await self.chat_completion(test_messages, max_tokens=5)
            return "healthy"
        except Exception as e:
            return f"unhealthy - {str(e)}"


class DeepSeekProvider(BaseAIProvider):
    """DeepSeek提供商"""

    def __init__(self, api_key: str, model: str = "deepseek-chat"):
        super().__init__(api_key, model)
        self.base_url = "https://api.deepseek.com"

        # 尝试使用OpenAI兼容库
        try:
            import openai
            self.client = openai.OpenAI(
                api_key=api_key,
                base_url=self.base_url
            )
            self.use_openai_lib = True
        except ImportError:
            self.use_openai_lib = False
            logger.warning("OpenAI库未安装，使用HTTP客户端")

    async def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        if self.use_openai_lib:
            return await self._openai_compatible_request(messages, **kwargs)
        else:
            return await self._http_request(messages, **kwargs)

    async def _openai_compatible_request(self, messages: List[Dict[str, str]], **kwargs) -> str:
        for attempt in range(self.max_retries):
            try:
                response = await asyncio.to_thread(
                    self.client.chat.completions.create,
                    model=self.model,
                    messages=messages,
                    temperature=kwargs.get('temperature', 0.1),
                    max_tokens=kwargs.get('max_tokens', 3000),
                    timeout=self.timeout
                )
                return response.choices[0].message.content
            except Exception as e:
                logger.warning(f"DeepSeek请求失败 (尝试 {attempt + 1}/{self.max_retries}): {str(e)}")
                if attempt == self.max_retries - 1:
                    raise
                await asyncio.sleep(2 ** attempt)

    async def _http_request(self, messages: List[Dict[str, str]], **kwargs) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        data = {
            "model": self.model,
            "messages": messages,
            "temperature": kwargs.get('temperature', 0.1),
            "max_tokens": kwargs.get('max_tokens', 3000),
            "stream": False
        }

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers,
                        json=data
                    )
                    response.raise_for_status()
                    result = response.json()
                    return result['choices'][0]['message']['content']
            except Exception as e:
                logger.warning(f"DeepSeek HTTP请求失败 (尝试 {attempt + 1}/{self.max_retries}): {str(e)}")
                if attempt == self.max_retries - 1:
                    raise
                await asyncio.sleep(2 ** attempt)


class AIService:
    """AI服务主类"""

    def __init__(self):
        self.provider_name = os.getenv("AI_PROVIDER", "deepseek").lower()
        self.provider = self._create_provider()

        if self.provider:
            logger.info(f"AI服务初始化完成 - 提供商: {self.provider_name}, 模型: {self.provider.model}")
        else:
            logger.warning("AI服务初始化失败，将使用备用分析方法")

    def _create_provider(self) -> Optional[BaseAIProvider]:
        """创建AI提供商实例"""
        try:
            if self.provider_name == "deepseek":
                api_key = os.getenv("DEEPSEEK_API_KEY")
                model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
                if not api_key:
                    logger.warning("未设置DEEPSEEK_API_KEY环境变量")
                    return None
                return DeepSeekProvider(api_key, model)
            else:
                logger.error(f"不支持的AI提供商: {self.provider_name}")
                return None

        except Exception as e:
            logger.error(f"创建AI提供商失败: {str(e)}")
            return None

    @property
    def model(self) -> str:
        """获取当前模型名称"""
        return self.provider.model if self.provider else "unknown"

    async def check_health(self) -> str:
        """检查AI服务健康状态"""
        if not self.provider:
            return f"unhealthy - {self.provider_name} provider not initialized"

        try:
            status = await self.provider.check_health()
            return f"{status} - {self.provider_name}"
        except Exception as e:
            logger.error(f"AI服务健康检查失败: {str(e)}")
            return f"unhealthy - {str(e)}"

    async def analyze_features(self, problem_description: str, code_structure: Dict[str, Any]) -> List[Dict[str, Any]]:
        """使用AI分析功能实现位置"""
        if not self.provider:
            logger.warning(f"AI提供商未初始化，使用备用分析方法")
            return self._fallback_analysis(problem_description, code_structure)

        try:
            prompt = self._build_analysis_prompt(problem_description, code_structure)

            # 构建系统消息
            system_message = """你是一个专业的代码分析师。请仔细分析代码结构和功能需求，准确识别实现每个功能的关键代码位置。

要求：
1. 输出必须是有效的JSON格式
2. 仔细匹配功能需求和代码实现
3. 提供准确的文件路径和函数名
4. 估算合理的行号范围
5. 按功能重要性排序

请严格按照要求的JSON格式输出，不要包含任何其他文本。"""

            messages = [
                {"role": "system", "content": system_message},
                {"role": "user", "content": prompt}
            ]

            response_text = await self.provider.chat_completion(
                messages,
                temperature=0.1,
                max_tokens=3000
            )

            # 尝试解析JSON响应
            try:
                parsed_result = json.loads(response_text)
                feature_analysis = parsed_result.get("feature_analysis", [])
                return self._validate_feature_analysis(feature_analysis)

            except json.JSONDecodeError as e:
                logger.warning(f"JSON解析失败: {str(e)}")
                return self._parse_text_response(response_text, problem_description)

        except Exception as e:
            logger.error(f"AI分析失败: {str(e)}")
            return self._fallback_analysis(problem_description, code_structure)

    def _build_analysis_prompt(self, problem_description: str, code_structure: Dict[str, Any]) -> str:
        """构建分析提示词"""
        project_type = code_structure.get('project_type', {})
        language = project_type.get('language', 'unknown')
        framework = project_type.get('framework', 'unknown')
        total_files = code_structure.get('total_files', 0)

        prompt = f"""请分析以下代码项目，识别实现指定功能的关键代码位置。

## 功能需求
{problem_description}

## 项目信息
- 编程语言: {language}
- 使用框架: {framework}  
- 总文件数: {total_files}
- 主要依赖: {', '.join(project_type.get('dependencies', [])[:10])}

## 代码文件分析
"""

        # 添加主要文件的分析结果
        file_analysis = code_structure.get('file_analysis', {})
        analyzed_files = 0

        for file_path, analysis in file_analysis.items():
            if analyzed_files >= 10:  # 限制文件数量
                break

            prompt += f"\n### 📁 {file_path}\n"

            # 添加函数信息
            functions = analysis.get('functions', [])
            if functions:
                func_names = [f['name'] for f in functions[:5]]
                prompt += f"- 🔧 函数: {', '.join(func_names)}\n"

            # 添加类信息
            classes = analysis.get('classes', [])
            if classes:
                class_names = [c['name'] for c in classes[:3]]
                prompt += f"- 📦 类: {', '.join(class_names)}\n"

            analyzed_files += 1

        prompt += f"""

## 输出格式
请严格按照以下JSON格式输出：

{{
  "feature_analysis": [
    {{
      "feature_description": "具体功能描述",
      "implementation_location": [
        {{
          "file": "相对文件路径",
          "function": "函数或方法名",
          "lines": "行号范围"
        }}
      ]
    }}
  ]
}}
"""
        return prompt

    def _validate_feature_analysis(self, feature_analysis: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """验证和清理功能分析结果"""
        validated_features = []

        for feature in feature_analysis[:6]:  # 限制数量
            if not isinstance(feature, dict):
                continue

            feature_desc = feature.get('feature_description', '').strip()
            locations = feature.get('implementation_location', [])

            if not feature_desc or not locations:
                continue

            validated_locations = []
            for location in locations[:3]:  # 每个功能最多3个位置
                if not isinstance(location, dict):
                    continue

                file_path = location.get('file', '').strip()
                function_name = location.get('function', '').strip()
                lines = location.get('lines', '').strip()

                if file_path and function_name:
                    validated_locations.append({
                        "file": file_path,
                        "function": function_name,
                        "lines": lines or "待确定"
                    })

            if validated_locations:
                validated_features.append({
                    "feature_description": feature_desc,
                    "implementation_location": validated_locations
                })

        return validated_features

    def _parse_text_response(self, response_text: str, problem_description: str) -> List[Dict[str, Any]]:
        """从文本响应中解析结构化数据"""
        logger.info("尝试从文本响应中提取结构化信息")

        # 简化的启发式方法
        features = []
        feature_keywords = [
            ("创建", "create", "add"),
            ("查询", "get", "find", "list"),
            ("更新", "update", "modify"),
            ("删除", "delete", "remove"),
        ]

        problem_lower = problem_description.lower()

        for keywords in feature_keywords:
            if any(keyword in problem_lower for keyword in keywords):
                primary_keyword = keywords[0]
                features.append({
                    "feature_description": f"实现{primary_keyword}功能",
                    "implementation_location": [
                        {
                            "file": "需要进一步分析确定",
                            "function": "待确定",
                            "lines": "待确定"
                        }
                    ]
                })

        if not features:
            features.append({
                "feature_description": "实现核心业务功能",
                "implementation_location": [
                    {
                        "file": "需要进一步分析确定",
                        "function": "待确定",
                        "lines": "待确定"
                    }
                ]
            })

        return features[:3]

    def _fallback_analysis(self, problem_description: str, code_structure: Dict[str, Any]) -> List[Dict[str, Any]]:
        """备用分析方法（不依赖AI）"""
        logger.info("使用备用分析方法")

        features = []
        file_analysis = code_structure.get('file_analysis', {})

        for file_path, analysis in list(file_analysis.items())[:5]:
            functions = analysis.get('functions', [])

            for func in functions[:2]:  # 每个文件最多2个函数
                func_name = func.get('name', '').lower()

                if any(keyword in func_name for keyword in ['create', 'add']):
                    features.append({
                        "feature_description": f"创建功能 - {func['name']}",
                        "implementation_location": [{
                            "file": file_path,
                            "function": func['name'],
                            "lines": f"{func.get('line_start', 1)}-{func.get('line_end', func.get('line_start', 1))}"
                        }]
                    })

        if not features:
            # 返回通用分析
            for file_path, analysis in list(file_analysis.items())[:2]:
                functions = analysis.get('functions', [])
                if functions:
                    func = functions[0]
                    features.append({
                        "feature_description": f"核心功能 - {func['name']}",
                        "implementation_location": [{
                            "file": file_path,
                            "function": func['name'],
                            "lines": f"{func.get('line_start', 1)}"
                        }]
                    })

        return features[:3]

    async def generate_execution_plan(self, code_structure: Dict[str, Any]) -> str:
        """生成项目执行计划"""
        project_type = code_structure.get('project_type', {})
        language = project_type.get('language', 'unknown')
        framework = project_type.get('framework', 'unknown')

        if language == "python":
            if framework == "fastapi":
                return "要执行此项目，首先运行 `pip install -r requirements.txt` 安装依赖，然后执行 `uvicorn main:app --reload` 启动服务。API文档可在 http://localhost:8000/docs 访问。"
            elif framework == "flask":
                return "要执行此项目，首先运行 `pip install -r requirements.txt` 安装依赖，然后执行 `python app.py` 启动服务。"
            else:
                return "要执行此项目，首先运行 `pip install -r requirements.txt` 安装依赖，然后根据项目结构执行相应的启动命令。"
        elif language == "javascript":
            return "要执行此项目，首先运行 `npm install` 安装依赖，然后执行 `npm start` 启动服务。"
        else:
            return "请根据项目的README文件确定具体的执行步骤。"
