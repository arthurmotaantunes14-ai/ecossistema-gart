"""Real-time Textual terminal dashboard for the 10-agent AntiGravity team."""

from __future__ import annotations

import asyncio
import json
from typing import ClassVar

from rich.panel import Panel
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Header, Input, RichLog, Static

from .models import ROSTER_BY_ID, TEAM_ROSTER, AgentRuntimeState, AgentState, TeamEvent
from .team import AntigravityTeam, has_gemini_api_key

STATE_STYLES: dict[AgentState, tuple[str, str]] = {
    AgentState.IDLE: ("dim white", "IDLE"),
    AgentState.ENHANCING: ("bold magenta", "MELHORANDO"),
    AgentState.THINKING: ("bold cyan", "PENSANDO"),
    AgentState.WORKING: ("bold yellow", "TRABALHANDO"),
    AgentState.TOOL: ("bold blue", "FERRAMENTA"),
    AgentState.DONE: ("bold green", "CONCLUÍDO"),
    AgentState.ERROR: ("bold red", "ERRO"),
}


class TeamDashboardApp(App[None]):
    """Terminalzinho ao vivo para acompanhar os 10 agentes e enviar pedidos curtos ao Prompter."""

    CSS = """
    Screen {
        layout: vertical;
        background: #0d1117;
        color: #e6edf3;
    }

    #status-bar {
        height: 3;
        padding: 0 2;
        background: #161b22;
        border-bottom: solid #30363d;
        content-align: left middle;
    }

    #main-split {
        height: 1fr;
    }

    #agents-pane {
        width: 44%;
        border-right: solid #30363d;
        padding: 0 1;
    }

    #agents-title, #prompter-title, #logs-title {
        height: 2;
        padding: 0 1;
        background: #161b22;
        color: #79c0ff;
        text-style: bold;
        content-align: left middle;
    }

    #agents-table {
        height: 1fr;
        background: #0d1117;
    }

    #right-pane {
        width: 56%;
    }

    #prompter-log {
        height: 38%;
        border-bottom: solid #30363d;
        background: #0d1117;
        padding: 0 1;
    }

    #activity-log {
        height: 1fr;
        background: #0d1117;
        padding: 0 1;
    }

    #prompt-input {
        dock: bottom;
        margin: 0 1 1 1;
        border: tall #58a6ff;
        background: #161b22;
    }
    """

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("f1", "show_all_logs", "Mostrar Todos"),
        Binding("f2", "clear_logs", "Limpar Logs"),
        Binding("f3", "open_cowork_folder", "Abrir Co-Work"),
        Binding("f4", "list_folders", "Ver Pastas"),
        Binding("ctrl+c", "quit", "Sair"),
    ]

    def __init__(self, workspace_dir: str | None = None, demo: bool = False) -> None:
        super().__init__()
        self.workspace_dir = workspace_dir
        self.demo = demo
        self.runtime: dict[str, AgentRuntimeState] = {
            p.id: AgentRuntimeState(profile=p) for p in TEAM_ROSTER
        }
        self.selected_agent_id: str | None = None
        self.team = AntigravityTeam(
            on_event=self._on_team_event,
            workspace_dir=workspace_dir,
            demo=demo,
        )

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(id="status-bar")
        with Horizontal(id="main-split"):
            with Vertical(id="agents-pane"):
                yield Static("🤖 Time AntiGravity (10 Agentes) — clique para filtrar", id="agents-title")
                yield DataTable(id="agents-table", cursor_type="row")
            with Vertical(id="right-pane"):
                yield Static("✨ Prompter (Input Curto → Prompt Melhorado)", id="prompter-title")
                yield RichLog(id="prompter-log", wrap=True, markup=True)
                yield Static("📡 Atividade Ao Vivo dos Agentes [Filtro: TODOS]", id="logs-title")
                yield RichLog(id="activity-log", wrap=True, markup=True)
        yield Input(
            placeholder="Pedido curto pro Prompter... ou /pasta <caminho>, /mcp, /abrir <app|url>, /ajuda",
            id="prompt-input",
        )
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#agents-table", DataTable)
        table.add_column("#", key="idx")
        table.add_column("Agente", key="agent")
        table.add_column("Status", key="Status")
        table.add_column("O que está fazendo", key="O que está fazendo")
        table.add_column("Tokens", key="Tokens")
        for p in TEAM_ROSTER:
            rt = self.runtime[p.id]
            style, label = STATE_STYLES[rt.state]
            table.add_row(
                f"{p.index:02d}",
                f"{p.emoji} {p.name}",
                Text(label, style=style),
                rt.activity,
                "0",
                key=p.id,
            )

        self._refresh_status_bar()
        prompter_log = self.query_one("#prompter-log", RichLog)
        if self.demo:
            prompter_log.write(
                "[bold yellow]MODO DEMO ativo[/] — simulando os 10 agentes sem chamar a API. "
                "Para usar o Gemini real, configure GEMINI_API_KEY e rode sem --demo."
            )
        elif not has_gemini_api_key():
            prompter_log.write(
                "[bold red]GEMINI_API_KEY não configurada.[/]\n"
                "Crie uma chave em: [underline cyan]https://aistudio.google.com/app/api-keys[/]\n"
                "Depois execute: [bold]export GEMINI_API_KEY=sua_chave[/] (ou rode com [bold]--demo[/])."
            )
        else:
            prompter_log.write(
                "[bold green]Conectado ao Google Antigravity SDK![/] "
                "Digite um pedido curto abaixo que o Prompter melhora e envia pro time."
            )

        self.query_one("#prompt-input", Input).focus()

    def _refresh_status_bar(self) -> None:
        from .mcp_config import build_mcp_servers

        active = sum(
            1
            for rt in self.runtime.values()
            if rt.state in (AgentState.ENHANCING, AgentState.THINKING, AgentState.WORKING, AgentState.TOOL)
        )
        total_tokens = sum(rt.tokens for rt in self.runtime.values())
        mcp_count = len(build_mcp_servers())
        folders_count = len(self.team.authorized_folders)
        mode = "[bold yellow]DEMO[/]" if self.demo else "[bold green]LIVE[/]"
        perm = "[bold green]AUTO[/]" if self.team.auto_approve_all else "[bold yellow]PEDIR[/]"
        chat_name = self.team.history.current_chat
        bar = self.query_one("#status-bar", Static)
        bar.update(
            f"{mode} | Chat: [bold cyan]{chat_name}[/] | Ativos: [bold cyan]{active}/10[/] | "
            f"Permissão: {perm} | MCPs: [bold blue]{mcp_count}[/] | Pastas: [bold green]{folders_count}[/] | "
            f"Tokens: [bold magenta]{total_tokens}[/]"
        )

    def _update_table_row(self, agent_id: str) -> None:
        rt = self.runtime[agent_id]
        table = self.query_one("#agents-table", DataTable)
        style, label = STATE_STYLES[rt.state]
        activity_short = rt.activity.replace("\n", " ")[:48]
        table.update_cell(agent_id, "Status", Text(label, style=style))
        table.update_cell(agent_id, "O que está fazendo", activity_short)
        table.update_cell(agent_id, "Tokens", str(rt.tokens))
        self._refresh_status_bar()

    def _on_team_event(self, event: TeamEvent) -> None:
        """Called from async tasks; safely schedules UI update."""
        self._handle_event(event)

    def _handle_event(self, event: TeamEvent) -> None:
        rt = self.runtime.get(event.agent_id)
        if rt is None:
            return

        if event.state is not None:
            rt.state = event.state
        if event.tokens is not None:
            rt.tokens += event.tokens

        if event.kind in ("status", "tool"):
            rt.activity = event.message
        elif event.kind == "permission":
            rt.activity = "🔐 Aguardando sua permissão..."
        elif event.kind == "thought":
            rt.activity = f"💭 {event.message}"
        elif event.kind == "output":
            rt.activity = "Resposta entregue"
            rt.last_output = event.message
        elif event.kind == "error":
            rt.activity = f"Erro: {event.message[:40]}"

        self._update_table_row(event.agent_id)

        if event.kind == "prompter_plan":
            self._render_prompter_plan(event.message)
            return

        if event.kind != "permission" and self.selected_agent_id and self.selected_agent_id != event.agent_id:
            return

        activity_log = self.query_one("#activity-log", RichLog)
        p = rt.profile
        prefix = f"[dim]{event.timestamp}[/] {p.emoji} [bold]{p.name}[/]"
        if event.kind == "permission":
            activity_log.write(
                Panel(
                    event.message,
                    title=f"🔐 Permissão Necessária ({p.name})",
                    border_style="bold yellow",
                )
            )
        elif event.kind == "thought":
            activity_log.write(f"{prefix} [cyan]💭 {event.message}[/]")
        elif event.kind == "tool":
            activity_log.write(f"{prefix} [blue]🔧 {event.message}[/]")
        elif event.kind == "error":
            activity_log.write(f"{prefix} [bold red]❌ {event.message}[/]")
        elif event.kind == "output":
            activity_log.write(
                Panel(
                    event.message,
                    title=f"{p.emoji} {p.name} ({p.role})",
                    border_style="green",
                )
            )
        else:
            activity_log.write(f"{prefix} [dim]{event.message}[/]")

    def _render_prompter_plan(self, raw_json: str) -> None:
        prompter_log = self.query_one("#prompter-log", RichLog)
        try:
            plan = json.loads(raw_json)
        except json.JSONDecodeError:
            prompter_log.write(raw_json)
            return

        targets = ", ".join(
            f"{ROSTER_BY_ID[d['agent_id']].emoji} {ROSTER_BY_ID[d['agent_id']].name}"
            for d in plan.get("dispatches", [])
            if d.get("agent_id") in ROSTER_BY_ID
        )
        prompter_log.write(
            Panel(
                f"[bold cyan]Resumo:[/] {plan.get('summary_pt', '')}\n\n"
                f"[bold magenta]Prompt Melhorado:[/]\n{plan.get('enhanced_prompt', '')}\n\n"
                f"[bold green]Enviado para:[/] {targets}",
                title="✨ Prompter → Time AntiGravity",
                border_style="magenta",
            )
        )

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        short_text = event.value.strip()
        if not short_text:
            return
        event.input.value = ""

        if short_text.startswith("/"):
            self._handle_slash_command(short_text)
            return

        prompter_log = self.query_one("#prompter-log", RichLog)
        prompter_log.write(f"\n[bold white]Você (input curto):[/] {short_text}")
        asyncio.create_task(self.team.submit_user_input(short_text))

    def _replay_current_chat(self) -> None:
        prompter_log = self.query_one("#prompter-log", RichLog)
        activity_log = self.query_one("#activity-log", RichLog)
        prompter_log.clear()
        activity_log.clear()
        msgs = self.team.history.messages
        if not msgs:
            prompter_log.write(
                f"[dim]Chat '{self.team.history.current_chat}' vazio. Digite seu pedido curto abaixo![/]"
            )
            return
        prompter_log.write(
            f"[bold cyan]📜 Histórico do chat '{self.team.history.current_chat}' ({len(msgs)} mensagens):[/]"
        )
        for m in msgs[-15:]:
            role = m.get("role")
            author = m.get("author", "")
            text = str(m.get("text", ""))
            ts = m.get("timestamp", "")
            if role == "user":
                prompter_log.write(f"[dim]{ts}[/] [bold white]Você:[/] {text}")
            elif role == "prompter":
                prompter_log.write(f"[dim]{ts}[/] [magenta]✨ Prompter:[/] {text[:220]}")
            else:
                activity_log.write(f"[dim]{ts}[/] [green]{author}:[/] {text[:300]}")

    def _handle_slash_command(self, cmd: str) -> None:
        from .cowork import open_path_on_screen
        from .history import save_api_key_to_env
        from .mcp_config import add_http_mcp, add_stdio_mcp, enable_github_mcp, load_mcp_raw

        activity_log = self.query_one("#activity-log", RichLog)
        parts = cmd.split()
        op = parts[0].lower()

        if op == "/ajuda":
            activity_log.write(
                Panel(
                    "[bold cyan]/api SUA_CHAVE[/] — salva sua chave Gemini no .env (não precisa colar de novo!)\n"
                    "[bold cyan]/chats[/] — lista todas as conversas salvas\n"
                    "[bold cyan]/chat <nome>[/] — troca para outro chat (com histórico)\n"
                    "[bold cyan]/novo [nome][/] — cria um chat novo mantendo os antigos salvos\n"
                    "[bold cyan]/sim[/] | [bold cyan]/sempre[/] | [bold cyan]/nao[/] — responde pedido de permissão\n"
                    "[bold cyan]/auto[/] — ativa/desativa permissão direta para tudo\n"
                    "[bold cyan]/pasta[/] | [bold cyan]/pasta C:\\caminho[/] — vê/autoriza pastas\n"
                    "[bold cyan]/abrir <app|arquivo|url>[/] — abre aplicativo ou site na tela\n"
                    "[bold cyan]/mcp[/] | [bold cyan]/mcp github [token][/] — conectores MCP",
                    title="💡 Comandos Rápidos",
                    border_style="cyan",
                )
            )
            return

        if op == "/api":
            if len(parts) < 2:
                activity_log.write("[red]Use: /api SUA_CHAVE_AQUI[/]")
                return
            env_path = save_api_key_to_env(parts[1], self.workspace_dir)
            activity_log.write(
                f"[bold green]🔑 Chave salva em {env_path}! Da próxima vez não precisa digitar `set GEMINI_API_KEY`.[/]"
            )
            return

        if op in ("/sim", "/sempre", "/nao"):
            msg = self.team.resolve_permission(op.lstrip("/"))
            activity_log.write(f"[bold yellow]🔐 {msg}[/]")
            return

        if op == "/auto":
            self.team.auto_approve_all = not self.team.auto_approve_all
            estado = "ATIVADA (permissão direta)" if self.team.auto_approve_all else "DESATIVADA (vai pedir confirmação)"
            activity_log.write(f"[bold yellow]🔐 Permissão automática: {estado}[/]")
            self._refresh_status_bar()
            return

        if op == "/chats":
            chats = self.team.history.list_chats()
            lines = [
                f"• [bold cyan]{c}[/]" + (" [green](atual)[/]" if c == self.team.history.current_chat else "")
                for c in chats
            ]
            activity_log.write(
                Panel("\n".join(lines), title="💬 Conversas Salvas (/chat nome)", border_style="cyan")
            )
            return

        if op in ("/chat", "/novo"):
            if len(parts) < 2:
                from datetime import datetime
                target_chat = f"chat_{datetime.now().strftime('%H%M%S')}" if op == "/novo" else "principal"
            else:
                target_chat = parts[1]
            self.team.history.switch_chat(target_chat)
            self._replay_current_chat()
            self._refresh_status_bar()
            return

        if op == "/pasta":
            arg = cmd[len("/pasta"):].strip().strip('"')
            if not arg:
                self.action_list_folders()
                return
            ok, msg = self.team.authorize_folder(arg)
            style = "green" if ok else "red"
            activity_log.write(
                Panel(msg, title=f"📁 Pasta {'Autorizada' if ok else 'Erro'}", border_style=style)
            )
            self._refresh_status_bar()
            return

        if op == "/abrir":
            target = cmd[len("/abrir"):].strip().strip('"')
            if not target:
                activity_log.write("[red]Use: /abrir <arquivo, pasta, app ou url>[/]")
                return
            ok, msg = open_path_on_screen(target)
            style = "green" if ok else "red"
            activity_log.write(f"[bold {style}]🖥️ {msg}[/]")
            return

        if op == "/mcp":
            if len(parts) == 1:
                servers = load_mcp_raw()
                lines = []
                for s in servers:
                    status = "[green]ATIVO[/]" if s.get("enabled") else "[dim]DESATIVADO[/]"
                    lines.append(f"• [bold]{s.get('name')}[/] ({s.get('transport', 'stdio')}) — {status}")
                activity_log.write(
                    Panel("\n".join(lines) or "Nenhum conector MCP configurado.", title="🔌 Conectores MCP", border_style="blue")
                )
                return

            sub = parts[1].lower()
            if sub == "github":
                token = parts[2] if len(parts) >= 3 else None
                msg = enable_github_mcp(token)
                activity_log.write(f"[bold green]🔌 {msg}[/]")
                self._refresh_status_bar()
                return
            if sub == "add" and len(parts) >= 4:
                msg = add_http_mcp(parts[2], parts[3], parts[4] if len(parts) >= 5 else None)
                activity_log.write(f"[bold green]🔌 {msg}[/]")
                self._refresh_status_bar()
                return
            if sub == "stdio" and len(parts) >= 4:
                msg = add_stdio_mcp(parts[2], parts[3], parts[4:])
                activity_log.write(f"[bold green]🔌 {msg}[/]")
                self._refresh_status_bar()
                return

            activity_log.write("[red]Uso: /mcp | /mcp github [token] | /mcp add <nome> <url> | /mcp stdio <nome> <cmd> [args...][/]")
            return

        activity_log.write(f"[yellow]Comando desconhecido: {op}. Digite /ajuda para ver os comandos.[/]")

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        agent_id = str(event.row_key.value)
        self.selected_agent_id = agent_id
        p = ROSTER_BY_ID[agent_id]
        self.query_one("#logs-title", Static).update(
            f"📡 Atividade Ao Vivo [Filtro: {p.emoji} {p.name}] (F1 para TODOS)"
        )

    def action_show_all_logs(self) -> None:
        self.selected_agent_id = None
        self.query_one("#logs-title", Static).update(
            "📡 Atividade Ao Vivo dos Agentes [Filtro: TODOS]"
        )

    def action_clear_logs(self) -> None:
        self.query_one("#activity-log", RichLog).clear()
        self.query_one("#prompter-log", RichLog).clear()

    def action_open_cowork_folder(self) -> None:
        from .cowork import get_cowork_dir, open_path_on_screen

        cowork_dir = get_cowork_dir(self.workspace_dir)
        ok, msg = open_path_on_screen(str(cowork_dir))
        activity_log = self.query_one("#activity-log", RichLog)
        style = "green" if ok else "red"
        activity_log.write(f"[bold {style}]📂 Co-Work: {msg}[/]")

    def action_list_folders(self) -> None:
        from pathlib import Path
        from .cowork import format_folder_listing

        activity_log = self.query_one("#activity-log", RichLog)
        listings = [format_folder_listing(Path(f)) for f in self.team.authorized_folders]
        activity_log.write(
            Panel("\n\n".join(listings), title="📂 Pastas Autorizadas & Conteúdo", border_style="green")
        )
