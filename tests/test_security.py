import subprocess
from pathlib import Path

from app import app

ROOT = Path(__file__).resolve().parents[1]


def run_browser_check(html, *args):
    return subprocess.run(
        ['node', str(ROOT / 'tests/browser_checks.js'), *args],
        input=html, text=True, capture_output=True, cwd=ROOT,
    )


def test_reflected_stats_name_is_text_not_markup():
    payload = '<img src=x onerror=alert(1)>'
    response = app.test_client().get('/stats', query_string={'name': payload})
    assert response.status_code == 200
    result = run_browser_check(response.get_data(as_text=True), 'stats', payload)
    assert result.returncode == 0, result.stderr
