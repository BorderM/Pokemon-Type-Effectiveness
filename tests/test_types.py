import json

import pytest

from app import app
from test_security import ROOT, run_browser_check


@pytest.mark.parametrize('first,second', [('flying', 'electric'), ('electric', 'flying')])
def test_browser_ground_immunity_is_order_independent(first, second):
    response = app.test_client().get('/typecalculator')
    assert response.status_code == 200
    result = run_browser_check(response.get_data(as_text=True), 'types', str(ROOT / 'static/typechart.json'), first, second)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('first,second', [('flying', 'electric'), ('electric', 'flying')])
def test_api_ground_immunity_matches_browser(first, second):
    response = app.test_client().get('/api/typeeffectiveness', query_string={'type1': first, 'type2': second})
    assert response.status_code == 200
    result = response.get_json()
    assert 'ground' in result['immune']
    assert 'ground' not in result['normal_effective']
    browser = run_browser_check(app.test_client().get('/typecalculator').get_data(as_text=True),
                                'types', str(ROOT / 'static/typechart.json'), first, second)
    assert browser.returncode == 0, browser.stderr
    assert {key: set(values) for key, values in result.items()} == {
        key: set(values) for key, values in json.loads(browser.stdout).items()
    }
