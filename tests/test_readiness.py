import time
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings


def test_readiness_reports_database_failure(tmp_path, monkeypatch):
    app = create_app(Settings(database_url=f'sqlite:///{tmp_path / "ready.db"}', simulator_enabled=False, production=False, admin_email='', redis_url='', ai_api_key='', ai_model=''))
    with TestClient(app) as client:
        assert client.get('/api/health').json() == {'status': 'ok'}
        def broken(*args, **kwargs):
            raise RuntimeError('database disconnected')
        with monkeypatch.context() as patch:
            patch.setattr(app.state.service.db, 'session', broken)
            response = client.get('/api/health')
            assert response.status_code == 503
            assert 'database disconnected' not in response.text
        assert client.get('/api/health').status_code == 200


def test_readiness_reports_stalled_simulator(tmp_path, monkeypatch):
    settings = Settings(database_url=f'sqlite:///{tmp_path / "stale.db"}', simulator_enabled=False, production=False, admin_email='', redis_url='', ai_api_key='', ai_model='')
    app = create_app(settings)
    with TestClient(app) as client:
        with app.state.service.db.session(True) as session:
            app.state.service.db.match(session).next_at = time.time() - 30
        # Enable the readiness check without starting a worker so failure is deterministic.
        monkeypatch.setattr(settings, 'simulator_enabled', True)
        assert client.get('/api/health').status_code == 503
        app.state.service.tick(force=True)
        assert client.get('/api/health').json() == {'status': 'ok'}
