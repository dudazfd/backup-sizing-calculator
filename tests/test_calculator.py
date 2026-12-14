import json
from pathlib import Path

import pytest

from backup_sizing import (
    Ambiente,
    Repositorio,
    Retencao,
    calcular_repositorio,
    checar_regra_321,
)
from backup_sizing.cli import main

EXEMPLO = Path(__file__).parent.parent / "examples" / "cenario_pme.json"


def ambiente_simples(**kw):
    base = dict(dados_origem_tb=10, taxa_mudanca_diaria=0.05, reducao_dados=0.5,
                crescimento_anual=0, horizonte_anos=0)
    base.update(kw)
    return Ambiente(**base)


def test_full_e_incremental():
    res = calcular_repositorio(ambiente_simples(), Repositorio("r", Retencao(1), folga=0))
    assert res.full_tb == pytest.approx(5.0)
    assert res.incremental_tb == pytest.approx(0.25)
    assert res.total_sem_folga_tb == pytest.approx(5.0)


def test_cadeia_diaria():
    res = calcular_repositorio(ambiente_simples(), Repositorio("r", Retencao(14), folga=0))
    # 1 full (5 TB) + 13 incrementais de 0,25 TB
    assert res.cadeia_diaria_tb == pytest.approx(5 + 13 * 0.25)


def test_crescimento_composto():
    amb = ambiente_simples(crescimento_anual=0.10, horizonte_anos=2)
    assert amb.dados_projetados_tb == pytest.approx(10 * 1.1 ** 2)


def test_gfs_sem_block_clone_usa_full_inteiro():
    repo = Repositorio("r", Retencao(1, semanais=4), block_clone=False, folga=0)
    res = calcular_repositorio(ambiente_simples(), repo)
    assert res.gfs_tb == pytest.approx(4 * 5.0)


def test_gfs_com_block_clone_usa_blocos_alterados():
    repo = Repositorio("r", Retencao(1, semanais=4), block_clone=True, folga=0)
    res = calcular_repositorio(ambiente_simples(), repo)
    # 7 dias x 0,25 TB = 1,75 TB por semanal
    assert res.gfs_tb == pytest.approx(4 * 1.75)


def test_gfs_block_clone_nunca_passa_do_full():
    repo = Repositorio("r", Retencao(1, anuais=1), block_clone=True, folga=0)
    res = calcular_repositorio(ambiente_simples(), repo)
    assert res.gfs_tb == pytest.approx(5.0)


def test_folga():
    res = calcular_repositorio(ambiente_simples(), Repositorio("r", Retencao(1), folga=0.2))
    assert res.total_com_folga_tb == pytest.approx(5.0 / 0.8)


def test_regra_321_atendida():
    repos = [
        Repositorio("local", Retencao(14)),
        Repositorio("nuvem", Retencao(30), tipo_midia="objeto", offsite=True, imutavel=True),
    ]
    check = checar_regra_321(repos)
    assert check.atende_321 and check.atende_3211
    assert check.pendencias() == []


def test_regra_321_com_pendencias():
    check = checar_regra_321([Repositorio("local", Retencao(14))])
    assert not check.atende_321
    assert len(check.pendencias()) == 4


@pytest.mark.parametrize("kw", [
    {"dados_origem_tb": 0},
    {"taxa_mudanca_diaria": 1.5},
    {"reducao_dados": 1},
    {"crescimento_anual": -0.1},
])
def test_validacao_ambiente(kw):
    with pytest.raises(ValueError):
        ambiente_simples(**kw)


def test_validacao_retencao():
    with pytest.raises(ValueError):
        Retencao(pontos_diarios=0)


def test_cli_modo_rapido(capsys):
    assert main(["--origem", "20", "--diarios", "14", "--semanais", "4"]) == 0
    saida = capsys.readouterr().out
    assert "CAPACIDADE TOTAL RECOMENDADA" in saida
    assert "NÃO ATENDE" in saida


def test_cli_config_json(capsys):
    assert main(["--config", str(EXEMPLO), "--json"]) == 0
    dados = json.loads(capsys.readouterr().out)
    assert len(dados["repositorios"]) == 2
    assert dados["regra_321"]["atende_321"] is True
    assert dados["capacidade_total_tb"] > 0


def test_cli_sem_argumentos():
    assert main([]) == 2
