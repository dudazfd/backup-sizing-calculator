"""Interface de linha de comando.

Exemplos:
    python -m backup_sizing --origem 20 --diarios 14 --semanais 4 --mensais 12
    python -m backup_sizing --config examples/cenario_pme.json
    python -m backup_sizing --config examples/cenario_pme.json --json
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .calculator import (
    Ambiente,
    Repositorio,
    Retencao,
    calcular_repositorio,
    checar_regra_321,
)


def _pct(valor: float) -> float:
    """Aceita 5 ou 0.05 para 5%."""
    return valor / 100 if valor > 1 else valor


def carregar_config(caminho: Path) -> tuple[Ambiente, list[Repositorio]]:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    amb = dados["ambiente"]
    ambiente = Ambiente(
        dados_origem_tb=amb["dados_origem_tb"],
        taxa_mudanca_diaria=_pct(amb.get("taxa_mudanca_diaria_pct", 5)),
        reducao_dados=_pct(amb.get("reducao_dados_pct", 50)),
        crescimento_anual=_pct(amb.get("crescimento_anual_pct", 10)),
        horizonte_anos=amb.get("horizonte_anos", 3),
    )
    repos = []
    for r in dados["repositorios"]:
        ret = r.get("retencao", {})
        repos.append(
            Repositorio(
                nome=r["nome"],
                retencao=Retencao(
                    pontos_diarios=ret.get("pontos_diarios", 14),
                    semanais=ret.get("semanais", 0),
                    mensais=ret.get("mensais", 0),
                    anuais=ret.get("anuais", 0),
                ),
                tipo_midia=r.get("tipo_midia", "disco"),
                offsite=r.get("offsite", False),
                imutavel=r.get("imutavel", False),
                block_clone=r.get("block_clone", True),
                folga=_pct(r.get("folga_pct", 20)),
            )
        )
    return ambiente, repos


def montar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="backup-sizing",
        description="Estima o armazenamento de backup e avalia a regra 3-2-1.",
    )
    p.add_argument("--config", type=Path, help="Arquivo JSON com ambiente e repositórios")
    p.add_argument("--origem", type=float, help="Dados de origem em TB")
    p.add_argument("--mudanca", type=float, default=5, help="Taxa de mudança diária em %% (padrão 5)")
    p.add_argument("--reducao", type=float, default=50, help="Redução por compressão/dedup em %% (padrão 50)")
    p.add_argument("--crescimento", type=float, default=10, help="Crescimento anual em %% (padrão 10)")
    p.add_argument("--anos", type=int, default=3, help="Horizonte de crescimento em anos (padrão 3)")
    p.add_argument("--diarios", type=int, default=14, help="Pontos de restauração diários (padrão 14)")
    p.add_argument("--semanais", type=int, default=0, help="Fulls semanais GFS")
    p.add_argument("--mensais", type=int, default=0, help="Fulls mensais GFS")
    p.add_argument("--anuais", type=int, default=0, help="Fulls anuais GFS")
    p.add_argument("--folga", type=float, default=20, help="Espaço livre reservado em %% (padrão 20)")
    p.add_argument("--sem-block-clone", action="store_true", help="Repositório sem ReFS/XFS block clone")
    p.add_argument("--json", action="store_true", help="Saída em JSON")
    return p


def _fmt(tb: float) -> str:
    return f"{tb:,.2f} TB".replace(",", "X").replace(".", ",").replace("X", ".")


def imprimir_relatorio(ambiente: Ambiente, repos: list[Repositorio]) -> None:
    print("=" * 62)
    print(" ESTIMATIVA DE ARMAZENAMENTO DE BACKUP")
    print("=" * 62)
    print(f" Dados de origem hoje:          {_fmt(ambiente.dados_origem_tb)}")
    print(f" Projeção em {ambiente.horizonte_anos} ano(s) "
          f"(+{ambiente.crescimento_anual:.0%}/ano): {_fmt(ambiente.dados_projetados_tb)}")
    mudanca = f"{ambiente.taxa_mudanca_diaria:.1%}".replace(".", ",")
    print(f" Mudança diária: {mudanca}  |  "
          f"Redução (compressão/dedup): {ambiente.reducao_dados:.0%}")

    total_geral = 0.0
    for repo in repos:
        res = calcular_repositorio(ambiente, repo)
        total_geral += res.total_com_folga_tb
        r = repo.retencao
        print("-" * 62)
        flags = [repo.tipo_midia, "offsite" if repo.offsite else "local"]
        if repo.imutavel:
            flags.append("imutável")
        print(f" {repo.nome}  [{', '.join(flags)}]")
        print(f"   Retenção: {r.pontos_diarios} diários, {r.semanais} semanais, "
              f"{r.mensais} mensais, {r.anuais} anuais")
        print(f"   Full:                  {_fmt(res.full_tb)}")
        print(f"   Incremental diário:    {_fmt(res.incremental_tb)}")
        print(f"   Cadeia diária:         {_fmt(res.cadeia_diaria_tb)}")
        print(f"   GFS:                   {_fmt(res.gfs_tb)}")
        print(f"   Total sem folga:       {_fmt(res.total_sem_folga_tb)}")
        print(f"   TOTAL com {repo.folga:.0%} de folga: {_fmt(res.total_com_folga_tb)}")

    print("=" * 62)
    print(f" CAPACIDADE TOTAL RECOMENDADA: {_fmt(total_geral)}")

    check = checar_regra_321(repos)
    print("-" * 62)
    status = "ATENDE" if check.atende_321 else "NÃO ATENDE"
    print(f" Regra 3-2-1: {status}  (cópias={check.copias}, mídias={check.tipos_midia}, "
          f"offsite={check.copias_offsite}, imutáveis={check.copias_imutaveis})")
    for item in check.pendencias():
        print(f"   - {item}")
    print("=" * 62)
    print(" Estimativa educacional: valide com a calculadora oficial do fabricante.")


def gerar_json(ambiente: Ambiente, repos: list[Repositorio]) -> dict:
    check = checar_regra_321(repos)
    resultados = [asdict(calcular_repositorio(ambiente, r)) for r in repos]
    return {
        "dados_projetados_tb": ambiente.dados_projetados_tb,
        "repositorios": resultados,
        "capacidade_total_tb": sum(r["total_com_folga_tb"] for r in resultados),
        "regra_321": {**asdict(check), "atende_321": check.atende_321,
                      "atende_3211": check.atende_3211, "pendencias": check.pendencias()},
    }


def main(argv: list[str] | None = None) -> int:
    args = montar_parser().parse_args(argv)
    try:
        if args.config:
            ambiente, repos = carregar_config(args.config)
        elif args.origem is not None:
            ambiente = Ambiente(
                dados_origem_tb=args.origem,
                taxa_mudanca_diaria=_pct(args.mudanca),
                reducao_dados=_pct(args.reducao),
                crescimento_anual=_pct(args.crescimento),
                horizonte_anos=args.anos,
            )
            repos = [
                Repositorio(
                    nome="Repositório principal",
                    retencao=Retencao(args.diarios, args.semanais, args.mensais, args.anuais),
                    block_clone=not args.sem_block_clone,
                    folga=_pct(args.folga),
                )
            ]
        else:
            print("Informe --config ARQUIVO.json ou --origem TB. Use --help para ver as opções.",
                  file=sys.stderr)
            return 2
    except (ValueError, KeyError, json.JSONDecodeError) as erro:
        print(f"Erro na entrada: {erro}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(gerar_json(ambiente, repos), indent=2, ensure_ascii=False))
    else:
        imprimir_relatorio(ambiente, repos)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
