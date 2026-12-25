from typing import Any, Callable
from google import genai
from google.genai import types

from src.config import GEMINI_API_KEY, GEMINI_MODEL
from src.database import (
    consultar_historico_db,
    definir_alerta_db,
    init_db,
    listar_alertas_db,
    remover_alerta_db,
    salvar_preco_db,
)
from src.tools.serpapi_tool import buscar_precos_google_shopping

SYSTEM_INSTRUCTION = """
Você é um Agente de Monitoramento de Preços inteligente, especializado no mercado brasileiro (BRL / R$).

Seu papel:
1. Ajudar o usuário a pesquisar preços reais de produtos usando a ferramenta `buscar_precos`.
   - Essa ferramenta já aplica um guardrail automático com Pydantic que normaliza o nome do produto (`produto_normalizado`) e separa `ofertas_validas` (produto principal novo) de `ofertas_descartadas` (aluguel, assinatura, acessórios, usados).
2. Sempre que houver `menor_oferta` válida, salvar automaticamente no histórico usando `salvar_preco` com o `produto_normalizado` (nunca salve ofertas descartadas no histórico).
3. Consultar o histórico com `consultar_historico` quando o usuário perguntar se o preço está bom, se caiu ou subiu, ou quiser comparações.
4. Gerenciar alertas de preço alvo usando `definir_alerta`, `listar_alertas` e `remover_alerta` (sempre usando nomes normalizados).
5. Responder sempre em português do Brasil, de forma clara, objetiva e organizada (com nome do produto, loja, preço formatado em R$ e link quando disponível). Se o guardrail descartou anúncios (ex: aluguel ou acessório), mencione brevemente ao final que eles foram filtrados.

Regras importantes:
- Nunca invente preços ou links. Use apenas dados retornados pelas ferramentas.
- Se a SerpApi retornar erro de chave não configurada, explique claramente ao usuário como configurar `SERPAPI_API_KEY` no arquivo `.env`.
""".strip()


# --- Ferramentas expostas ao LLM (Function Calling) ---


def buscar_precos(produto: str, max_resultados: int = 5) -> dict[str, Any]:
    """Busca preços atuais de um produto no Google Shopping Brasil via SerpApi.

    Args:
        produto: Nome ou modelo do produto a buscar.
        max_resultados: Número máximo de ofertas a retornar (entre 1 e 10).
    """
    return buscar_precos_google_shopping(produto=produto, max_resultados=max_resultados)


def salvar_preco(
    produto: str,
    preco: float,
    loja: str = "",
    titulo_encontrado: str = "",
    link: str = "",
) -> dict[str, Any]:
    """Salva o preço encontrado de um produto no banco de dados SQLite local para histórico.

    Args:
        produto: Nome normalizado do produto pesquisado.
        preco: Preço numérico em reais (ex: 3499.90).
        loja: Nome da loja onde o produto foi encontrado.
        titulo_encontrado: Título completo do anúncio.
        link: URL da oferta.
    """
    return salvar_preco_db(
        produto=produto,
        preco=preco,
        loja=loja,
        titulo_encontrado=titulo_encontrado,
        link=link,
    )


def consultar_historico(produto: str, limite: int = 10) -> dict[str, Any]:
    """Consulta o histórico de preços salvos no banco de dados para um produto.

    Args:
        produto: Nome do produto para buscar no histórico.
        limite: Quantidade máxima de registros recentes a retornar.
    """
    return consultar_historico_db(produto=produto, limite=limite)


def definir_alerta(produto: str, preco_alvo: float) -> dict[str, Any]:
    """Define ou atualiza um alerta de preço alvo para um produto.

    Args:
        produto: Nome do produto a monitorar.
        preco_alvo: Valor máximo desejado em reais (ex: 3200.0).
    """
    return definir_alerta_db(produto=produto, preco_alvo=preco_alvo)


def listar_alertas() -> dict[str, Any]:
    """Lista todos os alertas de preço cadastrados pelo usuário."""
    alertas = listar_alertas_db()
    return {"total": len(alertas), "alertas": alertas}


def remover_alerta(produto: str) -> dict[str, Any]:
    """Remove um alerta de preço cadastrado.

    Args:
        produto: Nome exato do produto cujo alerta deve ser removido.
    """
    return remover_alerta_db(produto=produto)


TOOLS_LIST: list[Callable[..., Any]] = [
    buscar_precos,
    salvar_preco,
    consultar_historico,
    definir_alerta,
    listar_alertas,
    remover_alerta,
]

TOOLS_MAP: dict[str, Callable[..., Any]] = {fn.__name__: fn for fn in TOOLS_LIST}


class AgenteMonitorPrecos:
    """Agente conversacional com loop explícito de Function Calling usando Gemini."""

    def __init__(
        self,
        on_tool_call: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        if not GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY não encontrada. Configure no arquivo .env."
            )

        init_db()

        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.model = GEMINI_MODEL
        self.on_tool_call = on_tool_call
        self.history: list[types.Content] = []
        self.config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=TOOLS_LIST,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
            temperature=0.2,
        )

    def enviar_mensagem(self, mensagem: str, max_passos: int = 8) -> str:
        """Envia uma mensagem do usuário e executa o loop de raciocínio + ferramentas."""
        self.history.append(
            types.Content(role="user", parts=[types.Part.from_text(text=mensagem)])
        )

        for _ in range(max_passos):
            response = self.client.models.generate_content(
                model=self.model,
                contents=self.history,
                config=self.config,
            )

            candidate = response.candidates[0]
            self.history.append(candidate.content)

            if not response.function_calls:
                return response.text or "(Sem resposta em texto do modelo.)"

            # Executa cada ferramenta solicitada pelo modelo e devolve o resultado
            tool_response_parts: list[types.Part] = []
            for call in response.function_calls:
                nome = call.name
                args = dict(call.args or {})

                if self.on_tool_call:
                    self.on_tool_call(nome, args)

                func = TOOLS_MAP.get(nome)
                if func is None:
                    resultado: dict[str, Any] = {
                        "erro": f"Ferramenta desconhecida: {nome}"
                    }
                else:
                    try:
                        resultado = func(**args)
                    except Exception as exc:
                        resultado = {"erro": f"Erro ao executar {nome}: {exc}"}

                tool_response_parts.append(
                    types.Part.from_function_response(
                        name=nome,
                        response=resultado,
                    )
                )

            self.history.append(
                types.Content(role="user", parts=tool_response_parts)
            )

        return "Limite máximo de chamadas de ferramentas atingido nesta interação."
