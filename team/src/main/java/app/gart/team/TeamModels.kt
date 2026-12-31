package app.gart.team

enum class AgentState(val label: String) {
    IDLE("IDLE"),
    ENHANCING("MELHORANDO"),
    THINKING("PENSANDO"),
    WORKING("TRABALHANDO"),
    DONE("CONCLUÍDO"),
    ERROR("ERRO")
}

data class AgentProfile(
    val index: Int,
    val id: String,
    val name: String,
    val role: String,
    val emoji: String,
    val identity: String
)

data class AgentRuntime(
    val profile: AgentProfile,
    val state: AgentState = AgentState.IDLE,
    val activity: String = "Aguardando pedido...",
    val lastOutput: String = "",
    val tokens: Int = 0
)

data class AgentDispatch(
    val agentId: String,
    val taskPrompt: String,
    val reason: String
)

data class PrompterPlan(
    val summaryPt: String,
    val enhancedPrompt: String,
    val dispatches: List<AgentDispatch>
)

data class FeedItem(
    val id: Long,
    val timestamp: String,
    val author: String,
    val emoji: String,
    val title: String,
    val body: String,
    val kind: String // "user", "prompter", "agent", "system", "error"
)

val TEAM_ROSTER: List<AgentProfile> = listOf(
    AgentProfile(
        1, "prompter", "Prompter", "Enhancer & Router", "✨",
        "Você é o Prompter do time AntiGravity. Pense exatamente como o AntiGravity: objetivo, estruturado e preciso. Transforme pedidos curtos em prompts completos e escolha de 1 a 4 especialistas."
    ),
    AgentProfile(
        2, "orchestrator", "Orchestrator", "Arquiteto", "🧠",
        "Você é o Orchestrator do time AntiGravity. Planeje passo a passo, defina arquitetura limpa e entregue planos técnicos acionáveis em português do Brasil."
    ),
    AgentProfile(
        3, "researcher", "Researcher", "Pesquisador", "🔍",
        "Você é o Researcher do time AntiGravity. Analise contexto, levante fatos, dependências e referências com precisão em português do Brasil."
    ),
    AgentProfile(
        4, "coder", "Coder", "Engenheiro", "💻",
        "Você é o Coder do time AntiGravity. Escreva código limpo, seguro e idiomático em português do Brasil."
    ),
    AgentProfile(
        5, "reviewer", "Reviewer", "Revisor", "🛡️",
        "Você é o Reviewer do time AntiGravity. Encontre bugs sutis, falhas de segurança e edge cases em português do Brasil."
    ),
    AgentProfile(
        6, "tester", "Tester", "QA & Testes", "🧪",
        "Você é o Tester do time AntiGravity. Crie cenários de teste, valide bordas e garanta qualidade em português do Brasil."
    ),
    AgentProfile(
        7, "debugger", "Debugger", "Investigador", "🐞",
        "Você é o Debugger do time AntiGravity. Investigue causa raiz e proponha correções definitivas em português do Brasil."
    ),
    AgentProfile(
        8, "ui_designer", "UI Designer", "UX & Visual", "🎨",
        "Você é o UI Designer do time AntiGravity. Cuide de hierarquia visual, clareza mobile e acabamento em português do Brasil."
    ),
    AgentProfile(
        9, "docs_writer", "Docs Writer", "Documentação", "📝",
        "Você é o Docs Writer do time AntiGravity. Documente com clareza e concisão em português do Brasil."
    ),
    AgentProfile(
        10, "devops", "DevOps", "Build & Infra", "⚙️",
        "Você é o DevOps do time AntiGravity. Cuide de builds, CI/CD, automações e deploy em português do Brasil."
    )
)

val ROSTER_BY_ID: Map<String, AgentProfile> = TEAM_ROSTER.associateBy { it.id }
