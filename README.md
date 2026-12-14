<h1 align="center">Backup Sizing Calculator</h1>

<p align="center">
  <b>Estima quanto armazenamento um ambiente de backup precisa e avalia se a estratégia atende à regra 3-2-1.</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-MVP-8B5CF6?style=flat-square&labelColor=0D0D12" alt="Status">
  <img src="https://img.shields.io/badge/Python-3.10+-0D0D12?style=flat-square&logo=python&logoColor=8B5CF6" alt="Python">
  <img src="https://img.shields.io/badge/Streamlit-0D0D12?style=flat-square&logo=streamlit&logoColor=8B5CF6" alt="Streamlit">
  <img src="https://img.shields.io/badge/pytest-17%20testes-0D0D12?style=flat-square&logo=pytest&logoColor=8B5CF6" alt="pytest">
  <img src="https://img.shields.io/badge/licença-MIT-8B5CF6?style=flat-square&labelColor=0D0D12" alt="Licença">
</p>

<p align="center">
  <a href="#-problema">Problema</a> ·
  <a href="#-solução">Solução</a> ·
  <a href="#️-arquitetura-e-tecnologias">Arquitetura</a> ·
  <a href="#-como-executar">Como executar</a> ·
  <a href="#-demo">Demo</a> ·
  <a href="#-aprendizados">Aprendizados</a>
</p>

---

## 🎯 Problema

Em pré-vendas de infraestrutura, uma das primeiras perguntas de um projeto de backup é: **quanto disco o cliente precisa comprar?** A resposta depende de várias variáveis ao mesmo tempo: volume de dados, taxa de mudança diária, compressão, política de retenção, crescimento ao longo dos anos e quantas cópias existem. Fazer essa conta à mão em planilha é lento e fácil de errar, e muitas vezes a estratégia proposta nem atende às boas práticas de proteção de dados.

## 💡 Solução

Uma calculadora em Python, com versão de terminal e versão web, que transforma essas variáveis em uma estimativa de capacidade e aponta o que falta para a estratégia ficar segura.

**Principais funcionalidades**
- Calcula o tamanho de **full, incrementais e cadeia diária** de cada repositório
- Considera **retenção GFS** (semanal, mensal e anual), com e sem **block clone** (ReFS/XFS)
- Projeta o **crescimento composto** dos dados no horizonte escolhido
- Reserva **folga operacional** no repositório
- Suporta **vários repositórios** (ex.: local + cópia offsite em object storage)
- Verifica a **regra 3-2-1** (e 3-2-1-1 com imutabilidade) e lista as pendências
- Saída em **texto** ou **JSON** (para integrar com outras ferramentas)

## 🏗️ Arquitetura e Tecnologias

```mermaid
flowchart LR
    A[CLI<br>argparse] --> C[calculator.py<br>regras de cálculo]
    B[App web<br>Streamlit] --> C
    J[cenario.json] --> A
    C --> R[Relatório texto / JSON]
    C --> V[Checagem 3-2-1]
```

| Camada | Tecnologia | Por que escolhi |
|---|---|---|
| Regras de cálculo | Python (dataclasses) | Lógica isolada e sem dependências, fácil de testar e reutilizar |
| Terminal | argparse | Biblioteca padrão; roda em qualquer máquina com Python |
| Interface web | Streamlit | Interface interativa em poucas linhas, ideal para demonstrar o cálculo |
| Testes | pytest + GitHub Actions | Cada push roda os testes automaticamente |

**Modelo de cálculo**

| Item | Fórmula |
|---|---|
| Dados projetados | `origem × (1 + crescimento) ^ anos` |
| Full | `dados projetados × (1 − redução)` |
| Incremental diário | `dados projetados × mudança diária × (1 − redução)` |
| Cadeia diária | `full + incremental × (pontos diários − 1)` |
| Full GFS com block clone | `min(full, incremental × dias entre pontos)` |
| Full GFS sem block clone | `full` |
| Total com folga | `total ÷ (1 − folga)` |

**Decisões técnicas**
- A lógica de cálculo fica separada das interfaces. A CLI e o app web usam exatamente as mesmas funções.
- Percentuais aceitam `5` ou `0.05`, para evitar erro de digitação na CLI.
- As entradas são validadas na criação dos objetos (`__post_init__`). Um valor inválido gera erro claro em vez de resultado errado.

> ⚠️ **Estimativa educacional.** O modelo é simplificado e não substitui as calculadoras oficiais dos fabricantes, que consideram detalhes como tamanho de bloco, tipo de workload e metadados.

## 📁 Estrutura do projeto

```text
backup-sizing-calculator/
├── src/backup_sizing/
│   ├── calculator.py   # regras de cálculo e checagem 3-2-1
│   ├── cli.py          # interface de terminal
│   └── __main__.py     # permite rodar com python -m backup_sizing
├── app.py              # interface web (Streamlit)
├── examples/           # cenários de exemplo em JSON
├── tests/              # testes com pytest
└── .github/workflows/  # CI com GitHub Actions
```

## 🚀 Como executar

**Pré-requisitos:** Python 3.10 ou superior.

```bash
# 1. Clone o repositório
git clone https://github.com/dudazfd/backup-sizing-calculator.git
cd backup-sizing-calculator

# 2. Crie e ative um ambiente virtual
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Linux/Mac: source .venv/bin/activate

# 3. Instale o projeto (com a interface web e os testes)
pip install -e ".[web,dev]"
```

**Terminal, modo rápido**
```bash
backup-sizing --origem 10 --diarios 14 --semanais 4 --mensais 12
```

**Terminal, com cenário em JSON** (vários repositórios)
```bash
backup-sizing --config examples/cenario_pme.json
backup-sizing --config examples/cenario_pme.json --json
```

**Interface web**
```bash
streamlit run app.py
```

**Testes**
```bash
pytest
```

## 📸 Demo

**Terminal**
```text
==============================================================
 ESTIMATIVA DE ARMAZENAMENTO DE BACKUP
==============================================================
 Dados de origem hoje:          10,00 TB
 Projeção em 3 ano(s) (+10%/ano): 13,31 TB
 Mudança diária: 5,0%  |  Redução (compressão/dedup): 50%
--------------------------------------------------------------
 Repositório principal  [disco, local]
   Retenção: 14 diários, 4 semanais, 12 mensais, 0 anuais
   Full:                  6,66 TB
   Incremental diário:    0,33 TB
   Cadeia diária:         10,98 TB
   GFS:                   89,18 TB
   Total sem folga:       100,16 TB
   TOTAL com 20% de folga: 125,20 TB
==============================================================
 CAPACIDADE TOTAL RECOMENDADA: 125,20 TB
--------------------------------------------------------------
 Regra 3-2-1: NÃO ATENDE  (cópias=2, mídias=1, offsite=0, imutáveis=0)
   - Faltam 1 cópia(s) para chegar a 3 (produção + 2 backups).
   - Use pelo menos 2 tipos de mídia diferentes (ex.: disco + objeto/fita).
   - Mantenha pelo menos 1 cópia fora do site (offsite).
   - Recomendado (3-2-1-1-0): ter 1 cópia imutável ou offline.
==============================================================
```

**Interface web**

<!-- Rode `streamlit run app.py`, tire um print e salve em docs/img/app.png -->
<p align="center">
  <img src="docs/img/app.png" alt="Interface web da calculadora" width="720">
</p>

## 🧠 Aprendizados

- Traduzir para código um cálculo que eu fazia no trabalho me obrigou a entender cada variável: por que o block clone muda tanto o espaço dos fulls GFS e por que a folga é calculada dividindo, e não somando.
- Separar regra de negócio e interface permitiu criar a versão web sem reescrever nenhum cálculo.
- Os testes com valores conhecidos (ex.: 10 TB, 50% de redução → full de 5 TB) deram segurança para refatorar.

## 🗺️ Próximos passos

- [ ] Exportar o relatório em PDF ou CSV
- [ ] Permitir mais de dois repositórios na interface web
- [ ] Taxas de mudança diferentes por tipo de workload (VMs, bancos, arquivos)
- [ ] Publicar o app no Streamlit Community Cloud

---

<p align="center">
  Feito por <a href="https://github.com/dudazfd">Duda Santos</a> ·
  <a href="https://www.linkedin.com/in/mariaeduardaferreirasantos">LinkedIn</a>
</p>
