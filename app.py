import streamlit as st
import random
import time

st.set_page_config(page_title="Rock N' Roll Racing - Tabuleiro 1v1", page_icon="🏁", layout="centered")

# --- CONFIGURAÇÕES DE CARROS ---
CARROS = {
    "Marauder 🏎️": {"emoji": "🏎️", "hp": 6, "misseis": 3, "minas": 2, "nitros": 2, "desc": "Equilibrado em tudo."},
    "Dirt Devil 🚙": {"emoji": "🚙", "hp": 5, "misseis": 2, "minas": 3, "nitros": 3, "desc": "Mais ágil e com mais nitros/minas."},
    "Battle Trak 🚜": {"emoji": "🚜", "hp": 8, "misseis": 4, "minas": 2, "nitros": 1, "desc": "Tanque pesado: muita vida e mísseis."},
    "Havac 🛸": {"emoji": "🛸", "hp": 5, "misseis": 3, "minas": 2, "nitros": 3, "desc": "Flutua sobre poças de óleo (🛢️)."}
}

TOTAL_CASAS_VOLTA = 30
TOTAL_VOLTAS = 3
META_FINAL = TOTAL_CASAS_VOLTA * TOTAL_VOLTAS  # 90 casas

# --- GERADOR DE PISTA (30 CASAS x 3 FAIXAS) ---
def gerar_pista():
    # 0: Esquerda, 1: Meio, 2: Direita
    pista = [["⬜", "⬜", "⬜"] for _ in range(TOTAL_CASAS_VOLTA)]
    
    for i in range(2, TOTAL_CASAS_VOLTA - 1):
        sorteio = random.random()
        if sorteio < 0.22:  # Curva à Direita (Perigo na Dir)
            pista[i] = ["↪️", "↪️", "⚠️"]
        elif sorteio < 0.44:  # Curva à Esquerda (Perigo na Esq)
            pista[i] = ["⚠️", "↩️", "↩️"]
        elif sorteio < 0.56:  # Rampa de Salto
            faixa = random.randint(0, 2)
            pista[i][faixa] = "⏫"
        elif sorteio < 0.68:  # Poça de Óleo
            faixa = random.randint(0, 2)
            pista[i][faixa] = "🛢️"
        elif sorteio < 0.78:  # Kit de Reparo / Munição
            faixa = random.randint(0, 2)
            pista[i][faixa] = "🔧"
            
    pista[0] = ["🏁", "🏁", "🏁"]
    return pista

# --- ESTADO GLOBAL DA SALA (SINCRONIZAÇÃO ENTRE OS 2 JOGADORES) ---
@st.cache_resource
def get_game_state():
    return {
        "pista": gerar_pista(),
        "minas": {},  # {(casa_relativa, faixa): "P1" ou "P2"}
        "turno": 1,
        "vencedor": None,
        "logs": ["🎙️ LARRY DIZ: Bem-vindos ao Rock N' Roll Racing! Escolham seus carros e acelerem!"],
        "jogadores": {
            "P1": None,
            "P2": None
        },
        "acoes_turno": {
            "P1": None,
            "P2": None
        }
    }

state = get_game_state()

def resetar_corrida():
    state["pista"] = gerar_pista()
    state["minas"] = {}
    state["turno"] = 1
    state["vencedor"] = None
    state["logs"] = ["🎙️ LARRY DIZ: Nova pista gerada! Todos prontos na linha de largada!"]
    state["jogadores"] = {"P1": None, "P2": None}
    state["acoes_turno"] = {"P1": None, "P2": None}

# --- LÓGICA DE RESOLUÇÃO DO TURNO SIMULTÂNEO ---
def resolver_turno():
    p1 = state["jogadores"]["P1"]
    p2 = state["jogadores"]["P2"]
    a1 = state["acoes_turno"]["P1"]
    a2 = state["acoes_turno"]["P2"]
    
    novos_logs = [f"--- 🔔 TURNO {state['turno']} ---"]
    
    # 1. Atualizar Faixas (Volante)
    for pid, p, a in [("P1", p1, a1), ("P2", p2, a2)]:
        if p["atordoado"]:
            novos_logs.append(f"💥 {p['nome']} perdeu o turno reconstruindo o carro!")
            continue
        if a["direcao"] == "Esquerda" and p["faixa"] > 0:
            p["faixa"] -= 1
        elif a["direcao"] == "Direita" and p["faixa"] < 2:
            p["faixa"] += 1

    # 2. Disparar Armas Frontais (Mísseis) e Plantar Minas
    for pid, p, a, rival in [("P1", p1, a1, p2), ("P2", p2, a2, p1)]:
        if p["atordoado"]:
            continue
        if a["arma"] == "Míssil 🚀" and p["misseis"] > 0:
            p["misseis"] -= 1
            dist = rival["pos"] - p["pos"]
            if p["faixa"] == rival["faixa"] and 0 < dist <= 5:
                rival["hp"] -= 2
                novos_logs.append(f"🚀 {p['nome']} acertou um MÍSSIL em cheio em {rival['nome']} (-2 HP)!")
            else:
                novos_logs.append(f"🚀 {p['nome']} disparou um míssil, mas passou vazio!")
        elif a["arma"] == "Mina 💣" and p["minas"] > 0:
            p["minas"] -= 1
            casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
            state["minas"][(casa_rel, p["faixa"])] = pid
            novos_logs.append(f"💣 {p['nome']} deixou uma mina terrestre na pista!")

    # 3. Rolar Dados e Mover Carros
    for pid, p, a in [("P1", p1, a1), ("P2", p2, a2)]:
        if p["atordoado"]:
            p["atordoado"] = False
            continue
            
        dado = random.randint(1, 3) if a["marcha"] == "Segura (1-3)" else random.randint(1, 6)
        bonus_nitro = 0
        if a["arma"] == "Nitro ⚡" and p["nitros"] > 0:
            p["nitros"] -= 1
            bonus_nitro = 2
            
        passos = dado + bonus_nitro
        volta_antes = p["pos"] // TOTAL_CASAS_VOLTA
        p["pos"] += passos
        volta_depois = p["pos"] // TOTAL_CASAS_VOLTA
        
        msg_mov = f"🎲 {p['nome']} usou marcha {a['marcha'].split()[0]} e tirou **{dado}**"
        if bonus_nitro:
            msg_mov += " (+2 Nitro ⚡)"
        msg_mov += f", avançando {passos} casas!"
        novos_logs.append(msg_mov)

        # Checar passagem de volta (Boxes)
        if volta_depois > volta_antes and p["pos"] < META_FINAL:
            p["hp"] = min(p["max_hp"], p["hp"] + 1)
            p["misseis"] += 1
            novos_logs.append(f"🏁 {p['nome']} completou a volta {volta_depois}! (+1 HP e +1 Míssil nos boxes)")

        # Checar terreno e minas na casa atual
        if p["pos"] < META_FINAL:
            casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
            terreno = state["pista"][casa_rel][p["faixa"]]
            
            # Mina terrestre
            if (casa_rel, p["faixa"]) in state["minas"]:
                del state["minas"][(casa_rel, p["faixa"])]
                p["hp"] -= 2
                novos_logs.append(f"🔥 KABOOM! {p['nome']} pisou em uma MINA (-2 HP)!")
            
            # Curva perigosa em alta velocidade
            if terreno == "⚠️" and a["marcha"] == "Arriscada (1-6)" and dado >= 5:
                p["hp"] -= 1
                p["faixa"] = random.choice([0, 1, 2])
                novos_logs.append(f"⚠️ {p['nome']} entrou rápido demais na curva externa e derrapou (-1 HP)!")
            elif terreno == "⏫":
                p["pos"] += 2
                novos_logs.append(f"⏫ {p['nome']} pegou uma RAMPA e saltou +2 casas extras!")
            elif terreno == "🛢️" and "Havac" not in p["carro"]:
                p["faixa"] = random.choice([0, 1, 2])
                novos_logs.append(f"🛢️ {p['nome']} escorregou no óleo e mudou de faixa!")
            elif terreno == "🔧":
                p["hp"] = min(p["max_hp"], p["hp"] + 1)
                p["minas"] += 1
                novos_logs.append(f"🔧 {p['nome']} pegou um kit de reparo (+1 HP e +1 Mina)!")

    # 4. Checar Explosão (0 HP) ou Vitória
    for pid, p in [("P1", p1), ("P2", p2)]:
        if p["hp"] <= 0:
            p["hp"] = p["max_hp"]
            p["atordoado"] = True
            novos_logs.append(f"💀 {p['nome']} EXPLODIU na pista! Ficará 1 turno parado sendo reconstruído!")

    if p1["pos"] >= META_FINAL and p2["pos"] >= META_FINAL:
        state["vencedor"] = p1["nome"] if p1["pos"] >= p2["pos"] else p2["nome"]
    elif p1["pos"] >= META_FINAL:
        state["vencedor"] = p1["nome"]
    elif p2["pos"] >= META_FINAL:
        state["vencedor"] = p2["nome"]

    state["logs"] = novos_logs + state["logs"]
    state["acoes_turno"] = {"P1": None, "P2": None}
    state["turno"] += 1

# --- INTERFACE DO JOGO ---
st.title("🏁 Rock N' Roll Racing - Tabuleiro 1v1")

# Aba de Instruções sempre acessível
with st.expander("📖 COMO JOGAR E LEGENDA DA PISTA (Clique para abrir)", expanded=False):
    st.markdown("""
    ### 🎯 Objetivo
    Complete **3 voltas** (90 casas no total) antes do seu adversário.
    
    ### 🕹️ Como funciona cada Turno (Simultâneo)
    1. **Volante:** Escolha se quer ir para a **Esquerda**, **Manter** ou ir para a **Direita**.
    2. **Marcha (Dado):**
       * **🐢 Segura (1 a 3 casas):** Nunca derrapa nas curvas.
       * **🔥 Arriscada (1 a 6 casas):** Muito rápida, mas se tirar **5 ou 6** em cima de uma curva externa (`⚠️`), você derrapa e perde vida!
    3. **Equipamento:** Use **Míssil 🚀** (atinge até 5 casas à frente na mesma faixa), **Mina 💣** (fica na pista para o rival pisar) ou **Nitro ⚡** (+2 casas no dado).
    4. Quando os **dois jogadores** clicarem em confirmar, o turno roda ao mesmo tempo!

    ### 🗺️ Legenda da Pista
    * `↪️` / `↩️`: Trajeto seguro da curva.
    * `⚠️`: Parte externa da curva (perigo de derrapagem em alta velocidade).
    * `⏫`: **Rampa de Salto** (avança +2 casas extras).
    * `🛢️`: **Poça de Óleo** (joga o carro para uma faixa aleatória).
    * `🔧`: **Kit de Reparo** (+1 HP e +1 Mina).
    * `💣`: **Mina Terrestre** plantada por um jogador (-2 HP).
    """)

# Identificação do Jogador na Sessão
if "meu_id" not in st.session_state:
    st.session_state.meu_id = None

if not st.session_state.meu_id:
    st.subheader("Quem é você nesta partida?")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔴 Entrar como JOGADOR 1", use_container_width=True):
            st.session_state.meu_id = "P1"
            st.rerun()
    with col2:
        if st.button("🔵 Entrar como JOGADOR 2", use_container_width=True):
            st.session_state.meu_id = "P2"
            st.rerun()
    st.stop()

meu_id = st.session_state.meu_id
rival_id = "P2" if meu_id == "P1" else "P1"

# Tela de Escolha de Carro (Lobby)
if state["jogadores"][meu_id] is None:
    st.subheader(f"Escolha seu Carro ({'🔴 Jogador 1' if meu_id == 'P1' else '🔵 Jogador 2'})")
    nome_piloto = st.text_input("Seu nome de piloto:", value="Jake" if meu_id == "P1" else "Tarquin")
    carro_escolhido = st.selectbox("Selecione o veículo:", list(CARROS.keys()))
    info = CARROS[carro_escolhido]
    st.info(f"**{carro_escolhido}** — ❤️ HP: {info['hp']} | 🚀 Mísseis: {info['misseis']} | 💣 Minas: {info['minas']} | ⚡ Nitros: {info['nitros']}\n\n*{info['desc']}*")
    def resolver_turno():
    p1 = state["jogadores"]["P1"]
    p2 = state["jogadores"]["P2"]
    a1 = state["acoes_turno"]["P1"]
    a2 = state["acoes_turno"]["P2"]
    novos_logs = [f"--- 🔔 TURNO {state['turno']} ---"]
    
    for pid, p, a in [("P1", p1, a1), ("P2", p2, a2)]:
        if p["atordoado"]:
            novos_logs.append(f"💥 {p['nome']} perdeu o turno reconstruindo o carro!")
            continue
        if a["direcao"] == "Esquerda" and p["faixa"] > 0:
            p["faixa"] -= 1
        elif a["direcao"] == "Direita" and p["faixa"] < 2:
            p["faixa"] += 1

    for pid, p, a, rival in [("P1", p1, a1, p2), ("P2", p2, a2, p1)]:
        if p["atordoado"]:
            continue
        if a["arma"] == "Míssil 🚀" and p["misseis"] > 0:
            p["misseis"] -= 1
            dist = rival["pos"] - p["pos"]
            if p["faixa"] == rival["faixa"] and 0 < dist <= 5:
                rival["hp"] -= 2
                novos_logs.append(f"🚀 {p['nome']} acertou um MÍSSIL em cheio em {rival['nome']} (-2 HP)!")
            else:
                novos_logs.append(f"🚀 {p['nome']} disparou um míssil, mas passou vazio!")
        elif a["arma"] == "Mina 💣" and p["minas"] > 0:
            p["minas"] -= 1
            casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
            state["minas"][(casa_rel, p["faixa"])] = pid
            novos_logs.append(f"💣 {p['nome']} deixou uma mina terrestre na pista!")

    for pid, p, a in [("P1", p1, a1), ("P2", p2, a2)]:
        if p["atordoado"]:
            p["atordoado"] = False
            continue
        dado = random.randint(1, 3) if a["marcha"] == "Segura (1-3)" else random.randint(1, 6)
        bonus_nitro = 0
        if a["arma"] == "Nitro ⚡" and p["nitros"] > 0:
            p["nitros"] -= 1
            bonus_nitro = 2
        passos = dado + bonus_nitro
        volta_antes = p["pos"] // TOTAL_CASAS_VOLTA
        p["pos"] += passos
        volta_depois = p["pos"] // TOTAL_CASAS_VOLTA
        
        msg_mov = f"🎲 {p['nome']} usou marcha {a['marcha'].split()[0]} e tirou **{dado}**"
        if bonus_nitro:
            msg_mov += " (+2 Nitro ⚡)"
        msg_mov += f", avançando {passos} casas!"
        novos_logs.append(msg_mov)

        if volta_depois > volta_antes and p["pos"] < META_FINAL:
            p["hp"] = min(p["max_hp"], p["hp"] + 1)
            p["misseis"] += 1
            novos_logs.append(f"🏁 {p['nome']} completou a volta {volta_depois}! (+1 HP e +1 Míssil nos boxes)")

        if p["pos"] < META_FINAL:
            casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
            terreno = state["pista"][casa_rel][p["faixa"]]
            if (casa_rel, p["faixa"]) in state["minas"]:
                del state["minas"][(casa_rel, p["faixa"])]
                p["hp"] -= 2
                novos_logs.append(f"🔥 KABOOM! {p['nome']} pisou em uma MINA (-2 HP)!")
            if terreno == "⚠️" and a["marcha"] == "Arriscada (1-6)" and dado >= 5:
                p["hp"] -= 1
                p["faixa"] = random.choice([0, 1, 2])
                novos_logs.append(f"⚠️ {p['nome']} entrou rápido demais na curva externa e derrapou (-1 HP)!")
            elif terreno == "⏫":
                p["pos"] += 2
                novos_logs.append(f"⏫ {p['nome']} pegou uma RAMPA e saltou +2 casas extras!")
            elif terreno == "🛢️" and "Havac" not in p["carro"]:
                p["faixa"] = random.choice([0, 1, 2])
                novos_logs.append(f"🛢️ {p['nome']} escorregou no óleo e mudou de faixa!")
            elif terreno == "🔧":
                p["hp"] = min(p["max_hp"], p["hp"] + 1)
                p["minas"] += 1
                novos_logs.append(f"🔧 {p['nome']} pegou um kit de reparo (+1 HP e +1 Mina)!")

    for pid, p in [("P1", p1), ("P2", p2)]:
        if p["hp"] <= 0:
            p["hp"] = p["max_hp"]
            p["atordoado"] = True
            novos_logs.append(f"💀 {p['nome']} EXPLODIU na pista! Ficará 1 turno parado sendo reconstruído!")

    if p1["pos"] >= META_FINAL and p2["pos"] >= META_FINAL:
        state["vencedor"] = p1["nome"] if p1["pos"] >= p2["pos"] else p2["nome"]
    elif p1["pos"] >= META_FINAL:
        state["vencedor"] = p1["nome"]
    elif p2["pos"] >= META_FINAL:
        state["vencedor"] = p2["nome"]

    state["logs"] = novos_logs + state["logs"]
    state["acoes_turno"] = {"P1": None, "P2": None}
    state["turno"] += 1
st.title("🏁 Rock N' Roll Racing - Tabuleiro 1v1")

with st.expander("📖 COMO JOGAR E LEGENDA DA PISTA (Clique para abrir)", expanded=False):
    st.markdown("""
    ### 🎯 Objetivo
    Complete **3 voltas** (90 casas no total) antes do seu adversário.
    
    ### 🕹️ Como funciona cada Turno (Simultâneo)
    1. **Volante:** Escolha se quer ir para a **Esquerda**, **Manter** ou ir para a **Direita**.
    2. **Marcha (Dado):**
       * **🐢 Segura (1 a 3 casas):** Nunca derrapa nas curvas.
       * **🔥 Arriscada (1 a 6 casas):** Muito rápida, mas se tirar **5 ou 6** em cima de uma curva externa (`⚠️`), você derrapa e perde vida!
    3. **Equipamento:** Use **Míssil 🚀** (atinge até 5 casas à frente na mesma faixa), **Mina 💣** (fica na pista para o rival pisar) ou **Nitro ⚡** (+2 casas no dado).
    4. Quando os **dois jogadores** clicarem em confirmar, o turno roda ao mesmo tempo!

    ### 🗺️ Legenda da Pista
    * `↪️` / `↩️`: Trajeto seguro da curva.
    * `⚠️`: Parte externa da curva (perigo de derrapagem em alta velocidade).
    * `⏫`: **Rampa de Salto** (avança +2 casas extras).
    * `🛢️`: **Poça de Óleo** (joga o carro para uma faixa aleatória).
    * `🔧`: **Kit de Reparo** (+1 HP e +1 Mina).
    * `💣`: **Mina Terrestre** plantada por um jogador (-2 HP).
    """)

if "meu_id" not in st.session_state:
    st.session_state.meu_id = None

if not st.session_state.meu_id:
    st.subheader("Quem é você nesta partida?")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔴 Entrar como JOGADOR 1", use_container_width=True):
            st.session_state.meu_id = "P1"
            st.rerun()
    with col2:
        if st.button("🔵 Entrar como JOGADOR 2", use_container_width=True):
            st.session_state.meu_id = "P2"
            st.rerun()
    st.stop()

meu_id = st.session_state.meu_id
rival_id = "P2" if meu_id == "P1" else "P1"

if state["jogadores"][meu_id] is None:
    st.subheader(f"Escolha seu Carro ({'🔴 Jogador 1' if meu_id == 'P1' else '🔵 Jogador 2'})")
    nome_piloto = st.text_input("Seu nome de piloto:", value="Jake" if meu_id == "P1" else "Tarquin")
    carro_escolhido = st.selectbox("Selecione o veículo:", list(CARROS.keys()))
    info = CARROS[carro_escolhido]
    st.info(f"**{carro_escolhido}** — ❤️ HP: {info['hp']} | 🚀 Mísseis: {info['misseis']} | 💣 Minas: {info['minas']} | ⚡ Nitros: {info['nitros']}\n\n*{info['desc']}*")
    
    if st.button("Confirmar Carro e Ir para o Grid 🏁", type="primary"):
        state["jogadores"][meu_id] = {
            "nome": f"{'🔴' if meu_id == 'P1' else '🔵'} {nome_piloto}",
            "carro": carro_escolhido,
            "emoji": info["emoji"],
            "hp": info["hp"],
            "max_hp": info["hp"],
            "misseis": info["misseis"],
            "minas": info["minas"],
            "nitros": info["nitros"],
            "pos": 0,
            "faixa": 0 if meu_id == "P1" else 2,
            "atordoado": False
        }
        st.rerun()
    st.stop()

if state["jogadores"][rival_id] is None:
    st.warning("⏳ Aguardando seu amigo entrar e escolher o carro dele...")
    if st.button("🔄 Atualizar Sala"):
        st.rerun()
    time.sleep(2)
    st.rerun()

p1 = state["jogadores"]["P1"]
p2 = state["jogadores"]["P2"]
eu = state["jogadores"][meu_id]
rival = state["jogadores"][rival_id]

c1, c2 = st.columns(2)
with c1:
    v1 = min(TOTAL_VOLTAS, (p1["pos"] // TOTAL_CASAS_VOLTA) + 1)
    st.markdown(f"**{p1['nome']}** ({p1['emoji']})\n\nVolta **{v1}/{TOTAL_VOLTAS}** | Casa **{p1['pos']}/{META_FINAL}**\n\n❤️ {p1['hp']}/{p1['max_hp']} | 🚀 {p1['misseis']} | 💣 {p1['minas']} | ⚡ {p1['nitros']}")
with c2:
    v2 = min(TOTAL_VOLTAS, (p2["pos"] // TOTAL_CASAS_VOLTA) + 1)
    st.markdown(f"**{p2['nome']}** ({p2['emoji']})\n\nVolta **{v2}/{TOTAL_VOLTAS}** | Casa **{p2['pos']}/{META_FINAL}**\n\n❤️ {p2['hp']}/{p2['max_hp']} | 🚀 {p2['misseis']} | 💣 {p2['minas']} | ⚡ {p2['nitros']}")

st.divider()

if state["vencedor"]:
    st.balloons()
    st.success(f"🏆 **FIM DE CORRIDA! {state['vencedor']} VENCEU O CAMPEONATO!**")
    if st.button("🔄 Gerar Nova Pista e Jogar Revanche", type="primary"):
        resetar_corrida()
        st.rerun()
else:
    if state["acoes_turno"][meu_id] is None:
        st.subheader(f"🎮 Sua Jogada — Turno {state['turno']}")
        col_d, col_m, col_a = st.columns(3)
        with col_d:
            direcao = st.radio("1. Volante (Faixa):", ["Esquerda", "Manter", "Direita"], index=1)
        with col_m:
            marcha = st.radio("2. Motor (Dado):", ["Segura (1-3)", "Arriscada (1-6)"])
        with col_a:
            opcoes_arma = ["Nenhuma"]
            if eu["misseis"] > 0:
                opcoes_arma.append("Míssil 🚀")
            if eu["minas"] > 0:
                opcoes_arma.append("Mina 💣")
            if eu["nitros"] > 0:
                opcoes_arma.append("Nitro ⚡")
            arma = st.radio("3. Equipamento:", opcoes_arma)
            
        if st.button("✅ Confirmar Jogada", type="primary", use_container_width=True):
            state["acoes_turno"][meu_id] = {"direcao": direcao, "marcha": marcha, "arma": arma}
            if state["acoes_turno"][rival_id] is not None:
                resolver_turno()
            st.rerun()
    else:
        st.info("⏳ Jogada confirmada! Aguardando seu amigo confirmar a dele...")
        if st.button("🔄 Verificar se o adversário já jogou"):
            st.rerun()
        time.sleep(2)
        st.rerun()

st.subheader("🛣️ Visão da Pista (Próximos Setores)")
minha_casa_abs = eu["pos"]
inicio_cam = max(0, minha_casa_abs - 2)
fim_cam = min(META_FINAL, minha_casa_abs + 9)

linhas_visual = []
for pos_abs in range(fim_cam, inicio_cam - 1, -1):
    casa_rel = pos_abs % TOTAL_CASAS_VOLTA
    volta_num = (pos_abs // TOTAL_CASAS_VOLTA) + 1
    celulas = list(state["pista"][casa_rel])
    
    for f in range(3):
        if (casa_rel, f) in state["minas"]:
            celulas[f] = "💣"
            
    if p1["pos"] == pos_abs and p2["pos"] == pos_abs and p1["faixa"] == p2["faixa"]:
        celulas[p1["faixa"]] = "💥"
    else:
        if p1["pos"] == pos_abs:
            celulas[p1["faixa"]] = f"🔴{p1['emoji']}"
        if p2["pos"] == pos_abs:
            celulas[p2["faixa"]] = f"🔵{p2['emoji']}"
            
    marcador = "🏁 CHEGADA" if pos_abs == META_FINAL else f"V{volta_num} - S{casa_rel:02d}"
    linhas_visual.append(f"`{marcador}` |  {celulas[0]}  |  {celulas[1]}  |  {celulas[2]}  |")

st.markdown("\n\n".join(linhas_visual))

st.divider()
st.subheader("🎙️ Narração da Corrida")
for linha in state["logs"][:8]:
    st.write(linha)