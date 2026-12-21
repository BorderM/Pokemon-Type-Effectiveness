# Updating the existing PythonAnywhere site

This project already has a Flask site on PythonAnywhere. These steps update **that existing site**, not create a second web app. Run them after reviewing and merging the PR into `main`.

1. In PythonAnywhere's **Web** tab, note the existing **Source code**, **Working directory**, **Virtualenv**, and **WSGI configuration file** paths. Keep the existing WSGI import/configuration and static-file mapping; this PR does not require changing them. Back up any local edits before updating.
2. Open a PythonAnywhere Bash console and go to the **existing Git checkout** (the directory with `app.py` and `processed_pokemon_cache.json`). Check before pulling:
   ```sh
   pwd
   git status --short
   git remote -v
   git branch --show-current
   ```
   If there are local changes or it is not the expected checkout/branch, stop and resolve that with the maintainer; do not overwrite or reset it.
3. Once PR #4 is merged, update the checkout and its **existing** virtualenv. Substitute the Web-tab virtualenv path rather than guessing it:
   ```sh
   git switch main
   git pull --ff-only origin main
   /path/to/existing/venv/bin/python -m pip install -r requirements-web.txt
   /path/to/existing/venv/bin/python data/build_profile_details_cache.py --status
   ```
   The PR already contains refreshed cache files and profile shards. **Do not run a full upstream cache refresh on the free host** just to deploy it. `requirements-docker.txt` and Gunicorn are for Docker, not this PythonAnywhere site.
4. Hit **Reload** in the PythonAnywhere Web tab. Python caches the processed Pokémon data at startup, so a reload is required. Check the site's error log if the reload fails.
5. Smoke-test the public site: `/pokemon/urshifu-single-strike` should offer Single/Rapid Strike; `/pokemon/chandelure-mega` and `/static/sprites/chandelure-mega.png` should load; `/api/pokemon/info?name=chandelure-mega` should return its form and battle alternatives; the stats and type pages should switch forms. Check at phone width as well.

If the deployed checkout is not Git-based, ask the maintainer for its current deploy procedure rather than copying selected files: the templates, Python code, static data, sprites, and profile shards must stay in sync. For rollback, revert the deployment to the previous known-good commit using the host's normal versioned deployment process and reload; do not delete user data or overwrite local edits.
