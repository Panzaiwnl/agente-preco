# Agente de Monitoramento de Preços (Python + Gemini + SerpApi)

Projeto educacional de **Engenharia de IA** demonstrando como construir um agente autônomo com **Function Calling (Tool Use)**, memória persistente em **SQLite** e integração com API externa (**SerpApi Google Shopping**).

## Arquitetura

```
agentepreco/
├── main.py                     # Interface interativa de chat (CLI)
├── monitor.py                  # Script para checar todos os alertas cadastrados
├── requirements.txt            # Dependências Python
├── .env                        # Chaves de API (nunca subir para o Git!)
└── src/
    ├── config.py               # Carregamento de variáveis de ambiente
    ├── database.py             # Histórico de preços e alertas (SQLite)
    ├── agent.py                # Loop do agente Gemini com Function Calling
    ├── guardrails.py           # Guardrail + Structured Outputs (Pydantic)
    └── tools/
        └── serpapi_tool.py     # Integração com SerpApi (Google Shopping)
```

## Conceitos de Engenharia de IA aplicados

1. **System Instruction**: define o papel, regras e formato de resposta do agente.
2. **Function Calling (Tool Use)**: o Gemini decide sozinho quando chamar:
   - `buscar_precos` (SerpApi)
   - `salvar_preco` (SQLite)
   - `consultar_historico` (SQLite)
   - `definir_alerta` / `listar_alertas` / `remover_alerta`
3. **Agent Loop explícito**: em `src/agent.py`, o loop envia a conversa ao LLM, intercepta `function_calls`, executa as funções Python localmente e devolve o resultado como `FunctionResponse` até o modelo produzir a resposta final.
4. **Persistência / Memória**: histórico de preços salvo em `precos.db` para comparações ao longo do tempo.
5. **Guardrails + Structured Outputs (Pydantic)**: em `src/guardrails.py`, o Gemini retorna JSON validado por Pydantic para normalizar nomes de produtos (ex: `"ps5 slim"` → `"PlayStation 5 Slim"`) e filtrar anúncios de aluguel, acessórios ou usados antes de salvar no histórico.

## Como usar

1. Ative o ambiente virtual:
   ```bash
   source .venv/bin/activate
   ```
2. Crie uma conta gratuita na [SerpApi](https://serpapi.com/) e adicione sua chave em `.env`:
   ```env
   SERPAPI_API_KEY=sua_chave_serpapi_aqui
   ```
3. Inicie o chat com o agente:
   ```bash
   python main.py
   ```
4. Para verificar todos os alertas cadastrados de uma vez:
   ```bash
   python monitor.py
   ```
