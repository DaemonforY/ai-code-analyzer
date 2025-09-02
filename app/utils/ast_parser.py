import sys
import ast
import json
from typing import Dict, List, Any, Optional, Union
from pathlib import Path
import re

from app.utils.logger import setup_logger

logger = setup_logger(__name__)

# Python版本兼容性处理
PYTHON_VERSION = sys.version_info

def safe_ast_unparse(node) -> str:
    """安全的AST反解析，兼容不同Python版本"""
    if hasattr(ast, 'unparse') and PYTHON_VERSION >= (3, 9):
        try:
            return ast.unparse(node)
        except Exception:
            pass

    # 降级处理
    if isinstance(node, ast.Name):
        return node.id
    elif isinstance(node, ast.Attribute):
        value_name = safe_ast_unparse(node.value)
        return f"{value_name}.{node.attr}" if value_name else node.attr
    elif isinstance(node, ast.Constant):
        return repr(node.value)
    elif isinstance(node, ast.Call):
        func_name = safe_ast_unparse(node.func)
        return func_name
    else:
        return str(type(node).__name__)


class PythonASTParser:
    """Python AST解析器"""

    def __init__(self):
        self.node_visitors = {
            ast.FunctionDef: self._visit_function,
            ast.AsyncFunctionDef: self._visit_async_function,
            ast.ClassDef: self._visit_class,
            ast.Import: self._visit_import,
            ast.ImportFrom: self._visit_import_from,
            ast.Assign: self._visit_assign,
            ast.Call: self._visit_call,
        }

    def parse_file(self, file_path: str, content: str) -> Dict[str, Any]:
        """解析Python文件"""
        try:
            tree = ast.parse(content, filename=file_path)

            result = {
                "file_path": file_path,
                "language": "python",
                "functions": [],
                "classes": [],
                "imports": [],
                "variables": [],
                "calls": [],
                "decorators": [],
                "docstrings": [],
                "complexity": 0
            }

            # 遍历AST节点
            for node in ast.walk(tree):
                node_type = type(node)
                if node_type in self.node_visitors:
                    visitor_result = self.node_visitors[node_type](node)
                    if visitor_result:
                        self._merge_result(result, visitor_result)

            # 计算复杂度
            result["complexity"] = self._calculate_complexity(tree)

            # 提取文档字符串
            result["docstrings"] = self._extract_docstrings(tree)

            return result

        except SyntaxError as e:
            logger.warning(f"Python语法错误 {file_path}: {str(e)}")
            return {
                "file_path": file_path,
                "language": "python",
                "error": f"语法错误: {str(e)}",
                "line": getattr(e, 'lineno', 0),
                "offset": getattr(e, 'offset', 0)
            }
        except Exception as e:
            logger.error(f"解析文件失败 {file_path}: {str(e)}")
            return {
                "file_path": file_path,
                "language": "python",
                "error": str(e)
            }

    def _visit_function(self, node: ast.FunctionDef) -> Dict[str, Any]:
        """访问函数定义"""
        return {
            "functions": [{
                "name": node.name,
                "line_start": node.lineno,
                "line_end": getattr(node, 'end_lineno', node.lineno),
                "col_offset": node.col_offset,
                "args": [arg.arg for arg in node.args.args],
                "defaults": len(node.args.defaults),
                "vararg": node.args.vararg.arg if node.args.vararg else None,
                "kwarg": node.args.kwarg.arg if node.args.kwarg else None,
                "decorators": [self._get_decorator_name(d) for d in node.decorator_list],
                "is_async": False,
                "returns": self._get_annotation(node.returns) if node.returns else None,
                "docstring": ast.get_docstring(node),
                "complexity": self._calculate_function_complexity(node)
            }]
        }

    def _visit_async_function(self, node: ast.AsyncFunctionDef) -> Dict[str, Any]:
        """访问异步函数定义"""
        result = self._visit_function(node)
        result["functions"][0]["is_async"] = True
        return result

    def _visit_class(self, node: ast.ClassDef) -> Dict[str, Any]:
        """访问类定义"""
        methods = []
        attributes = []

        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.append({
                    "name": item.name,
                    "line": item.lineno,
                    "is_async": isinstance(item, ast.AsyncFunctionDef),
                    "decorators": [self._get_decorator_name(d) for d in item.decorator_list],
                    "is_property": any(self._get_decorator_name(d) == "property" for d in item.decorator_list),
                    "is_static": any(self._get_decorator_name(d) == "staticmethod" for d in item.decorator_list),
                    "is_class": any(self._get_decorator_name(d) == "classmethod" for d in item.decorator_list)
                })
            elif isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        attributes.append({
                            "name": target.id,
                            "line": item.lineno,
                            "type": "class_variable"
                        })

        return {
            "classes": [{
                "name": node.name,
                "line_start": node.lineno,
                "line_end": getattr(node, 'end_lineno', node.lineno),
                "bases": [self._get_base_name(base) for base in node.bases],
                "methods": methods,
                "attributes": attributes,
                "decorators": [self._get_decorator_name(d) for d in node.decorator_list],
                "docstring": ast.get_docstring(node),
                "is_abstract": self._is_abstract_class(node)
            }]
        }

    def _visit_import(self, node: ast.Import) -> Dict[str, Any]:
        """访问import语句"""
        return {
            "imports": [{
                "type": "import",
                "module": alias.name,
                "alias": alias.asname,
                "line": node.lineno
            } for alias in node.names]
        }

    def _visit_import_from(self, node: ast.ImportFrom) -> Dict[str, Any]:
        """访问from import语句"""
        return {
            "imports": [{
                "type": "from_import",
                "module": node.module or "",
                "name": alias.name,
                "alias": alias.asname,
                "line": node.lineno,
                "level": node.level
            } for alias in node.names]
        }

    def _visit_assign(self, node: ast.Assign) -> Dict[str, Any]:
        """访问赋值语句"""
        variables = []
        for target in node.targets:
            if isinstance(target, ast.Name):
                variables.append({
                    "name": target.id,
                    "line": node.lineno,
                    "type": "variable",
                    "value_type": self._get_value_type(node.value)
                })
        return {"variables": variables}

    def _visit_call(self, node: ast.Call) -> Dict[str, Any]:
        """访问函数调用"""
        func_name = self._get_call_name(node.func)
        if func_name:
            return {
                "calls": [{
                    "function": func_name,
                    "line": node.lineno,
                    "args_count": len(node.args),
                    "kwargs_count": len(node.keywords)
                }]
            }
        return {}

    def _merge_result(self, result: Dict[str, Any], new_data: Dict[str, Any]):
        """合并解析结果"""
        for key, value in new_data.items():
            if key in result and isinstance(result[key], list):
                result[key].extend(value)
            else:
                result[key] = value

    def _get_decorator_name(self, decorator) -> str:
        """获取装饰器名称（兼容版本）"""
        return safe_ast_unparse(decorator)

    def _get_annotation(self, annotation) -> str:
        """获取类型注解（兼容版本）"""
        return safe_ast_unparse(annotation)

    def _get_base_name(self, base) -> str:
        """获取基类名称"""
        if isinstance(base, ast.Name):
            return base.id
        elif isinstance(base, ast.Attribute):
            return f"{self._get_call_name(base.value)}.{base.attr}"
        return str(base)

    def _get_call_name(self, func) -> str:
        """获取函数调用名称"""
        if isinstance(func, ast.Name):
            return func.id
        elif isinstance(func, ast.Attribute):
            value_name = self._get_call_name(func.value)
            return f"{value_name}.{func.attr}" if value_name else func.attr
        return ""

    def _get_value_type(self, value) -> str:
        """获取值的类型"""
        if isinstance(value, ast.Constant):
            return type(value.value).__name__
        elif isinstance(value, ast.List):
            return "list"
        elif isinstance(value, ast.Dict):
            return "dict"
        elif isinstance(value, ast.Set):
            return "set"
        elif isinstance(value, ast.Tuple):
            return "tuple"
        elif isinstance(value, ast.Call):
            return self._get_call_name(value.func)
        return "unknown"

    def _calculate_complexity(self, tree) -> int:
        """计算代码复杂度（简化版本）"""
        complexity = 1  # 基础复杂度

        for node in ast.walk(tree):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor)):
                complexity += 1
            elif isinstance(node, ast.Try):
                complexity += len(node.handlers)
            elif isinstance(node, (ast.And, ast.Or)):
                complexity += 1

        return complexity

    def _calculate_function_complexity(self, func_node) -> int:
        """计算函数复杂度"""
        complexity = 1

        for node in ast.walk(func_node):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor)):
                complexity += 1
            elif isinstance(node, ast.Try):
                complexity += len(node.handlers)
            elif isinstance(node, (ast.And, ast.Or)):
                complexity += 1

        return complexity

    def _extract_docstrings(self, tree) -> List[Dict[str, Any]]:
        """提取文档字符串"""
        docstrings = []

        # 模块级文档字符串
        module_doc = ast.get_docstring(tree)
        if module_doc:
            docstrings.append({
                "type": "module",
                "content": module_doc,
                "line": 1
            })

        # 函数和类的文档字符串
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                doc = ast.get_docstring(node)
                if doc:
                    docstrings.append({
                        "type": "function" if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else "class",
                        "name": node.name,
                        "content": doc,
                        "line": node.lineno
                    })

        return docstrings

    def _is_abstract_class(self, class_node) -> bool:
        """检查是否为抽象类"""
        # 检查是否继承自ABC
        for base in class_node.bases:
            if isinstance(base, ast.Name) and base.id == "ABC":
                return True
            elif isinstance(base, ast.Attribute) and base.attr == "ABC":
                return True

        # 检查是否有抽象方法
        for node in class_node.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in node.decorator_list:
                    if (isinstance(decorator, ast.Name) and decorator.id == "abstractmethod") or \
                            (isinstance(decorator, ast.Attribute) and decorator.attr == "abstractmethod"):
                        return True

        return False


class JavaScriptParser:
    """JavaScript/TypeScript简化解析器"""

    def __init__(self):
        # 正则表达式模式
        self.function_pattern = re.compile(
            r'(?:async\s+)?(?:function\s+(\w+)|(\w+)\s*[:=]\s*(?:async\s+)?(?:function|\([^)]*\)\s*=>))', re.MULTILINE)
        self.class_pattern = re.compile(r'class\s+(\w+)(?:\s+extends\s+(\w+))?', re.MULTILINE)
        self.import_pattern = re.compile(
            r'(?:import\s+.*?from\s+[\'"]([^\'"]+)[\'"]|const\s+.*?=\s*require\([\'"]([^\'"]+)[\'"]\))', re.MULTILINE)

    def parse_file(self, file_path: str, content: str) -> Dict[str, Any]:
        """解析JavaScript/TypeScript文件"""
        try:
            lines = content.split('\n')

            result = {
                "file_path": file_path,
                "language": "javascript" if file_path.endswith('.js') else "typescript",
                "functions": [],
                "classes": [],
                "imports": [],
                "lines_of_code": len(lines),
                "complexity": self._estimate_complexity(content)
            }

            # 解析函数
            for match in self.function_pattern.finditer(content):
                func_name = match.group(1) or match.group(2)
                if func_name:
                    line_num = content[:match.start()].count('\n') + 1
                    result["functions"].append({
                        "name": func_name,
                        "line_start": line_num,
                        "line_end": line_num,
                        "type": "function",
                        "is_async": "async" in match.group(0)
                    })

            # 解析类
            for match in self.class_pattern.finditer(content):
                class_name = match.group(1)
                base_class = match.group(2)
                line_num = content[:match.start()].count('\n') + 1
                result["classes"].append({
                    "name": class_name,
                    "line_start": line_num,
                    "line_end": line_num,
                    "extends": base_class,
                    "methods": []
                })

            # 解析导入
            for match in self.import_pattern.finditer(content):
                module = match.group(1) or match.group(2)
                line_num = content[:match.start()].count('\n') + 1
                result["imports"].append({
                    "module": module,
                    "line": line_num,
                    "type": "es6" if match.group(1) else "commonjs"
                })

            return result

        except Exception as e:
            logger.error(f"解析JavaScript文件失败 {file_path}: {str(e)}")
            return {
                "file_path": file_path,
                "language": "javascript",
                "error": str(e)
            }

    def _estimate_complexity(self, content: str) -> int:
        """估算代码复杂度"""
        complexity = 1

        # 计算控制流语句
        control_patterns = [
            r'\bif\s*\(',
            r'\bfor\s*\(',
            r'\bwhile\s*\(',
            r'\btry\s*{',
        ]

        for pattern in control_patterns:
            complexity += len(re.findall(pattern, content, re.MULTILINE))

        return complexity


class GenericParser:
    """通用文件解析器"""

    def parse_file(self, file_path: str, content: str) -> Dict[str, Any]:
        """通用文件解析"""
        lines = content.split('\n')

        return {
            "file_path": file_path,
            "language": self._detect_language(file_path),
            "lines_of_code": len([line for line in lines if line.strip()]),
            "total_lines": len(lines),
            "file_size": len(content),
            "encoding": "utf-8"
        }

    def _detect_language(self, file_path: str) -> str:
        """根据文件扩展名检测语言"""
        ext = Path(file_path).suffix.lower()

        language_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.jsx': 'javascript',
            '.tsx': 'typescript',
            '.java': 'java',
            '.cpp': 'cpp',
            '.c': 'c',
            '.cs': 'csharp',
            '.php': 'php',
            '.rb': 'ruby',
            '.go': 'go',
            '.rs': 'rust',
            '.kt': 'kotlin',
            '.swift': 'swift',
            '.scala': 'scala'
        }

        return language_map.get(ext, 'unknown')


# 解析器工厂
class ParserFactory:
    """解析器工厂类"""

    @staticmethod
    def get_parser(file_path: str):
        """根据文件类型获取相应的解析器"""
        ext = Path(file_path).suffix.lower()

        if ext == '.py':
            return PythonASTParser()
        elif ext in ['.js', '.ts', '.jsx', '.tsx']:
            return JavaScriptParser()
        else:
            return GenericParser()

    @staticmethod
    def parse_file(file_path: str, content: str) -> Dict[str, Any]:
        """解析文件的便捷方法"""
        parser = ParserFactory.get_parser(file_path)
        return parser.parse_file(file_path, content)
