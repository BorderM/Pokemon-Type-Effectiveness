import argparse
import json
from pathlib import Path

from data import build_profile_details_cache as builder


def test_online_sharded_builder_updates_runtime_shard_without_single_file(monkeypatch, tmp_path):
    monkeypatch.setattr(builder, 'PROCESSED_PATH', str(tmp_path / 'processed.json'))
    monkeypatch.setattr(builder, 'OUTPUT_PATH', str(tmp_path / 'single.json'))
    monkeypatch.setattr(builder, 'SHARDED_INDEX_PATH', str(tmp_path / 'index.json'))
    monkeypatch.setattr(builder, 'SHARDED_DETAILS_DIR', str(tmp_path / 'shards'))
    (tmp_path / 'shards').mkdir()
    (tmp_path / 'processed.json').write_text(json.dumps([{'name': 'pikachu', 'species': 'pikachu'},
                                                         {'name': 'eevee', 'species': 'eevee'}]))
    (tmp_path / 'index.json').write_text(json.dumps({'key_to_shard': {'pikachu': 'p'},
                                                        'shard_counts': {'p': 1}, 'generated_at': 'old'}))
    (tmp_path / 'shards' / 'p.json').write_text(json.dumps({'schema_version': '1.1-sharded', 'source': 'fixture', 'profiles': {'pikachu': {'abilities': ['old']}}}))
    def build(session, key, species, ability_cache, timeout, pause):
        assert key == 'eevee'
        return {'abilities': ['new'], 'moves_by_generation': {}}
    monkeypatch.setattr(builder, 'build_for_pokemon', build)
    args = argparse.Namespace(online=True, only=['eevee'], limit=0, force=False,
                              timeout=1, pause=0, save_every=25, strip_raw=False, resume=True)
    result = builder.build_cache(args)
    assert result['profiles_cached'] == 2
    assert not (tmp_path / 'single.json').exists()
    index = json.loads((tmp_path / 'index.json').read_text())
    assert index['key_to_shard']['eevee'] == 'e'
    assert json.loads((tmp_path / 'shards' / 'e.json').read_text())['profiles']['eevee']['abilities'] == ['new']
    assert json.loads((tmp_path / 'shards' / 'p.json').read_text())['profiles']['pikachu']['abilities'] == ['old']


def test_sharded_status_reports_missing_without_loading_all_profiles(monkeypatch, tmp_path):
    monkeypatch.setattr(builder, 'PROCESSED_PATH', str(tmp_path / 'processed.json'))
    monkeypatch.setattr(builder, 'SHARDED_INDEX_PATH', str(tmp_path / 'index.json'))
    monkeypatch.setattr(builder, 'SHARDED_DETAILS_DIR', str(tmp_path / 'shards'))
    (tmp_path / 'shards').mkdir()
    (tmp_path / 'processed.json').write_text(json.dumps([{'name': 'pikachu'}, {'name': 'eevee'}]))
    (tmp_path / 'index.json').write_text(json.dumps({'key_to_shard': {'pikachu': 'p'}, 'shard_counts': {'p': 1}}))
    (tmp_path / 'shards' / 'p.json').write_text(json.dumps({'profiles': {'pikachu': {'abilities': []}}}))
    monkeypatch.setattr(builder, 'load_sharded_profiles', lambda index: (_ for _ in ()).throw(AssertionError('bulk load')))
    status = builder.cache_status()
    assert status['missing_keys'] == ['eevee']
    assert status['cached'] == 1


def test_failed_shard_fetch_never_claims_missing_key(monkeypatch, tmp_path):
    monkeypatch.setattr(builder, 'PROCESSED_PATH', str(tmp_path / 'processed.json'))
    monkeypatch.setattr(builder, 'SHARDED_INDEX_PATH', str(tmp_path / 'index.json'))
    monkeypatch.setattr(builder, 'SHARDED_DETAILS_DIR', str(tmp_path / 'shards'))
    (tmp_path / 'processed.json').write_text(json.dumps([{'name': 'eevee', 'species': 'eevee'}]))
    (tmp_path / 'index.json').write_text(json.dumps({'key_to_shard': {}, 'shard_counts': {}}))
    def fail(*args):
        raise OSError('offline')
    monkeypatch.setattr(builder, 'build_for_pokemon', fail)
    args = argparse.Namespace(online=True, only=[], limit=0, force=False,
                              timeout=1, pause=0, save_every=25, strip_raw=False, resume=True)
    result = builder.build_cache(args)
    assert result['profiles_cached'] == 0
    assert result['errors_count'] == 1
    assert not (tmp_path / 'shards' / 'e.json').exists()
