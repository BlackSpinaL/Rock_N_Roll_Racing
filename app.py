# --- INICIO PARTE 1 ---
import streamlit as st
import random
import time

st.set_page_config(page_title="Rock N' Roll Racing 1v1", page_icon="🏁", layout="centered")

CARROS = {
    "Marauder 🏎️": {"emoji": "🏎️", "hp": 6, "misseis": 3, "minas": 2, "nitros": 2, "desc": "Equilibrado em tudo."},
    "Dirt Devil 🚙": {"emoji": "🚙", "hp": 5, "misseis": 2, "minas": 3, "nitros": 3, "desc": "Mais ágil e com mais nitros/minas."},
    "Battle Trak 🚜": {"emoji": "🚜", "hp": 8, "misseis": 4, "minas": 2, "nitros": 1, "desc": "Tanque pesado: muita vida e mísseis."},
    "Havac 🛸": {"emoji": "🛸", "hp": 5, "misseis": 3, "minas": 2, "nitros": 3, "desc": "Flutua sobre poças de óleo (🛢️)."}
}

TOTAL_CASAS_VOLTA = 30
TOTAL_VOLTAS = 3
META_FINAL = TOTAL_CASAS_VOLTA * TOTAL_VOLTAS

def gerar_pista():
    pista = [["⬜", "⬜", "⬜"] for _ in range(TOTAL_CASAS_VOLTA)]
    for i in range(2, TOTAL_CASAS_VOLTA - 1):
        sorteio = random.random()
        if sorteio < 0.22:
            pista[i] = ["↪️", "↪️", "⚠️"]
        elif sorteio < 0.44:
            pista[i] = ["⚠️", "↩️", "↩️"]
        elif sorteio < 0.56:
            pista[i][random.randint(0, 2)] = "⏫"
        elif sorteio < 0.68:
            pista[i][random.randint(0, 2)] = "🛢️"
        elif sorteio < 0.78:
            pista[i][random.randint(0, 2)] = "🔧"
    pista[0] = ["🏁", "🏁", "🏁"]
    return pista

@st.cache_resource
def get_game_state():
    return {
        "pista": gerar_pista(),
        "minas": {},
        "turno": 1,
        "vencedor": None,
        "logs": ["🎙️ LARRY DIZ: Bem-vindos ao Rock N' Roll Racing! Escolham seus carros!"],
        "jogadores": {"P1": None, "P2": None},
        "acoes_turno": {"P1": None, "P2": None}
    }

state = get_game_state()

def resetar_corrida():
    state["pista"] = gerar_pista()
    state["minas"] = {}
    state["turno"] = 1
    state["vencedor"] = None
    state["logs"] = ["🎙️ LARRY DIZ: Nova pista gerada! Todos prontos na largada!"]
    state["jogadores"] = {"P1": None, "P2": None}
    state["acoes_turno"] = {"P1": None, "P2": None}
# --- FIM PARTE 1 ---
# --- INICIO PARTE 2 ---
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
                novos_logs.append(f"🚀 {p['nome']} acertou um MÍSSIL em {rival['nome']} (-2 HP)!")
            else:
                novos_logs.append(f"🚀 {p['nome']} disparou um míssil no vazio!")
        elif a["arma"] == "Mina 💣" and p["minas"] > 0:
            p["minas"] -= 1
            casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
            state["minas"][(casa_rel, p["faixa"])] = pid
            novos_logs.append(f"💣 {p['nome']} deixou uma mina na pista!")
# --- FIM PARTE 2 ---
# --- INICIO PARTE 3 ---
    for pid, p, a in [("P1", p1, a1), ("P2", p2, a2)]:
        if p["atordoado"]:
            p["atordoado"] = False
            continue
        dado = random.randint(1, 3) if a["marcha"] == "Segura (1-3)" else random.randint(1, 6)
        bonus_nitro = 2 if (a["arma"] == "Nitro ⚡" and p["nitros"] > 0) else 0
        if bonus_nitro:
            p["nitros"] -= 1
        passos = dado + bonus_nitro
        volta_antes = p["pos"] // TOTAL_CASAS_VOLTA
        p["pos"] += passos
        volta_depois = p["pos"] // TOTAL_CASAS_VOLTA
        novos_logs.append(f"🎲 {p['nome']} tirou **{dado}** (+{bonus_nitro}⚡) e andou {passos} casas!")

        if volta_depois > volta_antes and p["pos"] < META_FINAL:
            p["hp"] = min(p["max_hp"], p["hp"] + 1)
            p["misseis"] += 1
            novos_logs.append(f"🏁 {p['nome']} completou a volta {volta_depois}! (+1 HP e +1 Míssil)")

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
                novos_logs.append(f"⚠️ {p['nome']} derrapou na curva externa (-1 HP)!")
            elif terreno == "⏫":
                p["pos"] += 2
                novos_logs.append(f"⏫ {p['nome']} pegou RAMPA (+2 casas)!")
            elif terreno == "🛢️" and "Havac" not in p["carro"]:
                p["faixa"] = random.choice([0, 1, 2])
                novos_logs.append(f"🛢️ {p['nome']} escorregou no óleo!")
            elif terreno == "🔧":
                p["hp"] = min(p["max_hp"], p["hp"] + 1)
                p["minas"] += 1
                novos_logs.append(f"🔧 {p['nome']} pegou reparo (+1 HP e +1 Mina)!")

    for pid, p in [("P1", p1), ("P2", p2)]:
        if p["hp"] <= 0:
            p["hp"] = p["max_hp"]
            p["atordoado"] = True
            novos_logs.append(f"💀 {p['nome']} EXPLODIU! Ficará 1 turno parado!")

    if p1["pos"] >= META_FINAL or p2["pos"] >= META_FINAL:
        state["vencedor"] = p1["nome"] if p1["pos"] >= p2["pos"] else p2["nome"]

    state["logs"] = novos_logs + state["logs"]
    state["acoes_turno"] = {"P1": None, "P2": None}
    state["turno"] += 1
# --- FIM PARTE 3 ---
# --- INICIO PARTE 4 ---
st.title("🏁 Rock N' Roll Racing - Tabuleiro 1v1")

with st.expander("📖 COMO JOGAR E LEGENDA DA PISTA", expanded=False):
    st.markdown("Complete **3 voltas** (90 casas). Escolha a faixa, o dado (**Segura 1-3** ou **Arriscada 1-6**) e sua arma. `⚠️` derrapa se tirar 5 ou 6 no dado arriscado. `⏫` +2 casas | `🛢️` troca faixa | `🔧` +1 HP/Mina | `💣` -2 HP.")

if "meu_id" not in st.session_state:
    st.session_state.meu_id = None

if not st.session_state.meu_id:
    col1, col2 = st.columns(2)
    if col1.button("🔴 Entrar como JOGADOR 1", use_container_width=True):
        st.session_state.meu_id = "P1"
        st.rerun()
    if col2.button("🔵 Entrar como JOGADOR 2", use_container_width=True):
        st.session_state.meu_id = "P2"
        st.rerun()
    st.stop()

meu_id = st.session_state.meu_id
rival_id = "P2" if meu_id == "P1" else "P1"

if state["jogadores"][meu_id] is None:
    nome_piloto = st.text_input("Seu nome:", value="Jake" if meu_id == "P1" else "Tarquin")
    carro_escolhido = st.selectbox("Veículo:", list(CARROS.keys()))
    info = CARROS[carro_escolhido]
    st.info(f"**{carro_escolhido}** — ❤️ {info['hp']} | 🚀 {info['misseis']} | 💣 {info['minas']} | ⚡ {info['nitros']} — *{info['desc']}*")
    if st.button("Confirmar Carro 🏁", type="primary"):
        state["jogadores"][meu_id] = {
            "nome": f"{'🔴' if meu_id == 'P1' else '🔵'} {nome_piloto}",
            "carro": carro_escolhido, "emoji": info["emoji"], "hp": info["hp"], "max_hp": info["hp"],
            "misseis": info["misseis"], "minas": info["minas"], "nitros": info["nitros"],
            "pos": 0, "faixa": 0 if meu_id == "P1" else 2, "atordoado": False
        }
        st.rerun()
    st.stop()

if state["jogadores"][rival_id] is None:
    st.warning("⏳ Aguardando seu amigo escolher o carro...")
    time.sleep(2)
    st.rerun()

p1, p2 = state["jogadores"]["P1"], state["jogadores"]["P2"]
eu = state["jogadores"][meu_id]

c1, c2 = st.columns(2)
c1.markdown(f"**{p1['nome']}** ({p1['emoji']}) | Volta **{min(3, (p1['pos']//30)+1)}/3** | Casa **{p1['pos']}/90**\n\n❤️ {p1['hp']}/{p1['max_hp']} | 🚀 {p1['misseis']} | 💣 {p1['minas']} | ⚡ {p1['nitros']}")
c2.markdown(f"**{p2['nome']}** ({p2['emoji']}) | Volta **{min(3, (p2['pos']//30)+1)}/3** | Casa **{p2['pos']}/90**\n\n❤️ {p2['hp']}/{p2['max_hp']} | 🚀 {p2['misseis']} | 💣 {p2['minas']} | ⚡ {p2['nitros']}")
st.divider()

if state["vencedor"]:
    st.balloons()
    st.success(f"🏆 **{state['vencedor']} VENCEU A CORRIDA!**")
    if st.button("🔄 Nova Pista / Revanche", type="primary"):
        resetar_corrida()
        st.rerun()
else:
    if state["acoes_turno"][meu_id] is None:
        st.subheader(f"🎮 Turno {state['turno']}")
        col_d, col_m, col_a = st.columns(3)
        direcao = col_d.radio("1. Volante:", ["Esquerda", "Manter", "Direita"], index=1)
        marcha = col_m.radio("2. Motor:", ["Segura (1-3)", "Arriscada (1-6)"])
        opcoes_arma = ["Nenhuma"] + (["Míssil 🚀"] if eu["misseis"] > 0 else []) + (["Mina 💣"] if eu["minas"] > 0 else []) + (["Nitro ⚡"] if eu["nitros"] > 0 else [])
        arma = col_a.radio("3. Arma:", opcoes_arma)
        if st.button("✅ Confirmar Jogada", type="primary", use_container_width=True):
            state["acoes_turno"][meu_id] = {"direcao": direcao, "marcha": marcha, "arma": arma}
            if state["acoes_turno"][rival_id] is not None:
                resolver_turno()
            st.rerun()
    else:
        st.info("⏳ Aguardando seu amigo confirmar a jogada dele...")
        time.sleep(2)
        st.rerun()

st.subheader("🛣️ Visão da Pista")
for pos_abs in range(min(META_FINAL, eu["pos"] + 9), max(0, eu["pos"] - 2) - 1, -1):
    casa_rel = pos_abs % TOTAL_CASAS_VOLTA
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
    marcador = "🏁 FIM" if pos_abs == META_FINAL else f"V{(pos_abs//30)+1}-S{casa_rel:02d}"
    st.markdown(f"`{marcador}` | {celulas[0]} | {celulas[1]} | {celulas[2]} |")

st.divider()
for linha in state["logs"][:6]:
    st.write(linha)
# --- FIM PARTE 4 ---
