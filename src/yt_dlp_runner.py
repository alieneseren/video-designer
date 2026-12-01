"""
Backward-compatibility bridge re-exporting YtDlpRunner from core.yt_dlp_runner.
"""
from core.yt_dlp_runner import (
    YtDlpRunner,
    YtDlpHardenedRunner,
    resolve_yt_dlp_command,
    find_cookies_file,
    check_and_update_yt_dlp,
    update_yt_dlp,
    get_random_user_agent,
    DESKTOP_UA_POOL,
    USER_AGENTS,
)

__all__ = [
    "YtDlpRunner",
    "YtDlpHardenedRunner",
    "resolve_yt_dlp_command",
    "find_cookies_file",
    "check_and_update_yt_dlp",
    "update_yt_dlp",
    "get_random_user_agent",
    "DESKTOP_UA_POOL",
    "USER_AGENTS",
]
