# Regras do Projeto — PRJT_OlimpoTrade

## Fluxo de Deploy (Git Push → Redeploy na VPS)
- Sempre que terminares alterações ao código e validares que passam nos testes/verificações de sintaxe (`py_compile`, testes relevantes), faz **sempre `git add`, `git commit` e `git push`** para o repositório remoto (`origin/main`).
- Depois de fazeres `git push`, avisa o utilizador que o código já está no GitHub para ele poder fazer o **redeploy na VPS**.

## Contexto do Ambiente
- Este projeto corre **24h na VPS do utilizador** (e não na `3gwine` nem noutros projetos).
- Na **Fase 2**, o bot funciona em modo de simulação (`sim_mode`), registando entradas/saídas virtuais e histórico sem enviar ordens reais à corretora.
