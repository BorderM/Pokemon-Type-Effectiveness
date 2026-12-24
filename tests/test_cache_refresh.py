import asyncio
import json
from pathlib import Path

import pytest

import cache_gen


class FakeSession:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []


def configure(monkeypatch, tmp_path):
    monkeypatch.setattr(cache_gen, 'MASTER_CACHE_IN', str(tmp_path / 'pokemon_cache.json'))
    monkeypatch.setattr(cache_gen, 'CACHE_OUT', str(tmp_path / 'processed_pokemon_cache.json'))
    monkeypatch.setattr(cache_gen, 'STATIC_CACHE_OUT', str(tmp_path / 'static' / 'processed_pokemon_cache.json'))
    monkeypatch.setattr(cache_gen, 'REFERENCE_DIR', str(tmp_path))
    (tmp_path / 'static').mkdir()
    (tmp_path / 'data').mkdir()
    master = {'count': 1, 'results': [{'name': 'old', 'url': 'https://test/old'}]}
    old = {'name': 'old', 'species': 'old', 'types': ['fire'], 'stats': {'total': 10}}
    (tmp_path / 'pokemon_cache.json').write_text(json.dumps(master))
    for path in (tmp_path / 'processed_pokemon_cache.json', tmp_path / 'static' / 'processed_pokemon_cache.json'):
        path.write_text(json.dumps([old]))
    return old


def test_refresh_fetches_only_missing_forms_and_publishes_all_caches(monkeypatch, tmp_path):
    old = configure(monkeypatch, tmp_path)
    responses = {
        'https://pokeapi.co/api/v2/pokemon?limit=10000': {'count': 2, 'results': [
            {'name': 'old', 'url': 'https://test/old'},
            {'name': 'new', 'url': 'https://test/new'}]},
        'https://test/new': {'name': 'new', 'id': 42, 'species': {'name': 'new'},
                             'stats': [{'stat': {'name': 'hp'}, 'base_stat': 15}],
                             'types': [{'type': {'name': 'water', 'url': 'https://test/water'}}]},
        'https://test/water': {'damage_relations': {
            'double_damage_from': [{'name': 'electric'}], 'half_damage_from': [], 'no_damage_from': []}},
    }
    session = FakeSession(responses)
    async def fetch(sess, url):
        sess.calls.append(url)
        return sess.responses[url]
    monkeypatch.setattr(cache_gen, 'fetch_json', fetch)

    asyncio.run(cache_gen.refresh(session, refresh_master=True))

    assert 'https://test/old' not in session.calls
    root = json.loads((tmp_path / 'processed_pokemon_cache.json').read_text())
    assert root[0] == old
    assert root[1]['types'] == ['water']
    assert root[1]['effectiveness']['super_effective'] == ['electric']
    assert json.loads((tmp_path / 'static' / 'processed_pokemon_cache.json').read_text()) == root
    assert json.loads((tmp_path / 'pokemon_cache.json').read_text())['count'] == 2
    for path in ('data/form_reference.json', 'static/form_reference.json',
                 'static/pokemon_reference_map_types.json', 'static/pokemon_reference_map_stats.json'):
        assert 'new' in json.loads((tmp_path / path).read_text())


@pytest.mark.parametrize('bad_response', [
    {'count': 3, 'results': [{'name': 'old', 'url': 'https://test/old'}]},
    {'count': 2, 'results': [{'name': 'old', 'url': 'https://test/old'}, {'name': 'old', 'url': 'https://test/old'}]},
])
def test_invalid_master_keeps_existing_files(monkeypatch, tmp_path, bad_response):
    configure(monkeypatch, tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob('*.json')}
    async def fetch(sess, url):
        return bad_response
    monkeypatch.setattr(cache_gen, 'fetch_json', fetch)
    with pytest.raises(ValueError):
        asyncio.run(cache_gen.refresh(FakeSession({}), refresh_master=True))
    assert {p: p.read_bytes() for p in tmp_path.rglob('*.json')} == before


def test_refresh_preserves_named_base_form_label(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    form = {'name': 'ogerpon', 'species': 'ogerpon',
            'display_name': 'Ogerpon', 'form_name': '',
            'types': ['grass'], 'stats': {'total': 550}}
    (tmp_path / 'pokemon_cache.json').write_text(json.dumps({
        'count': 1, 'results': [{'name': 'ogerpon', 'url': 'https://test/ogerpon'}]}))
    for path in (tmp_path / 'processed_pokemon_cache.json', tmp_path / 'static/processed_pokemon_cache.json'):
        path.write_text(json.dumps([form]))
    asyncio.run(cache_gen.refresh(FakeSession({})))
    for path in (tmp_path / 'processed_pokemon_cache.json', tmp_path / 'static/processed_pokemon_cache.json'):
        assert json.loads(path.read_text())[0]['display_name'] == 'Ogerpon Teal Mask'
    assert json.loads((tmp_path / 'data/form_reference.json').read_text())['ogerpon']['raw_display'] == 'Ogerpon Teal Mask'


def test_combined_type_multiplier_one_is_normal():
    first = {'damage_relations': {'double_damage_from': [{'name': 'fire'}],
                                  'half_damage_from': [], 'no_damage_from': []}}
    second = {'damage_relations': {'double_damage_from': [],
                                   'half_damage_from': [{'name': 'fire'}], 'no_damage_from': []}}
    assert 'fire' in cache_gen.calculate_type_effectiveness([first, second])['normal_effective']


def test_missing_type_data_keeps_existing_files(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob('*.json')}
    responses = {
        'https://pokeapi.co/api/v2/pokemon?limit=10000': {'count': 2, 'results': [
            {'name': 'old', 'url': 'https://test/old'}, {'name': 'new', 'url': 'https://test/new'}]},
        'https://test/new': {'name': 'new', 'id': 42, 'species': {'name': 'new'},
            'stats': [{'stat': {'name': 'hp'}, 'base_stat': 15}],
            'types': [{'type': {'name': 'water', 'url': 'https://test/water'}}]},
        'https://test/water': {'damage_relations': {}},
    }
    async def fetch(sess, url):
        return responses[url]
    monkeypatch.setattr(cache_gen, 'fetch_json', fetch)
    with pytest.raises(ValueError):
        asyncio.run(cache_gen.refresh(FakeSession(responses), refresh_master=True))
    assert {p: p.read_bytes() for p in tmp_path.rglob('*.json')} == before
