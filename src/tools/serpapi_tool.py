from typing import Any
import requests

from src.config import SERPAPI_API_KEY
from src.guardrails import filtrar_e_normalizar_ofertas

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"


def buscar_precos_google_shopping(
    produto: str,
    max_resultados: int = 5,
    pais: str = "br",
    idioma: str = "pt",
    aplicar_guardrail: bool = True,
) -> dict[str, Any]:
    """
    Busca preços reais de um produto no Google Shopping usando a SerpApi.

    Args:
        produto: Nome do produto a pesquisar (ex: "PlayStation 5 Slim", "iPhone 15 128GB").
        max_resultados: Quantidade máxima de ofertas para retornar (1 a 10).
        pais: Código do país (padrão 'br' para Brasil).
        idioma: Código do idioma (padrão 'pt' para português).

    Returns:
        Dicionário com a lista de ofertas encontradas (título, preço, loja, nota, link).
    """
    if not SERPAPI_API_KEY:
        return {
            "erro": "SERPAPI_API_KEY não configurada.",
            "instrucao": (
                "Crie uma conta gratuita em https://serpapi.com/, copie sua API key "
                "e coloque em SERPAPI_API_KEY no arquivo .env."
            ),
        }

    limite = max(1, min(int(max_resultados), 10))
    params = {
        "engine": "google_shopping",
        "q": produto,
        "gl": pais,
        "hl": idioma,
        "api_key": SERPAPI_API_KEY,
    }

    try:
        response = requests.get(SERPAPI_ENDPOINT, params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        return {"erro": f"Falha na chamada à SerpApi: {exc}"}

    if "error" in data:
        return {"erro": f"SerpApi retornou erro: {data['error']}"}

    resultados_brutos = data.get("shopping_results", [])
    ofertas: list[dict[str, Any]] = []

    for item in resultados_brutos[:limite]:
        ofertas.append(
            {
                "titulo": item.get("title", ""),
                "preco_formatado": item.get("price", ""),
                "preco_numerico": item.get("extracted_price"),
                "loja": item.get("source", "Desconhecida"),
                "avaliacao": item.get("rating"),
                "total_avaliacoes": item.get("reviews"),
                "entrega": item.get("delivery", ""),
                "link": item.get("product_link") or item.get("link", ""),
            }
        )

    if aplicar_guardrail and ofertas:
        filtrado = filtrar_e_normalizar_ofertas(produto=produto, ofertas=ofertas)
        return {
            "produto_pesquisado": produto,
            "produto_normalizado": filtrado["produto_normalizado"],
            "total_encontrado": len(ofertas),
            "total_validas": len(filtrado["ofertas_validas"]),
            "total_descartadas": len(filtrado["ofertas_descartadas"]),
            "menor_oferta": filtrado["menor_oferta"],
            "ofertas_validas": filtrado["ofertas_validas"],
            "ofertas_descartadas": filtrado["ofertas_descartadas"],
        }

    ofertas_com_preco = [o for o in ofertas if o["preco_numerico"] is not None]
    menor_oferta = (
        min(ofertas_com_preco, key=lambda o: o["preco_numerico"])
        if ofertas_com_preco
        else None
    )

    return {
        "produto_pesquisado": produto,
        "produto_normalizado": produto.strip(),
        "total_encontrado": len(ofertas),
        "total_validas": len(ofertas),
        "total_descartadas": 0,
        "menor_oferta": menor_oferta,
        "ofertas_validas": ofertas,
        "ofertas_descartadas": [],
    }
