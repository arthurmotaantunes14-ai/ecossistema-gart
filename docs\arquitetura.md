# Arquitetura inicial

- Android é um app Kotlin nativo; o APK inclui o runtime necessário e o usuário não instala Python.
- Chat usa o endpoint HTTPS da Groq; a chave é digitada no app, cifrada com uma chave guardada pelo Android Keystore e nunca embutida no APK.
- O histórico do chat é cifrado e persistido no aparelho para continuar entre aberturas do app.
- Agenda usa armazenamento local, AlarmManager, notificações do Android e vibração.
- Eventos são reagendados após reinício. Alarmes exatos dependem da permissão especial do Android; sem ela, o sistema pode atrasar alertas em economia de energia.
- A versão desktop ganha uma agenda local simples que avisa enquanto o GART está aberto.
- E-mail, Google Calendar e OAuth ficam para depois. Sincronização pela internet pede login próprio do GART e um banco na nuvem; a chave Groq não armazena histórico nem deve ser usada como conta.
- GitHub Actions só compila o APK; não é um servidor sempre ativo.
