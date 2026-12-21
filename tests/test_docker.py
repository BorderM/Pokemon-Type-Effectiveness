from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_docker_uses_production_wsgi_server():
    dockerfile = (ROOT / 'Dockerfile').read_text()
    assert 'requirements-docker.txt' in dockerfile
    assert 'CMD ["gunicorn", "--bind", "0.0.0.0:5000", "app:app"]' in dockerfile
    assert 'CMD ["python", "app.py"]' not in dockerfile
    requirements = (ROOT / 'requirements-docker.txt').read_text()
    assert '-r requirements-web.txt' in requirements
    assert 'gunicorn' in requirements
