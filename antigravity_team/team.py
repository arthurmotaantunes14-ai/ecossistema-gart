"""AntiGravity 10-agent team engine powered by the Google Antigravity SDK."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv
from google.antigravity import Agent, LocalAgentConfig, types
from google.antigravity.hooks import hooks, policy

from .cowork import build_cowork_tools, format_folder_listing, get_cowork_dir
from .mcp_config import build_mcp_servers
from .models import (
    ROSTER_BY_ID,
    TEAM_ROSTER,
    AgentDispatch,
    AgentProfile,
    AgentState,
    PrompterPlan,
    TeamEvent,
)

EventCallback = Callable[[TeamEvent], None]


def get_api_key() -> str:
    """Return the configured API key from env or .env."""
    load_dotenv()
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "VERTEX_API_KEY"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    return ""


def has_gemini_api_key() -> bool:
    """Return True if an API key is available in env or .env."""
    return bool(get_api_key())


class AntigravityTeam:
    """Manages the 10-agent AntiGravity team, the Prompter, and live telemetry."""

    def __init__(
        self,
        on_event: EventCallback,
        workspace_dir: str | None = None,
        demo: bool = False,
    ) -> None:
        load_dotenv()
        self.on_event = on_event
        self.workspace_dir = str(Path(workspace_dir or os.getcwd()).resolve())
        self.cowork_dir = str(get_cowork_dir(self.workspace_dir))
        self.authorized_folders: list[str] = [self.workspace_dir, self.cowork_dir]
        self.demo = demo
        self._active_tasks: set[asyncio.Task[None]] = set()

    def authorize_folder(self, folder_path: str) -> tuple[bool, str]:
        """Authorize a folder on the computer for agents to inspect and modify."""
        target = Path(folder_path).expanduser().resolve()
        if not target.exists():
            return False, f"Pasta não encontrada: {target}"
        if not target.is_dir():
            return False, f"Este caminho não é uma pasta: {target}"
        target_str = str(target)
        if target_str not in self.authorized_folders:
            self.authorized_folders.append(target_str)
        return True, format_folder_listing(target)

    def _emit(
        self,
        agent_id: str,
        kind: str,
        message: str,
        state: AgentState | None = None,
        tokens: int | None = None,
    ) -> None:
        self.on_event(
            TeamEvent(
                agent_id=agent_id,
                kind=kind,  # type: ignore[arg-type]
                message=message,
                state=state,
                tokens=tokens,
            )
        )

    def _build_hooks(self, agent_id: str) -> list[object]:
        """Create per-agent lifecycle hooks that stream live activity to the TUI."""

        @hooks.pre_turn
        async def on_pre_turn(data: str) -> types.HookResult:
            self._emit(
                agent_id,
                "status",
                "Analisando pedido e planejando...",
                state=AgentState.THINKING,
            )
            return types.HookResult(allow=True)

        @hooks.pre_tool_call_decide
        async def on_pre_tool(data: types.ToolCall) -> types.HookResult:
            tool_name = getattr(data, "name", "tool")
            self._emit(
                agent_id,
                "tool",
                f"Executando `{tool_name}`",
                state=AgentState.TOOL,
            )
            return types.HookResult(allow=True)

        @hooks.post_tool_call
        async def on_post_tool(data: object) -> None:
            self._emit(
                agent_id,
                "status",
                "Integrando resultado da ferramenta...",
                state=AgentState.WORKING,
            )

        @hooks.on_tool_error
        async def on_tool_err(data: Exception) -> None:
            self._emit(
                agent_id,
                "error",
                f"Erro em ferramenta: {data}",
                state=AgentState.ERROR,
            )
            return None

        @hooks.post_turn
        async def on_post_turn(data: str) -> None:
            self._emit(
                agent_id,
                "status",
                "Concluído",
                state=AgentState.DONE,
            )

        return [on_pre_turn, on_pre_tool, on_post_tool, on_tool_err, on_post_turn]

    def _make_config(
        self,
        profile: AgentProfile,
        *,
        response_schema: type | None = None,
    ) -> LocalAgentConfig:
        """Build a LocalAgentConfig with AntiGravity identity and live hooks."""
        mcp_servers = build_mcp_servers()
        mcp_names = ", ".join(s.name for s in mcp_servers) if mcp_servers else "nenhum conectado"
        folders_text = ", ".join(self.authorized_folders)
        workspace_context = (
            f"{profile.identity}\n\n"
            f"Diretório de trabalho atual: {self.workspace_dir}.\n"
            f"Pasta paralela Co-Work: {self.cowork_dir}.\n"
            f"Pastas autorizadas para ler/alterar/criar arquivos: {folders_text}.\n"
            f"Conectores MCP ativos: {mcp_names}.\n"
            "Você tem ferramentas para listar pastas (`listar_pasta`), criar/alterar arquivos (`criar_arquivo_cowork`), "
            "e abrir arquivos, pastas, URLs no navegador ou aplicativos instalados (`abrir_na_tela`).\n"
            "Quando criar algo para o usuário ver (vídeo, HTML, app, documento), abra automaticamente na tela com `abrir_na_tela=True`.\n"
            "Seja conciso, direto e mostre evidências reais quando usar ferramentas."
        )
        api_key = get_api_key()
        custom_tools = (
            []
            if profile.id == "prompter"
            else build_cowork_tools(
                self.workspace_dir,
                authorized_folders=self.authorized_folders,
                on_opened=lambda path: self._emit(
                    profile.id,
                    "tool",
                    f"🖥️ Aberto na tela: {path}",
                    state=AgentState.WORKING,
                ),
            )
        )
        return LocalAgentConfig(
            api_key=api_key or None,
            system_instructions=types.TemplatedSystemInstructions(
                identity=workspace_context
            ),
            tools=custom_tools or None,
            mcp_servers=mcp_servers or None,
            workspaces=self.authorized_folders,
            response_schema=response_schema,
            policies=[policy.allow_all()],
            hooks=self._build_hooks(profile.id),
            capabilities=types.CapabilitiesConfig(
                agent_behavior=types.AgentBehavior.AUTONOMOUS,
            ),
        )

    async def submit_user_input(self, short_input: str) -> None:
        """Send a short user input to the Prompter, then dispatch to specialists."""
        cleaned = short_input.strip()
        if not cleaned:
            return

        if self.demo:
            await self._run_demo_flow(cleaned)
            return

        if not has_gemini_api_key():
            self._emit(
                "prompter",
                "error",
                (
                    "GEMINI_API_KEY não encontrada. Crie uma chave em "
                    "https://aistudio.google.com/app/api-keys e defina GEMINI_API_KEY "
                    "(ou rode com --demo para testar a interface)."
                ),
                state=AgentState.ERROR,
            )
            return

        plan = await self._run_prompter(cleaned)
        if plan is None:
            return

        self._emit(
            "prompter",
            "prompter_plan",
            json.dumps(plan.model_dump(), ensure_ascii=False),
            state=AgentState.DONE,
        )

        # Dispatch tasks concurrently to the chosen specialist agents
        for dispatch in plan.dispatches:
            task = asyncio.create_task(self._run_specialist(dispatch))
            self._active_tasks.add(task)
            task.add_done_callback(self._active_tasks.discard)

    async def _run_prompter(self, short_input: str) -> PrompterPlan | None:
        profile = ROSTER_BY_ID["prompter"]
        self._emit(
            "prompter",
            "status",
            f"Melhorando pedido curto: '{short_input}'",
            state=AgentState.ENHANCING,
        )

        roster_summary = "\n".join(
            f"- {p.id} ({p.name} - {p.role})"
            for p in TEAM_ROSTER
            if p.id != "prompter"
        )
        prompter_prompt = (
            "Transforme o pedido curto do usuário abaixo em um prompt completo, "
            "estruturado e bonito no estilo AntiGravity, e escolha de 1 a 4 agentes "
            "especialistas do time para executá-lo em paralelo.\n\n"
            f"Agentes disponíveis:\n{roster_summary}\n\n"
            f"Pedido curto do usuário:\n\"{short_input}\"\n\n"
            "Regras:\n"
            "1. Deixe `enhanced_prompt` muito mais claro, rico e acionável.\n"
            "2. Para cada item em `dispatches`, escreva um `task_prompt` específico "
            "para aquele agente.\n"
            "3. Tudo em português do Brasil."
        )

        try:
            config = self._make_config(profile, response_schema=PrompterPlan)
            async with Agent(config=config) as agent:
                response = await agent.chat(prompter_prompt)
                data = await response.structured_output()
                usage = getattr(agent.conversation, "total_usage", None)
                tokens = getattr(usage, "total_token_count", 0) or 0
                if not data:
                    text = await response.text()
                    self._emit(
                        "prompter",
                        "error",
                        f"Prompter não retornou JSON estruturado: {text[:200]}",
                        state=AgentState.ERROR,
                        tokens=tokens,
                    )
                    return None
                plan = PrompterPlan.model_validate(data)
                self._emit(
                    "prompter",
                    "status",
                    f"Despachado para {', '.join(d.agent_id for d in plan.dispatches)}",
                    state=AgentState.DONE,
                    tokens=tokens,
                )
                return plan
        except Exception as exc:
            self._emit(
                "prompter",
                "error",
                f"Falha no Prompter: {exc}",
                state=AgentState.ERROR,
            )
            return None

    async def _run_specialist(self, dispatch: AgentDispatch) -> None:
        profile = ROSTER_BY_ID.get(dispatch.agent_id)
        if profile is None:
            return

        self._emit(
            profile.id,
            "status",
            f"Recebido do Prompter: {dispatch.reason}",
            state=AgentState.THINKING,
        )

        try:
            config = self._make_config(profile)
            async with Agent(config=config) as agent:
                response = await agent.chat(dispatch.task_prompt)

                # Stream thoughts if available
                if hasattr(response, "thoughts"):
                    thought_buf: list[str] = []
                    async for thought in response.thoughts:
                        thought_buf.append(str(thought))
                        if len("".join(thought_buf)) > 120:
                            snippet = "".join(thought_buf).strip().replace("\n", " ")
                            self._emit(
                                profile.id,
                                "thought",
                                snippet[:180],
                                state=AgentState.THINKING,
                            )
                            thought_buf.clear()
                    if thought_buf:
                        snippet = "".join(thought_buf).strip().replace("\n", " ")
                        if snippet:
                            self._emit(
                                profile.id,
                                "thought",
                                snippet[:180],
                                state=AgentState.THINKING,
                            )

                self._emit(
                    profile.id,
                    "status",
                    "Escrevendo resposta...",
                    state=AgentState.WORKING,
                )
                final_text = await response.text()
                usage = getattr(agent.conversation, "total_usage", None)
                tokens = getattr(usage, "total_token_count", 0) or 0
                self._emit(
                    profile.id,
                    "output",
                    final_text,
                    state=AgentState.DONE,
                    tokens=tokens,
                )
        except Exception as exc:
            self._emit(
                profile.id,
                "error",
                f"Erro na execução: {exc}",
                state=AgentState.ERROR,
            )

    async def _run_demo_flow(self, short_input: str) -> None:
        """Simulated multi-agent run for UI verification without an API key."""
        self._emit(
            "prompter",
            "status",
            f"[DEMO] Melhorando input curto: '{short_input}'",
            state=AgentState.ENHANCING,
        )
        await asyncio.sleep(0.6)

        plan = PrompterPlan(
            summary_pt=f"Pedido '{short_input}' estruturado e distribuído ao time.",
            enhanced_prompt=(
                f"Objetivo: Atender ao pedido '{short_input}' no repositório ecossistema-gart.\n"
                "1. Mapear os arquivos relevantes e entender o contexto atual.\n"
                "2. Propor/implementar a solução seguindo o padrão AntiGravity.\n"
                "3. Revisar, testar e documentar o resultado."
            ),
            dispatches=[
                AgentDispatch(
                    agent_id="researcher",
                    reason="Mapear arquivos e contexto antes de agir",
                    task_prompt=f"Inspecione o repositório para levantar contexto sobre: {short_input}",
                ),
                AgentDispatch(
                    agent_id="coder",
                    reason="Implementar ou propor a solução técnica",
                    task_prompt=f"Com base no contexto, elabore a implementação para: {short_input}",
                ),
                AgentDispatch(
                    agent_id="reviewer",
                    reason="Validar qualidade e segurança",
                    task_prompt=f"Revise possíveis riscos e edge cases relacionados a: {short_input}",
                ),
            ],
        )

        self._emit(
            "prompter",
            "prompter_plan",
            json.dumps(plan.model_dump(), ensure_ascii=False),
            state=AgentState.DONE,
            tokens=142,
        )

        async def sim_worker(dispatch: AgentDispatch, delay: float) -> None:
            aid = dispatch.agent_id
            self._emit(aid, "status", f"[DEMO] {dispatch.reason}", state=AgentState.THINKING)
            await asyncio.sleep(delay)
            self._emit(aid, "tool", "Executando `view_file` / `rg` (simulado)", state=AgentState.TOOL)
            await asyncio.sleep(delay)
            self._emit(
                aid,
                "output",
                f"[DEMO {aid}] Tarefa concluída para '{short_input}'. Prompt recebido do Prompter:\n{dispatch.task_prompt}",
                state=AgentState.DONE,
                tokens=320,
            )

        await asyncio.gather(
            *(sim_worker(d, 0.5 + idx * 0.35) for idx, d in enumerate(plan.dispatches))
        )


async def run_diagnostic_check(workspace_dir: str | None = None) -> None:
    """Plain-text diagnostic to test API key and Google Antigravity SDK without TUI."""
    key = get_api_key()
    if not key:
        print("ERRO: GEMINI_API_KEY nao encontrada.")
        print("Defina com: set GEMINI_API_KEY=sua_chave_aqui")
        return

    print(f"Chave detectada: {key[:6]}...")
    print("Testando conexao com Google Antigravity SDK...")
    try:
        cfg = LocalAgentConfig(
            api_key=key,
            policies=[policy.allow_all()],
        )
        async with Agent(config=cfg) as agent:
            resp = await agent.chat("Responda apenas: OK")
            print("Resposta:", await resp.text())
    except Exception as exc:
        print(f"ERRO NA CONEXAO: {type(exc).__name__}: {exc}")
