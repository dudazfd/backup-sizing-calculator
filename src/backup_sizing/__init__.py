"""Calculadora de dimensionamento de armazenamento para backup."""

from .calculator import (
    Ambiente,
    ChecagemRegra321,
    Repositorio,
    ResultadoRepositorio,
    Retencao,
    calcular_repositorio,
    checar_regra_321,
)

__all__ = [
    "Ambiente",
    "ChecagemRegra321",
    "Repositorio",
    "ResultadoRepositorio",
    "Retencao",
    "calcular_repositorio",
    "checar_regra_321",
]
__version__ = "0.1.0"
