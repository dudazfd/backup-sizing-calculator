"""Cálculo de armazenamento para repositórios de backup.

Modelo simplificado de estimativa (educacional), inspirado em como ferramentas
de sizing trabalham:

- Backup full      = dados de origem x (1 - redução por compressão/dedup)
- Incremental      = dados de origem x taxa de mudança diária x (1 - redução)
- Cadeia diária    = 1 full + (pontos de restauração - 1) incrementais
- GFS (semanal, mensal, anual) = fulls extras. Com block clone (ReFS/XFS),
  cada full GFS ocupa só os blocos que mudaram desde o anterior.
- Crescimento      = os dados de origem crescem X% ao ano durante o horizonte.
- Folga            = espaço livre reservado para operações (merge, etc.).

Não substitui as calculadoras oficiais dos fabricantes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Dias aproximados entre pontos GFS (usado no cálculo com block clone).
DIAS_SEMANA = 7
DIAS_MES = 30
DIAS_ANO = 365


@dataclass(frozen=True)
class Retencao:
    """Política de retenção de um repositório."""

    pontos_diarios: int = 14
    semanais: int = 0
    mensais: int = 0
    anuais: int = 0

    def __post_init__(self) -> None:
        if self.pontos_diarios < 1:
            raise ValueError("pontos_diarios deve ser pelo menos 1")
        for nome in ("semanais", "mensais", "anuais"):
            if getattr(self, nome) < 0:
                raise ValueError(f"{nome} não pode ser negativo")


@dataclass(frozen=True)
class Ambiente:
    """Dados do ambiente protegido."""

    dados_origem_tb: float
    taxa_mudanca_diaria: float = 0.05  # 5%
    reducao_dados: float = 0.50  # 50% de economia com compressão + dedup
    crescimento_anual: float = 0.10  # 10% ao ano
    horizonte_anos: int = 3

    def __post_init__(self) -> None:
        if self.dados_origem_tb <= 0:
            raise ValueError("dados_origem_tb deve ser maior que zero")
        if not 0 <= self.taxa_mudanca_diaria <= 1:
            raise ValueError("taxa_mudanca_diaria deve estar entre 0 e 1")
        if not 0 <= self.reducao_dados < 1:
            raise ValueError("reducao_dados deve estar entre 0 e 1 (exclusivo)")
        if self.crescimento_anual < 0:
            raise ValueError("crescimento_anual não pode ser negativo")
        if self.horizonte_anos < 0:
            raise ValueError("horizonte_anos não pode ser negativo")

    @property
    def dados_projetados_tb(self) -> float:
        """Volume de origem ao final do horizonte, com crescimento composto."""
        return self.dados_origem_tb * (1 + self.crescimento_anual) ** self.horizonte_anos


@dataclass(frozen=True)
class Repositorio:
    """Um destino de backup (ex.: repositório local, cópia offsite)."""

    nome: str
    retencao: Retencao
    tipo_midia: str = "disco"  # disco, fita, objeto (S3), etc.
    offsite: bool = False
    imutavel: bool = False
    block_clone: bool = True
    folga: float = 0.20  # 20% de espaço livre

    def __post_init__(self) -> None:
        if not 0 <= self.folga < 1:
            raise ValueError("folga deve estar entre 0 e 1 (exclusivo)")


@dataclass
class ResultadoRepositorio:
    nome: str
    full_tb: float
    incremental_tb: float
    cadeia_diaria_tb: float
    gfs_tb: float
    total_sem_folga_tb: float
    total_com_folga_tb: float
    detalhes: dict[str, float] = field(default_factory=dict)


@dataclass
class ChecagemRegra321:
    copias: int
    tipos_midia: int
    copias_offsite: int
    copias_imutaveis: int

    @property
    def atende_321(self) -> bool:
        return self.copias >= 3 and self.tipos_midia >= 2 and self.copias_offsite >= 1

    @property
    def atende_3211(self) -> bool:
        return self.atende_321 and self.copias_imutaveis >= 1

    def pendencias(self) -> list[str]:
        itens = []
        if self.copias < 3:
            itens.append(f"Faltam {3 - self.copias} cópia(s) para chegar a 3 (produção + 2 backups).")
        if self.tipos_midia < 2:
            itens.append("Use pelo menos 2 tipos de mídia diferentes (ex.: disco + objeto/fita).")
        if self.copias_offsite < 1:
            itens.append("Mantenha pelo menos 1 cópia fora do site (offsite).")
        if self.copias_imutaveis < 1:
            itens.append("Recomendado (3-2-1-1-0): ter 1 cópia imutável ou offline.")
        return itens


def _tamanho_gfs(full: float, incremental: float, quantidade: int, intervalo_dias: int,
                 block_clone: bool) -> float:
    if quantidade == 0:
        return 0.0
    if block_clone:
        por_ponto = min(full, incremental * intervalo_dias)
    else:
        por_ponto = full
    return por_ponto * quantidade


def calcular_repositorio(ambiente: Ambiente, repo: Repositorio) -> ResultadoRepositorio:
    """Calcula o armazenamento de um repositório no fim do horizonte de crescimento."""
    origem = ambiente.dados_projetados_tb
    fator = 1 - ambiente.reducao_dados

    full = origem * fator
    incremental = origem * ambiente.taxa_mudanca_diaria * fator

    r = repo.retencao
    cadeia = full + incremental * (r.pontos_diarios - 1)

    semanal = _tamanho_gfs(full, incremental, r.semanais, DIAS_SEMANA, repo.block_clone)
    mensal = _tamanho_gfs(full, incremental, r.mensais, DIAS_MES, repo.block_clone)
    anual = _tamanho_gfs(full, incremental, r.anuais, DIAS_ANO, repo.block_clone)
    gfs = semanal + mensal + anual

    total = cadeia + gfs
    total_com_folga = total / (1 - repo.folga)

    return ResultadoRepositorio(
        nome=repo.nome,
        full_tb=full,
        incremental_tb=incremental,
        cadeia_diaria_tb=cadeia,
        gfs_tb=gfs,
        total_sem_folga_tb=total,
        total_com_folga_tb=total_com_folga,
        detalhes={"gfs_semanal_tb": semanal, "gfs_mensal_tb": mensal, "gfs_anual_tb": anual},
    )


def checar_regra_321(repositorios: list[Repositorio]) -> ChecagemRegra321:
    """Avalia a estratégia: a cópia de produção conta como 1 cópia em disco, no site."""
    tipos = {"disco"} | {r.tipo_midia.lower() for r in repositorios}
    return ChecagemRegra321(
        copias=1 + len(repositorios),
        tipos_midia=len(tipos),
        copias_offsite=sum(1 for r in repositorios if r.offsite),
        copias_imutaveis=sum(1 for r in repositorios if r.imutavel),
    )
