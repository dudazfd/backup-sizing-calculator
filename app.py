"""Interface web da calculadora.  Execute com:  streamlit run app.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import streamlit as st  # noqa: E402

from backup_sizing import (  # noqa: E402
    Ambiente,
    Repositorio,
    Retencao,
    calcular_repositorio,
    checar_regra_321,
)

st.set_page_config(page_title="Backup Sizing Calculator", page_icon="💾", layout="wide")
st.title("💾 Backup Sizing Calculator")
st.caption("Estimativa de armazenamento de backup com retenção GFS e checagem da regra 3-2-1. "
           "Uso educacional: valide com a calculadora oficial do fabricante.")

with st.sidebar:
    st.header("Ambiente")
    origem = st.number_input("Dados de origem (TB)", min_value=0.1, value=20.0, step=1.0)
    mudanca = st.slider("Taxa de mudança diária (%)", 0.0, 30.0, 5.0, 0.5)
    reducao = st.slider("Redução por compressão/dedup (%)", 0, 90, 50)
    crescimento = st.slider("Crescimento anual (%)", 0, 100, 10)
    anos = st.slider("Horizonte (anos)", 0, 10, 3)

ambiente = Ambiente(origem, mudanca / 100, reducao / 100, crescimento / 100, anos)


def formulario_repo(chave: str, nome_padrao: str, offsite: bool, midia: str) -> Repositorio | None:
    ativo = st.checkbox("Usar este repositório", value=True, key=f"{chave}_ativo")
    nome = st.text_input("Nome", nome_padrao, key=f"{chave}_nome")
    midias = ["disco", "objeto", "fita"]
    tipo = st.selectbox("Tipo de mídia", midias, index=midias.index(midia), key=f"{chave}_midia")
    c1, c2, c3 = st.columns(3)
    off = c1.checkbox("Offsite", offsite, key=f"{chave}_off")
    imut = c2.checkbox("Imutável", True, key=f"{chave}_imut")
    clone = c3.checkbox("Block clone", True, key=f"{chave}_clone",
                        help="ReFS/XFS: fulls GFS ocupam só os blocos alterados")
    c1, c2, c3, c4 = st.columns(4)
    diarios = c1.number_input("Diários", 1, 365, 14, key=f"{chave}_d")
    semanais = c2.number_input("Semanais", 0, 52, 4, key=f"{chave}_s")
    mensais = c3.number_input("Mensais", 0, 120, 3 if not offsite else 12, key=f"{chave}_m")
    anuais = c4.number_input("Anuais", 0, 20, 0 if not offsite else 1, key=f"{chave}_a")
    folga = st.slider("Folga (%)", 0, 50, 20, key=f"{chave}_folga")
    if not ativo:
        return None
    return Repositorio(nome, Retencao(int(diarios), int(semanais), int(mensais), int(anuais)),
                       tipo, off, imut, clone, folga / 100)


col1, col2 = st.columns(2)
with col1:
    st.subheader("Repositório principal")
    r1 = formulario_repo("r1", "Repositório local", False, "disco")
with col2:
    st.subheader("Cópia secundária")
    r2 = formulario_repo("r2", "Cópia offsite (S3)", True, "objeto")

repos = [r for r in (r1, r2) if r is not None]

st.divider()
m1, m2, m3 = st.columns(3)
m1.metric("Origem hoje", f"{ambiente.dados_origem_tb:,.1f} TB")
m2.metric(f"Origem em {anos} ano(s)", f"{ambiente.dados_projetados_tb:,.1f} TB")

if not repos:
    st.warning("Ative pelo menos um repositório.")
    st.stop()

resultados = [calcular_repositorio(ambiente, r) for r in repos]
m3.metric("Capacidade total recomendada", f"{sum(r.total_com_folga_tb for r in resultados):,.1f} TB")

st.subheader("Detalhamento")
st.dataframe(
    [
        {
            "Repositório": r.nome,
            "Full (TB)": round(r.full_tb, 2),
            "Incremental (TB)": round(r.incremental_tb, 2),
            "Cadeia diária (TB)": round(r.cadeia_diaria_tb, 2),
            "GFS (TB)": round(r.gfs_tb, 2),
            "Total c/ folga (TB)": round(r.total_com_folga_tb, 2),
        }
        for r in resultados
    ],
    width="stretch",
    hide_index=True,
)

st.subheader("Regra 3-2-1")
check = checar_regra_321(repos)
if check.atende_3211:
    st.success("Atende 3-2-1 e tem cópia imutável (3-2-1-1).")
elif check.atende_321:
    st.info("Atende 3-2-1. Considere uma cópia imutável.")
else:
    st.error("Não atende a regra 3-2-1.")
for item in check.pendencias():
    st.write(f"- {item}")
