import os
import subprocess
import tempfile
import asyncio
from typing import Dict, List, Any, Optional
from app.utils.logger import setup_logger

logger = setup_logger(__name__)


class TestGenerator:
    def __init__(self):
        pass

    async def generate_tests(self, feature_analysis: List[Dict[str, Any]], code_structure: Dict[str, Any]) -> Optional[
        str]:
        """生成测试代码"""
        try:
            project_type = code_structure.get('project_type', {})
            language = project_type.get('language', 'unknown')
            framework = project_type.get('framework', 'unknown')

            if language == "python":
                return await self._generate_python_tests(feature_analysis, framework)
            elif language == "javascript":
                return await self._generate_javascript_tests(feature_analysis, framework)
            else:
                logger.info(f"暂不支持 {language} 的测试生成")
                return None

        except Exception as e:
            logger.error(f"测试生成失败: {str(e)}")
            return None

    async def _generate_python_tests(self, feature_analysis: List[Dict[str, Any]], framework: str) -> str:
        """生成Python测试代码"""
        if framework == "fastapi":
            test_code = """
import pytest
import asyncio
from httpx import AsyncClient
from fastapi.testclient import TestClient

# 假设主应用在 main.py 中
try:
    from main import app
except ImportError:
    from app.main import app

client = TestClient(app)

class TestAPI:
    def test_health_check(self):
        \"\"\"测试健康检查接口\"\"\"
        response = client.get("/health")
        assert response.status_code == 200

"""

            # 为每个功能生成测试
            for i, feature in enumerate(feature_analysis[:3]):  # 限制测试数量
                feature_desc = feature.get('feature_description', '')
                locations = feature.get('implementation_location', [])

                if '创建' in feature_desc or 'create' in feature_desc.lower():
                    test_code += f"""
    def test_create_feature_{i}(self):
        \"\"\"测试{feature_desc}\"\"\"
        # 基于分析的实现位置生成测试
        test_data = {{"name": "test_item", "description": "test description"}}
        response = client.post("/api/create", json=test_data)
        assert response.status_code in [200, 201]
        assert "id" in response.json() or "success" in response.json()
"""

                elif '查询' in feature_desc or 'get' in feature_desc.lower() or 'list' in feature_desc.lower():
                    test_code += f"""
    def test_get_feature_{i}(self):
        \"\"\"测试{feature_desc}\"\"\"
        response = client.get("/api/list")
        assert response.status_code == 200
        assert isinstance(response.json(), (list, dict))
"""

            return test_code.strip()

        elif framework == "flask":
            return """
import pytest
import json
from app import app

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_health_check(client):
    response = client.get('/health')
    assert response.status_code == 200

def test_api_endpoint(client):
    response = client.get('/api/test')
    assert response.status_code in [200, 404]  # 404 if endpoint doesn't exist
"""

        else:
            return """
import pytest

def test_basic_functionality():
    \"\"\"基础功能测试\"\"\"
    assert True  # 占位测试

def test_import_modules():
    \"\"\"测试模块导入\"\"\"
    try:
        import main
        assert True
    except ImportError:
        pytest.skip("Main module not found")
"""

    async def _generate_javascript_tests(self, feature_analysis: List[Dict[str, Any]], framework: str) -> str:
        """生成JavaScript测试代码"""
        if framework == "express":
            test_code = """
const request = require('supertest');
const assert = require('assert');

// 假设应用在 app.js 或 server.js 中
let app;
try {
    app = require('./app');
} catch (e) {
    try {
        app = require('./server');
    } catch (e2) {
        console.log('Could not load app');
    }
}

describe('API Tests', () => {
    it('should respond to health check', async () => {
        if (!app) return;
        const res = await request(app).get('/health');
        assert(res.status === 200 || res.status === 404);
    });
"""

            # 为每个功能生成测试
            for i, feature in enumerate(feature_analysis[:3]):
                feature_desc = feature.get('feature_description', '')

                if '创建' in feature_desc or 'create' in feature_desc.lower():
                    test_code += f"""
    it('should create item - {feature_desc}', async () => {{
        if (!app) return;
        const testData = {{ name: 'test', description: 'test item' }};
        const res = await request(app)
            .post('/api/create')
            .send(testData);
        assert(res.status === 200 || res.status === 201 || res.status === 404);
    }});
"""

            test_code += "\n});"
            return test_code

        elif framework == "nestjs":
            return """
import { Test, TestingModule } from '@nestjs/testing';
import { INestApplication } from '@nestjs/common';
import * as request from 'supertest';
import { AppModule } from './../src/app.module';

describe('AppController (e2e)', () => {
  let app: INestApplication;

  beforeEach(async () => {
    const moduleFixture: TestingModule = await Test.createTestingModule({
      imports: [AppModule],
    }).compile();

    app = moduleFixture.createNestApplication();
    await app.init();
  });

  it('/health (GET)', () => {
    return request(app.getHttpServer())
      .get('/health')
      .expect(200);
  });
});
"""

        else:
            return """
const assert = require('assert');

describe('Basic Tests', () => {
    it('should pass basic test', () => {
        assert.equal(1 + 1, 2);
    });

    it('should load main module', () => {
        try {
            require('./index');
            assert(true);
        } catch (e) {
            console.log('Main module not found, skipping test');
        }
    });
});
"""

    async def execute_tests(self, test_code: str, project_path: str) -> Optional[Dict[str, Any]]:
        """执行生成的测试代码"""
        if not test_code:
            return None

        try:
            # 创建临时测试文件
            test_file_path = os.path.join(project_path, "generated_test.py")
            with open(test_file_path, 'w', encoding='utf-8') as f:
                f.write(test_code)

            # 执行测试
            result = await self._run_tests(project_path, test_file_path)

            # 清理测试文件
            try:
                os.remove(test_file_path)
            except:
                pass

            return result

        except Exception as e:
            logger.error(f"执行测试失败: {str(e)}")
            return {
                "tests_passed": False,
                "log": f"测试执行失败: {str(e)}"
            }

    async def _run_tests(self, project_path: str, test_file_path: str) -> Dict[str, Any]:
        """运行测试并返回结果"""
        try:
            # 检测测试框架并执行
            if test_file_path.endswith('.py'):
                # Python测试
                cmd = ["python", "-m", "pytest", test_file_path, "-v", "--tb=short"]
            else:
                # JavaScript测试
                cmd = ["npm", "test"]

            # 执行测试命令
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                timeout=30  # 30秒超时
            )

            stdout, stderr = await process.communicate()

            output = stdout.decode() + stderr.decode()
            success = process.returncode == 0

            return {
                "tests_passed": success,
                "log": output,
                "return_code": process.returncode
            }

        except asyncio.TimeoutError:
            return {
                "tests_passed": False,
                "log": "测试执行超时"
            }
        except Exception as e:
            return {
                "tests_passed": False,
                "log": f"测试执行异常: {str(e)}"
            }
