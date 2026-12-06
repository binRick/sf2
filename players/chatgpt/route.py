"""Codex CLI arguments shared by every move. The prompt arrives on stdin."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = "gpt-6.2-astra"

DISABLED = (
    "shell_tool", "unified_exec", "view_image", "apps", "plugins", "hooks",
    "code_mode", "code_mode_only", "multi_agent", "multi_agent_v2", "goals",
    "image_generation", "browser_use", "computer_use", "tool_search",
    "tool_suggest", "sleep_tool", "in_app_browser", "shell_snapshot",
    "default_mode_request_user_input", "unbounded_connection_retries",
    "remote_plugin", "remote_control", "incremental_tools", "incremental_tools_legacy",
    "incremental_tools_legacy_gcp", "enable_request_compression",
)


def command():
    args = ["codex", "--no-daemon", "-a", "never", "exec", "--ignore-user-config",
            "--ignore-rules", "--skip-git-repo-check", "--ephemeral", "--json",
            "-s", "read-only", "-m", MODEL]
    for feature in DISABLED:
        args.extend(["--disable", feature])
    for setting in ['model_provider="openai"', 'forced_login_method="chatgpt"',
                    'model_reasoning_effort="low"', 'web_search="disabled"',
                    'tools.update_plan.enabled=false', 'tools.experimental_request_user_input.enabled=false',
                    'project_doc_max_bytes=0', 'mcp_servers={}',
                    f'model_catalog_json="{ROOT / "catalog.json"}"']:
        args.extend(["-c", setting])
    return args


def environment():
    # Carry the account's normal CLI login, without provider/remote overrides.
    keep = ("HOME", "PATH", "USER", "LOGNAME", "LANG", "TMPDIR", "SSL_CERT_FILE",
            "SSL_CERT_DIR", "CODEX_HOME", "SYSTEMROOT")
    return {k: os.environ[k] for k in keep if k in os.environ}
