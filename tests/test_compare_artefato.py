"""Os três `compare` só anunciam `artifacts.report_dir` quando o bridge terminou com código 0."""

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


OK = {"schema_version": 2, "command": "compare", "status": "ok", "diagnostics": [], "exit_code": 0}
RECUSAS = [("source-run-incomplete", 1), ("case-deck-mismatch", 2)]


@pytest.fixture
def comparar(tmp_path, monkeypatch):
    resposta = {"env": OK}
    monkeypatch.setattr(P, "run_bridge", lambda argv, settings: dict(resposta["env"]))
    cap = _Cap()
    P.register_post_run(cap, dataclasses.replace(load_settings(), workspace=str(tmp_path)))
    return cap.tools, resposta, tmp_path


def _chamar(tools, ws, nome, **kw):
    primeiro, segundo = (
        ("baseline_output", "candidate_output")
        if nome == "bridge_compare_novomodelo"
        else ("newave_dir" if nome == "bridge_compare_newave" else "decomp_dir", "output_dir")
    )
    return tools[nome](**{primeiro: str(ws / "a"), segundo: str(ws / "b"), **kw})


TOOLS = ["bridge_compare_newave", "bridge_compare_decomp", "bridge_compare_novomodelo"]


@pytest.mark.parametrize("nome", TOOLS)
def test_html_com_out_dir_e_saida_zero_devolve_a_pasta_do_relatorio(comparar, nome):
    tools, _, ws = comparar
    out = _chamar(tools, ws, nome, fmt="html", out_dir=str(ws / "rel"))
    assert out["artifacts"] == {"report_dir": str(ws / "rel")}


@pytest.mark.parametrize("nome", TOOLS)
@pytest.mark.parametrize(("codigo", "saida"), RECUSAS)
def test_recusa_do_bridge_nao_anuncia_pasta_sem_relatorio(comparar, nome, codigo, saida):
    tools, resposta, ws = comparar
    diagnostico = {"code": codigo, "severity": "error"}
    resposta["env"] = OK | {"status": "error", "diagnostics": [diagnostico], "exit_code": saida}
    out = _chamar(tools, ws, nome, fmt="html", out_dir=str(ws / "rel"))
    assert out["exit_code"] == saida and out["status"] == "error"
    assert "artifacts" not in out


@pytest.mark.parametrize("nome", TOOLS)
@pytest.mark.parametrize("kw", [{"fmt": "json", "out_dir": "rel"}, {"fmt": "html"}])
def test_sem_html_com_out_dir_nao_ha_artefato(comparar, nome, kw):
    tools, _, ws = comparar
    if "out_dir" in kw:
        kw = {**kw, "out_dir": str(ws / kw["out_dir"])}
    assert "artifacts" not in _chamar(tools, ws, nome, **kw)
