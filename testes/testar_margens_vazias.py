# -*- coding: utf-8 -*-
"""Margens vazias do clipe: medidas certas e rápidas (rodam na thread da
interface), e aviso de carga síncrona só depois do cold-start."""
import logging
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # raiz do projeto

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from mascot.asset_repository import ANIMACAO_FALLBACK, AnimationAsset, AssetRepository

_falhas = []


def checar(nome, condicao, detalhe=""):
    print(f"{'PASS' if condicao else 'FAIL'}: {nome} {'' if condicao else detalhe}")
    if not condicao:
        _falhas.append(nome)


def quadro(x=0, y=0, largura=0, altura=0, alfa=255):
    pixmap = QPixmap(384, 342)
    pixmap.fill(Qt.GlobalColor.transparent)
    if largura:
        pintor = QPainter(pixmap)
        pintor.fillRect(x, y, largura, altura, QColor(255, 255, 255, alfa))
        pintor.end()
    return pixmap


def clipe(*frames):
    return AnimationAsset("teste", frames, 33, 30.0, True, 384, 342, (192, 300))


def margens(asset):
    return (
        asset.margem_superior_vazia_px, asset.margem_inferior_vazia_px,
        asset.margem_esquerda_vazia_px, asset.margem_direita_vazia_px,
    )


checar("um quadro: mede os quatro lados", margens(clipe(quadro(100, 60, 80, 200))) == (60, 82, 100, 204))
checar(
    "vários quadros: vale o menor vão de cada lado, e quadro transparente não conta",
    margens(clipe(quadro(100, 60, 80, 200), quadro(), quadro(40, 120, 80, 200))) == (60, 22, 40, 204),
)
checar("clipe todo transparente devolve a célula inteira", margens(clipe(quadro())) == (342, 342, 384, 384))
checar("sombra quase invisível não conta", margens(clipe(quadro(0, 0, 384, 342, alfa=10))) == (342, 342, 384, 384))

linhas = []
coletor = logging.Handler()
coletor.emit = lambda registro: linhas.append(registro.levelno)
logger = logging.getLogger("mascot.asset_repository")
logger.setLevel(logging.INFO)
logger.addHandler(coletor)
repositorio = AssetRepository()
asset = repositorio.obter(ANIMACAO_FALLBACK)
repositorio.obter("sentada_pensando")
checar("primeira carga do processo é INFO; a seguinte, WARNING", linhas == [logging.INFO, logging.WARNING], linhas)

inicio = time.perf_counter()
reais = margens(asset)
duracao_ms = (time.perf_counter() - inicio) * 1000
checar("clipe real tem margem medida dos quatro lados", all(0 <= m < 342 for m in reais), reais)
# Folga grande: leva ~7 ms; a versão pixel a pixel passava de 300 ms.
checar("medir um clipe real não trava a interface", duracao_ms < 150, f"{duracao_ms:.0f} ms")

if _falhas:
    sys.exit(1)
