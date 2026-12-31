"""CLI entry point for the AntiGravity 10-Agent Team terminal dashboard."""

from __future__ import annotations

import argparse
import os

from .tui import TeamDashboardApp


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Painel de terminal ao vivo para o time de 10 agentes AntiGravity + Prompter."
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Executa em modo demonstração (sem chamar a API Gemini) para testar o painel.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Testa a conexão com o Google Antigravity SDK em texto simples (sem TUI).",
    )
    parser.add_argument(
        "--workspace",
        default=os.getcwd(),
        help="Diretório de trabalho que os agentes vão inspecionar/editar.",
    )
    args = parser.parse_args()

    if args.check:
        import asyncio
        from .team import run_diagnostic_check

        asyncio.run(run_diagnostic_check(args.workspace))
        return

    app = TeamDashboardApp(workspace_dir=args.workspace, demo=args.demo)
    app.run()


if __name__ == "__main__":
    main()
