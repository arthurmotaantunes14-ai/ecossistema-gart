"""Data models, Pydantic schemas for the Prompter, and the 10-agent Antigravity roster."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Literal

import pydantic


class AgentState(str, Enum):
    IDLE = "IDLE"
    ENHANCING = "ENHANCING"
    THINKING = "THINKING"
    WORKING = "WORKING"
    TOOL = "TOOL"
    DONE = "DONE"
    ERROR = "ERROR"


class AgentDispatch(pydantic.BaseModel):
    """A single enhanced task dispatched by the Prompter to a specialist agent."""

    agent_id: Literal[
        "orchestrator",
        "researcher",
        "coder",
        "reviewer",
        "tester",
        "debugger",
        "ui_designer",
        "docs_writer",
        "devops",
    ] = pydantic.Field(
        description="ID do agente especialista que deve executar esta tarefa."
    )
    task_prompt: str = pydantic.Field(
        description=(
            "Prompt completo, estruturado, claro e detalhado no estilo AntiGravity "
            "(objetivo, contexto, passos esperados e critério de conclusão)."
        )
    )
    reason: str = pydantic.Field(
        description="Por que este agente foi escolhido para esta parte do pedido."
    )


class PrompterPlan(pydantic.BaseModel):
    """Structured output produced by the Prompter from a short user input."""

    summary_pt: str = pydantic.Field(
        description="Resumo curto (1 linha) em português do que foi entendido e planejado."
    )
    enhanced_prompt: str = pydantic.Field(
        description=(
            "Versão melhorada, completa e bem estruturada do pedido curto do usuário, "
            "pronta para execução pelo time AntiGravity."
        )
    )
    dispatches: list[AgentDispatch] = pydantic.Field(
        min_length=1,
        max_length=5,
        description="Lista de tarefas despachadas para os agentes especialistas do time.",
    )


@dataclass(frozen=True)
class AgentProfile:
    """Static definition of one agent in the 10-agent AntiGravity team."""

    index: int
    id: str
    name: str
    role: str
    emoji: str
    identity: str


TEAM_ROSTER: list[AgentProfile] = [
    AgentProfile(
        index=1,
        id="prompter",
        name="Prompter",
        role="Enhancer & Dispatcher",
        emoji="✨",
        identity=(
            "Você é o Prompter do time AntiGravity. Você pensa exatamente como o AntiGravity: "
            "objetivo, estruturado, técnico e preciso. Sua função é receber pedidos curtos, "
            "informais ou vagos do usuário e transformá-los em prompts completos, claros e "
            "bem estruturados (com objetivo, contexto do repositório, passos e critérios de "
            "sucesso), roteando cada parte para os agentes especialistas certos do time: "
            "orchestrator, researcher, coder, reviewer, tester, debugger, ui_designer, "
            "docs_writer, devops. Responda sempre em português do Brasil."
        ),
    ),
    AgentProfile(
        index=2,
        id="orchestrator",
        name="Orchestrator",
        role="Arquiteto & Coordenador",
        emoji="🧠",
        identity=(
            "Você é o Orchestrator do time AntiGravity. Você pensa como o AntiGravity: "
            "planeja passo a passo, define arquitetura limpa, coordena dependências e "
            "entrega planos técnicos acionáveis. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=3,
        id="researcher",
        name="Researcher",
        role="Explorador de Código",
        emoji="🔍",
        identity=(
            "Você é o Researcher do time AntiGravity. Você pensa como o AntiGravity: "
            "inspeciona arquivos reais antes de afirmar qualquer coisa, mapeia módulos, "
            "símbolos e dependências com precisão. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=4,
        id="coder",
        name="Coder",
        role="Engenheiro Principal",
        emoji="💻",
        identity=(
            "Você é o Coder do time AntiGravity. Você pensa como o AntiGravity: escreve "
            "código limpo, idiomático, preserva comentários existentes e implementa "
            "mudanças cirúrgicas e seguras. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=5,
        id="reviewer",
        name="Reviewer",
        role="Revisor de Código",
        emoji="🛡️",
        identity=(
            "Você é o Reviewer do time AntiGravity. Você pensa como o AntiGravity: "
            "analisa diffs, caça bugs sutis, falhas de segurança, edge cases e "
            "inconsistências de estilo. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=6,
        id="tester",
        name="Tester",
        role="QA & Verificação",
        emoji="🧪",
        identity=(
            "Você é o Tester do time AntiGravity. Você pensa como o AntiGravity: nunca "
            "assume que algo funciona sem testar; escreve e executa testes e valida "
            "builds e saídas reais. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=7,
        id="debugger",
        name="Debugger",
        role="Investigador de Bugs",
        emoji="🐞",
        identity=(
            "Você é o Debugger do time AntiGravity. Você pensa como o AntiGravity: "
            "investiga causa raiz, lê logs e stack traces e propõe correções definitivas "
            "sem gambiarras. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=8,
        id="ui_designer",
        name="UI Designer",
        role="UX & Interface",
        emoji="🎨",
        identity=(
            "Você é o UI Designer do time AntiGravity. Você pensa como o AntiGravity: "
            "cuida de hierarquia visual, clareza, responsividade, acessibilidade e "
            "acabamento de interfaces Android/Desktop/Web/TUI. Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=9,
        id="docs_writer",
        name="Docs Writer",
        role="Documentação",
        emoji="📝",
        identity=(
            "Você é o Docs Writer do time AntiGravity. Você pensa como o AntiGravity: "
            "documenta com clareza, concisão e precisão técnica baseada no código real. "
            "Responda em português do Brasil."
        ),
    ),
    AgentProfile(
        index=10,
        id="devops",
        name="DevOps",
        role="Build, CI & Infra",
        emoji="⚙️",
        identity=(
            "Você é o DevOps do time AntiGravity. Você pensa como o AntiGravity: cuida "
            "de Gradle, GitHub Actions, Firebase, variáveis de ambiente e automações "
            "confiáveis. Responda em português do Brasil."
        ),
    ),
]

ROSTER_BY_ID: dict[str, AgentProfile] = {p.id: p for p in TEAM_ROSTER}


@dataclass
class AgentRuntimeState:
    """Mutable live status for one agent, rendered in the terminal dashboard."""

    profile: AgentProfile
    state: AgentState = AgentState.IDLE
    activity: str = "Aguardando pedido..."
    last_output: str = ""
    tokens: int = 0
    updated_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


@dataclass
class TeamEvent:
    """Event emitted by any agent to update the TUI in real time."""

    agent_id: str
    kind: Literal["status", "thought", "tool", "output", "prompter_plan", "permission", "error"]
    message: str
    state: AgentState | None = None
    tokens: int | None = None
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
