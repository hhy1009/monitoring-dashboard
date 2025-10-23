import pytest
from app import app as flask_app # 从 app.py 导入您的 app

@pytest.fixture
def app():
    yield flask_app

@pytest.fixture
def client(app):
    return app.test_client()

def test_health_check(client):
    """
    一个简单的测试用例，检查 /health 端点是否按预期工作。
    这是CI流水线的基础。
    """
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json == {"status": "ok"}