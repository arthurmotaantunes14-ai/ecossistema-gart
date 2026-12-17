# Arquitetura inicial

- Android é um app Kotlin nativo; o APK inclui o runtime necessário e o usuário não instala Python.
- Chat usa o endpoint HTTPS da Groq; a chave é digitada em uso, nunca salva no pacote.
- Agenda usa armazenamento local, AlarmManager, notificações do Android e vibração.
- Eventos são reagendados após reinício. Alarmes exatos dependem da permissão especial do Android; sem ela, o sistema pode atrasar alertas em economia de energia.
- A versão desktop ganha uma agenda local simples que avisa enquanto o GART está aberto.
- E-mail e sincronização computador-celular ficam para a próxima fase. GitHub Actions é compilação, não um servidor sempre ativo.
