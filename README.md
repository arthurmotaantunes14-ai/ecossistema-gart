# Ecossistema GART

Projeto privado do GART com duas frentes: o app Android e a versão de computador em `desktop/`.

## Links diretos de download (GitHub Actions)

- **Android APK (`GART-apk-debug`, 0.8.1):** [Baixar ZIP direto](https://github.com/arthurmotaantunes14-ai/ecossistema-gart/actions/runs/51681668597/artifacts/17806892320) · [Execução 51681668597](https://github.com/arthurmotaantunes14-ai/ecossistema-gart/actions/runs/51681668597) · [Todos os builds](https://github.com/arthurmotaantunes14-ai/ecossistema-gart/actions/workflows/android-apk.yml)
- **Windows (`GART-Windows-exe`):** [Baixar ZIP direto](https://github.com/arthurmotaantunes14-ai/ecossistema-gart/actions/runs/51681668607/artifacts/17806924455) · [Execução 51681668607](https://github.com/arthurmotaantunes14-ai/ecossistema-gart/actions/runs/51681668607) · [Todos os builds](https://github.com/arthurmotaantunes14-ai/ecossistema-gart/actions/workflows/windows-exe.yml)
- **Página de downloads (GitHub Pages):** `https://arthurmotaantunes14-ai.github.io/ecossistema-gart/` (arquivos em `site/`, atualizados automaticamente pelo workflow `pages-download.yml` após cada build na `main`).

> Como o repositório é privado, é preciso estar logado no GitHub para baixar os artefatos (válidos por 14 dias por execução).

O app Android mantém a conexão HTTPS com a API compatível da Groq: usa `openai/gpt-oss-20b` para texto e `qwen/qwen3.8-27b` para analisar imagens. A agenda e o histórico ficam no aparelho por padrão; a sincronização com Firebase é opcional, exige uma conta Gart e envia esses dados ao projeto Firestore `gart-afa3e`. A chave Groq continua cifrada e somente no aparelho.

## Gerar APK pelo GitHub Actions

1. Envie o conteúdo deste repositório privado para o GitHub.
2. Em **Actions**, permita workflows se o GitHub solicitar.
3. Cada envio de código inicia **Gerar APK do GART**. Também dá para iniciar manualmente em **Actions → Gerar APK do GART → Run workflow**.
4. Baixe o artefato **GART-apk-debug** da execução concluída.

O resultado é um APK debug para instalar e experimentar. Ele não precisa de Python ou PyDroid no celular. O GitHub Actions compila o app e encerra; ele não hospeda um computador sempre conectado.

## Recursos do app Android 0.8.0

- **Estúdio de Documentos (aba Criar e via Chat):** gere arquivos reais direto no aparelho e salve em `Downloads/GART`, com botões **Abrir** e **Compartilhar**:
  - Slides PowerPoint (`.pptx` 16:9 com capa e tema índigo);
  - Documentos PDF (`.pdf` A4 com paginação automática);
  - Documentos Word (`.docx`);
  - Planilhas CSV (`.csv` UTF-8 BOM para Excel/Sheets);
  - Apresentações Web interativas (`.html` offline com navegação por teclado e toque);
  - Notas Markdown (`.md`) e texto (`.txt`).
- **Conta Google (OAuth) vinculada ao Firebase (aba Conta):**
  - Seletor de contas Google via Android Credential Manager (com fallback Firebase OAuth `prompt=select_account`);
  - Vinculação de conta Google a uma conta Firebase e-mail/senha existente (mesmo UID);
  - Troca de conta Google, desvinculação e ativação/pausa da sincronização Firestore (`gart-afa3e`);
  - Campo opcional para informar manualmente o Web Client ID OAuth.
- **Interface renovada:** paleta slate-indigo, cabeçalho com ícone Gart e status da conta, bolhas selecionáveis com botão **Copiar**, cartões de documentos inline no chat, barra de navegação com 4 abas (`Chat`, `Criar`, `Agenda`, `Conta`).
- Chat Android chamando a API da Groq por HTTPS (texto, análise de imagem Qwen 3.8 27B, voz entrada/saída, busca web e tool calling para lembretes e documentos).
- Consulte [docs/google-oauth-firebase.md](docs/google-oauth-firebase.md) para habilitar o provedor Google e baixar o `app/google-services.json`.

## Recursos anteriores (0.7.0)

- Chat Android chamando a API da Groq por HTTPS. Ao enviar o histórico, o app envia apenas os campos de mensagem aceitos pela API; os metadados locais de sincronização ficam de fora.
- Botão para anexar imagem e pedir análise visual ao modelo Qwen 3.8 27B, quando esse modelo estiver disponível para a chave Groq configurada.
- Conversa por voz: o botão de microfone usa o reconhecimento de fala do Android e o botão de alto-falante lê as respostas em voz alta pelo sintetizador do aparelho. A versão Windows continua usando Edge TTS/Pygame.
- O prefixo `@celular` indica uma ação do Gart Android; nesta versão, ele só pode criar lembretes na agenda. Os comandos `@computador` permanecem exclusivos da versão Windows.
- Mensagens de erro da API separadas por tipo, com orientação própria para chave inválida, acesso ao modelo e limite gratuito.
- A agenda local só é incluída no pedido à Groq quando a pergunta fala de agenda, lembrete, compromisso ou eventos.
- Interface móvel renovada com contraste maior e mensagens em balões.
- Navegação inferior persistente para alternar entre Chat, Agenda e Google sem fechar o app.
- Nome curto Gart e ícone próprio com um G estilizado.
- Busca web em tempo real acionada para perguntas de atualidade e preço, via ferramenta Browser Search da Groq com o modelo GPT-OSS 20B. Os resultados dependem das páginas encontradas e podem mudar.
- Preferência de nome guardada localmente para personalizar as respostas.
- Tela Google para pedir ao Gart um rascunho a partir de uma descrição e abrir o Gmail/app de e-mail; o usuário escolhe uma das contas configuradas e revisa antes de tocar em Enviar. O Gart não lê a caixa de entrada.
- Diagnóstico de autenticação da Groq acessível no topo do chat, com o teste da chave sempre visível.
- O chat pode criar lembretes locais por pedido explícito, usando chamada de ferramenta do modelo; exige título, data futura e horário.
- As chamadas para criar um lembrete usam o modelo GPT-OSS 20B com tool calling da Groq, e o evento fica salvo apenas no aparelho.
- Chave Groq pedida dentro do app e guardada cifrada no armazenamento protegido do Android.
- Histórico do chat guardado cifrado no aparelho, para continuar depois de fechar o app.
- Agenda local de eventos, notificações, vibração e reagendamento após reiniciar o aparelho.
- A opção de permitir alarmes exatos abre as configurações do Android; o usuário decide. Sem essa permissão, o Android pode atrasar alertas para economizar bateria.
- Agenda simples também disponível na versão Windows em `desktop/`.
- GitHub Actions compila o APK em cada envio e guarda o APK como artefato por 14 dias.
- Sincronização Android opcional via Firebase Authentication (e-mail/senha) e Firestore, restrita por UID às coleções de chat e agenda da própria conta.
- Na primeira ativação, o app pede consentimento para enviar o histórico e os eventos locais. Desativar interrompe novas sincronizações, mas não apaga dados já enviados ao Firestore.

## Executável para Windows

1. Abra **Actions → Gerar executável do GART para Windows**.
2. Escolha a execução mais recente concluída e baixe o artefato **GART-Windows-exe**.
3. Extraia o ZIP e abra `Gart.exe`. Python não precisa ser instalado no computador.

O app pede a chave Groq numa caixa protegida quando abrir, a menos que `GROQ_API_KEY` já esteja configurada no Windows. A chave fica apenas na memória daquela sessão. O histórico e a agenda do computador ficam em `%APPDATA%\\GART`.

A mesma chave Groq permite que os dois aparelhos usem o mesmo projeto Groq, mas **não identifica uma conta GART e não sincroniza conversas**. O app de computador ainda precisa da integração Firebase e do login GART antes de poder compartilhar histórico e agenda com o celular. Não coloque a senha Firebase no campo da chave Groq.

## Configuração da versão Windows

Os arquivos `desktop/GART.py` e `desktop/gart_calendar.py` formam a versão para computador. Configure `GROQ_API_KEY` no Windows ou digite a chave dentro da janela do GART quando abrir o programa manualmente. O GART não está configurado para iniciar junto com o Windows. A chave digitada não é guardada em arquivo nem no repositório.

## Limites atuais e próximas etapas

- O app não envia e-mail silenciosamente nem lê a caixa de entrada. A composição é entregue ao Gmail/app de e-mail para escolher a conta e confirmar o envio.
- O app Android usa Firebase no projeto `gart-afa3e`, região `southamerica-east1` (São Paulo) e plano Spark. Backups agendados não foram ativados porque exigem o plano Blaze.
- Para habilitar a conexão Firebase no APK, o arquivo gerado `app/google-services.json` precisa estar no módulo Android antes do build. Sem ele, o APK compila com chat e agenda locais, e a tela de conta informa que falta a configuração Firebase. O arquivo é configuração do cliente Firebase; não contém a chave Groq.
- O artefato de APK em Actions é debug e, se gerado sem `google-services.json`, não sincroniza com o Firebase. Adicione o arquivo ao módulo e envie a alteração para gerar a versão conectada.
- A versão Windows ainda não foi conectada ao Firebase; por enquanto a sincronização é entre instalações Android com a mesma conta Gart.
- O contexto da agenda não é sincronizado nem enviado em toda mensagem; ele só acompanha perguntas sobre a agenda para a Groq conseguir respondê-las.
- Não inclua a chave da Groq em código, arquivos do repositório ou secrets usados para embutir a chave no APK.

