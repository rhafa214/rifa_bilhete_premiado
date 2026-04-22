import streamlit as st
import pandas as pd
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from PIL import Image, ImageDraw, ImageFont
import io
from datetime import datetime
import random
import time
import re
import urllib.parse

# --- CONFIGURAÇÕES DO SISTEMA ---
SENHA_ADMIN = "1234"
NOME_PLANILHA = "DB_Bilhete_Premiado" # Crie uma nova planilha com este nome

st.set_page_config(page_title="Gerador de Bilhetes Premiados", layout="wide", page_icon="🎫")

# --- CONEXÃO GOOGLE SHEETS ---
def conectar():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    try:
        # Tenta pegar dos secrets (funciona local e no Cloud)
        creds_dict = st.secrets["gcp_service_account"]
        creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
        return gspread.authorize(creds).open(NOME_PLANILHA)
    except Exception as e:
        st.error(f"Erro de conexão: {e}")
        return None

def carregar_dados():
    sh = conectar()
    if not sh: return None
    # Carrega Vendas
    ws_v = sh.worksheet("vendas")
    data_v = ws_v.get_all_values()
    vendas = {}
    if len(data_v) > 1:
        df = pd.DataFrame(data_v[1:], columns=[c.strip().lower() for c in data_v[0]])
        for _, row in df.iterrows():
            vendas[str(row['numero'])] = {"nome": row['nome'], "tel": row['tel'], "pago": str(row['pago']).upper() == 'TRUE'}
    # Carrega Config
    ws_c = sh.worksheet("config")
    conf = ws_c.get_all_records()[0]
    return {"config": conf, "vendas": vendas}

# --- FUNÇÃO GERADORA DE BILHETE (IMAGEM) ---
def gerar_imagem_bilhete(numero, nome):
    try:
        img = Image.open("modelo_bilhete.png")
        draw = ImageDraw.Draw(img)
        largura, altura = img.size
        
        # Tenta carregar fonte, senão usa padrão
        try:
            fonte_n = ImageFont.truetype("fonte_estilizada.ttf", 150) # Tamanho do número
            fonte_t = ImageFont.truetype("fonte_estilizada.ttf", 60)  # Tamanho do nome
        except:
            fonte_n = ImageFont.load_default()
            fonte_t = ImageFont.load_default()

        # ESCREVER NÚMERO (Exemplo: Centro da imagem)
        txt_n = f"{int(numero):03d}"
        draw.text((largura/2, altura/2 - 50), txt_n, fill="black", font=fonte_n, anchor="mm")
        
        # ESCREVER NOME (Exemplo: Um pouco abaixo do número)
        txt_t = f"{nome.upper()}"
        draw.text((largura/2, altura/2 + 150), txt_t, fill="black", font=fonte_t, anchor="mm")

        # Preparar para download
        byte_io = io.BytesIO()
        img.save(byte_io, format="PNG")
        return byte_io.getvalue()
    except Exception as e:
        st.error(f"Erro ao gerar imagem: {e}")
        return None

# --- INTERFACE ---
if 'autenticado' not in st.session_state: st.session_state.autenticado = False
res = carregar_dados()

if res:
    dados = res
    st.markdown(f"<h1 style='text-align: center;'>🎫 {dados['config']['titulo']}</h1>", unsafe_allow_html=True)
    
    # Cronômetro
    try:
        alvo = datetime.strptime(dados["config"]["data_sorteio"], "%Y-%m-%d %H:%M:%S")
        dif = alvo - datetime.now()
        if dif.total_seconds() > 0:
            st.info(f"⏳ O sorteio será em {dif.days} dias e {dif.seconds//3600} horas!")
    except: pass

    # Métricas
    vendas = dados["vendas"]
    total_n = int(dados["config"]["total_numeros"])
    v_qtd = len(vendas)
    
    c1, c2, c3 = st.columns(3)
    c1.metric("Bilhetes Gerados", v_qtd)
    c2.metric("Disponíveis", total_n - v_qtd)
    c3.metric("Arrecadação Est.", f"R$ {v_qtd * float(dados['config']['preco']):.2f}")

    tab1, tab2, tab3 = st.tabs(["🛒 Comprar Bilhete", "📊 Ver Vendas", "🔐 Admin"])

    with tab1:
        st.subheader("Escolha seu número da sorte!")
        livres = [n for n in range(1, total_n + 1) if str(n) not in vendas]
        
        with st.form("form_compra", clear_on_submit=True):
            col_f1, col_f2 = st.columns(2)
            n_escolhido = col_f1.selectbox("Número", livres)
            nome_c = col_f2.text_input("Seu Nome")
            zap_c = st.text_input("WhatsApp (com DDD)")
            
            if st.form_submit_button("GERAR MEU BILHETE"):
                if nome_c and zap_c:
                    # 1. Salva no Google Sheets
                    sh = conectar()
                    ws = sh.worksheet("vendas")
                    ws.append_row([str(n_escolhido), nome_c, zap_c, "FALSE", datetime.now().strftime("%d/%m/%Y")])
                    
                    st.success("✅ Bilhete registrado! Gerando sua arte...")
                    
                    # 2. Gera a Arte
                    arte = gerar_imagem_bilhete(n_escolhido, nome_c)
                    if arte:
                        st.image(arte, width=450)
                        st.download_button("📥 BAIXAR BILHETE AGORA", data=arte, file_name=f"bilhete_{n_escolhido}.png", mime="image/png")
                        st.balloons()
                else:
                    st.error("Preencha Nome e WhatsApp!")

    with tab2:
        st.subheader("Lista de Participantes")
        if vendas:
            df = pd.DataFrame.from_dict(vendas, orient='index').reset_index()
            df.columns = ['Nº', 'Nome', 'WhatsApp', 'Pago']
            st.dataframe(df.sort_values(by="Nº", key=lambda x: x.astype(int)), use_container_width=True)

    with tab3:
        senha = st.text_input("Senha Admin", type="password")
        if senha == SENHA_ADMIN:
            st.session_state.autenticado = True
            st.write("### Painel de Controle")
            # Adicione aqui os botões de editar, excluir e configurar que criamos no site anterior
            if st.button("🔄 Sincronizar Dados"):
                st.rerun()