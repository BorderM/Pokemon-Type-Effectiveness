#!/usr/bin/env python3
"""Build offline Pokédex profile details for the Flask app.

Runtime pages should not call PokéAPI. Run this script manually when you want to
refresh abilities and move learnsets, then deploy the generated JSON with the app.

Examples:
  python data/build_profile_details_cache.py --online
  python data/build_profile_details_cache.py --online --limit 25
  python data/build_profile_details_cache.py --online --only palafin-zero charizard
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import requests
except Exception:  # pragma: no cover - friendly CLI error when dependency missing
    requests = None

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
PROCESSED_PATH = os.path.join(ROOT, "processed_pokemon_cache.json")
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "pokemon_profile_details.json")
SHARDED_INDEX_PATH = os.path.join(SCRIPT_DIR, "pokemon_profile_details_index.json")
SHARDED_DETAILS_DIR = os.path.join(SCRIPT_DIR, "profile_details_shards")
POKEAPI_BASE = "https://pokeapi.co/api/v2"

VERSION_GROUP_GENERATIONS = {
    "red-blue": "Generation I", "yellow": "Generation I",
    "gold-silver": "Generation II", "crystal": "Generation II",
    "ruby-sapphire": "Generation III", "emerald": "Generation III",
    "firered-leafgreen": "Generation III", "colosseum": "Generation III", "xd": "Generation III",
    "diamond-pearl": "Generation IV", "platinum": "Generation IV", "heartgold-soulsilver": "Generation IV",
    "black-white": "Generation V", "black-2-white-2": "Generation V",
    "x-y": "Generation VI", "omega-ruby-alpha-sapphire": "Generation VI",
    "sun-moon": "Generation VII", "ultra-sun-ultra-moon": "Generation VII", "lets-go-pikachu-lets-go-eevee": "Generation VII",
    "sword-shield": "Generation VIII", "brilliant-diamond-and-shining-pearl": "Generation VIII", "legends-arceus": "Generation VIII",
    "scarlet-violet": "Generation IX",
}
GENERATION_ORDER = [
    "Generation IX", "Generation VIII", "Generation VII", "Generation VI", "Generation V",
    "Generation IV", "Generation III", "Generation II", "Generation I", "Other",
]
METHOD_DISPLAY = {
    "level-up": "Level Up", "machine": "TM/TR/HM", "egg": "Egg", "tutor": "Tutor",
    "stadium-surfing-pikachu": "Special", "light-ball-egg": "Egg", "colosseum-purification": "Purification",
    "xd-shadow": "XD Shadow", "xd-purification": "Purification", "form-change": "Form Change",
    "zygarde-cube": "Zygarde Cube",
}

# Some PokeAPI species do not expose a base /pokemon/{species} endpoint.
# The app may intentionally collapse these forms for display, so the offline
# profile cache builder uses a representative PokeAPI form to obtain shared
# abilities/moves. Runtime pages still display the clean app name.
POKEAPI_DETAIL_FALLBACKS = {
    "frillish": ["frillish-male", "frillish-female"],
    "jellicent": ["jellicent-male", "jellicent-female"],
    "pyroar": ["pyroar-male", "pyroar-female"],
    "meowstic": ["meowstic-male", "meowstic-female"],
    "mimikyu": ["mimikyu-disguised", "mimikyu-busted"],
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_label(value: str) -> str:
    return (value or "").replace("-", " ").replace("_", " ").title()


def load_json(path: str, default: Any) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def request_json(session: "requests.Session", url: str, timeout: int, retries: int = 3) -> Dict[str, Any]:
    last_exc: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout)
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # pragma: no cover - depends on network
            last_exc = exc
            if attempt < retries:
                time.sleep(0.35 * attempt)
    raise RuntimeError(f"Could not fetch {url}: {last_exc}")


def pokeapi_get(session: "requests.Session", endpoint: str, timeout: int) -> Dict[str, Any]:
    endpoint = endpoint.strip("/")
    return request_json(session, f"{POKEAPI_BASE}/{endpoint}", timeout=timeout)


def _add_candidate(candidates: List[str], seen: set, value: Optional[str]) -> None:
    value = (value or "").strip().lower()
    if value and value not in seen:
        candidates.append(value)
        seen.add(value)


def pokemon_endpoint_candidates(pokemon_key: str, species: str) -> List[str]:
    """Return likely /pokemon endpoint names for an app key.

    The processed cache sometimes uses display-collapsed keys such as
    "frillish" or "pyroar" while PokeAPI only exposes gender/form endpoints
    like "frillish-male" or "pyroar-male".
    """
    candidates: List[str] = []
    seen = set()
    key = (pokemon_key or "").strip().lower()
    sp = (species or "").strip().lower()
    _add_candidate(candidates, seen, key)
    _add_candidate(candidates, seen, sp)
    for fallback in POKEAPI_DETAIL_FALLBACKS.get(key, []):
        _add_candidate(candidates, seen, fallback)
    for fallback in POKEAPI_DETAIL_FALLBACKS.get(sp, []):
        _add_candidate(candidates, seen, fallback)
    return candidates


def fetch_pokemon_payload_with_fallbacks(
    session: "requests.Session",
    pokemon_key: str,
    species: str,
    timeout: int,
) -> Tuple[str, Dict[str, Any]]:
    """Fetch a Pokémon payload, trying representative forms when needed."""
    errors: List[str] = []
    tried = set()

    for candidate in pokemon_endpoint_candidates(pokemon_key, species):
        tried.add(candidate)
        try:
            return candidate, pokeapi_get(session, f"pokemon/{candidate}", timeout)
        except Exception as exc:
            errors.append(f"{candidate}: {exc}")

    # Last-resort dynamic fallback: ask PokeAPI species for its varieties and
    # try the listed pokemon endpoints. This catches future collapsed form cases
    # without needing to edit POKEAPI_DETAIL_FALLBACKS every time.
    species_key = (species or pokemon_key or "").strip().lower()
    if species_key:
        try:
            species_payload = pokeapi_get(session, f"pokemon-species/{species_key}", timeout)
            varieties = species_payload.get("varieties", [])
            # Prefer the default variety first, then shorter names for stable UI data.
            varieties = sorted(varieties, key=lambda v: (not bool(v.get("is_default")), len(v.get("pokemon", {}).get("name") or "")))
            for variety in varieties:
                candidate = variety.get("pokemon", {}).get("name")
                if not candidate or candidate in tried:
                    continue
                tried.add(candidate)
                try:
                    return candidate, pokeapi_get(session, f"pokemon/{candidate}", timeout)
                except Exception as exc:
                    errors.append(f"{candidate}: {exc}")
        except Exception as exc:
            errors.append(f"pokemon-species/{species_key}: {exc}")

    raise RuntimeError("Could not fetch any candidate Pokémon endpoint: " + " | ".join(errors[-8:]))


def summarize_ability_detail(entry: Dict[str, Any], ability_details: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    ability_name = entry.get("ability", {}).get("name") or ""
    detail = ability_details.get(ability_name) or {}
    effect = ""
    flavor = ""
    for effect_entry in detail.get("effect_entries", []):
        if effect_entry.get("language", {}).get("name") == "en":
            effect = effect_entry.get("short_effect") or effect_entry.get("effect") or ""
            break
    for flavor_entry in reversed(detail.get("flavor_text_entries", [])):
        if flavor_entry.get("language", {}).get("name") == "en":
            flavor = " ".join((flavor_entry.get("flavor_text") or "").split())
            break
    return {
        "name": clean_label(ability_name),
        "key": ability_name,
        "is_hidden": bool(entry.get("is_hidden")),
        "slot": entry.get("slot"),
        "effect": effect,
        "flavor_text": flavor,
    }


def summarize_moves_by_generation(pokemon_payload: Dict[str, Any]) -> Tuple[Dict[str, List[Dict[str, Any]]], List[str]]:
    grouped: Dict[str, Dict[tuple, Dict[str, Any]]] = defaultdict(dict)
    for move_entry in pokemon_payload.get("moves", []):
        move_name = move_entry.get("move", {}).get("name")
        if not move_name:
            continue
        for detail in move_entry.get("version_group_details", []):
            version_group = detail.get("version_group", {}).get("name") or "unknown"
            generation = VERSION_GROUP_GENERATIONS.get(version_group, "Other")
            method = detail.get("move_learn_method", {}).get("name") or "unknown"
            level = detail.get("level_learned_at") or 0

            # The profile page is organized by generation. Within the same generation,
            # the exact game/version group is usually noise for in-game lookup.
            # Collapse rows that have the same move, method, and level in that generation.
            row_key = (move_name, method, level)
            existing = grouped[generation].get(row_key)
            if existing:
                if version_group not in existing["version_groups"]:
                    existing["version_groups"].append(version_group)
                    existing["version_group_displays"].append(clean_label(version_group))
                continue

            grouped[generation][row_key] = {
                "name": clean_label(move_name),
                "key": move_name,
                "version_group": version_group,
                "version_group_display": clean_label(version_group),
                "version_groups": [version_group],
                "version_group_displays": [clean_label(version_group)],
                "learn_method": method,
                "learn_method_display": METHOD_DISPLAY.get(method, clean_label(method)),
                "level": level,
            }

    result: Dict[str, List[Dict[str, Any]]] = {}
    for generation, moves_by_key in grouped.items():
        result[generation] = sorted(moves_by_key.values(), key=lambda m: (
            m["learn_method_display"],
            m["level"] if m["level"] else 999,
            m["name"],
        ))
    move_generations = [g for g in GENERATION_ORDER if g in result] + sorted(g for g in result if g not in GENERATION_ORDER)
    return result, move_generations


def build_for_pokemon(
    session: "requests.Session",
    pokemon_key: str,
    species: str,
    ability_raw_cache: Dict[str, Dict[str, Any]],
    timeout: int,
    pause: float,
) -> Dict[str, Any]:
    source_key, pokemon_payload = fetch_pokemon_payload_with_fallbacks(session, pokemon_key, species, timeout)

    # Fetch each ability detail once and reuse across every Pokémon.
    for entry in pokemon_payload.get("abilities", []):
        ability_name = entry.get("ability", {}).get("name")
        if ability_name and ability_name not in ability_raw_cache:
            ability_raw_cache[ability_name] = pokeapi_get(session, f"ability/{ability_name}", timeout)
            if pause:
                time.sleep(pause)

    abilities = [summarize_ability_detail(entry, ability_raw_cache) for entry in pokemon_payload.get("abilities", [])]
    moves_by_generation, move_generations = summarize_moves_by_generation(pokemon_payload)
    return {
        "source": "pokeapi-local-cache-build",
        "source_key": source_key,
        "abilities": abilities,
        "moves_by_generation": moves_by_generation,
        "move_generations": move_generations,
    }



def drop_errors_for_key(errors: List[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    return [err for err in errors if err.get("key") != key]


def upsert_error(errors: List[Dict[str, Any]], key: str, species: str, message: str) -> List[Dict[str, Any]]:
    filtered = drop_errors_for_key(errors, key)
    filtered.append({"key": key, "species": species, "error": message, "last_seen": utc_now()})
    return filtered

def build_sharded_cache(args: argparse.Namespace, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Update only selected runtime shards; keep peak memory to one shard."""
    index = load_json(SHARDED_INDEX_PATH, {})
    if not isinstance(index, dict) or not isinstance(index.get('key_to_shard'), dict):
        raise ValueError('Invalid sharded profile index')
    mapping = dict(index['key_to_shard'])
    counts = dict(index.get('shard_counts') or {})
    errors = list(index.get('errors') or [])
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        key = entry['name']
        grouped[key[0].lower() if key[0].isalnum() else 'other'].append(entry)
    session = requests.Session()
    ability_raw_cache: Dict[str, Dict[str, Any]] = {}
    for shard_id, shard_entries in grouped.items():
        path = os.path.join(SHARDED_DETAILS_DIR, f'{shard_id}.json')
        shard = load_json(path, {})
        profiles = shard.get('profiles', {}) if isinstance(shard, dict) else {}
        if not isinstance(profiles, dict):
            raise ValueError(f'Invalid profile shard: {path}')
        changed = False
        for entry in shard_entries:
            key = entry['name']
            species = entry.get('species') or key
            if key in profiles and not args.force:
                continue
            try:
                profiles[key] = build_for_pokemon(session, key, species, ability_raw_cache,
                                                  args.timeout, args.pause)
                mapping[key] = shard_id
                errors = drop_errors_for_key(errors, key)
                changed = True
            except Exception as exc:
                errors = upsert_error(errors, key, species, str(exc))
            if args.pause:
                time.sleep(args.pause)
        if changed:
            save_json(path, {'profiles': profiles})
        counts[shard_id] = len(profiles)
    index.update({'key_to_shard': mapping, 'shard_counts': counts,
                  'profiles_cached': len(mapping), 'errors': errors,
                  'errors_count': len(errors), 'generated_at': utc_now()})
    save_json(SHARDED_INDEX_PATH, index)  # index follows its shard files
    return index


def build_cache(args: argparse.Namespace) -> Dict[str, Any]:
    if requests is None:
        raise SystemExit("The 'requests' package is required. Install requirements.txt first.")
    if not args.online:
        raise SystemExit("Pass --online to fetch and rebuild the local profile cache.")

    processed = load_json(PROCESSED_PATH, [])
    if not isinstance(processed, list):
        raise SystemExit(f"Could not read list from {PROCESSED_PATH}")

    selected_keys = {k.lower() for k in args.only} if args.only else None
    entries = [p for p in processed if p.get("name")]
    if selected_keys:
        entries = [p for p in entries if p.get("name", "").lower() in selected_keys or p.get("species", "").lower() in selected_keys]
    if args.limit:
        entries = entries[:args.limit]

    # Runtime prefers the sharded index. Write there directly when it exists;
    # a newer single-file cache would otherwise be invisible to profile pages.
    if os.path.exists(SHARDED_INDEX_PATH):
        return build_sharded_cache(args, entries)

    existing = load_json(OUTPUT_PATH, {}) if args.resume else {}
    if not isinstance(existing, dict) or not isinstance(existing.get("profiles"), dict):
        existing = {
            "schema_version": "1.0",
            "generated_at": None,
            "source": "PokéAPI REST",
            "profiles": {},
            "ability_raw_cache": {},
            "errors": [],
        }

    profiles: Dict[str, Any] = existing.setdefault("profiles", {})
    ability_raw_cache: Dict[str, Dict[str, Any]] = existing.setdefault("ability_raw_cache", {})
    errors: List[Dict[str, Any]] = existing.setdefault("errors", [])

    session = requests.Session()
    total = len(entries)
    for idx, entry in enumerate(entries, 1):
        key = entry.get("name")
        species = entry.get("species") or key
        if not args.force and key in profiles:
            continue
        try:
            profiles[key] = build_for_pokemon(session, key, species, ability_raw_cache, args.timeout, args.pause)
            errors = drop_errors_for_key(errors, key)
            existing["errors"] = errors
        except Exception as exc:  # pragma: no cover - depends on live API
            errors = upsert_error(errors, key, species, str(exc))
            existing["errors"] = errors
        if idx % args.save_every == 0 or idx == total:
            existing.update({
                "schema_version": "1.0",
                "generated_at": utc_now(),
                "source": "PokéAPI REST summarized for offline runtime use",
                "pokemon_entries_requested": total,
                "profiles_cached": len(profiles),
                "errors_count": len(errors),
            })
            save_json(OUTPUT_PATH, existing)
            print(f"Cached {len(profiles)}/{total} requested Pokémon details...", flush=True)
        if args.pause:
            time.sleep(args.pause)

    # Ability raw responses are useful for resume but not needed at runtime. Keep
    # them by default for incremental rebuilds; --strip-raw removes them.
    existing.update({
        "schema_version": "1.0",
        "generated_at": utc_now(),
        "source": "PokéAPI REST summarized for offline runtime use",
        "pokemon_entries_requested": total,
        "profiles_cached": len(profiles),
        "errors_count": len(errors),
    })
    if args.strip_raw:
        existing.pop("ability_raw_cache", None)
    save_json(OUTPUT_PATH, existing)
    return existing



def load_sharded_profiles(index: Dict[str, Any]) -> Dict[str, Any]:
    """Load all sharded runtime profiles for cache status reporting.

    The Flask app loads shards lazily at runtime, but the maintenance --status
    command needs full coverage counts. Only *.json shard files are considered;
    temporary files such as tmp* are ignored by design.
    """
    profiles: Dict[str, Any] = {}
    shard_counts = index.get("shard_counts", {}) if isinstance(index, dict) else {}
    shard_ids = sorted(shard_counts) or [chr(code) for code in range(ord("a"), ord("z") + 1)]
    for shard_id in shard_ids:
        shard_path = os.path.join(SHARDED_DETAILS_DIR, f"{shard_id}.json")
        shard = load_json(shard_path, {})
        shard_profiles = shard.get("profiles", {}) if isinstance(shard, dict) else {}
        if isinstance(shard_profiles, dict):
            profiles.update(shard_profiles)
    return profiles


def cache_status() -> Dict[str, Any]:
    processed = load_json(PROCESSED_PATH, [])
    keys = [p.get("name") for p in processed if p.get("name")] if isinstance(processed, list) else []

    index = load_json(SHARDED_INDEX_PATH, {})
    if isinstance(index, dict) and isinstance(index.get("key_to_shard"), dict):
        mapping = index['key_to_shard']
        by_shard: Dict[str, List[str]] = defaultdict(list)
        missing = [k for k in keys if k not in mapping]
        for key in keys:
            if key in mapping:
                by_shard[mapping[key]].append(key)
        for shard_id, shard_keys in by_shard.items():
            shard = load_json(os.path.join(SHARDED_DETAILS_DIR, f'{shard_id}.json'), {})
            profiles = shard.get('profiles', {}) if isinstance(shard, dict) else {}
            missing.extend(key for key in shard_keys if key not in profiles)
        missing_set = set(missing)
        missing = [key for key in keys if key in missing_set]
        return {
            "cache_format": "sharded",
            "expected": len(keys),
            "cached": len(keys) - len(missing),
            "missing": len(missing),
            "missing_keys": missing,
            "index_profiles_cached": index.get("profiles_cached"),
            "index_errors_count": index.get("errors_count", 0),
        }

    cache = load_json(OUTPUT_PATH, {})
    profiles = cache.get("profiles", {}) if isinstance(cache, dict) else {}
    missing = [k for k in keys if k not in profiles]
    errors = cache.get("errors", []) if isinstance(cache, dict) else []
    unresolved_errors = [e for e in errors if e.get("key") in missing]
    return {
        "cache_format": "single-file",
        "expected": len(keys),
        "cached": len(profiles),
        "missing": len(missing),
        "missing_keys": missing,
        "stored_errors": len(errors),
        "unresolved_errors": len(unresolved_errors),
        "unresolved_error_keys": [e.get("key") for e in unresolved_errors],
    }

def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build local ability/move details cache for Pokémon profile pages.")
    parser.add_argument("--online", action="store_true", help="Allow network requests to PokéAPI and rebuild the cache.")
    parser.add_argument("--only", nargs="*", default=[], help="Optional Pokémon keys/species to rebuild, e.g. palafin-zero charizard.")
    parser.add_argument("--limit", type=int, default=0, help="Limit entries for a quick test build.")
    parser.add_argument("--timeout", type=int, default=20, help="Request timeout in seconds.")
    parser.add_argument("--pause", type=float, default=0.03, help="Pause between requests to be polite to the API.")
    parser.add_argument("--save-every", type=int, default=25, help="Write progress every N Pokémon.")
    parser.add_argument("--resume", action="store_true", default=True, help="Resume from existing cache. Enabled by default.")
    parser.add_argument("--force", action="store_true", help="Refetch keys that already exist in the cache.")
    parser.add_argument("--strip-raw", action="store_true", help="Remove raw ability cache after build to reduce file size.")
    parser.add_argument("--status", action="store_true", help="Print current cache coverage without fetching anything.")
    parser.add_argument("--retry-missing", action="store_true", help="Fetch only keys missing from the current local cache.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.status:
        print(json.dumps(cache_status(), indent=2))
        return 0

    if args.retry_missing:
        status = cache_status()
        args.only = status.get("missing_keys", [])
        args.online = True
        args.force = True
        if not args.only:
            print(json.dumps(status, indent=2))
            return 0

    cache = build_cache(args)
    print(json.dumps({
        "output_path": OUTPUT_PATH,
        "schema_version": cache.get("schema_version"),
        "generated_at": cache.get("generated_at"),
        "profiles_cached": cache.get("profiles_cached", len(cache.get("profiles", {}))),
        "errors_count": cache.get("errors_count", len(cache.get("errors", []))),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
