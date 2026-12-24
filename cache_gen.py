#!/usr/bin/env python3
"""Incrementally refresh Pokémon form caches; never publish partial fetches.

Run with --refresh-master to discover new upstream forms. Existing processed
forms (including local aliases) are retained; use an explicit rebuild if their
stats/types have changed upstream. No network access is needed for tests.
"""
import argparse
import asyncio
import json
import os
import ssl
import tempfile

import aiohttp
from aiohttp import ClientTimeout

from data.generate_form_reference import FORM_NAME_OVERRIDES, build_references

SCRIPT_DIR = os.path.dirname(__file__)
MASTER_CACHE_IN = os.path.join(SCRIPT_DIR, 'pokemon_cache.json')
CACHE_OUT = os.path.join(SCRIPT_DIR, 'processed_pokemon_cache.json')
STATIC_CACHE_OUT = os.path.join(SCRIPT_DIR, 'static', 'processed_pokemon_cache.json')
REFERENCE_DIR = SCRIPT_DIR
POKEAPI_BASE = 'https://pokeapi.co/api/v2'
TYPES = {'normal', 'fire', 'water', 'electric', 'grass', 'ice', 'fighting',
         'poison', 'ground', 'flying', 'psychic', 'bug', 'rock', 'ghost',
         'dragon', 'dark', 'steel', 'fairy'}


async def fetch_json(session, url):
    async with session.get(url) as response:
        response.raise_for_status()
        return await response.json()


def calculate_type_effectiveness(type_data_list):
    damage = {}
    for td in type_data_list:
        relations = td.get('damage_relations')
        if not isinstance(relations, dict) or not all(
            isinstance(relations.get(k), list) for k in
            ('double_damage_from', 'half_damage_from', 'no_damage_from')
        ):
            raise ValueError('Incomplete type damage relations')
        for rel, mult in (('double_damage_from', 2), ('half_damage_from', .5),
                          ('no_damage_from', 0)):
            for opponent in relations[rel]:
                name = opponent['name']
                if name not in TYPES:
                    raise ValueError(f'Unknown attacking type: {name}')
                damage[name] = damage.get(name, 1) * mult
    eff = {key: [] for key in ('four_times_effective', 'super_effective',
           'normal_effective', 'two_times_resistant', 'four_times_resistant', 'immune')}
    labels = {4: 'four_times_effective', 2: 'super_effective',
              .5: 'two_times_resistant', .25: 'four_times_resistant', 0: 'immune'}
    for name, multiplier in damage.items():
        if multiplier in labels:
            eff[labels[multiplier]].append(name)
    eff['normal_effective'] = sorted(TYPES - set().union(*(set(eff[key]) for key in labels.values())))
    return eff


def validate_master(master):
    if not isinstance(master, dict) or not isinstance(master.get('results'), list):
        raise ValueError('Invalid master list')
    results = master['results']
    names = [entry.get('name') for entry in results if isinstance(entry, dict)]
    if (not isinstance(master.get('count'), int) or master['count'] != len(results)
            or len(names) != len(results) or len(set(names)) != len(results)
            or not all(isinstance(n, str) and n for n in names)
            or not all(isinstance(p.get('url'), str) and p['url'] for p in results)):
        raise ValueError('Master count, names, or URLs are invalid')
    return results


def stage_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.cache-refresh-', dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(temp)
        raise
    return temp


def publish(payloads):
    """Stage every file before replacing any target; replacements are per-file atomic."""
    staged = {}
    try:
        for path, payload in payloads.items():
            staged[path] = stage_json(path, payload)
        for path, temp in staged.items():
            os.replace(temp, path)
    finally:
        for temp in staged.values():
            if os.path.exists(temp):
                os.unlink(temp)


async def refresh(session, refresh_master=False):
    if refresh_master or not os.path.exists(MASTER_CACHE_IN):
        master = await fetch_json(session, f'{POKEAPI_BASE}/pokemon?limit=10000')
    else:
        with open(MASTER_CACHE_IN, encoding='utf-8') as stream:
            master = json.load(stream)
    results = validate_master(master)

    if os.path.exists(CACHE_OUT):
        with open(CACHE_OUT, encoding='utf-8') as stream:
            existing = json.load(stream)
    else:
        existing = []
    if not isinstance(existing, list) or any(not isinstance(p, dict) or not p.get('name') for p in existing):
        raise ValueError('Invalid processed cache')
    names = [p['name'] for p in existing]
    if len(set(names)) != len(names):
        raise ValueError('Duplicate processed form names')
    known = set(names)
    new = []
    type_cache = {}
    for entry in results:
        name = entry['name']
        if name in known:
            continue
        pokemon = await fetch_json(session, entry['url'])
        if pokemon.get('name') != name or not isinstance(pokemon.get('types'), list) or not pokemon['types']:
            raise ValueError(f'Invalid form or types: {name}')
        types = [t['type']['name'] for t in pokemon['types']]
        if len(set(types)) != len(types) or any(t not in TYPES for t in types):
            raise ValueError(f'Invalid types: {name}')
        stats = {s['stat']['name'].replace('-', '_'): s['base_stat'] for s in pokemon['stats']}
        if not stats or any(not isinstance(s, int) or s < 0 for s in stats.values()):
            raise ValueError(f'Invalid stats: {name}')
        stats['total'] = sum(stats.values())
        for t in pokemon['types']:
            url = t['type']['url']
            if url not in type_cache:
                type_cache[url] = await fetch_json(session, url)
        effectiveness = calculate_type_effectiveness([type_cache[t['type']['url']] for t in pokemon['types']])
        species = pokemon['species']['name']
        if not species or not isinstance(pokemon.get('id'), int):
            raise ValueError(f'Invalid species or ID: {name}')
        new.append({'name': name, 'display_name': name.replace('-', ' ').title(),
                    'species': species, 'form_name': name.split('-', 1)[1] if '-' in name else '',
                    'sprite_url': f'/static/sprites/{name}.png', 'form': pokemon['name'],
                    'id': pokemon['id'], 'types': types, 'effectiveness': effectiveness,
                    'stats': stats})
    combined = [
        {**entry, 'display_name': FORM_NAME_OVERRIDES[entry['name']]}
        if entry['name'] in FORM_NAME_OVERRIDES and entry['name'] == entry.get('species')
        else entry
        for entry in existing + new
    ]
    if not set(p['name'] for p in results).issubset({p['name'] for p in combined}):
        raise ValueError('Processed cache is missing master forms')
    reference, type_map, stats_map = build_references(combined)
    payloads = {
        CACHE_OUT: combined,
        STATIC_CACHE_OUT: combined,
        os.path.join(REFERENCE_DIR, 'data', 'form_reference.json'): reference,
        os.path.join(REFERENCE_DIR, 'static', 'form_reference.json'): reference,
        os.path.join(REFERENCE_DIR, 'static', 'pokemon_reference_map_types.json'): type_map,
        os.path.join(REFERENCE_DIR, 'static', 'pokemon_reference_map_stats.json'): stats_map,
        MASTER_CACHE_IN: master,
    }
    publish(payloads)
    print(f'Published {len(combined)} forms ({len(new)} new); master {len(results)}')
    return combined


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh-master', action='store_true',
                        help='Fetch the current master list before incremental processing')
    args = parser.parse_args()
    timeout = ClientTimeout(total=60)
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ssl.create_default_context()),
                                     timeout=timeout) as session:
        await refresh(session, args.refresh_master)


if __name__ == '__main__':
    asyncio.run(main())
