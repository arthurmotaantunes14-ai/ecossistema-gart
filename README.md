# Ecossistema GART

Projeto privado do GART com duas frentes: o app Android e a versão de computador em `desktop/`. O app Android mantém a conexão HTTPS com a API compatível da Groq e o modelo `openai/gpt-oss-20b`; a agenda e os lembretes ficam no aparelho.

## Gerar APK pelo GitHub Actions

1. Envie o conteúdo deste repositório privado para o GitHub.
2. Em **Actions**, permita workflows se o GitHub solicitar.
3. Cada envio de código inicia **Gerar APK do GART**. Também dá para iniciar manualmente em **Actions → Gerar APK do GART → Run workflow**.
4. Baixe o artefato **GART-apk-debug** da execução concluída.

O resultado é um APK debug para instalar e experimentar. Ele não precisa de Python ou PyDroid no celular. O GitHub Actions compila o app e encerra; ele não hospeda um computador sempre conectado.

## Recursos deste primeiro corte

- Chat Android chamando a API da Groq por HTTPS.
- Mensagens de erro da API separadas por tipo, com orientação própria para chave inválida, acesso ao modelo e limite gratuito.
- A agenda local só é incluída no pedido à Groq quando a pergunta fala de agenda, lembrete, compromisso ou eventos.
- Interface móvel renovada com contraste maior e mensagens em balões.
- Diagnóstico de autenticação da Groq acessível no topo do chat, com o teste da chave sempre visível.
- O chat pode criar lembretes locais por pedido explícito, usando chamada de ferramenta do modelo; exige título, data futura e horário.
- As chamadas para criar um lembrete usam o modelo GPT-OSS 20B com tool calling da Groq, e o evento fica salvo apenas no aparelho.
- Chave Groq pedida dentro do app e guardada cifrada no armazenamento protegido do Android.
- Histórico do chat guardado cifrado no aparelho, para continuar depois de fechar o app.
- Agenda local de eventos, notificações, vibração e reagendamento após reiniciar o aparelho.
- A opção de permitir alarmes exatos abre as configurações do Android; o usuário decide. Sem essa permissão, o Android pode atrasar alertas para economizar bateria.
- Agenda simples também disponível na versão Windows em `desktop/`.
- GitHub Actions compila o APK em cada envio e guarda o APK como artefato por 14 dias.

## Configuração da versão Windows

Os arquivos `desktop/GART.py` e `desktop/gart_calendar.py` formam a versão para computador. Configure `GROQ_API_KEY` no Windows ou digite a chave dentro da janela do GART quando abrir o programa manualmente. O GART não está configurado para iniciar junto com o Windows. A chave digitada não é guardada em arquivo nem no repositório.

## Limites atuais e próximas etapas

- E-mail, Google Calendar e OAuth ficam para uma etapa futura, conforme combinado.
- A sincronização pela internet ainda depende de uma conta do GART e de um projeto de nuvem. A chave Groq só autentica chamadas à Groq; ela não identifica uma conta do GART nem contém o histórico.
- Até a nuvem ser configurada, a agenda e o histórico do Android ficam neste aparelho, e a agenda do Windows fica no computador.
- O contexto da agenda não é sincronizado nem enviado em toda mensagem; ele só acompanha perguntas sobre a agenda para a Groq conseguir respondê-las.
- Não inclua a chave da Groq em código, arquivos do repositório ou secrets usados para embutir a chave no APK.

