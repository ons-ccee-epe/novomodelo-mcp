"""Simulação sem `num_scenarios` no config.json (`replay`, `enumerated`, seleção padrão) é avisada.

Sem a contagem, a estimativa não tem o tempo da simulação; o plano diz isso em vez de
contar a simulação como zero cenários.
"""

import json

import pytest

from novomodelo_mcp.adapters.run_plan import build_plan, read_case_params

MACHINE = {"cpu_count": 8, "performance_cpus": None, "ram_bytes": 16 * 1024**3}


def _caso(tmp_path, simulation):
    config = {
        "training": {"selection": {"method": "sampled", "forward_passes": 2}},
        "simulation": simulation,
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (tmp_path / "stages.json").write_text(
        json.dumps({"stages": [{"num_openings": 3}, {"num_openings": 3}]}), encoding="utf-8"
    )
    return read_case_params(str(tmp_path))


def _avisos_de_simulacao(params):
    plan = build_plan(params, MACHINE, None, time_budget_s=900)
    return [w for w in plan["warnings"] if w.startswith("simulação com seleção")]


@pytest.mark.parametrize("selecao", [{"method": "replay"}, {"method": "enumerated"}])
def test_selecao_sem_contagem_e_avisada_com_o_metodo(tmp_path, selecao):
    params = _caso(tmp_path, {"enabled": True, "selection": selecao})
    assert params["simulation_scenarios"] is None
    avisos = _avisos_de_simulacao(params)
    assert len(avisos) == 1 and f"'{selecao['method']}'" in avisos[0]


def test_selecao_ausente_e_avisada_como_padrao(tmp_path):
    avisos = _avisos_de_simulacao(_caso(tmp_path, {"enabled": True}))
    assert len(avisos) == 1 and "'padrão'" in avisos[0]


def test_selecao_amostrada_com_contagem_nao_e_avisada(tmp_path):
    simulation = {"enabled": True, "selection": {"method": "sampled", "num_scenarios": 50}}
    assert _avisos_de_simulacao(_caso(tmp_path, simulation)) == []


def test_simulacao_desligada_nao_e_avisada(tmp_path):
    simulation = {"enabled": False, "selection": {"method": "replay"}}
    assert _avisos_de_simulacao(_caso(tmp_path, simulation)) == []
