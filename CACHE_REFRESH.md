# Cache maintenance

Run from the repository root in a maintenance environment (not a Flask request):

```sh
python cache_gen.py --refresh-master
python data/build_profile_details_cache.py --retry-missing
python data/build_profile_details_cache.py --status
```

`--refresh-master` explicitly fetches the complete current `/pokemon` list. Without it, `cache_gen.py` uses the saved master. Both modes reuse processed forms by name (including local aliases) and fetch **only missing forms**; they do not update stats/types of existing forms. Check upstream changes to existing forms separately. The master count, unique names, newly fetched stats/types and type damage relations must validate before anything is published. Any fetch/validation failure aborts publication. Root and static processed caches, both form references, compatibility maps and the master are staged before per-file atomic replacement; a crash between replacements is **not** a multi-file transaction, so restart the command if interrupted. Back up tracked data before running a full refresh, review the resulting diff, and restart Flask after deployment (it loads caches at startup).

The profile builder writes directly to the indexed runtime shards when an index exists, rather than producing a newer single-file cache that Flask would ignore. `--retry-missing` updates only missing profiles; use `--online --only <key>` for selected keys or `--online --force --only <key>` to refetch an existing profile. Shard writes are atomic per file and the index is written last. Errors are recorded in the index; inspect `--status` and retry failures. Avoid a full forced profile rebuild on a 512 MB host: online ability/move downloads are slow and upstream rate-limited. No cache refresh or live upstream fetch runs in automated tests.

Some Pokémon have a *named* default form even though their processed key is just the species name (for example `ogerpon` is Teal Mask). The reviewed English display overrides live in `data/generate_form_reference.py` and are applied to existing entries by `cache_gen.py`. When adding new Pokémon, compare the default Pokémon ID and form ID in PokeAPI's `data/v2/csv/pokemon_forms.csv` with the English (`local_language_id=9`) name in `pokemon_form_names.csv`; do **not** infer a default label from sibling slugs. After updating the map, run `python cache_gen.py` and review/commit both processed caches, both form references, and the two compatibility maps. `tests/test_named_base_forms.py` guards the currently verified cases without needing a network request. Keep species names and collapse keys unchanged when only presentation is being corrected.

Offline verification: `python -m pytest tests -q`. Flask `/api/pokemon/info` and `/evolutions` use startup-loaded processed data; they never fetch or persist data on request.
