"""`bridge_export_dessem`: envelopa `novomodelo-bridge export dessem` e repassa o envelope."""

import dataclasses

import pytest

import novomodelo_mcp.tools.post_run as P
from novomodelo_mcp.config import load_settings


class _Cap:
    def __init__(self):
        self.tools = {}

    def tool(self, *a, **k):
        def deco(fn):
            self.tools[fn.__name__] = fn
            return fn

        return deco


ENVELOPE_OK = {
    "schema_version": 2,
    "command": "export dessem",
    "status": "ok",
    "summary": {"output_dir": "caso/dessem_fcf", "revision": "rv2"},
    "diagnostics": [],
    "exit_code": 0,
}


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    chamadas = []
    resposta = {"env": ENVELOPE_OK}
    monkeypatch.setattr(
        P, "run_bridge", lambda argv, settings: chamadas.append(argv) or dict(resposta["env"])
    )

    def export(allow_force=False):
        cap = _Cap()
        settings = dataclasses.replace(
            load_settings(), workspace=str(tmp_path), allow_force=allow_force
        )
        P.register_post_run(cap, settings)
        return cap.tools["bridge_export_dessem"]

    return export, chamadas, resposta, tmp_path


def test_monta_o_argv_so_com_o_que_foi_pedido(ambiente):
    export, chamadas, _, ws = ambiente
    export()(str(ws / "deck"), str(ws / "caso"))
    assert chamadas == [["export", "dessem", str(ws / "deck"), str(ws / "caso")]]


def test_cada_opcao_vira_a_flag_do_bridge(ambiente):
    export, chamadas, _, ws = ambiente
    export(allow_force=True)(
        str(ws / "deck"),
        str(ws / "caso"),
        output_dir=str(ws / "saida"),
        force=True,
        include_terminal=True,
        audit_csv=True,
    )
    argv = chamadas[0]
    assert argv[:4] == ["export", "dessem", str(ws / "deck"), str(ws / "caso")]
    assert argv[argv.index("--output") + 1] == str(ws / "saida")
    assert {"--force", "--include-terminal", "--audit-csv"} <= set(argv)


@pytest.mark.parametrize("fora", ["decomp_dir", "case_dir", "output_dir"])
def test_guard_recusa_cada_caminho_fora_da_pasta_de_trabalho(ambiente, tmp_path_factory, fora):
    export, chamadas, _, ws = ambiente
    caminhos = {
        "decomp_dir": str(ws / "deck"),
        "case_dir": str(ws / "caso"),
        "output_dir": str(ws / "saida"),
    }
    caminhos[fora] = str(tmp_path_factory.mktemp("fora") / "x")
    env = export()(**caminhos)
    assert env["status"] == "error"
    assert chamadas == []


def test_force_sem_allow_force_e_recusado(ambiente):
    export, chamadas, _, ws = ambiente
    env = export(allow_force=False)(str(ws / "deck"), str(ws / "caso"), force=True)
    assert env["status"] == "error" and env["exit_code"] == 13
    assert chamadas == []


def test_envelope_do_bridge_e_repassado(ambiente):
    export, _, _, ws = ambiente
    env = export()(str(ws / "deck"), str(ws / "caso"))
    assert env["status"] == "ok"
    assert env["command"] == "export dessem"
    assert env["summary"]["revision"] == "rv2"


def test_saida_ja_existente_volta_como_erro_do_bridge(ambiente):
    export, _, resposta, ws = ambiente
    resposta["env"] = {
        "schema_version": 2,
        "command": "export dessem",
        "status": "error",
        "summary": {},
        "diagnostics": [
            {
                "code": "output-exists",
                "severity": "error",
                "summary": "a pasta de saída já tem os arquivos",
                "remediation": "Pass --force to overwrite, or choose another output directory.",
            }
        ],
        "exit_code": 1,
    }
    env = export()(str(ws / "deck"), str(ws / "caso"))
    assert env["status"] == "error" and env["exit_code"] == 1
    assert env["diagnostics"][0]["code"] == "output-exists"


def test_falha_de_transporte_vira_envelope(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVOMODELO_MCP_BRIDGE_BIN", str(tmp_path / "nao-existe"))
    cap = _Cap()
    P.register_post_run(cap, dataclasses.replace(load_settings(), workspace=str(tmp_path)))
    env = cap.tools["bridge_export_dessem"](str(tmp_path / "deck"), str(tmp_path / "caso"))
    assert env["status"] == "error" and env["exit_code"] == 127
