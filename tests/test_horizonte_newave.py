"""O horizonte NEWAVE (`study_months`, `post_study_months`) chega ao bridge só quando é dado.

As duas opções existem só no `check newave` e no `convert newave` do bridge; as tools
DECOMP não as recebem (assimetria registrada em `tests/surface.toml`).
"""

import inspect

import pytest
from mcp.server.fastmcp import FastMCP

from novomodelo_mcp.config import load_settings
from novomodelo_mcp.tools import pre_run as pre_run_mod
from novomodelo_mcp.tools.pre_run import register_pre_run

NEWAVE = {
    "bridge_check_newave": {"src": "/tmp/nw"},
    "bridge_convert_newave": {"src": "/tmp/nw", "dst": "/tmp/deck"},
}


def _server(monkeypatch):
    calls = []

    def _spy(argv, **kwargs):
        calls.append(argv)
        return {"status": "ok", "summary": {}, "diagnostics": [], "exit_code": 0}

    monkeypatch.setattr(pre_run_mod, "run_bridge", _spy)
    monkeypatch.delenv("NOVOMODELO_MCP_WORKSPACE", raising=False)
    mcp = FastMCP("t")
    register_pre_run(mcp, load_settings())
    return mcp, calls


def _fn(mcp, name):
    return mcp._tool_manager.get_tool(name).fn


@pytest.mark.parametrize("tool", NEWAVE)
def test_horizonte_dado_chega_ao_bridge(monkeypatch, tool):
    mcp, calls = _server(monkeypatch)
    _fn(mcp, tool)(**NEWAVE[tool], study_months=24, post_study_months=0)
    argv = calls[0]
    assert argv[argv.index("--study-months") + 1] == "24"
    assert argv[argv.index("--post-study-months") + 1] == "0"


@pytest.mark.parametrize("tool", NEWAVE)
def test_sem_horizonte_o_bridge_usa_o_do_deck(monkeypatch, tool):
    mcp, calls = _server(monkeypatch)
    _fn(mcp, tool)(**NEWAVE[tool])
    assert not {"--study-months", "--post-study-months"} & set(calls[0])


@pytest.mark.parametrize("tool", ["bridge_check_decomp", "bridge_convert_decomp"])
def test_tools_decomp_nao_recebem_o_horizonte(monkeypatch, tool):
    mcp, _ = _server(monkeypatch)
    params = set(inspect.signature(_fn(mcp, tool)).parameters)
    assert not {"study_months", "post_study_months"} & params
