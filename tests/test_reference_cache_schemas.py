"""Cache dos schemas exportados pelo `novomodelo schema export`.

O cache fica na pasta de estado do usuário, numa subpasta por versão do executável,
e nunca no diretório temporário do sistema, que outras contas da máquina podem
preparar antes.
"""

import subprocess
import tempfile
from pathlib import Path

import pytest

from novomodelo_mcp.adapters import reference as R
from novomodelo_mcp.config import load_settings

from ._fakes import fake_bin


@pytest.fixture
def estado(tmp_path, monkeypatch):
    pasta = tmp_path / "estado"
    monkeypatch.setenv("NOVOMODELO_MCP_STATE_DIR", str(pasta))
    monkeypatch.setenv("NOVOMODELO_MCP_SOLVER_BIN", fake_bin("fake_novomodelo.py"))
    monkeypatch.delenv("NOVOMODELO_MCP_SCHEMAS_DIR", raising=False)
    R._SCHEMA_EXPORT_CACHE.clear()
    yield pasta
    R._SCHEMA_EXPORT_CACHE.clear()


def test_export_vai_para_a_pasta_de_estado(estado):
    out = R._export_schemas(load_settings())

    assert out == str(estado / "schemas" / "9.9.9")
    assert Path(out).is_dir()


def test_export_nao_usa_o_temporario_do_sistema(estado, tmp_path, monkeypatch):
    temporario = tmp_path / "temporario-do-sistema"
    temporario.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporario))

    R._export_schemas(load_settings())

    assert list(temporario.iterdir()) == []


def test_pasta_por_versao_do_executavel(estado, monkeypatch):
    versoes = iter(["v1.0.0", "v2.0.0"])
    monkeypatch.setattr(R, "version_cli", lambda **_: {"status": "ok", "version": next(versoes)})

    primeira = R._export_schemas(load_settings())
    R._SCHEMA_EXPORT_CACHE.clear()
    segunda = R._export_schemas(load_settings())

    assert primeira == str(estado / "schemas" / "1.0.0")
    assert segunda == str(estado / "schemas" / "2.0.0")


def test_versao_com_caractere_de_caminho_nao_exporta(estado, monkeypatch):
    monkeypatch.setattr(
        R, "version_cli", lambda **_: {"status": "ok", "version": "v1.0.0/../../fora"}
    )

    assert R._export_schemas(load_settings()) is None
    assert not (estado / "schemas").exists()


def test_export_com_falha_nao_deixa_pasta(estado, monkeypatch):
    monkeypatch.setattr(R, "_run_schema_export", lambda novomodelo, out: False)

    assert R._export_schemas(load_settings()) is None
    assert list((estado / "schemas").iterdir()) == []


def test_codigo_de_saida_diferente_de_zero_e_falha(monkeypatch, tmp_path):
    def falha(cmd, **_):
        return subprocess.CompletedProcess(cmd, 3, stdout="", stderr="erro")

    monkeypatch.setattr(R.subprocess, "run", falha)

    assert R._run_schema_export("novomodelo", tmp_path) is False


def test_pasta_ja_exportada_por_outro_processo_e_reaproveitada(estado, monkeypatch):
    pronta = estado / "schemas" / "9.9.9"
    pronta.mkdir(parents=True)
    (pronta / "hydros.schema.json").write_text("{}", encoding="utf-8")
    chamadas = []
    monkeypatch.setattr(R, "_run_schema_export", lambda novomodelo, out: chamadas.append(out))

    out = R._export_schemas(load_settings())

    assert out == str(pronta)
    assert chamadas == []
    assert (pronta / "hydros.schema.json").read_text(encoding="utf-8") == "{}"
