"""
Script de monitoramento automático de alertas.

Executa uma varredura em todos os alertas cadastrados no banco SQLite,
consulta o preço atual via SerpApi, salva no histórico e destaca
quais produtos atingiram ou ficaram abaixo do preço alvo.

Uso:
    python monitor.py
"""

from rich.console import Console
from rich.table import Table

from src.database import init_db, listar_alertas_db, salvar_preco_db
from src.tools.serpapi_tool import buscar_precos_google_shopping

console = Console()


def verificar_alertas() -> None:
    init_db()
    alertas = listar_alertas_db()

    if not alertas:
        console.print(
            "[yellow]Nenhum alerta cadastrado.[/yellow] "
            "Use o chat (`python main.py`) para criar alertas primeiro."
        )
        return

    tabela = Table(title="Relatório de Monitoramento de Preços")
    tabela.add_column("Produto", style="bold")
    tabela.add_column("Preço Alvo", justify="right")
    tabela.add_column("Menor Preço Hoje", justify="right")
    tabela.add_column("Loja")
    tabela.add_column("Status")

    for alerta in alertas:
        produto = alerta["produto"]
        preco_alvo = alerta["preco_alvo"]

        resultado = buscar_precos_google_shopping(produto=produto, max_resultados=5)
        if "erro" in resultado:
            tabela.add_row(
                produto,
                f"R$ {preco_alvo:,.2f}",
                "-",
                "-",
                f"[red]{resultado['erro']}[/red]",
            )
            continue

        menor = resultado.get("menor_oferta")
        if not menor or menor.get("preco_numerico") is None:
            tabela.add_row(
                produto,
                f"R$ {preco_alvo:,.2f}",
                "-",
                "-",
                "[yellow]Sem ofertas com preço[/yellow]",
            )
            continue

        preco_atual = float(menor["preco_numerico"])
        loja = menor.get("loja", "-")

        salvar_preco_db(
            produto=produto,
            preco=preco_atual,
            loja=loja,
            titulo_encontrado=menor.get("titulo", ""),
            link=menor.get("link", ""),
        )

        if preco_atual <= preco_alvo:
            status = "[bold green]ALERTA ATINGIDO![/bold green]"
        else:
            diferenca = preco_atual - preco_alvo
            status = f"[dim]+R$ {diferenca:,.2f} acima[/dim]"

        tabela.add_row(
            produto,
            f"R$ {preco_alvo:,.2f}",
            f"R$ {preco_atual:,.2f}",
            loja,
            status,
        )

    console.print(tabela)


if __name__ == "__main__":
    verificar_alertas()
