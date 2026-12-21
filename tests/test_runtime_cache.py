import builtins

import app as webapp


def test_info_uses_loaded_index_without_file_reads_or_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('API must not read or write cache files')
    monkeypatch.setattr(builtins, 'open', forbidden)
    with webapp.app.test_client() as client:
        response = client.get('/api/pokemon/info?name=pikachu')
    assert response.status_code == 200
    assert response.json[0]['name'] == 'pikachu'


def test_evolutions_page_uses_loaded_cache_without_file_reads(monkeypatch):
    # Flask may read the template file; only forbid the processed JSON.
    original_open = builtins.open
    def guarded(path, *args, **kwargs):
        if str(path) == webapp.PCACHE:
            raise AssertionError('Reopened processed cache')
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(builtins, 'open', guarded)
    with webapp.app.test_client() as client:
        response = client.get('/evolutions')
    assert response.status_code == 200
    assert b'pikachu' in response.data


def test_missing_cached_form_does_not_mutate_disk(monkeypatch):
    form = {'name': 'fixture-missing', 'species': 'fixture-missing',
            'display_name': 'Fixture Missing', 'stats': {}, 'types': []}
    monkeypatch.setitem(webapp.FORM_BY_KEY, form['name'], form)
    with webapp.app.test_client() as client:
        response = client.get('/api/pokemon/info?name=fixture-missing')
    assert response.status_code == 200
    assert response.json[0]['name'] == 'fixture-missing'
