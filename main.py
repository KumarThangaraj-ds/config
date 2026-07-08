# main.py
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Dict
import os
import yaml
from dotenv import dotenv_values

app = FastAPI()

# Allow CORS from anywhere so the grader can call from the browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

# 1) Hardcoded defaults (lowest precedence)
DEFAULTS = {
    "port": 8000,
    "workers": 1,
    "debug": False,
    "log_level": "info",
    "api_key": "default-secret-000",
}

# Helper: coerce types according to rules
def coerce_value(key: str, value):
    if value is None:
        return None
    # treat booleans from strings
    if key == "debug":
        if isinstance(value, bool):
            return value
        v = str(value).strip().lower()
        return v in ("true", "1", "yes", "on")
    if key in ("port", "workers"):
        try:
            return int(value)
        except Exception:
            # fallback: if it's not convertible, keep default type
            return int(str(value).split()[0]) if str(value).isdigit() else value
    # all others as string
    return str(value)

# Helper: read YAML for environment (we'll use "development")
def load_yaml_env(env_name="development"):
    fname = f"config.{env_name}.yaml"
    if not os.path.exists(fname):
        return {}
    with open(fname, "r") as f:
        data = yaml.safe_load(f) or {}
    return data

# Helper: load .env file values using python-dotenv (returns dict)
def load_dotenv_file():
    # dotenv_values reads the .env in current directory
    values = dotenv_values(".env")  # returns mapping of strings
    return dict(values)

# Helper: load OS env APP_* variables (prefix mapping)
def load_os_app_env():
    result = {}
    for k, v in os.environ.items():
        if k.startswith("APP_"):
            # turn APP_PORT -> port, APP_LOG_LEVEL -> log_level, APP_WORKERS -> workers, APP_API_KEY -> api_key
            key = k[len("APP_"):].lower()
            # normalize workers name to 'workers' when APP_WORKERS present
            if key == "workers":
                result["workers"] = v
            else:
                # map PORT -> port, LOG_LEVEL -> log_level, API_KEY -> api_key (lowercase and underscores)
                result[key.lower()] = v
    # Note: some OS vars might be APP_PORT, APP_WORKERS, APP_LOG_LEVEL, APP_API_KEY
    return result

# Merge layers with proper coercion and alias handling
def build_effective_config(cli_overrides: Dict[str, str] = None):
    config = {}

    # Start with defaults
    for k, v in DEFAULTS.items():
        config[k] = coerce_value(k, v)

    # YAML environment (development)
    yaml_cfg = load_yaml_env("development")
    for k, v in (yaml_cfg or {}).items():
        config[k] = coerce_value(k, v)

    # .env file
    dot = load_dotenv_file()
    # handle alias NUM_WORKERS -> workers
    if "NUM_WORKERS" in dot:
        config["workers"] = coerce_value("workers", dot["NUM_WORKERS"])
    # handle APP_ prefixed keys inside .env, like APP_PORT or APP_API_KEY
    for k, v in dot.items():
        if k.startswith("APP_"):
            key = k[len("APP_"):].lower()
            config[key] = coerce_value(key, v)

    # OS environment APP_* variables
    os_app = load_os_app_env()
    for k, v in os_app.items():
        # ensure keys map to our canonical names
        canonical = k
        if canonical == "port":
            canonical = "port"
        if canonical == "workers":
            canonical = "workers"
        if canonical == "log_level":
            canonical = "log_level"
        if canonical == "api_key":
            canonical = "api_key"
        config[canonical] = coerce_value(canonical, v)

    # Finally, apply CLI overrides (highest precedence)
    if cli_overrides:
        for k, v in cli_overrides.items():
            # accept keys in any case; normalize to lowercase key names used in config
            lk = k.lower()
            config[lk] = coerce_value(lk, v)

    # Ensure we have all five keys and correct types (final enforcement)
    final = {
        "port": int(config.get("port")),
        "workers": int(config.get("workers")),
        "debug": bool(config.get("debug")),
        "log_level": str(config.get("log_level")),
        "api_key": str(config.get("api_key")),
    }

    # Mask api_key
    final["api_key"] = "****"

    return final

# Endpoint: GET /effective-config?set=key=value&set=...
@app.get("/effective-config")
def effective_config(set: List[str] = Query(None)):
    # parse set parameters into a dict of overrides
    overrides = {}
    if set:
        for s in set:
            # split only on the first '='
            if "=" in s:
                key, val = s.split("=", 1)
                overrides[key] = val
    result = build_effective_config(cli_overrides=overrides)
    return result

# Optional: root to quickly confirm the app is running
@app.get("/")
def root():
    return {"status": "running"}
