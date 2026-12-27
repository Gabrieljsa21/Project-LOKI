# -*- coding: utf-8 -*-
"""Nenhuma tela do LOKI corta conteúdo na lateral nem pede rolagem para o lado,
na menor largura que ela aceita. Aba nova das Configurações entra sozinha. O que
é corte quem diz é o componente `largura_qt`; o que é pintado à mão (balão, menu
e roda de ações) é medido aqui, com a mesma fonte do desenho."""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QFontMetrics, QFontMetricsF, QImage
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QWidget

import largura_qt
from mascot import config, gesture_wheel, gesture_wheel_editor, modal_configuracoes, platform_windows
from mascot.conversation_overlay import bubble
from mascot.conversation_overlay.input_bar import InputBar

app = QApplication.instance() or QApplication([])
_falhas = []


def checar(nome, condicao, detalhe=""):
    if condicao:
        print(f"PASS: {nome}")
    else:
        print(f"FAIL: {nome} {detalhe}")
        _falhas.append(nome)


if not largura_qt.carregar_fonte():
    print("PASS: sem a Segoe UI, nada a medir")
    sys.exit(0)

# Nada daqui toca os dados reais nem a proteção de captura das janelas do usuário
pasta = Path(tempfile.mkdtemp())
config.CAMINHO_CONFIG = pasta / "mascot_config.json"
gesture_wheel.CAMINHO_CONFIG = pasta / "gesture_wheel.json"
gesture_wheel_editor.CAMINHO_CONFIG = gesture_wheel.CAMINHO_CONFIG
platform_windows.aplicar_protecao_captura = lambda *_a, **_k: False


class TelaFalsa:
    def __init__(self, nome):
        self._nome = nome

    def name(self):
        return self._nome


class AplicacaoCheia(QApplication):
    """Monitores com o nome comprido que alguns drivers dão."""

    @staticmethod
    def screens():
        return [TelaFalsa(rf"\\.\DISPLAY{i} (Monitor externo ultralargo com nome comprido do fabricante)") for i in range(4)]


modal_configuracoes.QApplication = AplicacaoCheia
loki = SimpleNamespace(config_mascot=config.carregar_config_mascot(), config_behaviors=config.carregar_config_behaviors(),
                       window=QWidget(), reiniciar_mascot=lambda: None)

for ligado in (False, True):
    for chave in ("proteger_de_captura", "click_through_when_idle", "reduce_motion", "hotkey_destino_ativo"):
        loki.config_mascot[chave] = ligado
    modal = modal_configuracoes.ModalConfiguracoes(loki)
    vistas = []
    ruins = largura_qt.medir(modal, ao_medir=vistas.append)
    checar(f"Configurações na largura mínima, opções {'ligadas' if ligado else 'desligadas'}", not ruins, ruins)
    checar("todas as abas medidas", len(vistas) == 5, vistas)
    modal.close()

entrada = InputBar()
entrada._definir_anexo(QImage(64, 64, QImage.Format.Format_RGB32))
entrada._campo.setPlainText("https://example.com/" + "caminho_sem_espaco_" * 12)
entrada.show()
largura_qt.assentar()
checar("campo de mensagem com anexo e link comprido", not largura_qt.cortes(entrada), largura_qt.cortes(entrada))
entrada.close()

# Balão: palavra sem espaço quebra dentro dele, e o texto guardado não muda
link = "Veja: https://example.com/" + "caminhosemespaco" * 8
for remetente in ("gaia", "usuario", "erro"):
    balao = bubble.Bubble(remetente, link)
    metricas = QFontMetrics(balao._fonte)
    area = metricas.boundingRect(QRect(0, 0, balao._largura_texto, 100_000), Qt.TextFlag.TextWordWrap, balao.texto_exibido)
    checar(f"link comprido cabe no balão ({remetente})", area.width() <= balao._largura_texto, (area.width(), balao._largura_texto))
    checar(f"texto do balão fica intacto ({remetente})", balao.texto_completo == link)
    balao.close()

# Roda de ações: rótulo cabe na placa ou ganha reticências, com o inteiro no balão do hover
util = gesture_wheel.LARGURA_PLACA - 2 * gesture_wheel.MARGEM_PLACA
metricas = QFontMetricsF(gesture_wheel._fonte_rotulo())
rotulos = {gesture_wheel.rotulo_animacao(i) for i in gesture_wheel_editor.IDS_ESCOLHIVEIS}
estouram = [r for r in rotulos if metricas.horizontalAdvance(gesture_wheel.rotulo_na_placa(r)) > util]
checar("rótulos da roda cabem na placa", not estouram, estouram)
baloes = []
gesture_wheel.dica.mostrar = lambda texto, area: baloes.append(texto)
roda = gesture_wheel.GestureWheel.__new__(gesture_wheel.GestureWheel)
QWidget.__init__(roda)
roda._centro_item = lambda indice, expandir=0.0: QPointF(200, 200)
roda._itens_visiveis = [SimpleNamespace(rotulo="Enrolando o Cabelo (Corada)"), SimpleNamespace(rotulo="Acenar")]
for roda._hover in (0, 1, -1):
    roda._mostrar_rotulo_inteiro()
checar("só o rótulo encurtado abre o balão, com o texto inteiro", baloes == ["Enrolando o Cabelo (Corada)"], baloes)

# Sem isto, um medidor quebrado aprovaria tudo
tela = QWidget()
lay = QHBoxLayout(tela)
for w in (QLabel("um texto comprido demais para a janela"), QPushButton("Botão comprido demais")):
    w.setMinimumWidth(1)
    lay.addWidget(w)
tela.setMinimumWidth(120)
achados = " ".join(largura_qt.medir(tela)[""])
checar("o medidor acusa texto e botão cortados", "texto cortado" in achados and "botão cortado" in achados, achados)

print(f"\n{len(_falhas)} falha(s).")
sys.exit(1 if _falhas else 0)
