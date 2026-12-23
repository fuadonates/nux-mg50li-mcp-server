"""The Spanish quick guide must match the code both ways (every MCP tool and CLI
command, and nothing that no longer exists), and relative doc links must resolve."""

import asyncio
import re
from pathlib import Path

from nux_mg50_mcp.cli import parser
from nux_mg50_mcp.driver import MockDriver
from nux_mg50_mcp.server import create_server

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "GUIA-RAPIDA-es.md"


def _tools() -> set[str]:
    return {t.name for t in asyncio.run(create_server(MockDriver()).list_tools())}


def _commands() -> set[str]:
    subs = next(a for a in parser()._actions if a.dest == "command")
    return set(subs.choices)


def test_guide_names_every_tool_and_only_real_ones():
    text = GUIDE.read_text("utf-8")
    named = set(re.findall(r"`(nux_\w+)`", text))
    tools = _tools()
    assert sorted(tools - named) == []
    assert sorted(named - tools) == []


def test_guide_names_every_cli_command_and_only_real_ones():
    text = GUIDE.read_text("utf-8")
    named = set(re.findall(r"nux-mg50 ([a-z][a-z-]*)", text))
    commands = _commands()
    assert sorted(commands - named) == []
    assert sorted(named - commands) == []


def test_relative_links_resolve():
    broken = []
    for doc in (GUIDE, ROOT / "docs" / "WINDOWS-es.md", ROOT / "README.md"):
        for link in re.findall(r"\]\(([^)#]+)\)", doc.read_text("utf-8")):
            if "://" in link:
                continue
            if not (doc.parent / link).exists():
                broken.append(f"{doc.name}: {link}")
    assert broken == []
