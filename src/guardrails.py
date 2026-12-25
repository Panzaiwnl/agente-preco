"""
Módulo de Guardrails e Saída Estruturada (Structured Outputs com Pydantic).

Responsável por:
1. Normalizar o nome do produto pesquisado (ex: "ps5 slim" -> "PlayStation 5 Slim")
   para manter o histórico no SQLite consistente.
2. Classificar cada oferta retornada pela SerpApi usando JSON validado por Pydantic,
   filtrando anúncios "pegadinha" (aluguel/assinatura, acessórios, peças, usados)
   antes de calcular o menor preço ou salvar no banco.
"""

from enum import Enum
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from src.config import GEMINI_API_KEY, GEMINI_MODEL


class CategoriaOferta(str, Enum):
    PRODUTO_PRINCIPAL = "produto_principal"
    ACESSORIO = "acessorio"
    USADO = "usado"
    ALUGUEL = "aluguel"
    OUTRO = "outro"


class OfertaClassificada(BaseModel):
    indice: int = Field(description="Índice da oferta na lista recebida (começando em 0).")
    categoria: CategoriaOferta = Field(
        description=(
            "Classificação da oferta: 'produto_principal' (produto novo/original buscado), "
            "'acessorio' (capa, película, controle avulso, cabo, suporte), "
            "'usado' (seminovo, recondicionado, vitrine), "
            "'aluguel' (assinatura mensal, locação como Allu, etc.), "
            "'outro' (produto diferente do buscado)."
        )
    )
    valido_para_compra: bool = Field(
        description="True apenas se for o produto principal novo para compra definitiva."
    )
    motivo: str = Field(
        description="Explicação curta em português (até 12 palavras) do motivo da classificação."
    )


class ResultadoFiltroOfertas(BaseModel):
    produto_normalizado: str = Field(
        description=(
            "Nome canônico e padronizado do produto buscado para usar no banco de dados "
            "(ex: 'ps5 slim' -> 'PlayStation 5 Slim', 'iphone 15 128' -> 'iPhone 15 128GB')."
        )
    )
    ofertas: list[OfertaClassificada] = Field(
        description="Lista com a classificação de cada oferta recebida."
    )


_GUARDRAIL_PROMPT = """
Você é um classificador rigoroso de ofertas de e-commerce brasileiro (guardrail de qualidade).

Sua tarefa:
1. Normalizar o nome do produto pesquisado para um nome canônico limpo e consistente
   (ex: "ps5 slim" -> "PlayStation 5 Slim", "macbook neo" -> "MacBook Neo").
2. Analisar cada oferta da lista (título, loja e preço) e classificar corretamente:
   - `produto_principal`: é exatamente o produto principal buscado, novo, para compra definitiva.
   - `aluguel`: serviços de assinatura/locação mensal (ex: Allu, assinatura, mensalidade, preço muito abaixo do mercado por ser parcela/mensalidade).
   - `acessorio`: capas, películas, cabos, controles avulsos, adesivos, suportes, fontes.
   - `usado`: usado, seminovo, recondicionado, open box, vitrine.
   - `outro`: modelo diferente, versão errada ou item não relacionado.

Marque `valido_para_compra = true` SOMENTE quando `categoria == "produto_principal"`.
""".strip()


def filtrar_e_normalizar_ofertas(
    produto: str,
    ofertas: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Aplica guardrail com Structured Output (Gemini + Pydantic) sobre as ofertas da SerpApi.

    Retorna:
        Dicionário com `produto_normalizado`, `ofertas_validas`, `ofertas_descartadas`
        e `menor_oferta` (calculada apenas sobre as ofertas válidas).
    """
    if not ofertas or not GEMINI_API_KEY:
        ofertas_com_preco = [o for o in ofertas if o.get("preco_numerico") is not None]
        menor = (
            min(ofertas_com_preco, key=lambda o: o["preco_numerico"])
            if ofertas_com_preco
            else None
        )
        return {
            "produto_normalizado": produto.strip(),
            "menor_oferta": menor,
            "ofertas_validas": ofertas,
            "ofertas_descartadas": [],
        }

    resumo_ofertas = [
        {
            "indice": idx,
            "titulo": o.get("titulo", ""),
            "loja": o.get("loja", ""),
            "preco_formatado": o.get("preco_formatado", ""),
            "preco_numerico": o.get("preco_numerico"),
        }
        for idx, o in enumerate(ofertas)
    ]

    prompt_usuario = (
        f"Produto pesquisado: {produto}\n\n"
        f"Ofertas encontradas:\n{resumo_ofertas}"
    )

    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt_usuario,
        config=types.GenerateContentConfig(
            system_instruction=_GUARDRAIL_PROMPT,
            response_mime_type="application/json",
            response_schema=ResultadoFiltroOfertas,
            temperature=0.0,
        ),
    )

    # Validação automática via Pydantic
    resultado = ResultadoFiltroOfertas.model_validate_json(response.text)

    mapa_classificacao = {item.indice: item for item in resultado.ofertas}
    ofertas_validas: list[dict[str, Any]] = []
    ofertas_descartadas: list[dict[str, Any]] = []

    for idx, oferta in enumerate(ofertas):
        classif = mapa_classificacao.get(idx)
        oferta_enriquecida = dict(oferta)
        if classif is None:
            ofertas_validas.append(oferta_enriquecida)
            continue

        oferta_enriquecida["categoria"] = classif.categoria.value
        oferta_enriquecida["motivo_guardrail"] = classif.motivo

        if (
            classif.valido_para_compra
            and classif.categoria == CategoriaOferta.PRODUTO_PRINCIPAL
        ):
            ofertas_validas.append(oferta_enriquecida)
        else:
            ofertas_descartadas.append(oferta_enriquecida)

    validas_com_preco = [
        o for o in ofertas_validas if o.get("preco_numerico") is not None
    ]
    menor_oferta = (
        min(validas_com_preco, key=lambda o: o["preco_numerico"])
        if validas_com_preco
        else None
    )

    return {
        "produto_normalizado": resultado.produto_normalizado.strip(),
        "menor_oferta": menor_oferta,
        "ofertas_validas": ofertas_validas,
        "ofertas_descartadas": ofertas_descartadas,
    }
