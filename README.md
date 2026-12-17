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
- Campo de chave da Groq mantido só na memória enquanto o app está aberto.
- Agenda local de eventos, notificações, vibração e reagendamento após reiniciar o aparelho.
- A opção de permitir alarmes exatos abre as configurações do Android; o usuário decide. Sem essa permissão, o Android pode atrasar alertas para economizar bateria.
- Agenda simples também disponível na versão Windows em `desktop/`.
- GitHub Actions compila o APK em cada envio e guarda o APK como artefato por 14 dias.

## Configuração da versão Windows

Os arquivos `desktop/GART.py` e `desktop/gart_calendar.py` formam a versão para computador. Configure a variável de ambiente `GROQ_API_KEY` com sua chave antes de abrir o GART. A chave não é guardada no repositório.

## Limites atuais e próximas etapas

- E-mail, Google Calendar e OAuth ficam para uma etapa futura, conforme combinado.
- O calendário do celular e o do computador ainda são locais e não sincronizam entre si.
- A ligação contínua entre computador e celular pela rede Wi-Fi pede um serviço local seguro no computador; o Actions não fornece essa conexão. O computador precisaria estar ligado e o app Android precisaria usar execução em segundo plano, sujeita aos limites de bateria do Android.
- Não inclua a chave da Groq em código, arquivos do repositório ou secrets usados para embutir a chave no APK.

