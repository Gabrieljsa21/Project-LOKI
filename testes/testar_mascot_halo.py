"""Script avulso pra validar o Halo (Project LOKI, Fase 5, redesenhado
2026-09-02 pra refletir MODO DE VOZ, não mais estado semântico/emoção -
ver docstring de `features/mascot/halo.py`) - `definir_modo_voz` é lógica
pura (sem Qt), testável direto; `pintar` só precisa de um `QPainter` real
pra confirmar que não crasha (conteúdo visual não é verificável aqui).
Sem framework de teste (mesmo padrão de testes/testar_*.py), roda cada
caso e imprime PASS/FAIL.
"""
import json
import math
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # raiz do projeto

from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from mascot import config
from mascot.halo import ALFA_PARTICULA, COR_CLICK_TO_TALK, COR_VOZ_CONTINUA, Halo, particulas

_falhas = []


def checar(nome, condicao, detalhe=""):
    if condicao:
        print(f"PASS: {nome}")
    else:
        print(f"FAIL: {nome} {detalhe}")
        _falhas.append(nome)


# ----------------------------------------------------------------------
# Os 3 modos de voz - cada um com sua cor, sem pulso (dura o modo inteiro).
# ----------------------------------------------------------------------
halo = Halo()

halo.definir_modo_voz("voz_continua")
checar("voz contínua usa a cor dourada", halo.cor_hex == COR_VOZ_CONTINUA, halo.cor_hex)
checar("halo fica ativo em voz contínua", halo.ativo is True)

halo.definir_modo_voz("ouvir_pc")
checar("'ouvir_pc' usa a MESMA cor de voz contínua (mesma família de escuta sempre ligada)", halo.cor_hex == COR_VOZ_CONTINUA, halo.cor_hex)

halo.definir_modo_voz("click_to_talk")
checar("clique-pra-falar usa a cor verde", halo.cor_hex == COR_CLICK_TO_TALK, halo.cor_hex)
checar("verde é uma cor DIFERENTE do dourado", COR_CLICK_TO_TALK != COR_VOZ_CONTINUA)

# ----------------------------------------------------------------------
# Voz desligada - sem halo nenhum.
# ----------------------------------------------------------------------
halo.definir_modo_voz(None)
checar("voz desligada (None) NÃO tem halo", halo.cor_hex is None, halo.cor_hex)
checar("halo fica inativo sem cor", halo.ativo is False)

halo.definir_modo_voz("modo_desconhecido_qualquer")
checar("modo desconhecido/inválido cai em sem halo, nunca crasha", halo.cor_hex is None, halo.cor_hex)

# ----------------------------------------------------------------------
# pintar() não crasha - com halo ativo e com halo desligado.
# ----------------------------------------------------------------------
alvo = QPixmap(200, 200)
alvo.fill()
painter = QPainter(alvo)
try:
    halo.definir_modo_voz("voz_continua")
    halo.pintar(painter, QPointF(100, 100), 80.0)
    checar("pintar() com halo ativo não crasha", True)

    halo.definir_modo_voz(None)
    halo.pintar(painter, QPointF(100, 100), 80.0)
    checar("pintar() com halo inativo (sem cor) não desenha nada e não crasha", True)

    halo.definir_modo_voz("click_to_talk")
    halo.pintar(painter, QPointF(100, 100), 0.0)
    checar("pintar() com raio_base zero não crasha", True)
finally:
    painter.end()

# ----------------------------------------------------------------------
# Partículas: função pura do tempo, contínua e perto do anel.
# ----------------------------------------------------------------------
amostras = [particulas(q / 60) for q in range(60 * 30)]
checar("partículas nunca se afastam do halo", all(math.hypot(x, y) < 1.8 for quadro in amostras for x, y, _, _ in quadro))
checar("alfa sempre entre zero e o teto", all(0 <= alfa <= ALFA_PARTICULA for quadro in amostras for *_, alfa in quadro))
saltos = [
    max(antes[3], depois[3]) for a, b in zip(amostras, amostras[1:]) for antes, depois in zip(a, b)
    if math.hypot(depois[0] - antes[0], depois[1] - antes[1]) > 0.03
]
checar("só muda de lugar quando está invisível", saltos and max(saltos) < 0.05, max(saltos, default=None))


def pintado(tempo):
    imagem = QImage(200, 200, QImage.Format.Format_ARGB32)
    imagem.fill(0)
    pincel = QPainter(imagem)
    halo.definir_modo_voz("voz_continua")
    halo.pintar(pincel, QPointF(100, 100), 80.0, tempo)
    pincel.end()
    return imagem


checar("com o tempo, as partículas se mexem", pintado(1.0) != pintado(1.5))
checar("sem tempo (movimento reduzido), só o brilho parado", pintado(None) == pintado(None) != pintado(1.0))

# ----------------------------------------------------------------------
# Atalho da conversa: a chave antiga continua valendo e sai do arquivo.
# ----------------------------------------------------------------------
with tempfile.TemporaryDirectory() as pasta:
    original, config.CAMINHO_CONFIG = config.CAMINHO_CONFIG, os.path.join(pasta, "mascot_config.json")
    with open(config.CAMINHO_CONFIG, "w", encoding="utf-8") as f:
        json.dump({"mascot_config": {"companion_panel_shortcut": "ctrl+alt+g"}}, f)
    checar("atalho salvo com o nome antigo é lido", config.carregar_config_mascot()["atalho_conversa"] == "ctrl+alt+g")
    config.salvar_config_mascot({"opacity": 0.5})
    with open(config.CAMINHO_CONFIG, encoding="utf-8") as f:
        salvo = json.load(f)["mascot_config"]
    checar("a gravação troca a chave antiga pela nova", salvo == {"atalho_conversa": "ctrl+alt+g", "opacity": 0.5}, salvo)
    config.CAMINHO_CONFIG = original


print()
if _falhas:
    print(f"{len(_falhas)} FALHA(S): {_falhas}")
    sys.exit(1)
print("Todos os casos passaram.")
