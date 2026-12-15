# -*- coding: utf-8 -*-
"""
Rock N' Roll Racing 1v1 - Streamlit (versão auditada)

Requer: streamlit>=1.37  (usa st.fragment(run_every=...) e st.rerun)

Principais mudanças em relação à versão original:
- Estado compartilhado protegido por lock (sem condição de corrida entre jogadores).
- Salas por código + posse de vaga por token (ninguém "rouba" P1/P2).
- Polling via st.fragment (a tela não congela mais com time.sleep).
- Snapshot do estado a cada render (sem crash quando o rival reinicia a partida).
- Regras corrigidas: ordem de resolução, minas, voltas, empate, colisão, atordoamento.
- Validação server-side das jogadas e sanitização de nomes (anti markdown injection).
"""
import copy
import random
import re
import threading
import time
import traceback
import uuid

import streamlit as st

st.set_page_config(page_title="Rock N' Roll Racing 1v1", page_icon="🏁", layout="centered")

# ----------------------------------------------------------------------------
# CONSTANTES
# ----------------------------------------------------------------------------
CARROS = {
    "Marauder 🏎️": {"emoji": "🏎️", "hp": 6, "misseis": 3, "minas": 2, "nitros": 2, "flutua": False,
                    "desc": "Equilibrado em tudo."},
    "Dirt Devil 🚙": {"emoji": "🚙", "hp": 5, "misseis": 2, "minas": 3, "nitros": 3, "flutua": False,
                      "desc": "Mais ágil e com mais nitros/minas."},
    "Battle Trak 🚜": {"emoji": "🚜", "hp": 8, "misseis": 4, "minas": 2, "nitros": 1, "flutua": False,
                       "desc": "Tanque pesado: muita vida e mísseis."},
    "Havac 🛸": {"emoji": "🛸", "hp": 5, "misseis": 3, "minas": 2, "nitros": 3, "flutua": True,
                 "desc": "Flutua sobre poças de óleo (🛢️)."},
}

TOTAL_CASAS_VOLTA = 30
TOTAL_VOLTAS = 3
META_FINAL = TOTAL_CASAS_VOLTA * TOTAL_VOLTAS
FAIXAS = 3

DIRECOES = ["Esquerda", "Manter", "Direita"]
MARCHA_SEGURA = "Segura (1-3)"
MARCHA_ARRISCADA = "Arriscada (1-6)"
MARCHAS = [MARCHA_SEGURA, MARCHA_ARRISCADA]
ARMA_NENHUMA = "Nenhuma"
ARMA_MISSIL = "Míssil 🚀"
ARMA_MINA = "Mina 💣"
ARMA_NITRO = "Nitro ⚡"

DANO_MISSIL = 2
DANO_MINA = 2
DANO_COLISAO = 1
ALCANCE_MISSIL = 5
BONUS_NITRO = 2
EMPATE = "__EMPATE__"

INTERVALO_ATUALIZACAO = 2      # segundos entre atualizações automáticas
TIMEOUT_JOGADOR = 20           # segundos sem sinal => vaga considerada abandonada
TTL_SALA = 2 * 60 * 60         # salas inativas por 2h são apagadas
MAX_SALAS = 50
MAX_LOGS = 60
LOGS_VISIVEIS = 14
MAX_NOME = 16


# ----------------------------------------------------------------------------
# PISTA
# ----------------------------------------------------------------------------
def gerar_pista():
    pista = [["⬜"] * FAIXAS for _ in range(TOTAL_CASAS_VOLTA)]
    for i in range(2, TOTAL_CASAS_VOLTA - 1):
        sorteio = random.random()
        if sorteio < 0.22:
            pista[i] = ["↪️", "↪️", "⚠️"]
        elif sorteio < 0.44:
            pista[i] = ["⚠️", "↩️", "↩️"]
        elif sorteio < 0.56:
            pista[i][random.randint(0, FAIXAS - 1)] = "⏫"
        elif sorteio < 0.68:
            pista[i][random.randint(0, FAIXAS - 1)] = "🛢️"
        elif sorteio < 0.78:
            pista[i][random.randint(0, FAIXAS - 1)] = "🔧"
    pista[0] = ["🏁"] * FAIXAS
    return pista


# ----------------------------------------------------------------------------
# ESTADO COMPARTILHADO (thread-safe)
# ----------------------------------------------------------------------------
@st.cache_resource
def get_servidor():
    return {"lock": threading.RLock(), "salas": {}}


SERVIDOR = get_servidor()
LOCK = SERVIDOR["lock"]
SALAS = SERVIDOR["salas"]


def nova_sala():
    return {
        "pista": gerar_pista(),
        "minas": {},
        "turno": 1,
        "vencedor": None,
        "corrida_id": uuid.uuid4().hex,
        "logs": ["🎙️ LARRY DIZ: Bem-vindos ao Rock N' Roll Racing! Escolham seus carros!"],
        "jogadores": {"P1": None, "P2": None},
        "acoes_turno": {"P1": None, "P2": None},
        "donos": {"P1": None, "P2": None},
        "pings": {"P1": 0.0, "P2": 0.0},
        "atividade": time.time(),
    }


def resetar_corrida(sala):
    """Reinicia a corrida mantendo quem ocupa cada vaga. Chamar com LOCK."""
    sala["pista"] = gerar_pista()
    sala["minas"] = {}
    sala["turno"] = 1
    sala["vencedor"] = None
    sala["corrida_id"] = uuid.uuid4().hex
    sala["logs"] = ["🎙️ LARRY DIZ: Nova pista gerada! Todos prontos na largada!"]
    sala["jogadores"] = {"P1": None, "P2": None}
    sala["acoes_turno"] = {"P1": None, "P2": None}
    sala["atividade"] = time.time()


def limpar_salas_inativas():
    """Remove salas sem atividade. Chamar com LOCK."""
    agora = time.time()
    for codigo in [c for c, s in SALAS.items() if agora - s["atividade"] > TTL_SALA]:
        del SALAS[codigo]


def obter_sala(codigo):
    """Obtém (ou cria) a sala. Chamar com LOCK. Retorna None se o servidor estiver cheio."""
    limpar_salas_inativas()
    sala = SALAS.get(codigo)
    if sala is None:
        if len(SALAS) >= MAX_SALAS:
            return None
        sala = nova_sala()
        SALAS[codigo] = sala
    return sala


# ----------------------------------------------------------------------------
# SANITIZAÇÃO / VALIDAÇÃO
# ----------------------------------------------------------------------------
def sanitizar_sala(codigo):
    limpo = re.sub(r"[^A-Za-z0-9_-]", "", (codigo or "").strip())[:20]
    return limpo or "sala1"


def sanitizar_nome(nome, padrao):
    # Remove caracteres de markdown ([]()!*_`#|<>) para evitar injeção de links/imagens.
    limpo = re.sub(r"[^\w \-.]", "", nome or "", flags=re.UNICODE).replace("_", "")
    limpo = limpo.strip()[:MAX_NOME]
    return limpo or padrao


def outro(pid):
    return "P2" if pid == "P1" else "P1"


def armas_disponiveis(jogador):
    armas = [ARMA_NENHUMA]
    if jogador["misseis"] > 0:
        armas.append(ARMA_MISSIL)
    if jogador["minas"] > 0:
        armas.append(ARMA_MINA)
    if jogador["nitros"] > 0:
        armas.append(ARMA_NITRO)
    return armas


def validar_jogada(jogador, direcao, marcha, arma):
    if direcao not in DIRECOES:
        direcao = "Manter"
    if marcha not in MARCHAS:
        marcha = MARCHA_SEGURA
    if arma not in armas_disponiveis(jogador):
        arma = ARMA_NENHUMA
    return {"direcao": direcao, "marcha": marcha, "arma": arma}


def voltas_completas(pos):
    return min(pos, META_FINAL) // TOTAL_CASAS_VOLTA


# ----------------------------------------------------------------------------
# REGRAS DO JOGO
# ----------------------------------------------------------------------------
def decidir_vencedor(p1, p2):
    """Maior posição vence; empate de posição -> maior HP; senão, empate."""
    if p1["pos"] != p2["pos"]:
        return p1["nome"] if p1["pos"] > p2["pos"] else p2["nome"]
    if p1["hp"] != p2["hp"]:
        return p1["nome"] if p1["hp"] > p2["hp"] else p2["nome"]
    return EMPATE


def resolver_turno(sala):
    """Resolve um turno completo. Chamar com LOCK, de preferência numa cópia da sala."""
    ordem = ("P1", "P2")
    jog = sala["jogadores"]
    acoes = sala["acoes_turno"]
    minas = sala["minas"]
    pista = sala["pista"]

    logs = [f"**🔔 TURNO {sala['turno']}**"]

    # Quem está parado neste turno (decidido no INÍCIO, sem depender da ordem de execução).
    parados = {pid for pid in ordem if jog[pid]["atordoado"]}
    voltas_antes = {pid: voltas_completas(jog[pid]["pos"]) for pid in ordem}

    # 1) Volante
    for pid in ordem:
        p = jog[pid]
        if pid in parados:
            logs.append(f"💥 {p['nome']} perdeu o turno reconstruindo o carro!")
            continue
        direcao = acoes[pid]["direcao"]
        if direcao == "Esquerda":
            p["faixa"] = max(0, p["faixa"] - 1)
        elif direcao == "Direita":
            p["faixa"] = min(FAIXAS - 1, p["faixa"] + 1)

    # 2) Armas (usam as posições de ANTES do movimento, simultâneas para os dois)
    for pid in ordem:
        if pid in parados:
            continue
        p = jog[pid]
        rival = jog[outro(pid)]
        arma = acoes[pid]["arma"]
        if arma == ARMA_MISSIL and p["misseis"] > 0:
            p["misseis"] -= 1
            dist = rival["pos"] - p["pos"]
            if p["faixa"] == rival["faixa"] and 0 < dist <= ALCANCE_MISSIL:
                rival["hp"] -= DANO_MISSIL
                logs.append(f"🚀 {p['nome']} acertou um MÍSSIL em {rival['nome']} (-{DANO_MISSIL} HP)!")
            else:
                logs.append(f"🚀 {p['nome']} disparou um míssil no vazio!")
        elif arma == ARMA_MINA and p["minas"] > 0:
            p["minas"] -= 1
            casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
            minas[(casa_rel, p["faixa"])] = pid
            logs.append(f"💣 {p['nome']} deixou uma mina na pista!")

    # 3a) Movimento (os dois se movem ANTES de qualquer efeito de terreno)
    dados = {}
    for pid in ordem:
        if pid in parados:
            continue
        p = jog[pid]
        a = acoes[pid]
        dado = random.randint(1, 3) if a["marcha"] == MARCHA_SEGURA else random.randint(1, 6)
        bonus = 0
        if a["arma"] == ARMA_NITRO and p["nitros"] > 0:
            p["nitros"] -= 1
            bonus = BONUS_NITRO
        passos = dado + bonus
        p["pos"] += passos
        dados[pid] = dado
        logs.append(f"🎲 {p['nome']} tirou **{dado}** (+{bonus}⚡) e andou {passos} casas!")

    # 3b) Terreno e minas (sem vantagem de quem é "P1")
    minas_acionadas = set()
    for pid in ordem:
        if pid not in dados:
            continue
        p = jog[pid]
        if p["pos"] >= META_FINAL:
            continue
        casa_rel = p["pos"] % TOTAL_CASAS_VOLTA
        chave = (casa_rel, p["faixa"])
        terreno = pista[casa_rel][p["faixa"]]

        if chave in minas:
            minas_acionadas.add(chave)
            p["hp"] -= DANO_MINA
            logs.append(f"🔥 KABOOM! {p['nome']} pisou em uma MINA (-{DANO_MINA} HP)!")

        if terreno == "⚠️" and acoes[pid]["marcha"] == MARCHA_ARRISCADA and dados[pid] >= 5:
            p["hp"] -= 1
            p["faixa"] = random.randint(0, FAIXAS - 1)
            logs.append(f"⚠️ {p['nome']} derrapou na curva externa (-1 HP)!")
        elif terreno == "⏫":
            p["pos"] += 2
            logs.append(f"⏫ {p['nome']} pegou RAMPA (+2 casas)!")
        elif terreno == "🛢️" and not p["flutua"]:
            p["faixa"] = random.randint(0, FAIXAS - 1)
            logs.append(f"🛢️ {p['nome']} escorregou no óleo!")
        elif terreno == "🔧":
            p["hp"] = min(p["max_hp"], p["hp"] + 1)
            p["minas"] += 1
            logs.append(f"🔧 {p['nome']} pegou reparo (+1 HP e +1 Mina)!")

    for chave in minas_acionadas:
        minas.pop(chave, None)

    # 3c) Voltas (calculadas após rampa, então a rampa também conta)
    for pid in ordem:
        if pid not in dados:
            continue
        p = jog[pid]
        depois = voltas_completas(p["pos"])
        if depois > voltas_antes[pid] and p["pos"] < META_FINAL:
            p["hp"] = min(p["max_hp"], p["hp"] + 1)
            p["misseis"] += 1
            logs.append(f"🏁 {p['nome']} completou a volta {depois}! (+1 HP e +1 Míssil)")

    # 4) Colisão (mesma casa e mesma faixa)
    p1, p2 = jog["P1"], jog["P2"]
    if (p1["pos"] < META_FINAL and p2["pos"] < META_FINAL
            and p1["pos"] == p2["pos"] and p1["faixa"] == p2["faixa"]):
        p1["hp"] -= DANO_COLISAO
        p2["hp"] -= DANO_COLISAO
        logs.append(f"💥 COLISÃO! {p1['nome']} e {p2['nome']} batem (-{DANO_COLISAO} HP cada)!")

    # 5) Fim do atordoamento anterior e novas explosões
    for pid in parados:
        jog[pid]["atordoado"] = False
    for pid in ordem:
        p = jog[pid]
        if p["hp"] <= 0:
            if p["pos"] >= META_FINAL:
                p["hp"] = 0
            else:
                p["hp"] = p["max_hp"]
                p["atordoado"] = True
                logs.append(f"💀 {p['nome']} EXPLODIU! Ficará 1 turno parado!")

    # 6) Vitória
    if p1["pos"] >= META_FINAL or p2["pos"] >= META_FINAL:
        vencedor = decidir_vencedor(p1, p2)
        sala["vencedor"] = vencedor
        if vencedor == EMPATE:
            logs.append("🤝 Chegada empatada!")
        else:
            logs.append(f"🏆 {vencedor} cruzou a linha de chegada!")

    sala["logs"] = (logs + sala["logs"])[:MAX_LOGS]
    sala["acoes_turno"] = {"P1": None, "P2": None}
    sala["turno"] += 1


# ----------------------------------------------------------------------------
# OPERAÇÕES NA SALA (todas sob lock)
# ----------------------------------------------------------------------------
def reivindicar_vaga(codigo, pid, token):
    with LOCK:
        sala = obter_sala(codigo)
        if sala is None:
            return False, "Limite de salas atingido. Tente novamente mais tarde."
        agora = time.time()
        dono = sala["donos"][pid]
        ativo = (agora - sala["pings"][pid]) < TIMEOUT_JOGADOR
        if dono is None or dono == token or not ativo:
            sala["donos"][pid] = token
            sala["pings"][pid] = agora
            sala["atividade"] = agora
            return True, ""
        return False, ("Essa vaga está ocupada por um jogador ativo. "
                       f"Se foi você que atualizou a página, aguarde ~{TIMEOUT_JOGADOR}s e tente de novo.")


def liberar_vaga(codigo, pid, token):
    with LOCK:
        sala = SALAS.get(codigo)
        if sala and sala["donos"].get(pid) == token:
            sala["donos"][pid] = None
            sala["pings"][pid] = 0.0


def status_vagas(codigo):
    with LOCK:
        sala = SALAS.get(codigo)
        if sala is None:
            return {"P1": False, "P2": False}
        agora = time.time()
        return {pid: (sala["donos"][pid] is not None and (agora - sala["pings"][pid]) < TIMEOUT_JOGADOR)
                for pid in ("P1", "P2")}


def registrar_jogador(codigo, pid, token, nome, carro):
    with LOCK:
        sala = SALAS.get(codigo)
        if sala is None or sala["donos"][pid] != token:
            return False
        if sala["jogadores"][pid] is not None or carro not in CARROS:
            return False
        info = CARROS[carro]
        nome_limpo = sanitizar_nome(nome, "Jake" if pid == "P1" else "Tarquin")
        sala["jogadores"][pid] = {
            "nome": f"{'🔴' if pid == 'P1' else '🔵'} {nome_limpo}",
            "carro": carro, "emoji": info["emoji"], "flutua": info["flutua"],
            "hp": info["hp"], "max_hp": info["hp"],
            "misseis": info["misseis"], "minas": info["minas"], "nitros": info["nitros"],
            "pos": 0, "faixa": 0 if pid == "P1" else FAIXAS - 1, "atordoado": False,
        }
        sala["atividade"] = time.time()
        return True


def submeter_jogada(codigo, pid, token, turno_ui, direcao, marcha, arma):
    with LOCK:
        sala = SALAS.get(codigo)
        if sala is None or sala["donos"][pid] != token:
            return False
        if sala["vencedor"] or sala["turno"] != turno_ui:
            return False
        if sala["acoes_turno"][pid] is not None:
            return False
        if sala["jogadores"]["P1"] is None or sala["jogadores"]["P2"] is None:
            return False

        sala["acoes_turno"][pid] = validar_jogada(sala["jogadores"][pid], direcao, marcha, arma)
        sala["atividade"] = time.time()

        if sala["acoes_turno"]["P1"] is not None and sala["acoes_turno"]["P2"] is not None:
            try:
                # Resolve numa cópia: se algo falhar, o estado original não fica corrompido.
                trabalho = copy.deepcopy(sala)
                resolver_turno(trabalho)
                sala.update(trabalho)
            except Exception:
                traceback.print_exc()
                sala["acoes_turno"] = {"P1": None, "P2": None}
                sala["logs"].insert(0, "⚠️ Erro interno ao resolver o turno. Jogadas descartadas, joguem de novo.")
                return False
        return True


def obter_snapshot(codigo, meu_id, token):
    """Cópia consistente do estado + heartbeat. Retorna None se o jogador perdeu a vaga."""
    with LOCK:
        sala = SALAS.get(codigo)
        if sala is None or sala["donos"][meu_id] != token:
            return None
        agora = time.time()
        sala["pings"][meu_id] = agora
        sala["atividade"] = agora
        snap = {k: copy.deepcopy(sala[k]) for k in
                ("pista", "minas", "turno", "vencedor", "corrida_id", "logs", "jogadores", "acoes_turno")}
        snap["rival_online"] = (agora - sala["pings"][outro(meu_id)]) < TIMEOUT_JOGADOR
        return snap


# ----------------------------------------------------------------------------
# INTERFACE
# ----------------------------------------------------------------------------
def limpar_sessao():
    for chave in ("meu_id", "sala_codigo"):
        st.session_state.pop(chave, None)


def tela_lobby():
    st.subheader("🚪 Entrar em uma sala")
    padrao = sanitizar_sala(st.query_params.get("sala", "sala1"))
    codigo = sanitizar_sala(st.text_input("Código da sala (combine com seu amigo):", value=padrao,
                                          max_chars=20, key="input_sala"))
    vagas = status_vagas(codigo)
    st.caption(f"Sala `{codigo}` — Jogador 1: {'🟢 ocupado' if vagas['P1'] else '⚪ livre'} | "
               f"Jogador 2: {'🟢 ocupado' if vagas['P2'] else '⚪ livre'}")

    col1, col2 = st.columns(2)
    for col, pid, rotulo in ((col1, "P1", "🔴 Entrar como JOGADOR 1"), (col2, "P2", "🔵 Entrar como JOGADOR 2")):
        if col.button(rotulo, use_container_width=True, key=f"entrar_{pid}"):
            ok, msg = reivindicar_vaga(codigo, pid, st.session_state.token)
            if ok:
                st.session_state.meu_id = pid
                st.session_state.sala_codigo = codigo
                st.query_params["sala"] = codigo
                st.rerun()
            else:
                st.error(msg)


def renderizar_selecao_carro(codigo, meu_id, token):
    st.subheader("🔧 Escolha seu carro")
    for nome_carro, info in CARROS.items():
        st.markdown(f"**{nome_carro}** — ❤️ {info['hp']} | 🚀 {info['misseis']} | 💣 {info['minas']} | "
                    f"⚡ {info['nitros']} — *{info['desc']}*")
    with st.form("form_carro"):
        nome = st.text_input("Seu nome:", value="Jake" if meu_id == "P1" else "Tarquin", max_chars=MAX_NOME)
        carro = st.selectbox("Veículo:", list(CARROS.keys()))
        enviar = st.form_submit_button("Confirmar Carro 🏁", type="primary")
    if enviar:
        registrar_jogador(codigo, meu_id, token, nome, carro)
        st.rerun()


def renderizar_placar(p1, p2):
    c1, c2 = st.columns(2)
    for col, p in ((c1, p1), (c2, p2)):
        pos = min(p["pos"], META_FINAL)
        volta = min(TOTAL_VOLTAS, pos // TOTAL_CASAS_VOLTA + 1)
        extra = " 💀 *reconstruindo*" if p["atordoado"] else ""
        col.markdown(
            f"**{p['nome']}** ({p['emoji']}){extra}\n\n"
            f"Volta **{volta}/{TOTAL_VOLTAS}** | Casa **{pos}/{META_FINAL}**\n\n"
            f"❤️ {p['hp']}/{p['max_hp']} | 🚀 {p['misseis']} | 💣 {p['minas']} | ⚡ {p['nitros']}"
        )


def renderizar_fim(snap, codigo):
    if st.session_state.get("balloons_corrida") != snap["corrida_id"]:
        st.session_state["balloons_corrida"] = snap["corrida_id"]
        st.balloons()
    if snap["vencedor"] == EMPATE:
        st.info("🤝 **EMPATE!** Os dois cruzaram a linha juntos.")
    else:
        st.success(f"🏆 **{snap['vencedor']} VENCEU A CORRIDA!**")
    if st.button("🔄 Nova Pista / Revanche", type="primary", key="btn_revanche"):
        with LOCK:
            sala = SALAS.get(codigo)
            # Só reseta se ainda for a mesma corrida (evita apagar a revanche do outro jogador).
            if sala and sala["corrida_id"] == snap["corrida_id"] and sala["vencedor"]:
                resetar_corrida(sala)
        st.rerun()


def renderizar_turno(snap, codigo, meu_id, token):
    turno = snap["turno"]
    eu = snap["jogadores"][meu_id]
    st.subheader(f"🎮 Turno {turno}")

    if snap["acoes_turno"][meu_id] is not None:
        st.info("⏳ Jogada enviada! Aguardando seu amigo confirmar a dele...")
        if not snap["rival_online"]:
            st.warning("⚠️ Seu amigo parece desconectado. Ele precisa voltar para o turno continuar.")
        return

    if eu["atordoado"]:
        st.warning("💥 Seu carro está sendo reconstruído: você perde este turno. Confirme para continuar.")

    with st.form(f"form_jogada_{turno}"):
        col_d, col_m, col_a = st.columns(3)
        direcao = col_d.radio("1. Volante:", DIRECOES, index=1, key=f"dir_{turno}")
        marcha = col_m.radio("2. Motor:", MARCHAS, key=f"marcha_{turno}")
        arma = col_a.radio("3. Arma:", armas_disponiveis(eu), key=f"arma_{turno}")
        enviar = st.form_submit_button("✅ Confirmar Jogada", type="primary", use_container_width=True)
    if enviar:
        submeter_jogada(codigo, meu_id, token, turno, direcao, marcha, arma)
        st.rerun()


def renderizar_pista(snap, eu, p1, p2):
    st.subheader("🛣️ Visão da Pista")
    pista = snap["pista"]
    minas = snap["minas"]
    pos1 = min(p1["pos"], META_FINAL)
    pos2 = min(p2["pos"], META_FINAL)
    pos_eu = min(eu["pos"], META_FINAL)
    topo = min(META_FINAL, pos_eu + 9)
    fundo = max(0, pos_eu - 2)

    linhas = ["| Casa | Faixa 1 | Faixa 2 | Faixa 3 |", "|:--|:-:|:-:|:-:|"]
    for pos_abs in range(topo, fundo - 1, -1):
        casa_rel = pos_abs % TOTAL_CASAS_VOLTA
        celulas = list(pista[casa_rel])
        if pos_abs != META_FINAL:
            for f in range(FAIXAS):
                if (casa_rel, f) in minas:
                    celulas[f] = "💣"
        if pos1 == pos_abs and pos2 == pos_abs and p1["faixa"] == p2["faixa"]:
            celulas[p1["faixa"]] = "💥"
        else:
            if pos1 == pos_abs:
                celulas[p1["faixa"]] = f"🔴{p1['emoji']}"
            if pos2 == pos_abs:
                celulas[p2["faixa"]] = f"🔵{p2['emoji']}"
        marcador = "🏁 FIM" if pos_abs == META_FINAL else f"V{pos_abs // TOTAL_CASAS_VOLTA + 1}-S{casa_rel:02d}"
        linhas.append(f"| `{marcador}` | {celulas[0]} | {celulas[1]} | {celulas[2]} |")
    st.markdown("\n".join(linhas))


def renderizar_logs(logs):
    st.markdown("\n\n".join(logs[:LOGS_VISIVEIS]))
    if len(logs) > LOGS_VISIVEIS:
        with st.expander("📜 Histórico anterior"):
            st.markdown("\n\n".join(logs[LOGS_VISIVEIS:]))


@st.fragment(run_every=INTERVALO_ATUALIZACAO)
def painel_jogo():
    codigo = st.session_state.get("sala_codigo")
    meu_id = st.session_state.get("meu_id")
    token = st.session_state.get("token")
    if not codigo or not meu_id:
        return
    rival_id = outro(meu_id)

    snap = obter_snapshot(codigo, meu_id, token)
    if snap is None:
        # Sala expirou ou outra pessoa assumiu a vaga.
        limpar_sessao()
        st.rerun()
        return

    st.caption(f"Sala `{codigo}` • Você é {'🔴 Jogador 1' if meu_id == 'P1' else '🔵 Jogador 2'}")

    jogadores = snap["jogadores"]
    eu = jogadores[meu_id]
    if eu is None:
        renderizar_selecao_carro(codigo, meu_id, token)
        return
    if jogadores[rival_id] is None:
        st.warning("⏳ Aguardando seu amigo entrar e escolher o carro...")
        return

    p1, p2 = jogadores["P1"], jogadores["P2"]
    renderizar_placar(p1, p2)
    st.divider()

    if snap["vencedor"]:
        renderizar_fim(snap, codigo)
    else:
        renderizar_turno(snap, codigo, meu_id, token)

    renderizar_pista(snap, eu, p1, p2)
    st.divider()
    renderizar_logs(snap["logs"])


def main():
    st.title("🏁 Rock N' Roll Racing - Tabuleiro 1v1")

    with st.expander("📖 COMO JOGAR E LEGENDA DA PISTA", expanded=False):
        st.markdown(
            f"Complete **{TOTAL_VOLTAS} voltas** ({META_FINAL} casas). Escolha a faixa, o dado "
            "(**Segura 1-3** ou **Arriscada 1-6**) e sua arma. `⚠️` derrapa se tirar 5 ou 6 no dado arriscado. "
            "`⏫` +2 casas | `🛢️` troca faixa | `🔧` +1 HP/Mina | `💣` -2 HP | "
            "💥 dois carros na mesma casa e faixa = colisão (-1 HP cada)."
        )

    if "token" not in st.session_state:
        st.session_state.token = uuid.uuid4().hex

    if not st.session_state.get("meu_id") or not st.session_state.get("sala_codigo"):
        tela_lobby()
        return

    painel_jogo()

    if st.button("🚪 Sair da sala", key="btn_sair"):
        liberar_vaga(st.session_state.sala_codigo, st.session_state.meu_id, st.session_state.token)
        limpar_sessao()
        st.rerun()


if __name__ == "__main__":
    main()
