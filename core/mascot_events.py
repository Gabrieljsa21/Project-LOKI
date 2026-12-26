# -*- coding: utf-8 -*-
"""Eventos do protocolo GAIA <-> Mascot/LOKI (plano, seção 8). Dicts
simples e um handshake versionado - SEM Qt (seção 8.4: "core publica
eventos sem importar Qt") - pra dar pra inspecionar/rotear de qualquer
parte da GAIA sem puxar dependência de UI. O transporte de verdade
(`QLocalServer`/`QLocalSocket`) fica em `mascot/protocol/` (Project LOKI,
lado subprocesso) e `integrations/mascot/bridge_client.py` (lado GAIA).

Só tem construtor/validação pros eventos que já têm consumidor real hoje
(handshake, `ready`, `heartbeat`, `state_changed`, `shutdown`, e desde o
CompanionPanel MVP 2026-09-01: `chat_submitted`, `stop_speaking_requested`,
`voice_toggle_requested`, `assistant_message`; desde 2026-09-03:
`settings_requested`, pro modal de configurações nativo do Mascot; desde
2026-12-26: `audio_level` e `caption`) - o resto da tabela do plano
(seção 8.2/8.3: `emotion_changed` separado, `playback_started`/
`playback_finished`, `notice`, `mascot_clicked`) segue sem construtor de propósito, mesmo
raciocínio de "assets reais antes de arquitetura imaginária" aplicado a
protocolo - `mascot_clicked` nem precisa cruzar o pipe (clique já é local
ao subprocesso, ver `MascotWindow.clicada`), e emoção viaja dentro de
`assistant_message` em vez de evento próprio no MVP.
"""
from __future__ import annotations

VERSAO_PROTOCOLO = 1
TAMANHO_MAXIMO_MENSAGEM_BYTES = 4_000_000  # era 65536 - 2026-09-07, imagem anexada (`evento_chat_submitted`) precisa caber (JPEG 1024x1024 qualidade 70 + base64 fica bem abaixo disso, mas com folga real pro caso incomum de uma imagem mais pesada)

ESTADOS_SEMANTICOS_VALIDOS = frozenset(
    {"hidden", "idle", "listening", "transcribing", "thinking", "speaking", "interrupted", "error"}
)


class EventoInvalido(ValueError):
    pass


def evento_handshake(token: str) -> dict:
    return {"type": "handshake", "version": VERSAO_PROTOCOLO, "token": token}


def evento_ready(**capacidades) -> dict:
    return {"type": "ready", "version": VERSAO_PROTOCOLO, **capacidades}


def evento_heartbeat(**campos) -> dict:
    return {"type": "heartbeat", **campos}


def evento_state_changed(state: str, source: str = "gaia", emotion: str | None = None,
                         turn_id: str | None = None) -> dict:
    """`emotion` (opcional, 2026-09-01) - vai OMITIDO do dict quando `None`,
    pra chamadas antigas (sem emoção) continuarem produzindo o MESMO dict
    de sempre, byte a byte (compatibilidade com quem já consome este
    evento). É o humor atual (`humor_persistido.obter_humor_atual()`) -
    **histórico**: até 2026-09-01 o Mascot usava isso pra decidir a cor do
    halo; redesenhado em 2026-09-02 pro halo refletir MODO DE VOZ em vez
    disso (ver `evento_voice_mode_changed`/`mascot/halo.py`, Project LOKI) -
    o campo continua sendo enviado (`core/agent/turno.py` ainda popula),
    mas o Mascot não consome mais `emotion` de `state_changed` hoje.
    `turn_id` (0.183.0, opcional e omitido quando None, mesma regra): o turno
    da GAIA dono deste estado, o mesmo da voz que toca junto."""
    if state not in ESTADOS_SEMANTICOS_VALIDOS:
        raise EventoInvalido(f"estado semântico desconhecido: {state}")
    evento = {"type": "state_changed", "state": state, "source": source}
    if emotion is not None:
        evento["emotion"] = emotion
    if turn_id is not None:
        evento["turn_id"] = turn_id
    return evento


def evento_shutdown(reason: str = "") -> dict:
    return {"type": "shutdown", "reason": reason}


def evento_voice_mode_changed(modo) -> dict:
    """GAIA -> Mascot (2026-09-02) - halo por modo de voz (`mascot/halo.py`,
    Project LOKI, substituiu o halo por estado semântico/emoção - achado ao
    vivo: "listening" nunca era disparado por nenhum caminho real de voz,
    então o halo antigo ficava sem cor a maior parte do tempo real de
    conversa). `modo` é o MESMO vocabulário de `PainelQt.disparar_modo`/
    `evento_voice_toggle_requested` - enviado dos MESMOS 4 pontos em
    `run.py` que atribuem `PainelQt.modo_de_voz_atual`, não importa qual
    caminho mudou o modo (F6/F7/F8, CompanionPanel, Menu SAO)."""
    if modo not in VOZES_MODOS_VALIDOS:
        raise EventoInvalido(f"modo de voz desconhecido: {modo}")
    return {"type": "voice_mode_changed", "modo": modo}


VOZES_MODOS_VALIDOS = frozenset({"voz_continua", "click_to_talk", "ouvir_pc", None})


def evento_chat_submitted(id: str, text: str, imagem_base64: str | None = None, imagem_mime: str = "image/jpeg") -> dict:
    """Mascot -> GAIA (CompanionPanel, 2026-09-01) - texto digitado no
    CompanionPanel. `id` (uuid hex) amarra a resposta correspondente, ver
    `evento_assistant_message`. `imagem_base64` (2026-09-07, Ctrl+V/anexo
    de imagem no Conversation Overlay) - JPEG já comprimido/redimensionado
    do lado do Mascot (`mascot/conversation_overlay/input_bar.py`, MESMO
    padrão de `capturar_tela_b64`: thumbnail 1024x1024, qualidade 70) -
    `None` (padrão) produz o MESMO dict de sempre, byte a byte, pra
    qualquer chamada antiga continuar funcionando sem mudar nada."""
    evento = {"type": "chat_submitted", "id": id, "text": text}
    if imagem_base64 is not None:
        evento["imagem_base64"] = imagem_base64
        evento["imagem_mime"] = imagem_mime
    return evento


def evento_stop_speaking_requested() -> dict:
    """Mascot -> GAIA - botão "Parar" do CompanionPanel. Sem payload -
    cancela a fala em andamento, não importa o canal que a iniciou."""
    return {"type": "stop_speaking_requested"}


def evento_voice_toggle_requested(desired_state) -> dict:
    """Mascot -> GAIA - botão de microfone do CompanionPanel. `desired_state`
    é o mesmo vocabulário de `PainelQt.disparar_modo` (`run.py`):
    `voz_continua`/`click_to_talk`/`ouvir_pc`/`None` (desligar)."""
    if desired_state not in VOZES_MODOS_VALIDOS:
        raise EventoInvalido(f"modo de voz desconhecido: {desired_state}")
    return {"type": "voice_toggle_requested", "desired_state": desired_state}


def evento_settings_requested() -> dict:
    """GAIA -> Mascot (botão "🧚 Mascot (LOKI)" do Painel, 2026-09-03,
    revisado no mesmo dia) - pede pro Mascot mostrar o PRÓPRIO modal
    nativo de configurações (`mascot/modal_configuracoes.py`, Project
    LOKI - fonte única desde que ele passou a rodar dentro do processo do
    Mascot). A GAIA não pode instanciar esse QWidget direto (processo
    separado), só pedir que o outro lado mostre o dele. Sem payload."""
    return {"type": "settings_requested"}


# Comandos da bandeja (2026-11-14). Ligado pela GAIA, o LOKI não tem ícone
# próprio na área de notificação (`LOKI_SEM_ICONE_BANDEJA=1`, regra do
# ecossistema): o que a bandeja dele fazia sai do item LOKI em Sentinelas,
# na bandeja da GAIA, e chega por aqui.
ACOES_BANDEJA = frozenset({
    "centralizar", "alternar_visibilidade", "alternar_clique_atraves", "alternar_modo_seguro",
})


def evento_tray_action(acao: str) -> dict:
    """GAIA -> Mascot: executa um comando que antes ficava na bandeja do
    próprio LOKI. `acao` precisa estar em `ACOES_BANDEJA`."""
    if acao not in ACOES_BANDEJA:
        raise ValueError(f"ação de bandeja desconhecida: {acao}")
    return {"type": "tray_action", "action": acao}


def evento_user_message(id: str, text: str, channel: str = "voz") -> dict:
    """GAIA -> Mascot (2026-09-01, achado ao vivo: "falou no modo de voz, mas
    não apareceu no CompanionPanel") - eco de um turno que NÃO veio do
    CompanionPanel (voz contínua, clique-pra-falar, chat de texto do Painel
    principal) - `channel` identifica a origem só pra debug/exibição, nunca
    pra lógica. Discord fica de fora de propósito (plano, seção 8.4: "Discord/
    visitantes não fazem a janela pessoal aparecer"). O CompanionPanel nunca
    manda isso de volta pra si mesmo - o eco do que ELE MESMO envia já é
    local, imediato (`_enviar`), sem round-trip; só `run.py` emite este
    evento, nos outros pontos de entrada de turno."""
    return {"type": "user_message", "id": id, "text": text, "channel": channel}


def evento_assistant_message(id: str, text: str, emotion: str = "neutro", final: bool = True,
                             turn_id: str | None = None) -> dict:
    """GAIA -> Mascot - resposta de um `chat_submitted` (mesmo `id`) pro
    CompanionPanel exibir. `emotion` vem de `humor_persistido.obter_humor_atual()`
    (ver `core/agent/turno.py`), texto puro (sem parse de Markdown no MVP).
    `turn_id` (0.183.0, omitido quando None): o turno que gerou a resposta."""
    evento = {"type": "assistant_message", "id": id, "text": text, "emotion": emotion, "final": final}
    if turn_id is not None:
        evento["turn_id"] = turn_id
    return evento


def evento_audio_level(level: float) -> dict:
    """GAIA -> Mascot: volume do microfone (0 a 1) enquanto o estado é
    `listening`, para as barras do "Te ouvindo" seguirem a voz de verdade."""
    return {"type": "audio_level", "level": round(max(0.0, min(1.0, float(level))), 2)}


def evento_caption(text: str) -> dict:
    """GAIA -> Mascot: legenda de uma fala que não é resposta (aviso, lembrete,
    alarme), mostrada num balão mesmo sem conversa aberta."""
    return {"type": "caption", "text": text}


def validar_envelope(mensagem: object) -> str:
    """Confere só o mínimo comum a QUALQUER mensagem (é um dict com
    `type` string) - validação de campo específico por tipo de evento
    fica em quem trata cada um. Devolve o `type` já confirmado, ou
    levanta `EventoInvalido`."""
    if not isinstance(mensagem, dict):
        raise EventoInvalido("mensagem não é um objeto JSON")
    tipo = mensagem.get("type")
    if not isinstance(tipo, str) or not tipo:
        raise EventoInvalido("mensagem sem campo 'type' válido")
    return tipo
