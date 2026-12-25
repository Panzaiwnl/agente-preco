import sqlite3
from datetime import datetime
from typing import Any

from src.config import DB_PATH


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Cria as tabelas de histórico de preços e alertas, caso não existam."""
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS historico_precos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                produto TEXT NOT NULL,
                titulo_encontrado TEXT,
                loja TEXT,
                preco REAL NOT NULL,
                link TEXT,
                consultado_em TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alertas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                produto TEXT NOT NULL UNIQUE,
                preco_alvo REAL NOT NULL,
                criado_em TEXT NOT NULL
            )
            """
        )


def salvar_preco_db(
    produto: str,
    preco: float,
    loja: str = "",
    titulo_encontrado: str = "",
    link: str = "",
) -> dict[str, Any]:
    """Salva um registro de preço no histórico local."""
    agora = datetime.now().isoformat(timespec="seconds")
    with _get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO historico_precos (produto, titulo_encontrado, loja, preco, link, consultado_em)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (produto.lower().strip(), titulo_encontrado, loja, float(preco), link, agora),
        )
        registro_id = cursor.lastrowid
    return {
        "status": "ok",
        "id": registro_id,
        "produto": produto,
        "loja": loja,
        "preco": float(preco),
        "consultado_em": agora,
    }


def consultar_historico_db(produto: str, limite: int = 10) -> dict[str, Any]:
    """Consulta o histórico de preços salvos para um produto e calcula estatísticas."""
    termo = f"%{produto.lower().strip()}%"
    with _get_connection() as conn:
        rows = conn.execute(
            """
            SELECT produto, titulo_encontrado, loja, preco, link, consultado_em
            FROM historico_precos
            WHERE produto LIKE ? OR LOWER(titulo_encontrado) LIKE ?
            ORDER BY consultado_em DESC
            LIMIT ?
            """,
            (termo, termo, limite),
        ).fetchall()

    registros = [dict(r) for r in rows]
    if not registros:
        return {
            "produto": produto,
            "total_registros": 0,
            "mensagem": "Nenhum registro encontrado no histórico para este produto.",
            "registros": [],
        }

    precos = [r["preco"] for r in registros]
    return {
        "produto": produto,
        "total_registros": len(registros),
        "menor_preco": min(precos),
        "maior_preco": max(precos),
        "preco_medio": round(sum(precos) / len(precos), 2),
        "registros": registros,
    }


def definir_alerta_db(produto: str, preco_alvo: float) -> dict[str, Any]:
    """Cria ou atualiza um alerta de preço alvo para um produto."""
    agora = datetime.now().isoformat(timespec="seconds")
    nome = produto.lower().strip()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO alertas (produto, preco_alvo, criado_em)
            VALUES (?, ?, ?)
            ON CONFLICT(produto) DO UPDATE SET
                preco_alvo = excluded.preco_alvo,
                criado_em = excluded.criado_em
            """,
            (nome, float(preco_alvo), agora),
        )
    return {
        "status": "ok",
        "produto": nome,
        "preco_alvo": float(preco_alvo),
        "mensagem": f"Alerta configurado para '{nome}' quando atingir ou ficar abaixo de R$ {preco_alvo:.2f}.",
    }


def listar_alertas_db() -> list[dict[str, Any]]:
    """Lista todos os alertas de preço cadastrados."""
    with _get_connection() as conn:
        rows = conn.execute(
            "SELECT id, produto, preco_alvo, criado_em FROM alertas ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def remover_alerta_db(produto: str) -> dict[str, Any]:
    """Remove um alerta cadastrado pelo nome do produto."""
    nome = produto.lower().strip()
    with _get_connection() as conn:
        cursor = conn.execute("DELETE FROM alertas WHERE produto = ?", (nome,))
    if cursor.rowcount == 0:
        return {"status": "nao_encontrado", "mensagem": f"Nenhum alerta encontrado para '{nome}'."}
    return {"status": "ok", "mensagem": f"Alerta para '{nome}' removido com sucesso."}
