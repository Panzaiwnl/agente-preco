from typing import Any
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from src.agent import AgenteMonitorPrecos

console = Console()


def log_tool_call(nome: str, args: dict[str, Any]) -> None:
    console.print(f"  [dim cyan]⚙ Ferramenta:[/dim cyan] [bold]{nome}[/bold]({args})")


def main() -> None:
    console.print(
        Panel.fit(
            "[bold green]Agente de Monitoramento de Preços[/bold green]\n"
            "Powered by [bold]Gemini[/bold] + [bold]SerpApi[/bold]\n\n"
            "Exemplos do que você pode pedir:\n"
            "• Qual o menor preço do PlayStation 5 Slim hoje?\n"
            "• Crie um alerta para iPhone 15 abaixo de R$ 4000\n"
            "• Mostre meu histórico de preços do PlayStation 5\n"
            "• Liste meus alertas cadastrados\n\n"
            "[dim]Digite 'sair' para encerrar.[/dim]",
            border_style="green",
        )
    )

    try:
        agente = AgenteMonitorPrecos(on_tool_call=log_tool_call)
    except Exception as exc:
        console.print(f"[bold red]Erro ao iniciar o agente:[/bold red] {exc}")
        return

    while True:
        try:
            entrada = console.input("\n[bold yellow]Você:[/bold yellow] ").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\nAté mais!")
            break

        if not entrada:
            continue
        if entrada.lower() in {"sair", "exit", "quit"}:
            console.print("Até mais!")
            break

        with console.status("[bold green]Pensando...[/bold green]"):
            try:
                resposta = agente.enviar_mensagem(entrada)
            except Exception as exc:
                console.print(f"[bold red]Erro durante a execução:[/bold red] {exc}")
                continue

        console.print("\n[bold green]Agente:[/bold green]")
        console.print(Markdown(resposta))


if __name__ == "__main__":
    main()
