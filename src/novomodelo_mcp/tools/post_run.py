"""Ferramentas de pós-rodada: comparação de casos, exportação e visualização (dashboard).

Cada função envelopa um subcomando de CLI existente. Zero regra de negócio.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from ..adapters.bridge import run_bridge
from ..adapters.envelope import error
from ..adapters.paths import ensure_in_workspace
from ..config import Settings
from .annotations import WRITES
from .shaping import attach_artifact, cap_bridge_envelope

#: Vocabulário do `--format` do bridge, publicado como `enum` no schema da tool.
FormatoCompare = Literal["console", "html", "csv", "parquet", "json", "all"]


def _tolerance_type_error(tolerance) -> dict[str, Any] | None:
    if tolerance is None or (
        isinstance(tolerance, (int, float)) and not isinstance(tolerance, bool)
    ):
        return None
    return error(2, "tolerance deve ser número", f"recebido: {tolerance!r}")


def _compare(
    kind: str,
    first: str,
    second: str,
    tolerance,
    fmt,
    out_dir,
    settings: Settings,
    extra: tuple[str, ...] = (),
) -> dict[str, Any]:
    argv = ["compare", kind, first, second, *extra]
    if tolerance is not None:
        argv += ["--tolerance", str(tolerance)]
    if fmt:
        argv += ["--format", fmt]
    if out_dir:
        argv += ["--out-dir", out_dir]
    env = run_bridge(argv, settings=settings)
    if fmt == "html" and out_dir and env.get("exit_code") == 0:
        attach_artifact(env, "report_dir", out_dir)
    return cap_bridge_envelope(env, settings)


def register_post_run(mcp, settings: Settings) -> None:
    """Registra as tools de pós-rodada no servidor `mcp`."""

    @mcp.tool(annotations=WRITES)
    def bridge_compare_newave(
        newave_dir: str,
        output_dir: str,
        tolerance: float | None = None,
        fmt: FormatoCompare = "json",
        out_dir: str | None = None,
    ) -> dict[str, Any]:
        """Compara resultados de uma rodada NEWAVE contra a saída Novomodelo convertida.

        `newave_dir`: pasta do caso NEWAVE (com os resultados dele).
        `output_dir`: pasta de SAÍDA do `novomodelo run` do caso convertido
        (a que contém `training/` e `simulation/`), não a pasta do caso.
        `fmt="html"` + `out_dir` geram um relatório multi-aba (custo, sistema,
        balanço energético, rede, convergência, performance, plantas, FPHA);
        o caminho volta em `artifacts.report_dir`. Um formato por chamada; para
        vários, uma chamada por formato. O veredito de aderência está no envelope
        (`status`/`diagnostics`), e o código de saída é 0 mesmo com divergência. Uma
        recusa sai com 1 (`source-run-incomplete`: a fonte não deixou resultados) ou 2
        (`case-deck-mismatch`: o caso não é o do deck, ou a saída é de outra conversão
        do caso) e `status: error`, sem `artifacts.report_dir`.
        """
        if err := ensure_in_workspace(newave_dir, output_dir, out_dir, settings=settings):
            return err
        if err := _tolerance_type_error(tolerance):
            return err
        return _compare("newave", newave_dir, output_dir, tolerance, fmt, out_dir, settings)

    @mcp.tool(annotations=WRITES)
    def bridge_compare_decomp(
        decomp_dir: str,
        output_dir: str,
        tolerance: float | None = None,
        fmt: FormatoCompare = "json",
        out_dir: str | None = None,
    ) -> dict[str, Any]:
        """Compara uma rodada DECOMP contra a saída Novomodelo convertida.

        `decomp_dir`: pasta da revisão DECOMP (com os resultados dele).
        `output_dir`: pasta de SAÍDA do `novomodelo run` do caso convertido.
        Como `bridge_compare_newave` (um formato por chamada; para vários, uma
        chamada por formato); o relatório HTML acrescenta seções de REE,
        restrições e evaporação.
        """
        if err := ensure_in_workspace(decomp_dir, output_dir, out_dir, settings=settings):
            return err
        if err := _tolerance_type_error(tolerance):
            return err
        return _compare("decomp", decomp_dir, output_dir, tolerance, fmt, out_dir, settings)

    @mcp.tool(annotations=WRITES)
    def bridge_compare_novomodelo(
        baseline_output: str,
        candidate_output: str,
        baseline_label: str | None = None,
        candidate_label: str | None = None,
        tolerance: float | None = None,
        fmt: FormatoCompare = "json",
        out_dir: str | None = None,
    ) -> dict[str, Any]:
        """Compara duas rodadas do Novomodelo, da mesma versão ou de versões diferentes.

        `baseline_output` (a base) e `candidate_output` (a candidata): pastas de SAÍDA
        de cada `novomodelo run` (as que contêm `training/` e `simulation/`), não as
        pastas dos casos. Não tem trilha NEWAVE/DECOMP: serve, por exemplo, para ver o
        que muda ao rodar o mesmo caso numa versão nova. `baseline_label` e
        `candidate_label` nomeiam as rodadas no relatório. Sem `out_dir`, os artefatos
        vão para `<candidate_output>/version_comparison_artifacts/`. Um formato por
        chamada, como no `bridge_compare_newave`; o veredito está no envelope
        (`status`/`diagnostics`), e uma recusa (`case-deck-mismatch`: a saída é de outra
        conversão do caso) sai com 2 e `status: error`.
        """
        if err := ensure_in_workspace(
            baseline_output, candidate_output, out_dir, settings=settings
        ):
            return err
        if err := _tolerance_type_error(tolerance):
            return err
        labels: tuple[str, ...] = ()
        if baseline_label is not None:
            labels += ("--baseline-label", baseline_label)
        if candidate_label is not None:
            labels += ("--candidate-label", candidate_label)
        return _compare(
            "novomodelo",
            baseline_output,
            candidate_output,
            tolerance,
            fmt,
            out_dir,
            settings,
            labels,
        )

    @mcp.tool(annotations=WRITES)
    def bridge_export_dessem(
        decomp_dir: str,
        case_dir: str,
        output_dir: str | None = None,
        force: bool = False,
        include_terminal: bool = False,
        audit_csv: bool = False,
    ) -> dict[str, Any]:
        """Exporta a política (FCF) de um caso resolvido para os cortes do DESSEM.

        Envelopa `novomodelo-bridge export dessem`, que grava `mapcut` e `cortdeco` com a
        extensão da revisão do deck. `decomp_dir`: o deck DECOMP de que o caso foi
        convertido (só DECOMP: não há exportação a partir de NEWAVE). `case_dir`: a pasta
        do caso resolvido. `output_dir`: padrão `<case_dir>/dessem_fcf/`. `force`
        sobrescreve os arquivos de uma exportação anterior (exige
        NOVOMODELO_MCP_ALLOW_FORCE=1). `include_terminal` e `audit_csv` gravam os CSV de
        auditoria do bridge (`eco/`, `content/`). Os avisos sobre os campos que a política
        não tem e o DESSEM recebe zerados vêm em `diagnostics`.
        """
        if err := ensure_in_workspace(decomp_dir, case_dir, output_dir, settings=settings):
            return err
        if force and not settings.allow_force:
            return error(
                13,
                "force=True desabilitado",
                "o export com force sobrescreve os arquivos de uma exportação anterior; "
                "defina NOVOMODELO_MCP_ALLOW_FORCE=1 para permitir",
            )
        argv = ["export", "dessem", decomp_dir, case_dir]
        if output_dir:
            argv += ["--output", output_dir]
        if force:
            argv.append("--force")
        if include_terminal:
            argv.append("--include-terminal")
        if audit_csv:
            argv.append("--audit-csv")
        env = run_bridge(argv, settings=settings)
        if env.get("exit_code") == 0:
            attach_artifact(env, "dessem_dir", output_dir or str(Path(case_dir) / "dessem_fcf"))
        return cap_bridge_envelope(env, settings)

    @mcp.tool(annotations=WRITES)
    def bridge_dashboard(case_dir: str, output: str | None = None) -> dict[str, Any]:
        """Gera um dashboard HTML interativo a partir de resultados do Novomodelo.

        `case_dir`: pasta do CASO (a que contém `output/`), como no bridge.
        `output`: caminho do ARQUIVO HTML (padrão `<case_dir>/dashboard.html`); a
        pasta precisa existir. O caminho volta em `artifacts.dashboard`, e o parquet de
        indicadores de vazão, gravado ao lado do HTML, em `summary.inflow_indicators`.
        Nunca devolve o HTML inteiro — apenas metadados e caminho.
        """
        if err := ensure_in_workspace(case_dir, output, settings=settings):
            return err
        argv = ["dashboard", case_dir]
        if output:
            argv += ["--output", output]
        env = run_bridge(argv, settings=settings)
        if env.get("exit_code") == 0:
            attach_artifact(env, "dashboard", output or str(Path(case_dir) / "dashboard.html"))
        return cap_bridge_envelope(env, settings)
