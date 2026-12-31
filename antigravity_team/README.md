# Time AntiGravity (10 Agentes + Prompter)

Painel de terminal em tempo real (**TUI**) construído com o **Google Antigravity SDK** (`google-antigravity`) + **Textual**, onde 10 agentes trabalham no mesmo estilo de raciocínio e ferramentas do AntiGravity, comandados por um **Prompter** que transforma pedidos curtos em prompts completos e estruturados.

## Os 10 Agentes do Time

1. **Prompter** (`prompter`) — Recebe seu pedido curto/informal, melhora e estrutura o prompt no padrão AntiGravity e despacha para os especialistas certos.
2. **Orchestrator** (`orchestrator`) — Arquiteto e coordenador de tarefas complexas.
3. **Researcher** (`researcher`) — Explorador de código e dependências.
4. **Coder** (`coder`) — Engenheiro principal para implementação.
5. **Reviewer** (`reviewer`) — Revisor de código, segurança e edge cases.
6. **Tester** (`tester`) — QA, execução de testes e validação.
7. **Debugger** (`debugger`) — Investigador de causa raiz e bugs.
8. **UI Designer** (`ui_designer`) — UX, layout e acabamento visual.
9. **Docs Writer** (`docs_writer`) — Documentação e READMEs.
10. **DevOps** (`devops`) — Gradle, GitHub Actions, Firebase e ambiente.

## Instalação

```bash
pip install -r antigravity_team/requirements.txt
```

## Configuração da Chave Gemini

Crie sua chave gratuita no Google AI Studio:
- https://aistudio.google.com/app/api-keys

Depois exporte no terminal (ou coloque em um `.env` na raiz do projeto):

```bash
export GEMINI_API_KEY="sua-chave-aqui"
```

## Como Usar

```bash
# Modo real (conectado ao Google Antigravity SDK / Gemini)
python3 -m antigravity_team

# Modo demonstração (para testar o painel sem API key)
python3 -m antigravity_team --demo
```

- Digite um pedido curto na barra inferior (ex: `resume o readme` ou `acha bugs no GART.py`) e pressione **Enter**.
- Veja o **Prompter** melhorar o prompt e distribuir para o time.
- Clique em qualquer agente na tabela à esquerda para filtrar os logs dele, ou pressione **F1** para ver todos.
